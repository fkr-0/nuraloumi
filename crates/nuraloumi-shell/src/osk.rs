//! Optional, owned wvkbd-mobintl lifecycle. No shell, global process search, or input capture.
//! wvkbd-mobintl's upstream protocol uses SIGUSR1 hide and SIGUSR2 show.

use crate::config::OskConfig;
use std::io;
use std::process::{Child, Command, Stdio};

pub trait OskChild {
    fn exited(&mut self) -> io::Result<bool>;
    fn signal(&mut self, signal: i32) -> io::Result<()>;
    fn stop(&mut self);
}

pub trait OskRunner {
    type Process: OskChild;
    fn available(&self) -> bool;
    fn start(&mut self, height_px: u16) -> io::Result<Self::Process>;
}

pub struct NativeOskRunner;

pub struct NativeOskChild(Child);

fn orientation_heights(height_px: u16) -> [String; 4] {
    [
        "-H".into(),
        height_px.to_string(),
        "-L".into(),
        height_px.to_string(),
    ]
}

impl OskRunner for NativeOskRunner {
    type Process = NativeOskChild;

    fn available(&self) -> bool {
        use std::os::unix::fs::PermissionsExt;
        std::env::var_os("PATH").is_some_and(|path| {
            std::env::split_paths(&path).any(|dir| {
                let candidate = dir.join("wvkbd-mobintl");
                candidate
                    .metadata()
                    .is_ok_and(|meta| meta.is_file() && meta.permissions().mode() & 0o111 != 0)
            })
        })
    }

    fn start(&mut self, height_px: u16) -> io::Result<Self::Process> {
        // wvkbd selects -L on landscape outputs (SL101 is 1280x800).
        // Both orientations must respect the configured height.
        // Deliberately fixed executable and bounded argv: config is never a command.
        let child = Command::new("wvkbd-mobintl")
            .args(orientation_heights(height_px))
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()?;
        Ok(NativeOskChild(child))
    }
}

impl OskChild for NativeOskChild {
    fn exited(&mut self) -> io::Result<bool> {
        Ok(self.0.try_wait()?.is_some())
    }

    fn signal(&mut self, signal: i32) -> io::Result<()> {
        // This PID is owned by this controller, never found by name or pidfile.
        let result = unsafe { libc::kill(self.0.id() as libc::pid_t, signal) };
        if result == -1 {
            Err(io::Error::last_os_error())
        } else {
            Ok(())
        }
    }

    fn stop(&mut self) {
        if self.0.try_wait().ok().flatten().is_none() {
            let _ = self.signal(libc::SIGTERM);
            // Ensure only our child is terminated, even if it ignores SIGTERM.
            let _ = self.0.kill();
        }
        // After SIGKILL, waitpid reaps this exact owned child, not a process
        // found by executable name. This runs only on opt-out/shutdown.
        let _ = self.0.wait();
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OskState {
    Disabled,
    Hidden,
    Visible,
    Unavailable,
}

pub struct OskController<R: OskRunner> {
    runner: R,
    child: Option<R::Process>,
    visible: bool,
    last_error: Option<String>,
}

impl<R: OskRunner> OskController<R> {
    pub fn new(runner: R) -> Self {
        Self {
            runner,
            child: None,
            visible: false,
            last_error: None,
        }
    }

    pub fn state(&mut self, config: &OskConfig) -> OskState {
        if !config.enabled {
            return OskState::Disabled;
        }
        if let Some(child) = self.child.as_mut() {
            match child.exited() {
                Ok(false) => {
                    return if self.visible {
                        OskState::Visible
                    } else {
                        OskState::Hidden
                    }
                }
                Ok(true) => {
                    self.child = None;
                    self.visible = false;
                }
                Err(error) => {
                    self.last_error = Some(error.to_string());
                    return OskState::Unavailable;
                }
            }
        }
        if self.last_error.is_some() || !self.runner.available() {
            OskState::Unavailable
        } else {
            OskState::Hidden
        }
    }

    pub fn last_error(&self) -> Option<&str> {
        self.last_error.as_deref()
    }

    pub fn toggle(&mut self, config: &OskConfig) -> Result<OskState, String> {
        if !config.enabled {
            return Ok(OskState::Disabled);
        }
        let current = self.state(config);
        if current == OskState::Unavailable && self.child.is_some() {
            return Err(self
                .last_error
                .clone()
                .unwrap_or_else(|| "OSK unavailable".into()));
        }
        if let Some(child) = self.child.as_mut() {
            let show = !self.visible;
            let signal = if show { libc::SIGUSR2 } else { libc::SIGUSR1 };
            child.signal(signal).map_err(|error| {
                self.last_error = Some(format!("OSK signal failed: {error}"));
                self.last_error.clone().unwrap()
            })?;
            self.visible = show;
        } else {
            let child = self.runner.start(config.height_px).map_err(|error| {
                self.last_error = Some(format!("wvkbd-mobintl could not start: {error}"));
                self.last_error.clone().unwrap()
            })?;
            self.child = Some(child);
            self.visible = true;
        }
        self.last_error = None;
        Ok(if self.visible {
            OskState::Visible
        } else {
            OskState::Hidden
        })
    }

    pub fn shutdown(&mut self) {
        if let Some(mut child) = self.child.take() {
            child.stop();
        }
        self.visible = false;
    }
}

impl<R: OskRunner> Drop for OskController<R> {
    fn drop(&mut self) {
        self.shutdown();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn osk_orientation_height_is_identical_in_both_modes() {
        for height in [120, 280, 480] {
            assert_eq!(
                orientation_heights(height),
                [
                    "-H".into(),
                    height.to_string(),
                    "-L".into(),
                    height.to_string()
                ]
            );
        }
    }
    use std::cell::RefCell;
    use std::rc::Rc;

    #[derive(Default)]
    struct Trace {
        started: usize,
        signals: Vec<i32>,
        stopped: usize,
        exited: bool,
        fail: bool,
    }
    #[derive(Clone)]
    struct FakeRunner(Rc<RefCell<Trace>>);
    struct FakeChild(Rc<RefCell<Trace>>);
    impl OskRunner for FakeRunner {
        type Process = FakeChild;
        fn available(&self) -> bool {
            !self.0.borrow().fail
        }
        fn start(&mut self, _: u16) -> io::Result<Self::Process> {
            let mut state = self.0.borrow_mut();
            if state.fail {
                return Err(io::Error::new(io::ErrorKind::NotFound, "missing"));
            }
            state.started += 1;
            Ok(FakeChild(self.0.clone()))
        }
    }
    impl OskChild for FakeChild {
        fn exited(&mut self) -> io::Result<bool> {
            Ok(self.0.borrow().exited)
        }
        fn signal(&mut self, signal: i32) -> io::Result<()> {
            self.0.borrow_mut().signals.push(signal);
            Ok(())
        }
        fn stop(&mut self) {
            self.0.borrow_mut().stopped += 1;
        }
    }
    #[test]
    fn opt_in_toggle_reuses_only_owned_child() {
        let trace = Rc::new(RefCell::new(Trace::default()));
        let mut controller = OskController::new(FakeRunner(trace.clone()));
        let mut config = OskConfig::default();
        assert_eq!(controller.toggle(&config).unwrap(), OskState::Disabled);
        config.enabled = true;
        assert_eq!(controller.toggle(&config).unwrap(), OskState::Visible);
        assert_eq!(controller.toggle(&config).unwrap(), OskState::Hidden);
        assert_eq!(controller.toggle(&config).unwrap(), OskState::Visible);
        assert_eq!(trace.borrow().started, 1);
        assert_eq!(trace.borrow().signals, [libc::SIGUSR1, libc::SIGUSR2]);
        controller.shutdown();
        assert_eq!(trace.borrow().stopped, 1);
    }
    #[test]
    fn missing_binary_is_visible_error_and_retry_is_bounded() {
        let trace = Rc::new(RefCell::new(Trace {
            fail: true,
            ..Default::default()
        }));
        let mut controller = OskController::new(FakeRunner(trace.clone()));
        let config = OskConfig {
            enabled: true,
            ..Default::default()
        };
        assert!(controller.toggle(&config).is_err());
        assert_eq!(controller.state(&config), OskState::Unavailable);
        assert_eq!(trace.borrow().started, 0);
    }
    #[test]
    fn exited_process_can_be_started_again() {
        let trace = Rc::new(RefCell::new(Trace::default()));
        let mut controller = OskController::new(FakeRunner(trace.clone()));
        let config = OskConfig {
            enabled: true,
            ..Default::default()
        };
        controller.toggle(&config).unwrap();
        trace.borrow_mut().exited = true;
        assert_eq!(controller.state(&config), OskState::Hidden);
        trace.borrow_mut().exited = false;
        controller.toggle(&config).unwrap();
        assert_eq!(trace.borrow().started, 2);
    }
}
