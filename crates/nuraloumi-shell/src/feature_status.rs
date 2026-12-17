//! On-demand, read-only feature inventory. No renderer subprocess or polling.
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Evidence {
    Yes,
    No,
    Unknown,
}

impl Evidence {
    pub const fn label(self) -> &'static str {
        match self {
            Self::Yes => "yes",
            Self::No => "no",
            Self::Unknown => "unknown",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FeatureStatus {
    pub id: String,
    pub label: String,
    pub installed: Evidence,
    pub configured: Evidence,
    pub running: Evidence,
    pub hardware_qualified: Evidence,
}

impl FeatureStatus {
    pub fn detail(&self) -> String {
        format!(
            "Installed: {} · Enabled: {} · Running: {} · Hardware: {}",
            self.installed.label(),
            self.configured.label(),
            self.running.label(),
            self.hardware_qualified.label()
        )
    }
}

#[derive(Debug, Clone, Copy)]
pub struct FeatureDescriptor {
    pub id: &'static str,
    pub label: &'static str,
    pub executable: &'static str,
}

pub const FEATURES: [FeatureDescriptor; 4] = [
    FeatureDescriptor {
        id: "slider",
        label: "Slider notifications",
        executable: "nuraloumi-slider-observer",
    },
    FeatureDescriptor {
        id: "hardware-buttons",
        label: "Hardware buttons",
        executable: "nuraloumi-hardware-observer",
    },
    FeatureDescriptor {
        id: "onscreen-keyboard",
        label: "On-screen keyboard",
        executable: "wvkbd-mobintl",
    },
    FeatureDescriptor {
        id: "notification-daemon",
        label: "Notification daemon",
        executable: "mako",
    },
];

/// A bounded snapshot taken only on explicit Control Center tab refresh.
/// Configured remains unknown unless a separate authoritative config reader is wired.
/// Executable presence alone never implies enabled or hardware-qualified.
pub fn snapshot_system() -> Vec<FeatureStatus> {
    let process_names = read_process_names(Path::new("/proc"));
    FEATURES
        .iter()
        .map(|descriptor| {
            // Alpine installs wvkbd-mobintl in /usr/sbin on the physical SL101.
            // Use standard binary directories independently of panel PATH.
            let paths = executable_search_paths(descriptor.executable);
            let installed = if paths.iter().any(|path| path.is_file()) {
                Evidence::Yes
            } else {
                Evidence::No
            };
            let running = process_names.running(descriptor.executable);
            FeatureStatus {
                id: descriptor.id.into(),
                label: descriptor.label.into(),
                installed,
                configured: Evidence::Unknown,
                running,
                hardware_qualified: Evidence::Unknown,
            }
        })
        .collect()
}

fn executable_search_paths(executable: &str) -> [PathBuf; 4] {
    ["/usr/bin", "/usr/local/bin", "/usr/sbin", "/usr/local/sbin"]
        .map(|directory| PathBuf::from(directory).join(executable))
}

#[derive(Default)]
struct ProcessInventory {
    names: Vec<String>,
    complete: bool,
}

impl ProcessInventory {
    fn running(&self, executable: &str) -> Evidence {
        if self.names.iter().any(|name| name == executable) {
            Evidence::Yes
        } else if self.complete {
            Evidence::No
        } else {
            Evidence::Unknown
        }
    }
}

fn read_process_names(proc_root: &Path) -> ProcessInventory {
    read_process_names_bounded(proc_root, 4096)
}

fn read_process_names_bounded(proc_root: &Path, max_entries: usize) -> ProcessInventory {
    let mut inventory = ProcessInventory::default();
    let Ok(entries) = fs::read_dir(proc_root) else {
        return inventory;
    };
    inventory.complete = true;
    // Keep positive observations even if another entry is unreadable or the
    // scan reaches its bound. Only a complete scan can establish absence.
    for (index, entry) in entries.enumerate() {
        if index >= max_entries {
            inventory.complete = false;
            break;
        }
        let Ok(entry) = entry else {
            inventory.complete = false;
            continue;
        };
        if !entry
            .file_name()
            .to_string_lossy()
            .bytes()
            .all(|byte| byte.is_ascii_digit())
        {
            continue;
        }
        match fs::read(entry.path().join("cmdline")) {
            Ok(command) => {
                // An empty cmdline is normal for kernel threads and zombies.
                if let Some(argv0) = command.split(|byte| *byte == 0).next() {
                    use std::os::unix::ffi::OsStrExt;
                    if let Some(name) = Path::new(std::ffi::OsStr::from_bytes(argv0)).file_name() {
                        inventory.names.push(name.to_string_lossy().into_owned());
                    }
                }
            }
            Err(_) => inventory.complete = false,
        }
    }
    inventory
}

#[cfg(test)]
mod tests {
    use super::*;

    struct ProcFixture(PathBuf);

    impl ProcFixture {
        fn new() -> Self {
            static NEXT_ID: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let root = std::env::temp_dir().join(format!(
                "nuraloumi-feature-proc-{}-{}",
                std::process::id(),
                NEXT_ID.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
            ));
            fs::create_dir(&root).unwrap();
            Self(root)
        }

        fn cmdline(&self, pid: &str, bytes: &[u8]) {
            let dir = self.0.join(pid);
            fs::create_dir(&dir).unwrap();
            fs::write(dir.join("cmdline"), bytes).unwrap();
        }
    }

    impl Drop for ProcFixture {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn unreadable_process_does_not_prove_absence() {
        let fixture = ProcFixture::new();
        fs::create_dir_all(fixture.0.join("101/cmdline")).unwrap();
        fixture.cmdline("102", b"/usr/sbin/wvkbd-mobintl\0-H\x00240\0");
        let inventory = read_process_names(&fixture.0);
        assert_eq!(inventory.running("mako"), Evidence::Unknown);
        assert_eq!(inventory.running("wvkbd-mobintl"), Evidence::Yes);
    }

    #[test]
    fn complete_process_scan_proves_absence() {
        let fixture = ProcFixture::new();
        fixture.cmdline("101", b"/usr/bin/mako\0--flag\0");
        fixture.cmdline("102", b"");
        fs::create_dir(fixture.0.join("self")).unwrap();
        let inventory = read_process_names(&fixture.0);
        assert_eq!(inventory.running("mako"), Evidence::Yes);
        assert_eq!(inventory.running("wvkbd-mobintl"), Evidence::No);
    }

    #[test]
    fn missing_proc_and_scan_limit_are_unknown() {
        let fixture = ProcFixture::new();
        assert_eq!(
            read_process_names(&fixture.0.join("missing")).running("mako"),
            Evidence::Unknown
        );
        fixture.cmdline("101", b"mako\0");
        let inventory = read_process_names_bounded(&fixture.0, 0);
        assert_eq!(inventory.running("mako"), Evidence::Unknown);
        assert_eq!(inventory.running("wvkbd-mobintl"), Evidence::Unknown);
    }

    #[test]
    fn alpine_sbin_package_is_in_feature_inventory() {
        let paths = executable_search_paths("wvkbd-mobintl");
        assert!(paths.contains(&PathBuf::from("/usr/sbin/wvkbd-mobintl")));
        assert_eq!(paths.len(), 4);
    }

    #[test]
    fn installed_is_not_enabled_or_qualified() {
        let feature = FeatureStatus {
            id: "slider".into(),
            label: "Slider".into(),
            installed: Evidence::Yes,
            configured: Evidence::No,
            running: Evidence::No,
            hardware_qualified: Evidence::Unknown,
        };
        assert_eq!(
            feature.detail(),
            "Installed: yes · Enabled: no · Running: no · Hardware: unknown"
        );
    }

    #[test]
    fn running_unavailable_and_unknown_are_distinct() {
        let mut feature = FeatureStatus {
            id: "test".into(),
            label: "Test".into(),
            installed: Evidence::No,
            configured: Evidence::Unknown,
            running: Evidence::Unknown,
            hardware_qualified: Evidence::Unknown,
        };
        assert!(feature.detail().contains("Installed: no"));
        feature.running = Evidence::Yes;
        assert!(feature.detail().contains("Running: yes"));
        assert_eq!(feature.hardware_qualified, Evidence::Unknown);
    }
}
