"""Kome deck browser and sidebar for Onigiri. The host registers the hooks."""

import datetime
import html
import json
import math
import os
import sys
import time
from typing import Any, Dict, Optional
from urllib.parse import quote

from aqt import gui_hooks, mw
from ..core.translations import tr, web_localization_script, web_direction_script, current_locale
from aqt.deckbrowser import DeckBrowser, DeckBrowserContent
from aqt.editor import Editor, EditorMode
from aqt.overview import Overview
from aqt.reviewer import Reviewer
from aqt.webview import WebContent

# Optional bits — guarded so a renamed API can never break the whole add-on.
# NB: the webview's `context` for the bars is the *wrapper* passed to
# stdHtml() — TopToolbar / BottomToolbar — NOT Toolbar / BottomBar. Matching
# the wrong class is why the toolbar was never themed.
try:
    from aqt.toolbar import TopToolbar as _ToolbarCtx
except Exception:
    _ToolbarCtx = None
try:
    from aqt.toolbar import BottomToolbar as _BottomCtx
except Exception:
    _BottomCtx = None
# The reviewer's bottom strip ships as a separate context — `ReviewerBottomBar`,
# NOT the generic `BottomToolbar` used elsewhere (e.g., deck-browser bottom).
# We need both so theme + reviewer-bottom.css both apply.
try:
    from aqt.reviewer import ReviewerBottomBar as _ReviewerBottomCtx
except Exception:
    _ReviewerBottomCtx = None
try:
    from aqt.deckbrowser import DeckBrowserBottomBar as _DeckBrowserBottomCtx
except Exception:
    _DeckBrowserBottomCtx = None
try:
    from aqt.qt import QTimer
except Exception:
    QTimer = None

from ..rendering.theme_palette import visible_color

ADDON_PACKAGE = __name__.split(".")[0]
WEB = f"/_addons/{ADDON_PACKAGE}/kome_theme/web"
ROOT_WEB = f"/_addons/{ADDON_PACKAGE}/web"

# Kome ships inside Onigiri and uses Onigiri's root web-export registration.
# Registering this package a second time with a narrower regex replaces the
# root rule in Anki, which blocks Classic's /web CSS and images after the user
# has visited Kome once.


def _config() -> Dict[str, Any]:
    from ..core import config as onigiri_config

    root = onigiri_config.get_config_readonly()
    nested = root.get("things_theme", {}) if isinstance(root, dict) else {}
    cfg = dict(nested) if isinstance(nested, dict) else {}
    colors = root.get("colors", {}) if isinstance(root, dict) else {}
    light = colors.get("light", {}) if isinstance(colors, dict) else {}
    dark = colors.get("dark", {}) if isinstance(colors, dict) else {}
    light = light if isinstance(light, dict) else {}
    dark = dark if isinstance(dark, dict) else {}

    # Kome is a layout, not a second colour theme. It consumes the same
    # light/dark palettes and appearance mode as Classic so switching layouts
    # never changes the user's colours (and official themes work on both).
    cfg["theme"] = root.get("onigiriThemeMode", "system")
    cfg["_palette_light"] = light
    cfg["_palette_dark"] = dark
    # An empty value inherits the shared palette. Preserve an explicit
    # Kome-only override so changing this layout's background does not
    # recolour Classic.
    cfg.setdefault("background_light", "")
    cfg.setdefault("background_dark", "")
    # Older Kome profiles persisted the retired cream/ink paper defaults as
    # explicit overrides. Treat those exact legacy values as "inherit" so
    # they cannot replace Onigiri's #eeeeee / #171717 canvas.
    if str(cfg.get("background_light", "")).lower() == "#f6f3ec":
        cfg["background_light"] = ""
    if str(cfg.get("background_dark", "")).lower() == "#0b0c0f":
        cfg["background_dark"] = ""
    active = dark if onigiri_config.effective_night_mode(root) else light
    cfg["accent"] = active.get("--accent-color", "#0077c8")

    # Density is intentionally no longer a user-facing choice. Visibility and
    # the Active Cards palette remain configurable, with these defaults also
    # covering profiles created before those controls existed.
    cfg["density"] = "comfortable"
    for key in (
        "sidebar_hero", "sidebar_donut", "sidebar_tasks", "sidebar_progress",
        "show_review_chart", "show_heatmap",
    ):
        cfg.setdefault(key, True)
    cfg.setdefault("advanced_stats", False)
    cfg["single_deck_hero"] = False
    return cfg


def _shared_palette_vars(cfg: Dict[str, Any]) -> str:
    """Variables consumed by tokens.css for both appearance modes."""
    defaults = {
        "light": {
            "bg": "#eeeeee", "inset": "#ffffff", "fg": "#212121",
            "subtle": "#757575", "border": "#e0e0e0", "accent": "#0077c8",
            "new": "#a3c5e8", "learn": "#e8a3a3", "review": "#a3e8b8",
        },
        "dark": {
            "bg": "#171717", "inset": "#2c2c2c", "fg": "#e0e0e0",
            "subtle": "#9e9e9e", "border": "#424242", "accent": "#0077c8",
            "new": "#68a0d9", "learn": "#d96868", "review": "#68d98a",
        },
    }
    declarations = []
    for mode in ("light", "dark"):
        palette = cfg.get(f"_palette_{mode}", {})
        palette = palette if isinstance(palette, dict) else {}
        mapping = {
            "bg": "--bg",
            "inset": "--canvas-inset",
            "fg": "--fg",
            "subtle": "--fg-subtle",
            "border": "--border",
            "accent": "--accent-color",
            "new": "--new-count-bubble-bg",
            "learn": "--learn-count-bubble-bg",
            "review": "--review-count-bubble-bg",
        }
        for name, token in mapping.items():
            value = palette.get(token) or defaults[mode][name]
            if name in ("new", "learn", "review"):
                value = visible_color(value, palette.get("--bg", defaults[mode]["bg"]), 3)
            declarations.append(f"--rf-{mode}-{name}:{value};")
    # Per-mode aliases keep dashboard and status colors in the shared theme.
    for mode in ("light", "dark"):
        palette = cfg.get(f"_palette_{mode}", {})
        accent = palette.get("--accent-color", "#0077c8")
        active = cfg.get("active_cards_colors", {}) or {}
        active_tokens = {
            "new": "--new-count-bubble-bg", "learning": "--learn-count-bubble-bg",
            "relearning": "--learn-count-bubble-bg", "young": "--review-count-bubble-bg",
            "mature": "--accent-color",
        }
        for name, token in active_tokens.items():
            declarations.append(f"--rf-{mode}-active-{name}:{active.get(name) or palette.get(token) or accent};")
        for name, key, token in (
            ("heatmap", "heatmap_color", "--heatmap-color"),
            ("weekly-reviews", "weekly_reviews_color", "--accent-color"),
            ("progress", "progress_color", "--accent-color"),
        ):
            value = cfg.get(key) or palette.get(token) or accent
            declarations.append(f"--rf-{mode}-{name}-color:{value};")
    return "".join(declarations)


def _clamped_percent(value: Any, default: float) -> float:
    """Return a settings percentage constrained to the CSS-safe 0..100 range."""
    try:
        return max(0.0, min(100.0, float(value)))
    except (TypeError, ValueError):
        return default


def _surface_effect_vars(cfg: Dict[str, Any]) -> tuple[str, bool]:
    """CSS variables for the optional dashboard wallpaper and its surfaces."""
    from . import colors as _colors

    effects = cfg.get("surface_effects", {})
    effects = effects if isinstance(effects, dict) else {}
    declarations = []
    for mode in ("light", "dark"):
        sidebar_bg = _colors.hex_ok(cfg.get(f"sidebar_background_{mode}"))
        if sidebar_bg:
            declarations.append(f"--rf-sidebar-{mode}-bg:{sidebar_bg};")
    for surface in ("sidebar", "decks", "widgets"):
        values = effects.get(surface, {})
        values = values if isinstance(values, dict) else {}
        opacity = _clamped_percent(values.get("opacity", 100), 100)
        blur = _clamped_percent(values.get("blur", 0), 0)
        # Backdrop blur cannot be seen through a fully opaque fill. As blur
        # intensity rises, reserve enough translucency for the wallpaper to
        # remain part of the sampled backdrop; a lower explicit opacity still
        # wins unchanged.
        visible_opacity = min(opacity, 100 - blur * 0.3)
        declarations.append(
            f"--rf-{surface}-opacity:{visible_opacity:g}%;"
        )
        # The UI expresses blur as an intensity percentage. Twenty-four pixels
        # at 100% remains legible while still producing a strong glass effect.
        blur_px = blur * 0.24
        declarations.append(f"--rf-{surface}-blur:{blur_px:g}px;")
        declarations.append(
            f"--rf-{surface}-backdrop:{f'blur({blur_px:g}px)' if blur_px > 0 else 'none'};"
        )

    raw_name = str(cfg.get("background_image", "") or "").strip()
    filename = os.path.basename(raw_name)
    has_image = bool(filename and filename == raw_name)
    if has_image:
        url = (
            f"/_addons/{ADDON_PACKAGE}/user_files/main_bg/"
            f"{quote(filename, safe='')}"
        )
        declarations.append(f'--rf-background-image:url("{url}");')
    else:
        declarations.append("--rf-background-image:none;")
    return "".join(declarations), has_image


def is_enabled() -> bool:
    """Whether Onigiri currently delegates its main menu to Kome."""
    try:
        from ..core import config as onigiri_config

        return onigiri_config.get_config_readonly().get(
            "onigiri_ui_theme", "classic"
        ) == "things3"
    except Exception:
        return False


def _is_internal_ready_deck(name: Any) -> bool:
    """Keep Ready-to-go working decks out of Kome deck surfaces."""
    try:
        from ..study_tools import ready_to_go

        return ready_to_go.is_internal_deck_name(name)
    except Exception:
        return False


def _ready_to_go_enabled() -> bool:
    try:
        from ..study_tools import ready_to_go

        return ready_to_go.is_enabled()
    except Exception:
        return True


def _hero_mode(cfg: Optional[Dict[str, Any]] = None, tree=None) -> bool:
    """True when the home page should show the single-deck hero: the user
    has exactly one top-level deck AND hasn't switched the hero off."""
    cfg = cfg if cfg is not None else _config()
    if not cfg.get("single_deck_hero", True):
        return False
    try:
        return _top_decks_count(tree=tree) == 1
    except Exception:
        return False


def _background_rules(cfg: Dict[str, Any]) -> str:
    """CSS rule blocks that swap the page paper (and the derived panel /
    Anki --canvas tokens) for the user's background overrides. Emits
    nothing while both settings are blank, so the default paper is
    untouched."""
    from . import colors as _colors
    out = ""
    light = _colors.background_override(cfg, dark=False)
    if light:
        paper, panel = light
        decl = (
            f"--rf-paper:{paper}!important;--rf-panel:{panel}!important;"
            f"--rf-bg:{paper}!important;--canvas:{paper}!important;"
            f"--canvas-elevated:{panel}!important;--canvas-inset:{paper}!important;"
        )
        out += (
            f":root[data-rf-theme=\"light\"]{{{decl}}}"
            f"@media (prefers-color-scheme:light)"
            f"{{:root:not([data-rf-theme=\"dark\"]){{{decl}}}}}"
        )
    dark = _colors.background_override(cfg, dark=True)
    if dark:
        paper, panel = dark
        decl = (
            f"--rf-paper:{paper}!important;--rf-panel:{panel}!important;"
            f"--rf-bg:{paper}!important;--canvas:{paper}!important;"
            f"--canvas-elevated:{panel}!important;--canvas-inset:{paper}!important;"
        )
        out += (
            f":root[data-rf-theme=\"dark\"]{{{decl}}}"
            f"@media (prefers-color-scheme:dark)"
            f"{{:root:not([data-rf-theme=\"light\"]){{{decl}}}}}"
        )
    return out


def _js_opts(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Feature flags handed to the page scripts as `window.__baOpts`.
    Every key mirrors a Settings toggle; the JS treats a missing key as
    "on" so older payloads keep working."""
    startup = str(cfg.get("deck_tree_startup", "remember") or "remember")
    if startup not in ("remember", "expanded", "collapsed"):
        startup = "remember"
    return {
        "assetBase": f"{WEB}/icons",
        "cmdk": bool(cfg.get("cmdk", True)),
        "skipOverview": bool(cfg.get("skip_overview", True)),
        "deckList": {
            "startup": startup,
            "dragMove": bool(cfg.get("deck_drag_move", True)),
            "singleHero": bool(cfg.get("single_deck_hero", True)),
        },
        "sidebar": {
            "hero": bool(cfg.get("sidebar_hero", True)),
            "heroStat": cfg.get("sidebar_hero_stat", "due")
                if cfg.get("sidebar_hero_stat") in ("due", "new", "learn")
                else "due",
            "ready": _ready_to_go_enabled(),
            "donut": bool(cfg.get("sidebar_donut", True)),
            "tasks": bool(cfg.get("sidebar_tasks", True)),
            "progress": bool(cfg.get("sidebar_progress", True)),
        },
        "reviewer": {
            "clickToReveal": bool(cfg.get("click_to_reveal", True)),
            "pressFeedback": bool(cfg.get("press_feedback", True)),
            "cardStyling": bool(cfg.get("reviewer_card_styling", True)),
            "answerButtons": str(cfg.get("reviewer_answer_buttons", "intervals")),
            "progress": bool(cfg.get("show_progress", True)),
        },
    }


# Fixed-palette heatmaps. Four shades, low intensity → high.
# Dark-mode set: eyeballed against the dark canvas (#171717).
# Light-mode set: eyeballed against the cream canvas (#f6f3ec) — the
# dark sets render as harsh blobs in light mode, so each palette gets
# its own light ramp running from pale-tinted to saturated.
_HEATMAP_DARK: Dict[str, list] = {
    "green":  ["#0e4429", "#006d32", "#26a641", "#39d353"],
    "teal":   ["#0c4747", "#0d7d76", "#14b8a6", "#5eead4"],
    "violet": ["#3b1670", "#6b2da3", "#9656ce", "#c896ec"],
    "rose":   ["#5c1024", "#8c1338", "#cf2553", "#f43f5e"],
    "amber":  ["#5a3a06", "#a87212", "#e09524", "#f7c149"],
}
_HEATMAP_LIGHT: Dict[str, list] = {
    "green":  ["#cdebd4", "#84d18b", "#3aa552", "#1a6c2e"],
    "teal":   ["#cdebe7", "#86d3c8", "#22a89a", "#0e6b62"],
    "violet": ["#e5ddf6", "#bba6e2", "#7c52d6", "#3f1f8a"],
    "rose":   ["#fbd9df", "#f29eaa", "#dc3a59", "#7a1230"],
    "amber":  ["#fde6b6", "#f1c46c", "#cf8418", "#7a4708"],
}


def _shades_from_accent(accent: str, bg: tuple) -> list:
    """Blend the accent toward a background color at four ratios.
    Level 4 is the full accent; lower levels are progressively desaturated
    toward the canvas tint."""
    try:
        r = int(accent[1:3], 16)
        g = int(accent[3:5], 16)
        b = int(accent[5:7], 16)
    except Exception:
        r, g, b = 108, 140, 255  # default accent
    out = []
    for ratio in (0.22, 0.45, 0.72, 1.0):
        nr = int(bg[0] + (r - bg[0]) * ratio)
        ng = int(bg[1] + (g - bg[1]) * ratio)
        nb = int(bg[2] + (b - bg[2]) * ratio)
        out.append(f"#{nr:02x}{ng:02x}{nb:02x}")
    return out


def _heatmap_palette_decl(
    choice: str,
    accent: str,
    light_accent: Optional[str] = None,
    dark_accent: Optional[str] = None,
) -> str:
    """CSS rule block (not a single declaration list) that paints the
    heatmap cells per palette + theme. Emits two rule blocks — one for
    each of dark and light — plus a @media block so the heatmap follows
    the OS appearance when the theme is set to "system"."""
    if choice in _HEATMAP_DARK:
        dark = _HEATMAP_DARK[choice]
        light = _HEATMAP_LIGHT[choice]
    else:
        dark = _shades_from_accent(dark_accent or accent, bg=(12, 14, 22))
        light = _shades_from_accent(light_accent or accent, bg=(246, 243, 236))
    d1, d2, d3, d4 = dark
    l1, l2, l3, l4 = light
    # The !important wins over theme.css's per-theme defaults. We emit a
    # CSS rule block here (separate from the page's main injection) so the
    # selectors can target dark/light themes independently.
    return (
        f":root,:root[data-rf-theme=\"dark\"]"
        f"{{--rf-hm-l1:{d1}!important;--rf-hm-l2:{d2}!important;"
        f"--rf-hm-l3:{d3}!important;--rf-hm-l4:{d4}!important;}}"
        f":root[data-rf-theme=\"light\"]"
        f"{{--rf-hm-l1:{l1}!important;--rf-hm-l2:{l2}!important;"
        f"--rf-hm-l3:{l3}!important;--rf-hm-l4:{l4}!important;}}"
        f"@media (prefers-color-scheme:light)"
        f"{{:root:not([data-rf-theme=\"dark\"])"
        f"{{--rf-hm-l1:{l1}!important;--rf-hm-l2:{l2}!important;"
        f"--rf-hm-l3:{l3}!important;--rf-hm-l4:{l4}!important;}}}}"
    )


def _is(context: Any, cls: Any) -> bool:
    return bool(cls) and isinstance(context, cls)


# --------------------------------------------------------------------------- #
# Theme + asset injection
# --------------------------------------------------------------------------- #
def on_webview_will_set_content(web_content: WebContent, context: Optional[Any]) -> None:
    is_editor = isinstance(context, Editor)
    themed = (
        isinstance(context, (DeckBrowser, Overview, Reviewer))
        or _is(context, _ToolbarCtx)
        or _is(context, _BottomCtx)
        or _is(context, _ReviewerBottomCtx)
        or _is(context, _DeckBrowserBottomCtx)
        or is_editor
    )
    if not themed:
        return

    cfg = _config()
    accent = cfg.get("accent", "#0077c8")
    theme_pref = cfg.get("theme", "system")  # "system" | "light" | "dark"
    density = cfg.get("density", "comfortable")
    card_width_choice = cfg.get("reviewer_card_width", "medium")
    font_size_choice = cfg.get("reviewer_font_size", "medium")
    # User-supplied display fonts are prepended to the existing stacks.
    # When Kome's own font_sans is unset, follow Onigiri's shared main font
    # selection (if the user changed it from the default Allo Variable stack) so
    # Fonts settings apply across Kome's main menu, sidebar, and overview too.
    serif_user = (cfg.get("font_serif") or "").strip()
    sans_user = (cfg.get("font_sans") or "").strip()
    extra_font_faces = ""
    if not sans_user:
        try:
            from ..core import config as _onigiri_cfg
            from ..ui_kit.fonts import FONTS as _ONIGIRI_FONTS, get_all_fonts as _get_all_fonts

            main_key = _onigiri_cfg.get_collection_config("onigiri_font_main", "system") or "system"
            if main_key != "system":
                fonts_map = (
                    _ONIGIRI_FONTS
                    if main_key in _ONIGIRI_FONTS
                    else _get_all_fonts(os.path.dirname(os.path.dirname(__file__)))
                )
                font_info = fonts_map.get(main_key)
                if font_info and font_info.get("family"):
                    escaped_fam = str(font_info["family"]).replace("\\", "\\\\").replace("'", "\\'")
                    sans_user = f"'{escaped_fam}'"
                    if font_info.get("file"):
                        encoded_file = quote(str(font_info["file"]), safe="")
                        subdir = "user_files/fonts" if font_info.get("user") else "system_files/fonts/system_fonts"
                        extra_font_faces = (
                            f"@font-face{{font-family:'{escaped_fam}';"
                            f"src:url('/_addons/{ADDON_PACKAGE}/{subdir}/{encoded_file}');}}"
                        )
        except Exception:
            pass
    serif_decl = f"--rf-serif:{serif_user}, ui-serif, 'New York', Georgia, serif;" \
        if serif_user else ""
    sans_decl = f"--rf-sans:{sans_user}, ui-sans-serif, -apple-system, system-ui, sans-serif;" \
        if sans_user else ""

    # Reviewer geometry — variables surface in reviewer.css.
    width_map = {"narrow": "640px", "medium": "780px", "wide": "920px",
                 "full": "100%"}
    # Sizes tuned for the reviewer rebuild's reading column.
    fontsize_map = {"small": "22px", "medium": "28px", "large": "34px",
                    "x-large": "40px"}
    # Chrome (header + bottom buttons) scales with the same setting so the
    # whole reviewer surface grows together. Multipliers track the card
    # font-size ratios above (22/28/34/40 → 0.85/1.0/1.25/1.5) so chrome
    # grows enough to stay in proportion with the larger card text.
    chrome_scale_map = {"small": "0.85", "medium": "1", "large": "1.25",
                        "x-large": "1.5"}
    card_width = width_map.get(card_width_choice, "780px")
    card_font_size = fontsize_map.get(font_size_choice, "28px")
    chrome_scale = chrome_scale_map.get(font_size_choice, "1")
    reviewer_decl = (
        f"--rf-card-max-width:{card_width};"
        f"--rf-card-font-size:{card_font_size};"
        f"--rf-chrome-scale:{chrome_scale};"
    )
    surface_decl, has_background_image = _surface_effect_vars(cfg)

    # Heatmap palette — emits its own rule block (light + dark variants),
    # so its rules can stand outside the single-rule injection below.
    # `_config()` resolves the active shared-palette accent into ``accent``.
    # There is no local ``active`` palette in this hook, so use that resolved
    # value when the optional Kome-specific heatmap color is unset.
    heatmap_color = cfg.get("heatmap_color") or accent
    hm_rules = _heatmap_palette_decl(
        "accent",
        heatmap_color,
        light_accent=heatmap_color,
        dark_accent=heatmap_color,
    )
    # tokens.css derives --accent from --rf-accent; inject the latter here.
    # `data-rf-theme` on <html> forces light/dark over the system @media.
    # `data-rf-density` lets theme.css tighten or loosen spacing.
    extras = "<script>(function(){var d=document.documentElement;"
    if theme_pref in ("light", "dark"):
        extras += f"d.dataset.rfTheme='{theme_pref}';"
    extras += f"d.dataset.rfDensity='{density}';"
    if isinstance(context, DeckBrowser) and has_background_image:
        extras += "d.dataset.rfBackground='image';"
    if isinstance(context, Reviewer):
        # "native" hands the card's typography/colours back to the note
        # type; reviewer.css gates every content-affecting rule on it.
        if not cfg.get("reviewer_card_styling", True):
            extras += "d.dataset.rfCardstyle='native';"
        if cfg.get("reviewer_answer_buttons", "intervals") == "native":
            extras += "d.dataset.rfEase='native';"
    extras += "})();</script>"
    # Feature flags read by the page scripts (deck list, reviewer, sidebar).
    import json as _json
    opts_js = (
        "<script>window.__baOpts=" + _json.dumps(_js_opts(cfg)) + ";</script>"
    )

    dir_script = web_direction_script() if not isinstance(context, Reviewer) else ""
    web_content.head += (
        f"<style>{extra_font_faces}:root,.night-mode,body{{"
        f"--rf-accent:{accent};"
        f"{_shared_palette_vars(cfg)}{surface_decl}"
        f"{serif_decl}{sans_decl}{reviewer_decl}"
        f"}}{_background_rules(cfg)}{hm_rules}</style>"
        + extras + opts_js + dir_script + web_localization_script()
    )
    web_content.css.append(f"{WEB}/tokens.css")

    if isinstance(context, (DeckBrowser, Overview)):
        # The transparent macOS title bar lets the traffic lights float above
        # the page. Reserve their height plus the sidebar's normal top padding
        # so Due Today never crowds the window controls.
        try:
            from ..integrations import mac_titlebar as _mac_titlebar

            web_content.head += _mac_titlebar.inset_css("things3")
        except Exception:
            pass

    if isinstance(context, (DeckBrowser, Overview, Reviewer)):
        # theme.css defines the --rf-* design tokens used by reviewer.css
        # (back button, answer divider, progress strip), so the reviewer
        # needs it too — otherwise it falls back to hardcoded dark colors
        # even in light mode. The heavy homepage layout in theme.css is
        # scoped to .ba-home / .ba-over and won't touch the reviewer.
        web_content.css.append(f"{WEB}/theme.css")
        # Cmd-K palette is available on every themed surface (deck browser,
        # overview, reviewer). cmdk.js owns the hotkey and the overlay DOM;
        # the matching Python search backend lives in cmdk.py.
        if cfg.get("cmdk", True):
            web_content.css.append(f"{WEB}/cmdk.css")
            web_content.js.append(f"{WEB}/cmdk.js")
    if isinstance(context, DeckBrowser):
        web_content.css.append(f"{WEB}/heatmap.css")
        web_content.js.append(f"{WEB}/heatmap.js")
        if cfg.get("advanced_stats", False):
            # A Kome-native dashboard: local CSS/JS only, with data supplied
            # by the bundled kome_stats analysis engine. No Qt dialog,
            # browser chrome, CDN, or Anki-owned controls are mounted.
            web_content.css.append(f"{WEB}/advanced-stats.css")
            web_content.js.append(f"{WEB}/advanced-stats.js")
        # Reuse Classic's deck-icon chooser verbatim. Its commands and
        # collection-backed storage already belong to Onigiri's root webview
        # handler; Kome only needs to load the same modal frontend.
        from ..rendering import webview_handlers as _webview_handlers

        web_content.head += _webview_handlers.webview_strings_script()
        web_content.head += f'<script src="{ROOT_WEB}/icon_modal.js"></script>'
        web_content.head += (
            "<script>window.__baDeckIconBase="
            + _json.dumps(
                f"/_addons/{ADDON_PACKAGE}/system_files/system_icons/"
                "unavailable_for_users"
            )
            + ";</script>"
        )
        # homedeck.js replaces Anki's table with the shared deck list.
        web_content.css.append(f"{WEB}/decklist.css")
        web_content.js.append(f"{WEB}/decklist.js")
        web_content.js.append(f"{WEB}/homedeck.js")
        # Runs after homedeck.js has mounted the replacement deck list. This
        # removes widgets appended by later DeckBrowserContent hooks and keeps
        # watching for asynchronously mounted widgets.
        web_content.js.append(f"{WEB}/homefilter.js")
        # The native table is hidden even when the sidebar is disabled.
        # Always supply the full tree for __adDeckList.render().
        shared_tree = None
        try:
            shared_tree = getattr(getattr(context, "_render_data", None), "tree", None)
            if shared_tree is None:
                shared_tree = mw.col.sched.deck_due_tree()
        except Exception:
            shared_tree = None
        try:
            tree_payload = _full_deck_tree_payload(tree=shared_tree)
            web_content.head += (
                "<script>window.__baDeckTree = "
                + _json.dumps(tree_payload) + ";</script>"
            )
        except Exception:
            pass
        # Tag the deck browser's <center> so theme.css can scope the heavy
        # homepage layout to it alone — the Overview shares this stylesheet
        # and must keep its own simple layout (just palette + type).
        # Add `ba-single` when there's only one top-level deck so the hero
        # composition can take over from the (now-hidden) table.
        try:
            klass = "ba-home" + (
                " ba-single" if _hero_mode(cfg, tree=shared_tree) else " ba-multi"
            )
            web_content.body = web_content.body.replace(
                "<center>", f'<center class="{klass}">', 1
            )
        except Exception:
            pass
    else:
        shared_tree = None
    if isinstance(context, Overview):
        # Scope Overview's <center> so theme.css can give it its own layout.
        try:
            web_content.body = web_content.body.replace(
                "<center>", '<center class="ba-over">', 1
            )
        except Exception:
            pass
    # Sidebar nav — deck browser + overview only. The reviewer gets full
    # focus (no sidebar) so the card area isn't competing with chrome.
    if cfg.get("sidebar_nav", True) and isinstance(
        context, (DeckBrowser, Overview)
    ):
        web_content.css.append(f"{WEB}/logo.css")
        web_content.css.append(f"{WEB}/sidebar.css")
        web_content.css.append(f"{WEB}/deckopts.css")
        web_content.js.append(f"{WEB}/sidebar.js")
        web_content.js.append(f"{WEB}/deckopts.js")
        # Embed the standing data in <head> as a global so sidebar.js reads
        # it synchronously on its first run.
        try:
            import json as _json
            payload = _build_standing_payload(tree=shared_tree)
            web_content.head += (
                "<script>window.__baStandingData = "
                + _json.dumps(payload) + ";</script>"
            )
        except Exception:
            pass
        # Same bootstrap pattern for the tasks checklist.
        try:
            import json as _json
            web_content.head += (
                "<script>window.__baTasksData = "
                + _json.dumps(_tasks_get()) + ";</script>"
            )
        except Exception:
            pass
    # Floating Settings cog — only when the sidebar is OFF on the homepage.
    no_side = not cfg.get("sidebar_nav", True)
    if no_side and isinstance(context, (DeckBrowser, Overview)):
        web_content.css.append(f"{WEB}/sidebar.css")  # for .ba-cog
        web_content.body = (
            '<button class="ba-cog" onclick="pycmd(\'ba:settings\')" '
            'title="Anki Design settings">⚙</button>' + web_content.body
        )
    # Reviewer header — deck name (with built-in back link) on the left,
    # position counter on the right. Replaces the floating "Decks" button.
    # We also append the ease selector so we can drop the bottom-toolbar
    # webview entirely. Idempotent: if the previous webview content
    # already has our header/ease (e.g., Anki recycles the body for the
    # answer-state render), we skip to avoid stacking duplicates.
    if isinstance(context, Reviewer) and "ba-rv-head" not in web_content.body:
        try:
            head_html = _reviewer_header_html()
        except Exception:
            head_html = ""
        ease_html = ""
        if cfg.get("reviewer_answer_buttons", "intervals") != "native":
            try:
                ease_html = _reviewer_ease_html()
            except Exception:
                ease_html = ""
        web_content.body = head_html + web_content.body + ease_html
    if _is(context, _ToolbarCtx):
        web_content.css.append(f"{WEB}/toolbar.css")
    # Reviewer's bottom bar (Show Answer, Edit, More, answer buttons) lives
    # in `ReviewerBottomBar` — NOT the generic BottomToolbar (that's the
    # deck-browser/overview strip we hide). Style only the reviewer bottom.
    if _is(context, _ReviewerBottomCtx):
        web_content.css.append(f"{WEB}/reviewer-bottom.css")
    # reviewer.css always loads on the reviewer — it owns the back button,
    # answer divider, card chrome, AND the progress strip styling.
    # reviewer.js also always loads: it drives the ease selector, click-to-
    # reveal, inline edit mode, and answer-reveal animation, none of which
    # are specific to the progress bar. show_progress is instead passed
    # into reviewer.js as window.__baOpts.reviewer.progress, and gates
    # ONLY the progress-bar element inside it — turning the bar off no
    # longer silently disables everything else reviewer.js does.
    if isinstance(context, Reviewer):
        web_content.css.append(f"{WEB}/reviewer.css")
        web_content.js.append(f"{WEB}/reviewer.js")
    if is_editor:
        # Only style the editor in ADD_CARDS mode — the same Editor is used
        # by Browser and Edit-Current; we don't want to overwrite their
        # chrome here. Anki's CSP blocks inline <script> in the editor page,
        # so the mode AND theme are communicated via a meta tag in the head
        # that addcard.js reads (avoiding inline-script CSP). Inline <style>
        # IS allowed and runs synchronously before first paint, so we use it
        # to suppress the open-time FOUC: the body starts at opacity 0 on a
        # paper-colored canvas, then addcard.js fades it back in once the
        # toolbar/field/tags settle. Without this, the user sees Anki's
        # default editor briefly, then ours, then JS reshuffling tags and
        # the gear into place — reads as a stack of flashes.
        em = getattr(context, "editorMode", None)
        if em == EditorMode.ADD_CARDS and cfg.get("restyle_addcard", True):
            theme_safe = theme_pref if theme_pref in ("light", "dark") else ""
            # Resolve the actual paper color once, in Python — even when
            # theme_pref is "system" — so the inline <style> can emit a
            # single concrete bg color. If we instead used a CSS media
            # query keyed to prefers-color-scheme, the bg would flip
            # mid-load on system=dark + addon=light (because data-rf-theme
            # isn't set until addcard.js runs), which itself reads as a
            # flash. One concrete color = no flip.
            try:
                from . import addcard as _addcard
                _pal, _ = _addcard._resolve_palette()
                paper_color = _pal["paper"]
            except Exception:
                paper_color = "#eeeeee"
            web_content.head += (
                "<style>"
                # !important: Anki's editor.css loads after our inline
                # style and sets `body { background-color: var(--bs-body-bg) }`
                # which resolves to a near-white in light mode (the default
                # Bootstrap palette). Without !important Anki wins on source
                # order and the page flashes white before our addcard.css
                # eventually overrides body bg. !important here makes the
                # paper bg stick from first paint.
                f"html,body{{background:{paper_color}!important}}"
                "body{opacity:0;transition:opacity 220ms ease}"
                "html[data-ba-ready] body{opacity:1}"
                "</style>"
                f'<meta name="ba-editor-mode" content="add">'
                f'<meta name="ba-theme" content="{theme_safe}">'
            )
            web_content.css.append(f"{WEB}/addcard.css")
            web_content.js.append(f"{WEB}/addcard.js")


def _standing(tree=None, counts=None) -> Dict[str, Any]:
    counts = counts if counts is not None else _counts_by_day()
    shift = _day_shift_seconds()
    today_idx = int((time.time() + shift) // 86400)
    streak = 0
    probe = today_idx if counts.get(today_idx, 0) > 0 else today_idx - 1
    while counts.get(probe, 0) > 0:
        streak += 1
        probe -= 1
    out: Dict[str, Any] = {
        "today": counts.get(today_idx, 0),
        "total": sum(counts.values()),
        "streak": streak,
        "new": None,
        "learn": None,
        "due": None,
    }
    try:
        if tree is None:
            tree = mw.col.sched.deck_due_tree()
        n = lr = rv = 0
        for c in getattr(tree, "children", []):
            n += int(getattr(c, "new_count", 0) or 0)
            lr += int(getattr(c, "learn_count", 0) or 0)
            rv += int(getattr(c, "review_count", 0) or 0)
        out["new"], out["learn"], out["due"] = n, lr, rv
    except Exception:
        pass
    return out




_CARD_STATE_CACHE: Dict[str, Any] = {"key": None, "value": None}
_COUNTS_BY_DAY_CACHE: Dict[str, Any] = {"key": None, "value": None}


def _revlog_cache_token() -> int:
    try:
        return int(mw.col.db.scalar("select coalesce(max(id), 0) from revlog") or 0)
    except Exception:
        return 0


def _card_state_counts() -> Dict[str, int]:
    """Bucket every non-suspended card into New / Learning / Relearning /
    Young / Mature — the same split Anki's own stats screen uses (a review
    card is "young" under a 21-day interval, "mature" at or above it).
    Used to drive the sidebar's active-cards donut."""
    out = {"new": 0, "learning": 0, "relearning": 0, "young": 0, "mature": 0}
    try:
        col = getattr(mw, "col", None)
        if col is None:
            return out
        cache_key = (id(col), getattr(col, "mod", 0), _revlog_cache_token())
        if _CARD_STATE_CACHE.get("key") == cache_key and _CARD_STATE_CACHE.get("value") is not None:
            return dict(_CARD_STATE_CACHE["value"])
        row = col.db.first(
            "select "
            "coalesce(sum(case when type = 0 then 1 else 0 end), 0), "
            "coalesce(sum(case when type = 1 then 1 else 0 end), 0), "
            "coalesce(sum(case when type = 3 then 1 else 0 end), 0), "
            "coalesce(sum(case when type = 2 and coalesce(ivl, 0) < 21 then 1 else 0 end), 0), "
            "coalesce(sum(case when type = 2 and coalesce(ivl, 0) >= 21 then 1 else 0 end), 0) "
            "from cards where queue != -1"
        )
        if row:
            out["new"] = int(row[0] or 0)
            out["learning"] = int(row[1] or 0)
            out["relearning"] = int(row[2] or 0)
            out["young"] = int(row[3] or 0)
            out["mature"] = int(row[4] or 0)
        _CARD_STATE_CACHE["key"] = cache_key
        _CARD_STATE_CACHE["value"] = dict(out)
    except Exception:
        pass
    return out


def _state_search_query(state: str) -> str:
    """Anki Browse search string for a donut state. Anki's search syntax
    has no dedicated relearning filter (learning + relearning share the
    same scheduler queue), so "relearning" is approximated as learning
    cards that have lapsed at least once — good enough for a click-through,
    not a precise reconstruction of the bucketing above."""
    return {
        "new": "is:new",
        "learning": "is:learn -is:suspended",
        "relearning": "is:learn prop:lapses>=1 -is:suspended",
        "young": "-is:new -is:learn -is:suspended prop:ivl<21",
        "mature": "-is:new -is:learn -is:suspended prop:ivl>=21",
    }.get(state, "")


# --------------------------------------------------------------------------- #
# Sidebar tasks — a tiny synced checklist (stored on the collection so it
# travels with AnkiWeb sync, same as deck config). Not tied to cards/notes;
# just freeform user checklist items shown in the sidebar.
# --------------------------------------------------------------------------- #
def _tasks_get() -> list:
    try:
        val = mw.col.get_config("ba_tasks", default=None)
        if isinstance(val, list):
            return val
    except Exception:
        pass
    try:
        val = mw.col.conf.get("ba_tasks")
        if isinstance(val, list):
            return val
    except Exception:
        pass
    return []


def _tasks_set(tasks: list) -> None:
    try:
        mw.col.set_config("ba_tasks", tasks)
        return
    except Exception:
        pass
    try:
        mw.col.conf["ba_tasks"] = tasks
        try:
            mw.col.set_modified()
        except Exception:
            try:
                mw.col.setMod()
            except Exception:
                pass
    except Exception:
        pass


def _task_new(text: str) -> Dict[str, Any]:
    import uuid as _uuid
    return {"id": _uuid.uuid4().hex[:8], "text": text.strip()[:200], "done": False}


def _push_sidebar_tasks() -> None:
    """Push the current task list into the sidebar (post-render updates —
    the initial render is bootstrapped via a <head> global, same pattern
    as standing data)."""
    try:
        tasks = _tasks_get()
    except Exception:
        return
    import json as _json
    js = f"window.__baSetTasks && window.__baSetTasks({_json.dumps(tasks)});"
    w = getattr(mw, "web", None)
    if w is not None:
        try:
            w.eval(js)
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Heatmap
# --------------------------------------------------------------------------- #
def _rollover_hour() -> int:
    try:
        return int(mw.col.get_preferences().scheduling.rollover)
    except Exception:
        try:
            return int(mw.col.conf.get("rollover", 4))
        except Exception:
            return 4


def _day_shift_seconds() -> int:
    """Offset so a `revlog.id` (ms, UTC) divided by a day lands on the
    correct local day, accounting for the user's day rollover hour."""
    if time.localtime().tm_isdst and time.daylight:
        offset = -time.altzone
    else:
        offset = -time.timezone
    return offset - _rollover_hour() * 3600


def _counts_by_day() -> Dict[int, int]:
    shift = _day_shift_seconds()
    col = getattr(mw, "col", None)
    cache_key = (id(col), shift, _revlog_cache_token())
    if _COUNTS_BY_DAY_CACHE.get("key") == cache_key and _COUNTS_BY_DAY_CACHE.get("value") is not None:
        return _COUNTS_BY_DAY_CACHE["value"]
    rows = mw.col.db.all(
        "select cast((id/1000 + ?) / 86400 as int) as d, count() "
        "from revlog group by d",
        shift,
    )
    result = {int(d): int(n) for d, n in rows}
    _COUNTS_BY_DAY_CACHE["key"] = cache_key
    _COUNTS_BY_DAY_CACHE["value"] = result
    return result


_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def _heatmap_level_fn(counts: Dict[int, int]):
    """Pick a bucketing algorithm based on the shape of the data, so the
    four shades stay visually varied across very different histories
    (uniform habit, gentle ramp, occasional cram days, long-tail outliers).

    The chosen strategy depends on:
      • # of distinct nonzero values (tiny histories get a direct mapping)
      • peak / median ratio (skewness)
      • peak / p95 ratio (outlier severity)
    """
    nonzero = sorted(c for c in counts.values() if c > 0)
    if not nonzero:
        return lambda n: 0

    uniq = sorted(set(nonzero))
    # Few distinct values → map each one directly to a shade. Avoids the
    # awkwardness of bucketing 4 values into 4 buckets via arithmetic.
    if len(uniq) <= 4:
        direct = {v: i + 1 for i, v in enumerate(uniq)}
        return lambda n: direct.get(n, 0) if n > 0 else 0

    def pct(p: float) -> int:
        # Nearest-rank percentile; safe for short lists.
        i = max(0, min(len(nonzero) - 1, int(round(p * (len(nonzero) - 1)))))
        return nonzero[i]

    peak = nonzero[-1]
    median = pct(0.5) or 1
    p95 = pct(0.95) or 1
    skew = peak / median
    outlier = peak / p95

    # Outlier-dominated (a few cram days dwarf the rest): quantile buckets
    # so the outliers can't squash everyone else into L1.
    if outlier > 3 and len(nonzero) >= 8:
        q1, q2, q3 = pct(0.25), pct(0.5), pct(0.75)
        def level_q(n: int) -> int:
            if n <= 0: return 0
            if n <= q1: return 1
            if n <= q2: return 2
            if n <= q3: return 3
            return 4
        return level_q

    # Heavy skew without runaway outliers: log compresses the long tail.
    if skew > 10:
        log_peak = math.log1p(peak) or 1.0
        return lambda n: 0 if n <= 0 else min(4, 1 + int(math.log1p(n) * 4 / log_peak))

    # Moderate skew: sqrt is gentler than log, keeps mid-range readable.
    if skew > 3:
        sqrt_peak = math.sqrt(peak) or 1.0
        return lambda n: 0 if n <= 0 else min(4, 1 + int(math.sqrt(n) * 4 / sqrt_peak))

    # Tight distribution: plain linear is enough.
    return lambda n: 0 if n <= 0 else min(4, 1 + int(n * 4 / (peak + 0.0001)))


def build_heatmap_html(weeks: int = 53) -> str:
    col = mw.col
    if not col:
        return ""

    from aqt.qt import QLocale
    locale = current_locale()
    months = [locale.monthName(month, QLocale.FormatType.ShortFormat) for month in range(1, 13)]
    weekdays = [locale.dayName(day, QLocale.FormatType.ShortFormat) for day in (7, 1, 2, 3, 4, 5, 6)]
    weeks = max(8, min(260, int(weeks or 53)))
    counts = _counts_by_day()
    shift = _day_shift_seconds()
    today_idx = int((time.time() + shift) // 86400)
    today_date = datetime.date.today()

    def date_for(idx: int) -> datetime.date:
        return today_date - datetime.timedelta(days=today_idx - idx)

    def dow(idx: int) -> int:  # 0 = Sunday .. 6 = Saturday
        return (idx + 4) % 7

    # The heatmap and cumulative chart are one analytics pair, so both use
    # this exact configured window. Previously the heatmap silently expanded
    # to all history while the chart showed 90 days, making their totals and
    # shapes impossible to compare.
    start_idx = today_idx - (weeks * 7 - 1)
    grid_start = start_idx - dow(start_idx)  # back up to a Sunday

    visible_counts = {
        idx: count
        for idx, count in counts.items()
        if start_idx <= idx <= today_idx
    }
    nonzero = [c for c in visible_counts.values() if c > 0]
    peak = max(nonzero) if nonzero else 1
    level = _heatmap_level_fn(visible_counts)

    columns = (today_idx - grid_start) // 7 + 1

    cells = []
    month_spans = []  # [label, span_in_columns]
    prev_month = None
    for w in range(columns):
        cd = date_for(grid_start + w * 7)  # the column's Sunday
        if cd.month != prev_month:
            month_spans.append([months[cd.month - 1], 1])
            prev_month = cd.month
        else:
            month_spans[-1][1] += 1

        col_cells = []
        for r in range(7):
            idx = grid_start + w * 7 + r
            if idx < start_idx or idx > today_idx:
                col_cells.append('<div class="rf-hm-cell rf-hm-empty"></div>')
                continue
            n = counts.get(idx, 0)
            d = date_for(idx)
            human = f"{weekdays[dow(idx)]}, {d.day} {months[d.month - 1]} {d.year}"
            if idx == today_idx:
                rel = tr("today")
            elif idx == today_idx - 1:
                rel = tr("hashi_yesterday")
            else:
                rel = ""
            is_peak = "1" if (n == peak and peak >= 8) else "0"
            col_cells.append(
                f'<div class="rf-hm-cell rf-hm-l{level(n)}" '
                f'data-count="{n}" data-human="{human}" '
                f'data-rel="{rel}" data-peak="{is_peak}"></div>'
            )
        cells.append('<div class="rf-hm-col">' + "".join(col_cells) + "</div>")

    # Only label months wide enough to fit the text without colliding.
    months_html = "".join(
        f'<span class="rf-hm-mon" style="width:{span * 14}px">'
        f'{label if span >= 4 else ""}</span>'
        for label, span in month_spans
    )
    weekdays_html = "".join(
        f'<span class="rf-hm-wd">{weekdays[i] if i in (1, 3, 5) else ""}</span>'
        for i in range(7)
    )

    total = sum(visible_counts.values())
    streak = 0
    probe = today_idx if counts.get(today_idx, 0) > 0 else today_idx - 1
    while counts.get(probe, 0) > 0:
        streak += 1
        probe -= 1
    today_n = counts.get(today_idx, 0)

    return f"""
    <div class="rf-heatmap">
      <div class="rf-hm-head">
        <span class="rf-hm-title">{html.escape(tr("kome_review_activity"))}</span>
        <span class="rf-hm-stats">
          <b>{today_n}</b> {html.escape(tr("today"))} &nbsp;·&nbsp;
          {html.escape(tr("kome_streak_days").format(n=streak))} &nbsp;·&nbsp;
          {html.escape(tr("kome_reviews_weeks").format(total=total, weeks=weeks))}
        </span>
      </div>
      <div class="rf-hm-body">
        <div class="rf-hm-wds">
          <span class="rf-hm-mon-spacer"></span>
          {weekdays_html}
        </div>
        <div class="rf-hm-scroll">
          <div class="rf-hm-months">{months_html}</div>
          <div class="rf-hm-grid">{''.join(cells)}</div>
        </div>
      </div>
    </div>
    """


def build_review_chart_html(days: int = 371) -> str:
    """Weekly review volume for the same period as the Kome heatmap."""
    days = max(14, min(260 * 7, int(days or 371)))
    try:
        counts = _counts_by_day()
        shift = _day_shift_seconds()
        today_idx = int((time.time() + shift) // 86400)
    except Exception:
        counts = {}
        today_idx = int(time.time() // 86400)

    start_idx = today_idx - (days - 1)

    def dow(idx: int) -> int:  # 0 = Sunday .. 6 = Saturday
        return (idx + 4) % 7

    # One chart point per heatmap column. Buckets use the same Sunday-to-
    # Saturday boundaries, including the partial first/current weeks, so a
    # spike in this chart corresponds directly to a dark heatmap column.
    grid_start = start_idx - dow(start_idx)
    columns = (today_idx - grid_start) // 7 + 1
    weekly = []
    for column in range(columns):
        sunday = grid_start + column * 7
        weekly.append(sum(
            max(0, int(counts.get(idx, 0) or 0))
            for idx in range(sunday, sunday + 7)
            if start_idx <= idx <= today_idx
        ))
    total = sum(weekly)

    width, height = 640.0, 150.0
    left, right, top, bottom = 12.0, 628.0, 22.0, 116.0
    peak = max(weekly, default=0) or 1
    points = []
    for index, value in enumerate(weekly):
        ratio = index / max(1, len(weekly) - 1)
        x = left + (right - left) * ratio
        y = bottom - (bottom - top) * (value / peak)
        points.append((x, y))
    if not points:
        points = [(left, bottom), (right, bottom)]
    line_path = " ".join(
        ("M" if index == 0 else "L") + f"{x:.1f},{y:.1f}"
        for index, (x, y) in enumerate(points)
    )
    area_path = (
        line_path
        + f" L{points[-1][0]:.1f},{bottom:.1f}"
        + f" L{points[0][0]:.1f},{bottom:.1f} Z"
    )
    start_date = datetime.date.today() - datetime.timedelta(days=days - 1)
    midpoint = start_date + datetime.timedelta(days=(days - 1) // 2)
    def short_date(value: datetime.date) -> str:
        from aqt.qt import QDate
        return current_locale().toString(QDate(value.year, value.month, value.day), "MMM d")

    labels = (short_date(start_date), short_date(midpoint),
              short_date(datetime.date.today()))
    return f"""
    <section class="ba-review-chart"
             aria-label="Weekly review counts over the last {days} days">
      <div class="ba-analytics-head">
        <span>{html.escape(tr("kome_weekly_reviews"))}</span>
        <strong>{total:,}<small> {html.escape(tr('lstats_total_short'))}</small></strong>
      </div>
      <svg class="ba-review-chart-svg" viewBox="0 0 {width:.0f} {height:.0f}"
           preserveAspectRatio="none" aria-hidden="true">
        <line x1="{left}" y1="{top}" x2="{right}" y2="{top}" class="ba-chart-grid" />
        <line x1="{left}" y1="{(top + bottom) / 2}"
              x2="{right}" y2="{(top + bottom) / 2}"
              class="ba-chart-grid" />
        <line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" class="ba-chart-grid" />
        <path d="{area_path}" class="ba-chart-area" />
        <path d="{line_path}" class="ba-chart-line" />
      </svg>
      <div class="ba-chart-labels">
        <span>{labels[0]}</span><span>{labels[1]}</span><span>{labels[2]}</span>
      </div>
    </section>
    """


def on_deck_browser_will_render_content(
    deck_browser: DeckBrowser, content: DeckBrowserContent
) -> None:
    cfg = _config()
    try:
        heatmap_weeks = int(cfg.get("heatmap_weeks", 53))
    except (TypeError, ValueError):
        heatmap_weeks = 53
    heatmap_weeks = max(8, min(260, heatmap_weeks))
    heatmap = ""
    if cfg.get("show_heatmap", True):
        try:
            heatmap = build_heatmap_html(heatmap_weeks)
        except Exception as e:
            heatmap = f"<!-- anki-design heatmap error: {e} -->"
    review_chart = ""
    if cfg.get("show_review_chart", True):
        review_chart = build_review_chart_html(heatmap_weeks * 7)
    analytics_parts = []
    if review_chart:
        analytics_parts.append(review_chart)
    if heatmap:
        analytics_parts.append(
            f'<section class="ba-heatmap-card">{heatmap}</section>'
        )
    single = " is-single" if len(analytics_parts) == 1 else ""
    analytics = (
        f'<div class="ba-analytics{single}">'
        + "".join(analytics_parts)
        + "</div>"
    )
    practice = (
        f'<section class="ba-practice">{analytics}</section>'
        if analytics_parts else ""
    )
    if cfg.get("advanced_stats", False):
        try:
            from . import advanced_stats

            advanced = advanced_stats.build_html()
        except Exception as exc:
            advanced = (
                '<section class="ba-advanced-stats" '
                f'data-error="{html.escape(str(exc))}" '
                'aria-label="Advanced study statistics"></section>'
            )
        # Keep one Kome-owned top-level node so homefilter.js can continue
        # rejecting late Classic/third-party widgets without touching this UI.
        if practice:
            practice = practice.rsplit("</section>", 1)[0] + advanced + "</section>"
        else:
            practice = f'<section class="ba-practice">{advanced}</section>'
    # Discard Classic/third-party cards from this slot. Kome renders only
    # the dashboard pieces above; homefilter.js catches late async additions.
    content.stats = practice


# --------------------------------------------------------------------------- #
# Native bottom strip: hide on the deck list (actions moved into the page),
# keep it everywhere else so the reviewer answer buttons / overview "Study"
# button are untouched.
# --------------------------------------------------------------------------- #
def _set_bottom_visible(visible: bool) -> None:
    bw = getattr(mw, "bottomWeb", None)
    if bw is None:
        return
    try:
        bw.setVisible(visible)
    except Exception:
        pass


def _update_title() -> None:
    # Anki sets "<profile> - Anki" late in profile load; collapse it to a
    # clean "Anki" (we re-assert it after render so ours wins that race).
    try:
        mw.setWindowTitle("Anki")
    except Exception:
        pass


def _mark_toolbar_state(state: Optional[str] = None) -> None:
    """Tag the toolbar <body> with the current screen so toolbar.css can
    highlight the active section (e.g. Decks on the deck list). The toolbar
    DOM survives state changes — only the content webview swaps — so a single
    eval sticks. Best-effort and fully guarded."""
    tw = getattr(mw, "toolbarWeb", None)
    if tw is None:
        return
    raw = state if state is not None else getattr(mw, "state", "")
    safe = "".join(ch for ch in str(raw) if ch.isalnum())
    try:
        tw.eval(
            "document.body && document.body.setAttribute("
            "'data-rf-state','%s');" % safe
        )
    except Exception:
        pass


def _post_render_fixups() -> None:
    if _config().get("hide_bottom_on_decks", True):
        _set_bottom_visible(False)
    _update_title()
    _mark_toolbar_state()
    _apply_chrome()
    # window.__baStandingData and window.__baTasksData were already embedded
    # synchronously in <head> by on_webview_will_set_content for this render;
    # pushing them again here only duplicates deck_due_tree() and revlog scans.
    _refresh_sync_status()


# --------------------------------------------------------------------------- #
# Sidebar nav — hide Anki's top toolbar webview and route `ba:*` pycmds.
# --------------------------------------------------------------------------- #
def _sidebar_on() -> bool:
    return bool(_config().get("sidebar_nav", True))


def _set_top_toolbar_visible(visible: bool) -> None:
    tw = getattr(mw, "toolbarWeb", None)
    if tw is None:
        return
    try:
        tw.setVisible(visible)
    except Exception:
        pass


def _apply_chrome() -> None:
    """Hide Anki's top toolbar webview when the sidebar is on. Anki re-shows
    it on state transitions, so we re-hide after each render."""
    _set_top_toolbar_visible(not _sidebar_on())


def _open_settings() -> None:
    """Open Onigiri's Themes page, which owns Kome configuration."""
    try:
        from ..settings_web.dialog import open_settings

        open_settings("themes", parent=mw)
    except Exception as e:
        try:
            from ..ui_kit.onigiri_notifications import notify_warning as showWarning
            showWarning(f"Onigiri Kome settings: {e}")
        except Exception:
            pass


def _on_js_message(handled, message, context):
    """Dispatch `ba:<cmd>` pycmds from our sidebar/settings. Filter hook:
    return (True, None) when we handle it."""
    if not isinstance(message, str):
        return handled
    # Anki's deck browser emits `open:<did>` when a deck is clicked, which
    # normally lands on the intermediate Overview page. Skip that and go
    # straight into studying — same target as the single-deck hero.
    if message.startswith("open:") and isinstance(context, DeckBrowser):
        if not _config().get("skip_overview", True):
            return handled  # let Anki open its overview page as usual
        tail = message.split(":", 1)[1]
        if tail.isdigit():
            try:
                _start_studying(int(tail))
            except Exception:
                return handled
            return (True, None)
        return handled
    if not message.startswith("ba:"):
        return handled
    cmd = message[3:]
    try:
        if cmd == "advanced-stats-reveal":
            if _config().get("advanced_stats", False):
                try:
                    from . import advanced_stats

                    advanced_stats.push_period()
                except Exception:
                    pass
            return (True, None)
        if cmd.startswith("advanced-stats-period:"):
            period = cmd[len("advanced-stats-period:"):]
            if _config().get("advanced_stats", False):
                try:
                    from . import advanced_stats

                    advanced_stats.push_period(period)
                except Exception:
                    pass
            return (True, None)
        if cmd.startswith("cmdk-search:"):
            try:
                from . import cmdk as _cmdk
                _cmdk.handle_search(cmd[len("cmdk-search:"):])
            except Exception:
                pass
            return (True, None)
        if cmd.startswith("cmdk-do:"):
            try:
                from . import cmdk as _cmdk
                _cmdk.handle_do(cmd[len("cmdk-do:"):])
            except Exception:
                pass
            return (True, None)
        if cmd == "cmdk-open":
            # open_from_outside picks the right host: reviewer.web during
            # review, the cmdk_overlay when an embed is active (so the
            # palette floats above it), mw.web otherwise.
            if not _config().get("cmdk", True):
                return (True, None)
            try:
                from . import cmdk as _cmdk
                _cmdk.open_from_outside("")
            except Exception:
                pass
            return (True, None)
        if cmd == "cmdk-closed":
            # The palette JS fires this on every close (Esc, click outside,
            # item commit). Hide the cmdk_overlay frame if it was the host;
            # a no-op when the palette was hosted in mw.web/reviewer.web.
            try:
                from . import cmdk_overlay
                cmdk_overlay.close()
            except Exception:
                pass
            return (True, None)
        if cmd == "embed-ready":
            # addcard.js fires this from reveal() once the editor body is
            # ready to fade in. We drop the anti-flash curtain that
            # open_inline put up, so the user transitions straight from
            # paper to faded-in editor with no intermediate state.
            try:
                from . import addcard_embed
                addcard_embed.drop_curtain()
            except Exception:
                pass
            return (True, None)
        if cmd.startswith("edit-save:"):
            payload = cmd[len("edit-save:"):]
            try:
                from . import editreviewer
                editreviewer.handle_edit_save(payload)
            except Exception:
                pass
            return (True, None)
        if cmd.startswith("edit-full"):
            # Either "edit-full" (no payload) or "edit-full:<json>".
            payload = ""
            if cmd.startswith("edit-full:"):
                payload = cmd[len("edit-full:"):]
            try:
                from . import editreviewer
                editreviewer.handle_edit_full(payload)
            except Exception:
                pass
            return (True, None)
        if cmd.startswith("edit-state:"):
            # JS enter/exit signal — toggles whether the reviewer's Qt
            # shortcuts are active. While editing they're disabled so the
            # user can type normally (including letters like e/m, plus
            # ⌘+Backspace which Anki normally maps to delete-note).
            on = cmd[len("edit-state:"):] == "on"
            try:
                from . import editreviewer
                editreviewer.set_edit_active(on)
            except Exception:
                pass
            return (True, None)
        if cmd.startswith("task-add:"):
            text = cmd[len("task-add:"):]
            try:
                from urllib.parse import unquote
                text = unquote(text)
            except Exception:
                pass
            text = (text or "").strip()
            if text:
                tasks = _tasks_get()
                tasks.append(_task_new(text))
                _tasks_set(tasks)
                _push_sidebar_tasks()
            return (True, None)
        if cmd.startswith("task-toggle:"):
            tid = cmd[len("task-toggle:"):]
            tasks = _tasks_get()
            for t in tasks:
                if t.get("id") == tid:
                    t["done"] = not t.get("done", False)
            _tasks_set(tasks)
            _push_sidebar_tasks()
            return (True, None)
        if cmd.startswith("task-remove:"):
            tid = cmd[len("task-remove:"):]
            tasks = [t for t in _tasks_get() if t.get("id") != tid]
            _tasks_set(tasks)
            _push_sidebar_tasks()
            return (True, None)
        if cmd.startswith("donut-open:"):
            state = cmd[len("donut-open:"):]
            query = _state_search_query(state)
            if query:
                _open_browse_with_query(query)
            return (True, None)
        if cmd.startswith("ready:"):
            from ..study_tools import ready_to_go

            ready_to_go.handle_command(cmd.split(":", 1)[1])
            return (True, None)
        if cmd == "decks":
            # Close Add, Browse or Stats to reveal the deck browser.
            # The embeds are overlays painted *on top
            # of* the deck browser — mw.state stays "deckBrowser" the
            # whole time. Calling moveToState while already in
            # deckBrowser state triggers a full re-render of the deck
            # list HTML (deckBrowser.show()), which reads as a
            # disorienting flash when switching tabs. Only move state
            # when we're actually somewhere else (reviewer, overview,
            # etc.).
            for mod in (
                "addcard_embed", "browse_embed", "stats_embed",
            ):
                try:
                    from importlib import import_module
                    import_module("." + mod, __name__).close_inline()
                except Exception:
                    pass
            if getattr(mw, "state", None) != "deckBrowser":
                mw.moveToState("deckBrowser")
        elif cmd == "add":
            # Open AddCards inside the main window (over the deck area, to
            # the right of the sidebar) — or Anki's own window when the
            # inline embed is switched off. Tear other embeds down first.
            for mod in ("browse_embed", "stats_embed"):
                try:
                    from importlib import import_module
                    import_module("." + mod, __name__).close_inline()
                except Exception:
                    pass
            _open_add()
        elif cmd == "browse":
            for mod in ("addcard_embed", "stats_embed"):
                try:
                    from importlib import import_module
                    import_module("." + mod, __name__).close_inline()
                except Exception:
                    pass
            _open_browse()
        elif cmd == "stats":
            for mod in ("addcard_embed", "browse_embed"):
                try:
                    from importlib import import_module
                    import_module("." + mod, __name__).close_inline()
                except Exception:
                    pass
            _open_stats()
        elif cmd == "sync":
            mw.on_sync_button_clicked()
        elif cmd == "settings":
            _open_settings()
        elif cmd == "website":
            try:
                from aqt.utils import openLink
                openLink("https://anki.design")
            except Exception:
                return handled
        elif cmd == "undo":
            try:
                mw.undo()
            except Exception:
                return handled
        elif cmd == "flag-cycle":
            # Cycle the current card's flag 0 → 1 → 2 → 3 → 4 → 0.
            try:
                rv = getattr(mw, "reviewer", None)
                if rv is None or getattr(rv, "card", None) is None:
                    return handled
                card = rv.card
                cur = int(card.user_flag())
                nxt = (cur + 1) % 5  # 0..4
                card.set_user_flag(nxt)
                # The card needs to be saved so the flag persists; the
                # reviewer's _showQuestion will re-pull on next render.
                try:
                    mw.col.update_card(card)
                except Exception:
                    pass
                _push_progress()
            except Exception:
                return handled
        elif cmd == "create":
            _focus_inline_new_deck()
        elif cmd == "create-fallback":
            _open_new_deck_dialog()
        elif cmd.startswith("create:"):
            _create_deck_inline(cmd.split(":", 1)[1])
        elif cmd == "import":
            mw.onImport()
        elif cmd.startswith("study:"):
            tail = cmd.split(":", 1)[1]
            if tail.isdigit():
                _start_studying(int(tail))
            else:
                return handled
        elif cmd == "prefs":
            # Same destination as ba:settings — route through the embed.
            try:
                _open_settings()
            except Exception:
                return handled
        elif cmd.startswith("deck:"):
            # Items from our custom deck-options menu (web/deckopts.js).
            # Format: deck:<action>:<did>[:<arg>]
            parts = cmd.split(":", 3)
            if len(parts) < 3 or not parts[2].isdigit():
                return handled
            action = parts[1]
            did = int(parts[2])
            extra = parts[3] if len(parts) >= 4 else None
            db = getattr(mw, "deckBrowser", None)
            try:
                if action == "rename" and db is not None:
                    db._rename(did)  # type: ignore[attr-defined]
                elif action == "rename-to" and extra is not None:
                    _rename_deck_inline(did, extra)
                elif action == "collapse":
                    _set_deck_collapsed(did, extra)
                elif action == "reparent" and extra is not None:
                    _reparent_deck(did, extra)
                elif action == "options":
                    try:
                        from aqt.deckoptions import display_options_for_deck_id
                        from anki.decks import DeckId
                        display_options_for_deck_id(DeckId(did))
                    except Exception:
                        if db is not None:
                            db._options(did)  # type: ignore[attr-defined]
                elif action == "addon-actions" and db is not None:
                    db._showOptions(str(did))
                elif action == "export":
                    # Anki's deck-browser exporter dispatches on did.
                    try:
                        from aqt.import_export.exporting import ExportDialog
                        ExportDialog(mw, did=did)
                    except Exception:
                        if db is not None:
                            db._export(did)  # type: ignore[attr-defined]
                elif action == "rebuild" and db is not None:
                    deck = mw.col.decks.get(did)
                    if not deck or not deck.get("dyn", 0):
                        return handled
                    db._rebuild(did)  # type: ignore[attr-defined]
                elif action == "empty" and db is not None:
                    deck = mw.col.decks.get(did)
                    if not deck or not deck.get("dyn", 0):
                        return handled
                    db._empty(did)  # type: ignore[attr-defined]
                elif action == "delete" and db is not None:
                    db._delete(did)  # type: ignore[attr-defined]
                else:
                    return handled
            except Exception:
                return handled
        else:
            return handled
    except Exception:
        return handled
    return (True, None)


def _focus_inline_new_deck() -> None:
    """Focus the inline create input in the sidebar. Falls back to Anki's
    native dialog if the sidebar isn't reachable (other page, JS not loaded)."""
    web = getattr(mw, "web", None)
    state = getattr(mw, "state", "")
    if web is not None and state in ("deckBrowser", "overview"):
        try:
            web.eval(
                "if (window.__baFocusNewDeck) window.__baFocusNewDeck();"
                "else pycmd('ba:create-fallback');"
            )
            return
        except Exception:
            pass
    _open_new_deck_dialog()


def _open_new_deck_dialog() -> None:
    """Last-resort fallback: open Anki's native New Deck dialog."""
    try:
        from aqt.operations.deck import add_deck_dialog
        add_deck_dialog(parent=mw)
    except Exception:
        try:
            mw.deckBrowser._on_create()  # type: ignore[attr-defined]
        except Exception:
            pass


def _create_deck_inline(name: str) -> None:
    """Create a deck by name from the inline sidebar input. `decks.id(name,
    create=True)` is idempotent — a duplicate name returns the existing id,
    so no pre-check is needed."""
    name = (name or "").strip()
    if not name:
        return
    try:
        mw.col.decks.id(name, create=True)
    except Exception:
        return
    try:
        mw.reset()
    except Exception:
        pass


def _set_deck_collapsed(did: int, state: Any) -> None:
    """Write a deck's persisted (and synced) collapse flag — exactly what
    Anki's native "+/-" toggle stores — WITHOUT re-rendering the page. The
    JS list has already hidden/shown the rows and tells us the resulting
    state ("1" collapsed / "0" open), so rapid toggles can't drift: each
    write is absolute, never a read-modify-write. The next render reads the
    flag back from the backend, so the state survives restarts and syncs."""
    try:
        from anki.decks import DeckId
        deck = mw.col.decks.get(DeckId(did))
        if not deck:
            return
        s = str(state if state is not None else "").strip()
        if s in ("1", "0"):
            collapsed = s == "1"
        else:  # no explicit state: plain toggle
            collapsed = not bool(deck.get("collapsed", False))
        try:
            from anki.decks import DeckCollapseScope
            from aqt.operations.deck import set_deck_collapsed
            set_deck_collapsed(
                parent=mw, deck_id=DeckId(did), collapsed=collapsed,
                scope=DeckCollapseScope.REVIEWER,
            ).run_in_background(initiator=getattr(mw, "deckBrowser", None))
        except Exception:
            mw.col.decks.set_collapsed(
                DeckId(did), collapsed, 1  # 1 == DeckCollapseScope.REVIEWER
            )
    except Exception:
        pass


def _reparent_deck(did: int, target_raw: Any) -> None:
    """Move a deck under another deck — or to the top level with target 0.
    Drives Anki's own reparent op (the one its native drag-and-drop uses),
    so naming, merging and undo behave exactly as they do in stock Anki."""
    try:
        target = int(str(target_raw).strip() or "0")
    except Exception:
        return
    if target == did:
        return
    try:
        from anki.decks import DeckId
        from aqt.operations.deck import reparent_decks

        def _after(_out: Any) -> None:
            try:
                if getattr(mw, "state", "") == "deckBrowser":
                    mw.deckBrowser.refresh()
            except Exception:
                pass

        reparent_decks(
            parent=mw, deck_ids=[DeckId(did)], new_parent=DeckId(target),
        ).success(_after).run_in_background()
    except Exception:
        pass


def _rename_deck_inline(did: int, encoded_leaf: str) -> None:
    """Apply an inline rename from the home page row. The user edits only
    the leaf segment, so we preserve any parent prefix and replace the
    last `::`-separated component with what they typed.

    If they typed `::` themselves, that path becomes the new tail — so
    `A::B::C` edited to `X::Y` becomes `A::B::X::Y`. Empty/unchanged
    inputs are no-ops."""
    try:
        from urllib.parse import unquote
        new_leaf = unquote(encoded_leaf or "").strip()
    except Exception:
        return
    if not new_leaf:
        return
    try:
        current = mw.col.decks.name(did)
    except Exception:
        return
    if not current:
        return
    parent_parts = current.split("::")[:-1]
    new_full = "::".join(parent_parts + [new_leaf]) if parent_parts else new_leaf
    if new_full == current:
        return
    try:
        from aqt.operations.deck import rename_deck
        from anki.decks import DeckId
        rename_deck(
            parent=mw, deck_id=DeckId(did), new_name=new_full,
        ).run_in_background()
    except Exception:
        pass


def _start_studying(did: int) -> None:
    """Select a deck and go straight into the reviewer."""
    try:
        mw.col.decks.select(did)
        try:
            mw.col.startTimebox()
        except Exception:
            pass
        cur_state = getattr(mw, "state", "")
        rv = getattr(mw, "reviewer", None)
        if cur_state == "review" and rv is not None:
            try:
                rv._showQuestion()
            except Exception:
                pass
        else:
            mw.moveToState("review")
    except Exception:
        try:
            mw.moveToState("overview")
        except Exception:
            pass


def _day_bounds_ms(day_idx: int, shift: int) -> tuple:
    """Inclusive-start, exclusive-end revlog.id (ms) bounds for `day_idx`.

    Matches `cast((id/1000 + shift) / 86400 as int) = day_idx` while allowing
    SQLite to use the primary key B-tree index on `revlog.id`.
    """
    return (day_idx * 86400 - shift) * 1000, ((day_idx + 1) * 86400 - shift) * 1000


def _minutes_today() -> int:
    """Total minutes reviewed today, from the revlog. 0 on any error."""
    try:
        shift = _day_shift_seconds()
        today_idx = int((time.time() + shift) // 86400)
        start_ms, end_ms = _day_bounds_ms(today_idx, shift)
        row = mw.col.db.first(
            "select sum(time) from revlog where id >= ? and id < ?",
            start_ms, end_ms,
        )
        if row and row[0]:
            return int(float(row[0]) / 60000.0)
    except Exception:
        pass
    return 0


def _top_decks_count(tree=None) -> int:
    try:
        if tree is None:
            tree = mw.col.sched.deck_due_tree()
        return sum(
            1
            for node in getattr(tree, "children", [])
            if not _is_internal_ready_deck(getattr(node, "name", ""))
        )
    except Exception:
        return 0


def _last_7_days_active(counts: Optional[Dict[int, int]] = None) -> list:
    """A 7-bool list, oldest → today, for the sidebar mini-grid."""
    try:
        counts = counts if counts is not None else _counts_by_day()
        shift = _day_shift_seconds()
        today_idx = int((time.time() + shift) // 86400)
        return [bool(counts.get(today_idx - i, 0) > 0) for i in range(6, -1, -1)]
    except Exception:
        return [False] * 7


def _build_standing_payload(tree=None) -> Dict[str, Any]:
    counts = _counts_by_day()
    if tree is None:
        try:
            tree = mw.col.sched.deck_due_tree()
        except Exception:
            tree = None
    s = _standing(tree=tree, counts=counts)
    cfg = _config()
    due = s.get("due") or 0
    new_ = s.get("new") or 0
    learn = s.get("learn") or 0
    # Which single number drives the sidebar hero — user's choice (Settings
    # → Appearance → "Sidebar hero shows"), replacing the old fixed
    # due+new+learn total now that the separate Due/New/Learning rows are
    # gone (avoids showing the same counts twice).
    hero_stat = str(cfg.get("sidebar_hero_stat", "due") or "due")
    if hero_stat not in ("due", "new", "learn"):
        hero_stat = "due"
    hero_value = {"due": due, "new": new_, "learn": learn}[hero_stat]
    hero_label = {
        "due": "Due Today", "new": "New Today", "learn": "Learning Today",
    }[hero_stat]
    shift = _day_shift_seconds()
    today_idx = int((time.time() + shift) // 86400)
    last14 = [int(counts.get(today_idx - i, 0)) for i in range(13, -1, -1)]
    return {
        "streak": s.get("streak", 0),
        "due": s.get("due"),
        "new": s.get("new"),
        "learn": s.get("learn"),
        "heroValue": hero_value,
        "heroLabel": hero_label,
        "today": s.get("today", 0),
        "todayMin": _minutes_today(),
        "total": s.get("total", 0),
        "singleDeck": _hero_mode(cfg, tree=tree),
        "last7": _last_7_days_active(counts=counts),
        "last14": last14,
        "states": _card_state_counts(),
    }


def _push_sidebar_sync(state: str) -> None:
    """Update the sidebar's Sync indicator state. `state` is one of:
    "" (clean), "pending", "full", "active"."""
    safe = "".join(ch for ch in state if ch.isalnum())
    js = "window.__baSetSync && window.__baSetSync('%s');" % safe
    for w in (getattr(mw, "web", None),):
        if w is not None:
            try:
                w.eval(js)
            except Exception:
                pass


def _refresh_sync_status() -> None:
    """Ask Anki for the current sync status and push it to the sidebar."""
    try:
        from aqt.sync import get_sync_status
        from anki.sync_pb2 import SyncStatusResponse

        def on_status(status):
            req = getattr(status, "required", 0)
            if req == SyncStatusResponse.NORMAL_SYNC:
                _push_sidebar_sync("pending")
            elif req == SyncStatusResponse.FULL_SYNC:
                _push_sidebar_sync("full")
            else:
                _push_sidebar_sync("")
        get_sync_status(mw, on_status)
    except Exception:
        # Older Anki / API change: fall back to silently clearing.
        _push_sidebar_sync("")


def _studied_today_by_deck() -> Dict[int, int]:
    """Return today's review count for each card's own deck.

    The deck tree aggregates these counts for parent rows, alongside the
    scheduler's aggregated remaining counts.
    """
    out: Dict[int, int] = {}
    try:
        shift = _day_shift_seconds()
        today_idx = int((time.time() + shift) // 86400)
        start_ms, end_ms = _day_bounds_ms(today_idx, shift)
        rows = mw.col.db.all(
            "select c.did, count(*) from revlog r "
            "join cards c on c.id = r.cid "
            "where r.id >= ? and r.id < ? "
            "group by c.did",
            start_ms, end_ms,
        )
        for did, cnt in rows:
            out[int(did)] = int(cnt or 0)
    except Exception:
        pass
    return out


def _custom_deck_icons() -> Dict[str, Any]:
    """Return the exact per-deck icon store used by the Classic renderer."""
    try:
        from ..core import config as onigiri_config

        stored = onigiri_config.get_collection_config(
            "onigiri_custom_deck_icons", {}
        )
        return stored if isinstance(stored, dict) else {}
    except Exception:
        return {}


def _resolved_deck_icon(
    deck_id: int, stored_icons: Dict[str, Any]
) -> Optional[Dict[str, str]]:
    """Resolve a Classic icon entry to a Kome-safe web payload.

    The chooser stores only a logical icon name. The Kome list needs a
    concrete exported URL (or an emoji glyph), while retaining Classic's
    independent light/dark colour slots for SVG masks.
    """
    entry = stored_icons.get(str(deck_id), {})
    if not isinstance(entry, dict):
        return None
    icon_name = str(entry.get("icon", "") or "").strip()
    if not icon_name:
        return None

    color_light = str(entry.get("color", "") or "")
    color_dark = str(entry.get("colorDark", color_light) or "")
    if icon_name.startswith("emoji:") or (
        len(icon_name) <= 8 and "." not in icon_name
    ):
        glyph = (
            icon_name[len("emoji:"):]
            if icon_name.startswith("emoji:")
            else icon_name
        )
        try:
            from ..ui_kit.emoji_sprites import asset_for_emoji

            asset = asset_for_emoji(glyph)
        except Exception:
            asset = None
        if asset:
            return {
                "kind": "image",
                "url": (
                    f"/_addons/{ADDON_PACKAGE}/system_files/emojis/"
                    f"{quote(os.path.basename(asset))}"
                ),
                "colorLight": color_light,
                "colorDark": color_dark,
            }
        return {
            "kind": "emoji",
            "text": glyph,
            "colorLight": color_light,
            "colorDark": color_dark,
        }

    addon_dir = os.path.dirname(os.path.dirname(__file__))
    is_system = icon_name.startswith("system:")
    filename = os.path.basename(
        icon_name[len("system:"):] if is_system else icon_name
    )
    if not filename:
        return None

    if is_system:
        relative_dir = "system_files/system_icons/available_for_users"
        path = os.path.join(addon_dir, relative_dir, filename)
    else:
        relative_dir = ""
        path = ""
        for folder in ("custom_deck_icons", "icons"):
            candidate = os.path.join(addon_dir, "user_files", folder, filename)
            if os.path.exists(candidate):
                path = candidate
                relative_dir = f"user_files/{folder}"
                break
    if not path or not os.path.exists(path):
        return None

    extension = os.path.splitext(filename)[1].lower()
    return {
        "kind": "mask" if extension == ".svg" else "image",
        "url": (
            f"/_addons/{ADDON_PACKAGE}/{relative_dir}/"
            f"{quote(filename)}"
        ),
        "colorLight": color_light,
        "colorDark": color_dark,
    }


_PROGRESS_TTL = 60
_progress_cache = None
_progress_pending = None
_progress_generation = 0


def _invalidate_deck_progress(*_args):
    global _progress_cache, _progress_generation
    _progress_cache = None
    _progress_generation += 1


def _on_deck_progress_operation(changes, _handler):
    if getattr(changes, "card", False) or getattr(changes, "deck", False):
        _invalidate_deck_progress()


def _deck_card_progress_by_deck():
    if _progress_cache is not None:
        collection_id, expires, counts = _progress_cache
        if collection_id == id(mw.col) and time.monotonic() < expires:
            return counts
    return None


def _request_deck_progress(deck_browser):
    global _progress_pending
    col = mw.col
    if col is None or _deck_card_progress_by_deck() is not None:
        return
    if _progress_pending is not None:
        return

    from ..rendering.overview_stats import collect_deck_card_progress

    generation = _progress_generation

    def on_done(future):
        global _progress_cache, _progress_pending
        _progress_pending = None
        if generation != _progress_generation or mw.col is not col:
            if mw.state == "deckBrowser" and mw.col is not None:
                _request_deck_progress(deck_browser)
            return
        try:
            counts = future.result()
        except Exception:
            return
        _progress_cache = (id(col), time.monotonic() + _PROGRESS_TTL, counts)
        if mw.state != "deckBrowser":
            return
        tree = getattr(getattr(deck_browser, "_render_data", None), "tree", None)
        if tree is None:
            return
        percentages = {
            row["did"]: row.get("progress_percent")
            for row in _full_deck_tree_payload(tree=tree, progress_only=True)
        }
        deck_browser.web.eval(
            f"window.__adDeckList?.updateProgress({json.dumps(percentages)})"
        )

    _progress_pending = True
    try:
        mw.taskman.run_in_background(lambda: collect_deck_card_progress(col), on_done)
    except Exception:
        _progress_pending = None


gui_hooks.operation_did_execute.append(_on_deck_progress_operation)
gui_hooks.reviewer_did_answer_card.append(_invalidate_deck_progress)
gui_hooks.sync_did_finish.append(_invalidate_deck_progress)
gui_hooks.state_did_undo.append(_invalidate_deck_progress)
gui_hooks.profile_will_close.append(_invalidate_deck_progress)


def _full_deck_tree_payload(tree=None, *, progress_only=False) -> list:
    """Flat list of EVERY deck (top + descendants), tagged with depth and
    counts. Used to render the home-page deck list with the same JS render
    path as the congrats "Keep going" list — both pages feed an identical
    structure into __adDeckList.render()."""
    out: list = []
    try:
        if tree is None:
            tree = mw.col.sched.deck_due_tree()
        studied = {} if progress_only else _studied_today_by_deck()
        card_progress = _deck_card_progress_by_deck()
        stored_icons = {} if progress_only else _custom_deck_icons()
        try:
            current_did = int(mw.col.decks.get_current_id())
        except Exception:
            try:
                current_did = int(mw.col.decks.current()["id"])
            except Exception:
                current_did = 0

        def is_filtered(node, did: int) -> bool:
            if hasattr(node, "filtered"):
                return bool(node.filtered)
            try:
                d = mw.col.decks.get(did)
                return bool(d and d.get("dyn"))
            except Exception:
                return False

        def visit(node, depth, parent_path=""):
            did = int(getattr(node, "deck_id", 0) or 0)
            raw_name = str(getattr(node, "name", "") or "")
            leaf = raw_name.split("::")[-1]
            if did == 0:
                path = ""
            elif "::" in raw_name:
                path = raw_name
            elif parent_path:
                path = f"{parent_path}::{leaf}"
            else:
                path = leaf
            if _is_internal_ready_deck(path or raw_name):
                return []
            n = int(getattr(node, "new_count", 0) or 0)
            l = int(getattr(node, "learn_count", 0) or 0)
            r = int(getattr(node, "review_count", 0) or 0)
            kids = list(getattr(node, "children", []) or [])
            kid_rows: list = []
            for c in kids:
                kid_rows.extend(visit(c, depth + 1, path))
            if did == 0:
                return kid_rows
            row = {
                "did": did,
                "name": leaf,
                "path": path,
                "depth": depth,
                "new": n,
                "learn": l,
                "review": r,
                # Direct children already include their descendants. Add only
                # those rows so each review is counted once in the parent.
                "done": studied.get(did, 0) + sum(
                    child["done"] for child in kid_rows
                    if child["depth"] == depth + 1
                ),
                "current": did == current_did,
                "filtered": is_filtered(node, did),
                # Anki's persisted collapse flag (the one its own deck list
                # honours and syncs). Only meaningful on parents.
                "collapsed": (
                    bool(getattr(node, "collapsed", False)) and bool(kids)
                ),
            }
            icon = None if progress_only else _resolved_deck_icon(did, stored_icons)
            if card_progress is not None:
                learned, pool = card_progress.get(did, (0, 0))
                direct_children = [child for child in kid_rows if child["depth"] == depth + 1]
                row["progress_learned"] = learned + sum(child["progress_learned"] for child in direct_children)
                row["progress_total"] = pool + sum(child["progress_total"] for child in direct_children)
                row["progress_percent"] = (
                    max(0, min(100, round(row["progress_learned"] / row["progress_total"] * 100)))
                    if row["progress_total"] > 0 else None
                )
            if icon:
                row["icon"] = icon
            return [row] + kid_rows

        out = visit(tree, -1)
    except Exception:
        pass
    return out


def on_deck_browser_did_render(deck_browser: DeckBrowser) -> None:
    _request_deck_progress(deck_browser)
    # The deck browser re-shows the bottom strip and Anki (re)sets the window
    # title around render; re-assert our state on the next event-loop tick so
    # our in-page actions stand alone and the title/active-section stick.
    if QTimer is not None:
        QTimer.singleShot(0, _post_render_fixups)
    else:
        _post_render_fixups()


# --------------------------------------------------------------------------- #
# Reviewer progress bar
# --------------------------------------------------------------------------- #
_session = {"total": 0}


def _remaining() -> int:
    try:
        return int(sum(mw.col.sched.counts()))
    except Exception:
        return 0


def _current_deck_name() -> str:
    try:
        did = mw.col.decks.get_current_id()
        return mw.col.decks.name(did) or ""
    except Exception:
        try:
            return mw.col.decks.current()["name"]
        except Exception:
            return ""


def _reviewer_ease_html() -> str:
    """Four interval chips that appear under the answer. Text only —
    no numbers, no labels, no bar. They're hidden by CSS until the
    answer is revealed. We render four slots even for shorter button
    counts (Anki may show 2/3/4 buttons); JS hides extras."""
    return (
        '<div class="ba-rv-ease" aria-label="Rate this card" hidden>'
        '<button class="ba-rv-ease-key ba-rv-ease-1" type="button"'
        '        onclick="pycmd(\'ease1\')" data-ease="1">'
        '<span class="ba-rv-ease-int" data-ease-slot="1"></span></button>'
        '<button class="ba-rv-ease-key ba-rv-ease-2" type="button"'
        '        onclick="pycmd(\'ease2\')" data-ease="2">'
        '<span class="ba-rv-ease-int" data-ease-slot="2"></span></button>'
        '<button class="ba-rv-ease-key ba-rv-ease-3" type="button"'
        '        onclick="pycmd(\'ease3\')" data-ease="3">'
        '<span class="ba-rv-ease-int" data-ease-slot="3"></span></button>'
        '<button class="ba-rv-ease-key ba-rv-ease-4" type="button"'
        '        onclick="pycmd(\'ease4\')" data-ease="4">'
        '<span class="ba-rv-ease-int" data-ease-slot="4"></span></button>'
        '</div>'
    )


def _reviewer_header_html() -> str:
    """Header above the card: back chevron + deck name on the left, the
    count breakdown on the right, and Edit + More icon buttons next to
    them (Anki's More menu already covers flag/mark/undo)."""
    full_name = _current_deck_name() or "Studying"
    # Nested decks come back from Anki as "Parent::Child::Grandchild" — the
    # raw "::" separator reads as a debug string, not UI, and the full
    # path is more than the header needs. Show just the leaf (the deck or
    # subdeck actually being studied); the full path is still preserved
    # in the title attribute for hover.
    segments = [html.escape(p) for p in full_name.split("::") if p] or ["Studying"]
    leaf = segments[-1]
    name = f'<span class="ba-rv-deck-leaf">{leaf}</span>'
    title_attr = html.escape(full_name)
    new_n = learn_n = rev_n = 0
    try:
        c = mw.col.sched.counts()
        new_n, learn_n, rev_n = int(c[0]), int(c[1]), int(c[2])
    except Exception:
        pass
    edit_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 21h8m-18-.005L5.727 21c.39 0 .584 0 .767-.043q.246-.06.46-.191c.161-.1.299-.237.574-.514l12.973-13.03c.53-.533.662-1.356.258-2.006a6.3 6.3 0 0 0-1.932-1.965 1.57 1.57 0 0 0-1.964.212L3.81 16.573c-.266.267-.398.4-.495.555q-.128.208-.19.445c-.045.177-.05.365-.059.742z"/></svg>'
    )
    more_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/><path d="M13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/><path d="M20 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/></svg>'
    )
    return f"""
    <header class="ba-rv-head">
      <div class="ba-rv-head-left">
        <button class="ba-rv-back" type="button"
                onclick="pycmd('ba:decks')"
                title="Back to decks (Esc)"
                aria-label="Back to decks">‹</button>
        <span class="ba-rv-deck" title="{title_attr}">{name}</span>
      </div>
      <div class="ba-rv-head-right">
        <span class="ba-rv-counts">
          <span class="ba-rv-count ba-rv-c-new"
                title="New cards still to study"><b id="ba-rv-c-new">{new_n}</b><i>{html.escape(tr('prep_legend_new'))}</i></span>
          <span class="ba-rv-count ba-rv-c-learn"
                title="Cards in learning"><b id="ba-rv-c-learn">{learn_n}</b><i>{html.escape(tr("learning"))}</i></span>
          <span class="ba-rv-count ba-rv-c-due"
                title="Review cards due today"><b id="ba-rv-c-due">{rev_n}</b><i>{html.escape(tr('prep_legend_due'))}</i></span>
        </span>
        <button class="ba-rv-icon-btn" type="button"
                onclick="pycmd('edit')" title="Edit card (E)"
                aria-label="Edit card">{edit_svg}</button>
        <button class="ba-rv-icon-btn" type="button"
                onclick="pycmd('more')" title="More options (M)"
                aria-label="More options">{more_svg}</button>
      </div>
    </header>
    """


def _ease_intervals() -> Optional[Dict[int, str]]:
    """Return {ease: interval_str} for the current card's next-state
    intervals (e.g., {1: "<1m", 2: "<10m", 3: "6d", 4: "13d"}). Returns
    None if anything goes wrong — caller hides the chips in that case."""
    try:
        rv = mw.reviewer
        if rv is None or rv.card is None:
            return None
        labels = mw.col.sched.describe_next_states(rv._v3.states)
        # `labels` order matches Anki's _answerButtonList: Again, [Hard,]
        # Good, [Easy]. Map back to ease number via the button list.
        buttons = rv._answerButtonList()
        out: Dict[int, str] = {}
        for (ease, _name), interval in zip(buttons, labels):
            out[int(ease)] = str(interval)
        return out
    except Exception:
        return None


def _push_progress() -> None:
    rem = _remaining()
    if rem > _session["total"]:
        _session["total"] = rem
    total = _session["total"] or 1
    done = max(0, total - rem)
    pct = min(100, int(done * 100 / total))
    new_n = learn_n = rev_n = 0
    try:
        c = mw.col.sched.counts()
        new_n, learn_n, rev_n = int(c[0]), int(c[1]), int(c[2])
    except Exception:
        pass
    intervals = _ease_intervals() or {}
    default_ease = 3
    try:
        default_ease = int(mw.reviewer._defaultEase())
    except Exception:
        pass
    # Reviewer state is authoritative — `mw.reviewer.state` is "question" or
    # "answer". Pass it explicitly so JS can drive ease-selector visibility
    # without relying on `<hr id=answer>` (which Image Occlusion and any
    # back template that doesn't start with `{{FrontSide}}` don't emit).
    is_answer = False
    try:
        is_answer = getattr(mw.reviewer, "state", "question") == "answer"
    except Exception:
        pass
    import json as _json
    intervals_js = _json.dumps(intervals)
    is_answer_js = "true" if is_answer else "false"
    try:
        mw.reviewer.web.eval(
            f"window.__reforgeProgress && window.__reforgeProgress({pct},{done},{rem});"
            f"var $=function(id){{return document.getElementById(id);}};"
            f"var cn=$('ba-rv-c-new'),cl=$('ba-rv-c-learn'),cd=$('ba-rv-c-due');"
            f"if(cn)cn.textContent={new_n};if(cl)cl.textContent={learn_n};"
            f"if(cd)cd.textContent={rev_n};"
            f"window.__baSetEase && window.__baSetEase({intervals_js}, {default_ease}, {is_answer_js});"
        )
    except Exception:
        pass


def _embed_enabled(key: str) -> bool:
    """Inline windows (Add / Browse / Stats) live to the right
    of the sidebar rail, so they only make sense while the sidebar is on;
    each also has its own Settings toggle."""
    from ..integrations.kioku import uses_kioku_webviews

    if uses_kioku_webviews() and mw.width() <= 720:
        return False
    cfg = _config()
    if not cfg.get("sidebar_nav", True):
        return False
    return bool(cfg.get(key, True))


def _open_add(*args: Any, **kwargs: Any) -> None:
    """Add Cards — inline embed when enabled, else Anki's own window."""
    if _embed_enabled("embed_add") and _config().get("restyle_addcard", True):
        try:
            from . import addcard_embed
            addcard_embed.open_inline(mw)
            return
        except Exception:
            pass
    orig = getattr(mw, "_ba_orig_on_add_card", None)
    if orig is not None:
        orig(*args, **kwargs)
        return
    try:
        from aqt import dialogs
        dialogs.open("AddCards", mw)
    except Exception:
        pass


def _open_browse(*args: Any, **kwargs: Any) -> None:
    """Browse — inline embed when enabled, else Anki's own window."""
    if _embed_enabled("embed_browse"):
        try:
            from . import browse_embed
            browse_embed.open_inline(mw)
            return
        except Exception:
            pass
    orig = getattr(mw, "_ba_orig_on_browse", None)
    if orig is not None:
        orig(*args, **kwargs)
        return
    try:
        from aqt import dialogs
        dialogs.open("Browser", mw)
    except Exception:
        pass


def _open_browse_with_query(query: str) -> None:
    """Open Browse (inline embed or Anki's own window) pre-filtered to
    `query`. Used by the sidebar donut's click-through — click a segment or
    legend row to jump straight to those cards. Small delay because the
    Browser widget isn't necessarily constructed synchronously."""
    _open_browse()

    def _apply() -> None:
        br = None
        try:
            from . import browse_embed
            br = browse_embed._state.get("browser")
        except Exception:
            br = None
        if br is None:
            try:
                from aqt import dialogs
                entry = dialogs._dialogs.get("Browser")
                br = entry[1] if entry else None
            except Exception:
                br = None
        if br is None:
            return
        try:
            br.form.searchEdit.lineEdit().setText(query)
            br.onSearchActivated()
        except Exception:
            pass

    if QTimer is not None:
        QTimer.singleShot(80, _apply)
    else:
        _apply()


def _open_stats(*args: Any, **kwargs: Any) -> None:
    """Stats — inline embed when enabled, else Anki's own window. Shift+T
    (legacy DeckStats) always falls through to Anki."""
    orig = getattr(mw, "_ba_orig_on_stats", None)
    try:
        from aqt.utils import KeyboardModifiersPressed
        if KeyboardModifiersPressed().shift and orig is not None:
            orig(*args, **kwargs)
            return
    except Exception:
        pass
    if _embed_enabled("embed_stats"):
        try:
            from . import stats_embed
            stats_embed.open_inline(mw)
            return
        except Exception:
            pass
    if orig is not None:
        orig(*args, **kwargs)
        return
    try:
        from aqt import dialogs
        dialogs.open("NewDeckStats", mw)
    except Exception:
        pass


def close_all_inline_embeds(clear_caches: bool = False) -> None:
    """Tear down any open inline embed overlays and optionally clear caches."""
    for mod_name in ("addcard_embed", "browse_embed", "stats_embed"):
        mod = sys.modules.get(f"{__name__}.{mod_name}")
        if mod is not None:
            try:
                mod.close_inline()
            except Exception:
                pass
    if clear_caches:
        _CARD_STATE_CACHE["key"] = None
        _CARD_STATE_CACHE["value"] = None
        _COUNTS_BY_DAY_CACHE["key"] = None
        _COUNTS_BY_DAY_CACHE["value"] = None
        adv = sys.modules.get(f"{__name__}.advanced_stats")
        if adv is not None and hasattr(adv, "_DASHBOARD_CACHE"):
            try:
                adv._DASHBOARD_CACHE.clear()
            except Exception:
                pass
        cmdk_mod = sys.modules.get(f"{__name__}.cmdk")
        if cmdk_mod is not None and hasattr(cmdk_mod, "_CMDK_META_CACHE"):
            try:
                cmdk_mod._CMDK_META_CACHE["key"] = None
                cmdk_mod._CMDK_META_CACHE["decks"] = None
            except Exception:
                pass
