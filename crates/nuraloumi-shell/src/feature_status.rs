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
            let running = match &process_names {
                Some(names) => {
                    if names.iter().any(|name| name == descriptor.executable) {
                        Evidence::Yes
                    } else {
                        Evidence::No
                    }
                }
                None => Evidence::Unknown,
            };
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

fn read_process_names(proc_root: &Path) -> Option<Vec<String>> {
    let entries = fs::read_dir(proc_root).ok()?;
    let mut names = Vec::new();
    // Bounded scan on the memory-constrained SL101. Truncation means we cannot
    // establish process absence, so callers should keep running=unknown.
    for (index, entry) in entries.enumerate() {
        if index >= 4096 {
            return None;
        }
        let entry = entry.ok()?;
        if !entry
            .file_name()
            .to_string_lossy()
            .bytes()
            .all(|byte| byte.is_ascii_digit())
        {
            continue;
        }
        if let Ok(command) = fs::read(entry.path().join("cmdline")) {
            if let Some(argv0) = command.split(|byte| *byte == 0).next() {
                if let Some(name) =
                    Path::new(std::str::from_utf8(argv0).unwrap_or_default()).file_name()
                {
                    names.push(name.to_string_lossy().into_owned());
                }
            }
        }
    }
    Some(names)
}

#[cfg(test)]
mod tests {
    use super::*;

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
