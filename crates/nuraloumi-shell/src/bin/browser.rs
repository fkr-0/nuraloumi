//! Native NuraLoumi browser controls — no GTK, EGL, JS injection or TCP.
//!
//! The actual WebKit rendering surface belongs to the separate WPEPlatform
//! engine bundled in components/nura-browser-engine. This software-rendered
//! companion surface uses the existing NuraLoumi Wayland/Cairo contracts.

use nuraloumi_core::{MenuAction, MenuModel, MenuState, SemanticInput};
use nuraloumi_render_cairo::{CairoRenderer, Scene, Viewport};
use nuraloumi_shell::browser::scene::browser_scene;
use nuraloumi_shell::browser::{
    Bookmark, BrowserCapabilities, BrowserRpc, BrowserUi, NativeBrowser, PageStatus, Tab,
    MAX_BOOKMARK_PAGE, MAX_TABS,
};
use nuraloumi_shell::{load_config_or_default, ShellConfig, Theme};
use nuraloumi_wayland::{
    BackendError, Frame, Key, MenuConfig, PixelFormat, PlatformEvent, SurfaceId, WaylandBackend,
};
use serde_json::{json, Value};
use std::{env, path::PathBuf, process::ExitCode};

// Exercise the real child guard through the chrome monitor without a WPE
// installation, Wayland session, or another lane's activation adapter.
#[cfg(test)]
#[path = "../browser/supervisor.rs"]
mod supervisor;

#[derive(Default)]
struct Options {
    config: Option<PathBuf>,
    fixture: bool,
    headless: bool,
}

/// Swipe the lower list without changing fixed chrome or activating the row
/// that received the initial contact. The touch ID is compositor-owned.
#[derive(Default)]
struct BrowserScrollDrag {
    touch: Option<(i32, f64, f64)>,
}

impl BrowserScrollDrag {
    fn down(&mut self, id: i32, y: f64, scene: Option<&Scene>) {
        if let Some(scene) = scene {
            if self.touch.is_none()
                && scene.scroll.max_offset > 0.0
                && scene.scroll.viewport.contains(1.0, y)
            {
                self.touch = Some((id, y, y));
            }
        }
    }

    fn motion(&mut self, id: i32, y: f64, offset: f64, limit: f64) -> Option<f64> {
        let (active, start, previous) = self.touch.as_mut()?;
        if *active != id {
            return None;
        }
        let delta = *previous - y;
        *previous = y;
        ((y - *start).abs() > 8.0).then(|| (offset + delta).clamp(0.0, limit))
    }

    fn end(&mut self, id: i32) {
        if self
            .touch
            .as_ref()
            .is_some_and(|(active, _, _)| *active == id)
        {
            self.touch = None;
        }
    }
}

fn parse_options(args: impl IntoIterator<Item = String>) -> Result<Option<Options>, String> {
    let mut options = Options::default();
    let mut args = args.into_iter();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "-h" | "--help" => {
                println!(
                    "nuraloumi-browser [--fixture] [--headless] [--config PATH]\n\
                         nuraloumi-browser --remote COMMAND [ARGUMENT]\n\
                         Chrome: touch address to edit, Enter to navigate, Esc to dismiss. \
                         Keyboard: Ctrl+L address, Ctrl+T new tab, Ctrl+W close tab."
                );
                return Ok(None);
            }
            "--config" => {
                options.config = Some(args.next().ok_or("--config requires a path")?.into())
            }
            "--fixture" => options.fixture = true,
            "--headless" => options.headless = true,
            _ => return Err(format!("Unknown browser option: {arg}")),
        }
    }
    Ok(Some(options))
}

enum Connection {
    Native(NativeBrowser),
    Fixture(FixtureRpc),
}

impl BrowserRpc for Connection {
    fn capabilities(&mut self) -> Result<BrowserCapabilities, String> {
        match self {
            Self::Native(browser) => browser.capabilities(),
            Self::Fixture(browser) => browser.capabilities(),
        }
    }

    fn request(&mut self, command: &str, argument: Option<&str>) -> Result<Value, String> {
        match self {
            Self::Native(browser) => browser.request(command, argument),
            Self::Fixture(browser) => browser.request(command, argument),
        }
    }
}

/// Keep the owned process's terminal status authoritative over subsequent
/// RPC failures (or a replacement socket). The fixture/attached-engine path
/// has no owned child and supplies a monitor which always returns None.
struct MonitoredRpc<R, F> {
    inner: R,
    poll_engine: F,
    terminal: Option<String>,
}

impl<R: BrowserRpc, F: FnMut() -> Option<String>> MonitoredRpc<R, F> {
    fn new(inner: R, poll_engine: F) -> Self {
        Self {
            inner,
            poll_engine,
            terminal: None,
        }
    }

    fn poll_terminal(&mut self) -> Option<&str> {
        if self.terminal.is_none() {
            self.terminal = (self.poll_engine)();
        }
        self.terminal.as_deref()
    }

    fn apply_terminal(&mut self, ui: &mut BrowserUi) -> bool {
        let Some(message) = self.poll_terminal() else {
            return false;
        };
        let changed = ui.status != message
            || ui.page.is_loading
            || ui.tabs.tabs.iter().any(|tab| tab.loading);
        ui.status = message.to_owned();
        ui.page.is_loading = false;
        for tab in &mut ui.tabs.tabs {
            tab.loading = false;
        }
        changed
    }
}

impl<R: BrowserRpc, F: FnMut() -> Option<String>> BrowserRpc for MonitoredRpc<R, F> {
    fn capabilities(&mut self) -> Result<BrowserCapabilities, String> {
        if let Some(message) = self.poll_terminal() {
            return Err(message.to_owned());
        }
        let result = self.inner.capabilities();
        if let Some(message) = self.poll_terminal() {
            return Err(message.to_owned());
        }
        result
    }

    fn request(&mut self, command: &str, argument: Option<&str>) -> Result<Value, String> {
        if let Some(message) = self.poll_terminal() {
            return Err(message.to_owned());
        }
        let result = self.inner.request(command, argument);
        if let Some(message) = self.poll_terminal() {
            return Err(message.to_owned());
        }
        result
    }
}

struct FixtureRpc {
    tabs: Vec<Tab>,
    active: usize,
    bookmarks: Vec<Bookmark>,
}

impl FixtureRpc {
    fn from_ui(ui: &BrowserUi) -> Self {
        Self {
            tabs: ui.tabs.tabs.clone(),
            active: ui.tabs.active,
            bookmarks: ui.bookmarks.entries.clone(),
        }
    }
}

impl BrowserRpc for FixtureRpc {
    fn request(&mut self, command: &str, argument: Option<&str>) -> Result<Value, String> {
        let tab = &self.tabs[self.active];
        match command {
            "uri" => Ok(json!(PageStatus {
                uri: tab.uri.clone(),
                title: tab.title.clone(),
                can_go_back: true,
                can_go_forward: false,
                is_loading: tab.loading,
                bookmarked: self.bookmarks.iter().any(|item| item.url == tab.uri),
            })),
            "tabs" => Ok(json!({"tabs": self.tabs, "active": self.active})),
            "recent" => Ok(json!({"entries": [], "count": 0})),
            "bookmarks" => {
                let page = argument.unwrap_or("0").parse::<usize>().unwrap_or(0).min(7);
                let offset = page * MAX_BOOKMARK_PAGE;
                let entries: Vec<_> = self
                    .bookmarks
                    .iter()
                    .skip(offset)
                    .take(MAX_BOOKMARK_PAGE)
                    .cloned()
                    .collect();
                Ok(json!({"total":self.bookmarks.len(),"offset":offset,"entries":entries}))
            }
            "open" => {
                let url = argument.ok_or("Fixture: missing address")?;
                self.tabs[self.active].uri = url.into();
                self.tabs[self.active].title = "Fixture page".into();
                Ok(Value::Null)
            }
            "tab-new" => {
                if self.tabs.len() >= MAX_TABS {
                    return Err("Maximum six tabs".into());
                }
                self.tabs.push(Tab::default());
                self.active = self.tabs.len() - 1;
                Ok(Value::Null)
            }
            "tab-select" => {
                let index = argument
                    .unwrap_or("")
                    .parse::<usize>()
                    .map_err(|_| "Invalid fixture tab")?;
                if index >= self.tabs.len() {
                    return Err("Unknown fixture tab".into());
                }
                self.active = index;
                Ok(Value::Null)
            }
            "tab-close" => {
                let index = argument
                    .unwrap_or("")
                    .parse::<usize>()
                    .map_err(|_| "Invalid fixture tab")?;
                if self.tabs.len() < 2 || index >= self.tabs.len() {
                    return Err("Cannot close fixture tab".into());
                }
                self.tabs.remove(index);
                self.active = self.active.min(self.tabs.len() - 1);
                Ok(Value::Null)
            }
            "bookmark-toggle" => {
                let uri = self.tabs[self.active].uri.clone();
                if let Some(index) = self.bookmarks.iter().position(|item| item.url == uri) {
                    self.bookmarks.remove(index);
                } else {
                    self.bookmarks.push(Bookmark {
                        url: uri,
                        title: self.tabs[self.active].title.clone(),
                    });
                }
                Ok(Value::Null)
            }
            "back" | "forward" | "reload" | "stop" => Ok(Value::Null),
            _ => Err("Fixture: unsupported browser action".into()),
        }
    }
}

fn draw(
    backend: &mut WaylandBackend,
    surface: SurfaceId,
    renderer: &CairoRenderer,
    config: &ShellConfig,
    menu: &MenuModel,
    state: &MenuState,
    layout: ((u32, u32, i32), f64),
) -> Result<Scene, String> {
    let ((w, h, scale), scroll_offset) = layout;
    let tokens = config
        .palette
        .map(|palette| palette.tokens())
        .unwrap_or(match config.theme {
            Theme::Dark => &nuraloumi_core::DARK_THEME,
            Theme::Light => &nuraloumi_core::LIGHT_THEME,
        });
    let scene = browser_scene(
        menu,
        state,
        Viewport::new(f64::from(w), f64::from(h), f64::from(scale.max(1))),
        tokens,
        scroll_offset,
    );
    let mut buffer = renderer.render_scene(&scene).map_err(|e| e.to_string())?;
    let info = buffer.info();
    let result = buffer
        .with_argb32_bytes(|pixels, _| {
            backend.present(
                surface,
                Frame {
                    width: info.width as u32,
                    height: info.height as u32,
                    stride: info.stride as usize,
                    format: PixelFormat::Argb8888,
                    pixels,
                },
            )
        })
        .map_err(|e| e.to_string())?;
    match result {
        Ok(()) | Err(BackendError::WouldBlock) => Ok(scene),
        Err(err) => Err(err.to_string()),
    }
}

fn hit(scene: &Option<Scene>, menu: &MenuModel, x: f64, y: f64) -> Option<MenuAction> {
    let item = menu.item_by_id(scene.as_ref()?.hit_test(x, y)?)?;
    item.is_actionable().then(|| item.action.clone()).flatten()
}

fn selected(menu: &MenuModel, state: &MenuState) -> Option<MenuAction> {
    let item = menu.item_by_id(state.selected_id.as_deref()?)?;
    item.is_actionable().then(|| item.action.clone()).flatten()
}

/// NuraLoumi's global interaction contract: a press is never an activation.
/// Releasing must match the same action; a moved/cancelled touch or a
/// refreshed browser model invalidates the gesture. This prevents a finger
/// dragging across the tab strip from opening/closing the wrong tab.
#[derive(Default)]
struct BrowserPress {
    pointer: Option<MenuAction>,
    touch: Option<(i32, MenuAction)>,
}

impl BrowserPress {
    fn pointer_down(&mut self, action: Option<MenuAction>) {
        self.pointer = action;
    }

    fn pointer_up(&mut self, released: Option<MenuAction>) -> Option<MenuAction> {
        self.pointer
            .take()
            .filter(|pressed| Some(pressed) == released.as_ref())
    }

    fn touch_down(&mut self, id: i32, action: Option<MenuAction>) {
        if self.touch.is_none() {
            self.touch = action.map(|pressed| (id, pressed));
        }
    }

    fn touch_motion(&mut self, id: i32, current: Option<MenuAction>) {
        if self
            .touch
            .as_ref()
            .is_some_and(|(active, pressed)| *active == id && Some(pressed) != current.as_ref())
        {
            self.touch = None;
        }
    }

    fn touch_up(&mut self, id: i32) -> Option<MenuAction> {
        if self.touch.as_ref().is_some_and(|(active, _)| *active == id) {
            return self.touch.take().map(|(_, pressed)| pressed);
        }
        None
    }

    fn touch_cancel(&mut self, ids: &[i32]) {
        if self
            .touch
            .as_ref()
            .is_some_and(|(active, _)| ids.contains(active))
        {
            self.touch = None;
        }
    }

    fn reset(&mut self) {
        self.pointer = None;
        self.touch = None;
    }
}

/// A gesture that reached the scroll threshold invalidates its initial tap,
/// but an overscroll at the list boundary must not repaint identical pixels.
fn advance_browser_scroll(
    drag: &mut BrowserScrollDrag,
    press: &mut BrowserPress,
    id: i32,
    y: f64,
    scroll_offset: &mut f64,
    scene: &Scene,
) -> bool {
    let Some(next) = drag.motion(id, y, *scroll_offset, scene.scroll.max_offset) else {
        return false;
    };
    press.touch_motion(id, None);
    if next == *scroll_offset {
        return false;
    }
    *scroll_offset = next;
    true
}

/// Key events repaint only when they change visible chrome or selection.
/// The subsequent action-dispatch branch independently repaints on activation.
fn browser_key_changed(
    previous_ui: &BrowserUi,
    previous_state: &MenuState,
    ui: &BrowserUi,
    state: &MenuState,
) -> bool {
    previous_ui != ui || previous_state != state
}

// Browser chrome has a separate Wayland connection from the WPE page surface.
// Link clicks can navigate WebKit without generating an event on our chrome
// connection. Keep the idle refresh bounded, at less than one IPC wakeup per
// second, so address/history/tab status cannot remain stale indefinitely.
const LOADING_REFRESH_MS: i32 = 350;
const IDLE_REFRESH_MS: i32 = 1_500;

fn browser_refresh_interval_ms(loading: bool) -> i32 {
    if loading {
        LOADING_REFRESH_MS
    } else {
        IDLE_REFRESH_MS
    }
}

/// Reconcile the model without scheduling a Cairo frame for identical
/// snapshots. The small bounded clone is cheaper than repainting the surface.
fn refresh_chrome_if_changed(ui: &mut BrowserUi, rpc: &mut impl BrowserRpc) -> bool {
    let previous = ui.clone();
    if let Err(message) = ui.refresh(rpc) {
        ui.status = message;
    }
    *ui != previous
}

/// Wait for a chrome Wayland event or a bounded status refresh. No busy loop:
/// poll sleeps until either a Wayland event or the next lightweight IPC poll.
fn dispatch_until_event(backend: &mut WaylandBackend, loading: bool) -> Result<bool, String> {
    backend.flush().map_err(|e| e.to_string())?;
    let mut fd = libc::pollfd {
        fd: backend.poll_fd(),
        events: libc::POLLIN,
        revents: 0,
    };
    let result = unsafe { libc::poll(&mut fd, 1, browser_refresh_interval_ms(loading)) };
    if result < 0 {
        let err = std::io::Error::last_os_error();
        if err.kind() != std::io::ErrorKind::Interrupted {
            return Err(format!("Wayland wait failed: {err}"));
        }
    } else if result > 0 {
        if fd.revents & libc::POLLIN != 0 {
            backend.blocking_dispatch().map_err(|e| e.to_string())?;
        } else if fd.revents & (libc::POLLERR | libc::POLLHUP | libc::POLLNVAL) != 0 {
            return Err("Wayland session disconnected".into());
        }
    } else {
        backend.dispatch_pending().map_err(|e| e.to_string())?;
    }
    Ok(result == 0)
}

fn run(
    mut ui: BrowserUi,
    mut rpc: MonitoredRpc<Connection, impl FnMut() -> Option<String>>,
    config: ShellConfig,
    headless: bool,
) -> Result<(), String> {
    if headless {
        println!(
            "NuraLoumi native browser controls: {} tabs, {} bookmarks",
            ui.tabs.tabs.len(),
            ui.bookmarks.total
        );
        let menu = ui.menu();
        nuraloumi_core::validate_menu(&menu).map_err(|e| e.to_string())?;
        let tokens = config
            .palette
            .map(|palette| palette.tokens())
            .unwrap_or(match config.theme {
                Theme::Dark => &nuraloumi_core::DARK_THEME,
                Theme::Light => &nuraloumi_core::LIGHT_THEME,
            });
        let scene = browser_scene(
            &menu,
            &MenuState::new(&menu),
            Viewport::new(720.0, 312.0, 1.0),
            tokens,
            0.0,
        );
        CairoRenderer::default()
            .render_scene(&scene)
            .map_err(|e| e.to_string())?;
        return Ok(());
    }
    let mut backend = WaylandBackend::connect().map_err(|e| e.to_string())?;
    if !backend.capabilities().layer_shell {
        return Err("Wayland layer-shell is required for browser controls".into());
    }
    backend.blocking_dispatch().map_err(|e| e.to_string())?;
    let output = backend.outputs().into_iter().next();
    let output_id = output.as_ref().map(|o| o.id);
    let mut output_geometry = output
        .as_ref()
        .map(|o| (o.logical_size(), o.transform, o.scale));
    let overlay_size = |size| {
        nuraloumi_shell::responsive_overlay_size(
            size,
            config.menu_width.clamp(720, 820),
            312,
            480,
            16,
            config
                .effective_panel_height()
                .saturating_mul(2)
                .saturating_add(16),
        )
    };
    let (width, height) = overlay_size(output.as_ref().and_then(|o| o.logical_size()));
    let surface = backend
        .create_menu(MenuConfig {
            width,
            height,
            margin_top: config.panel_height as i32,
            margin_left: 0,
            output: output.as_ref().map(|o| o.id),
            namespace: "nuraloumi-browser".into(),
        })
        .map_err(|e| e.to_string())?;
    let renderer = CairoRenderer::default();
    let mut menu = ui.menu();
    let mut state = MenuState::new(&menu);
    let mut scene = None;
    let mut geometry = None;
    let mut press = BrowserPress::default();
    let mut drag = BrowserScrollDrag::default();
    let mut scroll_offset = 0.0;
    loop {
        let tick = dispatch_until_event(&mut backend, ui.page.is_loading)?;
        let mut redraw = rpc.apply_terminal(&mut ui);
        if let Some(current) = backend
            .outputs()
            .into_iter()
            .find(|o| Some(o.id) == output_id)
        {
            let key = Some((current.logical_size(), current.transform, current.scale));
            if output_geometry != key {
                output_geometry = key;
                press.reset();
                drag = BrowserScrollDrag::default();
                let (w, h) = overlay_size(current.logical_size());
                if backend
                    .resize_layer_surface(surface, w, h)
                    .map_err(|e| e.to_string())?
                {
                    geometry = None;
                    scene = None;
                }
                redraw = true;
            }
        }
        if tick && rpc.poll_terminal().is_none() {
            redraw |= refresh_chrome_if_changed(&mut ui, &mut rpc);
        }
        for event in backend.drain_events().collect::<Vec<_>>() {
            if event.surface.is_some() && event.surface != Some(surface) {
                continue;
            }
            let mut action = None;
            match event.event {
                PlatformEvent::Configure {
                    width,
                    height,
                    scale,
                } => {
                    if geometry != Some((width, height, scale)) {
                        press.reset();
                        drag = BrowserScrollDrag::default();
                        scene = None;
                    }
                    geometry = Some((width, height, scale));
                    redraw = true;
                }
                PlatformEvent::Close => return Ok(()),
                PlatformEvent::Key { key, pressed: true } => {
                    let previous_ui = ui.clone();
                    let previous_state = state.clone();
                    match key {
                        Key::Escape if ui.editing_address => ui.cancel_address(),
                        Key::Escape => return Ok(()),
                        Key::Backspace => ui.backspace(),
                        Key::Enter if ui.editing_address => {
                            if let Err(message) = ui.submit_address(&mut rpc) {
                                ui.status = message;
                            }
                        }
                        Key::Enter => action = selected(&menu, &state),
                        Key::Up => {
                            state.handle(&menu, SemanticInput::Up);
                        }
                        Key::Down | Key::Tab => {
                            state.handle(&menu, SemanticInput::Down);
                        }
                        Key::Modified { key, modifiers } if modifiers.ctrl => match *key {
                            Key::Text(ref text) if text.eq_ignore_ascii_case("l") => {
                                ui.focus_address()
                            }
                            Key::Text(ref text) if text.eq_ignore_ascii_case("t") => {
                                action = menu
                                    .item_by_id("browser.tab.new")
                                    .filter(|item| item.is_actionable())
                                    .and_then(|item| item.action.clone());
                            }
                            Key::Text(ref text) if text.eq_ignore_ascii_case("w") => {
                                action = menu
                                    .item_by_id("browser.tab.close")
                                    .filter(|item| item.is_actionable())
                                    .and_then(|item| item.action.clone());
                            }
                            _ => {}
                        },
                        Key::Text(text) if ui.editing_address => ui.text_input(&text),
                        Key::Text(text) if text == "l" => ui.focus_address(),
                        Key::Text(text) if text == "q" => return Ok(()),
                        _ => {}
                    }
                    redraw |= browser_key_changed(&previous_ui, &previous_state, &ui, &state);
                }
                PlatformEvent::PointerButton {
                    x,
                    y,
                    pressed: true,
                    button: 0x110,
                } => press.pointer_down(hit(&scene, &menu, x, y)),
                PlatformEvent::PointerButton {
                    x,
                    y,
                    pressed: false,
                    button: 0x110,
                } => action = press.pointer_up(hit(&scene, &menu, x, y)),
                PlatformEvent::PointerLeave => press.pointer = None,
                PlatformEvent::TouchDown { id, x, y } => {
                    press.touch_down(id, hit(&scene, &menu, x, y));
                    drag.down(id, y, scene.as_ref());
                }
                PlatformEvent::TouchMotion { id, x, y } => {
                    press.touch_motion(id, hit(&scene, &menu, x, y));
                    if let Some(active) = scene.as_ref() {
                        if advance_browser_scroll(
                            &mut drag,
                            &mut press,
                            id,
                            y,
                            &mut scroll_offset,
                            active,
                        ) {
                            redraw = true;
                        }
                    }
                }
                PlatformEvent::TouchUp { id } => {
                    action = press.touch_up(id);
                    drag.end(id);
                }
                PlatformEvent::TouchCancel { ids } => {
                    press.touch_cancel(&ids);
                    for id in ids {
                        drag.end(id);
                    }
                }
                _ => {}
            }
            if let Some(action) = action {
                if let Err(message) = ui.activate(action, &mut rpc) {
                    ui.status = message;
                }
                redraw = true;
            }
        }
        // Check even on busy input streams, and reapply the exact terminal
        // status after actions which may have changed the model.
        redraw |= rpc.apply_terminal(&mut ui);
        if redraw {
            // A changed menu/layout can recycle an item ID while a touch is
            // held; never apply the old gesture to that new snapshot.
            press.reset();
            let keep = state.selected_id.clone();
            menu = ui.menu();
            state = MenuState::new(&menu);
            if let Some(id) = keep {
                if menu
                    .item_by_id(&id)
                    .is_some_and(|item| item.enabled && item.action.is_some())
                {
                    state.selected_id = Some(id);
                }
            }
            if let Some(geometry) = geometry {
                let new_scene = draw(
                    &mut backend,
                    surface,
                    &renderer,
                    &config,
                    &menu,
                    &state,
                    (geometry, scroll_offset),
                )?;
                scroll_offset = new_scene.scroll.offset;
                scene = Some(new_scene);
            }
        }
    }
}

fn remote(args: &[String]) -> ExitCode {
    let (command, argument) = match args {
        [command] => (command.as_str(), None),
        [command, argument] => (command.as_str(), Some(argument.as_str())),
        _ => ("", None),
    };
    if !NativeBrowser::command_allowed(command, argument) {
        eprintln!("nuraloumi-browser: invalid --remote command or argument");
        return ExitCode::from(2);
    }
    match NativeBrowser::from_environment()
        .and_then(|mut browser| browser.request(command, argument))
    {
        Ok(result) => {
            println!("{}", json!({ "ok": true, "result": result }));
            ExitCode::SUCCESS
        }
        Err(error) => {
            eprintln!("nuraloumi-browser: {error}");
            ExitCode::FAILURE
        }
    }
}

fn main() -> ExitCode {
    let mut cli = env::args().skip(1).peekable();
    if cli.next_if(|arg| arg == "--remote").is_some() {
        return remote(&cli.collect::<Vec<_>>());
    }
    let args = match parse_options(cli) {
        Ok(Some(args)) => args,
        Ok(None) => return ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("nuraloumi-browser: {error}");
            return ExitCode::from(2);
        }
    };
    let config = load_config_or_default(args.config.as_deref()).unwrap_or_default();
    let result = if args.fixture {
        let ui = BrowserUi::fixture();
        let rpc = Connection::Fixture(FixtureRpc::from_ui(&ui));
        run(ui, MonitoredRpc::new(rpc, || None), config, args.headless)
    } else {
        nuraloumi_shell::browser::connect_or_start_default().and_then(|(client, mut engine)| {
            // Keep the session alive until chrome teardown. Existing engines
            // have no owned child and their adapter returns None.
            let mut rpc =
                MonitoredRpc::new(Connection::Native(client), move || engine.poll_terminal());
            let mut ui = BrowserUi::default();
            ui.refresh(&mut rpc)?;
            run(ui, rpc, config, args.headless)
        })
    };
    match result {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("nuraloumi-browser: {message}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn terminal_status_survives_rpc_error_and_user_model_changes() {
        use std::cell::Cell;
        struct CountRpc<'a>(&'a Cell<usize>);
        impl BrowserRpc for CountRpc<'_> {
            fn request(&mut self, _: &str, _: Option<&str>) -> Result<Value, String> {
                self.0.set(self.0.get() + 1);
                Err("generic socket error".into())
            }
        }

        let requests = Cell::new(0);
        let dead = Cell::new(false);
        let mut rpc = MonitoredRpc::new(CountRpc(&requests), || {
            dead.get()
                .then(|| "NuraBrowser engine exited (exit code 7)".into())
        });
        let mut ui = BrowserUi::fixture();
        assert_eq!(
            rpc.request("uri", None).unwrap_err(),
            "generic socket error"
        );
        dead.set(true);
        ui.page.is_loading = true;
        ui.tabs.tabs[0].loading = true;
        assert!(rpc.apply_terminal(&mut ui));
        assert_eq!(ui.status, "NuraBrowser engine exited (exit code 7)");
        assert!(!ui.page.is_loading && !ui.tabs.tabs[0].loading);
        assert!(ui.menu().item_by_id("browser.status").is_some());
        // A later probe or local action must not mask the observed exit.
        dead.set(false);
        ui.status = "local action".into();
        assert_eq!(
            rpc.request("uri", None).unwrap_err(),
            "NuraBrowser engine exited (exit code 7)"
        );
        assert_eq!(requests.get(), 1);
        assert!(rpc.apply_terminal(&mut ui));
        assert!(!rpc.apply_terminal(&mut ui));
    }

    #[test]
    fn owned_child_exit_after_successful_rpc_reaches_chrome() {
        use std::{
            io::Write,
            os::{fd::OwnedFd, unix::net::UnixStream},
            process::{Command, Stdio},
            thread,
            time::{Duration, Instant},
        };
        let (mut trigger, input) = UnixStream::pair().unwrap();
        let mut command = Command::new("/bin/sh");
        command
            .args(["-c", "read line; exit 7"])
            .stdin(Stdio::from(OwnedFd::from(input)));
        let mut engine = supervisor::OwnedEngine::spawn(&mut command).unwrap();
        drop(command);
        let mut ui = BrowserUi::fixture();
        let fixture = FixtureRpc::from_ui(&ui);
        let mut rpc = MonitoredRpc::new(fixture, move || engine.poll_terminal());
        ui.refresh(&mut rpc).unwrap();
        assert!(rpc.poll_terminal().is_none());

        trigger.write_all(b"exit\n").unwrap();
        let deadline = Instant::now() + Duration::from_secs(3);
        while !rpc.apply_terminal(&mut ui) {
            assert!(
                Instant::now() < deadline,
                "terminal child status not surfaced"
            );
            thread::sleep(Duration::from_millis(5));
        }
        assert_eq!(ui.status, "NuraBrowser engine exited (exit code 7)");
        assert_eq!(rpc.request("uri", None).unwrap_err(), ui.status);
        assert!(ui.menu().item_by_id("browser.status").is_some());
    }

    #[test]
    fn terminal_during_request_overrides_transport_error() {
        use std::cell::Cell;
        struct ExitRpc<'a>(&'a Cell<bool>);
        impl BrowserRpc for ExitRpc<'_> {
            fn request(&mut self, _: &str, _: Option<&str>) -> Result<Value, String> {
                self.0.set(true);
                Err("connection reset".into())
            }
        }
        let dead = Cell::new(false);
        let mut rpc = MonitoredRpc::new(ExitRpc(&dead), || {
            dead.get()
                .then(|| "NuraBrowser engine exited (signal 15)".into())
        });
        assert_eq!(
            rpc.request("uri", None).unwrap_err(),
            "NuraBrowser engine exited (signal 15)"
        );
    }

    fn tab_action(index: u8) -> MenuAction {
        MenuAction::Custom {
            kind: "browser.tab.select".into(),
            payload: index.to_string(),
        }
    }

    #[test]
    fn browser_pointer_activates_only_on_matching_release() {
        let first = tab_action(0);
        let second = tab_action(1);
        let mut press = BrowserPress::default();
        press.pointer_down(Some(first.clone()));
        assert_eq!(press.pointer_up(Some(second)), None);
        press.pointer_down(Some(first.clone()));
        assert_eq!(press.pointer_up(None), None);
        press.pointer_down(Some(first.clone()));
        assert_eq!(press.pointer_up(Some(first.clone())), Some(first));
        assert_eq!(press.pointer_up(None), None);
    }

    #[test]
    fn browser_touch_must_release_same_finger_without_leaving_action() {
        let first = tab_action(0);
        let second = tab_action(1);
        let mut press = BrowserPress::default();
        press.touch_down(7, Some(first.clone()));
        assert_eq!(press.touch_up(8), None);
        press.touch_motion(7, Some(second));
        assert_eq!(press.touch_up(7), None);

        press.touch_down(7, Some(first.clone()));
        press.touch_cancel(&[8]);
        assert_eq!(press.touch_up(7), Some(first.clone()));
        press.touch_down(7, Some(first.clone()));
        press.touch_cancel(&[7]);
        assert_eq!(press.touch_up(7), None);
        press.touch_down(7, Some(first.clone()));
        press.reset();
        assert_eq!(press.touch_up(7), None);
    }

    #[test]
    fn browser_scroll_drag_requires_matching_contact_and_threshold() {
        let ui = BrowserUi::fixture();
        let menu = ui.menu();
        let state = MenuState::new(&menu);
        let scene = browser_scene(
            &menu,
            &state,
            Viewport::new(720.0, 312.0, 1.0),
            &nuraloumi_core::DARK_THEME,
            0.0,
        );
        let mut drag = BrowserScrollDrag::default();
        let mut press = BrowserPress::default();
        press.touch_down(3, Some(tab_action(1)));
        let y = scene.scroll.viewport.y + 20.0;
        drag.down(3, y, Some(&scene));
        assert_eq!(drag.motion(4, y - 20.0, 0.0, 300.0), None);
        assert_eq!(drag.motion(3, y - 4.0, 0.0, 300.0), None);
        assert_eq!(drag.motion(3, y - 20.0, 0.0, 300.0), Some(16.0));
        press.touch_motion(3, None); // the scroll path cancels pending activation
        assert_eq!(press.touch_up(3), None);
        drag.end(3);
        assert_eq!(drag.motion(3, y - 40.0, 16.0, 300.0), None);
    }

    #[test]
    fn boundary_overscroll_never_redraws_but_cancels_touch_activation() {
        let ui = BrowserUi::fixture();
        let menu = ui.menu();
        let scene = browser_scene(
            &menu,
            &MenuState::new(&menu),
            Viewport::new(720.0, 312.0, 1.0),
            &nuraloumi_core::DARK_THEME,
            0.0,
        );
        assert!(scene.scroll.max_offset > 0.0);
        let y = scene.scroll.viewport.y + 20.0;
        let action = tab_action(1);

        let mut top_drag = BrowserScrollDrag::default();
        let mut top_press = BrowserPress::default();
        let mut top_offset = 0.0;
        top_press.touch_down(7, Some(action.clone()));
        top_drag.down(7, y, Some(&scene));
        for step in 1..=64 {
            let outside = y + f64::from(step * 2);
            assert!(!advance_browser_scroll(
                &mut top_drag,
                &mut top_press,
                7,
                outside,
                &mut top_offset,
                &scene,
            ));
        }
        assert_eq!(top_offset, 0.0);
        assert_eq!(top_press.touch_up(7), None);
        // Moving back into content changes pixels and must request one frame.
        assert!(advance_browser_scroll(
            &mut top_drag,
            &mut top_press,
            7,
            y - 20.0,
            &mut top_offset,
            &scene,
        ));
        assert!(top_offset > 0.0);

        let mut bottom_drag = BrowserScrollDrag::default();
        let mut bottom_press = BrowserPress::default();
        let mut bottom_offset = scene.scroll.max_offset;
        bottom_press.touch_down(9, Some(action));
        bottom_drag.down(9, y, Some(&scene));
        for step in 1..=64 {
            let outside = y - f64::from(step * 2);
            assert!(!advance_browser_scroll(
                &mut bottom_drag,
                &mut bottom_press,
                9,
                outside,
                &mut bottom_offset,
                &scene,
            ));
        }
        assert_eq!(bottom_offset, scene.scroll.max_offset);
        assert_eq!(bottom_press.touch_up(9), None);
    }

    #[test]
    fn noop_keyboard_repeat_does_not_trigger_full_cairo_redraws() {
        let mut ui = BrowserUi::fixture();
        let menu = ui.menu();
        let mut state = MenuState::new(&menu);
        for _ in 0..64 {
            let previous_ui = ui.clone();
            let previous_state = state.clone();
            ui.backspace(); // no-op outside address editing
            assert!(!browser_key_changed(
                &previous_ui,
                &previous_state,
                &ui,
                &state,
            ));
        }

        let previous_ui = ui.clone();
        ui.focus_address();
        assert!(browser_key_changed(&previous_ui, &state, &ui, &state));

        let previous_ui = ui.clone();
        ui.text_input("/changed");
        assert!(browser_key_changed(&previous_ui, &state, &ui, &state));

        let previous_state = state.clone();
        state.handle(&menu, SemanticInput::Down);
        assert!(browser_key_changed(&ui, &previous_state, &ui, &state));
    }

    #[test]
    fn browser_chrome_refresh_remains_bounded_after_load_finishes() {
        // WebKit may navigate through an in-page link with no chrome-side
        // Wayland input. A blocking dispatch here would leave the address and
        // Back/Forward affordances stale until the next user interaction.
        assert_eq!(browser_refresh_interval_ms(true), 350);
        assert_eq!(browser_refresh_interval_ms(false), 1_500);
        assert!(browser_refresh_interval_ms(false) < 2_000);
    }

    #[test]
    fn unchanged_idle_webkit_snapshots_do_not_trigger_cairo_repaints() {
        let fixture = BrowserUi::fixture();
        let mut rpc = FixtureRpc::from_ui(&fixture);
        let mut ui = BrowserUi::default();

        assert!(refresh_chrome_if_changed(&mut ui, &mut rpc));
        for _ in 0..64 {
            assert!(!refresh_chrome_if_changed(&mut ui, &mut rpc));
        }
        rpc.request("open", Some("https://example.org/changed"))
            .unwrap();
        assert!(refresh_chrome_if_changed(&mut ui, &mut rpc));
        assert_eq!(ui.address, "https://example.org/changed");
        assert!(!refresh_chrome_if_changed(&mut ui, &mut rpc));

        rpc.request("tab-new", None).unwrap();
        assert!(refresh_chrome_if_changed(&mut ui, &mut rpc));
        assert_eq!(ui.tabs.active, 2);
        assert!(!refresh_chrome_if_changed(&mut ui, &mut rpc));
    }

    #[test]
    fn idle_status_poll_does_not_cancel_held_touch_without_a_model_change() {
        let fixture = BrowserUi::fixture();
        let mut rpc = FixtureRpc::from_ui(&fixture);
        let mut ui = BrowserUi::default();
        assert!(refresh_chrome_if_changed(&mut ui, &mut rpc));

        let action = tab_action(1);
        let mut press = BrowserPress::default();
        press.touch_down(7, Some(action.clone()));
        if refresh_chrome_if_changed(&mut ui, &mut rpc) {
            press.reset(); // exactly the live redraw branch
        }
        assert_eq!(press.touch_up(7), Some(action));
    }

    #[test]
    fn repeated_transport_error_does_not_repaint_until_status_changes() {
        struct OfflineRpc;
        impl BrowserRpc for OfflineRpc {
            fn request(&mut self, _: &str, _: Option<&str>) -> Result<Value, String> {
                Err("WPE transport unavailable".into())
            }
        }
        let mut ui = BrowserUi::default();
        let mut rpc = OfflineRpc;
        assert!(refresh_chrome_if_changed(&mut ui, &mut rpc));
        assert_eq!(ui.status, "WPE transport unavailable");
        assert!(!refresh_chrome_if_changed(&mut ui, &mut rpc));
    }

    #[test]
    fn fixture_allows_actual_tab_switch_and_bookmark_mutation() {
        let mut ui = BrowserUi::fixture();
        let mut rpc = FixtureRpc::from_ui(&ui);
        ui.activate(
            MenuAction::Custom {
                kind: "browser.tab.select".into(),
                payload: "1".into(),
            },
            &mut rpc,
        )
        .unwrap();
        assert_eq!(ui.tabs.active, 1);
        ui.activate(
            MenuAction::Custom {
                kind: "browser.bookmark.toggle".into(),
                payload: String::new(),
            },
            &mut rpc,
        )
        .unwrap();
        assert!(!ui.page.bookmarked);
        ui.activate(
            MenuAction::Custom {
                kind: "browser.tab.new".into(),
                payload: String::new(),
            },
            &mut rpc,
        )
        .unwrap();
        assert_eq!(ui.tabs.tabs.len(), 3);
        ui.activate(
            MenuAction::Custom {
                kind: "browser.tab.close".into(),
                payload: "2".into(),
            },
            &mut rpc,
        )
        .unwrap();
        assert_eq!(ui.tabs.tabs.len(), 2);
    }
}
