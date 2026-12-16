//! Bounded, software-first activation of the *regular* NuraLoumi WPE bundle.
//!
//! The separate Debian/private-root `,browse` launcher is deliberately not
//! involved. Packaging/CI is responsible for qualifying the real ARM ELF and
//! dlopen closure; this code only owns process lifetime and IPC readiness.

#[path = "supervisor.rs"]
mod supervisor;

use super::{
    transport::{checked_backend_socket_path, checked_socket_path, Backend},
    BrowserRpc, NativeBrowser,
};
use serde_json::Value;
use std::{
    collections::BTreeSet,
    env, fs,
    io::ErrorKind,
    os::unix::fs::{FileTypeExt, MetadataExt, PermissionsExt},
    path::{Component, Path, PathBuf},
    process::{Command, Stdio},
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};

const SOIE_BUNDLE: &str = "/usr/libexec/nuraloumi/soie";
pub const REGULAR_BUNDLE: &str = "/usr/libexec/nuraloumi/browser";
const START_DEADLINE: Duration = Duration::from_secs(12);
const POLL: Duration = Duration::from_millis(50);

/// The process is killed only when we created it. Existing same-UID engines
/// are never adopted, killed, restarted or unlinked by this launcher.
pub struct EngineSession {
    owned: Option<supervisor::OwnedEngine>,
    soie_socket: Option<OwnedSocket>,
}

/// Only recorded after a successful RPC authenticated to our unreaped child.
/// Never remove a pre-existing, replaced, or ownership-ambiguous socket.
struct OwnedSocket {
    path: PathBuf,
    dev: u64,
    ino: u64,
}

impl OwnedSocket {
    fn record(path: &Path, observed: &fs::Metadata) -> Result<Self, String> {
        let identity = Self {
            path: path.to_owned(),
            dev: observed.dev(),
            ino: observed.ino(),
        };
        if !identity.matches_current() {
            return Err("Soie control socket changed during startup".into());
        }
        Ok(identity)
    }

    fn matches_current(&self) -> bool {
        fs::symlink_metadata(&self.path).is_ok_and(|meta| {
            meta.file_type().is_socket()
                && meta.uid() == unsafe { libc::geteuid() }
                && meta.permissions().mode() & 0o777 == 0o600
                && meta.dev() == self.dev
                && meta.ino() == self.ino
        })
    }

    fn remove(self) {
        if self.matches_current() {
            if let Err(error) = fs::remove_file(&self.path) {
                if error.kind() != ErrorKind::NotFound {
                    eprintln!("Soie owned socket cleanup: {error}");
                }
            }
        }
    }
}

impl EngineSession {
    fn new(owned: Option<supervisor::OwnedEngine>) -> Self {
        Self {
            owned,
            soie_socket: None,
        }
    }

    fn remove_reaped_socket(&mut self) {
        if self
            .owned
            .as_ref()
            .is_some_and(|child| child.child_pid().is_none())
        {
            if let Some(socket) = self.soie_socket.take() {
                socket.remove();
            }
        }
    }

    /// Existing attached engines are not owned and have no child status.
    /// An owned failure stays terminal for this chrome instance; after
    /// identity-checked cleanup, a new invocation can start a fresh engine.
    pub fn poll_terminal(&mut self) -> Option<String> {
        let terminal = self
            .owned
            .as_mut()
            .and_then(supervisor::OwnedEngine::poll_terminal);
        self.remove_reaped_socket();
        terminal
    }
}

impl Drop for EngineSession {
    fn drop(&mut self) {
        // Preserve the WPE guard's existing Drop path, which already owns
        // process-group teardown. Only Soie has socket cleanup here.
        if self.soie_socket.is_some() {
            if let Some(child) = self.owned.as_mut() {
                if let Err(error) = child.stop() {
                    eprintln!("Soie owned engine cleanup: {error}");
                }
            }
            self.remove_reaped_socket();
        }
    }
}

struct LaunchPlan {
    engine: PathBuf,
    helper_paths: String,
    library_paths: String,
    webprocess_dir: PathBuf,
}

fn regular_file(root: &Path, name: &str, executable: bool) -> Result<PathBuf, String> {
    let relative = Path::new(name);
    if name.is_empty()
        || !relative
            .components()
            .all(|part| matches!(part, Component::Normal(_)))
    {
        return Err("Unsafe browser runtime inventory path".into());
    }
    let mut current = root.to_path_buf();
    let mut parts = relative.components().peekable();
    while let Some(component) = parts.next() {
        current.push(component.as_os_str());
        let metadata = fs::symlink_metadata(&current)
            .map_err(|_| format!("Browser runtime file missing: {name}"))?;
        if metadata.file_type().is_symlink() {
            return Err(format!("Browser runtime path is a symlink: {name}"));
        }
        if metadata.permissions().mode() & 0o022 != 0 {
            return Err(format!("Browser runtime path has unsafe mode: {name}"));
        }
        if parts.peek().is_some() && !metadata.file_type().is_dir() {
            return Err(format!("Browser runtime parent is not a directory: {name}"));
        }
    }
    let metadata = fs::symlink_metadata(&current)
        .map_err(|_| format!("Browser runtime file missing: {name}"))?;
    if !metadata.file_type().is_file()
        || metadata.permissions().mode() & 0o022 != 0
        || (executable && metadata.permissions().mode() & 0o111 == 0)
    {
        return Err(format!("Browser runtime file has unsafe mode: {name}"));
    }
    Ok(current)
}

fn launch_plan(root: &Path) -> Result<LaunchPlan, String> {
    let metadata = fs::symlink_metadata(root)
        .map_err(|_| "Qualified regular NuraBrowser bundle is not installed")?;
    if !metadata.file_type().is_dir()
        || metadata.file_type().is_symlink()
        || metadata.permissions().mode() & 0o022 != 0
        || (!cfg!(test) && metadata.uid() != 0)
    {
        return Err("Browser bundle directory is not a trusted installation".into());
    }
    let document = regular_file(root, "runtime.json", false)?;
    let manifest: Value = serde_json::from_slice(
        &fs::read(document).map_err(|_| "Cannot read browser runtime manifest")?,
    )
    .map_err(|_| "Invalid browser runtime manifest")?;
    if manifest["schema"] != "nuraloumi-browser-runtime-v1" {
        return Err("Unqualified browser runtime schema".into());
    }
    let expected = [
        "sandbox",
        "instruction_closure",
        "dlopen_closure",
        "webprocess",
        "review",
    ];
    let qualifications = manifest["qualification"]
        .as_object()
        .ok_or("Browser runtime qualifications missing")?;
    if qualifications.len() != expected.len()
        || expected
            .iter()
            .any(|key| qualifications.get(*key) != Some(&Value::String("PASS".into())))
    {
        return Err("Browser runtime is not qualified for activation".into());
    }
    #[cfg(all(target_arch = "arm", target_env = "musl"))]
    if manifest["target"] != "armv7-unknown-linux-musleabihf" || manifest["abi"] != "musl" {
        return Err("Browser runtime targets the wrong ARMv7 libc".into());
    }
    #[cfg(all(target_arch = "arm", target_env = "gnu"))]
    if manifest["target"] != "armv7-unknown-linux-gnueabihf" || manifest["abi"] != "glibc" {
        return Err("Browser runtime targets the wrong ARMv7 libc".into());
    }
    let entries = manifest["files"]
        .as_array()
        .ok_or("Browser runtime file inventory missing")?;
    let mut engine = None;
    let mut webprocess_dir = None;
    let mut networkprocess_dir = None;
    let mut gpuprocess_dir = None;
    let mut helpers = BTreeSet::new();
    let mut libraries = BTreeSet::new();
    let mut names = BTreeSet::new();
    for entry in entries {
        let name = entry["path"]
            .as_str()
            .ok_or("Invalid browser runtime inventory path")?;
        let role = entry["role"]
            .as_str()
            .ok_or("Invalid browser runtime inventory role")?;
        if !names.insert(name.to_owned()) {
            return Err("Duplicate browser runtime inventory file".into());
        }
        match role {
            "engine" if name == "nurabrowser-core" && engine.is_none() => {
                engine = Some(regular_file(root, name, true)?);
            }
            "webprocess" if name.ends_with("/WPEWebProcess") && webprocess_dir.is_none() => {
                let file = regular_file(root, name, true)?;
                webprocess_dir = file.parent().map(Path::to_path_buf);
            }
            "networkprocess"
                if name.ends_with("/WPENetworkProcess") && networkprocess_dir.is_none() =>
            {
                let file = regular_file(root, name, true)?;
                networkprocess_dir = file.parent().map(Path::to_path_buf);
            }
            "gpuprocess" if name.ends_with("/WPEGPUProcess") && gpuprocess_dir.is_none() => {
                let file = regular_file(root, name, true)?;
                gpuprocess_dir = file.parent().map(Path::to_path_buf);
            }
            "bwrap" if name.ends_with("/bwrap") => {
                let file = regular_file(root, name, true)?;
                helpers.insert(
                    file.parent()
                        .ok_or("Invalid browser helper path")?
                        .to_path_buf(),
                );
            }
            "xdg-dbus-proxy" if name.ends_with("/xdg-dbus-proxy") => {
                let file = regular_file(root, name, true)?;
                helpers.insert(
                    file.parent()
                        .ok_or("Invalid browser helper path")?
                        .to_path_buf(),
                );
            }
            "library" | "module" => {
                let file = regular_file(root, name, false)?;
                libraries.insert(
                    file.parent()
                        .ok_or("Invalid browser library path")?
                        .to_path_buf(),
                );
            }
            "loader" => {
                regular_file(root, name, true)?;
            }
            "resource" => {
                // Match the producer's canonical relative inventory names.
                // Data resources must never extend executable or library paths.
                if name.split('/').any(|part| matches!(part, "" | "." | "..")) {
                    return Err("Unsafe browser resource inventory path".into());
                }
                let file = regular_file(root, name, false)?;
                let metadata = fs::symlink_metadata(file)
                    .map_err(|_| format!("Browser runtime resource missing: {name}"))?;
                if metadata.permissions().mode() & 0o111 != 0 {
                    return Err(format!(
                        "Browser runtime resource must not be executable: {name}"
                    ));
                }
            }
            _ => return Err("Unsupported or ambiguous browser runtime inventory role".into()),
        }
    }
    let engine = engine.ok_or("Browser engine missing from qualified bundle")?;
    let webprocess_dir = webprocess_dir.ok_or("Browser WebProcess missing")?;
    let networkprocess_dir = networkprocess_dir.ok_or("Browser NetworkProcess missing")?;
    if webprocess_dir != networkprocess_dir
        || gpuprocess_dir.is_some_and(|path| path != webprocess_dir)
    {
        return Err("Browser WPE processes are not in one compiled libexec directory".into());
    }
    if helpers.is_empty()
        || libraries.is_empty()
        || !entries.iter().any(|entry| entry["role"] == "bwrap")
        || !entries
            .iter()
            .any(|entry| entry["role"] == "xdg-dbus-proxy")
        || !entries.iter().any(|entry| entry["role"] == "loader")
    {
        return Err("Browser sandbox, loader or library closure missing".into());
    }
    let helper_paths = env::join_paths(helpers)
        .map_err(|_| "Unsafe browser helper path")?
        .to_string_lossy()
        .into_owned();
    let library_paths = env::join_paths(libraries)
        .map_err(|_| "Unsafe browser library path")?
        .to_string_lossy()
        .into_owned();
    Ok(LaunchPlan {
        engine,
        helper_paths,
        library_paths,
        webprocess_dir,
    })
}

fn wayland_socket(runtime: &Path, display: &str) -> Result<PathBuf, String> {
    let requested = Path::new(display);
    let path = if requested.is_absolute() {
        requested.to_path_buf()
    } else if !display.is_empty()
        && requested
            .components()
            .all(|part| matches!(part, Component::Normal(_)))
    {
        runtime.join(requested)
    } else {
        return Err("Unsafe WAYLAND_DISPLAY path".into());
    };
    let metadata = fs::symlink_metadata(&path)
        .map_err(|_| "NuraBrowser requires a running Wayland compositor")?;
    if !metadata.file_type().is_socket() || metadata.uid() != unsafe { libc::geteuid() } {
        return Err("Unsafe or foreign Wayland socket".into());
    }
    Ok(path)
}

// Only these explicit opt-ins may cross the sanitized regular-launch
// environment. Do not copy arbitrary WebKit, GStreamer or loader settings.
fn configure_lite_environment(
    command: &mut Command,
    lite: Option<&std::ffi::OsStr>,
    native_hls: Option<&std::ffi::OsStr>,
) {
    if lite == Some(std::ffi::OsStr::new("1")) {
        command.env("NURABROWSER_LITE_VIDEO", "1");
        if native_hls == Some(std::ffi::OsStr::new("1")) {
            command.env("WEBKIT_GST_ENABLE_HLS_SUPPORT", "1");
        }
    }
}

// A successful URI RPC is evidence only of IPC. The initial_load field is
// latched by the native engine, independently of the currently selected tab.
fn initial_load_status(reply: &Value) -> Result<bool, String> {
    match reply["initial_load"].as_str() {
        Some("finished") => Ok(true),
        Some("pending") => Ok(false),
        Some("failed") => Err("NuraBrowser initial page load failed".into()),
        _ => Err("NuraBrowser initial page readiness is unavailable".into()),
    }
}

fn check_starting_child(session: &mut EngineSession) -> Result<(), String> {
    if let Some(message) = session.poll_terminal() {
        return Err(format!("{message} before initial page readiness"));
    }
    Ok(())
}

// The startup deadline is measured outside the engine/GLib main loop. Keep
// at most one read-only URI probe in flight; even an unresponsive RPC cannot
// extend the caller's deadline. The owned engine is dropped on failure.
fn wait_for_initial_load(
    runtime: &Path,
    socket: &Path,
    session: &mut EngineSession,
    until: Instant,
    backend: Backend,
) -> Result<NativeBrowser, String> {
    let mut ipc_ready = false;
    let deadline_error = |ipc| {
        if ipc {
            "NuraBrowser initial page readiness deadline exceeded (IPC ready)"
        } else {
            "NuraBrowser engine IPC readiness deadline exceeded"
        }
    };
    loop {
        check_starting_child(session)?;
        if Instant::now() >= until {
            return Err(deadline_error(ipc_ready).into());
        }
        match fs::symlink_metadata(socket) {
            Ok(meta) => {
                if !meta.file_type().is_socket() {
                    return Err("Browser engine created an unsafe IPC socket".into());
                }
                if let Ok(mut client) = NativeBrowser::at_backend_runtime_dir(runtime, backend) {
                    if backend == Backend::Soie {
                        let pid = session
                            .owned
                            .as_ref()
                            .and_then(supervisor::OwnedEngine::child_pid)
                            .ok_or("Soie startup requires an owned child")?;
                        client.require_owned_peer(pid);
                    }
                    let (tx, rx) = mpsc::sync_channel(1);
                    let probe = thread::Builder::new()
                        .name("nura-startup-uri".into())
                        .spawn(move || {
                            let reply = client.request("uri", None);
                            let _ = tx.send((client, reply));
                        })
                        .map_err(|_| "Cannot start browser readiness probe")?;
                    let result = loop {
                        check_starting_child(session)?;
                        let remaining = until.saturating_duration_since(Instant::now());
                        if remaining.is_zero() {
                            return Err(deadline_error(ipc_ready).into());
                        }
                        match rx.recv_timeout(remaining.min(POLL)) {
                            Ok(value) => break Some(value),
                            Err(mpsc::RecvTimeoutError::Timeout) => continue,
                            Err(mpsc::RecvTimeoutError::Disconnected) => break None,
                        }
                    };
                    let _ = probe.join();
                    if backend == Backend::Soie && matches!(&result, Some((_, Ok(_)))) {
                        // The probe authenticated the still-owned child PID.
                        // Confirm the same inode is present before recording
                        // it for post-reap cleanup.
                        session.soie_socket = Some(OwnedSocket::record(socket, &meta)?);
                    }
                    check_starting_child(session)?;
                    if Instant::now() >= until {
                        return Err(deadline_error(ipc_ready).into());
                    }
                    if let Some((client, Ok(reply))) = result {
                        if !ipc_ready {
                            eprintln!("NuraBrowser: startup phase=ipc-ready");
                            ipc_ready = true;
                        }
                        if initial_load_status(&reply)? {
                            eprintln!("NuraBrowser: startup phase=initial-page-ready");
                            return Ok(client);
                        }
                    }
                }
            }
            Err(error) if error.kind() == ErrorKind::NotFound => {}
            Err(_) => return Err("Cannot inspect browser engine socket".into()),
        }
        thread::sleep(POLL.min(until.saturating_duration_since(Instant::now())));
    }
}

/// Connect to an existing private socket or start our packaged engine. Never
/// steal a pre-existing socket or start against an unsafe runtime directory.
pub fn connect_or_start(
    root: &Path,
    runtime: &Path,
    display: &str,
    deadline: Duration,
) -> Result<(NativeBrowser, EngineSession), String> {
    if env::var_os("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS").is_some()
        || env::var_os("WEBKIT_USE_SANDBOX").is_some_and(|value| value != "1")
    {
        return Err("WebKit sandbox disabling is forbidden".into());
    }
    let until = Instant::now()
        .checked_add(deadline)
        .ok_or("Invalid browser startup deadline")?;
    let plan = launch_plan(root)?;
    let socket = checked_socket_path(runtime)?;
    wayland_socket(runtime, display)?;
    match fs::symlink_metadata(&socket) {
        Ok(_) => {
            // Existing sessions are never adopted or killed. Preserve the
            // ordinary attach contract; this is not a new process startup.
            let mut client = NativeBrowser::at_runtime_dir(runtime)?;
            client.request("uri", None)?;
            eprintln!("NuraBrowser: existing engine IPC attached (not a startup qualification)");
            return Ok((client, EngineSession::new(None)));
        }
        Err(error) if error.kind() == ErrorKind::NotFound => {}
        Err(_) => return Err("Cannot inspect browser control socket".into()),
    }
    let mut command = Command::new(&plan.engine);
    command
        .arg("--platform=wayland")
        .env_clear()
        .env("XDG_RUNTIME_DIR", runtime)
        .env("WAYLAND_DISPLAY", display)
        .env("WPE_PLATFORM", "wayland")
        .env("WEBKIT_USE_SANDBOX", "1")
        // Search paths affect only our native engine and its children. They
        // must never reach NuraLoumi's Cairo shell or private VDE/GStreamer.
        .env("LD_LIBRARY_PATH", &plan.library_paths)
        // Upstream release WebKit normally uses compiled PKGLIBEXECDIR;
        // this override helps developer builds but is not proof of layout.
        .env("WEBKIT_EXEC_PATH", &plan.webprocess_dir)
        .env("PATH", format!("{}:/usr/bin:/bin", plan.helper_paths))
        .env("LIBGL_ALWAYS_SOFTWARE", "1")
        .env("GALLIUM_DRIVER", "softpipe")
        .env("MESA_LOADER_DRIVER_OVERRIDE", "swrast")
        .stdin(Stdio::null());
    for key in [
        "HOME",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
        "XDG_STATE_HOME",
        "XDG_DATA_HOME",
        "DBUS_SESSION_BUS_ADDRESS",
        "LANG",
        "LC_ALL",
    ] {
        if let Some(value) = env::var_os(key) {
            command.env(key, value);
        }
    }
    configure_lite_environment(
        &mut command,
        env::var_os("NURABROWSER_LITE_VIDEO").as_deref(),
        env::var_os("WEBKIT_GST_ENABLE_HLS_SUPPORT").as_deref(),
    );
    if Instant::now() >= until {
        return Err("NuraBrowser startup deadline exceeded before spawn".into());
    }
    eprintln!("NuraBrowser: startup phase=spawn");
    let child = supervisor::OwnedEngine::spawn(&mut command)
        .map_err(|_| "Could not start qualified native NuraBrowser engine")?;
    let mut session = EngineSession::new(Some(child));
    let client = wait_for_initial_load(runtime, &socket, &mut session, until, Backend::Wpe)?;
    Ok((client, session))
}

// This optional install is independent of the qualified WPE manifest and
// its helpers. Do not select it automatically, or inherit WPE/loader settings.
// Explicit same-user development mode. Never used for the installed backend.
fn validate_private_soie_dir(root: &Path) -> Result<(), String> {
    let uid = unsafe { libc::geteuid() };
    if uid == 0 || !root.is_absolute() || root == Path::new("/") {
        return Err("Private Soie requires an absolute non-root user directory".into());
    }
    if fs::canonicalize(root).ok().as_deref() != Some(root) {
        return Err("Private Soie directory must be canonical".into());
    }
    for path in root.ancestors() {
        let m = fs::symlink_metadata(path).map_err(|_| "Cannot inspect private Soie path")?;
        let mode = m.permissions().mode();
        if !m.is_dir()
            || (m.uid() != uid && m.uid() != 0)
            || (mode & 0o022 != 0 && !(m.uid() == 0 && mode & 0o1000 != 0 && path != root))
            || (path == root && (m.uid() != uid || mode & 0o777 != 0o700))
        {
            return Err("Untrusted private Soie directory".into());
        }
    }
    Ok(())
}

fn private_soie_engine(root: &Path) -> Result<PathBuf, String> {
    validate_private_soie_dir(root)?;
    let engine = regular_file(root, "nurasoie-core", true)?;
    let m = fs::symlink_metadata(&engine).map_err(|_| "Cannot inspect private Soie engine")?;
    if m.uid() != unsafe { libc::geteuid() } || m.permissions().mode() & 0o6000 != 0 {
        return Err("Untrusted private Soie engine".into());
    }
    Ok(engine)
}

fn connect_or_start_soie(
    root: &Path,
    runtime: &Path,
    display: &str,
) -> Result<(NativeBrowser, EngineSession), String> {
    let metadata = fs::symlink_metadata(root).map_err(|_| "Soie backend is not installed")?;
    if !metadata.is_dir() || metadata.uid() != 0 || metadata.permissions().mode() & 0o022 != 0 {
        return Err("Untrusted Soie installation directory".into());
    }
    let engine = regular_file(root, "nurasoie-core", true)?;
    if fs::metadata(&engine)
        .map_err(|_| "Cannot inspect Soie engine")?
        .uid()
        != 0
    {
        return Err("Untrusted Soie engine owner".into());
    }
    start_soie_engine(&engine, runtime, display, false)
}

fn start_soie_engine(
    engine: &Path,
    runtime: &Path,
    display: &str,
    private: bool,
) -> Result<(NativeBrowser, EngineSession), String> {
    if private {
        validate_private_soie_dir(runtime)?;
        if !Path::new(display).is_absolute() {
            return Err("Private Soie needs an absolute Wayland socket path".into());
        }
    }
    let socket = checked_backend_socket_path(runtime, Backend::Soie)?;
    wayland_socket(runtime, display)?;
    let identify = |client: &mut NativeBrowser| -> Result<(), String> {
        let caps = client.request("capabilities", None)?;
        if caps["backend"] != "soie" || caps["protocol"] != 1 || caps["wayland"] != true {
            return Err("Unexpected Soie backend protocol".into());
        }
        Ok(())
    };
    match fs::symlink_metadata(&socket) {
        Ok(_) if private => return Err("Private Soie runtime is already occupied".into()),
        Ok(_) => {
            let mut client = NativeBrowser::at_backend_runtime_dir(runtime, Backend::Soie)?;
            identify(&mut client)?;
            client.request("uri", None)?;
            return Ok((client, EngineSession::new(None)));
        }
        Err(error) if error.kind() == ErrorKind::NotFound => {}
        Err(_) => return Err("Cannot inspect Soie socket".into()),
    }
    let mut command = Command::new(engine);
    command
        .env_clear()
        .env("XDG_RUNTIME_DIR", runtime)
        .env("WAYLAND_DISPLAY", display)
        .env("PATH", "/usr/bin:/bin")
        .env("LANG", "C.UTF-8")
        .stdin(Stdio::null());
    let child =
        supervisor::OwnedEngine::spawn(&mut command).map_err(|_| "Could not start Soie backend")?;
    let mut session = EngineSession::new(Some(child));
    let mut client = wait_for_initial_load(
        runtime,
        &socket,
        &mut session,
        Instant::now() + START_DEADLINE,
        Backend::Soie,
    )?;
    identify(&mut client)?;
    Ok((client, session))
}

pub fn connect_or_start_default() -> Result<(NativeBrowser, EngineSession), String> {
    let runtime = env::var_os("XDG_RUNTIME_DIR")
        .filter(|value| !value.is_empty())
        .ok_or("XDG_RUNTIME_DIR required for native NuraBrowser")?;
    let display = env::var("WAYLAND_DISPLAY")
        .map_err(|_| "WAYLAND_DISPLAY required for native NuraBrowser")?;
    if Backend::parse(env::var_os("NURABROWSER_BACKEND").as_deref())? == Backend::Soie {
        if let Some(root) = env::var_os("NURABROWSER_SOIE_PRIVATE_ROOT") {
            let engine = private_soie_engine(Path::new(&root))?;
            return start_soie_engine(&engine, Path::new(&runtime), &display, true);
        }
        return connect_or_start_soie(Path::new(SOIE_BUNDLE), Path::new(&runtime), &display);
    }
    connect_or_start(
        Path::new(REGULAR_BUNDLE),
        Path::new(&runtime),
        &display,
        START_DEADLINE,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        io::{Read, Write},
        os::unix::{fs::PermissionsExt, net::UnixListener},
        time::{SystemTime, UNIX_EPOCH},
    };

    struct TemporaryTree(PathBuf);

    impl TemporaryTree {
        fn new() -> Self {
            let unique = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos();
            let path = env::temp_dir().join(format!(
                "nuraloumi-browser-activation-{}-{unique}",
                std::process::id()
            ));
            fs::create_dir(&path).unwrap();
            fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
            Self(path)
        }

        fn directory(&self, name: &str) -> PathBuf {
            let path = self.0.join(name);
            fs::create_dir(&path).unwrap();
            fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
            path
        }
    }

    impl Drop for TemporaryTree {
        fn drop(&mut self) {
            fs::remove_dir_all(&self.0).unwrap();
        }
    }

    fn fixture_bundle(root: &Path) {
        let files = [
            ("nurabrowser-core", "engine", true),
            ("libexec/WPEWebProcess", "webprocess", true),
            ("libexec/WPENetworkProcess", "networkprocess", true),
            ("bin/bwrap", "bwrap", true),
            ("bin/xdg-dbus-proxy", "xdg-dbus-proxy", true),
            ("lib/ld-musl-armhf.so.1", "loader", true),
            ("lib/libWPE.so", "library", false),
            ("lib/wpe-platform.so", "module", false),
        ];
        let mut inventory = Vec::new();
        for (path, role, executable) in files {
            let target = root.join(path);
            if let Some(parent) = target.parent() {
                fs::create_dir_all(parent).unwrap();
                fs::set_permissions(parent, fs::Permissions::from_mode(0o755)).unwrap();
            }
            fs::write(&target, b"synthetic fixture, not an ELF").unwrap();
            fs::set_permissions(
                &target,
                fs::Permissions::from_mode(if executable { 0o755 } else { 0o644 }),
            )
            .unwrap();
            inventory.push(serde_json::json!({"path":path,"role":role,"sha256":"0".repeat(64)}));
        }
        fs::write(
            root.join("runtime.json"),
            serde_json::to_vec(&serde_json::json!({
                "schema":"nuraloumi-browser-runtime-v1",
                "target":"armv7-unknown-linux-musleabihf",
                "abi":"musl",
                "source_sha":"a".repeat(64),
                "producer_revision":"b".repeat(64),
                "qualification":{
                    "sandbox":"PASS", "instruction_closure":"PASS",
                    "dlopen_closure":"PASS", "webprocess":"PASS", "review":"PASS"
                },
                "files":inventory
            }))
            .unwrap(),
        )
        .unwrap();
    }

    #[test]
    fn activation_requires_complete_qualified_manifest_and_safe_paths() {
        let temp = TemporaryTree::new();
        let root = temp.directory("bundle");
        assert!(launch_plan(&root).is_err());
        fixture_bundle(&root);
        let plan = launch_plan(&root).unwrap();
        assert_eq!(plan.engine, root.join("nurabrowser-core"));
        assert!(regular_file(&root, "../escape", true).is_err());
        assert!(regular_file(&root, "/etc/passwd", false).is_err());
        fs::set_permissions(root.join("bin"), fs::Permissions::from_mode(0o777)).unwrap();
        assert!(launch_plan(&root).is_err());
        fs::set_permissions(root.join("bin"), fs::Permissions::from_mode(0o755)).unwrap();
        let mut manifest: Value =
            serde_json::from_slice(&fs::read(root.join("runtime.json")).unwrap()).unwrap();
        manifest["files"]
            .as_array_mut()
            .unwrap()
            .retain(|entry| entry["role"] != "networkprocess");
        fs::write(
            root.join("runtime.json"),
            serde_json::to_vec(&manifest).unwrap(),
        )
        .unwrap();
        assert!(launch_plan(&root).is_err());
        fixture_bundle(&root);
        manifest = serde_json::from_slice(&fs::read(root.join("runtime.json")).unwrap()).unwrap();
        manifest["qualification"]["sandbox"] = Value::String("UNVERIFIED".into());
        fs::write(
            root.join("runtime.json"),
            serde_json::to_vec(&manifest).unwrap(),
        )
        .unwrap();
        assert!(launch_plan(&root).is_err());
    }

    // Synthetic inventory only: no installed runtime or qualification receipt.
    fn append_resource(root: &Path, name: &str, role: &str) {
        let path = root.join("runtime.json");
        let mut manifest: Value = serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
        manifest["files"]
            .as_array_mut()
            .unwrap()
            .push(serde_json::json!({"path":name,"role":role,"sha256":"0".repeat(64)}));
        fs::write(path, serde_json::to_vec(&manifest).unwrap()).unwrap();
    }

    #[test]
    fn resource_inventory_does_not_change_launch_paths() {
        let temp = TemporaryTree::new();
        let root = temp.directory("bundle");
        fixture_bundle(&root);
        let before = launch_plan(&root).unwrap();
        let resource = root.join("share/wpe/data.bin");
        fs::create_dir_all(resource.parent().unwrap()).unwrap();
        for dir in [root.join("share"), root.join("share/wpe")] {
            fs::set_permissions(dir, fs::Permissions::from_mode(0o755)).unwrap();
        }
        fs::write(&resource, b"ordinary test data").unwrap();
        fs::set_permissions(&resource, fs::Permissions::from_mode(0o644)).unwrap();
        append_resource(&root, "share/wpe/data.bin", "resource");
        let after = launch_plan(&root).unwrap();
        assert_eq!(before.engine, after.engine);
        assert_eq!(before.helper_paths, after.helper_paths);
        assert_eq!(before.library_paths, after.library_paths);
        assert_eq!(before.webprocess_dir, after.webprocess_dir);
    }

    #[test]
    fn resource_inventory_rejects_invalid_entries() {
        for case in [
            "missing",
            "executable",
            "writable",
            "symlink",
            "directory",
            "traversal",
            "duplicate",
            "alias_slash",
            "alias_dot",
            "unknown",
        ] {
            let temp = TemporaryTree::new();
            let root = temp.directory("bundle");
            fixture_bundle(&root);
            let dir = root.join("share");
            fs::create_dir(&dir).unwrap();
            fs::set_permissions(&dir, fs::Permissions::from_mode(0o755)).unwrap();
            let file = dir.join("data.bin");
            let mut name = "share/data.bin";
            let mut role = "resource";
            match case {
                "missing" => {}
                "symlink" => std::os::unix::fs::symlink(root.join("lib/libWPE.so"), &file).unwrap(),
                "directory" => fs::create_dir(&file).unwrap(),
                "traversal" => name = "share/../lib/libWPE.so",
                "duplicate" => name = "lib/libWPE.so",
                _ => {
                    fs::write(&file, b"ordinary test data").unwrap();
                    let mode = match case {
                        "executable" => 0o755,
                        "writable" => 0o666,
                        _ => 0o644,
                    };
                    fs::set_permissions(&file, fs::Permissions::from_mode(mode)).unwrap();
                    match case {
                        "unknown" => role = "unknown",
                        "alias_slash" => name = "share//data.bin",
                        "alias_dot" => name = "share/./data.bin",
                        _ => {}
                    }
                }
            }
            append_resource(&root, name, role);
            let expected = match case {
                "missing" => "Browser runtime file missing:",
                "executable" => "Browser runtime resource must not be executable:",
                "writable" | "directory" => "Browser runtime",
                "symlink" => "Browser runtime path is a symlink:",
                "traversal" | "alias_slash" | "alias_dot" => {
                    "Unsafe browser resource inventory path"
                }
                "duplicate" => "Duplicate browser runtime inventory file",
                "unknown" => "Unsupported or ambiguous browser runtime inventory role",
                _ => unreachable!(),
            };
            let error = launch_plan(&root).err().unwrap();
            assert!(error.starts_with(expected), "{case}: {error}");
        }
    }

    #[test]
    fn lite_environment_is_explicit_and_scoped() {
        use std::ffi::OsStr;
        for (lite, hls, expected) in [
            (None, None, vec![]),
            (None, Some("1"), vec![]),
            (Some("0"), Some("1"), vec![]),
            (Some("true"), Some("1"), vec![]),
            (Some("1"), None, vec![("NURABROWSER_LITE_VIDEO", "1")]),
            (Some("1"), Some("0"), vec![("NURABROWSER_LITE_VIDEO", "1")]),
            (
                Some("1"),
                Some("1"),
                vec![
                    ("NURABROWSER_LITE_VIDEO", "1"),
                    ("WEBKIT_GST_ENABLE_HLS_SUPPORT", "1"),
                ],
            ),
        ] {
            let mut command = Command::new("nurabrowser-core");
            command.env_clear();
            configure_lite_environment(&mut command, lite.map(OsStr::new), hls.map(OsStr::new));
            let actual: Vec<_> = command
                .get_envs()
                .map(|(key, value)| (key.to_str().unwrap(), value.unwrap().to_str().unwrap()))
                .collect();
            assert_eq!(actual, expected);
        }
    }

    fn readiness_listener(runtime: &Path) -> (PathBuf, UnixListener) {
        let socket = checked_socket_path(runtime).unwrap();
        let listener = UnixListener::bind(&socket).unwrap();
        fs::set_permissions(&socket, fs::Permissions::from_mode(0o600)).unwrap();
        (socket, listener)
    }

    fn reply_status(listener: &UnixListener, status: &str) {
        let (mut conn, _) = listener.accept().unwrap();
        let mut request = [0_u8; 256];
        let count = conn.read(&mut request).unwrap();
        assert!(std::str::from_utf8(&request[..count])
            .unwrap()
            .contains("\"uri\""));
        writeln!(
            conn,
            "{}",
            serde_json::json!({"ok": true, "result": {"uri": "about:blank", "initial_load": status}})
        )
        .unwrap();
    }

    #[test]
    fn private_soie_engine_rejects_unsafe_paths() {
        let temp = TemporaryTree::new();
        let root = temp.directory("private");
        let engine = root.join("nurasoie-core");
        fs::write(&engine, b"fixture").unwrap();
        fs::set_permissions(&engine, fs::Permissions::from_mode(0o700)).unwrap();
        assert!(private_soie_engine(Path::new("relative")).is_err());
        if unsafe { libc::geteuid() } == 0 {
            assert!(private_soie_engine(&root).is_err());
            return;
        }
        assert_eq!(private_soie_engine(&root).unwrap(), engine);
        fs::set_permissions(&root, fs::Permissions::from_mode(0o770)).unwrap();
        assert!(private_soie_engine(&root).is_err());
        fs::set_permissions(&root, fs::Permissions::from_mode(0o700)).unwrap();
        fs::set_permissions(&engine, fs::Permissions::from_mode(0o720)).unwrap();
        assert!(private_soie_engine(&root).is_err());
        fs::remove_file(&engine).unwrap();
        std::os::unix::fs::symlink("/bin/sh", &engine).unwrap();
        assert!(private_soie_engine(&root).is_err());
        let alias = temp.0.join("alias");
        std::os::unix::fs::symlink(&root, &alias).unwrap();
        assert!(private_soie_engine(&alias).is_err());
    }

    #[test]
    fn soie_socket_cleanup_refuses_replaced_socket() {
        let temp = TemporaryTree::new();
        let runtime = temp.directory("runtime");
        let socket = checked_backend_socket_path(&runtime, Backend::Soie).unwrap();
        let original = UnixListener::bind(&socket).unwrap();
        fs::set_permissions(&socket, fs::Permissions::from_mode(0o600)).unwrap();
        let identity =
            OwnedSocket::record(&socket, &fs::symlink_metadata(&socket).unwrap()).unwrap();
        fs::remove_file(&socket).unwrap();
        let replacement = UnixListener::bind(&socket).unwrap();
        fs::set_permissions(&socket, fs::Permissions::from_mode(0o600)).unwrap();
        identity.remove();
        assert!(socket.exists());
        drop(original);
        drop(replacement);
        let identity =
            OwnedSocket::record(&socket, &fs::symlink_metadata(&socket).unwrap()).unwrap();
        identity.remove();
        assert!(!socket.exists());
    }

    /// Deliberately opt-in: the container must supply the actual installed
    /// Soie binary and a disposable compositor, never the active desktop.
    #[test]
    #[ignore = "requires a real Soie installation and isolated Wayland compositor"]
    fn soie_real_owned_relaunch() {
        assert_eq!(env::var("NURASOIE_ISOLATED_TEST").as_deref(), Ok("1"));
        let runtime = PathBuf::from(env::var_os("XDG_RUNTIME_DIR").unwrap());
        let display = env::var("WAYLAND_DISPLAY").unwrap();
        let path = checked_backend_socket_path(&runtime, Backend::Soie).unwrap();
        assert!(!path.exists());
        let (mut rpc, mut session) =
            connect_or_start_soie(Path::new(SOIE_BUNDLE), &runtime, &display).unwrap();
        assert_eq!(rpc.request("capabilities", None).unwrap()["wayland"], true);
        assert_eq!(rpc.request("uri", None).unwrap()["uri"], "about:blank");
        let pid = session.owned.as_ref().unwrap().child_pid().unwrap();
        assert_eq!(unsafe { libc::kill(pid as libc::pid_t, libc::SIGKILL) }, 0);
        let deadline = Instant::now() + Duration::from_secs(3);
        loop {
            if let Some(message) = session.poll_terminal() {
                assert!(message.contains("signal 9"), "{message}");
                break;
            }
            assert!(Instant::now() < deadline);
            thread::sleep(POLL);
        }
        assert!(!path.exists(), "authenticated owned socket survived reap");
        drop(session);
        let (mut rpc, session) =
            connect_or_start_soie(Path::new(SOIE_BUNDLE), &runtime, &display).unwrap();
        assert_eq!(rpc.request("uri", None).unwrap()["uri"], "about:blank");
        assert_eq!(
            rpc.request("tabs", None).unwrap()["tabs"]
                .as_array()
                .unwrap()
                .len(),
            1
        );
        drop(rpc);
        drop(session);
        assert!(!path.exists());
    }

    #[test]
    fn startup_waits_for_initial_load_not_first_uri_reply() {
        let temp = TemporaryTree::new();
        let runtime = temp.directory("runtime");
        let (socket, listener) = readiness_listener(&runtime);
        let worker = thread::spawn(move || {
            reply_status(&listener, "pending");
            reply_status(&listener, "finished");
        });
        let mut session = EngineSession::new(None);
        assert!(wait_for_initial_load(
            &runtime,
            &socket,
            &mut session,
            Instant::now() + Duration::from_secs(2),
            Backend::Wpe,
        )
        .is_ok());
        worker.join().unwrap();
    }

    #[test]
    fn startup_rejects_failed_and_legacy_load_status() {
        assert!(initial_load_status(&serde_json::json!({"uri": "about:blank"})).is_err());
        let temp = TemporaryTree::new();
        let runtime = temp.directory("runtime");
        let (socket, listener) = readiness_listener(&runtime);
        let worker = thread::spawn(move || {
            reply_status(&listener, "pending");
            reply_status(&listener, "failed");
        });
        let mut session = EngineSession::new(None);
        let result = wait_for_initial_load(
            &runtime,
            &socket,
            &mut session,
            Instant::now() + Duration::from_secs(2),
            Backend::Wpe,
        );
        assert_eq!(
            result.err().unwrap(),
            "NuraBrowser initial page load failed"
        );
        worker.join().unwrap();
    }

    #[test]
    fn startup_outer_deadline_bounds_stalled_rpc() {
        let temp = TemporaryTree::new();
        let runtime = temp.directory("runtime");
        let (socket, listener) = readiness_listener(&runtime);
        let worker = thread::spawn(move || {
            reply_status(&listener, "pending");
            let (mut conn, _) = listener.accept().unwrap();
            let mut request = [0_u8; 256];
            let _ = conn.read(&mut request).unwrap();
            thread::sleep(Duration::from_millis(700));
        });
        let mut session = EngineSession::new(None);
        let started = Instant::now();
        let result = wait_for_initial_load(
            &runtime,
            &socket,
            &mut session,
            started + Duration::from_millis(220),
            Backend::Wpe,
        );
        assert_eq!(
            result.err().unwrap(),
            "NuraBrowser initial page readiness deadline exceeded (IPC ready)"
        );
        assert!(started.elapsed() < Duration::from_millis(600));
        worker.join().unwrap();
    }

    #[test]
    fn startup_observes_owned_child_exit_before_page_ready() {
        let temp = TemporaryTree::new();
        let runtime = temp.directory("runtime");
        let socket = checked_socket_path(&runtime).unwrap();
        let child =
            supervisor::OwnedEngine::spawn(Command::new("/bin/sh").args(["-c", "exit 7"])).unwrap();
        let mut session = EngineSession::new(Some(child));
        let result = wait_for_initial_load(
            &runtime,
            &socket,
            &mut session,
            Instant::now() + Duration::from_secs(2),
            Backend::Wpe,
        );
        assert!(result.err().unwrap().contains("exit code 7"));
    }

    #[test]
    fn owned_session_reports_exit_after_initial_ipc_readiness() {
        use std::{os::fd::OwnedFd, os::unix::net::UnixStream};
        let temp = TemporaryTree::new();
        let runtime = temp.directory("runtime");
        let (socket, listener) = readiness_listener(&runtime);
        let worker = thread::spawn(move || {
            reply_status(&listener, "pending");
            reply_status(&listener, "finished");
        });
        let (mut trigger, input) = UnixStream::pair().unwrap();
        let mut command = Command::new("/bin/sh");
        command
            .args(["-c", "read line; exit 7"])
            .stdin(Stdio::from(OwnedFd::from(input)));
        let child = supervisor::OwnedEngine::spawn(&mut command).unwrap();
        drop(command);
        let mut session = EngineSession::new(Some(child));
        let _client = wait_for_initial_load(
            &runtime,
            &socket,
            &mut session,
            Instant::now() + Duration::from_secs(2),
            Backend::Wpe,
        )
        .unwrap();
        worker.join().unwrap();
        assert_eq!(session.poll_terminal(), None);
        trigger.write_all(b"exit\n").unwrap();
        let until = Instant::now() + Duration::from_secs(3);
        let terminal = loop {
            if let Some(message) = session.poll_terminal() {
                break message;
            }
            assert!(
                Instant::now() < until,
                "terminal child status not surfaced by activation adapter"
            );
            thread::sleep(POLL);
        };
        assert_eq!(terminal, "NuraBrowser engine exited (exit code 7)");
        assert_eq!(session.poll_terminal().as_deref(), Some(terminal.as_str()));
        assert_eq!(EngineSession::new(None).poll_terminal(), None);
    }

    #[test]
    fn activation_attaches_only_to_private_same_uid_ipc() {
        let temp = TemporaryTree::new();
        let root = temp.directory("bundle");
        fixture_bundle(&root);
        let runtime = temp.directory("runtime");
        assert!(connect_or_start(&root, &runtime, "missing-wayland", POLL).is_err());
        let _wayland = UnixListener::bind(runtime.join("wayland-0")).unwrap();
        let socket = checked_socket_path(&runtime).unwrap();
        let listener = UnixListener::bind(&socket).unwrap();
        fs::set_permissions(&socket, fs::Permissions::from_mode(0o600)).unwrap();
        let worker = thread::spawn(move || {
            let (mut conn, _) = listener.accept().unwrap();
            let mut request = [0_u8; 256];
            let len = conn.read(&mut request).unwrap();
            assert!(std::str::from_utf8(&request[..len])
                .unwrap()
                .contains("\"uri\""));
            conn.write_all(b"{\"ok\":true,\"result\":{\"uri\":\"about:blank\"}}\n")
                .unwrap();
        });
        let (mut browser, session) = connect_or_start(&root, &runtime, "wayland-0", POLL).unwrap();
        worker.join().unwrap();
        assert!(session.owned.is_none());
        assert_eq!(
            browser.request("uri", None).unwrap_err(),
            "Cannot connect to local browser engine"
        );
    }
}
