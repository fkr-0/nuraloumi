//! Typed battery presentation from the existing power_supply snapshot.
use crate::{ProviderValue, ValueState};
use nuraloumi_providers::{battery::PowerSupplyKind, BatterySnapshot, Health};
use serde::{Deserialize, Serialize};

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ExternalPower {
    Connected,
    Disconnected,
    #[default]
    Unknown,
}

impl ExternalPower {
    pub fn label(self) -> &'static str {
        match self {
            Self::Connected => "AC connected",
            Self::Disconnected => "AC disconnected",
            Self::Unknown => "AC unknown",
        }
    }
}

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct BatteryDetails {
    #[serde(default)]
    pub capacity_percent: Option<u8>,
    #[serde(default)]
    pub charging: Option<bool>,
    #[serde(default)]
    pub external_power: ExternalPower,
}

impl BatteryDetails {
    pub fn from_snapshot(snapshot: &BatterySnapshot) -> Self {
        let mut offline = false;
        let mut unknown = false;
        let mut external_power = ExternalPower::Unknown;
        for adapter in snapshot
            .supplies
            .iter()
            .filter(|s| s.kind == PowerSupplyKind::Adapter)
        {
            match adapter.online {
                Some(true) => {
                    external_power = ExternalPower::Connected;
                    break;
                }
                Some(false) => offline = true,
                None => unknown = true,
            }
        }
        if external_power != ExternalPower::Connected && offline && !unknown {
            external_power = ExternalPower::Disconnected;
        }
        let battery = selected_battery(snapshot);
        Self {
            capacity_percent: battery
                .and_then(|s| s.capacity_percent)
                .filter(|p| *p <= 100),
            charging: battery.and_then(|s| s.charging),
            external_power,
        }
    }
}

fn selected_battery(
    snapshot: &BatterySnapshot,
) -> Option<&nuraloumi_providers::battery::PowerSupply> {
    let mut batteries = snapshot
        .supplies
        .iter()
        .filter(|s| s.kind == PowerSupplyKind::Battery);
    batteries
        .clone()
        .find(|s| s.capacity_percent.is_some_and(|p| p <= 100))
        .or_else(|| batteries.next())
}

/// Keep battery availability distinct from the known external-power state.
pub fn battery_provider_value(snapshot: &BatterySnapshot) -> ProviderValue {
    let details = BatteryDetails::from_snapshot(snapshot);
    let status = selected_battery(snapshot)
        .and_then(|s| s.status.as_deref())
        .filter(|s| !s.is_empty());
    let mut parts = Vec::new();
    if let Some(percent) = details.capacity_percent {
        parts.push(format!("{percent}%"));
    }
    if let Some(status) = status {
        parts.push(status.to_owned());
    }
    parts.push(details.external_power.label().into());
    let mut state = if snapshot.meta.stale {
        ValueState::Stale
    } else {
        match snapshot.meta.health {
            Health::Healthy => ValueState::Ready,
            Health::Degraded => ValueState::Stale,
            Health::Unavailable => ValueState::Unavailable,
        }
    };
    let mut issues = snapshot.issues.clone();
    if details.capacity_percent.is_none() && matches!(state, ValueState::Ready | ValueState::Stale)
    {
        state = ValueState::Unavailable;
        issues.push("no battery capacity available".into());
    }
    ProviderValue {
        state,
        value: Some(parts.join(" · ")),
        message: (!issues.is_empty()).then(|| issues.join("; ")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use nuraloumi_providers::{BatteryProvider, Provider};
    use std::{
        fs,
        path::PathBuf,
        sync::atomic::{AtomicU64, Ordering},
    };
    static NEXT: AtomicU64 = AtomicU64::new(0);

    struct Fixture(PathBuf);
    impl Fixture {
        fn new() -> Self {
            let path = std::env::temp_dir().join(format!(
                "nura-panel-ac-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
        fn field(&self, supply: &str, name: &str, value: &str) {
            let path = self.0.join(supply);
            fs::create_dir_all(&path).unwrap();
            fs::write(path.join(name), value).unwrap();
        }
        fn snapshot(&self) -> BatterySnapshot {
            BatteryProvider::new(&self.0).snapshot().unwrap()
        }
        fn details(&self) -> BatteryDetails {
            BatteryDetails::from_snapshot(&self.snapshot())
        }
    }
    impl Drop for Fixture {
        fn drop(&mut self) {
            fs::remove_dir_all(&self.0).unwrap();
        }
    }

    #[test]
    fn actual_sysfs_adapter_transitions_are_independent_of_charging() {
        let f = Fixture::new();
        f.field("BAT0", "type", "Battery");
        f.field("BAT0", "capacity", "100");
        f.field("BAT0", "status", "Full");
        f.field("BAT0", "online", "1"); // not adapter evidence
        assert_eq!(f.details().external_power, ExternalPower::Unknown);
        f.field("AC", "type", "Mains");
        f.field("AC", "online", "0");
        assert_eq!(
            f.details(),
            BatteryDetails {
                capacity_percent: Some(100),
                charging: Some(false),
                external_power: ExternalPower::Disconnected
            }
        );
        f.field("AC", "online", "1");
        assert_eq!(f.details().external_power, ExternalPower::Connected);
        assert_eq!(f.details().charging, Some(false));
        assert_eq!(
            battery_provider_value(&f.snapshot()).value.as_deref(),
            Some("100% · Full · AC connected")
        );
        f.field("BAT0", "status", "Not charging");
        assert_eq!(f.details().charging, Some(false));
        f.field("BAT0", "capacity", "74");
        f.field("BAT0", "status", "Charging");
        assert_eq!(f.details().charging, Some(true));
        f.field("AC", "online", "0");
        assert_eq!(f.details().external_power, ExternalPower::Disconnected);
        assert_eq!(f.details().charging, Some(true));
        f.field("AC", "online", "garbage");
        assert_eq!(f.details().external_power, ExternalPower::Unknown);
        assert_eq!(
            battery_provider_value(&f.snapshot()).state,
            ValueState::Stale
        );
        fs::remove_file(f.0.join("AC/online")).unwrap();
        assert_eq!(f.details().external_power, ExternalPower::Unknown);
    }

    #[test]
    fn multiple_adapters_require_all_known_offline_or_any_online() {
        let f = Fixture::new();
        assert_eq!(f.details(), BatteryDetails::default());
        f.field("AC", "type", "Mains");
        f.field("AC", "online", "0");
        f.field("USB", "type", "USB_C");
        assert_eq!(f.details().external_power, ExternalPower::Unknown);
        f.field("USB", "online", "0");
        assert_eq!(f.details().external_power, ExternalPower::Disconnected);
        f.field("USB", "online", "1");
        f.field("AC", "online", "bad");
        f.field("USB", "capacity", "100");
        assert_eq!(
            f.details(),
            BatteryDetails {
                external_power: ExternalPower::Connected,
                ..BatteryDetails::default()
            }
        );
        let value = battery_provider_value(&f.snapshot());
        assert_eq!(value.state, ValueState::Unavailable);
        assert_eq!(value.value.as_deref(), Some("AC connected"));
        assert!(value.message.unwrap().contains("invalid online"));
    }

    #[test]
    fn typed_fixture_roundtrip_and_missing_fields_are_honest() {
        let details = BatteryDetails {
            capacity_percent: Some(100),
            charging: Some(false),
            external_power: ExternalPower::Connected,
        };
        let json = serde_json::to_string(&details).unwrap();
        assert_eq!(
            serde_json::from_str::<BatteryDetails>(&json).unwrap(),
            details
        );
        assert_eq!(
            serde_json::from_str::<BatteryDetails>("{}").unwrap(),
            BatteryDetails::default()
        );
    }
}
