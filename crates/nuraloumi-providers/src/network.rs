use crate::command::{CommandLimits, CommandRunner, CommandSpec};
use crate::common::{timestamp_ms, ActionProvider, ActionResult, Health, Provider, SnapshotMeta};
use crate::error::ProviderError;
use std::fs;
use std::os::unix::net::UnixDatagram;
use std::path::{Path, PathBuf};
use std::time::Duration;

const SNAPSHOT_LIMITS: CommandLimits = CommandLimits::new(Duration::from_secs(3), 32 * 1024);
const ACTION_LIMITS: CommandLimits = CommandLimits::new(Duration::from_secs(12), 16 * 1024);

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WifiNetwork {
    pub ssid: String,
    pub signal_percent: Option<u8>,
    pub secured: bool,
    pub connected: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NetworkSnapshot {
    pub meta: SnapshotMeta,
    pub radio_enabled: Option<bool>,
    pub connected: bool,
    pub interface: Option<String>,
    pub ssid: Option<String>,
    pub signal_percent: Option<u8>,
    pub networks: Vec<WifiNetwork>,
    pub issues: Vec<String>,
}

impl NetworkSnapshot {
    pub(crate) fn unavailable(timestamp: u64, issue: String) -> Self {
        Self {
            meta: SnapshotMeta::new(timestamp, Health::Unavailable, false, "nmcli"),
            radio_enabled: None,
            connected: false,
            interface: None,
            ssid: None,
            signal_percent: None,
            networks: Vec::new(),
            issues: vec![issue],
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NetworkAction {
    Radio(bool),
    ToggleRadio,
    Rescan {
        interface: Option<String>,
    },
    Connect {
        ssid: String,
        interface: Option<String>,
    },
}

pub struct NetworkProvider<R> {
    runner: R,
    timestamp_override: Option<u64>,
    sysfs_net_root: PathBuf,
    wpa_ctrl_dirs: Vec<PathBuf>,
}

impl<R> NetworkProvider<R> {
    pub fn new(runner: R) -> Self {
        Self {
            runner,
            timestamp_override: None,
            sysfs_net_root: PathBuf::from("/sys/class/net"),
            wpa_ctrl_dirs: vec![
                PathBuf::from("/run/wpa_supplicant"),
                PathBuf::from("/var/run/wpa_supplicant"),
            ],
        }
    }

    /// Replace the wpa_supplicant control-socket directory used by the
    /// no-NetworkManager fallback (fixtures only).
    pub fn with_wpa_ctrl_dir(mut self, dir: impl Into<PathBuf>) -> Self {
        self.wpa_ctrl_dirs = vec![dir.into()];
        self
    }

    /// Replace the kernel network-class directory used when `nmcli` cannot
    /// answer (fixtures only).
    pub fn with_sysfs_net_root(mut self, root: impl Into<PathBuf>) -> Self {
        self.sysfs_net_root = root.into();
        self
    }

    pub fn with_timestamp(mut self, timestamp: Option<u64>) -> Self {
        self.timestamp_override = timestamp;
        self
    }

    pub fn into_runner(self) -> R {
        self.runner
    }
}

impl<R: CommandRunner> Provider for NetworkProvider<R> {
    type Snapshot = NetworkSnapshot;

    fn snapshot(&mut self) -> Result<Self::Snapshot, ProviderError> {
        let timestamp = timestamp_ms(self.timestamp_override);
        let status_spec = CommandSpec::new("nmcli").args([
            "--terse",
            "--fields",
            "DEVICE,TYPE,STATE,CONNECTION",
            "device",
            "status",
        ]);
        let output = match self.runner.run(&status_spec, SNAPSHOT_LIMITS) {
            Ok(output) if output.status == 0 => output,
            Ok(output) => {
                return Ok(sysfs_link_snapshot(
                    &self.sysfs_net_root,
                    &self.wpa_ctrl_dirs,
                    timestamp,
                    format!("nmcli exited with status {}", output.status),
                ));
            }
            Err(error) => {
                return Ok(sysfs_link_snapshot(
                    &self.sysfs_net_root,
                    &self.wpa_ctrl_dirs,
                    timestamp,
                    error.diagnostic(),
                ));
            }
        };

        let mut connected = false;
        let mut interface = None;
        let mut connection_name = None;
        for line in output.stdout.lines() {
            let fields = split_escaped(line, ':');
            if fields.len() < 4 || fields[1] != "wifi" {
                continue;
            }
            if interface.is_none() {
                interface = Some(fields[0].clone());
            }
            if fields[2].starts_with("connected") {
                connected = true;
                interface = Some(fields[0].clone());
                if !fields[3].is_empty() && fields[3] != "--" {
                    connection_name = Some(fields[3].clone());
                }
                break;
            }
        }

        let mut issues = Vec::new();
        let radio_enabled = {
            let radio_spec = CommandSpec::new("nmcli").args(["radio", "wifi"]);
            match self.runner.run(&radio_spec, SNAPSHOT_LIMITS) {
                Ok(radio) if radio.status == 0 => {
                    match radio.stdout.trim().to_ascii_lowercase().as_str() {
                        "enabled" | "on" => Some(true),
                        "disabled" | "off" => Some(false),
                        other => {
                            issues.push(format!(
                                "nmcli returned unknown Wi-Fi radio state {other:?}"
                            ));
                            None
                        }
                    }
                }
                Ok(radio) => {
                    issues.push(format!(
                        "nmcli radio query exited with status {}",
                        radio.status
                    ));
                    None
                }
                Err(error) => {
                    issues.push(error.diagnostic());
                    None
                }
            }
        };

        let mut ssid = None;
        let mut signal_percent = None;
        let mut networks = Vec::new();
        let wifi_spec = CommandSpec::new("nmcli").args([
            "--terse",
            "--fields",
            "IN-USE,SSID,SIGNAL,SECURITY",
            "device",
            "wifi",
            "list",
            "--rescan",
            "no",
        ]);
        match self.runner.run(&wifi_spec, SNAPSHOT_LIMITS) {
            Ok(wifi) if wifi.status == 0 => {
                for line in wifi.stdout.lines().take(64) {
                    let fields = split_escaped(line, ':');
                    if fields.len() < 4 || fields[1].is_empty() {
                        continue;
                    }
                    let in_use = fields[0] == "yes" || fields[0] == "*";
                    let signal = match fields[2].parse::<u8>() {
                        Ok(value) if value <= 100 => Some(value),
                        _ => {
                            issues.push(format!(
                                "nmcli returned invalid signal strength for {:?}",
                                fields[1]
                            ));
                            None
                        }
                    };
                    let secured = !fields[3].is_empty() && fields[3] != "--";
                    if in_use {
                        ssid = Some(fields[1].clone());
                        signal_percent = signal;
                    }
                    networks.push(WifiNetwork {
                        ssid: fields[1].clone(),
                        signal_percent: signal,
                        secured,
                        connected: in_use,
                    });
                }
            }
            Ok(wifi) => issues.push(format!(
                "nmcli wifi listing exited with status {}",
                wifi.status
            )),
            Err(error) => issues.push(error.diagnostic()),
        }
        if ssid.is_none() {
            ssid = connection_name;
        }

        let health = if issues.is_empty() {
            Health::Healthy
        } else {
            Health::Degraded
        };
        Ok(NetworkSnapshot {
            meta: SnapshotMeta::new(timestamp, health, false, "nmcli"),
            radio_enabled,
            connected,
            interface,
            ssid,
            signal_percent,
            networks,
            issues,
        })
    }
}

impl<R: CommandRunner> ActionProvider<NetworkAction> for NetworkProvider<R> {
    fn execute(&mut self, action: NetworkAction) -> Result<ActionResult, ProviderError> {
        let spec = match action {
            NetworkAction::Radio(enabled) => CommandSpec::new("nmcli").args([
                "radio".to_owned(),
                "wifi".to_owned(),
                if enabled { "on" } else { "off" }.to_owned(),
            ]),
            NetworkAction::ToggleRadio => {
                let state_spec = CommandSpec::new("nmcli").args(["radio", "wifi"]);
                let state = self.runner.run(&state_spec, SNAPSHOT_LIMITS)?;
                if state.status != 0 {
                    return Err(ProviderError::backend(format!(
                        "nmcli radio wifi exited with status {}",
                        state.status
                    )));
                }
                let enabled = match state.stdout.trim().to_ascii_lowercase().as_str() {
                    "enabled" | "on" => true,
                    "disabled" | "off" => false,
                    other => {
                        return Err(ProviderError::parse(format!(
                            "unknown nmcli Wi-Fi radio state {other:?}"
                        )));
                    }
                };
                CommandSpec::new("nmcli").args([
                    "radio".to_owned(),
                    "wifi".to_owned(),
                    if enabled { "off" } else { "on" }.to_owned(),
                ])
            }
            NetworkAction::Rescan { interface } => {
                let mut spec = CommandSpec::new("nmcli").args([
                    "device".to_owned(),
                    "wifi".to_owned(),
                    "rescan".to_owned(),
                ]);
                if let Some(interface) = interface {
                    validate_interface(&interface)?;
                    spec = spec.args(["ifname".to_owned(), interface]);
                }
                spec
            }
            NetworkAction::Connect { ssid, interface } => {
                validate_text_arg("SSID", &ssid)?;
                let mut spec = CommandSpec::new("nmcli").args([
                    "--wait".to_owned(),
                    "10".to_owned(),
                    "device".to_owned(),
                    "wifi".to_owned(),
                    "connect".to_owned(),
                    ssid,
                ]);
                if let Some(interface) = interface {
                    validate_interface(&interface)?;
                    spec = spec.args(["ifname".to_owned(), interface]);
                }
                spec
            }
        };

        let output = self.runner.run(&spec, ACTION_LIMITS)?;
        if output.status != 0 {
            return Err(ProviderError::backend(format!(
                "{} action exited with status {}",
                spec.program, output.status
            )));
        }
        Ok(ActionResult::executed("network action completed"))
    }
}

/// Fallback for systems without NetworkManager (for example systemd-networkd
/// with wpa_supplicant). The kernel supplies the wireless interface and its
/// link state; if the wpa_supplicant control socket is readable (group
/// netdev) the SSID and signal level are added. Without it the snapshot is
/// Degraded: link state only, SSID and signal unknown. If no wireless
/// interface is readable the result is the ordinary Unavailable snapshot.
fn sysfs_link_snapshot(
    root: &Path,
    wpa_dirs: &[PathBuf],
    timestamp: u64,
    reason: String,
) -> NetworkSnapshot {
    let mut names: Vec<String> = match fs::read_dir(root) {
        Ok(entries) => entries
            .filter_map(Result::ok)
            .filter_map(|entry| entry.file_name().into_string().ok())
            .collect(),
        Err(_) => return NetworkSnapshot::unavailable(timestamp, reason),
    };
    names.sort();
    let mut wireless = None;
    for name in names {
        if validate_interface(&name).is_err() {
            continue;
        }
        let dir = root.join(&name);
        if !(dir.join("wireless").exists() || dir.join("phy80211").exists()) {
            continue;
        }
        let up = fs::read_to_string(dir.join("operstate"))
            .map(|state| state.trim() == "up")
            .unwrap_or(false);
        let carrier = fs::read_to_string(dir.join("carrier"))
            .map(|value| value.trim() != "0")
            .unwrap_or(true);
        let link_up = up && carrier;
        if wireless.is_none() || link_up {
            wireless = Some((name, link_up));
        }
        if link_up {
            break;
        }
    }
    let Some((interface, link_up)) = wireless else {
        return NetworkSnapshot::unavailable(timestamp, reason);
    };

    let wpa = if link_up {
        wpa_link(wpa_dirs, &interface)
    } else {
        None
    };
    let connected = link_up && wpa.as_ref().is_none_or(|link| link.completed);
    let (ssid, signal_percent, secured) = match &wpa {
        Some(link) if connected => (link.ssid.clone(), link.signal_percent, link.secured),
        _ => (None, None, false),
    };
    let mut issues = Vec::new();
    match (&ssid, signal_percent) {
        (Some(_), Some(_)) => {}
        (Some(_), None) => issues.push(format!(
            "{reason}; SSID from wpa_supplicant, signal level unavailable"
        )),
        _ => issues.push(format!(
            "{reason}; link state from sysfs, SSID and signal unknown"
        )),
    }
    let networks = match &ssid {
        Some(name) if connected => vec![WifiNetwork {
            ssid: name.clone(),
            signal_percent,
            secured,
            connected: true,
        }],
        _ => Vec::new(),
    };
    let health = if issues.is_empty() {
        Health::Healthy
    } else {
        Health::Degraded
    };
    NetworkSnapshot {
        meta: SnapshotMeta::new(
            timestamp,
            health,
            false,
            if wpa.is_some() { "sysfs+wpa" } else { "sysfs" },
        ),
        radio_enabled: None,
        connected,
        interface: Some(interface),
        ssid,
        signal_percent,
        networks,
        issues,
    }
}

#[derive(Debug, Default)]
struct WpaLink {
    completed: bool,
    ssid: Option<String>,
    secured: bool,
    signal_percent: Option<u8>,
}

/// Scan results older than this are refreshed (one passive request) because
/// some drivers (brcmfmac here) report no live RSSI via SIGNAL_POLL.
const WPA_SCAN_STALE_SECS: i64 = 120;

struct WpaClient {
    socket: UnixDatagram,
    local: PathBuf,
}

impl WpaClient {
    fn connect(dirs: &[PathBuf], interface: &str) -> Option<Self> {
        let base = std::env::var_os("XDG_RUNTIME_DIR")
            .map(PathBuf::from)
            .filter(|path| path.is_dir())
            .unwrap_or_else(std::env::temp_dir);
        let nanos = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|duration| duration.subsec_nanos())
            .unwrap_or(0);
        let local = base.join(format!("nuraloumi-wpa-{}-{nanos}", std::process::id()));
        let socket = UnixDatagram::bind(&local).ok()?;
        let client = Self { socket, local };
        let timeout = Some(Duration::from_millis(800));
        client.socket.set_read_timeout(timeout).ok()?;
        client.socket.set_write_timeout(timeout).ok()?;
        for dir in dirs {
            if client.socket.connect(dir.join(interface)).is_ok() {
                return Some(client);
            }
        }
        None
    }

    fn request(&self, command: &str) -> Option<String> {
        self.socket.send(command.as_bytes()).ok()?;
        let mut buffer = vec![0u8; 16 * 1024];
        let length = self.socket.recv(&mut buffer).ok()?;
        String::from_utf8(buffer[..length].to_vec()).ok()
    }
}

impl Drop for WpaClient {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.local);
    }
}

fn wpa_field<'a>(reply: &'a str, key: &str) -> Option<&'a str> {
    reply
        .lines()
        .find_map(|line| line.strip_prefix(key)?.strip_prefix('='))
}

fn dbm_to_percent(dbm: i32) -> u8 {
    ((dbm + 100) * 2).clamp(0, 100) as u8
}

fn wpa_link(dirs: &[PathBuf], interface: &str) -> Option<WpaLink> {
    validate_interface(interface).ok()?;
    let client = WpaClient::connect(dirs, interface)?;
    let status = client.request("STATUS")?;
    let mut link = WpaLink {
        completed: wpa_field(&status, "wpa_state") == Some("COMPLETED"),
        ssid: wpa_field(&status, "ssid")
            .filter(|value| !value.is_empty())
            .map(str::to_owned),
        secured: wpa_field(&status, "key_mgmt").is_some_and(|mode| mode != "NONE"),
        signal_percent: None,
    };
    if !link.completed {
        return Some(link);
    }
    // Live RSSI first; -9999 or 0 means the driver does not report it.
    if let Some(poll) = client.request("SIGNAL_POLL") {
        if let Some(rssi) = wpa_field(&poll, "RSSI").and_then(|value| value.parse::<i32>().ok()) {
            if (-120..0).contains(&rssi) {
                link.signal_percent = Some(dbm_to_percent(rssi));
                return Some(link);
            }
        }
    }
    // Otherwise the level from the last scan of the associated BSS.
    if let Some(bssid) = wpa_field(&status, "bssid") {
        if bssid.chars().all(|ch| ch.is_ascii_hexdigit() || ch == ':') {
            if let Some(bss) = client.request(&format!("BSS {bssid}")) {
                if let Some(level) =
                    wpa_field(&bss, "level").and_then(|value| value.parse::<i32>().ok())
                {
                    if (-120..0).contains(&level) {
                        link.signal_percent = Some(dbm_to_percent(level));
                    }
                }
                let age = wpa_field(&bss, "age")
                    .and_then(|value| value.parse::<i64>().ok())
                    .unwrap_or(0);
                if age > WPA_SCAN_STALE_SECS {
                    let _ = client.request("SCAN");
                }
            }
        }
    }
    Some(link)
}

fn validate_text_arg(label: &str, value: &str) -> Result<(), ProviderError> {
    if value.is_empty()
        || value.len() > 256
        || value.contains('\0')
        || value.contains('\n')
        || value.contains('\r')
    {
        return Err(ProviderError::backend(format!("invalid {label}")));
    }
    Ok(())
}

fn validate_interface(value: &str) -> Result<(), ProviderError> {
    validate_text_arg("interface", value)?;
    if !value
        .chars()
        .all(|ch| ch.is_ascii_alphanumeric() || matches!(ch, '_' | '-' | '.' | ':'))
    {
        return Err(ProviderError::backend("invalid interface"));
    }
    Ok(())
}

fn split_escaped(input: &str, separator: char) -> Vec<String> {
    let mut values = vec![String::new()];
    let mut escaped = false;
    for ch in input.chars() {
        if escaped {
            values.last_mut().expect("non-empty fields").push(ch);
            escaped = false;
        } else if ch == '\\' {
            escaped = true;
        } else if ch == separator {
            values.push(String::new());
        } else {
            values.last_mut().expect("non-empty fields").push(ch);
        }
    }
    if escaped {
        values.last_mut().expect("non-empty fields").push('\\');
    }
    values
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::command::{CommandOutput, FixtureCommandRunner};

    fn fixture_runner() -> FixtureCommandRunner {
        let mut runner = FixtureCommandRunner::default();
        runner.insert(
            CommandSpec::new("nmcli").args([
                "--terse",
                "--fields",
                "DEVICE,TYPE,STATE,CONNECTION",
                "device",
                "status",
            ]),
            CommandOutput {
                status: 0,
                stdout: "wlan0:wifi:connected:Home\\:Lab\neth0:ethernet:disconnected:--\n"
                    .to_owned(),
                stderr: String::new(),
            },
        );
        runner.insert(
            CommandSpec::new("nmcli").args(["radio", "wifi"]),
            CommandOutput {
                status: 0,
                stdout: "enabled\n".to_owned(),
                stderr: String::new(),
            },
        );
        runner.insert(
            CommandSpec::new("nmcli").args([
                "--terse",
                "--fields",
                "IN-USE,SSID,SIGNAL,SECURITY",
                "device",
                "wifi",
                "list",
                "--rescan",
                "no",
            ]),
            CommandOutput {
                status: 0,
                stdout: "yes:Home\\:Lab:82:WPA2\nno:Neighbor:20:--\n".to_owned(),
                stderr: String::new(),
            },
        );
        runner
    }

    #[test]
    fn parses_connected_wifi_and_escaped_ssid() {
        let snapshot = NetworkProvider::new(fixture_runner())
            .with_timestamp(Some(5))
            .snapshot()
            .unwrap();
        assert!(snapshot.connected);
        assert_eq!(snapshot.interface.as_deref(), Some("wlan0"));
        assert_eq!(snapshot.ssid.as_deref(), Some("Home:Lab"));
        assert_eq!(snapshot.signal_percent, Some(82));
        assert_eq!(snapshot.radio_enabled, Some(true));
        assert_eq!(snapshot.networks.len(), 2);
        assert!(snapshot.networks[0].secured);
        assert!(!snapshot.networks[1].secured);
    }

    #[test]
    fn missing_nmcli_is_unavailable_not_fatal() {
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_timestamp(Some(14))
            .with_sysfs_net_root("/nonexistent-nuraloumi-net-root")
            .snapshot()
            .unwrap();
        assert_eq!(snapshot.meta.health, Health::Unavailable);
        assert!(!snapshot.connected);
    }

    fn sysfs_fixture(name: &str, operstate: &str, wireless: bool) -> PathBuf {
        let root =
            std::env::temp_dir().join(format!("nuraloumi-net-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let wlan = root.join("wlan0");
        fs::create_dir_all(&wlan).unwrap();
        fs::write(wlan.join("operstate"), format!("{operstate}\n")).unwrap();
        fs::write(wlan.join("carrier"), "1\n").unwrap();
        if wireless {
            fs::create_dir_all(wlan.join("phy80211")).unwrap();
        }
        fs::create_dir_all(root.join("lo")).unwrap();
        fs::write(root.join("lo").join("operstate"), "unknown\n").unwrap();
        root
    }

    #[test]
    fn missing_nmcli_falls_back_to_wireless_link_state() {
        let root = sysfs_fixture("up", "up", true);
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_timestamp(Some(14))
            .with_sysfs_net_root(&root)
            .with_wpa_ctrl_dir("/nonexistent-nuraloumi-wpa")
            .snapshot()
            .unwrap();
        assert!(snapshot.connected);
        assert_eq!(snapshot.interface.as_deref(), Some("wlan0"));
        assert_eq!(snapshot.ssid, None);
        assert_eq!(snapshot.meta.health, Health::Degraded);
        assert!(snapshot.issues[0].contains("sysfs"));
        let _ = fs::remove_dir_all(root);
    }

    #[test]
    fn fallback_reports_down_wireless_and_ignores_non_wireless() {
        let down = sysfs_fixture("down", "down", true);
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_sysfs_net_root(&down)
            .with_wpa_ctrl_dir("/nonexistent-nuraloumi-wpa")
            .snapshot()
            .unwrap();
        assert!(!snapshot.connected);
        assert_eq!(snapshot.interface.as_deref(), Some("wlan0"));
        let wired = sysfs_fixture("wired", "up", false);
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_sysfs_net_root(&wired)
            .with_wpa_ctrl_dir("/nonexistent-nuraloumi-wpa")
            .snapshot()
            .unwrap();
        assert!(!snapshot.connected);
        assert_eq!(snapshot.meta.health, Health::Unavailable);
        let _ = fs::remove_dir_all(down);
        let _ = fs::remove_dir_all(wired);
    }

    /// Minimal wpa_supplicant stand-in answering a fixed number of requests.
    fn fake_wpa(
        dir: &Path,
        replies: Vec<(&'static str, String)>,
    ) -> std::thread::JoinHandle<Vec<String>> {
        let server = UnixDatagram::bind(dir.join("wlan0")).unwrap();
        server
            .set_read_timeout(Some(Duration::from_secs(3)))
            .unwrap();
        std::thread::spawn(move || {
            let mut seen = Vec::new();
            let mut buffer = [0u8; 256];
            while let Ok((length, from)) = server.recv_from(&mut buffer) {
                let request = String::from_utf8_lossy(&buffer[..length]).to_string();
                let reply = replies
                    .iter()
                    .find(|(prefix, _)| request.starts_with(prefix))
                    .map(|(_, reply)| reply.clone())
                    .unwrap_or_else(|| "UNKNOWN COMMAND\n".into());
                seen.push(request);
                if let Some(path) = from.as_pathname() {
                    let _ = server.send_to(reply.as_bytes(), path);
                }
            }
            seen
        })
    }

    fn status(state: &str) -> String {
        format!(
            "bssid=aa:bb:cc:dd:ee:ff\nfreq=2412\nssid=Home Net\nid=0\nmode=station\n\
             key_mgmt=WPA2-PSK\nwpa_state={state}\n"
        )
    }

    fn wpa_fixture(name: &str) -> (PathBuf, PathBuf) {
        let sys = sysfs_fixture(name, "up", true);
        let ctrl = std::env::temp_dir().join(format!(
            "nuraloumi-wpa-fixture-{}-{name}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&ctrl);
        fs::create_dir_all(&ctrl).unwrap();
        (sys, ctrl)
    }

    #[test]
    fn wpa_supplies_ssid_and_stale_scan_level_and_requests_a_refresh() {
        let (sys, ctrl) = wpa_fixture("scan");
        let server = fake_wpa(
            &ctrl,
            vec![
                ("STATUS", status("COMPLETED")),
                ("SIGNAL_POLL", "RSSI=-9999\nLINKSPEED=0\n".into()),
                ("BSS ", "level=-53\nage=8202\n".into()),
                ("SCAN", "OK\n".into()),
            ],
        );
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_sysfs_net_root(&sys)
            .with_wpa_ctrl_dir(&ctrl)
            .snapshot()
            .unwrap();
        assert!(snapshot.connected);
        assert_eq!(snapshot.ssid.as_deref(), Some("Home Net"));
        assert_eq!(snapshot.signal_percent, Some(94));
        assert_eq!(snapshot.meta.health, Health::Healthy);
        assert_eq!(snapshot.networks.len(), 1);
        assert!(snapshot.networks[0].connected && snapshot.networks[0].secured);
        let seen = server.join().unwrap();
        assert_eq!(seen[0], "STATUS");
        assert!(seen.iter().any(|request| request == "SCAN"));
        let _ = fs::remove_dir_all(sys);
        let _ = fs::remove_dir_all(ctrl);
    }

    #[test]
    fn live_rssi_is_preferred_and_fresh_scans_are_not_requested() {
        let (sys, ctrl) = wpa_fixture("live");
        let server = fake_wpa(
            &ctrl,
            vec![
                ("STATUS", status("COMPLETED")),
                ("SIGNAL_POLL", "RSSI=-70\n".into()),
            ],
        );
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_sysfs_net_root(&sys)
            .with_wpa_ctrl_dir(&ctrl)
            .snapshot()
            .unwrap();
        assert_eq!(snapshot.signal_percent, Some(60));
        let seen = server.join().unwrap();
        assert_eq!(seen, vec!["STATUS", "SIGNAL_POLL"]);
        let _ = fs::remove_dir_all(sys);
        let _ = fs::remove_dir_all(ctrl);
    }

    #[test]
    fn incomplete_association_is_not_connected() {
        let (sys, ctrl) = wpa_fixture("assoc");
        let server = fake_wpa(&ctrl, vec![("STATUS", status("ASSOCIATING"))]);
        let snapshot = NetworkProvider::new(FixtureCommandRunner::default())
            .with_sysfs_net_root(&sys)
            .with_wpa_ctrl_dir(&ctrl)
            .snapshot()
            .unwrap();
        assert!(!snapshot.connected);
        assert_eq!(snapshot.ssid, None);
        let _ = server.join();
        let _ = fs::remove_dir_all(sys);
        let _ = fs::remove_dir_all(ctrl);
    }

    #[test]
    fn signal_percent_mapping_is_clamped() {
        assert_eq!(dbm_to_percent(-30), 100);
        assert_eq!(dbm_to_percent(-75), 50);
        assert_eq!(dbm_to_percent(-100), 0);
        assert_eq!(dbm_to_percent(-110), 0);
    }

    #[test]
    fn toggle_radio_queries_state_before_changing_it() {
        let mut runner = FixtureCommandRunner::default();
        runner.insert(
            CommandSpec::new("nmcli").args(["radio", "wifi"]),
            CommandOutput {
                status: 0,
                stdout: "enabled\n".to_owned(),
                stderr: String::new(),
            },
        );
        runner.insert(
            CommandSpec::new("nmcli").args(["radio", "wifi", "off"]),
            CommandOutput {
                status: 0,
                stdout: String::new(),
                stderr: String::new(),
            },
        );
        let mut provider = NetworkProvider::new(runner);
        assert!(
            provider
                .execute(NetworkAction::ToggleRadio)
                .unwrap()
                .executed
        );
    }

    #[test]
    fn connect_uses_literal_argv_for_shell_metacharacters() {
        let ssid = "Cafe;touch /tmp/never";
        let mut runner = FixtureCommandRunner::default();
        runner.insert(
            CommandSpec::new("nmcli").args([
                "--wait".to_owned(),
                "10".to_owned(),
                "device".to_owned(),
                "wifi".to_owned(),
                "connect".to_owned(),
                ssid.to_owned(),
            ]),
            CommandOutput {
                status: 0,
                stdout: String::new(),
                stderr: String::new(),
            },
        );
        let mut provider = NetworkProvider::new(runner);
        let result = provider
            .execute(NetworkAction::Connect {
                ssid: ssid.to_owned(),
                interface: None,
            })
            .unwrap();
        assert!(result.executed);
    }
}
