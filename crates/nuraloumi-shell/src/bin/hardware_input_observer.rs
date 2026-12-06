//! Opt-in read-only SL101 evdev scanner and mapped hardware-control notifier.
//! No device grabbing, no button actions, no automatic device discovery/startup.
use nuraloumi_providers::command::SystemCommandRunner;
use nuraloumi_providers::hardware_input::{
    switch_level, ButtonPressGate, EventDecoder, InputEvent, EV_KEY, EV_SW,
};
use nuraloumi_providers::slider::{SliderObserver, SliderState};
use nuraloumi_providers::{AudioProvider, BacklightProvider, Provider};
use nuraloumi_shell::ipc::{self, IpcCommand, IpcRequest, IpcResponse, Notify};
use std::{
    collections::VecDeque,
    env,
    fs::{self, File, OpenOptions},
    io::{self, Read, Write},
    os::unix::{fs::FileTypeExt, fs::OpenOptionsExt, io::AsRawFd},
    path::{Path, PathBuf},
    process::ExitCode,
    thread,
    time::{Duration, Instant},
};

const HELP: &str =
    "nuraloumi-hardware-observer --device /dev/input/eventN [--seconds 60] [--max-events 1000]
    [--key volume-up=CODE] [--key volume-down=CODE]
    [--key brightness-up=CODE] [--key brightness-down=CODE]
    [--key display-on=CODE] [--key display-off=CODE]
    [--key display-toggle=CODE] [--switch CODE:OPEN_LEVEL] [--notify]
Read-only discovery is the default. Codes and switch polarity MUST be established
by physical tests. --notify requires at least one explicit mapping and sends only
NuraLoumi notifications; it does not adjust volume, power, or display state.
No grab, no autostart; duration and event count are bounded.";

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum KeyRole {
    VolumeUp,
    VolumeDown,
    BrightnessUp,
    BrightnessDown,
    DisplayOn,
    DisplayOff,
    DisplayToggle,
}

impl KeyRole {
    fn parse(text: &str) -> Option<Self> {
        match text {
            "volume-up" => Some(Self::VolumeUp),
            "volume-down" => Some(Self::VolumeDown),
            "brightness-up" => Some(Self::BrightnessUp),
            "brightness-down" => Some(Self::BrightnessDown),
            "display-on" => Some(Self::DisplayOn),
            "display-off" => Some(Self::DisplayOff),
            "display-toggle" => Some(Self::DisplayToggle),
            _ => None,
        }
    }

    fn is_level_key(self) -> bool {
        matches!(
            self,
            Self::VolumeUp | Self::VolumeDown | Self::BrightnessUp | Self::BrightnessDown
        )
    }

    fn summary(self) -> &'static str {
        match self {
            Self::VolumeUp => "Volume + button pressed",
            Self::VolumeDown => "Volume - button pressed",
            Self::BrightnessUp => "Brightness + button pressed",
            Self::BrightnessDown => "Brightness - button pressed",
            Self::DisplayOn => "Display on button pressed",
            Self::DisplayOff => "Display off button pressed",
            Self::DisplayToggle => "Display toggle button pressed",
        }
    }
}

#[derive(Debug)]
struct Config {
    device: PathBuf,
    seconds: u64,
    max_events: u64,
    keys: Vec<(KeyRole, u16)>,
    slider_switch: Option<(u16, u8)>,
    notify: bool,
}

fn parse_args(args: impl IntoIterator<Item = String>) -> Result<Option<Config>, String> {
    let mut args = args.into_iter();
    let mut device = None;
    let mut seconds = 60;
    let mut max_events = 1000;
    let mut keys = Vec::new();
    let mut slider_switch = None;
    let mut notify = false;
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--help" | "-h" => return Ok(None),
            "--device" => {
                if device.is_some() {
                    return Err("--device may only be supplied once".into());
                }
                device = Some(PathBuf::from(args.next().ok_or("missing --device value")?));
            }
            "--seconds" => {
                seconds = args
                    .next()
                    .ok_or("missing --seconds value")?
                    .parse()
                    .map_err(|_| "--seconds needs a decimal integer")?;
            }
            "--max-events" => {
                max_events = args
                    .next()
                    .ok_or("missing --max-events value")?
                    .parse()
                    .map_err(|_| "--max-events needs a decimal integer")?;
            }
            "--key" => {
                let mapping = args.next().ok_or("missing --key value")?;
                let (role, code) = mapping.split_once('=').ok_or("--key needs ROLE=CODE")?;
                let role = KeyRole::parse(role).ok_or("unsupported --key role")?;
                let code: u16 = code.parse().map_err(|_| "--key code must be decimal u16")?;
                if keys
                    .iter()
                    .any(|(known_role, known_code)| *known_role == role || *known_code == code)
                {
                    return Err("duplicate or ambiguous --key mapping".into());
                }
                keys.push((role, code));
            }
            "--switch" => {
                if slider_switch.is_some() {
                    return Err("only one --switch mapping is supported".into());
                }
                let mapping = args.next().ok_or("missing --switch value")?;
                let (code, level) = mapping
                    .split_once(':')
                    .ok_or("--switch needs CODE:OPEN_LEVEL")?;
                let code: u16 = code
                    .parse()
                    .map_err(|_| "--switch code must be decimal u16")?;
                let level: u8 = level.parse().map_err(|_| "--switch level must be 0 or 1")?;
                if level > 1 {
                    return Err("--switch level must be 0 or 1".into());
                }
                slider_switch = Some((code, level));
            }
            "--notify" => notify = true,
            _ => return Err(format!("unknown argument: {arg}")),
        }
    }
    let device = device.ok_or("--device is required")?;
    validate_device_path(&device)?;
    if !(1..=600).contains(&seconds) {
        return Err("--seconds must be 1..600".into());
    }
    if !(1..=10_000).contains(&max_events) {
        return Err("--max-events must be 1..10000".into());
    }
    if notify && keys.is_empty() && slider_switch.is_none() {
        return Err("--notify requires a physically verified --key or --switch mapping".into());
    }
    if keys.iter().any(|(role, _)| *role == KeyRole::DisplayToggle)
        && keys
            .iter()
            .any(|(role, _)| matches!(role, KeyRole::DisplayOn | KeyRole::DisplayOff))
    {
        return Err("use display-toggle OR separate display-on/display-off roles".into());
    }
    Ok(Some(Config {
        device,
        seconds,
        max_events,
        keys,
        slider_switch,
        notify,
    }))
}

fn validate_device_path(path: &Path) -> Result<(), String> {
    if path.parent() != Some(Path::new("/dev/input")) {
        return Err("device must be a direct /dev/input/eventN path".into());
    }
    let name = path
        .file_name()
        .and_then(|value| value.to_str())
        .ok_or("non-UTF8 input device name")?;
    if !name
        .strip_prefix("event")
        .is_some_and(|digits| !digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit()))
    {
        return Err("device must be /dev/input/eventN (decimal N)".into());
    }
    Ok(())
}

fn open_device(path: &Path) -> Result<File, String> {
    let metadata = fs::symlink_metadata(path).map_err(|e| format!("input device metadata: {e}"))?;
    if !metadata.file_type().is_char_device() {
        return Err("input device must be a character device, not a symlink or file".into());
    }
    OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NONBLOCK | libc::O_CLOEXEC | libc::O_NOFOLLOW)
        .open(path)
        .map_err(|e| format!("input device open (check input group/ACL): {e}"))
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum LevelKind {
    Volume,
    Brightness,
}

fn format_level(kind: LevelKind, percent: Option<u16>, muted: bool) -> Option<String> {
    let percent = percent?;
    match kind {
        LevelKind::Volume => {
            // The UI's scale is 0..100. Preserve an explicit indication of
            // amplification instead of silently reporting an incorrect level.
            let extra = if percent > 100 { " (amplified)" } else { "" };
            let mute = if muted { " (muted)" } else { "" };
            Some(format!("Volume: {}%{extra}{mute}", percent.min(100)))
        }
        LevelKind::Brightness if percent <= 100 => Some(format!("Brightness: {percent}%")),
        LevelKind::Brightness => None,
    }
}

fn read_level(kind: LevelKind) -> Option<String> {
    match kind {
        LevelKind::Volume => {
            let snapshot = AudioProvider::new(SystemCommandRunner).snapshot().ok()?;
            if snapshot.meta.stale {
                return None;
            }
            format_level(
                kind,
                snapshot.volume_percent,
                snapshot.muted.unwrap_or(false),
            )
        }
        LevelKind::Brightness => {
            let snapshot = BacklightProvider::system().snapshot().ok()?;
            if snapshot.meta.stale {
                return None;
            }
            let device = snapshot.devices.iter().find(|d| d.writable).or_else(|| {
                if snapshot.devices.len() == 1 {
                    snapshot.devices.first()
                } else {
                    None
                }
            })?;
            format_level(kind, Some(u16::from(device.percent)), false)
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Delivery {
    Accepted,
    Suppressed,
    Busy,
    Unavailable,
}

fn classify_delivery(response: IpcResponse) -> Delivery {
    if response.ok {
        match response
            .result
            .as_ref()
            .and_then(|r| r.get("accepted"))
            .and_then(|a| a.as_bool())
        {
            Some(true) => Delivery::Accepted,
            Some(false) => Delivery::Suppressed,
            None => Delivery::Unavailable,
        }
    } else if response
        .error
        .as_ref()
        .is_some_and(|e| e.code == "toast_busy")
    {
        Delivery::Busy
    } else {
        Delivery::Unavailable
    }
}

fn deliver(summary: &str, attempt: u16) -> Delivery {
    let request = IpcRequest {
        id: format!("hardware-{}-{attempt}", std::process::id()),
        command: IpcCommand::Notify(Notify {
            summary: summary.into(),
            body: None,
            app: Some("NuraLoumi".into()),
        }),
    };
    ipc::request(&ipc::default_socket_path(), &request)
        .map(classify_delivery)
        .unwrap_or(Delivery::Unavailable)
}

struct Feedback {
    summary: String,
    kind: Option<LevelKind>,
    queued: Instant,
}

/// Bounded opt-in notification canary. The actual panel IPC has a single
/// toast slot. Busy is backpressure, not a transport failure. Keep discrete
/// open/close events ordered, but coalesce queued level feedback by kind.
struct Notifier {
    enabled: bool,
    attempts: u16,
    accepted: u8,
    pending_volume: Option<Instant>,
    pending_brightness: Option<Instant>,
    queue: VecDeque<Feedback>,
    last_attempt: Option<Instant>,
}

impl Notifier {
    const QUEUE_LIMIT: usize = 8;
    const MAX_AGE: Duration = Duration::from_secs(8);
    const RETRY_INTERVAL: Duration = Duration::from_millis(250);
    const MAX_ATTEMPTS: u16 = 128;
    const MAX_ACCEPTED: u8 = 32;

    fn new(enabled: bool) -> Self {
        Self {
            enabled,
            attempts: 0,
            accepted: 0,
            pending_volume: None,
            pending_brightness: None,
            queue: VecDeque::new(),
            last_attempt: None,
        }
    }

    fn enqueue(&mut self, summary: &str, kind: Option<LevelKind>, now: Instant) {
        if !self.enabled {
            return;
        }
        if let Some(kind) = kind {
            self.queue.retain(|entry| entry.kind != Some(kind));
        }
        if self.queue.len() >= Self::QUEUE_LIMIT {
            // Prefer dropping stale level feedback over slider transitions.
            if let Some(i) = self.queue.iter().position(|entry| entry.kind.is_some()) {
                self.queue.remove(i);
            } else {
                eprintln!("notification queue full; dropping new feedback");
                return;
            }
        }
        self.queue.push_back(Feedback {
            summary: summary.into(),
            kind,
            queued: now,
        });
    }

    fn on_key(&mut self, role: KeyRole, now: Instant) {
        if !self.enabled {
            return;
        }
        match role {
            KeyRole::VolumeUp | KeyRole::VolumeDown => self.pending_volume = Some(now),
            KeyRole::BrightnessUp | KeyRole::BrightnessDown => self.pending_brightness = Some(now),
            _ => self.enqueue(role.summary(), None, now),
        }
    }

    fn flush_levels(&mut self, now: Instant) {
        if !self.enabled {
            return;
        }
        // Give the existing hardware key handler time to apply the change;
        // coalesce bursts independently for volume and brightness.
        for kind in [LevelKind::Volume, LevelKind::Brightness] {
            let pending = match kind {
                LevelKind::Volume => &mut self.pending_volume,
                LevelKind::Brightness => &mut self.pending_brightness,
            };
            if pending
                .is_some_and(|t| now.saturating_duration_since(t) >= Duration::from_millis(180))
            {
                *pending = None;
                if let Some(summary) = read_level(kind) {
                    self.enqueue(&summary, Some(kind), Instant::now());
                } else {
                    eprintln!("hardware level unavailable: {kind:?}; no numeric notification");
                }
            }
        }
    }

    fn flush_notifications<F>(&mut self, now: Instant, send: F)
    where
        F: FnOnce(&str, u16) -> Delivery,
    {
        if !self.enabled {
            return;
        }
        if self.attempts >= Self::MAX_ATTEMPTS || self.accepted >= Self::MAX_ACCEPTED {
            self.enabled = false;
            self.queue.clear();
            eprintln!("notification capture budget exhausted; delivery disabled");
            return;
        }
        while self
            .queue
            .front()
            .is_some_and(|entry| now.saturating_duration_since(entry.queued) >= Self::MAX_AGE)
        {
            self.queue.pop_front();
            eprintln!("notification expired while waiting for toast slot");
        }
        if self
            .last_attempt
            .is_some_and(|t| now.saturating_duration_since(t) < Self::RETRY_INTERVAL)
        {
            return;
        }
        let Some(entry) = self.queue.front() else {
            return;
        };
        self.attempts += 1;
        self.last_attempt = Some(now);
        match send(&entry.summary, self.attempts) {
            Delivery::Accepted => {
                self.accepted += 1;
                self.queue.pop_front();
            }
            Delivery::Suppressed => {
                // Respect the panel's deliberate open-center suppression.
                self.queue.pop_front();
            }
            Delivery::Busy => {} // Retry only at bounded cadence and until expiry.
            Delivery::Unavailable => {
                eprintln!("notification transport unavailable; delivery disabled");
                self.enabled = false;
                self.queue.clear();
            }
        }
    }
}

fn report_event(
    event: InputEvent,
    config: &Config,
    gate: &mut ButtonPressGate,
    slider_level: &mut Option<SliderState>,
    notifier: &mut Notifier,
    now: Instant,
) -> bool {
    match event.kind {
        EV_KEY if (0..=2).contains(&event.value) => {
            let accepted_press = gate.accept(event, now);
            let action = match event.value {
                0 => "release",
                1 => "press",
                _ => "repeat",
            };
            println!("EV_KEY code={} action={action}", event.code);
            if let Some((role, _)) = config.keys.iter().find(|(_, code)| *code == event.code) {
                if accepted_press || (event.value == 2 && role.is_level_key()) {
                    println!("mapped: {}", role.summary());
                    notifier.on_key(*role, now);
                }
            }
            true
        }
        EV_SW if event.value == 0 || event.value == 1 => {
            println!("EV_SW code={} level={}", event.code, event.value);
            if let Some((code, open_level)) = config.slider_switch {
                if let Some(level) = switch_level(event, code) {
                    *slider_level = Some(if level == open_level {
                        SliderState::Open
                    } else {
                        SliderState::Closed
                    });
                }
            }
            true
        }
        _ => false,
    }
}

// Linux generic read-ioctl encoding on the supported x86/ARM targets.
// Query only the already explicitly selected, read-only event device.
fn switch_state_from_bits(
    supported: &[u8],
    current: &[u8],
    (code, open_level): (u16, u8),
) -> Option<SliderState> {
    let index = usize::from(code) / 8;
    let mask = 1u8 << (code % 8);
    if open_level > 1 || supported.get(index)? & mask == 0 {
        return None;
    }
    let level = u8::from(current.get(index)? & mask != 0);
    Some(if level == open_level {
        SliderState::Open
    } else {
        SliderState::Closed
    })
}

fn read_switch_state(file: &File, mapping: (u16, u8)) -> Option<SliderState> {
    let mut supported = [0u8; 32];
    let mut current = [0u8; 32];
    let query = |number: u8, bits: &mut [u8]| -> Option<usize> {
        let request =
            (2u64 << 30) | ((bits.len() as u64) << 16) | (u64::from(b'E') << 8) | u64::from(number);
        // SAFETY: fd is live, request reads at most bits.len() bytes.
        let result = unsafe { libc::ioctl(file.as_raw_fd(), request as _, bits.as_mut_ptr()) };
        let len = usize::try_from(result).ok()?;
        (len <= bits.len()).then_some(len)
    };
    let n = query(0x20 + EV_SW as u8, &mut supported)?; // EVIOCGBIT(EV_SW)
    let m = query(0x1b, &mut current)?; // EVIOCGSW
    switch_state_from_bits(&supported[..n], &current[..m], mapping)
}

fn run(config: Config) -> Result<(), String> {
    let mut file = open_device(&config.device)?;
    let mut decoder = EventDecoder::default();
    let mut gate = ButtonPressGate::new(Duration::from_millis(80));
    let mut slider = SliderObserver::new(Duration::from_millis(300));
    let mut slider_level = config
        .slider_switch
        .and_then(|mapping| read_switch_state(&file, mapping));
    if config.slider_switch.is_some() && slider_level.is_none() {
        return Err(
            "mapped switch capability/state unavailable; refusing unqualified slider observation"
                .into(),
        );
    }
    let mut notifier = Notifier::new(config.notify);
    let started = Instant::now();
    let mut events = 0u64;
    let mut resync = false;
    let mut buffer = [0u8; 4096];
    eprintln!(
        "read-only evdev capture: {} ({}s, max {} events); notifications {}",
        config.device.display(),
        config.seconds,
        config.max_events,
        if config.notify { "enabled" } else { "off" }
    );
    while started.elapsed() < Duration::from_secs(config.seconds) && events < config.max_events {
        match file.read(&mut buffer) {
            Ok(0) => return Err("input device closed; capture stopped".into()),
            Ok(read) => {
                for event in decoder.push(&buffer[..read]) {
                    if event.kind == 0 && event.code == 3 {
                        // SYN_DROPPED
                        resync = true;
                        slider_level = None;
                        slider.observe(None, Instant::now());
                        gate = ButtonPressGate::new(Duration::from_millis(80));
                        notifier.pending_volume = None;
                        notifier.pending_brightness = None;
                        continue;
                    }
                    if resync {
                        if event.kind == 0 && event.code == 0 {
                            // SYN_REPORT
                            slider_level = config
                                .slider_switch
                                .and_then(|mapping| read_switch_state(&file, mapping));
                            resync = false;
                        }
                        continue;
                    }
                    if report_event(
                        event,
                        &config,
                        &mut gate,
                        &mut slider_level,
                        &mut notifier,
                        Instant::now(),
                    ) {
                        events += 1;
                        if events >= config.max_events {
                            break;
                        }
                    }
                }
                io::stdout().flush().map_err(|e| e.to_string())?;
            }
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => {}
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(format!("input device read failed: {e}")),
        }
        if let Some(transition) = slider.observe(slider_level, Instant::now()) {
            println!("mapped: {}", transition.summary());
            io::stdout().flush().map_err(|e| e.to_string())?;
            notifier.enqueue(transition.summary(), None, Instant::now());
        }
        notifier.flush_levels(Instant::now());
        notifier.flush_notifications(Instant::now(), deliver);
        thread::sleep(Duration::from_millis(50));
    }
    eprintln!("capture ended: {events} accepted events");
    Ok(())
}

fn main() -> ExitCode {
    match parse_args(env::args().skip(1)).and_then(|config| {
        if let Some(config) = config {
            run(config)
        } else {
            println!("{HELP}");
            Ok(())
        }
    }) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("{error}\nSee --help for usage.");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(values: &[&str]) -> Result<Option<Config>, String> {
        parse_args(values.iter().map(|v| (*v).to_owned()))
    }

    #[test]
    fn busy_toast_defers_slider_close_without_disabling_future_notifications() {
        let t = Instant::now();
        let mut notifier = Notifier::new(true);
        notifier.enqueue("Slider opened", None, t);
        notifier.enqueue("Slider closed", None, t + Duration::from_millis(100));
        notifier.flush_notifications(t + Duration::from_millis(100), |summary, _| {
            assert_eq!(summary, "Slider opened");
            Delivery::Accepted
        });
        notifier.flush_notifications(t + Duration::from_millis(400), |summary, _| {
            assert_eq!(summary, "Slider closed");
            Delivery::Busy
        });
        assert!(notifier.enabled);
        assert_eq!(notifier.queue.len(), 1);
        notifier.flush_notifications(t + Duration::from_millis(450), |_, _| {
            panic!("retry too early")
        });
        notifier.flush_notifications(t + Duration::from_millis(650), |summary, _| {
            assert_eq!(summary, "Slider closed");
            Delivery::Accepted
        });
        assert!(notifier.queue.is_empty());
        assert_eq!(notifier.accepted, 2);
    }

    #[test]
    fn level_queue_replaces_old_values_and_expires_without_retry_storm() {
        let t = Instant::now();
        let mut notifier = Notifier::new(true);
        notifier.enqueue("Volume: 20%", Some(LevelKind::Volume), t);
        notifier.enqueue("Brightness: 30%", Some(LevelKind::Brightness), t);
        notifier.enqueue("Volume: 40%", Some(LevelKind::Volume), t);
        assert_eq!(notifier.queue.len(), 2);
        assert_eq!(notifier.queue.back().unwrap().summary, "Volume: 40%");
        notifier.flush_notifications(t + Notifier::MAX_AGE, |_, _| panic!("stale toast"));
        assert!(notifier.queue.is_empty());
        assert_eq!(notifier.attempts, 0);
        notifier.enqueue("Slider closed", None, t + Notifier::MAX_AGE);
        notifier.flush_notifications(t + Notifier::MAX_AGE, |_, _| Delivery::Unavailable);
        assert!(!notifier.enabled);
        assert!(notifier.queue.is_empty());
    }

    #[test]
    fn real_ipc_reply_shapes_distinguish_backpressure_from_failure() {
        assert_eq!(
            classify_delivery(IpcResponse::failure("1", "toast_busy", "busy")),
            Delivery::Busy
        );
        assert_eq!(
            classify_delivery(IpcResponse::failure("1", "toast_unavailable", "missing")),
            Delivery::Unavailable
        );
        assert_eq!(
            classify_delivery(IpcResponse::success(
                "1",
                serde_json::json!({"accepted":true})
            )),
            Delivery::Accepted
        );
        assert_eq!(
            classify_delivery(IpcResponse::success(
                "1",
                serde_json::json!({"accepted":false,"reason":"notification_center_open"})
            )),
            Delivery::Suppressed
        );
    }

    #[test]
    fn switch_baseline_requires_capability_and_valid_polarity() {
        let supported = [0b0000_0010];
        assert_eq!(
            switch_state_from_bits(&supported, &[0], (1, 0)),
            Some(SliderState::Open)
        );
        assert_eq!(
            switch_state_from_bits(&supported, &[2], (1, 0)),
            Some(SliderState::Closed)
        );
        assert_eq!(
            switch_state_from_bits(&supported, &[2], (1, 1)),
            Some(SliderState::Open)
        );
        assert_eq!(switch_state_from_bits(&supported, &[0], (0, 0)), None);
        assert_eq!(switch_state_from_bits(&supported, &[], (1, 0)), None);
        assert_eq!(switch_state_from_bits(&supported, &[0], (9, 0)), None);
        assert_eq!(switch_state_from_bits(&supported, &[0], (1, 2)), None);
        let non_evdev = File::open("/dev/null").unwrap();
        assert_eq!(read_switch_state(&non_evdev, (1, 0)), None);
    }

    #[test]
    fn level_labels_are_measured_and_bounded() {
        assert_eq!(
            format_level(LevelKind::Volume, Some(0), false).as_deref(),
            Some("Volume: 0%")
        );
        assert_eq!(
            format_level(LevelKind::Volume, Some(43), true).as_deref(),
            Some("Volume: 43% (muted)")
        );
        assert_eq!(
            format_level(LevelKind::Volume, Some(125), false).as_deref(),
            Some("Volume: 100% (amplified)")
        );
        assert_eq!(
            format_level(LevelKind::Brightness, Some(100), false).as_deref(),
            Some("Brightness: 100%")
        );
        assert_eq!(format_level(LevelKind::Brightness, Some(101), false), None);
        assert_eq!(format_level(LevelKind::Volume, None, false), None);
    }

    #[test]
    fn held_level_key_updates_readback_deadline_but_toggle_repeat_does_not_notify() {
        let config = parse(&[
            "--device",
            "/dev/input/event3",
            "--key",
            "volume-up=115",
            "--key",
            "display-toggle=116",
            "--notify",
        ])
        .unwrap()
        .unwrap();
        let mut notifier = Notifier::new(true);
        let mut gate = ButtonPressGate::new(Duration::from_millis(80));
        let mut slider = None;
        let t = Instant::now();
        for (code, value, offset) in [
            (115, 1, 0),
            (115, 2, 200),
            (115, 2, 400),
            (116, 1, 500),
            (116, 2, 700),
        ] {
            report_event(
                InputEvent {
                    kind: EV_KEY,
                    code,
                    value,
                },
                &config,
                &mut gate,
                &mut slider,
                &mut notifier,
                t + Duration::from_millis(offset),
            );
        }
        assert_eq!(
            notifier.pending_volume,
            Some(t + Duration::from_millis(400))
        );
        assert_eq!(notifier.queue.len(), 1);
        assert_eq!(
            notifier.queue.front().unwrap().summary,
            "Display toggle button pressed"
        );
        assert_eq!(notifier.attempts, 0);
    }

    #[test]
    fn level_keys_coalesce_without_invoking_hardware() {
        let config = parse(&[
            "--device",
            "/dev/input/event3",
            "--key",
            "brightness-up=225",
            "--key",
            "volume-up=115",
            "--notify",
        ])
        .unwrap()
        .unwrap();
        assert_eq!(config.keys.len(), 2);
        let mut notifier = Notifier::new(true);
        let t = Instant::now();
        notifier.on_key(KeyRole::VolumeUp, t);
        notifier.on_key(KeyRole::BrightnessUp, t);
        notifier.on_key(KeyRole::VolumeDown, t + Duration::from_millis(50));
        assert_eq!(notifier.pending_volume, Some(t + Duration::from_millis(50)));
        assert_eq!(notifier.pending_brightness, Some(t));
        notifier.flush_levels(t + Duration::from_millis(100));
        assert_eq!(notifier.attempts, 0);
    }

    #[test]
    fn scan_is_dry_run_and_bounded() {
        let config = parse(&["--device", "/dev/input/event3"]).unwrap().unwrap();
        assert!(!config.notify);
        assert_eq!((config.seconds, config.max_events), (60, 1000));
        assert!(config.keys.is_empty());
    }

    #[test]
    fn explicit_mappings_and_notify_opt_in() {
        let config = parse(&[
            "--device",
            "/dev/input/event3",
            "--key",
            "volume-up=115",
            "--key",
            "display-toggle=116",
            "--switch",
            "1:0",
            "--notify",
            "--seconds",
            "3",
        ])
        .unwrap()
        .unwrap();
        assert_eq!(config.keys.len(), 2);
        assert_eq!(config.slider_switch, Some((1, 0)));
        assert!(config.notify);
        assert_eq!(config.seconds, 3);
    }

    #[test]
    fn refuses_ambiguous_or_unbounded_capture() {
        for values in [
            vec!["--device", "/tmp/event3"],
            vec!["--device", "/dev/input/../event3"],
            vec!["--device", "/dev/input/event3", "--notify"],
            vec!["--device", "/dev/input/event3", "--seconds", "0"],
            vec!["--device", "/dev/input/event3", "--seconds", "601"],
            vec!["--device", "/dev/input/event3", "--max-events", "0"],
            vec!["--device", "/dev/input/event3", "--switch", "1:2"],
            vec!["--device", "/dev/input/event3", "--key", "unknown=3"],
            vec![
                "--device",
                "/dev/input/event3",
                "--key",
                "display-toggle=116",
                "--key",
                "display-on=117",
            ],
            vec![
                "--device",
                "/dev/input/event3",
                "--key",
                "volume-up=115",
                "--key",
                "volume-down=115",
            ],
            vec![
                "--device",
                "/dev/input/event3",
                "--key",
                "volume-up=115",
                "--key",
                "volume-up=116",
            ],
        ] {
            assert!(parse(&values).is_err(), "accepted: {values:?}");
        }
        assert!(parse(&["--help"]).unwrap().is_none());
    }

    #[test]
    fn raw_scan_does_not_guess_a_role_or_execute_notification() {
        let config = parse(&["--device", "/dev/input/event3"]).unwrap().unwrap();
        let now = Instant::now();
        let mut gate = ButtonPressGate::new(Duration::from_millis(80));
        let mut slider_level = None;
        let mut notifier = Notifier::new(false);
        let press = InputEvent {
            kind: EV_KEY,
            code: 115,
            value: 1,
        };
        assert!(report_event(
            press,
            &config,
            &mut gate,
            &mut slider_level,
            &mut notifier,
            now
        ));
        assert!(report_event(
            InputEvent { value: 2, ..press },
            &config,
            &mut gate,
            &mut slider_level,
            &mut notifier,
            now
        ));
        assert!(report_event(
            InputEvent { value: 0, ..press },
            &config,
            &mut gate,
            &mut slider_level,
            &mut notifier,
            now
        ));
        assert!(report_event(
            press,
            &config,
            &mut gate,
            &mut slider_level,
            &mut notifier,
            now
        ));
        assert_eq!(slider_level, None);
    }

    #[test]
    fn event_only_switch_uses_timer_ticks_for_stable_state_changes() {
        let config = parse(&["--device", "/dev/input/event4", "--switch", "1:0"])
            .unwrap()
            .unwrap();
        let now = Instant::now();
        let mut gate = ButtonPressGate::new(Duration::from_millis(80));
        let mut level = None;
        let mut notifier = Notifier::new(false);
        let mut slider = SliderObserver::new(Duration::from_millis(300));
        let closed = InputEvent {
            kind: EV_SW,
            code: 1,
            value: 1,
        };
        assert!(report_event(
            closed,
            &config,
            &mut gate,
            &mut level,
            &mut notifier,
            now
        ));
        assert_eq!(level, Some(SliderState::Closed));
        assert_eq!(slider.observe(level, now), None);
        assert_eq!(
            slider.observe(level, now + Duration::from_millis(300)),
            None
        );
        let opened = InputEvent { value: 0, ..closed };
        assert!(report_event(
            opened,
            &config,
            &mut gate,
            &mut level,
            &mut notifier,
            now + Duration::from_millis(500)
        ));
        assert_eq!(level, Some(SliderState::Open));
        assert_eq!(
            slider.observe(level, now + Duration::from_millis(500)),
            None
        );
        assert_eq!(
            slider.observe(level, now + Duration::from_millis(750)),
            None
        );
        assert_eq!(
            slider.observe(level, now + Duration::from_millis(800)),
            Some(SliderState::Open)
        );
        assert_eq!(
            slider.observe(level, now + Duration::from_millis(850)),
            None
        );
    }
}
