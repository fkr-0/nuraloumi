//! NuraLoumi-owned native browser chrome model.
//!
//! All rendering is performed by NuraLoumi's Cairo/wl_shm renderer. WPE
//! and Soie are independent native engines using the shared BrowserRpc
//! contract; neither draws this toolbar or handles its chrome actions.

mod activation;
pub mod scene;
mod transport;

pub use activation::connect_or_start_default;
use nuraloumi_core::{MenuAction, MenuItem, MenuModel};
use serde::{Deserialize, Serialize};
use serde_json::Value;
pub use transport::NativeBrowser;

pub const MAX_TABS: usize = 6;
pub const MAX_BOOKMARK_PAGE: usize = 8;
const MAX_LABEL_CHARACTERS: usize = 88;
const MAX_ADDRESS: usize = 4096;

pub trait BrowserRpc {
    fn request(&mut self, command: &str, argument: Option<&str>) -> Result<Value, String>;

    /// Legacy in-process fixtures implement the WPE command contract.
    /// Native transports must explicitly select their capability source.
    fn capabilities(&mut self) -> Result<BrowserCapabilities, String> {
        Ok(BrowserCapabilities::legacy("WPE-compatible fixture"))
    }
}

/// Shared chrome capabilities, not a claim about page-level web compatibility.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BrowserCapabilities {
    backend: &'static str,
    navigation: bool,
    history: bool,
    tabs: bool,
    bookmarks: bool,
    recent: bool,
    stop: bool,
}

impl BrowserCapabilities {
    pub(crate) fn legacy(backend: &'static str) -> Self {
        Self {
            backend,
            navigation: true,
            history: true,
            tabs: true,
            bookmarks: true,
            recent: true,
            stop: true,
        }
    }

    /// Missing or malformed flags never imply WPE support.
    pub fn from_soie(value: &Value) -> Result<Self, String> {
        if value.get("backend").and_then(Value::as_str) != Some("soie")
            || value.get("protocol").and_then(Value::as_u64) != Some(1)
        {
            return Err("Unsupported Soie capability protocol".into());
        }
        let flag = |name| {
            value
                .get(name)
                .and_then(Value::as_bool)
                .ok_or_else(|| format!("Missing or invalid Soie capability: {name}"))
        };
        Ok(Self {
            backend: "Soie",
            navigation: flag("navigation")?,
            history: flag("history")?,
            tabs: flag("tabs")?,
            bookmarks: flag("bookmarks")?,
            recent: flag("recent")?,
            stop: flag("stop")?,
        })
    }

    fn supports(self, kind: &str) -> bool {
        match kind {
            "browser.address" | "browser.go" | "browser.reload" => self.navigation,
            "browser.back" | "browser.forward" => self.history,
            "browser.stop" => self.stop,
            "browser.tab.new" | "browser.tab.select" | "browser.tab.close" => self.tabs,
            "browser.bookmark.toggle" | "browser.bookmark.open" | "browser.bookmark.page" => {
                self.bookmarks
            }
            "browser.bookmark.goto" => self.bookmarks && self.navigation,
            "browser.history.open" => self.recent,
            "browser.history.goto" => self.recent && self.navigation,
            "browser.bookmark.hide" | "browser.history.hide" => true,
            _ => false,
        }
    }
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize, Serialize)]
pub struct Tab {
    #[serde(default)]
    pub uri: String,
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub loading: bool,
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize, Serialize)]
pub struct Bookmark {
    pub url: String,
    pub title: String,
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize, Serialize)]
pub struct PageStatus {
    #[serde(default)]
    pub uri: String,
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub is_loading: bool,
    #[serde(default)]
    pub can_go_back: bool,
    #[serde(default)]
    pub can_go_forward: bool,
    #[serde(default)]
    pub bookmarked: bool,
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize, Serialize)]
pub struct TabsStatus {
    pub tabs: Vec<Tab>,
    pub active: usize,
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize, Serialize)]
pub struct BookmarksStatus {
    pub entries: Vec<Bookmark>,
    pub total: usize,
    pub offset: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BrowserUi {
    pub page: PageStatus,
    pub tabs: TabsStatus,
    pub capabilities: Option<BrowserCapabilities>,
    pub recent_open: bool,
    pub recent_entries: Vec<String>,
    pub bookmarks: BookmarksStatus,
    pub bookmark_page: usize,
    pub bookmarks_open: bool,
    pub editing_address: bool,
    pub address: String,
    pub status: String,
}

impl Default for BrowserUi {
    fn default() -> Self {
        Self {
            page: PageStatus::default(),
            capabilities: None,
            recent_open: false,
            recent_entries: Vec::new(),
            tabs: TabsStatus {
                tabs: vec![Tab::default()],
                active: 0,
            },
            bookmarks: BookmarksStatus::default(),
            bookmark_page: 0,
            bookmarks_open: false,
            editing_address: false,
            address: String::new(),
            status: "Browser engine not connected".into(),
        }
    }
}

fn sanitize(text: &str, max: usize) -> String {
    let mut result: String = text
        .chars()
        .filter(|character| !character.is_control())
        .take(max)
        .collect();
    if text.chars().count() > max {
        result.push('…');
    }
    result
}

fn action(id: &str, label: impl Into<String>, kind: &str, payload: impl Into<String>) -> MenuItem {
    MenuItem::action(
        id,
        label.into(),
        MenuAction::Custom {
            kind: kind.into(),
            payload: payload.into(),
        },
    )
}

impl BrowserUi {
    /// A fully offline fixture for tests, UI sketches and recovery desktops.
    pub fn fixture() -> Self {
        Self {
            capabilities: Some(BrowserCapabilities::legacy("WPE-compatible fixture")),
            recent_open: false,
            recent_entries: Vec::new(),
            page: PageStatus {
                uri: "https://example.org/welcome".into(),
                title: "Welcome to NuraLoumi".into(),
                can_go_back: true,
                bookmarked: true,
                ..PageStatus::default()
            },
            tabs: TabsStatus {
                tabs: vec![
                    Tab {
                        uri: "https://example.org/welcome".into(),
                        title: "Welcome".into(),
                        loading: false,
                    },
                    Tab {
                        uri: "https://example.org/docs".into(),
                        title: "Documentation".into(),
                        loading: false,
                    },
                ],
                active: 0,
            },
            bookmarks: BookmarksStatus {
                entries: vec![
                    Bookmark {
                        url: "https://example.org/welcome".into(),
                        title: "Welcome".into(),
                    },
                    Bookmark {
                        url: "https://example.org/docs".into(),
                        title: "Documentation".into(),
                    },
                ],
                total: 2,
                offset: 0,
            },
            bookmark_page: 0,
            bookmarks_open: true,
            editing_address: false,
            address: "https://example.org/welcome".into(),
            status: "Offline UI fixture — no WPE engine or web traffic".into(),
        }
    }

    pub fn refresh(&mut self, rpc: &mut impl BrowserRpc) -> Result<(), String> {
        // One negotiation per chrome connection, never per repaint.
        let caps = match self.capabilities {
            Some(caps) => caps,
            None => rpc.capabilities()?,
        };
        let raw_page = rpc.request("uri", None)?;
        let failed = raw_page.get("load_status").and_then(Value::as_str) == Some("failed");
        let page: PageStatus = serde_json::from_value(raw_page)
            .map_err(|_| "Malformed browser page status".to_owned())?;
        let tabs: TabsStatus = serde_json::from_value(rpc.request("tabs", None)?)
            .map_err(|_| "Malformed browser tabs status".to_owned())?;
        if tabs.tabs.is_empty() || tabs.tabs.len() > MAX_TABS || tabs.active >= tabs.tabs.len() {
            return Err("Invalid browser tab count or active tab index".into());
        }
        // Hidden bookmark rows cannot affect the visible chrome. Avoid one
        // bounded IPC round trip and JSON decode on every loading/idle poll;
        // opening or paging the list always refreshes it before display.
        if !caps.recent {
            self.recent_open = false;
            self.recent_entries.clear();
        }
        if !caps.bookmarks {
            self.bookmarks_open = false;
            self.bookmark_page = 0;
            self.bookmarks = BookmarksStatus::default();
        }
        if self.bookmarks_open {
            let page_number = self.bookmark_page.min(7);
            let bookmarks: BookmarksStatus =
                serde_json::from_value(rpc.request("bookmarks", Some(&page_number.to_string()))?)
                    .map_err(|_| "Malformed bookmark state".to_owned())?;
            if bookmarks.entries.len() > MAX_BOOKMARK_PAGE
                || bookmarks.total > 64
                || bookmarks.offset != page_number * MAX_BOOKMARK_PAGE
            {
                return Err("Unbounded or inconsistent bookmark state".into());
            }
            self.bookmarks = bookmarks;
        }
        if !self.editing_address {
            self.address = page.uri.clone();
        }
        self.page = page;
        self.tabs = tabs;
        self.capabilities = Some(caps);
        self.status = if failed {
            "Page load failed — retry or edit address".into()
        } else {
            String::new()
        };
        Ok(())
    }

    fn supports(&self, kind: &str) -> bool {
        self.capabilities.is_some_and(|caps| caps.supports(kind))
    }

    pub fn focus_address(&mut self) {
        if !self.supports("browser.address") {
            return;
        }
        self.editing_address = true;
        self.address = self.page.uri.clone();
    }

    pub fn text_input(&mut self, text: &str) {
        if self.editing_address
            && self.address.len().saturating_add(text.len()) <= MAX_ADDRESS
            && !text.chars().any(char::is_control)
        {
            self.address.push_str(text);
        }
    }

    pub fn backspace(&mut self) {
        if self.editing_address {
            self.address.pop();
        }
    }

    pub fn cancel_address(&mut self) {
        self.editing_address = false;
        self.address = self.page.uri.clone();
    }

    fn command(
        &mut self,
        rpc: &mut impl BrowserRpc,
        cmd: &str,
        arg: Option<&str>,
    ) -> Result<(), String> {
        rpc.request(cmd, arg)?;
        self.refresh(rpc)
    }

    pub fn submit_address(&mut self, rpc: &mut impl BrowserRpc) -> Result<(), String> {
        if !self.supports("browser.go") {
            return Err("Navigation unavailable for this browser backend".into());
        }
        let entered = self.address.trim();
        if entered.is_empty() {
            return Err("Enter an HTTP(S) address".into());
        }
        let candidate = if entered.starts_with("http://") || entered.starts_with("https://") {
            entered.to_owned()
        } else {
            format!("https://{entered}")
        };
        if candidate.len() > MAX_ADDRESS
            || candidate.chars().any(char::is_control)
            || !(candidate.starts_with("http://") || candidate.starts_with("https://"))
        {
            return Err("Address must be an absolute HTTP(S) URL".into());
        }
        self.command(rpc, "open", Some(&candidate))?;
        self.editing_address = false;
        self.address = self.page.uri.clone();
        Ok(())
    }

    pub fn activate(
        &mut self,
        action: MenuAction,
        rpc: &mut impl BrowserRpc,
    ) -> Result<(), String> {
        let MenuAction::Custom { kind, payload } = action else {
            return Ok(());
        };
        if !self.supports(&kind) {
            let message = "Action unavailable for this browser backend".to_owned();
            self.status = message.clone();
            return Err(message);
        }
        let result = match kind.as_str() {
            "browser.address" => {
                self.focus_address();
                Ok(())
            }
            "browser.go" => self.submit_address(rpc),
            "browser.back" => self.command(rpc, "back", None),
            "browser.forward" => self.command(rpc, "forward", None),
            "browser.reload" => self.command(rpc, "reload", None),
            "browser.stop" => self.command(rpc, "stop", None),
            "browser.tab.new" => self.command(rpc, "tab-new", None),
            "browser.tab.select" => self.command(rpc, "tab-select", Some(&payload)),
            "browser.tab.close" => self.command(rpc, "tab-close", Some(&payload)),
            "browser.bookmark.toggle" => self.command(rpc, "bookmark-toggle", None),
            "browser.bookmark.open" => {
                self.bookmarks_open = true;
                let result = self.refresh(rpc);
                if result.is_err() {
                    // Never reveal previously cached rows if reopening fails.
                    self.bookmarks_open = false;
                }
                result
            }
            "browser.bookmark.hide" => {
                self.bookmarks_open = false;
                Ok(())
            }
            "browser.bookmark.goto" | "browser.history.goto" => {
                self.command(rpc, "open", Some(&payload))
            }
            "browser.history.open" => {
                // A fresh bounded snapshot on demand, not another idle RPC.
                self.recent_open = false;
                self.recent_entries.clear();
                let result = rpc.request("recent", None).and_then(|value| {
                    let entries: Vec<String> = serde_json::from_value(
                        value
                            .get("entries")
                            .cloned()
                            .ok_or("Missing recent entries")?,
                    )
                    .map_err(|_| "Malformed recent entries".to_owned())?;
                    if entries.len() > 8
                        || value.get("count").and_then(Value::as_u64) != Some(entries.len() as u64)
                        || entries.iter().any(|url| {
                            url.len() > 320
                                || url.chars().any(char::is_control)
                                || !(url.starts_with("https://") || url.starts_with("http://"))
                        })
                    {
                        return Err("Invalid recent history snapshot".into());
                    }
                    Ok(entries)
                });
                match result {
                    Ok(entries) => {
                        self.recent_entries = entries;
                        self.recent_open = true;
                        self.status.clear();
                        Ok(())
                    }
                    Err(error) => Err(error),
                }
            }
            "browser.history.hide" => {
                self.recent_open = false;
                self.recent_entries.clear();
                Ok(())
            }
            "browser.bookmark.page" => {
                let previous = self.bookmark_page;
                self.bookmark_page = payload.parse::<usize>().unwrap_or(0).min(7);
                let result = self.refresh(rpc);
                if result.is_err() {
                    // Keep the visible cached rows paired with their page.
                    self.bookmark_page = previous;
                }
                result
            }
            _ => Ok(()),
        };
        if let Err(message) = &result {
            self.status = message.clone();
        }
        result
    }

    pub fn menu(&self) -> MenuModel {
        let mut items = Vec::new();
        // Dedicated tab strip in the Cairo layout, fixed outside scrolling.
        for (index, tab) in self.tabs.tabs.iter().take(MAX_TABS).enumerate() {
            let label = if tab.title.trim().is_empty() {
                if tab.uri.is_empty() || tab.uri == "about:blank" {
                    format!("Tab {}", index + 1)
                } else {
                    sanitize(&tab.uri, 16)
                }
            } else {
                sanitize(&tab.title, 16)
            };
            let mut item = action(
                &format!("browser.tab.{index}"),
                label,
                "browser.tab.select",
                index.to_string(),
            );
            if index == self.tabs.active {
                item = item.with_subtitle("Active tab");
            }
            item.enabled = index != self.tabs.active && self.supports("browser.tab.select");
            items.push(item);
        }

        items.push(MenuItem::status("browser.address.header", "Address bar"));
        let address = sanitize(&self.address, MAX_LABEL_CHARACTERS);
        let mut address_item = action(
            "browser.address",
            format!(
                "{} {}",
                if self.editing_address { "✎" } else { "⌕" },
                address
            ),
            "browser.address",
            "",
        )
        .with_subtitle(if self.editing_address {
            "Typing address · Enter to open · Escape to cancel"
        } else {
            "Tap to edit · keyboard input supported"
        });
        address_item.enabled = self.supports("browser.address");
        items.push(address_item);
        let mut go = action("browser.go", "↗ Go to address", "browser.go", "");
        go.enabled = self.supports("browser.go");
        items.push(go);
        items.push(MenuItem::separator("browser.nav.separator"));

        for (id, label, kind, enabled) in [
            (
                "browser.back",
                "← Back",
                "browser.back",
                self.page.can_go_back,
            ),
            (
                "browser.forward",
                "→ Forward",
                "browser.forward",
                self.page.can_go_forward,
            ),
            (
                "browser.reload",
                "⟳ Reload",
                "browser.reload",
                !self.page.is_loading,
            ),
            (
                "browser.stop",
                if self.supports("browser.stop") {
                    "■ Stop"
                } else {
                    "Stop unavailable"
                },
                "browser.stop",
                self.page.is_loading,
            ),
            (
                "browser.tab.new",
                "+ New tab",
                "browser.tab.new",
                self.tabs.tabs.len() < MAX_TABS,
            ),
            (
                "browser.tab.close",
                "× Close current tab",
                "browser.tab.close",
                self.tabs.tabs.len() > 1,
            ),
        ] {
            let mut item = action(id, label, kind, self.tabs.active.to_string());
            item.enabled = enabled && self.supports(kind);
            items.push(item);
        }
        let mut bookmark_toggle = action(
            "browser.bookmark.toggle",
            if !self.supports("browser.bookmark.toggle") {
                "Bookmarks unavailable"
            } else if self.page.bookmarked {
                "★ Remove bookmark"
            } else {
                "☆ Save bookmark"
            },
            "browser.bookmark.toggle",
            "",
        );
        bookmark_toggle.enabled = self.supports("browser.bookmark.toggle");
        items.push(bookmark_toggle);
        let mut bookmark_expand = action(
            "browser.bookmark.expand",
            if !self.supports("browser.bookmark.open") {
                "No bookmark list"
            } else if self.bookmarks_open {
                "▴ Hide bookmarks"
            } else {
                "▾ Bookmarks"
            },
            if self.bookmarks_open {
                "browser.bookmark.hide"
            } else {
                "browser.bookmark.open"
            },
            "",
        );
        bookmark_expand.enabled = self.supports("browser.bookmark.open");
        items.push(bookmark_expand);
        if !self.status.is_empty() {
            items.push(MenuItem::status(
                "browser.status",
                sanitize(&self.status, 96),
            ));
        }
        if let Some(caps) = self.capabilities {
            if caps.backend != "WPE-compatible fixture" {
                items.push(MenuItem::status(
                    "browser.backend",
                    format!(
                        "{} · Backend selected at launch · No shared media controls",
                        caps.backend
                    ),
                ));
            }
        }
        let mut history = action(
            "browser.history.expand",
            if !self.supports("browser.history.open") {
                "Recent history unavailable"
            } else if self.recent_open {
                "▴ Hide recent history"
            } else {
                "▾ Recent history"
            },
            if self.recent_open {
                "browser.history.hide"
            } else {
                "browser.history.open"
            },
            "",
        );
        history.enabled = self.supports("browser.history.open");
        items.push(history);
        if self.recent_open && self.supports("browser.history.open") {
            if self.recent_entries.is_empty() {
                items.push(MenuItem::status("browser.history.empty", "No recent pages"));
            }
            for (index, url) in self.recent_entries.iter().enumerate() {
                let mut row = action(
                    &format!("browser.history.{index}"),
                    sanitize(url, 72),
                    "browser.history.goto",
                    url.clone(),
                );
                row.enabled = self.supports("browser.history.goto");
                items.push(row);
            }
        }
        if self.bookmarks_open && self.supports("browser.bookmark.open") {
            items.push(MenuItem::status(
                "browser.bookmark.header",
                format!("Saved pages · {} total", self.bookmarks.total),
            ));
            for (index, bookmark) in self.bookmarks.entries.iter().enumerate() {
                let mut row = action(
                    &format!("browser.bookmark.{index}"),
                    format!("★ {}", sanitize(&bookmark.title, 48)),
                    "browser.bookmark.goto",
                    bookmark.url.clone(),
                )
                .with_subtitle(sanitize(&bookmark.url, 72));
                row.enabled = self.supports("browser.bookmark.goto");
                items.push(row);
            }
            if self.bookmark_page > 0 {
                items.push(action(
                    "browser.bookmark.previous",
                    "← Earlier bookmarks",
                    "browser.bookmark.page",
                    (self.bookmark_page - 1).to_string(),
                ));
            }
            if (self.bookmark_page + 1) * MAX_BOOKMARK_PAGE < self.bookmarks.total {
                items.push(action(
                    "browser.bookmark.next",
                    "More bookmarks →",
                    "browser.bookmark.page",
                    (self.bookmark_page + 1).to_string(),
                ));
            }
        }
        MenuModel::new("browser", "Nura Browser", items)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct FakeRpc;
    impl BrowserRpc for FakeRpc {
        fn request(&mut self, cmd: &str, argument: Option<&str>) -> Result<Value, String> {
            match cmd {
                "uri" => Ok(serde_json::json!({
                    "uri": "https://example.org/", "title": "Example",
                    "can_go_back": true, "bookmarked": true
                })),
                "tabs" => Ok(serde_json::json!({
                    "active": 0, "tabs": [{"uri":"https://example.org/","title":"Example"}]
                })),
                "bookmarks" => Ok(serde_json::json!({
                    "offset":argument.unwrap_or("0").parse::<usize>().unwrap()*8,
                    "total":1, "entries":[{"url":"https://example.org/","title":"Example"}]
                })),
                "open" | "tab-new" | "tab-select" | "tab-close" | "bookmark-toggle" | "back"
                | "forward" | "reload" | "stop" => Ok(Value::Null),
                _ => Err("unexpected browser command".into()),
            }
        }
    }

    /// Simulate an in-page WebKit link: the chrome receives no input event,
    /// only a different snapshot on its next bounded IPC refresh.
    struct ExternalLinkRpc {
        phase: usize,
    }

    impl BrowserRpc for ExternalLinkRpc {
        fn request(&mut self, cmd: &str, _argument: Option<&str>) -> Result<Value, String> {
            let (uri, title, loading, back) = match self.phase {
                0 => ("https://example.org/one", "First", false, false),
                1 => ("https://example.org/two", "Second", true, true),
                _ => ("https://example.org/two", "Second", false, true),
            };
            match cmd {
                "uri" => Ok(serde_json::json!({
                    "uri": uri, "title": title, "is_loading": loading,
                    "can_go_back": back, "can_go_forward": false,
                    "bookmarked": false
                })),
                "tabs" => Ok(serde_json::json!({
                    "active": 0,
                    "tabs": [{"uri": uri, "title": title, "loading": loading},
                             {"uri": "https://example.org/other", "title": "Other", "loading": false}]
                })),
                "bookmarks" => Ok(serde_json::json!({
                    "offset": 0, "total": 0, "entries": []
                })),
                _ => Err("unexpected external-link mock command".into()),
            }
        }
    }

    #[test]
    fn external_webkit_link_refreshes_address_tabs_and_history_without_chrome_input() {
        let mut ui = BrowserUi::default();
        let mut rpc = ExternalLinkRpc { phase: 0 };
        ui.refresh(&mut rpc).unwrap();
        assert_eq!(ui.address, "https://example.org/one");
        assert!(!ui.menu().item_by_id("browser.back").unwrap().enabled);

        rpc.phase = 1;
        ui.refresh(&mut rpc).unwrap();
        assert_eq!(ui.address, "https://example.org/two");
        assert!(ui.menu().item_by_id("browser.back").unwrap().enabled);
        assert!(ui.menu().item_by_id("browser.stop").unwrap().enabled);
        assert!(!ui.menu().item_by_id("browser.reload").unwrap().enabled);

        rpc.phase = 2;
        ui.refresh(&mut rpc).unwrap();
        assert_eq!(ui.tabs.tabs[0].title, "Second");
        assert!(!ui.menu().item_by_id("browser.stop").unwrap().enabled);
        assert!(ui.menu().item_by_id("browser.reload").unwrap().enabled);
        assert!(ui.menu().item_by_id("browser.tab.1").unwrap().enabled);

        ui.focus_address();
        ui.address.clear();
        ui.text_input("example.net/draft");
        rpc.phase = 0;
        ui.refresh(&mut rpc).unwrap();
        assert_eq!(ui.address, "example.net/draft");
        ui.cancel_address();
        assert_eq!(ui.address, "https://example.org/one");
    }

    #[test]
    fn fixture_has_real_menu_actions_and_horizontal_tabs() {
        let ui = BrowserUi::fixture();
        let menu = ui.menu();
        assert!(menu.items[0].id.starts_with("browser.tab."));
        assert!(!menu.items[0].enabled);
        assert!(menu.items[1].enabled);
        assert!(menu.item_by_id("browser.address").is_some());
        assert!(menu.item_by_id("browser.bookmark.0").is_some());
        assert!(menu.item_by_id("browser.tab.close").is_some());
        nuraloumi_core::validate_menu(&menu).unwrap();
    }

    #[test]
    fn address_editor_is_bounded_and_does_not_clobber_on_refresh() {
        let mut ui = BrowserUi::fixture();
        ui.focus_address();
        ui.address.clear();
        ui.text_input("example.net/path");
        ui.text_input("\n");
        assert_eq!(ui.address, "example.net/path");
        ui.backspace();
        assert_eq!(ui.address, "example.net/pat");
        ui.refresh(&mut FakeRpc).unwrap();
        assert_eq!(ui.address, "example.net/pat");
        ui.submit_address(&mut FakeRpc).unwrap();
        assert!(!ui.editing_address);
        assert_eq!(ui.page.uri, "https://example.org/");
    }

    #[test]
    fn collapsed_bookmarks_avoid_periodic_rpc_but_open_and_reopen_are_fresh() {
        #[derive(Default)]
        struct CountingRpc {
            pages: usize,
            tabs: usize,
            bookmarks: usize,
        }
        impl BrowserRpc for CountingRpc {
            fn request(&mut self, cmd: &str, argument: Option<&str>) -> Result<Value, String> {
                match cmd {
                    "uri" => self.pages += 1,
                    "tabs" => self.tabs += 1,
                    "bookmarks" => self.bookmarks += 1,
                    _ => {}
                }
                let mut fake = FakeRpc;
                fake.request(cmd, argument)
            }
        }

        let mut ui = BrowserUi::default();
        let mut rpc = CountingRpc::default();
        for _ in 0..64 {
            ui.refresh(&mut rpc).unwrap();
        }
        assert_eq!((rpc.pages, rpc.tabs, rpc.bookmarks), (64, 64, 0));
        assert!(ui.page.bookmarked); // Current-page star is still live.
        assert!(ui.bookmarks.entries.is_empty());

        ui.activate(
            MenuAction::Custom {
                kind: "browser.bookmark.open".into(),
                payload: String::new(),
            },
            &mut rpc,
        )
        .unwrap();
        assert_eq!(rpc.bookmarks, 1);
        assert_eq!(ui.bookmarks.total, 1);
        assert_eq!(ui.bookmarks.entries[0].title, "Example");

        ui.activate(
            MenuAction::Custom {
                kind: "browser.bookmark.hide".into(),
                payload: String::new(),
            },
            &mut rpc,
        )
        .unwrap();
        for _ in 0..64 {
            ui.refresh(&mut rpc).unwrap();
        }
        assert_eq!((rpc.pages, rpc.tabs, rpc.bookmarks), (129, 129, 1));
        ui.activate(
            MenuAction::Custom {
                kind: "browser.bookmark.open".into(),
                payload: String::new(),
            },
            &mut rpc,
        )
        .unwrap();
        assert_eq!((rpc.pages, rpc.tabs, rpc.bookmarks), (130, 130, 2));
    }

    #[test]
    fn bookmark_fetch_failure_does_not_expose_stale_rows_or_wrong_page() {
        struct FailingBookmarkRpc;
        impl BrowserRpc for FailingBookmarkRpc {
            fn request(&mut self, cmd: &str, argument: Option<&str>) -> Result<Value, String> {
                if cmd == "bookmarks" {
                    return Err("Bookmark storage unavailable".into());
                }
                let mut fake = FakeRpc;
                fake.request(cmd, argument)
            }
        }

        let mut ui = BrowserUi::default();
        ui.refresh(&mut FailingBookmarkRpc).unwrap();
        assert!(ui
            .activate(
                MenuAction::Custom {
                    kind: "browser.bookmark.open".into(),
                    payload: String::new(),
                },
                &mut FailingBookmarkRpc,
            )
            .is_err());
        assert!(!ui.bookmarks_open);
        assert!(ui.menu().item_by_id("browser.bookmark.0").is_none());
        assert_eq!(ui.status, "Bookmark storage unavailable");

        ui.bookmarks_open = true;
        ui.bookmark_page = 1;
        ui.refresh(&mut FakeRpc).unwrap();
        assert_eq!(ui.bookmarks.offset, 8);
        assert!(ui
            .activate(
                MenuAction::Custom {
                    kind: "browser.bookmark.page".into(),
                    payload: "2".into(),
                },
                &mut FailingBookmarkRpc,
            )
            .is_err());
        assert_eq!(ui.bookmark_page, 1);
        assert_eq!(ui.bookmarks.offset, 8);
    }

    #[test]
    fn bookmark_paging_and_snapshot_bounds_are_checked() {
        let mut ui = BrowserUi {
            bookmark_page: 1,
            bookmarks_open: true,
            ..BrowserUi::default()
        };
        ui.refresh(&mut FakeRpc).unwrap();
        assert_eq!(ui.bookmarks.offset, 8);
        assert!(ui.tabs.tabs.len() <= MAX_TABS);
        ui.activate(
            MenuAction::Custom {
                kind: "browser.bookmark.page".into(),
                payload: "3".into(),
            },
            &mut FakeRpc,
        )
        .unwrap();
        assert_eq!(ui.bookmark_page, 3);
    }
}
