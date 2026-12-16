//! Owned engine lifecycle and bounded, identity-preserving teardown.
#[cfg(test)]
use serde::{Deserialize, Serialize};
#[cfg(test)]
use std::{
    fs,
    path::{Path, PathBuf},
    process::Stdio,
};
use std::{
    io,
    os::unix::process::{CommandExt, ExitStatusExt},
    process::{Child, Command},
    thread,
    time::{Duration, Instant},
};

// Retained for the existing standalone fixture suite, not a second runtime.
#[cfg(test)]
#[allow(dead_code)]
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Session {
    pub tabs: Vec<String>,
    pub active: usize,
}
#[cfg(test)]
#[allow(dead_code)]
impl Session {
    fn validate(&self) -> io::Result<()> {
        if self.tabs.is_empty()
            || self.tabs.len() > 6
            || self.active >= self.tabs.len()
            || self.tabs.iter().any(|url| {
                url.len() > 4096
                    || url.chars().any(char::is_control)
                    || !(url == "about:blank"
                        || url.starts_with("https://")
                        || url.starts_with("http://"))
            })
        {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "invalid tab session",
            ));
        }
        Ok(())
    }
    pub fn load(path: &Path) -> io::Result<Self> {
        let bytes = fs::read(path)?;
        if bytes.len() > 25_000 {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "session too large",
            ));
        }
        let session: Self = serde_json::from_slice(&bytes).map_err(io::Error::other)?;
        session.validate()?;
        Ok(session)
    }
    pub fn save(&self, path: &Path) -> io::Result<()> {
        use std::os::unix::fs::{MetadataExt, OpenOptionsExt, PermissionsExt};
        self.validate()?;
        let dir = path
            .parent()
            .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "missing directory"))?;
        let meta = fs::symlink_metadata(dir)?;
        if !meta.is_dir()
            || meta.file_type().is_symlink()
            || meta.uid() != unsafe { libc::geteuid() }
            || meta.permissions().mode() & 0o777 != 0o700
        {
            return Err(io::Error::new(
                io::ErrorKind::PermissionDenied,
                "session directory not private",
            ));
        }
        let tmp = path.with_extension(format!("tmp-{}", std::process::id()));
        let mut output = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&tmp)?;
        let result = (|| {
            serde_json::to_writer(&mut output, self).map_err(io::Error::other)?;
            output.sync_all()?;
            fs::rename(&tmp, path)?;
            fs::File::open(dir)?.sync_all()
        })();
        if result.is_err() {
            let _ = fs::remove_file(&tmp);
        }
        result
    }
}

#[cfg(test)]
#[allow(dead_code)]
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum State {
    Stopped,
    Starting,
    Ready,
    Backoff,
    Failed(String),
}

/// Owns only a child created here, in a new process group. Never adopt an
/// existing engine or signal a group after reaping its leader. Helpers which
/// leave this group are not confirmed owned by this guard.
pub struct OwnedEngine {
    child: Option<Child>,
    terminal: Option<String>,
    stop_timeout: Duration,
}

impl OwnedEngine {
    pub fn spawn(command: &mut Command) -> io::Result<Self> {
        let child = command.process_group(0).spawn()?;
        Ok(Self {
            child: Some(child),
            terminal: None,
            stop_timeout: Duration::from_secs(2),
        })
    }

    /// The still-owned, unreaped child identity, not a discovered process.
    /// This module is also imported by the standalone lifecycle test binary.
    #[allow(dead_code)]
    pub(crate) fn child_pid(&self) -> Option<u32> {
        self.child.as_ref().map(Child::id)
    }

    // WNOWAIT preserves the leader's PID until all group signals have been
    // sent. Child::try_wait alone would reap it before we can clean up helpers.
    fn exited(child: &Child) -> io::Result<Option<String>> {
        loop {
            let mut info: libc::siginfo_t = unsafe { std::mem::zeroed() };
            let result = unsafe {
                libc::waitid(
                    libc::P_PID,
                    child.id() as libc::id_t,
                    &mut info,
                    libc::WEXITED | libc::WNOHANG | libc::WNOWAIT,
                )
            };
            if result == 0 {
                if unsafe { info.si_pid() } == 0 {
                    return Ok(None);
                }
                let status = unsafe { info.si_status() };
                let detail = match info.si_code {
                    libc::CLD_EXITED => format!("exit code {status}"),
                    libc::CLD_KILLED | libc::CLD_DUMPED => format!("signal {status}"),
                    _ => format!("wait status {status}"),
                };
                return Ok(Some(format!("NuraBrowser engine exited ({detail})")));
            }
            let error = io::Error::last_os_error();
            if error.kind() != io::ErrorKind::Interrupted {
                return Err(error);
            }
        }
    }

    /// Non-restarting status monitor. A terminal result is sticky even if the
    /// control socket subsequently returns unrelated or stale responses.
    pub fn poll_terminal(&mut self) -> Option<String> {
        if self.terminal.is_none() {
            if let Some(child) = self.child.as_ref() {
                match Self::exited(child) {
                    Ok(None) => {}
                    Ok(Some(message)) => self.terminal = Some(message),
                    Err(error) => {
                        self.terminal = Some(format!("Cannot inspect NuraBrowser engine: {error}"))
                    }
                }
            }
        }
        if self.terminal.is_some() {
            if let Err(error) = self.stop() {
                eprintln!("NuraBrowser owned engine cleanup: {error}");
            }
        }
        self.terminal.clone()
    }

    fn signal_owned(child: &Child, signal: libc::c_int, group: bool) -> io::Result<()> {
        // The unreaped, exclusively held group leader pins the numeric ID.
        // Confirm that it is still our waitable child before every signal.
        let exited = Self::exited(child)?.is_some();
        if !group && exited {
            return Ok(());
        }
        let pid = child.id() as libc::pid_t;
        let target = if group { -pid } else { pid };
        if unsafe { libc::kill(target, signal) } == 0 {
            return Ok(());
        }
        let error = io::Error::last_os_error();
        if error.raw_os_error() == Some(libc::ESRCH) {
            Ok(())
        } else {
            Err(error)
        }
    }

    /// Let the engine close its views and drain its helpers before group
    /// cleanup. Keep the leader unreaped until after the final group signal;
    /// never perform a PID sweep.
    pub fn stop(&mut self) -> io::Result<()> {
        let Some(child) = self.child.as_mut() else {
            return Ok(());
        };
        // If another reaper consumed our child, ownership can no longer be
        // established. Do not send a signal in that case.
        let started = Instant::now();
        if Self::exited(child)?.is_none() {
            // The engine needs live WebProcess/media helpers while processing
            // SIGTERM. Signalling the group here races its own graceful close.
            Self::signal_owned(child, libc::SIGTERM, false)?;
            let grace = (self.stop_timeout / 2).min(Duration::from_secs(1));
            while started.elapsed() < grace {
                if Self::exited(child)?.is_some() {
                    break;
                }
                thread::sleep(
                    Duration::from_millis(5).min(grace.saturating_sub(started.elapsed())),
                );
            }
        }
        if Self::exited(child)?.is_none() {
            eprintln!("NuraBrowser owned engine grace expired; terminating group");
        }
        // Either the leader finished or its bounded close interval expired.
        // Residual helpers still belong to its pinned process group.
        Self::signal_owned(child, libc::SIGTERM, true)?;
        // Reserve the last quarter of the deadline for reaping, including
        // short fixture-configured timeouts.
        let reap_reserve = self.stop_timeout / 4;
        let group_grace = (started.elapsed() + Duration::from_millis(100).min(reap_reserve))
            .min(self.stop_timeout.saturating_sub(reap_reserve));
        while started.elapsed() < group_grace {
            thread::sleep(
                Duration::from_millis(5).min(group_grace.saturating_sub(started.elapsed())),
            );
        }
        if Self::exited(child)?.is_none() {
            eprintln!("NuraBrowser owned engine did not exit; escalating to SIGKILL");
        }
        Self::signal_owned(child, libc::SIGKILL, true)?;
        loop {
            if let Some(status) = child.try_wait()? {
                if self.terminal.is_none() {
                    let detail = status.signal().map_or_else(
                        || {
                            status.code().map_or_else(
                                || "unknown exit status".to_owned(),
                                |code| format!("exit code {code}"),
                            )
                        },
                        |signal| format!("signal {signal}"),
                    );
                    self.terminal = Some(format!("NuraBrowser engine exited ({detail})"));
                }
                self.child = None;
                return Ok(());
            }
            if started.elapsed() >= self.stop_timeout {
                return Err(io::Error::new(
                    io::ErrorKind::TimedOut,
                    "owned engine not reaped",
                ));
            }
            thread::sleep(
                Duration::from_millis(5).min(self.stop_timeout.saturating_sub(started.elapsed())),
            );
        }
    }
}

impl Drop for OwnedEngine {
    fn drop(&mut self) {
        if let Err(error) = self.stop() {
            eprintln!("NuraBrowser owned engine cleanup: {error}");
        }
    }
}

#[cfg(test)]
#[allow(dead_code)]
pub struct Supervisor {
    binary: PathBuf,
    args: Vec<String>,
    child: Option<OwnedEngine>,
    state: State,
    started: Instant,
    next_attempt: Instant,
    attempts: u32,
    max_restarts: u32,
    startup_timeout: Duration,
    stop_timeout: Duration,
    retry_delay: Duration,
}
#[cfg(test)]
#[allow(dead_code)]
impl Supervisor {
    pub fn new(binary: PathBuf, args: Vec<String>) -> Self {
        let now = Instant::now();
        Self {
            binary,
            args,
            child: None,
            state: State::Stopped,
            started: now,
            next_attempt: now,
            attempts: 0,
            max_restarts: 2,
            startup_timeout: Duration::from_secs(8),
            stop_timeout: Duration::from_secs(2),
            retry_delay: Duration::from_millis(500),
        }
    }
    pub fn configure(
        &mut self,
        max_restarts: u32,
        startup: Duration,
        stop: Duration,
        retry: Duration,
    ) {
        self.max_restarts = max_restarts;
        self.startup_timeout = startup;
        self.stop_timeout = stop;
        self.retry_delay = retry;
    }
    pub fn state(&self) -> &State {
        &self.state
    }
    pub fn start(&mut self) -> io::Result<()> {
        if self.child.is_some() {
            return Err(io::Error::new(
                io::ErrorKind::AlreadyExists,
                "engine running",
            ));
        }
        let mut cmd = Command::new(&self.binary);
        cmd.args(&self.args)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let mut child = OwnedEngine::spawn(&mut cmd)?;
        child.stop_timeout = self.stop_timeout;
        self.child = Some(child);
        self.started = Instant::now();
        self.state = State::Starting;
        Ok(())
    }
    pub fn poll(&mut self, ready: impl FnOnce() -> bool) {
        if matches!(self.state, State::Backoff) {
            if Instant::now() >= self.next_attempt {
                if let Err(e) = self.start() {
                    self.state = State::Failed(format!("spawn: {e}"));
                }
            }
            return;
        }
        let Some(child) = self.child.as_mut() else {
            return;
        };
        if let Some(message) = child.poll_terminal() {
            self.fail(message);
        } else if matches!(self.state, State::Starting) && ready() {
            self.state = State::Ready;
        } else if matches!(self.state, State::Starting)
            && self.started.elapsed() >= self.startup_timeout
        {
            self.fail("startup readiness timeout".into());
        }
    }
    fn fail(&mut self, reason: String) {
        self.stop_child();
        if self.attempts < self.max_restarts {
            self.attempts += 1;
            self.next_attempt = Instant::now() + self.retry_delay;
            self.state = State::Backoff;
        } else {
            self.state = State::Failed(reason);
        }
    }
    fn stop_child(&mut self) {
        if let Some(mut child) = self.child.take() {
            if let Err(error) = child.stop() {
                eprintln!("NuraBrowser owned engine cleanup: {error}");
            }
        }
    }
    pub fn stop(&mut self) {
        self.stop_child();
        self.state = State::Stopped;
    }
}
#[cfg(test)]
impl Drop for Supervisor {
    fn drop(&mut self) {
        self.stop();
    }
}
