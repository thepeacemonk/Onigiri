
# Onigiri version controls (retained across release switches)
from .version_manager import setup as _setup_version_controls
_setup_version_controls(__file__)
import os
import sys
import json
import re
import signal

# Anki is a GUI host, so add-on diagnostics must never be able to terminate the
# process when stdout/stderr or another inherited pipe has lost its reader.
# macOS recorded the deck-navigation exits as signal 13 (SIGPIPE), with no
# crash report.  Python normally ignores SIGPIPE, but the embedded application
# can inherit/reset the native disposition before add-ons are imported.
if hasattr(signal, "SIGPIPE"):
    try:
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    except (OSError, RuntimeError, ValueError):
        pass

from aqt import mw, gui_hooks

def _storage_integrity_check():
    """
    Repairs anything that would otherwise look like "the update wiped my
    setup": an orphaned settings file left by a profile rename, a user_files
    folder emptied by a manual reinstall, or a half-finished Anki update.

    Registered before every other profile hook so the repairs land before
    anything reads the config.
    """
    try:
        profile_name = mw.pm.name if mw.pm else None
        try:
            shared_config = mw.addonManager.getConfig(addon_package)
        except Exception:
            shared_config = None
        safe_storage.backup_before_upgrade(shared_config)
        messages = safe_storage.run_startup_check(profile_name)
        # Anything restored on disk predates the cached config, so drop it.
        config.invalidate_config_cache()
        collection = mw.col

        def show_storage_notices():
            # A queued callback must not show the previous profile's warning
            # if the collection was closed or switched before it ran.
            if collection is None or mw.col is not collection or not mw.pm or mw.pm.name != profile_name:
                return
            # Later profile loaders may recover settings/game files too.
            notices = messages + safe_storage.take_notices()
            if notices:
                from .ui_kit.onigiri_notifications import notify_warning

                notify_warning("\n\n".join(notices), title=tr("onigiri_storage_notice"), blocking=False)

        # Finish Anki's profile hooks before showing the warning without a
        # nested event loop during initialization.
        QTimer.singleShot(0, show_storage_notices)
    except Exception as e:
        print(f"[Onigiri] storage integrity check failed: {e}")


# Register before importing any module that may register a profile loader.
gui_hooks.profile_did_open.append(_storage_integrity_check)

from .core.translations import tr
from aqt.deckbrowser import DeckBrowser
from .rendering import onigiri_renderer
from .rendering import shima_theme
from aqt.reviewer import Reviewer
from aqt.overview import Overview
from aqt.toolbar import Toolbar, BottomBar
from aqt.qt import QWidget, QHBoxLayout, QPushButton, Qt, QToolBar, QAction, QTimer, QObject, QEvent
from .rendering import patcher
from .core import config
from .core import safe_storage
from .ui_kit import menu_buttons
from .rendering import webview_handlers
from .decks import tree_updater as deck_tree_updater
from .rendering import heatmap
from .api import sidebar as sidebar_api
from .api import bento as bento_api
from .integrations import fsrs_helper_integration
from .rendering import learner_stats_widget
from .integrations import kioku, mac_app_icon, mac_titlebar
from .core.sync import onigiri_sync

addon_path = os.path.dirname(__file__)
addon_package = mw.addonManager.addonFromModule(__name__)
user_files_root = f"/_addons/{addon_package}/user_files"
web_assets_root = f"/_addons/{addon_package}/web"

_kome_theme_module = None
_kome_theme_load_failed = False


def _load_kome_theme():
    """Load the optional renderer lazily so Classic stays version-safe."""
    global _kome_theme_module, _kome_theme_load_failed
    if _kome_theme_module is not None:
        return _kome_theme_module
    if _kome_theme_load_failed:
        return None
    try:
        from . import kome_theme as module

        _kome_theme_module = module
        return module
    except Exception as exc:
        _kome_theme_load_failed = True
        print(f"[Onigiri] Kome unavailable; using Classic: {exc}")
        return None


def _close_kome_inline_embeds(clear_caches: bool = False):
    """Close any open Kome inline embed overlays without importing Kome lazily."""
    mod = _kome_theme_module
    if mod is None:
        return
    try:
        fn = getattr(mod, "close_all_inline_embeds", None)
        if callable(fn):
            fn(clear_caches=clear_caches)
    except Exception as exc:
        print(f"[Onigiri] Failed to close Kome inline embeds: {exc}")


def _kome_theme_selected(conf=None):
    conf = conf if isinstance(conf, dict) else config.get_config_readonly()
    return (
        conf.get("onigiri_ui_theme", "classic") == "things3"
        and _load_kome_theme() is not None
    )


def _shima_theme_selected(conf=None):
    """Whether the deck-only Shima main menu is active."""
    conf = conf if isinstance(conf, dict) else config.get_config_readonly()
    return conf.get("onigiri_ui_theme", "classic") == "shima"

# Make addon_path available to other modules
sys.modules[__name__].addon_path = addon_path

def generate_notification_position_css_text(conf):
    """Generates CSS text for notification positioning logic."""
    if conf.get("onigiri_reviewer_notification_mode", "classic") == "mini":
        return ""
        
    pos = conf.get("onigiri_reviewer_notification_position", "top-right")
    
    css = ".onigiri-notification-stack { "
    
    # Defaults (resetting properties that might conflict)
    css += "top: auto; bottom: auto; left: auto; right: auto; transform: none; "
    
    # Base top offset calculation: Header Offset + 20px padding
    top_offset = "calc(var(--onigiri-reviewer-header-offset, 0px) + 5px)"
    
    if pos == "top-left":
        css += f"top: {top_offset}; left: 20px; align-items: flex-start; flex-direction: column; "
    elif pos == "top-center":
        css += f"top: {top_offset}; left: 50%; transform: translateX(-50%); align-items: center; flex-direction: column; "
    elif pos == "top-right":
        css += f"top: {top_offset}; right: 20px; align-items: flex-end; flex-direction: column; "
    elif pos == "bottom-left":
        css += "bottom: 20px; left: 20px; align-items: flex-start; flex-direction: column-reverse; "
    elif pos == "bottom-center":
        css += "bottom: 20px; left: 50%; transform: translateX(-50%); align-items: center; flex-direction: column-reverse; "
    elif pos == "bottom-right":
        css += "bottom: 20px; right: 20px; align-items: flex-end; flex-direction: column-reverse; "
    else:
        # Fallback to top-right
        css += f"top: {top_offset}; right: 20px; align-items: flex-end; flex-direction: column; "
        
    css += "}"
    return css

def generate_notification_position_css(conf):
    """Generates CSS for notification positioning logic."""
    css = generate_notification_position_css_text(conf)
    return f"<style>{css}</style>"

def notification_duration_script(conf):
    """Injects the global notification duration chosen in settings."""
    try:
        duration = int(conf.get("onigiri_notification_duration_ms", 5200))
    except (TypeError, ValueError):
        duration = 5200
    duration = max(1000, min(30000, duration))
    return f"<script>window.onigiriNotificationDuration = {duration};</script>"


def quiet_state_change_css() -> str:
    """Briefly suppress page-level motion while Anki swaps webview screens."""
    return """
    <script>
        document.documentElement.classList.add('onigiri-state-settling');
        window.setTimeout(function() {
            document.documentElement.classList.remove('onigiri-state-settling');
        }, 260);
    </script>
    <style id="onigiri-quiet-state-change">
        html.onigiri-state-settling,
        html.onigiri-state-settling body,
        html.onigiri-state-settling * ,
        html.onigiri-state-settling *::before,
        html.onigiri-state-settling *::after {
            transition-duration: 0.001ms !important;
            transition-delay: 0s !important;
            animation-duration: 0.001ms !important;
            animation-delay: 0s !important;
            animation-iteration-count: 1 !important;
            scroll-behavior: auto !important;
        }
    </style>
    """

_WEB_ASSET_VERSION_CACHE = {}
_WEB_ASSET_STAT_TTL = 5.0
_WEB_ASSET_CACHE_MAX = 128


def versioned_web_asset(filename: str) -> str:
    """URL for a file in web/, cache-busted by its mtime (stat throttled)."""
    import time as _time
    now = _time.monotonic()
    cached = _WEB_ASSET_VERSION_CACHE.get(filename)
    if cached is not None and (now - cached[0]) < _WEB_ASSET_STAT_TTL:
        return cached[1]
    try:
        # Keep sub-second precision: several quick CSS/JS edits can otherwise
        # share the same integer-second URL and Chromium will reuse the stale
        # stylesheet, making a freshly applied visual fix appear ineffective.
        version = os.stat(os.path.join(addon_path, "web", filename)).st_mtime_ns
        url = f"{web_assets_root}/{filename}?v={version}"
    except OSError:
        url = f"{web_assets_root}/{filename}"
    if len(_WEB_ASSET_VERSION_CACHE) >= _WEB_ASSET_CACHE_MAX:
        _WEB_ASSET_VERSION_CACHE.clear()
    _WEB_ASSET_VERSION_CACHE[filename] = (now, url)
    return url


def stylesheet_link(filename: str) -> str:
    """
    Link a stylesheet instead of inlining its text.

    Anki rebuilds the page HTML on every screen change, so an inlined
    stylesheet is re-parsed by Chromium each time. menu.css alone is ~80KB;
    inlining it made every deck browser/overview entry progressively slower the
    longer Anki stayed open. Served over a URL it is parsed once and reused.
    """
    return f'<link rel="stylesheet" href="{versioned_web_asset(filename)}">'


def inject_menu_files(web_content, context):
    fallback = getattr(getattr(mw, "deckBrowser", None), "_onigiri_native_fallback", False)
    if fallback and (
        isinstance(context, DeckBrowser)
        or (getattr(mw, "state", None) == "deckBrowser" and (
            isinstance(context, (Toolbar, BottomBar))
            or type(context).__name__ in {"TopToolbar", "BottomToolbar"}
        ))
    ):
        # Check before reading config: malformed optional settings may be the
        # very reason we are recovering the native list and native controls.
        return
    conf = config.get_config_readonly()

    def safe_fragment(label, generator):
        """Let the deck browser render when one optional style fails."""
        try:
            return generator()
        except Exception as exc:
            print(f"Onigiri: could not generate {label}: {exc}")
            return ""

    is_deck_browser = isinstance(context, DeckBrowser)
    is_reviewer = isinstance(context, Reviewer)
    is_overview = isinstance(context, Overview)
    is_top_toolbar = isinstance(context, Toolbar)
    is_bottom_toolbar = isinstance(context, BottomBar)
    is_reviewer_bottom_bar = type(context).__name__ == "ReviewerBottomBar"
    is_shima = _shima_theme_selected(conf)
    should_hide = conf.get("hideNativeHeaderAndBottomBar", False) or (
        is_shima and mw.state == "deckBrowser"
    )
    if _kome_theme_selected(conf) and is_deck_browser:
        _load_kome_theme().on_webview_will_set_content(web_content, context)
        if kioku.uses_kioku_webviews():
            web_content.head += stylesheet_link("kioku_deck_browser.css")
        return
    # Anki's styles select palettes by night-mode classes. Apply the shared
    # override only to Onigiri's surfaces; the reviewer card retains its own
    # Anki mode and card-template styling. System mode leaves Anki in control.
    forced_mode = str(conf.get("onigiriThemeMode", "system")).lower()
    if forced_mode in {"light", "dark"} and (
        is_deck_browser or is_overview or is_top_toolbar
        or is_bottom_toolbar or is_reviewer_bottom_bar
    ):
        forced_dark = json.dumps(config.effective_night_mode(conf))
        web_content.head += f"""
        <script>
        (function () {{
            const dark = {forced_dark};
            const classes = ['night-mode', 'nightMode', 'night_mode'];
            function applyMode() {{
                [document.documentElement, document.body].forEach(function (el) {{
                    if (!el) return;
                    classes.forEach(function (name) {{
                        if (el.classList.contains(name) !== dark) {{
                            el.classList.toggle(name, dark);
                        }}
                    }});
                }});
            }}
            applyMode();
            document.addEventListener('DOMContentLoaded', function () {{
                applyMode();
                // Keep a forced mode when Anki updates its theme classes.
                const observer = new MutationObserver(function () {{
                    applyMode();
                    observer.takeRecords();
                }});
                [document.documentElement, document.body].forEach(function (el) {{
                    if (el) observer.observe(el, {{
                        attributes: true, attributeFilter: ['class']
                    }});
                }});
                window.addEventListener('pagehide', function () {{
                    observer.disconnect();
                }}, {{once: true}});
            }}, {{once: true}});
        }})();
        </script>
        """
    # Inject global Onigiri CSS only for deck browser and overview.
    # The reviewer card webview owns Anki's question/answer element; Onigiri
    # must not inject CSS, JS, or DOM there so card templates remain untouched.
    if is_deck_browser or is_overview:
        web_content.head += quiet_state_change_css()
        web_content.head += safe_fragment(
            "theme CSS",
            lambda: patcher.generate_dynamic_css(
                conf, include_font_css=False
            ),
        )
        web_content.head += safe_fragment(
            "button effect CSS",
            lambda: patcher.generate_box_effect_button_vars_css(conf),
        )

        if conf.get("showWelcomePopup", True) and not is_shima:
            web_content.head += f"""
            <script>
            window.addEventListener("DOMContentLoaded", function() {{
                if (document.getElementById("onigiri-welcome-overlay")) return;
                
                const style = document.createElement("style");
                style.id = "onigiri-welcome-style";
                style.innerHTML = `
                    @font-face {{
                        font-family: 'OnigiriAllo';
                        src: url('/_addons/{addon_package}/system_files/fonts/system_fonts/AlloVariable.ttf') format('truetype');
                        font-weight: 100 900;
                        font-style: normal;
                    }}
                    #onigiri-welcome-overlay {{
                        position: fixed; inset: 0; z-index: 2147483647;
                        display: flex; flex-direction: column; align-items: center; justify-content: center;
                        backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
                        background: rgba(0, 0, 0, 0.55);
                        color: white;
                        font-family: 'OnigiriAllo', -apple-system, BlinkMacSystemFont, sans-serif;
                        opacity: 0; transition: opacity 0.4s ease;
                    }}
                    #onigiri-welcome-overlay .btn-continue {{
                        margin-top: 36px; padding: 16px 48px; font-size: 21px; font-weight: 700;
                        font-family: 'OnigiriAllo', sans-serif; color: #123034; background: white;
                        border: none; border-radius: 40px; cursor: pointer;
                        box-shadow: 0 4px 12px rgba(0,0,0,0.2); transition: transform 0.2s, box-shadow 0.2s;
                    }}
                    #onigiri-welcome-overlay .btn-continue:hover {{
                        transform: scale(1.05); box-shadow: 0 6px 16px rgba(0,0,0,0.3);
                    }}
                `;
                document.head.appendChild(style);

                const overlay = document.createElement("div");
                overlay.id = "onigiri-welcome-overlay";
                overlay.innerHTML = `
                    <img src="/_addons/{addon_package}/system_files/onigiri_logo.png" style="width: 290px; height: auto; margin-bottom: 32px; filter: drop-shadow(0 6px 16px rgba(0,0,0,0.3));" />
                    <h1 style="margin: 0 0 20px 0; font-size: 49px; font-weight: 700; text-shadow: 0 2px 6px rgba(0,0,0,0.5);">Welcome!</h1>
                    <p style="margin: 0; font-size: 26px; font-weight: 500; text-shadow: 0 1px 4px rgba(0,0,0,0.5);">Proceed to Settings to start customizing</p>
                    <button class="btn-continue">Continue</button>
                `;
                
                const btn = overlay.querySelector('.btn-continue');
                btn.addEventListener("click", function() {{
                    overlay.style.opacity = "0";
                    setTimeout(() => {{
                        overlay.remove();
                        const s = document.getElementById("onigiri-welcome-style");
                        if (s) s.remove();
                        pycmd("onigiri_welcome_dismissed");
                    }}, 400);
                }});
                
                document.body.appendChild(overlay);
                setTimeout(() => {{ overlay.style.opacity = "1"; }}, 50);
            }});
            </script>
            """
    if is_deck_browser:
        # Some embedded dashboard add-ons create off-DOM WebGL canvases. Qt's
        # shared main webview can retain those contexts across repeated
        # DeckBrowser -> Overview page replacements unless they are explicitly
        # lost, eventually terminating the renderer (and, on macOS, Anki).
        # Install this before external web assets execute so every context is
        # tracked without requiring changes to the other add-on.
        graphics_lifecycle_script = """
        <script id="onigiri-webgl-context-lifecycle">
        (function () {
            if (window.__onigiriWebGLTrackerInstalled) return;
            window.__onigiriWebGLTrackerInstalled = true;

            const originalGetContext = HTMLCanvasElement.prototype.getContext;
            const contextsByCanvas = new WeakMap();
            const trackedCanvases = new Set();
            const reclaimedCanvas = new FinalizationRegistry(ref => trackedCanvases.delete(ref));
            HTMLCanvasElement.prototype.getContext = function (kind, ...args) {
                const context = originalGetContext.call(this, kind, ...args);
                if (context && /^(webgl|webgl2|experimental-webgl)$/i.test(String(kind)) &&
                    !contextsByCanvas.has(this)) {
                    const ref = new WeakRef(this);
                    contextsByCanvas.set(this, context);
                    trackedCanvases.add(ref);
                    reclaimedCanvas.register(this, ref, ref);
                }
                return context;
            };

            window.__onigiriReleasePageGraphics = function () {
                trackedCanvases.forEach(function (ref) {
                    const canvas = ref.deref();
                    reclaimedCanvas.unregister(ref);
                    if (!canvas) return;
                    const context = contextsByCanvas.get(canvas);
                    contextsByCanvas.delete(canvas);
                    try {
                        const extension = context.getExtension('WEBGL_lose_context');
                        if (extension) extension.loseContext();
                    } catch (_) {}
                });
                trackedCanvases.clear();

                document.querySelectorAll('canvas').forEach(function (canvas) {
                    try { canvas.width = 1; canvas.height = 1; } catch (_) {}
                });
            };

            window.addEventListener('pagehide', window.__onigiriReleasePageGraphics, { once: true });
            window.addEventListener('beforeunload', window.__onigiriReleasePageGraphics, { once: true });
        })();
        </script>
        """
        # Prepend rather than append: another add-on may already have placed a
        # WebGL script in the head by the time our hook runs.
        web_content.head = graphics_lifecycle_script + web_content.head
        web_content.head += stylesheet_link("menu.css")
        if is_shima:
            web_content.head += stylesheet_link("shima.css")
        else:
            web_content.head += stylesheet_link("heatmap.css")
            web_content.head += stylesheet_link("learner_stats.css")
        # Keep component-specific typography last so its explicit font rules
        # override each widget stylesheet's own label defaults.
        web_content.head += safe_fragment(
            "font CSS", lambda: patcher.generate_font_css(addon_package)
        )
        patcher.set_main_webview_background_color(patcher._deckbrowser_base_bg_color())
        if not is_shima:
            web_content.head += safe_fragment(
                "profile CSS", patcher.generate_profile_bar_fix_css
            )
        web_content.head += safe_fragment(
            "deck-browser backgrounds",
            lambda: patcher.generate_deck_browser_backgrounds(addon_path),
        )
        web_content.head += safe_fragment(
            "icon CSS", lambda: patcher.generate_icon_css(addon_package, conf)
        )
        web_content.head += safe_fragment(
            "visibility CSS", lambda: patcher.generate_conditional_css(conf)
        )
        web_content.head += safe_fragment(
            "icon-size CSS", patcher.generate_icon_size_css
        )
        if not is_shima:
            web_content.head += f'<link rel="stylesheet" href="{web_assets_root}/notifications.css">'
            web_content.head += notification_duration_script(conf)
        # Must precede the scripts below: they read window.ONIGIRI_STRINGS.
        web_content.head += webview_handlers.webview_strings_script()
        if not is_shima:
            web_content.head += f'<script src="{versioned_web_asset("injector.js")}"></script>'
        web_content.head += f'<script src="{versioned_web_asset("engine.js")}"></script>'
        web_content.head += f'<script src="{versioned_web_asset("MagneticSelect.js")}"></script>'
        web_content.head += f'<script defer src="{web_assets_root}/icon_modal.js"></script>'
        web_content.head += f'<script defer src="{web_assets_root}/rename_dialog.js"></script>'
        web_content.head += f'<script defer src="{versioned_web_asset("move_to_dialog.js")}"></script>'
        web_content.head += f'<script defer src="{web_assets_root}/add_subdeck_dialog.js"></script>'
        web_content.head += f'<script defer src="{web_assets_root}/create_deck_dialog.js"></script>'
        web_content.head += f'<script defer src="{web_assets_root}/delete_deck_dialog.js"></script>'
        if not is_shima:
            web_content.head += f'<script src="{versioned_web_asset("Particles.js")}"></script>'
            web_content.head += f'<script src="{versioned_web_asset("heatmap.js")}"></script>'
            web_content.head += f'<script src="{web_assets_root}/notifications.js"></script>'
        web_content.head += mac_titlebar.inset_css("deck_browser")

        # Inject heatmap data for robust rendering
        if not is_shima and "heatmap" in conf.get("onigiriWidgetLayout", {}).get("grid", {}):
            try:
                h_data, h_conf = heatmap.get_heatmap_and_config()
                web_content.head += f"""
                <script>
                    window.onigiriHeatmapData = {json.dumps(h_data)};
                    window.onigiriHeatmapConfig = {json.dumps(h_conf)};
                </script>
                """
            except Exception:
                pass
        
    elif is_reviewer:
        from .rendering import reviewer_dock, reviewer_flags, reviewer_more_menu

        web_content.head += '<script>' + reviewer_flags.settings_script(conf, addon_path, addon_package) + '</script>'
        web_content.head += stylesheet_link("reviewer_flags.css")
        web_content.head += f'<script src="{versioned_web_asset("reviewer_flags.js")}"></script>'
        web_content.head += reviewer_more_menu.reviewer_head_assets(addon_package, conf)
        web_content.head += f'<script src="{versioned_web_asset("reviewer_more_menu.js")}"></script>'
        silent_notifs = "true" if conf.get("onigiri_reviewer_silent_notifications", False) else "false"
        patcher.set_main_webview_background_color(patcher._reviewer_base_bg_color(conf))
        web_content.head += notification_duration_script(conf)
        web_content.head += patcher.generate_reviewer_background_css(addon_path)
        dock_mode = reviewer_dock.dock_mode(conf)
        top_bar_html, top_bar_css = reviewer_dock.generate_top_bar_html_and_css(
            conf, include_overview_class=False
        )
        reviewer_shadow_css = (
            patcher.generate_scoped_main_font_css(addon_package, "#onigiri-reviewer-header")
            + patcher.generate_box_effect_button_vars_css(
                conf,
                selector="#onigiri-reviewer-header",
                night_selector=":host(.night-mode) #onigiri-reviewer-header",
            )
            + top_bar_css
        )
        reviewer_shadow_css = reviewer_shadow_css.replace(
            ".night_mode #onigiri-reviewer-header",
            ":host(.night-mode) #onigiri-reviewer-header",
        ).replace(
            ".night_mode .onigiri-island-shell",
            ":host(.night-mode) .onigiri-island-shell",
        )
        # Chromium resolves document fonts for the shadow header, but ignores
        # @font-face declarations inside the shadow tree. Register faces in
        # the head while keeping typography selectors isolated in the shadow.
        font_faces = re.findall(r"@font-face\s*\{[^{}]*\}", reviewer_shadow_css)
        if font_faces:
            web_content.head += '<style id="onigiri-reviewer-font-faces">' + "\n".join(font_faces) + '</style>'
            reviewer_shadow_css = re.sub(r"@font-face\s*\{[^{}]*\}", "", reviewer_shadow_css)
        notification_css_text = ""
        try:
            notification_css_text = patcher._read_cached_text_file(
                os.path.join(addon_path, "web", "notifications.css")
            )
        except Exception:
            pass
            
        reviewer_shadow_css += f"\n<style id=\"onigiri-notification-shadow-css\">\n{notification_css_text}\n</style>"
        
        js_injector = f"""
        <script>
            window.onigiriIsReviewerCardWebview = true;
            window.onigiriReviewerDockMode = {json.dumps(dock_mode)};
            window.onigiriSilentNotifications = {silent_notifs};
            window.onigiriNotificationCssText = {json.dumps(notification_css_text)};
            window.onigiriNotificationPositionCssText = {json.dumps(generate_notification_position_css_text(conf))};
            window.onigiriNotificationMode = {json.dumps(conf.get("onigiri_reviewer_notification_mode", "classic"))};

            document.addEventListener('DOMContentLoaded', function() {{
                const hostId = 'onigiri-reviewer-ui-host';
                const topBarHtml = {json.dumps(top_bar_html)};
                const topBarCss = {json.dumps(reviewer_shadow_css)};

                const isNightMode = () => {{
                    const root = document.documentElement;
                    const body = document.body;
                    return [root, body].some((el) => el && (
                        el.classList.contains('night-mode') ||
                        el.classList.contains('nightMode') ||
                        el.classList.contains('night_mode')
                    ));
                }};

                const ensureHost = () => {{
                    let host = document.getElementById(hostId);
                    if (!host) {{
                        host = document.createElement('div');
                        host.id = hostId;
                        document.body.appendChild(host);
                    }}
                    host.style.cssText = [
                        'all: initial !important',
                        'position: fixed !important',
                        'inset: 0 !important',
                        'display: block !important',
                        'width: auto !important',
                        'height: auto !important',
                        'margin: 0 !important',
                        'padding: 0 !important',
                        'border: 0 !important',
                        'background: transparent !important',
                        'z-index: 2147483000 !important',
                        'pointer-events: none !important',
                        'contain: layout style paint !important'
                    ].join(';');
                    host.classList.toggle('night-mode', isNightMode());
                    return host;
                }};

                const insertTopBar = () => {{
                    if (!topBarHtml.trim()) {{
                        return null;
                    }}
                    const host = ensureHost();
                    const shadow = host.shadowRoot || host.attachShadow({{ mode: 'open' }});
                    let headerEl = shadow.getElementById('onigiri-reviewer-header');
                    if (!headerEl) {{
                        shadow.innerHTML = `
                            <style id="onigiri-reviewer-shadow-host-style">
                                :host {{
                                    all: initial;
                                    position: fixed !important;
                                    inset: 0 !important;
                                    display: block !important;
                                    z-index: 2147483000 !important;
                                    pointer-events: none !important;
                                    contain: layout style paint !important;
                                }}
                            </style>
                            ${{topBarCss}}
                            ${{topBarHtml}}
                        `;
                        headerEl = shadow.getElementById('onigiri-reviewer-header');
                        if (window.OnigiriReviewerDock && typeof window.OnigiriReviewerDock.mount === 'function') {{
                            window.OnigiriReviewerDock.mount(shadow);
                        }}
                    }}
                    return headerEl;
                }};

                const headerEl = insertTopBar();
                if (!headerEl) {{
                    return;
                }}

                let headerOffsetRaf = 0;
                const updateHeaderOffset = () => {{
                    const host = document.getElementById(hostId);
                    const shadow = host && host.shadowRoot;
                    const header = shadow && shadow.getElementById('onigiri-reviewer-header');
                    if (!header) {{
                        return;
                    }}
                    const styles = window.getComputedStyle(header);
                    const marginTop = parseFloat(styles.marginTop) || 0;
                    const marginBottom = parseFloat(styles.marginBottom) || 0;
                    const nextOffset = Math.ceil(header.offsetHeight + marginTop + marginBottom);
                    if (nextOffset !== window.onigiriReviewerHeaderOffsetPx) {{
                        window.onigiriReviewerHeaderOffsetPx = nextOffset;
                        window.dispatchEvent(new CustomEvent('onigiri-reviewer-header-offset', {{
                            detail: {{ offset: nextOffset }}
                        }}));
                    }}
                    applyQaOffset(nextOffset);
                }};
                const scheduleHeaderOffset = () => {{
                    if (headerOffsetRaf) return;
                    headerOffsetRaf = window.requestAnimationFrame(() => {{
                        headerOffsetRaf = 0;
                        updateHeaderOffset();
                    }});
                }};
                window.onigiriRefreshReviewerHeaderOffset = scheduleHeaderOffset;

                const applyQaOffset = (offset) => {{
                    const qa = document.getElementById('qa');
                    if (!qa) {{
                        return;
                    }}
                    if (!qa.dataset.onigiriBaseMarginTop) {{
                        const marginTop = parseFloat(window.getComputedStyle(qa).marginTop) || 0;
                        qa.dataset.onigiriBaseMarginTop = `${{marginTop}}px`;
                    }}
                    const nextVal = `calc(${{qa.dataset.onigiriBaseMarginTop}} + ${{Math.max(0, offset)}}px)`;
                    if (qa.dataset.onigiriAppliedMarginTop === nextVal && qa.style.getPropertyValue('margin-top') === nextVal) {{
                        return;
                    }}
                    qa.dataset.onigiriAppliedMarginTop = nextVal;
                    qa.style.setProperty('margin-top', nextVal, 'important');
                }};

                const updateHostTheme = () => {{
                    const host = document.getElementById(hostId);
                    if (host) {{
                        host.classList.toggle('night-mode', isNightMode());
                    }}
                }};

                updateHostTheme();
                updateHeaderOffset();
                window.addEventListener('resize', scheduleHeaderOffset);

                let resizeObserver = null;
                if ('ResizeObserver' in window) {{
                    resizeObserver = new ResizeObserver(scheduleHeaderOffset);
                    resizeObserver.observe(headerEl);
                }}

                const themeObserver = new MutationObserver(() => {{
                    updateHostTheme();
                    scheduleHeaderOffset();
                    themeObserver.takeRecords();
                }});
                themeObserver.observe(document.documentElement, {{ attributes: true, attributeFilter: ['class'] }});
                if (document.body) {{
                    themeObserver.observe(document.body, {{ attributes: true, attributeFilter: ['class'] }});
                }}

                let qaQueued = false;
                const qaObserver = new MutationObserver(() => {{
                    if (qaQueued) return;
                    qaQueued = true;
                    const flush = () => {{
                        qaQueued = false;
                        applyQaOffset(window.onigiriReviewerHeaderOffsetPx || 0);
                        qaObserver.takeRecords();
                    }};
                    if (typeof queueMicrotask === 'function') queueMicrotask(flush);
                    else Promise.resolve().then(flush);
                }});
                if (document.body) {{
                    qaObserver.observe(document.body, {{ childList: true }});
                }}

                window.addEventListener('pagehide', () => {{
                    if (headerOffsetRaf) {{
                        window.cancelAnimationFrame(headerOffsetRaf);
                        headerOffsetRaf = 0;
                    }}
                    window.removeEventListener('resize', scheduleHeaderOffset);
                    if (resizeObserver) resizeObserver.disconnect();
                    themeObserver.disconnect();
                    qaObserver.disconnect();
                }}, {{ once: true }});
            }});
        </script>
        """
        web_content.head += js_injector
        web_content.head += f'<script src="{versioned_web_asset("reviewer_dock.js")}"></script>'
        web_content.head += f'<script src="{web_assets_root}/notifications.js"></script>'
        try:
            from .gamification import onigimon_hud

            if onigimon_hud.should_inject_reviewer_assets(conf):
                if onigimon_hud.is_hud_enabled(conf):
                    onigimon_hud.ensure_ankimon_hooks()
                web_content.head += onigimon_hud.reviewer_head_assets(addon_package, conf)
        except Exception as exc:
            print(f"Onigiri: Error initializing Onigimon Reviewer HUD assets: {exc}")
    elif is_overview:
        from .rendering import reviewer_dock

        patcher.set_main_webview_background_color(patcher._overview_base_bg_color(conf))
        web_content.head += f'<link rel="stylesheet" href="{web_assets_root}/notifications.css">'
        web_content.head += notification_duration_script(conf)
        existing_markup = (web_content.head or "") + (web_content.body or "")
        if "onigiri-overview-background-style" not in existing_markup and "overview-bg-style" not in existing_markup and "onigiri-background-div" not in existing_markup:
            web_content.head += patcher.generate_overview_background_css(addon_path)
        if "onigiri-reviewer-top-bar-structure" not in existing_markup:
            _top_bar_html, top_bar_css = reviewer_dock.generate_top_bar_html_and_css(
                conf, include_overview_class=True
            )
            web_content.head += top_bar_css
        if "web/overview.css" not in existing_markup and "web/congrats.css" not in existing_markup:
            web_content.head += stylesheet_link("overview.css")
        if "web/overview_stats.css" not in existing_markup:
            web_content.head += stylesheet_link("overview_stats.css")
        if "onigiri-font-styles" not in existing_markup:
            web_content.head += patcher.generate_font_css(addon_package)
        if "onigiriReviewerDockMode" not in existing_markup:
            dock_mode = reviewer_dock.dock_mode(conf)
            web_content.head += f"<script>window.onigiriReviewerDockMode = {json.dumps(dock_mode)};</script>"
        if "web/reviewer_dock.js" not in existing_markup:
            web_content.head += f'<script src="{versioned_web_asset("reviewer_dock.js")}"></script>'
        web_content.head += f'<script src="{web_assets_root}/notifications.js"></script>'
        web_content.head += mac_titlebar.inset_css("page")
    if is_reviewer_bottom_bar:
        from .rendering import reviewer_more_menu

        patcher.apply_reviewer_bottom_bar_height(conf)
        web_content.head += patcher.generate_reviewer_bottom_bar_background_css(addon_path)
        web_content.head += patcher.generate_reviewer_buttons_css(conf)
        web_content.head += patcher.generate_reviewer_font_css(addon_package)
        web_content.head += reviewer_more_menu.bottom_bar_assets()
    elif (is_top_toolbar or is_bottom_toolbar):
        if not should_hide:
            web_content.head += patcher.generate_toolbar_background_css(addon_path)
            if is_top_toolbar:
                # Anki's own toolbar is still on screen; keep it clear of the
                # traffic lights now that the page starts at the window's edge.
                web_content.head += mac_titlebar.inset_css("toolbar")

    if kioku.uses_kioku_webviews():
        if is_deck_browser:
            web_content.head += stylesheet_link("kioku_deck_browser.css")
        elif is_reviewer_bottom_bar:
            web_content.head += (
                "<script>document.documentElement.classList.add('onigiri-kioku-reviewer');</script>"
                + stylesheet_link("kioku_reviewer.css")
            )

# Delegate to the webview_handlers module
_on_webview_cmd = webview_handlers.handle_webview_cmd

def maybe_show_welcome_popup():
    """Legacy welcome popup disabled."""
    return

# --- SHOP MENU SETUP ---
def setup_shop_menu():
    """Adds the Shop entry to the Tools menu."""

    


def initialize_enabled_gamification_hooks():
    """Load gamification modules with answer/state hooks only when they are enabled."""
    try:
        conf = config.get_config_readonly()
        restaurant_conf = conf.get("restaurant_level", {})
        if not restaurant_conf:
            restaurant_conf = conf.get("achievements", {}).get("restaurant_level", {})
        if restaurant_conf.get("enabled", False):
            from .gamification import nook_level  # noqa: F401

        onigimon_conf = conf.get("onigimon", {})
        if onigimon_conf.get("enabled", False):
            from .gamification import onigimon  # noqa: F401

        mochi_conf = conf.get("mochi_messages", {})
        if mochi_conf.get("enabled", False):
            from .gamification import mochi_messages  # noqa: F401

        focus_conf = conf.get("achievements", {}).get("focusDango", {})
        if focus_conf.get("enabled", False):
            from .gamification import focus_dango

            focus_dango.setup_focus_dango()
        else:
            fd_mod = sys.modules.get(f"{__name__}.gamification.focus_dango")
            if fd_mod is not None and hasattr(fd_mod, "set_focus_dango_enabled"):
                fd_mod.set_focus_dango_enabled(False)
    except Exception as e:
        print(f"Onigiri: Error initializing enabled gamification hooks: {e}")


def verify_coin_integrity():
    """Verify coin integrity on startup to prevent cheating."""
    try:
        import hashlib

        def generate_coin_token(coins: int) -> str:
            data = f"{coins}:onigiri_secret_salt_2024"
            return hashlib.sha256(data.encode()).hexdigest()

        def verify_coin_data(coins: int, token: str) -> bool:
            return token == generate_coin_token(coins)

        # Resolve the profile-specific gamification file (same logic as GamificationData)
        try:
            profile_name = mw.pm.name or "default"
        except Exception:
            profile_name = "default"
        gamification_file = os.path.join(addon_path, 'user_files', f'gamification_{profile_name}.json')
        if os.path.exists(gamification_file):
            # Go through safe_storage rather than a raw r+/truncate: this is the
            # progress file, so it deserves the same atomic swap, .bak and
            # mirror every other writer uses. A half-written file here read as
            # "no progress" on the next launch.
            safe_storage.flush_pending(gamification_file)
            data = safe_storage.read_progress_json(gamification_file)
            if isinstance(data.get("restaurant_level"), dict):
                restaurant_data = data["restaurant_level"]
                coins = int(restaurant_data.get('taiyaki_coins') or 0)
                security_token = restaurant_data.get('_security_token')
                
                if security_token is None:
                    # First time - generate token
                    print("[ONIGIRI SECURITY] Generating initial security token")
                    security_token = generate_coin_token(coins)
                    restaurant_data['_security_token'] = security_token
                    safe_storage.atomic_write_json(gamification_file, data)
                elif not verify_coin_data(coins, security_token):
                    # Older independent writers could leave a stale token.
                    # A local checksum cannot prove tampering, and resetting
                    # a legitimate upgraded balance would destroy progress.
                    safe_storage.backup_before_upgrade()
                    restaurant_data['_security_token'] = generate_coin_token(coins)
                    safe_storage.atomic_write_json(gamification_file, data)
                    print("[Onigiri] Refreshed the legacy coin checksum; balance preserved")
                else:
                    # Token is valid - ensure config.json does NOT have coins
                    # Check RAW config to see if it exists on disk
                    raw_conf = mw.addonManager.getConfig(addon_package)
                    needs_save = False
                    
                    if raw_conf and 'achievements' in raw_conf and 'restaurant_level' in raw_conf['achievements']:
                        if 'taiyaki_coins' in raw_conf['achievements']['restaurant_level']:
                            print("[ONIGIRI SECURITY] Removing taiyaki_coins from config.json (cleanup)")
                            # We use config.get_config() to get the clean version (which already strips it)
                            # and then save that to overwrite the dirty file.
                            conf = config.get_config()
                            
                            # Sync items/theme to config just in case
                            conf['achievements']['restaurant_level']['owned_items'] = restaurant_data.get('owned_items', ['default'])
                            conf['achievements']['restaurant_level']['current_theme_id'] = restaurant_data.get('current_theme_id', 'default')
                            
                            config.write_config(conf)
                            needs_save = True
                            
                    if not needs_save:
                        # If we didn't need to clean up coins, check if we need to sync items
                        # This is optional but good for consistency
                        pass
    except Exception as e:
        print(f"[ONIGIRI SECURITY] Error verifying coin integrity: {e}")


def apply_full_hide_mode():
    """Hide the menu bar on Windows and Linux if Full Hide Mode is enabled.

    Uses Anki's own ``hide_menubar()``/``show_menubar()`` (which collapses the
    menubar height rather than calling ``menuBar().hide()``) so Qt keeps
    menubar QAction shortcuts such as Ctrl+Z (Undo) active.
    """
    import platform
    conf = config.get_config_readonly()
    full_hide = conf.get("fullHideMode", False)

    # Only hide menu bar on Windows and Linux, not macOS
    system = platform.system()
    if full_hide and system in ["Windows", "Linux"]:
        if hasattr(mw, "hide_menubar"):
            mw.hide_menubar()
        elif hasattr(mw, "menuBar") and mw.menuBar():
            mw.menuBar().setFixedHeight(0)
    else:
        if hasattr(mw, "show_menubar"):
            mw.show_menubar()
        elif hasattr(mw, "menuBar") and mw.menuBar():
            mw.menuBar().setMaximumHeight(16777215)
            mw.menuBar().show()


def setup_global_hooks():
    """
    Sets up global hooks and initial patches that do NOT depend on a loaded profile.
    This runs when the main window initializes.
    """
    # Move UI patching to initial_setup so it happens after mw.col is initialized.
    # We rely on using 'wrap' for compatibility, so it's safe to run this later.
    patcher.apply_patches()
    from .core import webengine_diagnostics
    webengine_diagnostics.install(mw)
    if not kioku.uses_kioku_webviews():
        patcher.install_main_webview_resize_repaint_guard()
    bento_api.register_api()
    bento_api.ensure_bento_shortcut()
    from .core.settings_shortcut import install_settings_shortcut
    install_settings_shortcut()
    from .rendering import reviewer_more_menu
    reviewer_more_menu.install_reviewer_more_menu_override()
    menu_buttons.setup_onigiri_menu(addon_path)
    
    # Install the toolbar bridge AFTER other addons have loaded their hooks
    sidebar_api.ensure_capture_hook_is_last()
    learner_stats_widget.init()

def migrate_nook_level_names():
    """One-time rename: the level system used to be called "Restaurant Level".
    Saved configs and per-profile game state still carry that title, so the UI
    keeps saying Restaurant Level even though every default is Nook Level now.
    Normalize it in the add-on config, in the saved widget-layout tile name, and
    in the profile's gamification state. Idempotent — only writes when it finds
    a stale value."""
    try:
        conf = config.get_config()
        needs_write = False

        rl_conf = conf.get("restaurant_level")
        if isinstance(rl_conf, dict) and rl_conf.get("name") == "Restaurant Level":
            rl_conf["name"] = "Nook Level"
            needs_write = True

        rl_tile = conf.get("onigiriWidgetLayout", {}).get("grid", {}).get("restaurant_level")
        if isinstance(rl_tile, dict) and rl_tile.get("display_name") == "Restaurant Level":
            rl_tile["display_name"] = "Nook Level"
            needs_write = True

        if needs_write:
            config.write_config(conf)

        profile_name = mw.pm.name if mw.pm else None
        if profile_name:
            gam_path = os.path.join(addon_path, "user_files", f"gamification_{profile_name}.json")
            if os.path.exists(gam_path):
                gam_data = safe_storage.read_progress_json(gam_path)
                rl_state = gam_data.get("restaurant_level")
                if isinstance(rl_state, dict) and rl_state.get("name") == "Restaurant Level":
                    rl_state["name"] = "Nook Level"
                    safe_storage.atomic_write_json(gam_path, gam_data)
    except Exception as e:
        print(f"[Onigiri] Nook Level name migration skipped: {e}")


def migrate_sidebar_slideshow_mode():
    """Retire the Sidebar slideshow without discarding its first picture."""
    try:
        if config.get_collection_config("modern_menu_sidebar_bg_type", "color") != "slideshow":
            return
        images = config.get_collection_config("modern_menu_sidebar_slideshow_images", []) or []
        first_image = next((str(name) for name in images if name), "")
        if first_image and not config.get_collection_config("modern_menu_sidebar_bg_image", ""):
            config.set_collection_config("modern_menu_sidebar_bg_image", first_image)
        config.set_collection_config(
            "modern_menu_sidebar_bg_type",
            "image_color" if first_image else "color",
        )
    except Exception as exc:
        print(f"[Onigiri] Sidebar slideshow migration skipped: {exc}")


def migrate_profile_level_color_default():
    """Fill an absent Profile Level bar color once per collection.

    Older releases stored ``#4C85AF`` explicitly. Preserve it, since it can
    also be a deliberate user choice, and seed only collections without a color.
    """
    try:
        marker = "_onigiri_profile_level_color_default_migrated"
        if config.get_collection_config(marker, False):
            return
        current = config.get_collection_config(
            "onigiri_profile_level_bar_custom_color", ""
        )
        if not current:
            config.set_collection_config(
                "onigiri_profile_level_bar_custom_color",
                config.DEFAULT_PROFILE_LEVEL_COLOR,
            )
        config.set_collection_config(marker, True)
    except Exception as exc:
        print(f"[Onigiri] Profile Level color migration skipped: {exc}")


def on_profile_did_open():
    """
    Runs when a profile is successfully loaded.
    Logic that requires access to `mw.col` (collection/database/config) goes here.
    """
    config.invalidate_collection_config_cache()
    patcher.clear_render_caches()
    # Register Allo Variable (the add-on's default typeface) into Qt so native
    # dialogs that set font-family: 'Allo Variable' in QSS resolve it.
    try:
        from .ui_kit.fonts import register_default_font_qt
        register_default_font_qt(addon_path)
    except Exception as e:
        print(f"[Onigiri] Could not register Allo Variable font: {e}")

    migrate_nook_level_names()
    migrate_sidebar_slideshow_mode()
    migrate_profile_level_color_default()

    # Now it is safe to patch overview since mw.col is available
    patcher.patch_overview()
    patcher.ensure_synapsepro_overview_bridge_hook()
    QTimer.singleShot(700, patcher.ensure_synapsepro_overview_bridge_hook)
    QTimer.singleShot(1500, patcher.ensure_synapsepro_overview_bridge_hook)
    QTimer.singleShot(3000, patcher.ensure_synapsepro_overview_bridge_hook)
    QTimer.singleShot(6000, patcher.ensure_synapsepro_overview_bridge_hook)
    patcher.apply_synapsepro_sidebar_visibility()

    # Apply Full Hide Mode (hide menu bar on Windows/Linux)
    apply_full_hide_mode()

    # Merge the macOS window title bar into the page (macOS only). Qt only has
    # the native window handle once the window is on screen, so give it a beat.
    mac_titlebar.refresh()
    QTimer.singleShot(300, mac_titlebar.refresh)

    # Apply the chosen app icon (macOS, Windows, and Linux).
    mac_app_icon.refresh()
    QTimer.singleShot(300, mac_app_icon.refresh)

    # Verify coin integrity after the initial UI has had a chance to render.
    QTimer.singleShot(1500, verify_coin_integrity)
    
    # Initialize the Shop Menu Item (requires mw.col)
    setup_shop_menu()

    # Register optional game hooks after startup, and only for enabled features.
    QTimer.singleShot(1000, initialize_enabled_gamification_hooks)
    # Bento add-ons may register their widgets during profile initialization.
    # Re-evaluate after that window: the menu stays absent when none exist and
    # appears once there is something useful to open.
    QTimer.singleShot(1200, bento_api.ensure_bento_shortcut)

    # Show birthday popup if it's the user's birthday (requires mw.col)
    # Delay to ensure the main window is fully rendered before opening a dialog.
    def maybe_show_birthday_popup():
        from .dialogs import birthday_dialog

        try:
            birthday_dialog.maybe_show_birthday_popup()
        except Exception as e:
            print(f"[Onigiri] Could not show birthday popup: {e}")

    QTimer.singleShot(6500, maybe_show_birthday_popup)

    # Menu styling disabled per user request
    # patcher.apply_menu_styling()

    # Ensure our sidebar hook runs last (again) just in case other add-ons loaded late
    sidebar_api.ensure_capture_hook_is_last()
    # Force toolbar redraw so our hook (now last) captures all external links
    try:
        mw.toolbar.draw()
    except Exception as e:
        pass

    # Register FSRS4Anki Helper's sidebar entry, if the addon is installed
    fsrs_helper_integration.setup_fsrs_helper_integration()

    # Ensure Kome inline embeds (Add/Browse/Stats/Settings) close before any
    # state transition (including pressing D while already in deckBrowser).
    if not getattr(mw, "_onigiri_move_to_state_patched", False):
        try:
            _orig_move_to_state = mw.moveToState

            def _onigiri_move_to_state(state, *args, **kwargs):
                _close_kome_inline_embeds()
                return _orig_move_to_state(state, *args, **kwargs)

            mw.moveToState = _onigiri_move_to_state
            mw._onigiri_move_to_state_patched = True
        except Exception:
            pass

# --- INITIALIZATION ---

# Move UI patching to top-level so it happens during module load.
# This ensures Onigiri's hooks and wraps are established before other add-ons
# might overwrite them, and prevents unstyled flashes.
# NOTE: patch_congrats_page is safe to run here as it doesn't access mw.col immediately.
patcher.patch_congrats_page()

# Preserve Anki's native deck renderer for Kome, while keeping Classic's
# established replacement as the default. Dispatching on every render makes a
# theme change take effect immediately without a restart.
_anki_render_page = DeckBrowser._renderPage
_anki_render_deck_node = DeckBrowser._render_deck_node


def _render_selected_deck_browser(deck_browser, *args, **kwargs):
    if (getattr(deck_browser, "_onigiri_native_fallback", False)
            and getattr(deck_browser, "_onigiri_native_fallback_collection", None) is deck_browser.mw.col):
        # Keep this profile session on one renderer. Native _renderPage is
        # asynchronous; switching back early can style its late result as a
        # dashboard. Native failures can still be retried by a later refresh.
        return _anki_render_page(deck_browser, reuse=False)
    deck_browser._onigiri_native_fallback_collection = None
    # Ready-to-go filtered decks are hidden from both deck lists. Restore any
    # unfinished cards before either renderer calculates the visible counts.
    try:
        from .study_tools import ready_to_go

        ready_to_go.restore_internal_cards(deck_browser.mw.col)
    except Exception as exc:
        print(f"Onigiri: could not restore Ready-to-go cards: {exc}")

    deck_browser._onigiri_native_fallback = False
    try:
        conf = config.get_config_readonly()
        if _kome_theme_selected(conf):
            return _anki_render_page(deck_browser, *args, **kwargs)
        _close_kome_inline_embeds()
        if _shima_theme_selected(conf):
            return shima_theme.render_deck_browser(deck_browser, *args, **kwargs)
        return onigiri_renderer.render_onigiri_deck_browser(
            deck_browser, *args, **kwargs
        )
    except Exception:
        if getattr(deck_browser.mw, "col", None) is None:
            raise
        import traceback

        traceback.print_exc()
        # Profile-session fallback, retried after reopen/restart. Saved themes,
        # filters, games and layouts are not rewritten or reset.
        deck_browser._onigiri_native_fallback = True
        deck_browser._onigiri_native_fallback_collection = deck_browser.mw.col
        _close_kome_inline_embeds()
        # Fetch fresh native RenderData: a failed custom render can leave a
        # partial cache, and native rendering completes asynchronously.
        result = _anki_render_page(deck_browser, reuse=False)
        patcher._set_web_visible(mw.toolbar.web, True)
        patcher._set_web_visible(mw.bottomWeb, True)
        return result


def _render_selected_deck_node(deck_browser, *args, **kwargs):
    if getattr(deck_browser, "_onigiri_native_fallback", False):
        return _anki_render_deck_node(deck_browser, *args, **kwargs)
    conf = config.get_config_readonly()
    if _kome_theme_selected(conf):
        return _anki_render_deck_node(deck_browser, *args, **kwargs)
    return patcher._onigiri_render_deck_node(deck_browser, *args, **kwargs)


DeckBrowser._renderPage = _render_selected_deck_browser
DeckBrowser._render_deck_node = _render_selected_deck_node

def on_deck_browser_did_render(deck_browser: DeckBrowser):
    if getattr(deck_browser, "_onigiri_native_fallback", False):
        patcher._update_toolbar_visibility(mw.state, mw.state)
        return
    conf = config.get_config_readonly()
    if _kome_theme_selected(conf):
        _load_kome_theme().on_deck_browser_did_render(deck_browser)
        return
    # Kome hides native chrome after its render. Re-applying Classic's own
    # visibility policy here makes switching back restore the exact Focus mode
    # state immediately instead of waiting for another navigation event.
    try:
        patcher._update_toolbar_visibility(mw.state, mw.state)
    except Exception:
        pass
    # Update sync status indicator (force=True because deckBrowser HTML just re-rendered)
    update_sync_status_indicator(force=True)
    _update_card_editing_dim_state()


def on_kome_deck_browser_will_render_content(deck_browser, content):
    """Add Kome's native-renderer content only while that theme is active."""
    if not getattr(deck_browser, "_onigiri_native_fallback", False) and _kome_theme_selected():
        _load_kome_theme().on_deck_browser_will_render_content(
            deck_browser, content
        )


def on_kome_js_message(handled, message, context):
    """Route Kome's deck/sidebar commands without installing a second add-on."""
    if not _kome_theme_selected() and not (isinstance(message, str) and message.startswith("ba:donut-open:")):
        return handled
    return _load_kome_theme()._on_js_message(handled, message, context)

_last_pushed_sync_status = None
_last_pushed_sync_web_id = None


def update_sync_status_indicator(force: bool = False):
    """Updates the sync status indicator in the Onigiri menu."""
    global _last_pushed_sync_status, _last_pushed_sync_web_id
    try:
        if getattr(mw, "state", None) != "deckBrowser":
            return
        if _kome_theme_selected():
            return
        web = getattr(getattr(mw, "deckBrowser", None), "web", None)
        if not web:
            return
        sync_status = patcher.get_sync_status()
        web_id = id(web)
        if not force and web_id == _last_pushed_sync_web_id and sync_status == _last_pushed_sync_status:
            return
        _last_pushed_sync_web_id = web_id
        _last_pushed_sync_status = sync_status
        web.eval(f"if (typeof SyncStatusManager !== 'undefined') {{ SyncStatusManager.setSyncStatus('{sync_status}'); }}")
    except Exception:
        pass

def on_sync_will_start():
    """Called before Anki syncs - pack Onigiri data."""
    update_sync_status_indicator()
    # Game state writes are queued off the reviewer's hot path; the zip must
    # not pick up a stale copy of them.
    try:
        safe_storage.flush_pending()
    except Exception as e:
        print(f"[Onigiri] storage flush failed: {e}")
    if onigiri_sync.is_enabled() and mw.pm.media_syncing_enabled() and onigiri_sync.media_has_synced():
        try:
            onigiri_sync.pack_user_files()
        except Exception as exc:
            print(f"Onigiri Sync: could not prepare the media snapshot: {exc}")

def on_sync_did_finish():
    """Refresh Anki's collection sync indicator."""
    config.invalidate_collection_config_cache()
    patcher.clear_render_caches()
    if hasattr(patcher, "invalidate_sync_status_cache"):
        patcher.invalidate_sync_status_cache()
    update_sync_status_indicator(force=True)


_onigiri_applying_media_sync = False


def _apply_onigiri_sync_choice(collection, profile, cloud, choice, resolving=False):
    global _onigiri_applying_media_sync
    try:
        if mw.col is not collection or mw.pm.name != profile or not onigiri_sync.is_enabled():
            return
        if not safe_storage.flush_pending():
            return
        if choice == "cloud":
            if not onigiri_sync.unpack_user_files(cloud):
                return
            from .core.refresh import schedule_ui_refresh

            schedule_ui_refresh(0)
            if not resolving:
                return
        elif choice != "local":
            return

        path = onigiri_sync.get_sync_file_path()
        previous = os.stat(path).st_mtime_ns if path and os.path.isfile(path) else None
        if not onigiri_sync.pack_user_files(force=cloud is not None, resolved=cloud):
            return
        # On first sync, pull before publishing. A conflict choice or a change
        # made during sync may also have produced a new snapshot just now.
        if path and os.path.isfile(path) and os.stat(path).st_mtime_ns != previous:
            mw.media_syncer.start()
    except Exception as exc:
        print(f"Onigiri Sync: could not process completed media sync: {exc}")
    finally:
        _onigiri_applying_media_sync = False


def on_onigiri_media_sync_progress(progress):
    from aqt.utils import tr as anki_tr

    global _onigiri_applying_media_sync
    if (_onigiri_applying_media_sync or progress != anki_tr.sync_media_complete() or not mw.col
            or not mw.pm.media_syncing_enabled() or not onigiri_sync.is_enabled()):
        return
    _onigiri_applying_media_sync = True
    try:
        if not safe_storage.flush_pending():
            _onigiri_applying_media_sync = False
            return
        collection, profile = mw.col, mw.pm.name
        onigiri_sync.mark_media_synced()
        cloud = onigiri_sync.cloud_archive()
        if cloud is not None and onigiri_sync.needs_resolution(cloud):
            from .dialogs.sync_ui import show_sync_conflict_dialog

            show_sync_conflict_dialog(
                mw, cloud,
                lambda choice: _apply_onigiri_sync_choice(collection, profile, cloud, choice, resolving=True),
            )
        else:
            _apply_onigiri_sync_choice(collection, profile, cloud, "cloud" if cloud else "local")
    except Exception as exc:
        _onigiri_applying_media_sync = False
        print(f"Onigiri Sync: could not open the media snapshot: {exc}")


def _flush_pending_deferred():
    try:
        safe_storage.flush_pending()
    except Exception as e:
        print(f"[Onigiri] storage flush failed: {e}")


def on_state_change(new_state, old_state):
    """Called when Anki's state changes - update sync indicator."""
    _close_kome_inline_embeds()
    update_sync_status_indicator()
    # Defer game-state fsync/backup rotation to the next event-loop turn so
    # screen transitions paint immediately without disk-I/O stutter.
    try:
        QTimer.singleShot(0, _flush_pending_deferred)
    except Exception:
        _flush_pending_deferred()
      
def on_deck_browser_will_show(deck_browser: DeckBrowser):
    """
    Ensures that Onigiri takes control of external hooks at the last possible moment,
    right before the deck browser is displayed for the first time. This guarantees
    that other add-ons have had time to register their hooks.
    """
    patcher.take_control_of_deck_browser_hook()

def on_show_icon_chooser(deck_id):
    """Opens the in-page icon chooser for the deck."""
    if getattr(mw, "deckBrowser", None):
        webview_handlers._open_icon_modal(mw.deckBrowser, str(deck_id))

def on_deck_options_shown(menu, deck_id):
    """Appends the 'Change Icon' action to the deck options menu."""
    a = menu.addAction(tr("change_icon"))
    a.triggered.connect(lambda _, did=deck_id: on_show_icon_chooser(did))



def _storage_mirror_on_close():
    """
    Copy the critical user_files to the backup outside addons21. Profile close
    is the last moment the data is final, and it is the copy that survives a
    manual reinstall or someone deleting the add-on folder.
    """
    _close_kome_inline_embeds(clear_caches=True)
    _WEB_ASSET_VERSION_CACHE.clear()
    config.invalidate_collection_config_cache()
    patcher.clear_render_caches()
    for mod_suffix, fn_name in (
        ("study_tools.pomodoro", "cleanup_on_profile_close"),
        ("bento_widgets.berry", "stop_polling"),
        ("bento_widgets.common", "clear_asset_caches"),
        ("settings_web.render", "clear_transient_caches"),
        ("api.widget_settings", "clear_image_uri_cache"),
    ):
        mod = sys.modules.get(f"{__name__}.{mod_suffix}")
        fn = getattr(mod, fn_name, None) if mod is not None else None
        if callable(fn):
            try:
                fn()
            except Exception as e:
                print(f"[Onigiri] {mod_suffix}.{fn_name} failed: {e}")
    try:
        safe_storage.flush_pending()
    except Exception as e:
        print(f"[Onigiri] storage flush failed: {e}")
    try:
        safe_storage.mirror_all()
    except Exception as e:
        print(f"[Onigiri] storage mirror failed: {e}")


# Card Adding / Editing Dim Effect logic
import weakref

_active_card_editors = weakref.WeakSet()
_observed_card_editors = weakref.WeakSet()
_card_editor_dim_filter = None


class _CardEditorDimFilter(QObject):
    """Track card-editor show/hide/close without retaining strong references."""

    def eventFilter(self, obj, event):
        try:
            etype = event.type()
            if etype in (QEvent.Type.Close, QEvent.Type.Hide):
                _active_card_editors.discard(obj)
                _schedule_dim_update()
            elif etype == QEvent.Type.Show:
                _active_card_editors.add(obj)
                _schedule_dim_update()
        except Exception:
            pass
        return False


def _get_card_editor_dim_filter():
    global _card_editor_dim_filter
    if _card_editor_dim_filter is None:
        try:
            _card_editor_dim_filter = _CardEditorDimFilter(mw)
        except Exception:
            _card_editor_dim_filter = _CardEditorDimFilter()
    return _card_editor_dim_filter


def _on_card_editor_destroyed(*_args):
    _schedule_dim_update()


def _is_card_editing_active() -> bool:
    try:
        from aqt import dialogs
        for name in ("AddCards", "EditCurrent"):
            if name in dialogs._dialogs:
                inst = dialogs._dialogs[name][1]
                if inst is not None and inst.isVisible():
                    return True
    except Exception:
        pass

    stale = []
    active = False
    for win in list(_active_card_editors):
        try:
            if win and win.isVisible():
                active = True
            else:
                stale.append(win)
        except Exception:
            stale.append(win)
    for win in stale:
        try:
            _active_card_editors.discard(win)
        except Exception:
            pass
    return active

def _apply_card_editing_dim(dimmed: bool):
    js = f"if (window.OnigiriEngine && typeof window.OnigiriEngine.setCardEditingDim === 'function') {{ window.OnigiriEngine.setCardEditingDim({'true' if dimmed else 'false'}); }} else {{ document.body.classList.toggle('is-card-editing', {'true' if dimmed else 'false'}); }}"
    seen_webs = set()
    candidates = [
        getattr(mw, 'web', None),
        getattr(getattr(mw, 'deckBrowser', None), 'web', None),
        getattr(getattr(mw, 'overview', None), 'web', None),
        getattr(getattr(mw, 'reviewer', None), 'web', None),
    ]
    for web in candidates:
        if web is None or id(web) in seen_webs:
            continue
        seen_webs.add(id(web))
        try:
            web.eval(js)
        except Exception:
            pass

_last_card_editing_dimmed = None


def _update_card_editing_dim_state(only_if_changed: bool = False):
    global _last_card_editing_dimmed
    is_dimmed = _is_card_editing_active()
    if only_if_changed and is_dimmed == _last_card_editing_dimmed:
        return
    _last_card_editing_dimmed = is_dimmed
    _apply_card_editing_dim(is_dimmed)

def _schedule_dim_update():
    _update_card_editing_dim_state()
    try:
        QTimer.singleShot(50, lambda: _update_card_editing_dim_state(only_if_changed=True))
        QTimer.singleShot(200, lambda: _update_card_editing_dim_state(only_if_changed=True))
    except Exception:
        pass

def _register_card_editor_window(win):
    if not win:
        _schedule_dim_update()
        return
    try:
        _active_card_editors.add(win)
    except TypeError:
        _schedule_dim_update()
        return
    _schedule_dim_update()

    if win in _observed_card_editors:
        return
    _observed_card_editors.add(win)

    try:
        win.installEventFilter(_get_card_editor_dim_filter())
    except Exception:
        pass

    try:
        if hasattr(win, 'destroyed'):
            win.destroyed.connect(_on_card_editor_destroyed)
    except Exception:
        pass

    try:
        if hasattr(win, 'finished'):
            win.finished.connect(_on_card_editor_destroyed)
    except Exception:
        pass

def _on_add_cards_did_init(add_cards):
    _register_card_editor_window(add_cards)

def _on_editor_did_init(editor):
    parent_win = None
    if hasattr(editor, 'parentWindow') and editor.parentWindow:
        parent_win = editor.parentWindow
    elif hasattr(editor, 'widget') and editor.widget:
        try:
            parent_win = editor.widget.window()
        except Exception:
            pass
    if parent_win and parent_win != mw:
        _register_card_editor_window(parent_win)

gui_hooks.add_cards_did_init.append(_on_add_cards_did_init)
gui_hooks.editor_did_init.append(_on_editor_did_init)

# Hook Registration
from .gamification.oneko import runtime as oneko_runtime

oneko_runtime.register()
gui_hooks.main_window_did_init.append(setup_global_hooks)
gui_hooks.main_window_did_init.append(mac_app_icon.refresh)
gui_hooks.profile_will_close.append(_storage_mirror_on_close)
gui_hooks.profile_did_open.append(on_profile_did_open)

def _hashi_notes_purge():
    """Runs the Hashi Notes retention/trash sweep once per collection load."""
    try:
        from .study_tools import hashi_notes
        hashi_notes.purge_expired()
    except Exception as e:
        print(f"Hashi Notes: purge hook error: {e}")
gui_hooks.profile_did_open.append(_hashi_notes_purge)
gui_hooks.webview_will_set_content.append(inject_menu_files)
gui_hooks.deck_browser_will_render_content.append(
    on_kome_deck_browser_will_render_content
)
gui_hooks.deck_browser_did_render.append(on_deck_browser_did_render)
def _invalidate_heatmap_cache_on_answer(*args):
    from .rendering import heatmap
    heatmap.invalidate_heatmap_cache()
gui_hooks.reviewer_did_answer_card.append(_invalidate_heatmap_cache_on_answer)
gui_hooks.webview_did_receive_js_message.append(patcher.on_webview_js_message)
# MODIFICATION: Use the current, correct hook instead of the outdated one.
gui_hooks.webview_did_receive_js_message.append(_on_webview_cmd)
gui_hooks.webview_did_receive_js_message.append(on_kome_js_message)
# Update sync status when state changes
gui_hooks.state_did_change.append(on_state_change)
# Update sync status after sync completes
gui_hooks.sync_did_finish.append(on_sync_did_finish)
gui_hooks.media_sync_did_progress.append(on_onigiri_media_sync_progress)
# Update sync status after operations that modify the collection
gui_hooks.operation_did_execute.append(lambda *args: update_sync_status_indicator())
# Update sync status when sync status changes
gui_hooks.sync_will_start.append(on_sync_will_start)
gui_hooks.deck_browser_will_show_options_menu.append(on_deck_options_shown)
gui_hooks.state_did_undo.append(lambda *args: config.invalidate_collection_config_cache())
gui_hooks.theme_did_change.append(lambda *args: config.bump_config_revision())
# Menu styling disabled per user request
# gui_hooks.theme_did_change.append(patcher.apply_menu_styling)
mw.addonManager.setWebExports(__name__, r"(.*)")
