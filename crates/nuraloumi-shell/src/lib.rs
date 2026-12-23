//! NuraLoumi shell/runtime integration.
//!
//! The renderer-neutral semantic model, actions, navigation, search, validation,
//! theme and motion contracts live in nuraloumi-core. This crate owns only shell
//! runtime concerns such as focus, confirmation arming, surface lifetime, and
//! provider dispatch. No system command is constructed or executed by core or
//! renderer code.

pub mod battery_status;
pub mod browser;
pub mod config_migration;
pub mod config_reload;
pub mod maps;
pub mod panel_status;
pub use nuraloumi_core::{
    Confirmation, MenuAction, MenuItem, MenuItemKind, MenuModel, MenuState, NavigationOutcome,
    SemanticInput,
};

mod config;
pub mod favorites;
pub mod feature_status;
pub mod glyphs;
pub use glyphs::{default_glyph_resolver, GlyphStyle, GlyphTable};
pub mod ipc;
mod keybindings;
pub mod osk;
pub mod surface_catalog;
pub mod toast;
mod window_adapter;
pub use config::{OskConfig, OskSlot, PanelConfig, ProviderConfig, QuickLaunchSlot, SurfaceConfig};
pub use keybindings::{
    dispatch_keybinding, ActionSpec as KeybindingActionSpec, BindingOverride, BindingScope,
    BindingSource, BindingView, KeyStroke, KeybindingConfig, KeybindingDump, KeybindingRegistry,
};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};
use std::{env, fs};
pub use window_adapter::{
    execute_window_command, parse_window_command, window_entries, WindowCommand,
    WindowControlCapabilities,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PanelEdge {
    Top,
    Bottom,
    Left,
    Right,
}

/// Bound an independent layer-shell overlay to the transformed logical output.
/// Keep its landscape preference, but allow a taller portrait presentation.
pub fn responsive_overlay_size(
    output: Option<(u32, u32)>,
    preferred_width: u32,
    landscape_height: u32,
    portrait_height: u32,
    horizontal_inset: u32,
    reserved_height: u32,
) -> (u32, u32) {
    let Some((width, height)) = output else {
        return (preferred_width.max(1), landscape_height.max(1));
    };
    let desired_height = if height > width {
        portrait_height
    } else {
        landscape_height
    };
    (
        preferred_width
            .min(width.saturating_sub(horizontal_inset))
            .max(1),
        desired_height
            .min(height.saturating_sub(reserved_height))
            .max(1),
    )
}

/// Shared logical menu sizing for standalone and panel-owned layer surfaces.
/// Portrait is derived from the transformed output, never from popup aspect.
pub fn menu_surface_size(
    output: Option<&nuraloumi_wayland::OutputInfo>,
    config: &ShellConfig,
    fullscreen: bool,
    extra_gap: u32,
    landscape_cap: u32,
) -> (u32, u32) {
    let Some(output) = output else {
        return (config.menu_width, 640);
    };
    let Some((width, height)) = output.logical_size() else {
        return (config.menu_width, 640);
    };
    let available_width = width.saturating_sub(16).max(1);
    let width = if fullscreen {
        available_width
    } else {
        config.menu_width.min(available_width)
    };
    let height = menu_surface_height(
        height,
        config.effective_panel_height(),
        extra_gap,
        if output.is_portrait() {
            u32::MAX
        } else {
            landscape_cap
        },
    );
    (width, height)
}

pub fn menu_surface_height(output_height: u32, panel_height: u32, extra_gap: u32, cap: u32) -> u32 {
    output_height
        .saturating_sub(panel_height.saturating_add(extra_gap).saturating_add(16))
        .min(cap)
        .min(output_height.saturating_sub(panel_height))
        .max(1)
}

pub fn build_appearance_menu(selected: ThemePalette) -> MenuModel {
    let mut items = vec![section("appearance.palettes", "Color theme")];
    for (palette, label, detail) in [
        (
            ThemePalette::SlateDark,
            "Slate Dark",
            "Muted blue-grey surfaces",
        ),
        (
            ThemePalette::PaperLight,
            "Paper Light",
            "Bright and readable",
        ),
        (
            ThemePalette::HighContrast,
            "High Contrast",
            "Maximum contrast and focus",
        ),
    ] {
        items.push(custom_action(
            &format!("appearance.palette.{}", palette.as_str()),
            label,
            Some(if palette == selected {
                "✓ Selected"
            } else {
                detail
            }),
            "theme.select",
            palette.as_str(),
            true,
        ));
    }

    MenuModel {
        id: "appearance".into(),
        title: "Appearance".into(),
        items,
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Theme {
    Dark,
    Light,
}

/// Appearance palettes. Kept separate from the legacy two-value `theme`
/// field so existing binaries and serialized configs remain compatible.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "snake_case")]
pub enum ThemePalette {
    #[default]
    SlateDark,
    PaperLight,
    HighContrast,
}

/// The selected Appearance value is model state, not an ephemeral row style.
/// It must survive generic provider/window refreshes of the open menu.
fn selected_appearance_palette(menu: &MenuModel) -> Option<ThemePalette> {
    if menu.id != "appearance" {
        return None;
    }
    menu.items.iter().find_map(|item| {
        (item.subtitle.as_deref() == Some("✓ Selected"))
            .then(|| item.id.strip_prefix("appearance.palette."))
            .flatten()
            .and_then(|id| ThemePalette::parse(id).ok())
    })
}

impl ThemePalette {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::SlateDark => "slate_dark",
            Self::PaperLight => "paper_light",
            Self::HighContrast => "high_contrast",
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        match value {
            "slate_dark" | "dark" => Ok(Self::SlateDark),
            "paper_light" | "light" => Ok(Self::PaperLight),
            "high_contrast" => Ok(Self::HighContrast),
            _ => Err(format!("unknown appearance palette {value:?}")),
        }
    }

    pub const fn tokens(self) -> &'static nuraloumi_core::ThemeTokens {
        match self {
            Self::SlateDark => &nuraloumi_core::DARK_THEME,
            Self::PaperLight => &nuraloumi_core::LIGHT_THEME,
            Self::HighContrast => &nuraloumi_core::theme::HIGH_CONTRAST_THEME,
        }
    }
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct LauncherPreferences {
    pub pinned: Vec<String>,
    pub hidden: Vec<String>,
    pub labels: BTreeMap<String, String>,
    pub app_id_aliases: BTreeMap<String, Vec<String>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct MenuDismissalConfig {
    pub outside_press: bool,
    /// Legacy optional behavior: tapping blank space INSIDE the menu.
    pub inside_blank_press: bool,
    /// Opt in to the still hardware-unqualified Grate backdrop.
    pub grate_backdrop: bool,
    pub after_one_shot_action: bool,
}

impl Default for MenuDismissalConfig {
    fn default() -> Self {
        Self {
            outside_press: true,
            inside_blank_press: false,
            grate_backdrop: false,
            after_one_shot_action: true,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct ShellConfig {
    #[serde(default)]
    pub config_version: u32,
    pub surface: BTreeMap<String, SurfaceConfig>,
    pub providers: ProviderConfig,
    pub panel: PanelConfig,
    #[serde(flatten)]
    pub extra: BTreeMap<String, toml::Value>,
    pub panel_edge: PanelEdge,
    pub panel_height: u32,
    pub menu_width: u32,
    pub row_height: u32,
    pub theme: Theme,
    /// Optional explicit palette. `None` preserves old `theme = dark|light`
    /// configs and guarantees source-compatible initialization.
    pub palette: Option<ThemePalette>,
    /// Opt in to the larger launcher overview (off by default).
    pub launcher_fullscreen: bool,
    pub reduced_motion: bool,
    pub launcher: LauncherPreferences,
    pub menu_dismissal: MenuDismissalConfig,
    pub keybindings: KeybindingConfig,
}

const SCENE_FRAME_INTERVAL_MS: u64 = 16;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct SceneTransitionSample {
    pub transition: nuraloumi_core::Transition,
    pub complete: bool,
}

pub fn scene_enter_transition(elapsed_ms: u32, reduced_motion: bool) -> SceneTransitionSample {
    if reduced_motion {
        return SceneTransitionSample {
            transition: nuraloumi_core::reduced_motion(true),
            complete: true,
        };
    }
    let raw = nuraloumi_core::normalized_progress(elapsed_ms, nuraloumi_core::MotionClass::Fast);
    let eased = nuraloumi_core::ease_out_cubic(raw);
    SceneTransitionSample {
        transition: nuraloumi_core::enter_transition(eased, nuraloumi_core::MotionMode::Full),
        complete: raw >= 1.0,
    }
}

#[derive(Debug, Clone)]
pub struct SceneTransitionClock {
    started: Instant,
    reduced_motion: bool,
}

impl SceneTransitionClock {
    pub fn new(reduced_motion: bool) -> Self {
        Self {
            started: Instant::now(),
            reduced_motion,
        }
    }

    pub fn restart(&mut self) {
        self.started = Instant::now();
    }

    pub fn sample(&self) -> SceneTransitionSample {
        let elapsed_ms = self.started.elapsed().as_millis().min(u128::from(u32::MAX)) as u32;
        scene_enter_transition(elapsed_ms, self.reduced_motion)
    }

    pub const fn frame_interval() -> Duration {
        Duration::from_millis(SCENE_FRAME_INTERVAL_MS)
    }

    pub fn blocks_hit_testing(&self) -> bool {
        !self.sample().complete
    }
}

/// Compute the renderer scroll offset needed to keep the current semantic
/// selection fully visible. The renderer deliberately keeps scroll state out
/// of the semantic core, so the shell derives it from stable row identities.
///
/// Geometry comes from the public Cairo layout metrics. Keeping this here makes
/// keyboard iteration and touch hit-testing agree even for long launcher
/// snapshots on the 800px-tall SL101 display.
pub fn selection_follow_scroll_offset(
    menu: &MenuModel,
    state: &MenuState,
    viewport: nuraloumi_render_cairo::Viewport,
) -> f64 {
    let metrics = nuraloumi_render_cairo::LayoutMetrics::default();
    let visible = state.visible_items(menu);
    let row_height = |item: &MenuItem| match item.kind {
        MenuItemKind::Action | MenuItemKind::Submenu | MenuItemKind::Checkable => {
            metrics.primary_row_height.max(48.0)
        }
        MenuItemKind::Section | MenuItemKind::Status => metrics.compact_row_height,
        MenuItemKind::Separator => metrics.separator_row_height,
    };
    let content_height = visible.iter().map(|item| row_height(item)).sum::<f64>();
    let max_panel_height =
        (viewport.height - metrics.outer_margin * 2.0).max(metrics.header_height);
    let panel_height = (metrics.header_height + content_height).min(max_panel_height);
    let body_height = (panel_height - metrics.header_height).max(0.0);
    let max_offset = (content_height - body_height).max(0.0);
    if max_offset <= 0.0 {
        return 0.0;
    }

    let Some(selected_id) = state.selected_id.as_deref() else {
        return 0.0;
    };
    let mut top = 0.0;
    for item in visible {
        let height = row_height(item);
        if item.id == selected_id {
            return (top + height - body_height).clamp(0.0, max_offset);
        }
        top += height;
    }
    0.0
}

/// Manual viewport scrolling is presentation state, not keyboard selection.
/// It is shared by the standalone menu and the panel-owned launcher, and never
/// turns a swipe into a row activation.
#[derive(Debug, Default)]
pub struct MenuScroll {
    offset: Option<f64>,
    touches: BTreeMap<i32, TouchScrollGesture>,
}

#[derive(Debug, Clone, Copy)]
struct TouchScrollGesture {
    start_y: f64,
    last_y: f64,
    dragging: bool,
    cancelled: bool,
}

impl MenuScroll {
    pub fn offset(&self) -> Option<f64> {
        self.offset
    }

    pub fn reset(&mut self) {
        self.offset = None;
        self.touches.clear();
    }

    pub fn wheel(&mut self, window: nuraloumi_render_cairo::ScrollWindow, delta_y: f64) -> bool {
        // Wayland wheel axes commonly arrive in 15-unit increments. Match one
        // approximately 48px menu row per wheel notch, while retaining smooth
        // fractional touchpad deltas.
        self.scroll_by(window, delta_y * 3.0)
    }

    fn scroll_by(&mut self, window: nuraloumi_render_cairo::ScrollWindow, delta: f64) -> bool {
        if !delta.is_finite() || window.max_offset <= 0.0 {
            return false;
        }
        let original = self.offset.unwrap_or(window.offset);
        let next = (original + delta).clamp(0.0, window.max_offset);
        self.offset = Some(next);
        (next - original).abs() > f64::EPSILON
    }

    pub fn touch_down(&mut self, id: i32, y: f64, window: nuraloumi_render_cairo::ScrollWindow) {
        if y >= window.viewport.y && y < window.viewport.bottom() && window.max_offset > 0.0 {
            let multi_touch = !self.touches.is_empty();
            if multi_touch {
                for gesture in self.touches.values_mut() {
                    gesture.cancelled = true;
                }
            }
            self.touches.insert(
                id,
                TouchScrollGesture {
                    start_y: y,
                    last_y: y,
                    dragging: false,
                    cancelled: multi_touch,
                },
            );
        }
    }

    pub fn touch_motion(
        &mut self,
        id: i32,
        y: f64,
        window: nuraloumi_render_cairo::ScrollWindow,
    ) -> bool {
        let Some(gesture) = self.touches.get_mut(&id) else {
            return false;
        };
        if gesture.cancelled {
            return false;
        }
        let delta = gesture.last_y - y;
        gesture.last_y = y;
        if !gesture.dragging {
            if (gesture.start_y - y).abs() < 8.0 {
                return false;
            }
            gesture.dragging = true;
        }
        self.scroll_by(window, delta)
    }

    /// True means the finger dragged; the caller must suppress touch-up click.
    pub fn touch_up(&mut self, id: i32) -> bool {
        self.touches
            .remove(&id)
            .is_some_and(|gesture| gesture.dragging || gesture.cancelled)
    }
}

/// Render a semantic menu while following its current selection through a
/// clipped viewport. This is the common live-menu path for both the standalone
/// menu and panel-owned launcher.
pub fn render_menu_follow_selection(
    renderer: &nuraloumi_render_cairo::CairoRenderer,
    menu: &MenuModel,
    state: &MenuState,
    viewport: nuraloumi_render_cairo::Viewport,
    tokens: &nuraloumi_core::ThemeTokens,
    options: nuraloumi_render_cairo::RenderOptions,
    transition: Option<nuraloumi_core::Transition>,
) -> Result<
    (
        nuraloumi_render_cairo::Scene,
        nuraloumi_render_cairo::RenderedBuffer,
    ),
    String,
> {
    render_menu_with_scroll(
        renderer, menu, state, viewport, tokens, options, transition, None,
    )
}

/// Render a manually scrolled menu without snapping back to keyboard focus.
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn render_menu_with_scroll(
    renderer: &nuraloumi_render_cairo::CairoRenderer,
    menu: &MenuModel,
    state: &MenuState,
    viewport: nuraloumi_render_cairo::Viewport,
    tokens: &nuraloumi_core::ThemeTokens,
    options: nuraloumi_render_cairo::RenderOptions,
    transition: Option<nuraloumi_core::Transition>,
    manual_offset: Option<f64>,
) -> Result<
    (
        nuraloumi_render_cairo::Scene,
        nuraloumi_render_cairo::RenderedBuffer,
    ),
    String,
> {
    render_menu_with_glyphs_and_scroll(
        renderer,
        menu,
        state,
        viewport,
        tokens,
        options,
        transition,
        None,
        manual_offset,
    )
}

#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn render_menu_with_glyphs<'a>(
    renderer: &nuraloumi_render_cairo::CairoRenderer,
    menu: &'a MenuModel,
    state: &MenuState,
    viewport: nuraloumi_render_cairo::Viewport,
    tokens: &nuraloumi_core::ThemeTokens,
    options: nuraloumi_render_cairo::RenderOptions,
    transition: Option<nuraloumi_core::Transition>,
    glyph_resolver: Option<&'a dyn Fn(&str) -> Option<char>>,
) -> Result<
    (
        nuraloumi_render_cairo::Scene,
        nuraloumi_render_cairo::RenderedBuffer,
    ),
    String,
> {
    render_menu_with_glyphs_and_scroll(
        renderer,
        menu,
        state,
        viewport,
        tokens,
        options,
        transition,
        glyph_resolver,
        None,
    )
}

#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn render_menu_with_glyphs_and_scroll<'a>(
    renderer: &nuraloumi_render_cairo::CairoRenderer,
    menu: &'a MenuModel,
    state: &MenuState,
    viewport: nuraloumi_render_cairo::Viewport,
    tokens: &nuraloumi_core::ThemeTokens,
    options: nuraloumi_render_cairo::RenderOptions,
    transition: Option<nuraloumi_core::Transition>,
    glyph_resolver: Option<&'a dyn Fn(&str) -> Option<char>>,
    manual_offset: Option<f64>,
) -> Result<
    (
        nuraloumi_render_cairo::Scene,
        nuraloumi_render_cairo::RenderedBuffer,
    ),
    String,
> {
    // Search results are intentionally limited to matching actions, but the
    // launcher tab strip must remain visible while searching. Build a bounded
    // presentation-only menu with all five tabs and matching content rows;
    // the original semantic MenuModel retains authoritative action identity.
    let searching_launcher = menu.id == "launcher" && !state.query.trim().is_empty();
    let presentation_menu = searching_launcher.then(|| {
        let visible_ids = state
            .visible_items(menu)
            .into_iter()
            .map(|item| item.id.as_str())
            .collect::<BTreeSet<_>>();
        MenuModel {
            id: menu.id.clone(),
            title: menu.title.clone(),
            items: menu
                .items
                .iter()
                .filter(|item| {
                    item.id.starts_with("overview.mode.") || visible_ids.contains(item.id.as_str())
                })
                .cloned()
                .collect(),
        }
    });
    let presentation_state = searching_launcher.then(|| {
        let mut display = state.clone();
        display.query.clear();
        display
    });
    let adapter = nuraloumi_render_cairo::CoreMenuAdapter::new(
        presentation_menu.as_ref().unwrap_or(menu),
        presentation_state.as_ref().unwrap_or(state),
    );
    let adapter = if let Some(resolver) = glyph_resolver {
        adapter.with_glyph_resolver(resolver)
    } else {
        // The normal render path passes None: supply the shell's populated
        // default table rather than silently rendering every row text-only.
        let table = default_glyph_resolver();
        adapter.with_glyph_resolver(move |id| table.resolve(id))
    };
    let interaction = nuraloumi_render_cairo::InteractionState {
        // Layout keeps the selected row visible. During manual scrolling that
        // would undo every wheel/swipe movement on the next repaint.
        selected_id: manual_offset
            .is_none()
            .then(|| state.selected_id.clone())
            .flatten(),
        pressed_id: None,
        scroll_offset: if let Some(offset) = manual_offset {
            offset
        } else if searching_launcher {
            0.0
        } else {
            selection_follow_scroll_offset(menu, state, viewport)
        },
    };
    let theme = nuraloumi_render_cairo::Theme::from(tokens);
    let scene = renderer.build_scene(&adapter, &interaction, viewport, &theme, options);
    let buffer = match transition {
        Some(transition) => renderer.render_scene_transition(&scene, transition),
        None => renderer.render_scene(&scene),
    }
    .map_err(|error| error.to_string())?;
    Ok((scene, buffer))
}

impl Default for ShellConfig {
    fn default() -> Self {
        Self {
            config_version: 1,
            surface: BTreeMap::new(),
            providers: ProviderConfig::default(),
            panel: PanelConfig::default(),
            extra: BTreeMap::new(),
            panel_edge: PanelEdge::Top,
            panel_height: 48,
            menu_width: 448,
            row_height: 48,
            theme: Theme::Dark,
            palette: None,
            launcher_fullscreen: false,
            reduced_motion: false,
            launcher: LauncherPreferences::default(),
            menu_dismissal: MenuDismissalConfig::default(),
            keybindings: KeybindingConfig::default(),
        }
    }
}

pub fn dismiss_backdrop_margins(edge: PanelEdge, panel_height: u32) -> (i32, i32, i32, i32) {
    let height = i32::try_from(panel_height).unwrap_or(i32::MAX);
    match edge {
        PanelEdge::Top => (height, 0, 0, 0),
        PanelEdge::Right => (0, height, 0, 0),
        PanelEdge::Bottom => (0, 0, height, 0),
        PanelEdge::Left => (0, 0, 0, height),
    }
}

pub fn dismiss_backdrop_enabled_for_renderer(
    policy: MenuDismissalConfig,
    wlr_renderer: Option<&str>,
    mesa_driver_override: Option<&str>,
) -> bool {
    if !policy.outside_press {
        return false;
    }

    // The outside-dismiss implementation uses a transparent output-sized
    // layer-shell surface. Keep that surface off the still-unqualified
    // Tegra20/Grate GLES2 path: it adds a full-screen alpha composition pass
    // to every transient menu and can amplify compositor stalls. One-shot
    // action dismissal is independent and remains enabled.
    policy.grate_backdrop
        || !(wlr_renderer == Some("gles2") && mesa_driver_override == Some("grate"))
}

pub fn blank_press_requests_dismiss(
    policy: MenuDismissalConfig,
    input_enabled: bool,
    hit_region_present: bool,
) -> bool {
    policy.inside_blank_press && input_enabled && !hit_region_present
}

pub fn successful_action_requests_dismiss(
    policy: MenuDismissalConfig,
    action: &MenuAction,
) -> bool {
    policy.after_one_shot_action
        && matches!(
            action,
            MenuAction::Custom { kind, .. }
                if kind == "app.launch"
                    || kind == "window.focus"
                    || kind == "desktop.switch"
        )
}

impl ShellConfig {
    pub fn active_palette(&self) -> ThemePalette {
        self.palette.unwrap_or(match self.theme {
            Theme::Dark => ThemePalette::SlateDark,
            Theme::Light => ThemePalette::PaperLight,
        })
    }

    pub fn active_theme_tokens(&self) -> &'static nuraloumi_core::ThemeTokens {
        self.active_palette().tokens()
    }

    pub fn select_palette(&mut self, palette: ThemePalette) {
        self.palette = Some(palette);
        // Keep legacy consumers on a palette with the correct luminance.
        self.theme = if palette == ThemePalette::PaperLight {
            Theme::Light
        } else {
            Theme::Dark
        };
    }

    /// Never expose a smaller-than-touch-safe strip on the compositor. Legacy
    /// configurations specifying 40px stay parseable, but use 48px at runtime.
    pub fn effective_panel_height(&self) -> u32 {
        self.panel_height.max(48)
    }

    pub fn validate(&self) -> Result<(), String> {
        self.panel.osk.validate()?;
        if self.config_version > 1 {
            return Err(format!(
                "unsupported config_version {}; expected 0 or 1",
                self.config_version
            ));
        }
        if self.panel.quick_launch.len() > 16 {
            return Err("panel.quick_launch allows at most 16 slots".into());
        }
        for (index, slot) in self.panel.quick_launch.iter().enumerate() {
            slot.validate()
                .map_err(|e| format!("panel.quick_launch[{index}]: {e}"))?;
        }
        if self.providers.weather_cache_seconds == 0
            || self.providers.resources.refresh_interval_ms == 0
            || self.providers.resources.top_process_count == 0
        {
            return Err(
                "provider refresh/cache intervals and top_process_count must be positive".into(),
            );
        }
        for (name, section) in &self.surface {
            if section.refresh_interval_ms == Some(0) {
                return Err(format!(
                    "surface.{name}.refresh_interval_ms must be positive"
                ));
            }
        }
        if !(40..=72).contains(&self.panel_height) {
            return Err(format!(
                "panel_height {} is invalid; expected 40..=72 logical px",
                self.panel_height
            ));
        }
        if !(320..=720).contains(&self.menu_width) {
            return Err(format!(
                "menu_width {} is invalid; expected 320..=720 logical px",
                self.menu_width
            ));
        }
        if !(40..=72).contains(&self.row_height) {
            return Err(format!(
                "row_height {} is invalid; expected 40..=72 logical px",
                self.row_height
            ));
        }
        self.launcher.validate()?;
        KeybindingRegistry::from_config(&self.keybindings)?;
        Ok(())
    }
}

impl LauncherPreferences {
    fn validate(&self) -> Result<(), String> {
        const MAX_IDS: usize = 64;
        if self.pinned.len() > MAX_IDS
            || self.hidden.len() > MAX_IDS
            || self.labels.len() > MAX_IDS
            || self.app_id_aliases.len() > MAX_IDS
        {
            return Err(
                "launcher preference collections may contain at most 64 desktop IDs".into(),
            );
        }
        for id in self
            .pinned
            .iter()
            .chain(self.hidden.iter())
            .chain(self.labels.keys())
            .chain(self.app_id_aliases.keys())
        {
            validate_launcher_desktop_id(id)?;
        }
        for label in self.labels.values() {
            if label.trim().is_empty()
                || label.chars().count() > 128
                || label.contains(['\0', '\n', '\r'])
            {
                return Err("launcher labels must be non-empty and at most 128 characters".into());
            }
        }
        for aliases in self.app_id_aliases.values() {
            if aliases.len() > 8 {
                return Err("launcher app-id alias lists may contain at most 8 entries".into());
            }
            for alias in aliases {
                if alias.is_empty() || alias.len() > 128 || alias.contains(['\0', '\n', '\r', '/'])
                {
                    return Err(
                        "launcher app-id aliases must be simple non-empty identifiers".into(),
                    );
                }
            }
        }
        Ok(())
    }
}

fn validate_launcher_desktop_id(id: &str) -> Result<(), String> {
    if id.is_empty()
        || id.len() > 512
        || !id.ends_with(".desktop")
        || id.contains(['\0', '\n', '\r', '/'])
    {
        return Err(format!("invalid launcher desktop ID {id:?}"));
    }
    Ok(())
}

pub fn load_config(path: impl AsRef<Path>) -> Result<ShellConfig, String> {
    let path = path.as_ref();
    let text = fs::read_to_string(path)
        .map_err(|err| format!("failed to read config {}: {err}", path.display()))?;
    let config: ShellConfig = parse_by_extension(path, &text)?;
    config
        .validate()
        .map_err(|err| format!("invalid config {}: {err}", path.display()))?;
    for key in config.extra.keys() {
        eprintln!(
            "warning: {}: unknown top-level config key {key:?} (ignored)",
            path.display()
        );
    }
    Ok(config)
}

pub fn load_config_or_default(explicit: Option<&Path>) -> Result<ShellConfig, String> {
    let xdg = env::var_os("XDG_CONFIG_HOME").map(PathBuf::from);
    let home = env::var_os("HOME").map(PathBuf::from);
    let mut config = load_config_from_sources(explicit, xdg.as_deref(), home.as_deref())?;
    if let Some(root) = config_directory(xdg.as_deref(), home.as_deref()) {
        match read_palette_override(&root.join("appearance.toml")) {
            Ok(Some(palette)) => config.select_palette(palette),
            Ok(None) => {}
            Err(error) => eprintln!("nuraloumi-appearance-persistence: {error}"),
        }
    }
    Ok(config)
}

fn config_directory(xdg: Option<&Path>, home: Option<&Path>) -> Option<PathBuf> {
    xdg.filter(|path| path.is_absolute())
        .map(Path::to_path_buf)
        .or_else(|| {
            home.filter(|path| path.is_absolute())
                .map(|h| h.join(".config"))
        })
        .map(|root| root.join("nuraloumi"))
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct AppearanceOverride {
    palette: ThemePalette,
}

fn read_palette_override(path: &Path) -> Result<Option<ThemePalette>, String> {
    match fs::read_to_string(path) {
        Ok(source) if source.len() <= 1024 => toml::from_str::<AppearanceOverride>(&source)
            .map(|value| Some(value.palette))
            .map_err(|error| format!("invalid appearance override {}: {error}", path.display())),
        Ok(_) => Err("appearance override exceeds 1024 bytes".into()),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(error) => Err(format!(
            "cannot read appearance override {}: {error}",
            path.display()
        )),
    }
}

fn persist_palette_at(path: &Path, palette: ThemePalette) -> Result<(), String> {
    let dir = path
        .parent()
        .ok_or_else(|| "appearance path has no parent".to_owned())?;
    fs::create_dir_all(dir).map_err(|error| format!("create appearance directory: {error}"))?;
    let temporary = dir.join(format!(".appearance-{}.tmp", std::process::id()));
    let source = format!("palette = \"{}\"\n", palette.as_str());
    let result = (|| -> Result<(), String> {
        let mut file = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&temporary)
            .map_err(|error| format!("open appearance temporary: {error}"))?;
        file.write_all(source.as_bytes())
            .map_err(|error| format!("write appearance preference: {error}"))?;
        file.sync_all()
            .map_err(|error| format!("sync appearance preference: {error}"))?;
        fs::rename(&temporary, path)
            .map_err(|error| format!("publish appearance preference: {error}"))?;
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_file(&temporary);
    }
    result
}

/// Persist an explicit user-picked palette, leaving their main config,
/// comments and unrelated settings untouched.
pub fn persist_palette_override(palette: ThemePalette) -> Result<(), String> {
    let xdg = env::var_os("XDG_CONFIG_HOME").map(PathBuf::from);
    let home = env::var_os("HOME").map(PathBuf::from);
    let root = config_directory(xdg.as_deref(), home.as_deref())
        .ok_or_else(|| "no absolute XDG_CONFIG_HOME or HOME available".to_owned())?;
    persist_palette_at(&root.join("appearance.toml"), palette)
}

fn load_config_from_sources(
    explicit: Option<&Path>,
    xdg_config_home: Option<&Path>,
    home: Option<&Path>,
) -> Result<ShellConfig, String> {
    if let Some(path) = explicit {
        return load_config(path);
    }
    let root = xdg_config_home
        .filter(|path| path.is_absolute())
        .map(Path::to_path_buf)
        .or_else(|| home.map(|path| path.join(".config")));
    let Some(root) = root else {
        return Ok(ShellConfig::default());
    };
    for name in ["config.toml", "config.json"] {
        let candidate = root.join("nuraloumi").join(name);
        if candidate.exists() {
            return load_config(candidate);
        }
    }
    Ok(ShellConfig::default())
}

pub fn load_menu(path: impl AsRef<Path>) -> Result<MenuModel, String> {
    let path = path.as_ref();
    let text = fs::read_to_string(path)
        .map_err(|err| format!("failed to read menu {}: {err}", path.display()))?;
    let menu: MenuModel = parse_by_extension(path, &text)?;
    menu.validate().map_err(|error| error.to_string())?;
    Ok(menu)
}

fn parse_by_extension<T>(path: &Path, text: &str) -> Result<T, String>
where
    T: for<'de> Deserialize<'de>,
{
    match path.extension().and_then(|ext| ext.to_str()) {
        Some("json") => serde_json::from_str(text)
            .map_err(|err| format!("invalid JSON in {}: {err}", path.display())),
        Some("toml") => {
            toml::from_str(text).map_err(|err| format!("invalid TOML in {}: {err}", path.display()))
        }
        other => Err(format!(
            "unsupported file extension {:?} for {}; expected .json or .toml",
            other,
            path.display()
        )),
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ValueState {
    Ready,
    Unavailable,
    Stale,
    Error,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProviderValue {
    pub state: ValueState,
    #[serde(default)]
    pub value: Option<String>,
    #[serde(default)]
    pub message: Option<String>,
}

impl ProviderValue {
    fn subtitle(&self) -> String {
        match self.state {
            ValueState::Ready => self.value.clone().unwrap_or_else(|| "Ready".into()),
            ValueState::Unavailable => self.value.clone().unwrap_or_else(|| "Unavailable".into()),
            ValueState::Stale => self
                .value
                .as_deref()
                .map(|value| format!("Stale · {value}"))
                .unwrap_or_else(|| "Stale".into()),
            ValueState::Error => "Error".into(),
        }
    }

    fn available(&self) -> bool {
        self.state == ValueState::Ready
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WifiNetworkEntry {
    pub ssid: String,
    #[serde(default)]
    pub signal_percent: Option<u8>,
    #[serde(default)]
    pub secured: bool,
    #[serde(default)]
    pub connected: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BluetoothDeviceEntry {
    pub id: String,
    pub label: String,
    #[serde(default)]
    pub paired: bool,
    #[serde(default)]
    pub connected: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TaskEntry {
    pub id: String,
    pub label: String,
    pub state: String,
    #[serde(default)]
    pub cpu_percent: Option<u8>,
    #[serde(default)]
    pub memory_mib: Option<u32>,
}

const fn default_window_control_enabled() -> bool {
    true
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WindowEntry {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub app_id: Option<String>,
    #[serde(default)]
    pub focused: bool,
    #[serde(default)]
    pub fullscreen: bool,
    #[serde(default = "default_window_control_enabled")]
    pub focusable: bool,
    #[serde(default = "default_window_control_enabled")]
    pub fullscreen_controllable: bool,
    #[serde(default = "default_window_control_enabled")]
    pub closable: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WindowThumbnailEntry {
    pub window_id: String,
    pub width: u32,
    pub height: u32,
    #[serde(default)]
    pub pixels: Vec<u8>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ApplicationEntry {
    pub id: String,
    pub label: String,
    #[serde(default)]
    pub generic_name: Option<String>,
    #[serde(default)]
    pub keywords: Vec<String>,
    #[serde(default)]
    pub launchable: bool,
    #[serde(default)]
    pub pinned: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum AppActivation {
    Launch,
    FocusWindow(String),
    AlreadyFocused,
}

pub fn apply_launcher_preferences(
    applications: &mut Vec<ApplicationEntry>,
    preferences: &LauncherPreferences,
) {
    if preferences == &LauncherPreferences::default() {
        return;
    }
    let hidden = preferences
        .hidden
        .iter()
        .map(String::as_str)
        .collect::<BTreeSet<_>>();
    applications.retain(|application| !hidden.contains(application.id.as_str()));
    let rank = preferences
        .pinned
        .iter()
        .enumerate()
        .map(|(index, id)| (id.as_str(), index))
        .collect::<BTreeMap<_, _>>();
    for application in applications.iter_mut() {
        if let Some(label) = preferences.labels.get(&application.id) {
            application.label = label.clone();
        }
        application.pinned = rank.contains_key(application.id.as_str());
    }
    if rank.is_empty() {
        return;
    }
    let mut indexed = applications.drain(..).enumerate().collect::<Vec<_>>();
    indexed.sort_by_key(|(original, application)| {
        (
            rank.get(application.id.as_str())
                .copied()
                .unwrap_or(usize::MAX),
            *original,
        )
    });
    applications.extend(indexed.into_iter().map(|(_, application)| application));
}

/// Overlay persisted launcher state over the already-discovered, configured
/// desktop entries. Preserve provider authority and display metadata.
pub fn apply_launcher_state(snapshot: &mut FixtureSnapshot, state: &favorites::FavoritesStore) {
    let visible = state.visible(&snapshot.applications, |app| app.id.as_str());
    let ordered = visible.all();
    let mut entries = std::mem::take(&mut snapshot.applications)
        .into_iter()
        .map(|entry| (entry.id.clone(), entry))
        .collect::<BTreeMap<_, _>>();
    snapshot.applications = ordered
        .into_iter()
        .filter_map(|id| {
            entries.remove(&id).map(|mut entry| {
                entry.pinned = visible.favorites.contains(&id);
                entry
            })
        })
        .collect();
    snapshot.recent_application_ids = visible.recent;
}

/// Apply the persisted user state after XDG discovery/preferences, never to
/// an arbitrary fixture or during rendering.
pub fn refresh_user_launcher_state(
    snapshot: &mut FixtureSnapshot,
    preferences: &LauncherPreferences,
) -> Result<(), String> {
    let path = favorites::user_state_path().map_err(|error| error.to_string())?;
    let store = favorites::FavoritesStore::load_or_seed(&path, &preferences.pinned)
        .map_err(|error| format!("launcher state {}: {error}", path.display()))?;
    apply_launcher_state(snapshot, &store);
    Ok(())
}

/// Called on the shell action path, never by the Cairo renderer. Reloads the
/// latest state under a bounded inter-process lock before applying an action.
pub fn update_user_launcher_state(
    snapshot: &mut FixtureSnapshot,
    preferences: &LauncherPreferences,
    action_kind: &str,
    payload: &str,
) -> Result<bool, String> {
    if !matches!(
        action_kind,
        "launcher.favorite.toggle" | "launcher.favorite.move_up" | "launcher.recent.clear"
    ) {
        return Ok(false);
    }
    let path = favorites::user_state_path().map_err(|error| error.to_string())?;
    update_user_launcher_state_at_path(snapshot, preferences, action_kind, payload, &path)
}

/// Testable action adapter with an explicit path; actions remain typed.
pub fn update_user_launcher_state_at_path(
    snapshot: &mut FixtureSnapshot,
    preferences: &LauncherPreferences,
    action_kind: &str,
    payload: &str,
    path: &Path,
) -> Result<bool, String> {
    use favorites::FavoriteAction;
    let action = match action_kind {
        "launcher.favorite.toggle" => FavoriteAction::Toggle(payload.to_owned()),
        "launcher.favorite.move_up" => FavoriteAction::MoveEarlier(payload.to_owned()),
        "launcher.recent.clear" => FavoriteAction::ClearRecent,
        _ => return Ok(false),
    };
    persist_launcher_action_at_path(snapshot, preferences, action, path)?;
    Ok(true)
}

pub fn record_user_application_activation(
    snapshot: &mut FixtureSnapshot,
    preferences: &LauncherPreferences,
    id: &str,
) -> Result<(), String> {
    let path = favorites::user_state_path().map_err(|error| error.to_string())?;
    record_user_application_activation_at_path(snapshot, preferences, id, &path)
}

pub fn record_user_application_activation_at_path(
    snapshot: &mut FixtureSnapshot,
    preferences: &LauncherPreferences,
    id: &str,
    path: &Path,
) -> Result<(), String> {
    persist_launcher_action_at_path(
        snapshot,
        preferences,
        favorites::FavoriteAction::RecordLaunch(id.to_owned()),
        path,
    )
}

fn persist_launcher_action_at_path(
    snapshot: &mut FixtureSnapshot,
    preferences: &LauncherPreferences,
    action: favorites::FavoriteAction,
    path: &Path,
) -> Result<(), String> {
    let discovered = snapshot
        .applications
        .iter()
        .map(|app| app.id.clone())
        .collect::<Vec<_>>();
    let state = favorites::update_serialized(path, &preferences.pinned, action, &discovered)
        .map_err(|error| format!("launcher state {}: {error}", path.display()))?;
    apply_launcher_state(snapshot, &state);
    Ok(())
}

pub fn resolve_app_activation(
    desktop_id: &str,
    windows: &[WindowEntry],
    preferences: &LauncherPreferences,
) -> AppActivation {
    let Some(stem) = desktop_id
        .strip_suffix(".desktop")
        .filter(|stem| !stem.is_empty())
    else {
        return AppActivation::Launch;
    };
    if stem.contains('/') || stem.contains(['\0', '\n', '\r']) {
        return AppActivation::Launch;
    }
    let mut identities = BTreeSet::from([stem]);
    if let Some(aliases) = preferences.app_id_aliases.get(desktop_id) {
        identities.extend(aliases.iter().map(String::as_str));
    }
    let mut matches = windows.iter().filter(|window| {
        window.focusable
            && window
                .app_id
                .as_deref()
                .is_some_and(|app_id| identities.contains(app_id))
    });
    let Some(window) = matches.next() else {
        return AppActivation::Launch;
    };
    if matches.next().is_some() {
        return AppActivation::Launch;
    }
    if window.focused {
        AppActivation::AlreadyFocused
    } else {
        AppActivation::FocusWindow(window.id.clone())
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MediaPlayerEntry {
    pub id: String,
    pub status: String,
    #[serde(default)]
    pub artist: Option<String>,
    #[serde(default)]
    pub title: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotificationHistoryEntry {
    pub id: u32,
    #[serde(default)]
    pub app: String,
    #[serde(default)]
    pub summary: String,
    #[serde(default)]
    pub body: String,
    #[serde(default)]
    pub actions: Vec<String>,
    #[serde(default)]
    pub default_action: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
struct NotificationInvokePayload {
    id: u32,
    action: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DesktopEntry {
    pub id: String,
    pub label: String,
    #[serde(default)]
    pub active: bool,
    #[serde(default)]
    pub urgent: bool,
    #[serde(default)]
    pub hidden: bool,
    #[serde(default = "default_desktop_switchable")]
    pub switchable: bool,
    #[serde(default)]
    pub window_count: usize,
}

const fn default_desktop_switchable() -> bool {
    true
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct DesktopControlCapabilities {
    pub list: bool,
    pub switch: bool,
    pub window_membership: bool,
    pub move_window: bool,
    pub sticky_window: bool,
}

impl DesktopControlCapabilities {
    pub const fn unavailable() -> Self {
        Self {
            list: false,
            switch: false,
            window_membership: false,
            move_window: false,
            sticky_window: false,
        }
    }
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum OverviewMode {
    #[default]
    All,
    Windows,
    Apps,
    Tasks,
    Desktops,
}

impl OverviewMode {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::All => "all",
            Self::Windows => "windows",
            Self::Apps => "apps",
            Self::Tasks => "tasks",
            Self::Desktops => "desktops",
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        match value {
            "all" => Ok(Self::All),
            "windows" | "window" => Ok(Self::Windows),
            "apps" | "applications" => Ok(Self::Apps),
            "tasks" | "task" | "processes" | "process" => Ok(Self::Tasks),
            "desktops" | "desktop" | "workspaces" | "workspace" => Ok(Self::Desktops),
            other => Err(format!("unknown overview mode {other:?}")),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
struct DesktopMovePayload {
    window_id: String,
    desktop_id: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DesktopCommand {
    Switch {
        desktop_id: String,
    },
    MoveWindow {
        window_id: String,
        desktop_id: String,
    },
}

pub fn parse_desktop_command(
    action: &MenuAction,
    snapshot: &FixtureSnapshot,
) -> Result<Option<DesktopCommand>, String> {
    match action {
        MenuAction::Custom { kind, payload } if kind == "desktop.switch" => {
            if !snapshot.desktop_capabilities.switch {
                return Err("compositor does not expose desktop switching".into());
            }
            let desktop = snapshot
                .desktops
                .iter()
                .find(|desktop| desktop.id == *payload)
                .ok_or_else(|| format!("desktop {payload:?} is not in the current snapshot"))?;
            if !desktop.switchable {
                return Err(format!("desktop {payload:?} is not activatable"));
            }
            Ok(Some(DesktopCommand::Switch {
                desktop_id: payload.clone(),
            }))
        }
        MenuAction::Custom { kind, payload } if kind == "desktop.move_window" => {
            if !snapshot.desktop_capabilities.move_window {
                return Err("compositor does not expose move-window-to-desktop control".into());
            }
            let payload: DesktopMovePayload = serde_json::from_str(payload)
                .map_err(|error| format!("invalid desktop move payload: {error}"))?;
            if !snapshot
                .windows
                .iter()
                .any(|window| window.id == payload.window_id)
            {
                return Err(format!(
                    "toplevel {:?} is not in the current snapshot",
                    payload.window_id
                ));
            }
            if !snapshot
                .desktops
                .iter()
                .any(|desktop| desktop.id == payload.desktop_id)
            {
                return Err(format!(
                    "desktop {:?} is not in the current snapshot",
                    payload.desktop_id
                ));
            }
            Ok(Some(DesktopCommand::MoveWindow {
                window_id: payload.window_id,
                desktop_id: payload.desktop_id,
            }))
        }
        _ => Ok(None),
    }
}

fn default_bluetooth_value() -> ProviderValue {
    ProviderValue {
        state: ValueState::Unavailable,
        value: None,
        message: Some("Bluetooth provider not connected".into()),
    }
}

fn default_media_value() -> ProviderValue {
    ProviderValue {
        state: ValueState::Unavailable,
        value: None,
        message: Some("MPRIS provider not connected".into()),
    }
}

fn default_notifications_value() -> ProviderValue {
    ProviderValue {
        state: ValueState::Unavailable,
        value: None,
        message: Some("Notification history provider not connected".into()),
    }
}

const fn default_brightness_writable() -> bool {
    true
}

const fn default_display_always_on() -> bool {
    true
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FixtureSnapshot {
    pub network: ProviderValue,
    #[serde(default)]
    pub wifi_radio_enabled: Option<bool>,
    pub audio: ProviderValue,
    pub battery: ProviderValue,
    #[serde(default)]
    pub battery_details: battery_status::BatteryDetails,
    pub clock: ProviderValue,
    pub brightness: ProviderValue,
    #[serde(default = "default_display_always_on")]
    pub display_always_on: bool,
    #[serde(default)]
    pub renderer: Option<String>,
    #[serde(default)]
    pub renderer_switch_available: bool,
    #[serde(default = "default_brightness_writable")]
    pub brightness_writable: bool,
    #[serde(default = "default_bluetooth_value")]
    pub bluetooth: ProviderValue,
    #[serde(default = "default_media_value")]
    pub media: ProviderValue,
    #[serde(default)]
    pub media_player: Option<MediaPlayerEntry>,
    #[serde(default = "default_notifications_value")]
    pub notifications: ProviderValue,
    #[serde(default)]
    pub notification_history: Vec<NotificationHistoryEntry>,
    #[serde(default)]
    pub feature_statuses: Vec<feature_status::FeatureStatus>,
    #[serde(default)]
    pub wifi_networks: Vec<WifiNetworkEntry>,
    #[serde(default)]
    pub bluetooth_devices: Vec<BluetoothDeviceEntry>,
    #[serde(default)]
    pub tasks: Vec<TaskEntry>,
    #[serde(default)]
    pub windows: Vec<WindowEntry>,
    #[serde(default)]
    pub window_thumbnails: Vec<WindowThumbnailEntry>,
    #[serde(default)]
    pub window_thumbnails_available: bool,
    #[serde(default)]
    pub window_thumbnail_issue: Option<String>,
    #[serde(default)]
    pub applications: Vec<ApplicationEntry>,
    /// Stable desktop IDs in most-recent-first order, excluding favorites.
    #[serde(default)]
    pub recent_application_ids: Vec<String>,
    #[serde(default)]
    pub desktops: Vec<DesktopEntry>,
    #[serde(default)]
    pub desktop_capabilities: DesktopControlCapabilities,
}

impl Default for FixtureSnapshot {
    fn default() -> Self {
        Self {
            network: ProviderValue {
                state: ValueState::Ready,
                value: Some("Lab Wi-Fi · 82%".into()),
                message: None,
            },
            wifi_radio_enabled: Some(true),
            audio: ProviderValue {
                state: ValueState::Ready,
                value: Some("46% · speaker".into()),
                message: None,
            },
            battery: ProviderValue {
                state: ValueState::Ready,
                value: Some("73% · AC unknown".into()),
                message: None,
            },
            battery_details: battery_status::BatteryDetails {
                capacity_percent: Some(73),
                ..battery_status::BatteryDetails::default()
            },
            clock: ProviderValue {
                state: ValueState::Ready,
                value: Some("23:42".into()),
                message: None,
            },
            brightness: ProviderValue {
                state: ValueState::Ready,
                value: Some("62%".into()),
                message: None,
            },
            display_always_on: true,
            renderer: None,
            renderer_switch_available: false,
            brightness_writable: true,
            bluetooth: ProviderValue {
                state: ValueState::Ready,
                value: Some("On · 1 connected".into()),
                message: None,
            },
            media: default_media_value(),
            media_player: None,
            notifications: default_notifications_value(),
            notification_history: Vec::new(),
            feature_statuses: Vec::new(),
            wifi_networks: vec![
                WifiNetworkEntry {
                    ssid: "Lab Wi-Fi".into(),
                    signal_percent: Some(82),
                    secured: true,
                    connected: true,
                },
                WifiNetworkEntry {
                    ssid: "Workshop".into(),
                    signal_percent: Some(61),
                    secured: true,
                    connected: false,
                },
            ],
            bluetooth_devices: vec![
                BluetoothDeviceEntry {
                    id: "headphones".into(),
                    label: "Headphones".into(),
                    paired: true,
                    connected: true,
                },
                BluetoothDeviceEntry {
                    id: "phone".into(),
                    label: "Phone".into(),
                    paired: true,
                    connected: false,
                },
            ],
            tasks: vec![
                TaskEntry {
                    id: "labwc".into(),
                    label: "labwc".into(),
                    state: "Running".into(),
                    cpu_percent: Some(2),
                    memory_mib: Some(18),
                },
                TaskEntry {
                    id: "nuraloumi-panel".into(),
                    label: "NuraLoumi panel".into(),
                    state: "Running".into(),
                    cpu_percent: Some(1),
                    memory_mib: Some(24),
                },
                TaskEntry {
                    id: "foot".into(),
                    label: "Terminal".into(),
                    state: "Sleeping".into(),
                    cpu_percent: Some(0),
                    memory_mib: Some(15),
                },
            ],
            window_thumbnails: Vec::new(),
            window_thumbnails_available: false,
            window_thumbnail_issue: None,
            windows: vec![
                WindowEntry {
                    id: "terminal".into(),
                    title: "Terminal — foot".into(),
                    app_id: Some("foot".into()),
                    focused: true,
                    fullscreen: false,
                    focusable: true,
                    fullscreen_controllable: true,
                    closable: true,
                },
                WindowEntry {
                    id: "files".into(),
                    title: "Files".into(),
                    app_id: Some("thunar".into()),
                    focused: false,
                    fullscreen: false,
                    focusable: true,
                    fullscreen_controllable: true,
                    closable: true,
                },
            ],
            applications: vec![
                ApplicationEntry {
                    id: "foot.desktop".into(),
                    label: "Terminal".into(),
                    generic_name: Some("Terminal emulator".into()),
                    keywords: vec!["shell".into(), "console".into()],
                    launchable: true,
                    pinned: false,
                },
                ApplicationEntry {
                    id: "thunar.desktop".into(),
                    label: "Files".into(),
                    generic_name: Some("File manager".into()),
                    keywords: vec!["files".into(), "folders".into()],
                    launchable: true,
                    pinned: false,
                },
                ApplicationEntry {
                    id: "firefox.desktop".into(),
                    label: "Browser".into(),
                    generic_name: Some("Web browser".into()),
                    keywords: vec!["web".into(), "internet".into()],
                    launchable: true,
                    pinned: false,
                },
            ],
            recent_application_ids: Vec::new(),
            desktops: vec![
                DesktopEntry {
                    id: "1".into(),
                    label: "Desktop 1".into(),
                    active: true,
                    urgent: false,
                    hidden: false,
                    switchable: true,
                    window_count: 2,
                },
                DesktopEntry {
                    id: "2".into(),
                    label: "Desktop 2".into(),
                    active: false,
                    urgent: false,
                    hidden: false,
                    switchable: true,
                    window_count: 0,
                },
            ],
            desktop_capabilities: DesktopControlCapabilities {
                list: true,
                switch: false,
                window_membership: false,
                move_window: false,
                sticky_window: false,
            },
        }
    }
}

pub fn load_fixture_snapshot(path: impl AsRef<Path>) -> Result<FixtureSnapshot, String> {
    let path = path.as_ref();
    let text = fs::read_to_string(path)
        .map_err(|err| format!("failed to read fixture {}: {err}", path.display()))?;
    parse_by_extension(path, &text)
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MenuFamily {
    Launcher,
    Appearance,
    ControlCenter,
    Network,
    Bluetooth,
    Display,
    Audio,
    Power,
    Tasks,
    Windows,
    System,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ControlCenterTab {
    #[default]
    Media,
    Network,
    Display,
    System,
    Notifications,
    FeaturesServices,
}

impl ControlCenterTab {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Media => "media",
            Self::Network => "network",
            Self::Display => "display",
            Self::System => "system",
            Self::Notifications => "notifications",
            Self::FeaturesServices => "features-services",
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        match value {
            "media" | "audio" => Ok(Self::Media),
            "network" | "wifi" | "bluetooth" => Ok(Self::Network),
            "display" | "brightness" => Ok(Self::Display),
            "system" | "power" => Ok(Self::System),
            "notifications" | "notification" | "notices" => Ok(Self::Notifications),
            "features-services" | "features" | "services" => Ok(Self::FeaturesServices),
            other => Err(format!("unknown control-center tab {other:?}")),
        }
    }
}

pub fn build_family(family: MenuFamily, snapshot: &FixtureSnapshot) -> MenuModel {
    match family {
        MenuFamily::Launcher => build_launcher_menu_for(snapshot, OverviewMode::All),
        MenuFamily::Appearance => build_appearance_menu(ThemePalette::SlateDark),
        MenuFamily::ControlCenter => {
            build_control_center_menu(snapshot, ControlCenterTab::default())
        }
        MenuFamily::Network => build_network_menu(snapshot),
        MenuFamily::Bluetooth => build_bluetooth_menu(snapshot),
        MenuFamily::Display => build_display_menu(snapshot),
        MenuFamily::Audio => build_audio_menu(snapshot),
        MenuFamily::Power => build_power_menu(snapshot),
        MenuFamily::Tasks => build_tasks_menu(snapshot),
        MenuFamily::Windows => build_windows_menu(snapshot),
        MenuFamily::System => build_system_menu(snapshot),
    }
}

pub fn build_launcher_menu() -> MenuModel {
    build_launcher_menu_for(&FixtureSnapshot::default(), OverviewMode::All)
}

fn launcher_application_item(application: &ApplicationEntry) -> MenuItem {
    // Desktop IDs and search keywords are implementation metadata, not
    // useful subtitles. Keep just one human-readable generic name.
    let subtitle = application
        .generic_name
        .as_deref()
        .filter(|name| !name.trim().is_empty() && *name != application.label);
    custom_action(
        &format!("overview.app.{}", application.id),
        &application.label,
        subtitle,
        "app.launch",
        &application.id,
        application.launchable,
    )
}

fn launcher_application_search_item(application: &ApplicationEntry, query: &str) -> MenuItem {
    let mut item = launcher_application_item(application);
    if !query.trim().is_empty() && !application.keywords.is_empty() {
        // Keep the existing keyword-based search semantics, but only expose
        // keyword metadata when a search is active. The normal launcher list
        // stays compact and free of technical desktop-entry fields.
        let mut parts = item.subtitle.take().into_iter().collect::<Vec<_>>();
        parts.push(
            application
                .keywords
                .iter()
                .take(3)
                .cloned()
                .collect::<Vec<_>>()
                .join(" · "),
        );
        item.subtitle = Some(parts.join(" · "));
    }
    item
}

pub fn build_launcher_menu_for(snapshot: &FixtureSnapshot, mode: OverviewMode) -> MenuModel {
    build_launcher_menu_for_query(snapshot, mode, "")
}

fn build_launcher_menu_for_query(
    snapshot: &FixtureSnapshot,
    mode: OverviewMode,
    query: &str,
) -> MenuModel {
    let searching = !query.trim().is_empty();
    // The persistent panel offers a real search field. A duplicate,
    // non-interactive pseudo-input obscured the first real menu items.
    // Renderer positions these five typed actions in a horizontal tab strip.
    // They remain ordinary semantic menu actions for touch and keyboard parity.
    let mut items = Vec::new();
    for candidate in [
        OverviewMode::All,
        OverviewMode::Apps,
        OverviewMode::Windows,
        OverviewMode::Desktops,
        OverviewMode::Tasks,
    ] {
        let label = match candidate {
            OverviewMode::All => "Home",
            OverviewMode::Apps => "Apps",
            OverviewMode::Windows => "Windows",
            OverviewMode::Desktops => "Spaces",
            OverviewMode::Tasks => "Tasks",
        };
        items.push(custom_action(
            &format!("overview.mode.{}", candidate.as_str()),
            label,
            None,
            "overview.mode",
            candidate.as_str(),
            candidate != mode,
        ));
    }

    if matches!(mode, OverviewMode::All | OverviewMode::Apps) {
        let pinned = snapshot
            .applications
            .iter()
            .filter(|application| application.pinned)
            .map(|application| launcher_application_search_item(application, query))
            .filter(|item| !searching || nuraloumi_core::matches_query(item, query))
            .take(8)
            .collect::<Vec<_>>();
        if !pinned.is_empty() {
            items.push(section("launcher.favorites", "Favorites"));
            items.extend(pinned);
        }
    }

    if matches!(mode, OverviewMode::All | OverviewMode::Windows)
        && (mode == OverviewMode::Windows || !snapshot.windows.is_empty())
    {
        items.push(section("launcher.windows", "Open windows"));
        if snapshot.windows.is_empty() {
            items.push(status(
                "launcher.windows.empty",
                "No windows detected",
                "Window listing may be unavailable with this compositor",
            ));
        } else {
            if mode == OverviewMode::Windows && !snapshot.window_thumbnails_available {
                items.push(status(
                    "launcher.windows.previews",
                    "Window previews unavailable",
                    snapshot
                        .window_thumbnail_issue
                        .as_deref()
                        .unwrap_or("Compositor does not advertise per-toplevel image capture"),
                ));
            }
            let window_limit = if mode == OverviewMode::All && !searching {
                8
            } else {
                16
            };
            items.extend(
                snapshot
                    .windows
                    .iter()
                    .map(|window| {
                        if mode == OverviewMode::Windows {
                            window_control_item(window, format!("overview.window.{}", window.id))
                        } else {
                            let subtitle = match (&window.app_id, window.focused) {
                                (Some(app_id), true) => format!("Focused · {app_id}"),
                                (Some(app_id), false) => app_id.clone(),
                                (None, true) => "Focused".to_owned(),
                                (None, false) => "Open window".to_owned(),
                            };
                            custom_action(
                                &format!("overview.window.{}", window.id),
                                &window.title,
                                Some(&subtitle),
                                "window.focus",
                                &window.id,
                                window.focusable,
                            )
                        }
                    })
                    .filter(|item| !searching || nuraloumi_core::matches_query(item, query))
                    .take(window_limit),
            );
        }
    }

    if matches!(mode, OverviewMode::All | OverviewMode::Apps) {
        let recent = snapshot
            .recent_application_ids
            .iter()
            .filter_map(|id| snapshot.applications.iter().find(|app| &app.id == id))
            .filter(|app| !app.pinned)
            .map(|application| launcher_application_search_item(application, query))
            .filter(|item| !searching || nuraloumi_core::matches_query(item, query))
            .take(8)
            .collect::<Vec<_>>();
        if !recent.is_empty() {
            items.push(section("launcher.recent", "Recent applications"));
            items.extend(recent);
        }
    }

    if matches!(mode, OverviewMode::All | OverviewMode::Apps) {
        let application_limit = if mode == OverviewMode::All && !searching {
            12
        } else {
            32
        };
        let applications = snapshot
            .applications
            .iter()
            .filter(|application| {
                !application.pinned && !snapshot.recent_application_ids.contains(&application.id)
            })
            .map(|application| launcher_application_search_item(application, query))
            .filter(|item| !searching || nuraloumi_core::matches_query(item, query))
            .take(application_limit)
            .collect::<Vec<_>>();
        items.push(section("launcher.apps", "Applications"));
        if applications.is_empty() {
            items.push(status(
                "launcher.apps.empty",
                "No other applications",
                if snapshot.applications.is_empty() {
                    "Desktop-entry provider has no visible applications"
                } else {
                    "Other apps appear in Favorites or Recent applications"
                },
            ));
        } else {
            items.extend(applications);
        }
    }

    if mode == OverviewMode::Apps {
        items.push(section("launcher.manage", "Manage favorites and history"));
        for (position, application) in snapshot.applications.iter().enumerate().take(32) {
            if searching
                && !nuraloumi_core::matches_query(
                    &launcher_application_search_item(application, query),
                    query,
                )
            {
                continue;
            }
            items.push(custom_action(
                &format!("launcher.pin.{}", application.id),
                &format!(
                    "{} {}",
                    if application.pinned { "★" } else { "☆" },
                    application.label
                ),
                Some(if application.pinned {
                    "Remove from favorites"
                } else {
                    "Add to favorites"
                }),
                "launcher.favorite.toggle",
                &application.id,
                true,
            ));
            if application.pinned && position > 0 {
                items.push(custom_action(
                    &format!("launcher.move_up.{}", application.id),
                    &format!("Move {} earlier", application.label),
                    None,
                    "launcher.favorite.move_up",
                    &application.id,
                    true,
                ));
            }
        }
        if !snapshot.recent_application_ids.is_empty() {
            items.push(custom_action(
                "launcher.clear_recent",
                "Clear recent applications",
                None,
                "launcher.recent.clear",
                "",
                true,
            ));
        }
    }

    if mode == OverviewMode::Tasks {
        items.push(section("launcher.tasks", "Running tasks"));
        if snapshot.tasks.is_empty() {
            items.push(status(
                "launcher.tasks.empty",
                "No task snapshot",
                "Read-only process provider has not reported tasks yet",
            ));
        } else {
            items.extend(
                snapshot
                    .tasks
                    .iter()
                    .map(|task| task_detail_item(task, format!("overview.task.{}", task.id)))
                    .filter(|item| !searching || nuraloumi_core::matches_query(item, query))
                    .take(24),
            );
        }
    }

    if mode == OverviewMode::Desktops {
        items.push(section("launcher.desktops", "Desktops"));
        if !snapshot.desktop_capabilities.list || snapshot.desktops.is_empty() {
            items.push(status(
                "launcher.desktops.unavailable",
                "Desktop integration unavailable",
                "Compositor adapter has not exposed desktop/workspace listing",
            ));
        } else {
            items.extend(
                snapshot
                    .desktops
                    .iter()
                    .filter(|desktop| !desktop.hidden)
                    .map(|desktop| {
                        let subtitle = match (
                            desktop.active,
                            desktop.urgent,
                            snapshot.desktop_capabilities.window_membership,
                        ) {
                            (true, true, true) => {
                                format!(
                                    "Active · needs attention · {} windows",
                                    desktop.window_count
                                )
                            }
                            (true, false, true) => {
                                format!("Active · {} windows", desktop.window_count)
                            }
                            (false, true, true) => {
                                format!("Needs attention · {} windows", desktop.window_count)
                            }
                            (false, false, true) => format!("{} windows", desktop.window_count),
                            (true, true, false) => "Active · needs attention".to_owned(),
                            (true, false, false) => "Active".to_owned(),
                            (false, true, false) => "Needs attention".to_owned(),
                            (false, false, false) => "Workspace".to_owned(),
                        };
                        if desktop.active {
                            status(
                                &format!("overview.desktop.{}", desktop.id),
                                &desktop.label,
                                &subtitle,
                            )
                        } else {
                            custom_action(
                                &format!("overview.desktop.{}", desktop.id),
                                &desktop.label,
                                Some(&subtitle),
                                "desktop.switch",
                                &desktop.id,
                                snapshot.desktop_capabilities.switch && desktop.switchable,
                            )
                        }
                    })
                    .filter(|item| !searching || nuraloumi_core::matches_query(item, query))
                    .take(16),
            );
        }

        if let Some(window) = snapshot.windows.iter().find(|window| window.focused) {
            items.push(section("launcher.desktop.move", "Move active window"));
            if !snapshot.desktop_capabilities.move_window {
                items.push(status(
                    "launcher.desktop.move.unavailable",
                    "Window move unavailable",
                    "Current standard Wayland protocols do not expose window-to-workspace membership/control",
                ));
            }
            for desktop in snapshot.desktops.iter().take(16) {
                let payload = serde_json::to_string(&DesktopMovePayload {
                    window_id: window.id.clone(),
                    desktop_id: desktop.id.clone(),
                })
                .expect("desktop move payload is serializable");
                items.push(custom_action(
                    &format!("overview.move.{}.{}", window.id, desktop.id),
                    &desktop.label,
                    Some(&window.title),
                    "desktop.move_window",
                    &payload,
                    snapshot.desktop_capabilities.move_window,
                ));
            }
        }
    }

    if mode == OverviewMode::All {
        items.extend([
            section("launcher.more", "More"),
            custom_action(
                "launcher.more.layout",
                "Toggle full-screen overview",
                Some("Switch between compact and full-screen launcher"),
                "overview.layout",
                "toggle",
                true,
            ),
            custom_action(
                "launcher.more.apps",
                "All applications",
                Some("Browse every discovered desktop application"),
                "overview.mode",
                OverviewMode::Apps.as_str(),
                true,
            ),
            custom_action(
                "launcher.more.appearance",
                "Appearance",
                Some("Theme and contrast"),
                "menu.open",
                "appearance",
                true,
            ),
            custom_action(
                "launcher.more.windows",
                "Window controls",
                Some("Focus, fullscreen and close open windows"),
                "overview.mode",
                OverviewMode::Windows.as_str(),
                true,
            ),
            custom_action(
                "launcher.more.desktops",
                "Desktops",
                Some("Switch workspaces and inspect desktop state"),
                "overview.mode",
                OverviewMode::Desktops.as_str(),
                true,
            ),
            custom_action(
                "launcher.more.tasks",
                "Tasks",
                Some("Inspect the read-only running task snapshot"),
                "overview.mode",
                OverviewMode::Tasks.as_str(),
                true,
            ),
            custom_action(
                "launcher.more.settings",
                "Settings",
                Some("Media · network · display · system · notifications"),
                "menu.open",
                "control-center",
                true,
            ),
            custom_action(
                "launcher.more.power",
                "Power",
                Some("Suspend, reboot and power controls"),
                "menu.open",
                "power",
                true,
            ),
        ]);
    }

    let title = match mode {
        OverviewMode::All => "Launcher",
        OverviewMode::Windows => "Windows",
        OverviewMode::Apps => "Applications",
        OverviewMode::Tasks => "Tasks",
        OverviewMode::Desktops => "Desktops",
    };
    MenuModel {
        id: "launcher".into(),
        title: title.into(),
        items,
    }
}

pub fn build_control_center_menu(snapshot: &FixtureSnapshot, tab: ControlCenterTab) -> MenuModel {
    let mut items = vec![section("control.tabs", "Control Center")];

    for candidate in [
        ControlCenterTab::Media,
        ControlCenterTab::Network,
        ControlCenterTab::Display,
        ControlCenterTab::System,
        ControlCenterTab::Notifications,
        ControlCenterTab::FeaturesServices,
    ] {
        let selected = candidate == tab;
        let label = match candidate {
            ControlCenterTab::Media => "Media",
            ControlCenterTab::Network => "Network",
            ControlCenterTab::Display => "Display",
            ControlCenterTab::System => "System",
            ControlCenterTab::Notifications => "Notifications",
            ControlCenterTab::FeaturesServices => "Features & Services",
        };
        items.push(custom_action(
            &format!("control.tab.{}", candidate.as_str()),
            label,
            Some(if selected {
                "Selected tab"
            } else {
                "Switch tab"
            }),
            "control.tab",
            candidate.as_str(),
            !selected,
        ));
    }

    match tab {
        ControlCenterTab::FeaturesServices => {}
        ControlCenterTab::Media => {
            let available = snapshot.audio.available();
            items.push(section("control.media.now-playing", "Now playing"));
            if let Some(player) = &snapshot.media_player {
                let label = player
                    .title
                    .as_deref()
                    .filter(|title| !title.is_empty())
                    .unwrap_or("Untitled media");
                let mut detail = Vec::new();
                if let Some(artist) = player.artist.as_deref().filter(|artist| !artist.is_empty()) {
                    detail.push(artist.to_owned());
                }
                detail.push(player.status.clone());
                items.extend([
                    status("control.media.player", label, &detail.join(" · ")),
                    custom_action(
                        "control.media.previous",
                        "Previous",
                        Some(label),
                        "media.previous",
                        &player.id,
                        true,
                    ),
                    custom_action(
                        "control.media.play-pause",
                        if player.status.eq_ignore_ascii_case("playing") {
                            "Pause"
                        } else {
                            "Play"
                        },
                        Some(label),
                        "media.play_pause",
                        &player.id,
                        true,
                    ),
                    custom_action(
                        "control.media.next",
                        "Next",
                        Some(label),
                        "media.next",
                        &player.id,
                        true,
                    ),
                ]);
            } else {
                items.push(provider_status(
                    "control.media.player",
                    "Media player",
                    &snapshot.media,
                ));
            }
            items.extend([
                section("control.media.audio", "Audio"),
                provider_status("control.media.volume", "Speaker volume", &snapshot.audio),
                toggle_action(
                    "control.media.mute",
                    "Mute",
                    "audio.mute",
                    available,
                    snapshot
                        .audio
                        .value
                        .as_deref()
                        .map(|value| value.to_ascii_lowercase().contains("muted")),
                    available.then_some("Toggle default speaker mute"),
                ),
                adjustable(
                    "control.media.down",
                    "Volume −5%",
                    "audio.volume",
                    -5,
                    available,
                ),
                adjustable(
                    "control.media.up",
                    "Volume +5%",
                    "audio.volume",
                    5,
                    available,
                ),
            ]);
        }
        ControlCenterTab::Network => {
            let wifi_available = snapshot.network.available();
            let bluetooth_available = snapshot.bluetooth.available();
            items.extend([
                section("control.network.status", "Connectivity"),
                provider_status("control.network.wifi.state", "Wi-Fi", &snapshot.network),
                toggle_action(
                    "control.network.wifi.toggle",
                    "Wi-Fi radio",
                    "network.wifi",
                    wifi_available,
                    None,
                    wifi_available.then_some("Toggle radio through the network provider"),
                ),
                custom_action(
                    "control.network.wifi.details",
                    "Wi-Fi networks…",
                    Some("Open scan results and connection controls"),
                    "menu.open",
                    "wifi",
                    true,
                ),
                provider_status(
                    "control.network.bluetooth.state",
                    "Bluetooth",
                    &snapshot.bluetooth,
                ),
                toggle_action(
                    "control.network.bluetooth.toggle",
                    "Bluetooth radio",
                    "bluetooth.radio",
                    bluetooth_available,
                    snapshot
                        .bluetooth
                        .value
                        .as_deref()
                        .map(|value| value.trim_start().starts_with("On")),
                    bluetooth_available.then_some("Toggle adapter power"),
                ),
                custom_action(
                    "control.network.bluetooth.details",
                    "Bluetooth devices…",
                    Some("Open paired and known device controls"),
                    "menu.open",
                    "bluetooth",
                    true,
                ),
            ]);
        }
        ControlCenterTab::Display => {
            let available = snapshot.brightness.available() && snapshot.brightness_writable;
            items.extend([
                section("control.display.brightness", "Display"),
                provider_status(
                    "control.display.brightness.state",
                    "Brightness",
                    &snapshot.brightness,
                ),
                adjustable(
                    "control.display.brightness.down",
                    "Brightness −10%",
                    "system.brightness",
                    -10,
                    available,
                ),
                adjustable(
                    "control.display.brightness.up",
                    "Brightness +10%",
                    "system.brightness",
                    10,
                    available,
                ),
                custom_action(
                    "control.display.details",
                    "Display controls…",
                    Some("Brightness and active-window fullscreen"),
                    "menu.open",
                    "display",
                    true,
                ),
            ]);
        }
        ControlCenterTab::System => {
            items.extend(renderer_items(snapshot));
            items.extend([
                section("control.system.status", "System"),
                provider_status("control.system.battery", "Battery", &snapshot.battery),
                provider_status("control.system.clock", "Clock", &snapshot.clock),
                section("control.system.session", "Session"),
                confirm_action("control.system.suspend", "Suspend", "system.suspend"),
                confirm_action("control.system.restart", "Restart…", "system.restart"),
                confirm_action("control.system.poweroff", "Power off…", "system.poweroff"),
            ]);
        }
        ControlCenterTab::Notifications => {
            items.push(section("control.notifications.center", "Notifications"));
            items.push(provider_status(
                "control.notifications.provider",
                "Notification history",
                &snapshot.notifications,
            ));
            if snapshot.notification_history.is_empty() {
                items.push(status(
                    "control.notifications.empty",
                    "No notifications",
                    if snapshot.notifications.available() {
                        "History is empty"
                    } else {
                        "Notification history is unavailable"
                    },
                ));
            } else {
                items.push(custom_action(
                    "control.notifications.clear",
                    "Clear history…",
                    Some("Remove every saved notification"),
                    "notification.clear",
                    "",
                    true,
                ));
                items.extend(
                    snapshot
                        .notification_history
                        .iter()
                        .take(24)
                        .map(notification_history_item),
                );
            }
        }
    }

    if tab == ControlCenterTab::FeaturesServices {
        items.push(section("control.features.heading", "Features & Services"));
        if snapshot.feature_statuses.is_empty() {
            items.push(status(
                "control.features.unknown",
                "Status unavailable",
                "No system inventory collected; status unknown",
            ));
        }
        for feature in &snapshot.feature_statuses {
            items.push(status(
                &format!("control.features.{}", feature.id),
                &feature.label,
                &feature.detail(),
            ));
        }
    }
    MenuModel {
        id: "control-center".into(),
        title: "Control Center".into(),
        items,
    }
}

fn notification_history_item(notification: &NotificationHistoryEntry) -> MenuItem {
    let label = if notification.summary.trim().is_empty() {
        format!("Notification {}", notification.id)
    } else {
        notification.summary.clone()
    };
    let mut children = vec![
        custom_action(
            &format!("notification.{}.redisplay", notification.id),
            "Show again",
            Some("Redisplay this history item"),
            "notification.redisplay",
            &notification.id.to_string(),
            true,
        ),
        custom_action(
            &format!("notification.{}.remove", notification.id),
            "Dismiss from history",
            Some("Remove this saved notification"),
            "notification.remove",
            &notification.id.to_string(),
            true,
        ),
    ];

    for (index, action) in notification.actions.iter().take(4).enumerate() {
        let payload = serde_json::to_string(&NotificationInvokePayload {
            id: notification.id,
            action: action.clone(),
        })
        .expect("notification action payload is serializable");
        children.push(custom_action(
            &format!("notification.{}.action.{index}", notification.id),
            if notification.default_action.as_deref() == Some(action.as_str()) {
                "Open"
            } else {
                action
            },
            Some("Invoke notification action"),
            "notification.invoke",
            &payload,
            true,
        ));
    }

    let mut item = MenuItem::submenu(format!("notification.{}", notification.id), label, children);
    let mut subtitle = Vec::new();
    if !notification.app.trim().is_empty() {
        subtitle.push(notification.app.clone());
    }
    if !notification.body.trim().is_empty() {
        subtitle.push(notification.body.clone());
    }
    item.subtitle = (!subtitle.is_empty()).then(|| subtitle.join(" · "));
    item
}

pub fn build_network_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let available = snapshot.network.available();
    let mut items = vec![
        section("network.summary", "Wi-Fi"),
        provider_status("network.state", "Connection", &snapshot.network),
        toggle_action(
            "network.toggle",
            "Wi-Fi radio",
            "network.wifi",
            available,
            None,
            available.then_some("Toggle radio through the network provider"),
        ),
        action_with_subtitle(
            "network.rescan",
            "Scan again",
            "network.rescan",
            available,
            (!available).then_some("Provider unavailable or stale"),
        ),
        section("network.scan", "Networks"),
    ];

    if snapshot.wifi_networks.is_empty() {
        items.push(status(
            "network.empty",
            "No scan results",
            "Fixture/provider did not report visible networks",
        ));
    } else {
        items.extend(
            snapshot
                .wifi_networks
                .iter()
                .take(24)
                .enumerate()
                .map(|(index, network)| {
                    let signal = network
                        .signal_percent
                        .map(|value| format!("{value}%"))
                        .unwrap_or_else(|| "signal unknown".into());
                    let security = if network.secured { "secured" } else { "open" };
                    let item_id = format!("network.ssid.{index}");
                    if network.connected {
                        status(
                            &item_id,
                            &network.ssid,
                            &format!("Connected · {signal} · {security}"),
                        )
                    } else {
                        custom_action(
                            &item_id,
                            &network.ssid,
                            Some(&format!("{signal} · {security}")),
                            "network.connect",
                            &network.ssid,
                            available,
                        )
                    }
                }),
        );
    }

    MenuModel {
        id: "network".into(),
        title: "Wi-Fi".into(),
        items,
    }
}

pub fn build_bluetooth_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let available = snapshot.bluetooth.available();
    let mut items = vec![
        section("bluetooth.summary", "Bluetooth"),
        provider_status("bluetooth.state", "Adapter", &snapshot.bluetooth),
        toggle_action(
            "bluetooth.toggle",
            "Bluetooth radio",
            "bluetooth.radio",
            available,
            snapshot
                .bluetooth
                .value
                .as_deref()
                .map(|value| value.trim_start().starts_with("On")),
            available.then_some("Toggle adapter power"),
        ),
        section("bluetooth.devices", "Devices"),
    ];

    if snapshot.bluetooth_devices.is_empty() {
        items.push(status(
            "bluetooth.empty",
            "No devices",
            "Live discovery is not connected; fixture list is empty",
        ));
    } else {
        items.extend(snapshot.bluetooth_devices.iter().take(24).map(|device| {
            let subtitle = match (device.connected, device.paired) {
                (true, _) => "Connected",
                (false, true) => "Paired · tap to connect",
                (false, false) => "Known · tap to pair/connect",
            };
            let kind = if device.connected {
                "bluetooth.disconnect"
            } else {
                "bluetooth.connect"
            };
            custom_action(
                &format!("bluetooth.device.{}", device.id),
                &device.label,
                Some(subtitle),
                kind,
                &device.id,
                available,
            )
        }));
    }

    MenuModel {
        id: "bluetooth".into(),
        title: "Bluetooth".into(),
        items,
    }
}

pub fn build_display_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let brightness_available = snapshot.brightness.available() && snapshot.brightness_writable;
    let focused_window = snapshot.windows.iter().find(|window| window.focused);
    let mut items = vec![
        section("display.brightness", "Brightness"),
        provider_status(
            "display.brightness.state",
            "Brightness",
            &snapshot.brightness,
        ),
        adjustable(
            "display.brightness.down",
            "Brightness −10%",
            "system.brightness",
            -10,
            brightness_available,
        ),
        adjustable(
            "display.brightness.up",
            "Brightness +10%",
            "system.brightness",
            10,
            brightness_available,
        ),
        section("display.window", "Active window"),
    ];

    if let Some(window) = focused_window {
        items.push(toggle_action(
            "display.fullscreen",
            "Fullscreen",
            &format!("window.fullscreen:{}", window.id),
            window.fullscreen_controllable,
            Some(window.fullscreen),
            Some(if !window.fullscreen_controllable {
                "Compositor exposes a read-only window list"
            } else if window.fullscreen {
                "Currently fullscreen"
            } else {
                "Currently windowed"
            }),
        ));
        items.push(status(
            "display.active",
            &window.title,
            window.app_id.as_deref().unwrap_or("active window"),
        ));
    } else {
        items.push(status(
            "display.fullscreen.unavailable",
            "Fullscreen",
            "No focused window in the current snapshot",
        ));
    }

    MenuModel {
        id: "display".into(),
        title: "Display".into(),
        items,
    }
}

pub fn build_audio_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let available = snapshot.audio.available();
    MenuModel {
        id: "audio".into(),
        title: "Speaker volume".into(),
        items: vec![
            section("audio.summary", "Speaker"),
            provider_status("audio.state", "Volume", &snapshot.audio),
            toggle_action(
                "audio.mute",
                "Mute",
                "audio.mute",
                available,
                snapshot
                    .audio
                    .value
                    .as_deref()
                    .map(|value| value.to_ascii_lowercase().contains("muted")),
                available.then_some("Toggle default speaker mute"),
            ),
            adjustable("audio.down", "Volume −5%", "audio.volume", -5, available),
            adjustable("audio.up", "Volume +5%", "audio.volume", 5, available),
        ],
    }
}

pub fn build_power_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let mut items = vec![
        section("power.quick.heading", "Quick status"),
        provider_status("power.battery", "Battery", &snapshot.battery),
        toggle_action(
            "power.toggle.always-on",
            "Always on",
            "display.always-on",
            true,
            Some(snapshot.display_always_on),
            Some(if snapshot.display_always_on {
                "Display stays on"
            } else {
                "10 minute idle timeout"
            }),
        ),
        toggle_action(
            "power.toggle.mute",
            "Mute",
            "audio.mute",
            snapshot.audio.available(),
            snapshot.audio.value.as_deref().map(|v| v.contains("muted")),
            Some("Toggle speaker mute"),
        ),
        toggle_action(
            "power.toggle.wifi",
            "Wi-Fi",
            "network.wifi",
            snapshot.network.available() && snapshot.wifi_radio_enabled.is_some(),
            snapshot.wifi_radio_enabled,
            Some("Toggle Wi-Fi radio"),
        ),
        toggle_action(
            "power.toggle.bluetooth",
            "Bluetooth",
            "bluetooth.radio",
            snapshot.bluetooth.available(),
            snapshot
                .bluetooth
                .value
                .as_deref()
                .map(|v| v.starts_with("On")),
            Some("Toggle Bluetooth radio"),
        ),
        section("power.brightness", "Brightness"),
    ];
    // Do not expose a zero-backlight target before SL101 black-screen recovery
    // is qualified; 10% is the lowest visible quick-sheet brightness setting.
    for level in [10, 25, 40, 60, 80, 100] {
        let mut item = MenuItem::action(
            format!("power.brightness.{level}"),
            format!("Brightness {level}%"),
            MenuAction::SetValue {
                id: "system.brightness".into(),
                value: level,
            },
        );
        if !snapshot.brightness.available() || !snapshot.brightness_writable {
            item.enabled = false;
            item.action = None;
        }
        items.push(item);
    }
    items.push(section("power.volume", "Volume"));
    for level in (0..=100).step_by(20) {
        let mut item = MenuItem::action(
            format!("power.volume.{level}"),
            format!("Volume {level}%"),
            MenuAction::SetValue {
                id: "audio.volume".into(),
                value: level,
            },
        );
        if !snapshot.audio.available() {
            item.enabled = false;
            item.action = None;
        }
        items.push(item);
    }
    items.extend([
        section("power.actions", "Power"),
        confirm_action("power.suspend", "Sleep…", "system.suspend"),
        confirm_action("power.restart", "Restart…", "system.restart"),
        confirm_action("power.poweroff", "Shut down…", "system.poweroff"),
        status(
            "power.hibernate",
            "Hibernate unavailable",
            "No qualified hibernation/resume image",
        ),
    ]);
    MenuModel {
        id: "power".into(),
        title: "Quick status".into(),
        items,
    }
}

pub fn build_tasks_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let mut items = vec![
        section("tasks.summary", "Tasks"),
        status(
            "tasks.source",
            "Read-only process snapshot",
            "Live /proc inspection · task rows never signal or kill processes",
        ),
    ];

    if snapshot.tasks.is_empty() {
        items.push(status(
            "tasks.empty",
            "No tasks",
            "Process/task provider is not connected",
        ));
    } else {
        items.extend(
            snapshot
                .tasks
                .iter()
                .take(32)
                .map(|task| task_detail_item(task, format!("tasks.item.{}", task.id))),
        );
    }

    MenuModel {
        id: "tasks".into(),
        title: "Tasks".into(),
        items,
    }
}

fn task_detail_item(task: &TaskEntry, item_id: String) -> MenuItem {
    let mut detail = vec![task.state.clone()];
    if let Some(cpu) = task.cpu_percent {
        detail.push(format!("CPU {cpu}%"));
    }
    if let Some(memory) = task.memory_mib {
        detail.push(format!("{memory} MiB"));
    }

    let identifier = task.id.strip_prefix("pid:").unwrap_or(&task.id);
    let mut children = vec![
        status(&format!("{item_id}.state"), "State", &task.state),
        status(
            &format!("{item_id}.pid"),
            if task.id.starts_with("pid:") {
                "Process ID"
            } else {
                "Task identifier"
            },
            identifier,
        ),
    ];
    if let Some(cpu) = task.cpu_percent {
        children.push(status(&format!("{item_id}.cpu"), "CPU", &format!("{cpu}%")));
    }
    if let Some(memory) = task.memory_mib {
        children.push(status(
            &format!("{item_id}.memory"),
            "Memory",
            &format!("{memory} MiB"),
        ));
    }

    let mut item = MenuItem::submenu(item_id, &task.label, children);
    item.subtitle = Some(detail.join(" · "));
    item
}

pub fn build_windows_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let has_windows = !snapshot.windows.is_empty();
    let has_controls = snapshot
        .windows
        .iter()
        .any(|window| window.focusable || window.fullscreen_controllable || window.closable);
    let source_status = if !has_windows {
        "No mapped compositor windows"
    } else if has_controls {
        "Compositor list and control available"
    } else {
        "Compositor list available · controls unavailable"
    };
    let mut items = vec![
        section("windows.summary", "Windows"),
        status("windows.source", "Window source", source_status),
    ];

    if let Some(window) = snapshot.windows.iter().find(|window| window.focused) {
        items.push(toggle_action(
            "windows.fullscreen",
            "Toggle fullscreen",
            &format!("window.fullscreen:{}", window.id),
            window.fullscreen_controllable,
            Some(window.fullscreen),
            Some(&window.title),
        ));
        items.push(confirm_custom_action(
            "windows.close",
            "Close active window…",
            Some(&window.title),
            "window.close",
            &window.id,
            window.closable,
        ));
    }

    items.push(section("windows.list", "Open windows"));
    if snapshot.windows.is_empty() {
        items.push(status(
            "windows.empty",
            "No windows",
            "Compositor reported no mapped toplevels or no supported protocol is available",
        ));
    } else {
        items.extend(snapshot.windows.iter().take(32).map(window_list_item));
    }

    MenuModel {
        id: "windows".into(),
        title: "Windows".into(),
        items,
    }
}

fn window_list_item(window: &WindowEntry) -> MenuItem {
    window_control_item(window, format!("windows.item.{}", window.id))
}

fn window_control_item(window: &WindowEntry, item_id: String) -> MenuItem {
    let mut detail = Vec::new();
    if window.focused {
        detail.push("Focused");
    }
    if window.fullscreen {
        detail.push("Fullscreen");
    }
    if let Some(app_id) = window.app_id.as_deref() {
        detail.push(app_id);
    }
    let subtitle = if detail.is_empty() {
        "Open".to_owned()
    } else {
        detail.join(" · ")
    };
    let has_actionable_control =
        (!window.focused && window.focusable) || window.fullscreen_controllable || window.closable;

    if !has_actionable_control {
        return status(
            &item_id,
            &window.title,
            &format!("{subtitle} · controls unavailable"),
        );
    }

    let focus_id = format!("{item_id}.focus");
    let fullscreen_id = format!("{item_id}.fullscreen");
    let close_id = format!("{item_id}.close");
    let mut children = Vec::with_capacity(3);

    if window.focused {
        children.push(status(&focus_id, "Focus", "Focused"));
    } else {
        children.push(custom_action(
            &focus_id,
            "Focus",
            Some("Activate this window"),
            "window.focus",
            &window.id,
            window.focusable,
        ));
    }

    children.push(toggle_action(
        &fullscreen_id,
        "Fullscreen",
        &format!("window.fullscreen:{}", window.id),
        window.fullscreen_controllable,
        Some(window.fullscreen),
        Some(if window.fullscreen {
            "Currently fullscreen"
        } else {
            "Currently windowed"
        }),
    ));
    children.push(confirm_custom_action(
        &close_id,
        "Close…",
        Some(&window.title),
        "window.close",
        &window.id,
        window.closable,
    ));

    let mut item = MenuItem::submenu(item_id, &window.title, children);
    item.subtitle = Some(subtitle);
    item
}

pub fn build_system_menu(snapshot: &FixtureSnapshot) -> MenuModel {
    let mut items = vec![
        section("system.summary", "Quick status"),
        provider_status("system.network", "Wi-Fi", &snapshot.network),
        provider_status("system.bluetooth", "Bluetooth", &snapshot.bluetooth),
        provider_status(
            "system.brightness.state",
            "Brightness",
            &snapshot.brightness,
        ),
        provider_status("system.audio", "Speaker volume", &snapshot.audio),
        section("system.menus", "Controls"),
        custom_action(
            "system.open.network",
            "Wi-Fi",
            Some("Networks and radio"),
            "menu.open",
            "wifi",
            true,
        ),
        custom_action(
            "system.open.bluetooth",
            "Bluetooth",
            Some("Adapter and devices"),
            "menu.open",
            "bluetooth",
            true,
        ),
        custom_action(
            "system.open.display",
            "Display",
            Some("Brightness and fullscreen"),
            "menu.open",
            "display",
            true,
        ),
        custom_action(
            "system.open.audio",
            "Speaker volume",
            Some("Volume and mute"),
            "menu.open",
            "audio",
            true,
        ),
    ];

    if !snapshot.tasks.is_empty() {
        items.push(custom_action(
            "system.open.tasks",
            "Tasks",
            Some("Running tasks"),
            "menu.open",
            "tasks",
            true,
        ));
    }
    if !snapshot.windows.is_empty() {
        items.push(custom_action(
            "system.open.windows",
            "Windows",
            Some("Open windows"),
            "menu.open",
            "windows",
            true,
        ));
    }

    items.extend(renderer_items(snapshot));
    items.extend([
        section("system.session", "Power"),
        confirm_action("system.suspend", "Suspend", "system.suspend"),
        confirm_action("system.restart", "Restart…", "system.restart"),
        confirm_action("system.poweroff", "Power off…", "system.poweroff"),
    ]);

    MenuModel {
        id: "system".into(),
        title: "System".into(),
        items,
    }
}

fn section(id: &str, label: &str) -> MenuItem {
    MenuItem::section(id, label)
}

fn status(id: &str, label: &str, subtitle: &str) -> MenuItem {
    MenuItem::status(id, label).with_subtitle(subtitle)
}

fn provider_status(id: &str, label: &str, value: &ProviderValue) -> MenuItem {
    status(id, label, &value.subtitle())
}

fn action_with_subtitle(
    id: &str,
    label: &str,
    action_id: &str,
    enabled: bool,
    subtitle: Option<&str>,
) -> MenuItem {
    let mut item = MenuItem::action(
        id,
        label,
        MenuAction::Activate {
            id: action_id.into(),
        },
    );
    item.subtitle = subtitle.map(str::to_owned);
    if !enabled {
        item.enabled = false;
        item.action = None;
    }
    item
}

fn toggle_action(
    id: &str,
    label: &str,
    action_id: &str,
    enabled: bool,
    checked: Option<bool>,
    subtitle: Option<&str>,
) -> MenuItem {
    MenuItem {
        id: id.into(),
        label: label.into(),
        subtitle: subtitle
            .map(str::to_owned)
            .or_else(|| (!enabled).then(|| "Provider unavailable or stale".into())),
        kind: MenuItemKind::Checkable,
        enabled,
        visible: true,
        action: enabled.then(|| MenuAction::Toggle {
            id: action_id.into(),
        }),
        children: Vec::new(),
        checked,
    }
}

fn custom_action(
    id: &str,
    label: &str,
    subtitle: Option<&str>,
    kind: &str,
    payload: &str,
    enabled: bool,
) -> MenuItem {
    let mut item = MenuItem::action(
        id,
        label,
        MenuAction::Custom {
            kind: kind.into(),
            payload: payload.into(),
        },
    );
    item.subtitle = subtitle
        .map(str::to_owned)
        .or_else(|| (!enabled).then(|| "Provider unavailable or stale".into()));
    if !enabled {
        item.enabled = false;
        item.action = None;
    }
    item
}

fn confirm_custom_action(
    id: &str,
    label: &str,
    subtitle: Option<&str>,
    kind: &str,
    payload: &str,
    enabled: bool,
) -> MenuItem {
    let body = subtitle.map(str::to_owned);
    let mut item = MenuItem::action(
        id,
        label,
        MenuAction::destructive(
            label,
            body,
            MenuAction::Custom {
                kind: kind.into(),
                payload: payload.into(),
            },
        ),
    );
    item.subtitle = subtitle
        .map(|value| format!("{value} · Requires confirmation"))
        .or_else(|| Some("Requires confirmation".into()));
    if !enabled {
        item.enabled = false;
        item.action = None;
    }
    item
}

fn adjustable(id: &str, label: &str, action_id: &str, delta: i32, enabled: bool) -> MenuItem {
    let mut item = MenuItem::action(
        id,
        label,
        MenuAction::Adjust {
            id: action_id.into(),
            delta,
        },
    );
    if !enabled {
        item.enabled = false;
        item.action = None;
        item.subtitle = Some("Provider unavailable or stale".into());
    }
    item
}

fn renderer_items(snapshot: &FixtureSnapshot) -> Vec<MenuItem> {
    let mut items = vec![status(
        "renderer.current",
        "Compositor renderer",
        snapshot.renderer.as_deref().unwrap_or("Unknown"),
    )];
    for (mode, label, current) in [
        ("pixman", "Pixman (software)", "Pixman"),
        ("grate", "Grate EGL (experimental)", "Grate"),
    ] {
        let mut item = MenuItem::action(format!("renderer.{mode}"), label, MenuAction::destructive(
            "Restart desktop?",
            Some("This closes application windows. Boot defaults stay unchanged. Grate has known pixel differences; failed startup returns to Pixman.".into()),
            MenuAction::Custom { kind: "renderer.switch".into(), payload: mode.into() },
        )).with_subtitle("Restarts the compositor and closes application windows");
        if !snapshot.renderer_switch_available || snapshot.renderer.as_deref() == Some(current) {
            item.enabled = false;
            item.action = None;
        }
        items.push(item);
    }
    items
}

fn confirm_action(id: &str, label: &str, action_id: &str) -> MenuItem {
    MenuItem::action(
        id,
        label,
        MenuAction::destructive(
            label,
            Some("Requires confirmation".into()),
            MenuAction::Activate {
                id: action_id.into(),
            },
        ),
    )
    .with_subtitle("Requires confirmation")
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ShellInput {
    Semantic(SemanticInput),
    SearchFocus(bool),
}

impl From<SemanticInput> for ShellInput {
    fn from(input: SemanticInput) -> Self {
        Self::Semantic(input)
    }
}

pub fn launcher_search_input() -> ShellInput {
    ShellInput::SearchFocus(true)
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ActionReport {
    Dispatched {
        item_id: String,
        action: MenuAction,
        confirmed: bool,
    },
    ConfirmationRequired {
        item_id: String,
        confirmation: Confirmation,
        action: MenuAction,
    },
    ConfirmationCancelled {
        item_id: String,
    },
    NavigationChanged {
        path: Vec<String>,
    },
    SearchChanged {
        query: String,
        focused: bool,
    },
    SurfaceClosed,
    Ignored {
        reason: String,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct HitRegion {
    pub region_id: String,
    pub item_id: String,
}

#[derive(Debug, Clone, PartialEq)]
pub enum PlatformKey {
    Up,
    Down,
    Left,
    Right,
    Enter,
    Escape,
    Backspace,
    Character(String),
}

#[derive(Debug, Clone, PartialEq)]
pub enum PlatformEvent {
    PointerButton {
        region: Option<HitRegion>,
        pressed: bool,
    },
    TouchDown {
        id: i32,
        region: Option<HitRegion>,
    },
    TouchUp {
        id: i32,
        region: Option<HitRegion>,
    },
    Key {
        key: PlatformKey,
        pressed: bool,
    },
    Close,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ShellState {
    pub menu: MenuModel,
    /// Canonical semantic navigation/search state from nuraloumi-core.
    pub state: MenuState,
    /// The active palette for the Appearance menu, independent of provider
    /// model updates. The caller still owns theme persistence and rendering.
    #[serde(default)]
    pub appearance_palette: ThemePalette,
    #[serde(default)]
    pub search_focused: bool,
    #[serde(default)]
    pub reduced_motion: bool,
    #[serde(default)]
    pub closed: bool,
    #[serde(default)]
    pub pending_confirmation: Option<String>,
    #[serde(default)]
    pub overview_mode: OverviewMode,
    #[serde(default)]
    pub control_center_tab: ControlCenterTab,
    #[serde(skip)]
    pointer_pressed_region: Option<HitRegion>,
    #[serde(skip)]
    touch_pressed_regions: BTreeMap<i32, HitRegion>,
}

impl ShellState {
    pub fn new(menu: MenuModel, reduced_motion: bool) -> Result<Self, String> {
        menu.validate().map_err(|error| error.to_string())?;
        let state = MenuState::new(&menu);
        let appearance_palette = selected_appearance_palette(&menu).unwrap_or_default();
        Ok(Self {
            menu,
            state,
            appearance_palette,
            search_focused: false,
            reduced_motion,
            closed: false,
            pending_confirmation: None,
            overview_mode: OverviewMode::All,
            control_center_tab: ControlCenterTab::Media,
            pointer_pressed_region: None,
            touch_pressed_regions: BTreeMap::new(),
        })
    }

    /// Show the pending renderer confirmation without changing the action model.
    pub fn renderer_presentation_menu(&self) -> MenuModel {
        let mut menu = self.menu.clone();
        if let Some(id) = self
            .pending_confirmation
            .as_deref()
            .filter(|id| id.starts_with("renderer."))
        {
            if let Some(index) = menu.items.iter().position(|item| item.id == id) {
                menu.items[index].label = "Confirm desktop restart?".into();
                menu.items[index].subtitle =
                    Some("Closes windows. Activate again; Esc cancels.".into());
                menu.items.insert(
                    index,
                    status(
                        "renderer.confirmation.warning",
                        "Grate is experimental; known pixel differences",
                        "Failed startup returns to Pixman. Boot unchanged.",
                    ),
                );
            }
        }
        menu
    }

    pub fn refresh_menu(&mut self, menu: MenuModel) -> Result<(), String> {
        menu.validate().map_err(|error| error.to_string())?;
        if let Some(palette) = selected_appearance_palette(&menu) {
            self.appearance_palette = palette;
        }
        self.menu = menu;
        self.state.normalize(&self.menu);
        // Never carry confirmation authorization across a provider/model refresh.
        self.pending_confirmation = None;
        Ok(())
    }

    pub fn refresh_family(
        &mut self,
        family: MenuFamily,
        snapshot: &FixtureSnapshot,
    ) -> Result<(), String> {
        let menu = match family {
            MenuFamily::Launcher => {
                build_launcher_menu_for_query(snapshot, self.overview_mode, &self.state.query)
            }
            MenuFamily::Appearance => build_appearance_menu(self.appearance_palette),
            MenuFamily::ControlCenter => {
                build_control_center_menu(snapshot, self.control_center_tab)
            }
            _ => build_family(family, snapshot),
        };
        self.refresh_menu(menu)
    }

    pub fn set_overview_mode(
        &mut self,
        mode: OverviewMode,
        snapshot: &FixtureSnapshot,
    ) -> Result<(), String> {
        if self.menu.id != "launcher" {
            return Err("overview mode is only valid for the launcher surface".into());
        }
        self.overview_mode = mode;
        let menu = build_launcher_menu_for_query(snapshot, mode, &self.state.query);
        self.refresh_menu(menu)
    }

    pub fn set_control_center_tab(
        &mut self,
        tab: ControlCenterTab,
        snapshot: &FixtureSnapshot,
    ) -> Result<(), String> {
        if self.menu.id != "control-center" {
            return Err("control-center tab is only valid for the Control Center surface".into());
        }
        self.control_center_tab = tab;
        self.refresh_menu(build_control_center_menu(snapshot, tab))
    }

    pub fn focus_search(&mut self, focused: bool) -> ActionReport {
        self.search_focused = focused;
        ActionReport::SearchChanged {
            query: self.state.query.clone(),
            focused,
        }
    }

    pub fn apply_input(&mut self, input: ShellInput) -> ActionReport {
        match input {
            ShellInput::Semantic(input) => self.apply_semantic(input),
            ShellInput::SearchFocus(focused) => self.focus_search(focused),
        }
    }

    pub fn apply_semantic(&mut self, input: SemanticInput) -> ActionReport {
        if matches!(&input, SemanticInput::Text(_) | SemanticInput::Backspace)
            && !self.search_focused
        {
            return ActionReport::Ignored {
                reason: "search input is not focused".into(),
            };
        }

        // Treat launcher tab cells as a single horizontal control group.
        // Down/Up still navigate into and out of the content list.
        if self.menu.id == "launcher"
            && matches!(&input, SemanticInput::Left | SemanticInput::Right)
            && self
                .state
                .selected_id
                .as_deref()
                .is_some_and(|id| id.starts_with("overview.mode."))
        {
            let tabs: Vec<_> = self
                .menu
                .items
                .iter()
                .filter(|item| item.id.starts_with("overview.mode.") && item.is_actionable())
                .map(|item| item.id.as_str())
                .collect();
            if let Some(index) = tabs
                .iter()
                .position(|id| Some(*id) == self.state.selected_id.as_deref())
            {
                let offset = if matches!(&input, SemanticInput::Left) {
                    tabs.len().saturating_sub(1)
                } else {
                    1
                };
                if !tabs.is_empty() {
                    self.state.selected_id = Some(tabs[(index + offset) % tabs.len()].to_owned());
                    self.pending_confirmation = None;
                    return ActionReport::NavigationChanged {
                        path: self.state.path.clone(),
                    };
                }
            }
        }

        if matches!(&input, SemanticInput::Back | SemanticInput::Escape) {
            if self.search_focused {
                self.state.query.clear();
                self.state.normalize(&self.menu);
                return self.focus_search(false);
            }
            if let Some(item_id) = self.pending_confirmation.take() {
                return ActionReport::ConfirmationCancelled { item_id };
            }
        }

        let previous_selection = self.state.selected_id.clone();
        let outcome = self.state.handle(&self.menu, input);
        if self.state.selected_id != previous_selection {
            self.pending_confirmation = None;
        }
        self.report_navigation_outcome(outcome)
    }

    fn report_navigation_outcome(&mut self, outcome: NavigationOutcome) -> ActionReport {
        match outcome {
            NavigationOutcome::Noop => ActionReport::Ignored {
                reason: "semantic input produced no action".into(),
            },
            NavigationOutcome::SelectionChanged { .. }
            | NavigationOutcome::SubmenuEntered { .. }
            | NavigationOutcome::SubmenuExited { .. } => ActionReport::NavigationChanged {
                path: self.state.path.clone(),
            },
            NavigationOutcome::QueryChanged { query, .. } => ActionReport::SearchChanged {
                query,
                focused: self.search_focused,
            },
            NavigationOutcome::ActionRequested { item_id, action } => {
                if action == MenuAction::Close {
                    self.closed = true;
                    ActionReport::SurfaceClosed
                } else {
                    ActionReport::Dispatched {
                        item_id,
                        action,
                        confirmed: false,
                    }
                }
            }
            NavigationOutcome::ConfirmationRequested {
                item_id,
                confirmation,
                action,
            } => {
                if self.pending_confirmation.as_deref() == Some(item_id.as_str()) {
                    self.pending_confirmation = None;
                    ActionReport::Dispatched {
                        item_id,
                        action,
                        confirmed: true,
                    }
                } else {
                    self.pending_confirmation = Some(item_id.clone());
                    ActionReport::ConfirmationRequired {
                        item_id,
                        confirmation,
                        action,
                    }
                }
            }
            NavigationOutcome::CloseRequested => {
                self.closed = true;
                ActionReport::SurfaceClosed
            }
        }
    }

    pub fn handle_platform_event(&mut self, event: PlatformEvent) -> Option<ActionReport> {
        match event {
            PlatformEvent::PointerButton { region, pressed } => {
                if pressed {
                    self.pointer_pressed_region = region;
                    None
                } else {
                    let pressed_region = self.pointer_pressed_region.take();
                    match (pressed_region, region) {
                        (Some(pressed), Some(released))
                            if pressed.region_id == released.region_id
                                && pressed.item_id == released.item_id =>
                        {
                            Some(self.activate_item(&released.item_id))
                        }
                        _ => Some(ActionReport::Ignored {
                            reason: "pointer release did not match pressed hit region".into(),
                        }),
                    }
                }
            }
            PlatformEvent::TouchDown { id, region } => {
                self.touch_pressed_regions.remove(&id);
                if let Some(region) = region {
                    self.touch_pressed_regions.insert(id, region);
                }
                None
            }
            PlatformEvent::TouchUp { id, region } => {
                let pressed = self.touch_pressed_regions.remove(&id);
                match (pressed, region) {
                    (Some(pressed), Some(released))
                        if pressed.region_id == released.region_id
                            && pressed.item_id == released.item_id =>
                    {
                        Some(self.activate_item(&released.item_id))
                    }
                    _ => Some(ActionReport::Ignored {
                        reason: "touch release did not match pressed hit region".into(),
                    }),
                }
            }
            PlatformEvent::Key { key, pressed } => {
                if !pressed {
                    return None;
                }
                Some(self.apply_semantic(match key {
                    PlatformKey::Up => SemanticInput::Up,
                    PlatformKey::Down => SemanticInput::Down,
                    PlatformKey::Left => SemanticInput::Left,
                    PlatformKey::Right => SemanticInput::Right,
                    PlatformKey::Enter => SemanticInput::Activate,
                    PlatformKey::Escape => SemanticInput::Back,
                    PlatformKey::Backspace => SemanticInput::Backspace,
                    PlatformKey::Character(text) => SemanticInput::Text(text),
                }))
            }
            PlatformEvent::Close => {
                self.closed = true;
                Some(ActionReport::SurfaceClosed)
            }
        }
    }

    pub fn hit_regions(&self) -> Vec<HitRegion> {
        self.state
            .visible_items(&self.menu)
            .into_iter()
            .filter(|item| item.is_actionable())
            .map(|item| HitRegion {
                region_id: format!("row:{}", item.id),
                item_id: item.id.clone(),
            })
            .collect()
    }

    fn activate_item(&mut self, item_id: &str) -> ActionReport {
        if self.menu.id == "launcher"
            && !self.state.query.trim().is_empty()
            && item_id.starts_with("overview.mode.")
        {
            // Search filters ordinary actionable rows in the semantic core.
            // Tabs are persistent navigation chrome, so dispatch only the
            // exact prevalidated, enabled mode action from the current model.
            if let Some(item) = self.menu.items.iter().find(|item| item.id == item_id) {
                if item.is_actionable() {
                    if let Some(action @ MenuAction::Custom { kind, .. }) = item.action.as_ref() {
                        if kind == "overview.mode" {
                            self.pending_confirmation = None;
                            return ActionReport::Dispatched {
                                item_id: item_id.to_owned(),
                                action: action.clone(),
                                confirmed: false,
                            };
                        }
                    }
                }
            }
        }
        let actionable = self
            .state
            .visible_items(&self.menu)
            .into_iter()
            .any(|item| item.id == item_id && item.is_actionable());
        if !actionable {
            return ActionReport::Ignored {
                reason: format!("hit target {item_id} is not actionable"),
            };
        }
        if self.state.selected_id.as_deref() != Some(item_id) {
            self.pending_confirmation = None;
        }
        self.state.selected_id = Some(item_id.to_owned());
        self.apply_semantic(SemanticInput::Activate)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PanelAffordance {
    pub id: String,
    pub label: String,
    pub value: Option<String>,
    pub state: ValueState,
}

pub fn panel_affordances(snapshot: &FixtureSnapshot) -> Vec<PanelAffordance> {
    vec![
        PanelAffordance {
            id: "apps".into(),
            label: "Apps".into(),
            value: None,
            state: ValueState::Ready,
        },
        PanelAffordance {
            id: "network".into(),
            label: "Network".into(),
            value: snapshot.network.value.clone(),
            state: snapshot.network.state,
        },
        PanelAffordance {
            id: "audio".into(),
            label: "Audio".into(),
            value: snapshot.audio.value.clone(),
            state: snapshot.audio.state,
        },
        PanelAffordance {
            id: "battery".into(),
            label: "Battery".into(),
            value: snapshot.battery.value.clone(),
            state: snapshot.battery.state,
        },
        PanelAffordance {
            id: "renderer".into(),
            label: snapshot
                .renderer
                .clone()
                .unwrap_or_else(|| "Unknown".into()),
            value: None,
            state: if snapshot
                .renderer
                .as_deref()
                .is_some_and(|value| value != "Unknown")
            {
                ValueState::Ready
            } else {
                ValueState::Unavailable
            },
        },
        PanelAffordance {
            id: "clock".into(),
            label: "Clock".into(),
            value: snapshot.clock.value.clone(),
            state: snapshot.clock.state,
        },
        PanelAffordance {
            id: "power".into(),
            label: "⏻".into(),
            value: None,
            state: ValueState::Ready,
        },
    ]
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct PanelController {
    pub active_menu: Option<MenuFamily>,
    pub keyboard_focus: bool,
}

impl PanelController {
    pub fn open_menu(&mut self, family: MenuFamily, intentionally_interactive: bool) {
        self.active_menu = Some(family);
        self.keyboard_focus = intentionally_interactive;
    }

    pub fn close_menu(&mut self) {
        self.active_menu = None;
        self.keyboard_focus = false;
    }
}

pub fn parse_family(value: &str) -> Result<MenuFamily, String> {
    match value {
        "launcher" | "apps" | "overview" | "super-menu" => Ok(MenuFamily::Launcher),
        "appearance" | "themes" | "theme" => Ok(MenuFamily::Appearance),
        "control-center" | "control-center-menu" | "quick-settings" => {
            Ok(MenuFamily::ControlCenter)
        }
        "network" | "net" | "wifi" | "wi-fi" => Ok(MenuFamily::Network),
        "bluetooth" | "bt" => Ok(MenuFamily::Bluetooth),
        "display" | "brightness" | "fullscreen" | "full-screen" => Ok(MenuFamily::Display),
        "audio" | "speaker" | "sound" | "volume" => Ok(MenuFamily::Audio),
        "power" | "session" => Ok(MenuFamily::Power),
        "tasks" | "task" | "task-viewer" => Ok(MenuFamily::Tasks),
        "windows" | "window" | "window-list" => Ok(MenuFamily::Windows),
        "system" | "battery" | "clock" | "controls" => Ok(MenuFamily::System),
        other => Err(format!(
            "unknown menu family {other:?}; expected launcher, control-center, wifi, bluetooth, display, audio, power, tasks, windows, or system"
        )),
    }
}

/// Human-readable live integration status for diagnostics.
pub fn live_backend_status() -> &'static str {
    "native Wayland/Cairo wl_shm menu adapter available via nuraloumi-menu --live"
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stand_alone_overlay_rotation_round_trip_is_bounded() {
        // Logical sizes supplied by both quarter-turn transforms, followed by
        // a return to the original mode. Fixed-width surfaces must not exceed
        // the new output while the tall viewer/browser can use extra height.
        for (size, browser, viewer) in [
            ((1280, 800), (820, 312), (800, 600)),
            ((800, 1280), (784, 480), (776, 960)),
            ((800, 1280), (784, 480), (776, 960)),
            ((1280, 800), (820, 312), (800, 600)),
        ] {
            assert_eq!(
                responsive_overlay_size(Some(size), 820, 312, 480, 16, 112),
                browser
            );
            assert_eq!(
                responsive_overlay_size(Some(size), 800, 600, 960, 24, 112),
                viewer
            );
            assert!(browser.0 <= size.0 && browser.1 + 112 <= size.1);
            assert!(viewer.0 <= size.0 && viewer.1 + 112 <= size.1);
        }
        assert_eq!(
            responsive_overlay_size(None, 820, 312, 480, 16, 112),
            (820, 312)
        );
    }

    #[test]
    fn launcher_overview_hides_technical_subtitles_and_empty_window_noise() {
        let mut snapshot = FixtureSnapshot::default();
        snapshot.windows.clear();
        snapshot.applications = vec![
            ApplicationEntry {
                id: "sl101-firefox-debian.desktop".into(),
                label: "Firefox".into(),
                generic_name: Some("Web Browser".into()),
                keywords: vec!["Internet".into(), "WWW".into(), "Browser".into()],
                launchable: true,
                pinned: true,
            },
            ApplicationEntry {
                id: "untranslated-utility.desktop".into(),
                label: "Utility".into(),
                generic_name: None,
                keywords: vec![],
                launchable: true,
                pinned: false,
            },
        ];
        let overview = build_launcher_menu_for(&snapshot, OverviewMode::All);
        assert!(!overview.items.iter().any(|item| {
            item.id == "launcher.search"
                || item.id == "launcher.windows"
                || item.id == "launcher.windows.empty"
        }));
        let browser = overview
            .items
            .iter()
            .find(|item| item.id == "overview.app.sl101-firefox-debian.desktop")
            .unwrap();
        assert_eq!(browser.label, "Firefox");
        assert_eq!(browser.subtitle.as_deref(), Some("Web Browser"));
        let utility = overview
            .items
            .iter()
            .find(|item| item.id == "overview.app.untranslated-utility.desktop")
            .unwrap();
        assert!(utility.subtitle.is_none());

        // Keywords remain searchable even though normal browse rows do not
        // expose those arbitrary desktop-entry tags.
        let searched = build_launcher_menu_for_query(&snapshot, OverviewMode::All, "www");
        let state = MenuState {
            query: "www".into(),
            ..MenuState::default()
        };
        assert!(state
            .visible_items(&searched)
            .iter()
            .any(|item| { item.id == "overview.app.sl101-firefox-debian.desktop" }));

        let windows = build_launcher_menu_for(&snapshot, OverviewMode::Windows);
        assert!(windows.items.iter().any(|item| {
            item.id == "launcher.windows.empty" && item.label == "No windows detected"
        }));
    }

    #[test]
    fn mock_rotated_output_sizes_and_renders_portrait_menu() {
        use nuraloumi_render_cairo::{CairoRenderer, RenderOptions, Viewport};
        use nuraloumi_wayland::{OutputId, OutputInfo, OutputTransform};
        let mut output = OutputInfo {
            id: OutputId(1),
            name: None,
            description: None,
            physical_width_mm: 0,
            physical_height_mm: 0,
            mode_width: 1280,
            mode_height: 800,
            refresh_mhz: 60000,
            scale: 1,
            transform: OutputTransform::Normal,
        };
        let config = ShellConfig::default();
        let renderer = CairoRenderer::default();
        let menu = build_family(MenuFamily::Launcher, &FixtureSnapshot::default());
        let state = MenuState::default();
        for transform in [
            OutputTransform::Normal,
            OutputTransform::Rotate90,
            OutputTransform::Rotate270,
            OutputTransform::Rotate180,
        ] {
            output.transform = transform;
            let (width, height) = menu_surface_size(Some(&output), &config, true, 0, 720);
            let portrait = output.is_portrait();
            assert_eq!(
                (width, height),
                if portrait { (784, 1216) } else { (1264, 720) }
            );
            let (compact_width, compact_height) =
                menu_surface_size(Some(&output), &config, false, 0, 720);
            assert_eq!((compact_width, compact_height), (448, height));
            let viewport = Viewport::new(f64::from(width), f64::from(height), 1.0)
                .with_portrait_output(portrait);
            let (scene, buffer) = render_menu_follow_selection(
                &renderer,
                &menu,
                &state,
                viewport,
                &nuraloumi_core::DARK_THEME,
                RenderOptions::default(),
                None,
            )
            .unwrap();
            assert_eq!(
                (buffer.info().width, buffer.info().height),
                (width as i32, height as i32)
            );
            assert!(scene.hits.iter().any(|hit| hit.actionable && hit.enabled));
            if portrait {
                assert!(scene
                    .hits
                    .iter()
                    .filter(|hit| hit.actionable && hit.enabled)
                    .all(|hit| hit.rect.width >= 48.0
                        && hit.rect.height >= 48.0
                        && hit.rect.right() <= f64::from(width)
                        && hit.rect.bottom() <= f64::from(height)));
            }
        }
        output.scale = 2;
        output.transform = OutputTransform::Rotate90;
        assert_eq!(
            menu_surface_size(Some(&output), &config, true, 0, 720),
            (384, 576)
        );
        assert_eq!(menu_surface_size(None, &config, true, 0, 720), (448, 640));
    }

    #[test]
    fn default_render_path_paints_glyphs_and_custom_resolver_overrides() {
        use nuraloumi_render_cairo::{CairoRenderer, PaintNode, RenderOptions, Viewport};

        // The full quick-status model places power actions below the tiles
        // and sliders. Isolate the glyph contract from viewport scrolling.
        let mut menu = build_family(MenuFamily::Power, &FixtureSnapshot::default());
        menu.items.retain(|item| item.id == "power.suspend");
        let state = MenuState::default();
        let renderer = CairoRenderer::default();
        let viewport = Viewport::new(480.0, 480.0, 1.0);
        let tokens = &nuraloumi_core::DARK_THEME;
        let options = RenderOptions::default();
        let (scene, _) =
            render_menu_follow_selection(&renderer, &menu, &state, viewport, tokens, options, None)
                .expect("render with default glyphs");
        assert!(scene.paint.iter().any(|node| matches!(
            node, PaintNode::Text { text, .. } if text == "󰤄"
        )));

        let custom = |_id: &str| Some('★');
        let (custom_scene, _) = render_menu_with_glyphs(
            &renderer,
            &menu,
            &state,
            viewport,
            tokens,
            options,
            None,
            Some(&custom),
        )
        .expect("render with custom glyphs");
        assert!(custom_scene.paint.iter().any(|node| matches!(
            node, PaintNode::Text { text, .. } if text == "★"
        )));
    }

    #[test]
    fn pending_renderer_confirmation_is_visible_and_cancelable() {
        let snapshot = FixtureSnapshot {
            renderer: Some("Pixman".into()),
            renderer_switch_available: true,
            ..FixtureSnapshot::default()
        };
        let mut shell = shell_with(build_system_menu(&snapshot));
        shell.state.selected_id = Some("renderer.grate".into());
        assert!(matches!(
            shell.apply_semantic(SemanticInput::Activate),
            ActionReport::ConfirmationRequired { .. }
        ));
        let presentation = shell.renderer_presentation_menu();
        let row = presentation
            .items
            .iter()
            .find(|item| item.id == "renderer.grate")
            .unwrap();
        assert_eq!(row.label, "Confirm desktop restart?");
        assert!(row.subtitle.as_deref().unwrap().contains("Closes windows"));
        assert!(presentation
            .items
            .iter()
            .any(|item| item.id == "renderer.confirmation.warning"));
        shell.apply_semantic(SemanticInput::Back);
        assert!(shell.pending_confirmation.is_none());
        assert!(!shell
            .renderer_presentation_menu()
            .items
            .iter()
            .any(|item| item.id == "renderer.confirmation.warning"));
    }

    #[test]
    fn renderer_switch_is_confirmed_and_requires_capability() {
        let mut snapshot = FixtureSnapshot::default();
        assert!(renderer_items(&snapshot)
            .iter()
            .skip(1)
            .all(|item| !item.enabled && item.action.is_none()));
        snapshot.renderer = Some("Pixman".into());
        snapshot.renderer_switch_available = true;
        let items = renderer_items(&snapshot);
        assert!(!items[1].enabled);
        assert!(
            matches!(&items[2].action, Some(MenuAction::Confirm { confirmation, .. }) if confirmation.body.as_deref().is_some_and(|message| message.contains("closes application windows")))
        );
        let affordances = panel_affordances(&snapshot);
        let clock = affordances
            .iter()
            .position(|item| item.id == "clock")
            .unwrap();
        assert_eq!(affordances[clock - 1].id, "renderer");
        assert_eq!(affordances[clock - 1].label, "Pixman");
    }

    #[test]
    fn unknown_renderer_is_unavailable_in_panel_and_system_controls() {
        let snapshot = FixtureSnapshot {
            renderer: Some("Unknown".into()),
            ..FixtureSnapshot::default()
        };
        let renderer = panel_affordances(&snapshot)
            .into_iter()
            .find(|item| item.id == "renderer")
            .unwrap();
        assert_eq!(renderer.label, "Unknown");
        assert_eq!(renderer.state, ValueState::Unavailable);
        let row = renderer_items(&snapshot)
            .into_iter()
            .find(|item| item.id == "renderer.current")
            .unwrap();
        assert_eq!(row.subtitle.as_deref(), Some("Unknown"));
        let json = serde_json::to_value(&snapshot).expect("fixture status JSON");
        assert_eq!(json["renderer"], "Unknown");
        let restored: FixtureSnapshot = serde_json::from_value(json).unwrap();
        assert_eq!(restored.renderer.as_deref(), Some("Unknown"));
    }

    fn shell_with(menu: MenuModel) -> ShellState {
        ShellState::new(menu, false).expect("valid test menu")
    }

    fn test_temp_dir(label: &str) -> PathBuf {
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("clock after unix epoch")
            .as_nanos();
        std::env::temp_dir().join(format!("nuraloumi-{label}-{}-{nonce}", std::process::id()))
    }

    fn test_window(id: &str, app_id: &str, focused: bool) -> WindowEntry {
        WindowEntry {
            id: id.into(),
            title: app_id.into(),
            app_id: Some(app_id.into()),
            focused,
            fullscreen: false,
            focusable: true,
            fullscreen_controllable: true,
            closable: true,
        }
    }

    #[test]
    fn scene_transition_is_finite_and_reduced_motion_settles_immediately() {
        let start = scene_enter_transition(0, false);
        assert!(!start.complete);
        assert_eq!(start.transition.opacity, 0.0);
        assert!(start.transition.translate_y > 0.0);

        let end = scene_enter_transition(nuraloumi_core::MotionClass::Fast.duration_ms(), false);
        assert!(end.complete);
        assert_eq!(end.transition.opacity, 1.0);
        assert_eq!(end.transition.translate_y, 0.0);

        let reduced = scene_enter_transition(0, true);
        assert!(reduced.complete);
        assert_eq!(reduced.transition.opacity, 1.0);
        assert_eq!(reduced.transition.translate_y, 0.0);
    }

    #[test]
    fn config_defaults_match_sl101_class() {
        let config = ShellConfig::default();
        assert_eq!(config.panel_height, 48);
        assert_eq!(config.menu_width, 448);
        assert_eq!(config.row_height, 48);
        assert_eq!(config.panel_edge, PanelEdge::Top);
        assert_eq!(config.launcher, LauncherPreferences::default());
        assert_eq!(config.menu_dismissal, MenuDismissalConfig::default());
        assert!(config.menu_dismissal.outside_press);
        assert!(config.menu_dismissal.after_one_shot_action);
        config.validate().expect("defaults valid");
    }

    #[test]
    fn dismissal_config_deserializes_and_backdrop_margins_follow_panel_edge() {
        let config: ShellConfig = toml::from_str(
            r#"
panel_edge = "right"

[menu_dismissal]
outside_press = false
after_one_shot_action = true
"#,
        )
        .expect("dismissal config parses");
        assert!(!config.menu_dismissal.outside_press);
        assert!(config.menu_dismissal.after_one_shot_action);
        assert_eq!(dismiss_backdrop_margins(PanelEdge::Top, 40), (40, 0, 0, 0));
        assert_eq!(
            dismiss_backdrop_margins(PanelEdge::Right, 40),
            (0, 40, 0, 0)
        );
        assert_eq!(
            dismiss_backdrop_margins(PanelEdge::Bottom, 40),
            (0, 0, 40, 0)
        );
        assert_eq!(dismiss_backdrop_margins(PanelEdge::Left, 40), (0, 0, 0, 40));
    }

    #[test]
    fn dismiss_backdrop_is_suppressed_only_for_the_unqualified_grate_path() {
        let policy = MenuDismissalConfig::default();
        assert!(dismiss_backdrop_enabled_for_renderer(
            policy,
            Some("pixman"),
            None
        ));
        assert!(dismiss_backdrop_enabled_for_renderer(
            policy,
            Some("gles2"),
            Some("swrast")
        ));
        assert!(dismiss_backdrop_enabled_for_renderer(
            policy,
            None,
            Some("grate")
        ));
        assert!(!dismiss_backdrop_enabled_for_renderer(
            policy,
            Some("gles2"),
            Some("grate")
        ));

        let opted_in = MenuDismissalConfig {
            grate_backdrop: true,
            ..policy
        };
        assert!(dismiss_backdrop_enabled_for_renderer(
            opted_in,
            Some("gles2"),
            Some("grate")
        ));
        let disabled = MenuDismissalConfig {
            outside_press: false,
            ..opted_in
        };
        assert!(!dismiss_backdrop_enabled_for_renderer(
            disabled,
            Some("pixman"),
            None
        ));
    }

    #[test]
    fn dismissal_policy_distinguishes_blank_presses_and_one_shot_actions() {
        let policy = MenuDismissalConfig::default();
        assert!(!blank_press_requests_dismiss(policy, true, false));
        let legacy = MenuDismissalConfig {
            inside_blank_press: true,
            ..policy
        };
        assert!(blank_press_requests_dismiss(legacy, true, false));
        assert!(!blank_press_requests_dismiss(legacy, false, false));
        assert!(!blank_press_requests_dismiss(legacy, true, true));
        assert!(!blank_press_requests_dismiss(policy, true, true));
        assert!(!blank_press_requests_dismiss(policy, false, false));

        for kind in ["app.launch", "window.focus", "desktop.switch"] {
            assert!(successful_action_requests_dismiss(
                policy,
                &MenuAction::Custom {
                    kind: kind.into(),
                    payload: "example".into(),
                }
            ));
        }
        for action in [
            MenuAction::Adjust {
                id: "display.brightness".into(),
                delta: 5,
            },
            MenuAction::Toggle {
                id: "audio.mute".into(),
            },
            MenuAction::Custom {
                kind: "menu.open".into(),
                payload: "audio".into(),
            },
            MenuAction::Custom {
                kind: "overview.mode".into(),
                payload: "apps".into(),
            },
            MenuAction::Custom {
                kind: "control.tab".into(),
                payload: "display".into(),
            },
        ] {
            assert!(!successful_action_requests_dismiss(policy, &action));
        }

        let disabled = MenuDismissalConfig {
            outside_press: false,
            after_one_shot_action: false,
            ..policy
        };
        assert!(!blank_press_requests_dismiss(disabled, true, false));
        assert!(!successful_action_requests_dismiss(
            disabled,
            &MenuAction::Custom {
                kind: "app.launch".into(),
                payload: "firefox.desktop".into(),
            }
        ));
    }

    #[test]
    fn config_discovery_is_optional_and_explicit_path_wins() {
        let root = test_temp_dir("config-discovery");
        let xdg = root.join("xdg");
        let nura = xdg.join("nuraloumi");
        fs::create_dir_all(&nura).unwrap();
        fs::write(nura.join("config.toml"), "menu_width = 400\n").unwrap();
        assert_eq!(
            load_config_from_sources(None, Some(&xdg), None)
                .unwrap()
                .menu_width,
            400
        );
        let explicit = root.join("explicit.toml");
        fs::write(&explicit, "menu_width = 512\n").unwrap();
        assert_eq!(
            load_config_from_sources(Some(&explicit), Some(&xdg), None)
                .unwrap()
                .menu_width,
            512
        );
        assert_eq!(
            load_config_from_sources(None, Some(&root.join("missing")), None).unwrap(),
            ShellConfig::default()
        );
        let _ = fs::remove_dir_all(root);
    }

    #[test]
    fn launcher_preferences_only_modify_discovered_entries() {
        let mut applications = vec![
            ApplicationEntry {
                id: "a.desktop".into(),
                label: "A".into(),
                generic_name: None,
                keywords: vec![],
                launchable: true,
                pinned: false,
            },
            ApplicationEntry {
                id: "b.desktop".into(),
                label: "B".into(),
                generic_name: None,
                keywords: vec![],
                launchable: true,
                pinned: false,
            },
            ApplicationEntry {
                id: "c.desktop".into(),
                label: "C".into(),
                generic_name: None,
                keywords: vec![],
                launchable: true,
                pinned: false,
            },
        ];
        let mut preferences = LauncherPreferences {
            pinned: vec!["c.desktop".into(), "unknown.desktop".into()],
            hidden: vec!["b.desktop".into()],
            ..LauncherPreferences::default()
        };
        preferences
            .labels
            .insert("c.desktop".into(), "Pinned C".into());
        apply_launcher_preferences(&mut applications, &preferences);
        assert_eq!(
            applications
                .iter()
                .map(|app| app.id.as_str())
                .collect::<Vec<_>>(),
            vec!["c.desktop", "a.desktop"]
        );
        assert_eq!(applications[0].label, "Pinned C");
        assert!(applications[0].pinned);
        assert!(!applications[1].pinned);
        assert!(applications.iter().all(|app| app.launchable));
    }

    #[test]
    fn launcher_renders_pinned_apps_once_in_a_favorites_section() {
        let mut snapshot = FixtureSnapshot::default();
        let preferences = LauncherPreferences {
            pinned: vec!["firefox.desktop".into(), "foot.desktop".into()],
            ..LauncherPreferences::default()
        };
        apply_launcher_preferences(&mut snapshot.applications, &preferences);

        let menu = build_launcher_menu_for(&snapshot, OverviewMode::Apps);
        let section_labels = menu
            .items
            .iter()
            .filter(|item| item.kind == MenuItemKind::Section)
            .map(|item| item.label.as_str())
            .collect::<Vec<_>>();
        assert!(section_labels
            .windows(2)
            .any(|labels| labels == ["Favorites", "Applications"]));

        let firefox_id = "overview.app.firefox.desktop";
        let foot_id = "overview.app.foot.desktop";
        assert_eq!(
            menu.items
                .iter()
                .filter(|item| item.id == firefox_id)
                .count(),
            1
        );
        assert_eq!(
            menu.items.iter().filter(|item| item.id == foot_id).count(),
            1
        );

        let favorite_section = menu
            .items
            .iter()
            .position(|item| item.id == "launcher.favorites")
            .unwrap();
        let application_section = menu
            .items
            .iter()
            .position(|item| item.id == "launcher.apps")
            .unwrap();
        let firefox = menu
            .items
            .iter()
            .position(|item| item.id == firefox_id)
            .unwrap();
        let foot = menu
            .items
            .iter()
            .position(|item| item.id == foot_id)
            .unwrap();
        assert!(favorite_section < firefox);
        assert!(firefox < foot);
        assert!(foot < application_section);
    }

    #[test]
    fn app_activation_reuses_only_one_exact_toplevel() {
        let preferences = LauncherPreferences::default();
        let one = vec![test_window("tl:0000000000000001", "foot", false)];
        assert_eq!(
            resolve_app_activation("foot.desktop", &one, &preferences),
            AppActivation::FocusWindow("tl:0000000000000001".into())
        );
        assert_eq!(
            resolve_app_activation(
                "foot.desktop",
                &[test_window("tl:0000000000000001", "foot", true)],
                &preferences
            ),
            AppActivation::AlreadyFocused
        );
        let ambiguous = vec![
            test_window("tl:0000000000000001", "foot", false),
            test_window("tl:0000000000000002", "foot", false),
        ];
        assert_eq!(
            resolve_app_activation("foot.desktop", &ambiguous, &preferences),
            AppActivation::Launch
        );
        assert_eq!(
            resolve_app_activation("firefox.desktop", &one, &preferences),
            AppActivation::Launch
        );
    }

    #[test]
    fn configured_app_id_alias_remains_exact() {
        let mut preferences = LauncherPreferences::default();
        preferences.app_id_aliases.insert(
            "sl101-firefox-debian.desktop".into(),
            vec!["firefox-esr".into()],
        );
        assert_eq!(
            resolve_app_activation(
                "sl101-firefox-debian.desktop",
                &[test_window("tl:0000000000000007", "firefox-esr", false)],
                &preferences
            ),
            AppActivation::FocusWindow("tl:0000000000000007".into())
        );
    }

    #[test]
    fn horizontal_arrows_move_launcher_tab_focus_without_dispatching() {
        let mut shell = shell_with(build_launcher_menu());
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.mode.apps")
        );
        assert!(matches!(
            shell.apply_semantic(SemanticInput::Right),
            ActionReport::NavigationChanged { .. }
        ));
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.mode.windows")
        );
        shell.apply_semantic(SemanticInput::Left);
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.mode.apps")
        );
    }

    #[test]
    fn launcher_search_keeps_tabs_visible_and_touch_activatable() {
        let snapshot = FixtureSnapshot::default();
        let mut shell = shell_with(build_launcher_menu_for(&snapshot, OverviewMode::All));
        shell.state.query = "terminal".into();
        shell
            .refresh_family(MenuFamily::Launcher, &snapshot)
            .unwrap();
        let renderer = nuraloumi_render_cairo::CairoRenderer::default();
        let (scene, _) = render_menu_follow_selection(
            &renderer,
            &shell.menu,
            &shell.state,
            nuraloumi_render_cairo::Viewport::new(448.0, 700.0, 1.0),
            &nuraloumi_core::DARK_THEME,
            nuraloumi_render_cairo::RenderOptions::default(),
            None,
        )
        .unwrap();
        let tabs = scene
            .hits
            .iter()
            .filter(|hit| hit.item_id.starts_with("overview.mode."))
            .collect::<Vec<_>>();
        assert_eq!(tabs.len(), 5);
        let windows = tabs
            .iter()
            .find(|hit| hit.item_id == "overview.mode.windows")
            .unwrap();
        assert_eq!(
            scene.hit_test(windows.rect.x + 12.0, windows.rect.y + 12.0),
            Some("overview.mode.windows"),
        );
        let report = shell.activate_item("overview.mode.windows");
        assert!(matches!(report,
            ActionReport::Dispatched {
                action: MenuAction::Custom { ref kind, ref payload },
                ..
            } if kind == "overview.mode" && payload == "windows"
        ));
    }

    #[test]
    fn config_rejects_invalid_geometry() {
        let invalid = ShellConfig {
            panel_height: 8,
            ..ShellConfig::default()
        };
        assert!(invalid.validate().is_err());
    }

    #[test]
    fn panel_height_migrates_runtime_geometry_without_rejecting_legacy_config() {
        let default = ShellConfig::default();
        assert_eq!(default.panel_height, 48);
        assert_eq!(default.effective_panel_height(), 48);
        let legacy: ShellConfig = toml::from_str("panel_height = 40").unwrap();
        legacy.validate().unwrap();
        assert_eq!(legacy.effective_panel_height(), 48);
        let tall = ShellConfig {
            panel_height: 64,
            ..default
        };
        assert_eq!(tall.effective_panel_height(), 64);
    }

    #[test]
    fn selectable_palettes_have_stable_ids_and_persist_without_rewriting_config() {
        let mut config: ShellConfig =
            toml::from_str("theme = \"light\"\nlauncher_fullscreen = true\n").unwrap();
        assert_eq!(config.active_palette(), ThemePalette::PaperLight);
        assert!(config.launcher_fullscreen);
        for palette in [
            ThemePalette::SlateDark,
            ThemePalette::PaperLight,
            ThemePalette::HighContrast,
        ] {
            config.select_palette(palette);
            assert_eq!(config.active_palette(), palette);
            assert_eq!(ThemePalette::parse(palette.as_str()).unwrap(), palette);
            let menu = build_appearance_menu(palette);
            assert_eq!(
                menu.items
                    .iter()
                    .filter(|item| item.id.starts_with("appearance.palette."))
                    .count(),
                3
            );
            assert!(menu.items.iter().any(|item| {
                item.id == format!("appearance.palette.{}", palette.as_str())
                    && item.subtitle.as_deref() == Some("✓ Selected")
            }));
        }
        let root = test_temp_dir("palette-persist");
        let path = root.join("appearance.toml");
        persist_palette_at(&path, ThemePalette::SlateDark).unwrap();
        persist_palette_at(&path, ThemePalette::HighContrast).unwrap();
        assert_eq!(
            read_palette_override(&path).unwrap(),
            Some(ThemePalette::HighContrast)
        );
        assert_eq!(
            fs::read_to_string(&path).unwrap(),
            "palette = \"high_contrast\"\n"
        );
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn appearance_refresh_retains_actual_palette_instead_of_resetting_to_dark() {
        let snapshot = FixtureSnapshot::default();
        for palette in [
            ThemePalette::SlateDark,
            ThemePalette::PaperLight,
            ThemePalette::HighContrast,
        ] {
            let mut shell = shell_with(build_appearance_menu(palette));
            assert_eq!(shell.appearance_palette, palette);
            for _ in 0..3 {
                shell
                    .refresh_family(MenuFamily::Appearance, &snapshot)
                    .unwrap();
                assert_eq!(shell.appearance_palette, palette);
                let selected = shell
                    .menu
                    .items
                    .iter()
                    .filter(|item| item.subtitle.as_deref() == Some("✓ Selected"))
                    .collect::<Vec<_>>();
                assert_eq!(selected.len(), 1);
                assert_eq!(
                    selected[0].id,
                    format!("appearance.palette.{}", palette.as_str())
                );
            }
            // Switching the palette through the normal menu refresh updates
            // the state used by subsequent generic provider refreshes.
            let next = if palette == ThemePalette::PaperLight {
                ThemePalette::HighContrast
            } else {
                ThemePalette::PaperLight
            };
            shell.refresh_menu(build_appearance_menu(next)).unwrap();
            shell
                .refresh_family(MenuFamily::Appearance, &snapshot)
                .unwrap();
            assert_eq!(shell.appearance_palette, next);
            assert!(shell.menu.items.iter().any(|item| {
                item.id == format!("appearance.palette.{}", next.as_str())
                    && item.subtitle.as_deref() == Some("✓ Selected")
            }));
        }
    }

    #[test]
    fn navigation_skips_status_and_wraps() {
        let mut shell = shell_with(build_launcher_menu());
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.mode.apps")
        );
        shell.apply_semantic(SemanticInput::Up);
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("launcher.more.power")
        );
        shell.apply_semantic(SemanticInput::Down);
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.mode.apps")
        );
    }

    #[test]
    fn search_only_consumes_text_while_focused() {
        let mut shell = shell_with(build_launcher_menu());
        let ignored = shell.apply_semantic(SemanticInput::Text("term".into()));
        assert!(matches!(ignored, ActionReport::Ignored { .. }));
        shell.apply_input(launcher_search_input());
        shell.apply_semantic(SemanticInput::Text("term".into()));
        assert_eq!(shell.state.query, "term");
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.window.terminal")
        );
    }

    #[test]
    fn default_launcher_prioritizes_daily_use_and_links_to_advanced_views() {
        let snapshot = FixtureSnapshot::default();
        let menu = build_launcher_menu_for(&snapshot, OverviewMode::All);
        assert_eq!(menu.title, "Launcher");
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "overview.window.terminal"));
        let app = menu
            .items
            .iter()
            .find(|item| item.id == "overview.app.foot.desktop")
            .expect("desktop application");
        assert!(matches!(
            app.action,
            Some(MenuAction::Custom {
                ref kind,
                ref payload
            }) if kind == "app.launch" && payload == "foot.desktop"
        ));
        assert!(!menu
            .items
            .iter()
            .any(|item| item.id == "overview.task.labwc"));
        assert!(!menu
            .items
            .iter()
            .any(|item| item.id == "overview.desktop.1"));
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "launcher.more.apps"));
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "launcher.more.windows"));
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "launcher.more.desktops"));
        let tasks = menu
            .items
            .iter()
            .find(|item| item.id == "launcher.more.tasks")
            .expect("tasks route");
        assert!(matches!(
            tasks.action,
            Some(MenuAction::Custom {
                ref kind,
                ref payload
            }) if kind == "overview.mode" && payload == "tasks"
        ));
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "launcher.more.settings"));
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "launcher.more.power"));
    }

    #[test]
    fn launcher_search_filters_full_snapshot_before_daily_caps() {
        let mut snapshot = FixtureSnapshot::default();
        snapshot.windows.clear();
        snapshot.tasks.clear();
        snapshot.desktops.clear();
        snapshot.applications = (0..20)
            .map(|index| ApplicationEntry {
                id: format!("app-{index:02}.desktop"),
                label: if index == 19 {
                    "Needle App".into()
                } else {
                    format!("GUI App {index:02}")
                },
                generic_name: Some("Graphical application".into()),
                keywords: if index == 19 {
                    vec!["needle".into()]
                } else {
                    vec!["gui".into()]
                },
                launchable: true,
                pinned: false,
            })
            .collect();

        let mut shell = shell_with(build_launcher_menu_for(&snapshot, OverviewMode::All));
        assert!(!shell
            .menu
            .items
            .iter()
            .any(|item| item.id == "overview.app.app-19.desktop"));

        shell.apply_input(launcher_search_input());
        assert!(matches!(
            shell.apply_semantic(SemanticInput::Text("needle".into())),
            ActionReport::SearchChanged { .. }
        ));
        shell
            .refresh_family(MenuFamily::Launcher, &snapshot)
            .expect("refresh filtered launcher");

        assert_eq!(shell.state.query, "needle");
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.app.app-19.desktop")
        );
        let visible = shell.state.visible_items(&shell.menu);
        assert_eq!(visible.len(), 1);
        assert_eq!(visible[0].id, "overview.app.app-19.desktop");
    }

    #[test]
    fn default_launcher_orders_favorites_windows_apps_then_more() {
        let mut snapshot = FixtureSnapshot::default();
        let preferences = LauncherPreferences {
            pinned: vec!["firefox.desktop".into()],
            ..LauncherPreferences::default()
        };
        apply_launcher_preferences(&mut snapshot.applications, &preferences);

        let menu = build_launcher_menu_for(&snapshot, OverviewMode::All);
        let favorite = menu
            .items
            .iter()
            .position(|item| item.id == "launcher.favorites")
            .expect("favorites section");
        let windows = menu
            .items
            .iter()
            .position(|item| item.id == "launcher.windows")
            .expect("windows section");
        let applications = menu
            .items
            .iter()
            .position(|item| item.id == "launcher.apps")
            .expect("applications section");
        let more = menu
            .items
            .iter()
            .position(|item| item.id == "launcher.more")
            .expect("more section");
        assert!(favorite < windows);
        assert!(windows < applications);
        assert!(applications < more);
    }

    #[test]
    fn long_app_overview_scrolls_selected_gui_app_into_a_full_touch_target() {
        let mut snapshot = FixtureSnapshot::default();
        snapshot.windows.clear();
        snapshot.tasks.clear();
        snapshot.desktops.clear();
        snapshot.applications = (0..20)
            .map(|index| ApplicationEntry {
                id: format!("app-{index:02}.desktop"),
                label: format!("GUI App {index:02}"),
                generic_name: Some("Graphical application".into()),
                keywords: vec!["gui".into()],
                launchable: true,
                pinned: false,
            })
            .collect();

        let menu = build_launcher_menu_for(&snapshot, OverviewMode::Apps);
        let app_rows = menu
            .items
            .iter()
            .filter(|item| item.id.starts_with("overview.app."))
            .collect::<Vec<_>>();
        assert_eq!(app_rows.len(), 20);
        assert!(app_rows.iter().enumerate().all(|(index, item)| matches!(
            item.action,
            Some(MenuAction::Custom {
                ref kind,
                ref payload
            }) if kind == "app.launch" && payload == &format!("app-{index:02}.desktop")
        )));

        let state = MenuState {
            selected_id: Some("overview.app.app-19.desktop".into()),
            ..MenuState::default()
        };
        let viewport = nuraloumi_render_cairo::Viewport::new(480.0, 320.0, 1.0);
        let renderer = nuraloumi_render_cairo::CairoRenderer::default();
        let (scene, _buffer) = render_menu_follow_selection(
            &renderer,
            &menu,
            &state,
            viewport,
            &nuraloumi_core::DARK_THEME,
            nuraloumi_render_cairo::RenderOptions::default(),
            None,
        )
        .expect("render long app overview");

        assert!(scene.scroll.offset > 0.0);
        let hit = scene
            .hits
            .iter()
            .find(|hit| hit.item_id == "overview.app.app-19.desktop")
            .expect("selected late app remains visible and touchable");
        assert!(hit.actionable && hit.enabled);
        assert!(hit.rect.height >= 48.0);
        assert!(hit.rect.y >= scene.scroll.viewport.y);
        assert!(hit.rect.bottom() <= scene.scroll.viewport.bottom());
    }

    #[test]
    fn manual_wheel_and_touch_scroll_are_clamped_and_swipes_do_not_click() {
        let window = nuraloumi_render_cairo::ScrollWindow {
            viewport: nuraloumi_render_cairo::Rect::new(0.0, 88.0, 448.0, 600.0),
            content_height: 1500.0,
            offset: 0.0,
            max_offset: 900.0,
            clipped: true,
        };
        let mut scroll = MenuScroll::default();
        assert!(scroll.wheel(window, 15.0));
        assert_eq!(scroll.offset(), Some(45.0));
        scroll.touch_down(9, 200.0, window);
        assert!(!scroll.touch_motion(9, 196.0, window));
        assert!(scroll.touch_motion(9, 160.0, window));
        assert_eq!(scroll.offset(), Some(81.0));
        assert!(scroll.touch_up(9), "swipe release must suppress row click");
        scroll.touch_down(10, 200.0, window);
        assert!(
            !scroll.touch_up(10),
            "stationary tap must remain actionable"
        );
        assert!(scroll.wheel(window, 1_000.0));
        assert_eq!(scroll.offset(), Some(900.0));
        assert!(!scroll.wheel(window, 15.0));
        scroll.reset();
        assert_eq!(scroll.offset(), None);
    }

    #[test]
    fn wheel_fractional_reverse_empty_and_provider_scroll_bounds() {
        let mut window = nuraloumi_render_cairo::ScrollWindow {
            viewport: nuraloumi_render_cairo::Rect::new(0.0, 80.0, 400.0, 200.0),
            content_height: 700.0,
            offset: 0.0,
            max_offset: 500.0,
            clipped: true,
        };
        let mut scroll = MenuScroll::default();
        for _ in 0..10 {
            assert!(scroll.wheel(window, 0.25));
        }
        assert_eq!(scroll.offset(), Some(7.5));
        for _ in 0..10 {
            assert!(scroll.wheel(window, -0.25));
        }
        assert_eq!(scroll.offset(), Some(0.0));
        assert!(!scroll.wheel(window, -15.0));
        assert!(!scroll.wheel(window, f64::NAN));
        assert!(scroll.wheel(window, 500.0));
        assert_eq!(scroll.offset(), Some(500.0));
        assert!(!scroll.wheel(window, 15.0));

        // Provider refresh can reduce total row count while manual state is
        // retained. New events must clamp against the refreshed scene bounds.
        window.max_offset = 30.0;
        window.offset = 30.0;
        assert!(scroll.wheel(window, -0.25));
        assert_eq!(scroll.offset(), Some(30.0));
        window.max_offset = 0.0;
        window.content_height = 0.0;
        assert!(!scroll.wheel(window, 15.0));
    }

    #[test]
    fn touch_threshold_and_multitouch_cancel_prevent_ghost_clicks() {
        let window = nuraloumi_render_cairo::ScrollWindow {
            viewport: nuraloumi_render_cairo::Rect::new(0.0, 80.0, 400.0, 200.0),
            content_height: 700.0,
            offset: 0.0,
            max_offset: 500.0,
            clipped: true,
        };
        let mut scroll = MenuScroll::default();
        scroll.touch_down(1, 150.0, window);
        assert!(!scroll.touch_motion(1, 142.01, window));
        assert!(!scroll.touch_up(1), "sub-threshold tap remains clickable");
        scroll.touch_down(2, 150.0, window);
        assert!(scroll.touch_motion(2, 142.0, window));
        assert!(scroll.touch_up(2), "8px swipe suppresses activation");

        scroll.touch_down(3, 150.0, window);
        scroll.touch_down(4, 160.0, window);
        assert!(!scroll.touch_motion(3, 100.0, window));
        assert!(!scroll.touch_motion(4, 100.0, window));
        assert!(scroll.touch_up(3));
        assert!(scroll.touch_up(4));
        scroll.touch_down(5, 150.0, window);
        scroll.reset();
        assert!(!scroll.touch_up(5));
    }

    #[test]
    fn manual_scroll_does_not_snap_to_selected_last_app() {
        let snapshot = FixtureSnapshot {
            applications: (0..20)
                .map(|index| ApplicationEntry {
                    id: format!("app-{index:02}.desktop"),
                    label: format!("GUI App {index:02}"),
                    generic_name: None,
                    keywords: vec![],
                    launchable: true,
                    pinned: false,
                })
                .collect(),
            ..FixtureSnapshot::default()
        };
        let menu = build_launcher_menu_for(&snapshot, OverviewMode::Apps);
        let state = MenuState {
            selected_id: Some("overview.app.app-19.desktop".into()),
            ..MenuState::default()
        };
        let (scene, _) = render_menu_with_scroll(
            &nuraloumi_render_cairo::CairoRenderer::default(),
            &menu,
            &state,
            nuraloumi_render_cairo::Viewport::new(480.0, 320.0, 1.0),
            &nuraloumi_core::DARK_THEME,
            nuraloumi_render_cairo::RenderOptions::default(),
            None,
            Some(0.0),
        )
        .expect("render manually scrolled launcher");
        assert!(scene.scroll.max_offset > 0.0);
        assert_eq!(scene.scroll.offset, 0.0);
    }

    #[test]
    fn windows_overview_reuses_bounded_window_controls() {
        let snapshot = FixtureSnapshot::default();

        let all = build_launcher_menu_for(&snapshot, OverviewMode::All);
        let all_window = all
            .items
            .iter()
            .find(|item| item.id == "overview.window.files")
            .expect("all-mode files window");
        assert!(matches!(
            all_window.action,
            Some(MenuAction::Custom {
                ref kind,
                ref payload
            }) if kind == "window.focus" && payload == "files"
        ));
        assert!(all_window.children.is_empty());

        let windows = build_launcher_menu_for(&snapshot, OverviewMode::Windows);
        let files = windows
            .items
            .iter()
            .find(|item| item.id == "overview.window.files")
            .expect("windows-mode files window");
        assert!(files.action.is_none());
        assert!(files.children.iter().any(|item| matches!(
            item.action,
            Some(MenuAction::Custom {
                ref kind,
                ref payload
            }) if kind == "window.focus" && payload == "files"
        )));
        assert!(files.children.iter().any(|item| matches!(
            item.action,
            Some(MenuAction::Toggle { ref id })
                if id == "window.fullscreen:files"
        )));
        assert!(files.children.iter().any(|item| matches!(
            item.action,
            Some(MenuAction::Confirm {
                action: ref nested,
                ..
            }) if matches!(
                nested.as_ref(),
                MenuAction::Custom { kind, payload }
                    if kind == "window.close" && payload == "files"
            )
        )));

        let terminal = windows
            .items
            .iter()
            .find(|item| item.id == "overview.window.terminal")
            .expect("focused terminal");
        let focus = terminal
            .children
            .iter()
            .find(|item| item.id == "overview.window.terminal.focus")
            .expect("focused status row");
        assert!(!focus.enabled);
        assert!(focus.action.is_none());
    }

    #[test]
    fn overview_modes_share_one_canonical_search_state() {
        let snapshot = FixtureSnapshot::default();
        let mut shell = shell_with(build_launcher_menu_for(&snapshot, OverviewMode::All));
        shell.apply_input(launcher_search_input());
        shell.apply_semantic(SemanticInput::Text("term".into()));
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.window.terminal")
        );

        shell
            .set_overview_mode(OverviewMode::Apps, &snapshot)
            .expect("switch app view");
        assert_eq!(shell.state.query, "term");
        assert!(shell.search_focused);
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.app.foot.desktop")
        );

        shell
            .set_overview_mode(OverviewMode::Windows, &snapshot)
            .expect("switch window view");
        assert_eq!(shell.state.query, "term");
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.window.terminal")
        );

        shell.state.query.clear();
        shell.apply_semantic(SemanticInput::Text("labwc".into()));
        shell
            .set_overview_mode(OverviewMode::Tasks, &snapshot)
            .expect("switch task view");
        assert_eq!(shell.state.query, "labwc");
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("overview.task.labwc")
        );
    }

    #[test]
    fn desktop_controls_fail_closed_until_adapter_capabilities_exist() {
        let mut snapshot = FixtureSnapshot::default();
        let switch = MenuAction::Custom {
            kind: "desktop.switch".into(),
            payload: "2".into(),
        };
        assert!(parse_desktop_command(&switch, &snapshot).is_err());

        snapshot.desktop_capabilities.switch = true;
        assert_eq!(
            parse_desktop_command(&switch, &snapshot).unwrap(),
            Some(DesktopCommand::Switch {
                desktop_id: "2".into()
            })
        );

        snapshot.desktops[1].switchable = false;
        assert!(parse_desktop_command(&switch, &snapshot).is_err());
        snapshot.desktops[1].switchable = true;

        let display_name = MenuAction::Custom {
            kind: "desktop.switch".into(),
            payload: snapshot.desktops[1].label.clone(),
        };
        assert!(parse_desktop_command(&display_name, &snapshot).is_err());

        let move_window = MenuAction::Custom {
            kind: "desktop.move_window".into(),
            payload: serde_json::to_string(&DesktopMovePayload {
                window_id: "terminal".into(),
                desktop_id: "2".into(),
            })
            .unwrap(),
        };
        assert!(parse_desktop_command(&move_window, &snapshot).is_err());
        snapshot.desktop_capabilities.move_window = true;
        assert_eq!(
            parse_desktop_command(&move_window, &snapshot).unwrap(),
            Some(DesktopCommand::MoveWindow {
                window_id: "terminal".into(),
                desktop_id: "2".into(),
            })
        );
    }

    #[test]
    fn desktop_overview_hides_hidden_workspaces_without_claiming_membership() {
        let mut snapshot = FixtureSnapshot::default();
        snapshot.desktop_capabilities.list = true;
        snapshot.desktop_capabilities.switch = true;
        snapshot.desktop_capabilities.window_membership = false;
        snapshot.desktops[0].hidden = true;
        snapshot.desktops[1].urgent = true;

        let menu = build_launcher_menu_for(&snapshot, OverviewMode::Desktops);
        assert!(!menu
            .items
            .iter()
            .any(|item| item.id == "overview.desktop.1"));

        let second = menu
            .items
            .iter()
            .find(|item| item.id == "overview.desktop.2")
            .expect("visible workspace");
        assert_eq!(second.subtitle.as_deref(), Some("Needs attention"));
        assert!(matches!(
            second.action,
            Some(MenuAction::Custom {
                ref kind,
                ref payload
            }) if kind == "desktop.switch" && payload == "2"
        ));
    }

    #[test]
    fn back_and_escape_clear_search_before_close_and_preserve_selection() {
        for input in [SemanticInput::Back, SemanticInput::Escape] {
            let mut shell = shell_with(build_launcher_menu());
            shell.apply_input(launcher_search_input());
            shell.apply_semantic(SemanticInput::Text("term".into()));
            let selected = shell.state.selected_id.clone();

            assert_eq!(
                shell.apply_semantic(input.clone()),
                ActionReport::SearchChanged {
                    query: String::new(),
                    focused: false,
                }
            );
            assert!(shell.state.query.is_empty());
            assert_eq!(shell.state.selected_id, selected);
            assert!(!shell.search_focused);
            assert!(!shell.closed);

            assert_eq!(shell.apply_semantic(input), ActionReport::SurfaceClosed);
            assert!(shell.closed);
        }
    }

    #[test]
    fn refresh_preserves_semantic_selection_when_possible() {
        let snapshot = FixtureSnapshot::default();
        let mut shell = shell_with(build_audio_menu(&snapshot));
        shell.apply_semantic(SemanticInput::Down);
        let selected = shell.state.selected_id.clone();

        let mut refreshed = snapshot;
        refreshed.clock.value = Some("23:43".into());
        shell
            .refresh_menu(build_audio_menu(&refreshed))
            .expect("refresh valid");
        assert_eq!(shell.state.selected_id, selected);
    }

    #[test]
    fn live_system_menu_omits_unpopulated_conceptual_collections() {
        let mut snapshot = FixtureSnapshot::default();
        snapshot.tasks.clear();
        snapshot.windows.clear();
        let menu = build_system_menu(&snapshot);
        assert!(!menu.items.iter().any(|item| item.id == "system.open.tasks"));
        assert!(!menu
            .items
            .iter()
            .any(|item| item.id == "system.open.windows"));

        snapshot.tasks.push(TaskEntry {
            id: "labwc".into(),
            label: "labwc".into(),
            state: "Running".into(),
            cpu_percent: None,
            memory_mib: None,
        });
        snapshot.windows.push(WindowEntry {
            id: "terminal".into(),
            title: "Terminal".into(),
            app_id: Some("foot".into()),
            focused: true,
            fullscreen: false,
            focusable: true,
            fullscreen_controllable: true,
            closable: true,
        });
        let menu = build_system_menu(&snapshot);
        assert!(menu.items.iter().any(|item| item.id == "system.open.tasks"));
        assert!(menu
            .items
            .iter()
            .any(|item| item.id == "system.open.windows"));
    }

    #[test]
    fn provider_status_suppresses_command_diagnostics_in_primary_ui() {
        let unavailable = ProviderValue {
            state: ValueState::Unavailable,
            value: None,
            message: Some("wpctl exited 127: command not found".into()),
        };
        assert_eq!(unavailable.subtitle(), "Unavailable");

        let error = ProviderValue {
            state: ValueState::Error,
            value: None,
            message: Some("backend-specific diagnostics".into()),
        };
        assert_eq!(error.subtitle(), "Error");
    }

    #[test]
    fn destructive_action_requires_second_activation() {
        let snapshot = FixtureSnapshot::default();
        let mut shell = shell_with(build_system_menu(&snapshot));
        shell.state.selected_id = Some("system.restart".into());

        let first = shell.apply_semantic(SemanticInput::Activate);
        assert!(matches!(first, ActionReport::ConfirmationRequired { .. }));
        assert_eq!(
            shell.pending_confirmation.as_deref(),
            Some("system.restart")
        );

        let second = shell.apply_semantic(SemanticInput::Activate);
        assert!(matches!(
            second,
            ActionReport::Dispatched {
                confirmed: true,
                action: MenuAction::Activate { ref id },
                ..
            } if id == "system.restart"
        ));
        assert!(shell.pending_confirmation.is_none());
    }

    #[test]
    fn escape_cancels_confirmation_before_closing() {
        let snapshot = FixtureSnapshot::default();
        let mut shell = shell_with(build_system_menu(&snapshot));
        shell.state.selected_id = Some("system.poweroff".into());
        shell.apply_semantic(SemanticInput::Activate);
        let report = shell.apply_semantic(SemanticInput::Back);
        assert!(matches!(
            report,
            ActionReport::ConfirmationCancelled { ref item_id }
                if item_id == "system.poweroff"
        ));
        assert!(!shell.closed);
    }

    #[test]
    fn touch_and_keyboard_share_dispatch_path() {
        let menu = build_launcher_menu();
        let mut keyboard = shell_with(menu.clone());
        keyboard.state.selected_id = Some("overview.app.foot.desktop".into());
        let keyboard_report = keyboard.handle_platform_event(PlatformEvent::Key {
            key: PlatformKey::Enter,
            pressed: true,
        });

        let mut touch = shell_with(menu);
        let region = touch
            .hit_regions()
            .into_iter()
            .find(|region| region.item_id == "overview.app.foot.desktop")
            .expect("terminal hit region");
        assert!(touch
            .handle_platform_event(PlatformEvent::TouchDown {
                id: 7,
                region: Some(region.clone()),
            })
            .is_none());
        let touch_report = touch.handle_platform_event(PlatformEvent::TouchUp {
            id: 7,
            region: Some(region),
        });

        assert_eq!(keyboard_report, touch_report);
    }

    #[test]
    fn blank_touch_and_reused_touch_id_never_activate_or_close_menu() {
        let mut shell = shell_with(build_launcher_menu());
        let target = shell
            .hit_regions()
            .into_iter()
            .find(|region| region.item_id == "overview.app.foot.desktop")
            .unwrap();
        assert!(shell
            .handle_platform_event(PlatformEvent::TouchDown {
                id: 7,
                region: Some(target.clone()),
            })
            .is_none());
        assert!(shell
            .handle_platform_event(PlatformEvent::TouchDown {
                id: 7,
                region: None,
            })
            .is_none());
        assert!(matches!(
            shell.handle_platform_event(PlatformEvent::TouchUp {
                id: 7,
                region: Some(target),
            }),
            Some(ActionReport::Ignored { .. })
        ));
        assert!(!shell.closed);
        assert!(matches!(
            shell.handle_platform_event(PlatformEvent::TouchUp {
                id: 8,
                region: None,
            }),
            Some(ActionReport::Ignored { .. })
        ));
        assert!(!shell.closed);
    }

    #[test]
    fn legacy_dismissal_config_loads_with_new_safe_defaults() {
        let policy: MenuDismissalConfig =
            toml::from_str("outside_press = true\nafter_one_shot_action = true\n").unwrap();
        assert!(policy.outside_press);
        assert!(!policy.inside_blank_press);
        assert!(!policy.grate_backdrop);
        assert!(!blank_press_requests_dismiss(policy, true, false));
    }

    #[test]
    fn touch_release_outside_does_not_activate() {
        let mut shell = shell_with(build_launcher_menu());
        let terminal = HitRegion {
            region_id: "row:app.terminal".into(),
            item_id: "app.terminal".into(),
        };
        let files = HitRegion {
            region_id: "row:app.files".into(),
            item_id: "app.files".into(),
        };
        shell.handle_platform_event(PlatformEvent::TouchDown {
            id: 1,
            region: Some(terminal),
        });
        let report = shell
            .handle_platform_event(PlatformEvent::TouchUp {
                id: 1,
                region: Some(files),
            })
            .expect("release report");
        assert!(matches!(report, ActionReport::Ignored { .. }));
    }

    #[test]
    fn panel_has_no_focus_until_interactive_menu_opens() {
        let mut panel = PanelController::default();
        assert!(!panel.keyboard_focus);
        panel.open_menu(MenuFamily::Network, false);
        assert!(!panel.keyboard_focus);
        panel.open_menu(MenuFamily::Audio, true);
        assert_eq!(panel.active_menu, Some(MenuFamily::Audio));
        assert!(panel.keyboard_focus);
        panel.close_menu();
        assert!(!panel.keyboard_focus);
    }

    #[test]
    fn unavailable_provider_remains_visible_and_disabled() {
        let snapshot = FixtureSnapshot {
            network: ProviderValue {
                state: ValueState::Unavailable,
                value: None,
                message: Some("NetworkManager absent".into()),
            },
            ..FixtureSnapshot::default()
        };
        let menu = build_network_menu(&snapshot);
        assert!(menu.items.iter().any(|item| {
            item.id == "network.state"
                && item
                    .subtitle
                    .as_deref()
                    .is_some_and(|subtitle| subtitle.contains("Unavailable"))
        }));
        let toggle = menu
            .items
            .iter()
            .find(|item| item.id == "network.toggle")
            .expect("toggle row");
        assert!(!toggle.enabled);
        assert!(toggle.action.is_none());
    }

    #[test]
    fn control_family_aliases_parse_and_builtins_validate() {
        let snapshot = FixtureSnapshot::default();
        let cases = [
            ("super-menu", MenuFamily::Launcher),
            ("quick-settings", MenuFamily::ControlCenter),
            ("wifi", MenuFamily::Network),
            ("bt", MenuFamily::Bluetooth),
            ("brightness", MenuFamily::Display),
            ("full-screen", MenuFamily::Display),
            ("speaker", MenuFamily::Audio),
            ("power", MenuFamily::Power),
            ("task-viewer", MenuFamily::Tasks),
            ("window-list", MenuFamily::Windows),
            ("controls", MenuFamily::System),
        ];

        for (alias, family) in cases {
            assert_eq!(parse_family(alias).expect("family alias"), family);
            build_family(family, &snapshot)
                .validate()
                .expect("built-in family validates");
        }
    }

    #[test]
    fn control_center_tabs_reuse_existing_provider_actions_and_degrade_cleanly() {
        let snapshot = FixtureSnapshot::default();

        let media = build_control_center_menu(&snapshot, ControlCenterTab::Media);
        assert_eq!(media.id, "control-center");
        assert!(media.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Adjust {
                    ref id,
                    delta: 5
                }) if id == "audio.volume"
            )
        }));
        assert!(media.items.iter().any(|item| {
            item.id == "control.media.player"
                && item
                    .subtitle
                    .as_deref()
                    .is_some_and(|subtitle| subtitle.contains("Unavailable"))
        }));

        let network = build_control_center_menu(&snapshot, ControlCenterTab::Network);
        assert!(network.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Toggle { ref id }) if id == "network.wifi"
            )
        }));
        assert!(network.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Toggle { ref id }) if id == "bluetooth.radio"
            )
        }));

        let notifications = build_control_center_menu(&snapshot, ControlCenterTab::Notifications);
        assert!(notifications
            .items
            .iter()
            .any(|item| item.id == "control.notifications.provider"));

        for tab in [
            ControlCenterTab::Media,
            ControlCenterTab::Network,
            ControlCenterTab::Display,
            ControlCenterTab::System,
            ControlCenterTab::Notifications,
            ControlCenterTab::FeaturesServices,
        ] {
            build_control_center_menu(&snapshot, tab)
                .validate()
                .expect("control-center tab validates");
        }
    }

    #[test]
    fn control_center_features_are_read_only_and_never_infer_qualification() {
        use feature_status::{Evidence, FeatureStatus};
        let mut snapshot = FixtureSnapshot::default();
        let unknown = build_control_center_menu(&snapshot, ControlCenterTab::FeaturesServices);
        assert!(unknown
            .items
            .iter()
            .any(|item| item.id == "control.features.unknown"));
        snapshot.feature_statuses = vec![
            FeatureStatus {
                id: "slider".into(),
                label: "Slider notifications".into(),
                installed: Evidence::Yes,
                configured: Evidence::No,
                running: Evidence::No,
                hardware_qualified: Evidence::Unknown,
            },
            FeatureStatus {
                id: "notification-daemon".into(),
                label: "Notification daemon".into(),
                installed: Evidence::Yes,
                configured: Evidence::Yes,
                running: Evidence::Yes,
                hardware_qualified: Evidence::Unknown,
            },
            FeatureStatus {
                id: "onscreen-keyboard".into(),
                label: "On-screen keyboard".into(),
                installed: Evidence::No,
                configured: Evidence::Unknown,
                running: Evidence::Unknown,
                hardware_qualified: Evidence::Unknown,
            },
        ];
        let menu = build_control_center_menu(&snapshot, ControlCenterTab::FeaturesServices);
        menu.validate().expect("valid status-only menu");
        for item in menu
            .items
            .iter()
            .filter(|item| item.id.starts_with("control.features."))
        {
            assert!(
                item.action.is_none(),
                "feature rows must never execute actions"
            );
        }
        let slider = menu
            .items
            .iter()
            .find(|item| item.id == "control.features.slider")
            .unwrap();
        assert!(slider.subtitle.as_deref().unwrap().contains("Enabled: no"));
        assert!(slider
            .subtitle
            .as_deref()
            .unwrap()
            .contains("Hardware: unknown"));
        let running = menu
            .items
            .iter()
            .find(|item| item.id == "control.features.notification-daemon")
            .unwrap();
        assert!(running
            .subtitle
            .as_deref()
            .unwrap()
            .contains("Running: yes"));
        let unavailable = menu
            .items
            .iter()
            .find(|item| item.id == "control.features.onscreen-keyboard")
            .unwrap();
        assert!(unavailable
            .subtitle
            .as_deref()
            .unwrap()
            .contains("Installed: no"));
        assert_eq!(
            ControlCenterTab::parse("features").unwrap(),
            ControlCenterTab::FeaturesServices
        );
    }

    #[test]
    fn control_center_renders_real_media_and_notification_actions() {
        let mut snapshot = FixtureSnapshot {
            media: ProviderValue {
                state: ValueState::Ready,
                value: Some("Playing · Night Drive".into()),
                message: None,
            },
            media_player: Some(MediaPlayerEntry {
                id: "mpv".into(),
                status: "Playing".into(),
                artist: Some("Artist".into()),
                title: Some("Night Drive".into()),
            }),
            ..FixtureSnapshot::default()
        };

        let media = build_control_center_menu(&snapshot, ControlCenterTab::Media);
        media.validate().expect("real media menu validates");
        assert!(media.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Custom {
                    ref kind,
                    ref payload
                }) if kind == "media.play_pause" && payload == "mpv"
            )
        }));

        snapshot.notifications = ProviderValue {
            state: ValueState::Ready,
            value: Some("1 saved notification".into()),
            message: None,
        };
        snapshot.notification_history = vec![NotificationHistoryEntry {
            id: 42,
            app: "Chat".into(),
            summary: "Message".into(),
            body: "Hello".into(),
            actions: vec!["default".into(), "reply".into()],
            default_action: Some("default".into()),
        }];

        let notifications = build_control_center_menu(&snapshot, ControlCenterTab::Notifications);
        notifications
            .validate()
            .expect("notification history menu validates");
        let entry = notifications
            .items
            .iter()
            .find(|item| item.id == "notification.42")
            .expect("history submenu");
        assert!(entry.children.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Custom {
                    ref kind,
                    ref payload
                }) if kind == "notification.remove" && payload == "42"
            )
        }));
        assert!(entry.children.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Custom { ref kind, .. }) if kind == "notification.invoke"
            )
        }));
    }

    #[test]
    fn control_center_tab_switch_rebuilds_without_parallel_action_path() {
        let snapshot = FixtureSnapshot::default();
        let mut shell = shell_with(build_control_center_menu(
            &snapshot,
            ControlCenterTab::Media,
        ));
        shell
            .set_control_center_tab(ControlCenterTab::Display, &snapshot)
            .expect("switch control-center tab");
        assert_eq!(shell.control_center_tab, ControlCenterTab::Display);
        assert_eq!(shell.menu.id, "control-center");
        assert!(shell
            .menu
            .items
            .iter()
            .any(|item| item.id == "control.display.brightness.up"));
    }

    #[test]
    fn wifi_and_bluetooth_actions_degrade_with_provider_state() {
        let available = FixtureSnapshot::default();
        let wifi = build_network_menu(&available);
        assert!(wifi.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Custom {
                    ref kind,
                    ref payload
                }) if kind == "network.connect" && payload == "Workshop"
            )
        }));

        let unavailable = FixtureSnapshot {
            network: ProviderValue {
                state: ValueState::Unavailable,
                value: None,
                message: Some("nmcli absent".into()),
            },
            bluetooth: ProviderValue {
                state: ValueState::Unavailable,
                value: None,
                message: Some("BlueZ absent".into()),
            },
            ..FixtureSnapshot::default()
        };
        let wifi = build_network_menu(&unavailable);
        let wifi_toggle = wifi
            .items
            .iter()
            .find(|item| item.id == "network.toggle")
            .expect("wifi toggle");
        assert!(!wifi_toggle.enabled);
        assert!(wifi_toggle.action.is_none());

        let bluetooth = build_bluetooth_menu(&unavailable);
        let bluetooth_toggle = bluetooth
            .items
            .iter()
            .find(|item| item.id == "bluetooth.toggle")
            .expect("bluetooth toggle");
        assert!(!bluetooth_toggle.enabled);
        assert!(bluetooth_toggle.action.is_none());
        assert!(bluetooth
            .items
            .iter()
            .filter(|item| item.id.starts_with("bluetooth.device."))
            .all(|item| !item.enabled && item.action.is_none()));
    }

    #[test]
    fn display_menu_exposes_brightness_and_focused_window_fullscreen() {
        let snapshot = FixtureSnapshot::default();
        let menu = build_display_menu(&snapshot);
        assert!(menu.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Adjust {
                    ref id,
                    delta: -10
                }) if id == "system.brightness"
            )
        }));
        assert!(menu.items.iter().any(|item| {
            matches!(
                item.action,
                Some(MenuAction::Toggle { ref id })
                    if id == "window.fullscreen:terminal"
            )
        }));

        let read_only = FixtureSnapshot {
            brightness_writable: false,
            ..FixtureSnapshot::default()
        };
        let menu = build_display_menu(&read_only);
        assert!(menu
            .items
            .iter()
            .filter(
                |item| item.id == "display.brightness.down" || item.id == "display.brightness.up"
            )
            .all(|item| !item.enabled && item.action.is_none()));
    }

    #[test]
    fn window_controls_degrade_to_list_only() {
        let mut snapshot = FixtureSnapshot::default();
        for window in &mut snapshot.windows {
            window.focusable = false;
            window.fullscreen_controllable = false;
            window.closable = false;
        }
        let windows = build_windows_menu(&snapshot);
        let focus = windows
            .items
            .iter()
            .find(|item| item.id == "windows.item.terminal")
            .expect("window row");
        assert!(!focus.enabled);
        assert!(focus.action.is_none());
        let close = windows
            .items
            .iter()
            .find(|item| item.id == "windows.close")
            .expect("close row");
        assert!(!close.enabled);
        assert!(close.action.is_none());
        let display = build_display_menu(&snapshot);
        let fullscreen = display
            .items
            .iter()
            .find(|item| item.id == "display.fullscreen")
            .expect("fullscreen row");
        assert!(!fullscreen.enabled);
        assert!(fullscreen.action.is_none());
    }

    #[test]
    fn unfocused_window_submenu_exposes_bounded_controls() {
        let snapshot = FixtureSnapshot {
            windows: vec![WindowEntry {
                id: "tl:0000000000000001".into(),
                title: "Test window".into(),
                app_id: Some("test.app".into()),
                focused: false,
                fullscreen: false,
                focusable: true,
                fullscreen_controllable: true,
                closable: true,
            }],
            ..FixtureSnapshot::default()
        };

        let mut shell = shell_with(build_windows_menu(&snapshot));
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("windows.item.tl:0000000000000001")
        );
        assert!(matches!(
            shell.apply_semantic(SemanticInput::Activate),
            ActionReport::NavigationChanged { .. }
        ));
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("windows.item.tl:0000000000000001.focus")
        );
        let _ = shell.apply_semantic(SemanticInput::Down);
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("windows.item.tl:0000000000000001.fullscreen")
        );
        let _ = shell.apply_semantic(SemanticInput::Down);
        assert_eq!(
            shell.state.selected_id.as_deref(),
            Some("windows.item.tl:0000000000000001.close")
        );
        assert!(matches!(
            shell.apply_semantic(SemanticInput::Activate),
            ActionReport::ConfirmationRequired {
                action: MenuAction::Custom { ref kind, ref payload },
                ..
            } if kind == "window.close" && payload == "tl:0000000000000001"
        ));
    }

    #[test]
    fn quick_status_has_explicit_toggles_set_values_and_disabled_hibernation() {
        let snapshot = FixtureSnapshot {
            display_always_on: false,
            wifi_radio_enabled: Some(false),
            ..FixtureSnapshot::default()
        };
        let power = build_power_menu(&snapshot);
        assert_eq!(power.title, "Quick status");
        assert_eq!(
            power
                .items
                .iter()
                .find(|item| item.id == "power.toggle.always-on")
                .unwrap()
                .checked,
            Some(false)
        );
        assert_eq!(
            power
                .items
                .iter()
                .find(|item| item.id == "power.toggle.wifi")
                .unwrap()
                .checked,
            Some(false)
        );
        assert!(
            matches!(power.items.iter().find(|item| item.id == "power.brightness.60").unwrap().action,
            Some(MenuAction::SetValue { ref id, value: 60 }) if id == "system.brightness")
        );
        assert!(power
            .items
            .iter()
            .any(|item| item.id == "power.brightness.10"));
        assert!(!power
            .items
            .iter()
            .any(|item| item.id == "power.brightness.0"));
        assert!(
            matches!(power.items.iter().find(|item| item.id == "power.volume.80").unwrap().action,
            Some(MenuAction::SetValue { ref id, value: 80 }) if id == "audio.volume")
        );
        assert!(power
            .items
            .iter()
            .find(|item| item.id == "power.hibernate")
            .unwrap()
            .action
            .is_none());
    }

    #[test]
    fn power_and_window_close_require_confirmation() {
        let snapshot = FixtureSnapshot::default();

        let mut power = shell_with(build_power_menu(&snapshot));
        power.state.selected_id = Some("power.poweroff".into());
        assert!(matches!(
            power.apply_semantic(SemanticInput::Activate),
            ActionReport::ConfirmationRequired { .. }
        ));
        assert!(matches!(
            power.apply_semantic(SemanticInput::Activate),
            ActionReport::Dispatched {
                confirmed: true,
                action: MenuAction::Activate { ref id },
                ..
            } if id == "system.poweroff"
        ));

        let mut windows = shell_with(build_windows_menu(&snapshot));
        windows.state.selected_id = Some("windows.close".into());
        assert!(matches!(
            windows.apply_semantic(SemanticInput::Activate),
            ActionReport::ConfirmationRequired {
                action: MenuAction::Custom { ref kind, .. },
                ..
            } if kind == "window.close"
        ));
    }

    #[test]
    fn task_viewer_is_read_only_detail_navigation_and_legacy_snapshot_shape_still_loads() {
        let snapshot = FixtureSnapshot::default();
        let tasks = build_tasks_menu(&snapshot);
        assert!(tasks.items.iter().all(|item| {
            item.action.is_none()
                || !matches!(
                    item.action.as_ref(),
                    Some(MenuAction::Custom { kind, .. })
                        if kind.contains("kill") || kind.contains("signal")
                )
        }));

        let mut shell = shell_with(tasks);
        assert_eq!(shell.state.selected_id.as_deref(), Some("tasks.item.labwc"));
        assert!(matches!(
            shell.apply_semantic(SemanticInput::Activate),
            ActionReport::NavigationChanged { .. }
        ));
        assert_eq!(shell.state.path, vec!["tasks.item.labwc"]);
        assert!(shell.state.selected_id.is_none());
        let visible = shell.state.visible_items(&shell.menu);
        assert!(visible.iter().any(|item| item.label == "State"));
        assert!(visible.iter().any(|item| item.label == "Task identifier"));
        assert!(visible.iter().all(|item| item.action.is_none()));

        let legacy = r#"{
            "network":{"state":"ready","value":"Lab","message":null},
            "audio":{"state":"ready","value":"40%","message":null},
            "battery":{"state":"ready","value":"70%","message":null},
            "clock":{"state":"ready","value":"12:00","message":null},
            "brightness":{"state":"ready","value":"50%","message":null}
        }"#;
        let snapshot: FixtureSnapshot =
            serde_json::from_str(legacy).expect("legacy fixture remains compatible");
        assert_eq!(snapshot.bluetooth.state, ValueState::Unavailable);
        assert!(snapshot.wifi_networks.is_empty());
        assert!(snapshot.tasks.is_empty());
        assert!(snapshot.windows.is_empty());
    }

    #[test]
    fn serde_json_fixture_round_trip() {
        let menu = build_launcher_menu();
        let encoded = serde_json::to_string(&menu).expect("serialize");
        let decoded: MenuModel = serde_json::from_str(&encoded).expect("deserialize");
        assert_eq!(menu, decoded);
    }

    #[test]
    fn serde_toml_config_round_trip() {
        let config = ShellConfig::default();
        let encoded = toml::to_string(&config).expect("serialize");
        let decoded: ShellConfig = toml::from_str(&encoded).expect("deserialize");
        assert_eq!(config, decoded);
    }
}
pub mod display_idle;
pub mod quick_status;
pub mod swipe;
