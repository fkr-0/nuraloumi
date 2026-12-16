#[path = "../src/browser/supervisor.rs"]
mod supervisor;
use std::{fs, os::unix::fs::PermissionsExt, path::PathBuf, thread, time::Duration};
use supervisor::{OwnedEngine, Session, State, Supervisor};

fn fixture_dir() -> PathBuf {
    let path = std::env::temp_dir().join(format!(
        "nura-supervisor-{}-{:?}",
        std::process::id(),
        thread::current().id()
    ));
    fs::create_dir(&path).unwrap();
    fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).unwrap();
    path
}
fn shell(script: &str) -> Supervisor {
    Supervisor::new("/bin/sh".into(), vec!["-c".into(), script.into()])
}
#[test]
fn startup_is_not_success_without_authenticated_ready_signal() {
    let mut s = shell("sleep 10");
    s.configure(
        0,
        Duration::from_millis(100),
        Duration::from_millis(20),
        Duration::ZERO,
    );
    s.start().unwrap();
    assert_eq!(s.state(), &State::Starting);
    s.poll(|| false);
    assert_eq!(s.state(), &State::Starting);
    thread::sleep(Duration::from_millis(120));
    s.poll(|| false);
    assert!(matches!(s.state(), State::Failed(message) if message.contains("timeout")));
}
#[test]
fn ready_requires_probe_and_explicit_stop() {
    let mut s = shell("sleep 10");
    s.start().unwrap();
    s.poll(|| true);
    assert_eq!(s.state(), &State::Ready);
    s.stop();
    assert_eq!(s.state(), &State::Stopped);
}
#[test]
fn crash_is_bounded_and_observable() {
    let mut s = shell("exit 7");
    s.configure(
        1,
        Duration::from_secs(2),
        Duration::from_millis(10),
        Duration::ZERO,
    );
    s.start().unwrap();
    for _ in 0..60 {
        s.poll(|| false);
        if matches!(s.state(), State::Failed(_)) {
            break;
        }
        thread::sleep(Duration::from_millis(10));
    }
    assert!(matches!(s.state(), State::Failed(message) if message.contains("exited")));
}
fn owned(script: &str) -> OwnedEngine {
    let mut command = std::process::Command::new("/bin/sh");
    command.args(["-c", script]);
    OwnedEngine::spawn(&mut command).unwrap()
}

fn await_terminal(engine: &mut OwnedEngine) -> String {
    let start = std::time::Instant::now();
    loop {
        if let Some(message) = engine.poll_terminal() {
            return message;
        }
        assert!(
            start.elapsed() < Duration::from_secs(3),
            "child never exited"
        );
        thread::sleep(Duration::from_millis(5));
    }
}

#[test]
fn owned_normal_and_early_exit_report_actual_code() {
    for code in [0, 7, 137] {
        let mut engine = owned(&format!("exit {code}"));
        let terminal = await_terminal(&mut engine);
        assert!(
            terminal.contains(&format!("exit code {code}")),
            "{terminal}"
        );
        assert_eq!(engine.poll_terminal().as_deref(), Some(terminal.as_str()));
        engine.stop().unwrap();
        engine.stop().unwrap();
    }
}

#[test]
fn owned_exit_after_ready_reports_actual_signal() {
    use std::{
        io::Write,
        os::fd::OwnedFd,
        os::unix::net::UnixStream,
        process::{Command, Stdio},
    };
    let (mut trigger, input) = UnixStream::pair().unwrap();
    let mut command = Command::new("/bin/sh");
    command
        .args(["-c", "read line; kill -TERM $$"])
        .stdin(Stdio::from(OwnedFd::from(input)));
    let mut engine = OwnedEngine::spawn(&mut command).unwrap();
    // Stand-in for successful IPC readiness while the child remains alive.
    assert_eq!(engine.poll_terminal(), None);
    trigger.write_all(b"exit\n").unwrap();
    assert!(await_terminal(&mut engine).contains("signal 15"));
}

#[test]
fn cancellation_repeated_teardown_and_unrelated_child() {
    let mut unrelated = owned("exec sleep 30");
    let mut engine = owned("exec sleep 30");
    assert_eq!(engine.poll_terminal(), None);
    let start = std::time::Instant::now();
    engine.stop().unwrap();
    engine.stop().unwrap();
    assert!(start.elapsed() < Duration::from_secs(2));
    assert!(engine.poll_terminal().unwrap().contains("signal"));
    assert_eq!(unrelated.poll_terminal(), None);
    unrelated.stop().unwrap();
}

#[test]
fn unresponsive_engine_escalates_and_next_engine_can_start() {
    use std::{
        io::Read,
        os::fd::OwnedFd,
        os::unix::net::UnixStream,
        process::{Command, Stdio},
    };
    let (mut ready, output) = UnixStream::pair().unwrap();
    ready
        .set_read_timeout(Some(Duration::from_secs(3)))
        .unwrap();
    let mut command = Command::new("/bin/sh");
    command
        .args(["-c", "trap '' TERM; printf R; exec sleep 30"])
        .stdout(Stdio::from(OwnedFd::from(output)));
    let mut engine = OwnedEngine::spawn(&mut command).unwrap();
    drop(command);
    let mut byte = [0];
    ready.read_exact(&mut byte).unwrap();
    assert_eq!(&byte, b"R");
    engine.stop().unwrap();
    assert!(engine.poll_terminal().unwrap().contains("signal 9"));
    assert_eq!(ready.read(&mut byte).unwrap(), 0);

    let mut next = owned("exit 0");
    assert!(await_terminal(&mut next).contains("exit code 0"));
}

#[test]
fn normal_stop_allows_engine_to_drain_live_helper() {
    use std::{
        io::Read,
        os::fd::OwnedFd,
        os::unix::net::UnixStream,
        process::{Command, Stdio},
    };
    let dir = fixture_dir();
    let (mut ready, output) = UnixStream::pair().unwrap();
    ready
        .set_read_timeout(Some(Duration::from_secs(3)))
        .unwrap();
    let mut command = Command::new("/bin/sh");
    command
        .args([
            "-c",
            r#"
dir=$1
(
    trap 'exit 9' TERM
    : > "$dir/ready"
    while [ ! -f "$dir/drain" ]; do sleep 0.01; done
    : > "$dir/drained"
) &
helper=$!
trap '
    # Simulate the engine issuing a media-drain request during shutdown.
    sleep 0.1
    : > "$dir/drain"
    i=0
    while [ ! -f "$dir/drained" ] && [ "$i" -lt 30 ]; do
        sleep 0.01
        i=$((i+1))
    done
    if [ -f "$dir/drained" ]; then
        wait "$helper"
        exit $?
    fi
    exit 42
' TERM
while [ ! -f "$dir/ready" ]; do sleep 0.01; done
printf R
wait "$helper"
"#,
            "fixture",
        ])
        .arg(&dir)
        .stdout(Stdio::from(OwnedFd::from(output)));
    let mut engine = OwnedEngine::spawn(&mut command).unwrap();
    drop(command);
    let mut byte = [0];
    ready.read_exact(&mut byte).unwrap();
    assert_eq!(&byte, b"R");
    engine.stop().unwrap();
    let terminal = engine.poll_terminal().unwrap();
    let drained = dir.join("drained").is_file();
    fs::remove_dir_all(dir).unwrap();
    assert!(drained, "helper terminated before drain: {terminal}");
    assert!(terminal.contains("exit code 0"), "{terminal}");
}

#[test]
fn exited_leader_cleanup_closes_inherited_helper_stream() {
    use std::{
        io::{Read, Write},
        os::fd::OwnedFd,
        os::unix::net::UnixStream,
        process::{Command, Stdio},
    };
    let (mut observed, output) = UnixStream::pair().unwrap();
    observed
        .set_read_timeout(Some(Duration::from_secs(2)))
        .unwrap();
    let (mut trigger, input) = UnixStream::pair().unwrap();
    let mut command = Command::new("/bin/sh");
    command
        .args(["-c", "sleep 30 </dev/null & printf R; read line; exit 7"])
        .stdin(Stdio::from(OwnedFd::from(input)))
        .stdout(Stdio::from(OwnedFd::from(output)));
    let mut engine = OwnedEngine::spawn(&mut command).unwrap();
    drop(command);
    let mut ready = [0];
    observed.read_exact(&mut ready).unwrap();
    assert_eq!(&ready, b"R");
    assert_eq!(engine.poll_terminal(), None);
    trigger.write_all(b"exit\n").unwrap();
    trigger
        .set_read_timeout(Some(Duration::from_secs(2)))
        .unwrap();
    // The leader has closed its private input, but its helper still holds
    // stdout. This falsifies direct-child-only teardown before cleanup.
    assert_eq!(trigger.read(&mut ready).unwrap(), 0);
    observed
        .set_read_timeout(Some(Duration::from_millis(50)))
        .unwrap();
    assert!(
        matches!(observed.read(&mut ready), Err(e) if matches!(e.kind(), std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut))
    );
    observed
        .set_read_timeout(Some(Duration::from_secs(2)))
        .unwrap();
    assert!(await_terminal(&mut engine).contains("exit code 7"));
    // EOF proves that the helper no longer retains the inherited descriptor.
    assert_eq!(observed.read(&mut ready).unwrap(), 0);
    engine.stop().unwrap();
}

#[test]
fn restore_preserves_order_and_active_tab() {
    let dir = fixture_dir();
    let path = dir.join("session.json");
    let session = Session {
        tabs: vec![
            "https://example.org/a".into(),
            "https://example.org/b".into(),
            "about:blank".into(),
        ],
        active: 1,
    };
    session.save(&path).unwrap();
    assert_eq!(Session::load(&path).unwrap(), session);
    assert_eq!(
        fs::metadata(&path).unwrap().permissions().mode() & 0o777,
        0o600
    );
    fs::remove_file(path).unwrap();
    fs::remove_dir(dir).unwrap();
}
#[test]
fn malformed_session_fails_closed() {
    let dir = fixture_dir();
    let path = dir.join("session.json");
    fs::write(&path, r#"{"tabs":["javascript:alert(1)"],"active":0}"#).unwrap();
    assert!(Session::load(&path).is_err());
    fs::remove_file(path).unwrap();
    fs::remove_dir(dir).unwrap();
}

#[test]
fn remote_cli_uses_running_engine_without_wayland() {
    use std::{
        io::{BufRead, BufReader, Write},
        os::unix::net::UnixListener,
        process::Command,
    };

    let runtime = fixture_dir();
    let socket = runtime.join("nura-browser.sock");
    let listener = UnixListener::bind(&socket).unwrap();
    fs::set_permissions(&socket, fs::Permissions::from_mode(0o600)).unwrap();
    let child = || {
        let mut cli = Command::new(env!("CARGO_BIN_EXE_nuraloumi-browser"));
        cli.env("XDG_RUNTIME_DIR", &runtime)
            .env_remove("WAYLAND_DISPLAY")
            .arg("--remote");
        cli
    };
    assert_eq!(
        child()
            .args(["tab-select", "6"])
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );

    let worker = thread::spawn(move || {
        let (mut conn, _) = listener.accept().unwrap();
        let mut line = String::new();
        BufReader::new(&conn).read_line(&mut line).unwrap();
        let request: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(
            request,
            serde_json::json!({"command": "open", "argument": "https://example.org/"})
        );
        conn.write_all(b"{\"ok\":true,\"result\":{}}\n").unwrap();
    });
    let output = child()
        .args(["open", "https://example.org/"])
        .output()
        .unwrap();
    assert!(output.status.success(), "{:?}", output);
    let response: serde_json::Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(response, serde_json::json!({"ok": true, "result": {}}));
    worker.join().unwrap();

    fs::set_permissions(&socket, fs::Permissions::from_mode(0o666)).unwrap();
    let output = child().arg("uri").output().unwrap();
    assert_eq!(output.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&output.stderr).contains("unsafe"));
    fs::remove_file(socket).unwrap();
    fs::remove_dir(runtime).unwrap();
}
