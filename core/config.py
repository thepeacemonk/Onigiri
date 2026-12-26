import copy
import json
import os
import time
from aqt import mw

from . import safe_storage
from ..gamification.oneko.preferences import migrate_layout as _migrate_oneko_layout
from ..integrations.kioku import uses_kioku_webviews

DEFAULT_ACCENT_COLOR = "#33AEBF"
DEFAULT_PROFILE_LEVEL_COLOR = "#95D5E0"


def default_reviewer_dock_mode():
    return "island" if uses_kioku_webviews() else "static"


_CONFIG_REVISION = 0
_COL_CONFIG_MISSING = object()
_COL_CONFIG_CACHE_COL_ID = None
_COL_CONFIG_CACHE = {}
_COL_CONFIG_PRELOADED = False


def get_config_revision() -> int:
    """Monotonic revision bumped on any add-on or collection config change."""
    return _CONFIG_REVISION


def bump_config_revision() -> int:
    global _CONFIG_REVISION
    _CONFIG_REVISION += 1
    return _CONFIG_REVISION


def invalidate_collection_config_cache() -> None:
    """Drop cached collection config values and bump the render revision."""
    global _COL_CONFIG_CACHE_COL_ID, _COL_CONFIG_PRELOADED
    _COL_CONFIG_CACHE.clear()
    _COL_CONFIG_CACHE_COL_ID = None
    _COL_CONFIG_PRELOADED = False
    bump_config_revision()


def _preload_collection_config(collection) -> bool:
    """Bulk-load the collection's config table in one SQLite query.

    Anki's `col.get_config(key)` crosses Python -> Rust FFI -> SQLite per key,
    and Onigiri reads 200-400+ keys across a single deck-browser render or
    Settings open. One bulk read eliminates hundreds of roundtrips while
    falling back seamlessly to per-key `col.get_config` on older schemas.
    """
    db = getattr(collection, "db", None)
    if db is None:
        return False
    try:
        # CAST(val AS TEXT) ensures Anki's Rust SQLite bridge returns UTF-8
        # strings instead of serializing BLOB columns as JSON arrays of u8 ints.
        rows = db.all("SELECT key, CAST(val AS TEXT) FROM config")
    except Exception:
        return False
    loaded = {}
    for row in rows:
        try:
            k, raw = row[0], row[1]
            if isinstance(raw, (bytes, bytearray)):
                raw = raw.decode("utf-8")
            elif isinstance(raw, list):
                raw = bytes(raw).decode("utf-8")
            if not isinstance(raw, str):
                continue
            loaded[k] = json.loads(raw)
        except Exception:
            continue
    _COL_CONFIG_CACHE.clear()
    _COL_CONFIG_CACHE.update(loaded)
    return True


def _ensure_col_cache(collection) -> None:
    global _COL_CONFIG_CACHE_COL_ID, _COL_CONFIG_PRELOADED
    col_id = id(collection)
    if _COL_CONFIG_CACHE_COL_ID != col_id:
        _COL_CONFIG_CACHE.clear()
        _COL_CONFIG_CACHE_COL_ID = col_id
        _COL_CONFIG_PRELOADED = _preload_collection_config(collection)


def get_collection_config(key, default=None, col=None):
    """Read add-on collection state without Anki's legacy-conf warnings."""
    collection = col or getattr(mw, "col", None)
    if collection is None:
        return default
    _ensure_col_cache(collection)
    cached = _COL_CONFIG_CACHE.get(key, _COL_CONFIG_MISSING)
    if cached is not _COL_CONFIG_MISSING:
        if cached is None:
            return default
        return copy.deepcopy(cached) if isinstance(cached, (dict, list)) else cached
    if _COL_CONFIG_PRELOADED:
        return default
    try:
        value = collection.get_config(key)
    except (AttributeError, TypeError):
        # Compatibility only for Anki versions predating Collection.get_config.
        try:
            value = collection.conf.get(key, None)
        except Exception:
            return default
    _COL_CONFIG_CACHE[key] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value
    return default if value is None else value


def themed_icon_color(key, dark=None):
    """Read an icon tint, preserving the shared tint of older profiles.

    An explicitly empty dark tint inherits the theme palette; only a missing
    dark key falls back to the legacy (now light) tint.
    """
    light = get_collection_config(key, "")
    if dark is None:
        dark = effective_night_mode()
    return get_collection_config(key + "_dark", light) if dark else light


def set_collection_config(key, value, col=None):
    """Write add-on collection state through Anki's supported API."""
    collection = col or getattr(mw, "col", None)
    if collection is None:
        return
    written = False
    try:
        collection.set_config(key, value)
        written = True
    except (AttributeError, TypeError):
        try:
            collection.conf[key] = value
            if hasattr(collection, "setMod"):
                collection.setMod()
            written = True
        except Exception:
            pass
    if written:
        if _COL_CONFIG_CACHE_COL_ID == id(collection):
            _COL_CONFIG_CACHE[key] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value
        bump_config_revision()


def effective_night_mode(conf=None):
    """
    Return the active dark/light mode for Onigiri previews and rendered UI.

    The add-on can force a theme via ``onigiriThemeMode``; when it is set to
    ``system`` we follow Anki's current night-mode state.
    """
    if not isinstance(conf, dict):
        try:
            conf = get_config_readonly()
        except Exception:
            conf = {}
    mode = str(conf.get("onigiriThemeMode", "system")).lower() if isinstance(conf, dict) else "system"

    if mode in {"dark", "night", "night_mode"}:
        return True
    if mode in {"light", "day", "day_mode"}:
        return False

    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:
        pass

    try:
        return bool(mw and mw.pm and mw.pm.night_mode())
    except Exception:
        return False


def _dynamic_theme_enabled(get, dynamic_key, default=True):
    """Return whether a light/dark asset pair is enabled.

    Settings store theme modes as ``"single"``/``"separate"`` while older
    screens used booleans.  Treating the strings with ``bool()`` makes both
    values true, so keep the compatibility conversion in one place.  A tuple
    of keys lets a renamed setting fall back to its legacy mirror.
    """
    keys = dynamic_key if isinstance(dynamic_key, (tuple, list)) else (dynamic_key,)
    missing = object()
    value = missing
    for key in keys:
        if not key:
            continue
        value = get(key, missing)
        if value is not missing:
            break
    if value is missing:
        return bool(default)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"single", "shared", "linked", "false", "off", "0"}:
            return False
        if normalized in {"separate", "dynamic", "true", "on", "1"}:
            return True
    return bool(value)


def themed_asset(get, base_key, is_dark, dynamic_key=None, default=""):
    """Filename for an image stored as a base key plus an optional _light/_dark pair.

    The optional mode accepts both the current ``"single"``/``"separate"``
    values and legacy booleans. The base key answers in single mode and remains
    the fallback for an unfilled themed slot, keeping pre-split settings valid.

    `get` is the caller's own config accessor (``mw.col.conf.get``,
    ``conf.get``, ``_col_conf_get``) so this works against a live collection, a
    plain dict, or a deprecation-safe wrapper without caring which.
    """
    dynamic = _dynamic_theme_enabled(get, dynamic_key) if dynamic_key else True
    if dynamic:
        themed = get(f"{base_key}_{'dark' if is_dark else 'light'}", "")
        if themed:
            return themed
        return get(base_key, default) or default

    # Old Dynamic-mode toggles changed only the mode flag.  That left the base
    # slot empty even though one or both themed slots still held the imported
    # file, making the image appear to have been lost.  Prefer the shared slot,
    # then recover from the current theme and finally its counterpart.
    shared = get(base_key, "")
    if shared:
        return shared
    current_suffix = "dark" if is_dark else "light"
    other_suffix = "light" if is_dark else "dark"
    return (
        get(f"{base_key}_{current_suffix}", "")
        or get(f"{base_key}_{other_suffix}", "")
        or default
    )


# Default settings for the add-on
DEFAULTS = {
    "userName": "USER",
    "statsTitle": "Welcome to Onigiri!",
    "studyNowText": "Study Now",
    "hideWelcomeMessage": False,
    "hideAllDeckCounts": False,
    "hideDeckCounts": True,
    "hideNativeHeaderAndBottomBar": True,
    "proHide": False,
    "maxHide": False,
    "flowMode": False,
    "ankiweb_sync_enabled": False,
    # The sync policy itself is always local.  The sync archive contains only
    # the categories enabled here, so a laptop can keep compact layout values
    # while a desktop uses a wider dashboard.
    "ankiweb_sync_preset": "custom",
    "ankiweb_sync_theme": True,
    "ankiweb_sync_profile": True,
    "ankiweb_sync_games": True,
    "ankiweb_sync_study_tools": True,
    "ankiweb_sync_assets": True,
    "ankiweb_sync_layout": False,
    # Settings-window chrome is device-local and is never exported by sync.
    "settings_complexity": "advanced",
    "fullHideMode": False,
    "hideMacTitleBar": False,
    "macAppIcon": "default",
    "macAppIconPersist": False,
    "macAppIconCustom": {
        "shape": "onigiri",
        "bg_color": "#33AEBF",
        "primary_color": "#FBF5F7",
        "secondary_color": "#123034",
        "accent_color": "#28A4F8",
        "image_file": "",
        "image_fit": "squircle_cover",
        "image_bg_color": "#FFFFFF",
    },
    "hideSynapseProSidebar": False,
    "sidebarCollapsed": False,
    "sidebarPosition": "left",
    # The Classic sidebar keeps the familiar deck tree by default, while
    # allowing users to swap that section for Anki's hierarchical tag tree.
    "sidebarContentMode": "decks",
    "showCongratsProfileBar": True,
    "showOverviewProfileBar": True,
    # Match Anki's congratulations notice: the next learning card's ready time
    # plus the number of learning cards still due before the next day cutoff.
    "showOverviewDueLaterNotice": True,
    # Kept separately so a user can choose where the next-learning notice
    # appears. The older showOverviewDueLaterNotice key is migrated below.
    "showNextLearningCardNoticeOnCongrats": True,
    "showNextLearningCardNoticeOnOverview": True,
    "congratsMessage": "Congratulations! You have finished this deck for now.",
    "showWelcomePopup": True,
    # Top-level visual system. Classic preserves Onigiri's existing renderer;
    # Kome delegates the deck browser to the bundled editorial redesign, while
    # Shima renders only a centered deck island over the shared main background.
    "onigiri_ui_theme": "classic",
    "onigiriThemeMode": "system",
    # Empty slots use Onigiri's flag icon; keys are Anki's seven flag numbers.
    "onigiri_reviewer_flag_icons": {},
    # Keep the persisted Kome keys (things3 and things_theme) for existing profiles and presets.
    "things_theme": {
        # Kome keeps one calm, fixed spacing system. Its small settings
        # surface only exposes visibility and the Active Cards palette.
        "density": "comfortable",
        "sidebar_nav": True,
        "sidebar_hero": True,
        "sidebar_hero_stat": "due",
        "sidebar_donut": True,
        "sidebar_tasks": True,
        "sidebar_progress": True,
        "show_review_chart": True,
        "show_today": True,
        "show_streak": True,
        "show_heatmap": True,
        # Optional, richer analytics surface rendered directly below the
        # Kome deck list. Kept off by default so existing profiles retain
        # the theme's compact dashboard until they explicitly opt in.
        "advanced_stats": False,
        # Empty values inherit the shared Onigiri palette. Kome can
        # optionally override its own page background without recolouring the
        # Classic layout.
        "background_light": "",
        "background_dark": "",
        "background_theme_mode": "separate",
        # Empty sidebar colours inherit the active Kome main background.
        "sidebar_background_light": "",
        "sidebar_background_dark": "",
        "sidebar_background_theme_mode": "separate",
        "background_image": "",
        "surface_effects": {
            "sidebar": {"opacity": 100, "blur": 0},
            "decks": {"opacity": 100, "blur": 0},
            "widgets": {"opacity": 100, "blur": 0},
        },
        "heatmap_color": DEFAULT_ACCENT_COLOR,
        "weekly_reviews_color": DEFAULT_ACCENT_COLOR,
        "progress_color": DEFAULT_ACCENT_COLOR,
        "active_cards_colors": {
            "new": "#55a8ee",
            "learning": "#ffd33d",
            "relearning": "#eb3f70",
            "young": "#6fc66f",
            "mature": "#78b8b4",
        },
        "heatmap_weeks": 53,
        "heatmap_palette": "accent",
        "hide_bottom_on_decks": True,
        "hide_bottom_on_overview": False,
        "deck_tree_startup": "remember",
        "deck_drag_move": True,
        "single_deck_hero": False,
        "skip_overview": False,
        "cmdk": False,
        "embed_add": False,
        "embed_browse": False,
        "embed_stats": False,
        "embed_settings": False,
        "silent_sync": False,
        "restyle_addcard": False,
    },
    "study_tools_visibility": {
        "prep_station": True,
        "hashi_notes": True,
        "pomodoro": True,
    },
    "prep_station": {
        "plans": [],
    },
    "hashi_notes": {
        "retention_default": 30,
        "custom_css": "",
        "default_sort": "age",
        "trash_grace_days": 7,
        "show_in_reviewer_header": True,
        "font_size": 14,
    },
    "onigiri_pomodoro_show_in_reviewer_header": True,
    "userBirthday": "",  # Format: YYYY-MM-DD, empty = not set
    "lastBirthdayShown": "",  # Year when birthday popup was last shown 
    "hideRetentionStars": False,
    "showHeatmapOnProfile": True,
    "onigiriProfile": {
        "bio": "",
        "musicLink": "",
        "spotifyLink": ""
    },
    # Every optional row in the expanded Profile Sidebar is controlled from
    # one place. Keeping these flags together prevents a game-specific setting
    # from getting out of sync with the Profile Sidebar settings page.
    "onigiriProfilePanel": {
        "show_active_cards": True,
        "show_today_stats": True,
        "show_weekly_chart": True,
        "show_nook_level": True,
        "show_hexagon_land": True,
        "show_onigimon_hp": True,
    },
    "achievements": {
        "enabled": False,
        "earned": {},
        "history": [],
        "last_refresh": None,
        "snapshot": {},
        "custom_goals": {
            "last_modified_at": None,
            "daily": {
                "enabled": False,
                "target": 100,
                "last_notified_day": None,
                "completion_count": 0,
            },
            "weekly": {
                "enabled": False,
                "target": 700,
                "last_notified_week": None,
                "completion_count": 0,
            },
        },
        # --- ADDED: focusDango nested inside achievements ---
        "focusDango": {
            "enabled": False,
            "message": "Focus Dango wants you to focus!",
            "messages": ["Focus Dango wants you to focus!"],
            "self_sabotage": False,
            "unlock_pin": "000000",
        },
        # --- END ADDITION ---
    },
    "restaurant_level": {
        "enabled": False,
        "name": "Nook Level",
        "total_xp": 0,
        "level": 0,
        "difficulty": "Apprendice",
        "custom_difficulty_multiplier": 5,
        "multiple_orders_per_day": False,
        "notifications_enabled": True,
        "show_profile_bar_progress": True,
        "show_profile_page_progress": True,
        "show_reviewer_header": True,
    },
    "daily_special": {
        "enabled": True,
        "current_progress": 0,
        "target": 100,  # Default target of 100 reviews for the daily special
        "last_updated": None,
        "last_notified_milestone": 0
    },
    "mochi_messages": {
        "enabled": False,
        "cards_interval": 15,
        "icon_choice": "mochi",
        "custom_icon": "",
        "text_color": "",
        "font": "system",
        "messages": [
            "Mochi is rooting for you — keep going!",
            "Great pace! Mochi loves your dedication.",
            "Deep breath. Mochi knows you've got this!",
            "Mochi is cheering for you! Keep it up!", 
            "Wow, look at you go! A true review master.",
            "Mochi is so proud of you! Keep it going!",
            "Each review is a step closer to your goal. You've got this!",
        ],
    },
    "onigimon": {
        "enabled": False,
        # Empty means the active Ankimon companion is shown in the optional
        # Main Menu team widget. The Onigimon settings page lets people pin a
        # deliberate set of Pokémon here.
        "menu_pokemon_ids": [],
        "difficulty": "pikachu",
        "reward_interval": 4,
        "reward_generosity": "normal",
        "sprite_source": "ankimon_then_pokesprite",
        "sprite_motion": "static",
        "scene_background_color": "#6ea96a",
        # A bundled landscape keeps a new companion from appearing against a
        # flat block of colour.  "custom" and "color" remain available via
        # Onigimon Settings.
        "scene_background_mode": "preset",
        "scene_background_preset": "system_files/gamification_images/onigimon/scenarios/nature/default.png",
        "scene_background_image": "",
        "scene_background_blur": 9,
        "scene_background_opacity": 90,
        # Empty = use the widget's own light/dark stats-panel shade.
        "scene_bottom_color": "",
        # Sync the widget's surface, stats panel, and border colors with Main
        # Menu Widgets instead of using the standalone scene/stats colors above.
        "sync_widget_colors": False,
        "allow_ankimon_updates": True,
        # How gently Onigimon words its notifications: "lillipup" (kind),
        # "herdier" (serious) or "stoutland" (blunt). See gamification/onigimon.py.
        "notification_tone": "herdier",
        # Keep Onigimon's rewards and streak notices out of the Reviewer
        # without muting notifications from the other games.
        "reviewer_notifications_enabled": True,
        # Replace Ankimon's Reviewer HUD and floating tooltips with Onigimon's
        # minimal, Onigiri-aligned HUD and notifications by default.
        "reviewer_hud_enabled": True,
        "reviewer_hud_ankimon_notifications_enabled": True,
        "reviewer_hud_mode": "battle",  # "minimal", "battle", "war"
        "reviewer_hud_motion": "animated",  # "animated", "static"
        "reviewer_hud_main_sprite_view": "back",  # "back", "front"
        "reviewer_hud_scale": 100,  # 75..135 (%)
        "reviewer_hud_opacity": 88,  # 0..100 (%)
        "reviewer_hud_bg_color_light": "#ffffff",
        "reviewer_hud_bg_color_dark": "#202124",
        "reviewer_hud_shadow": True,
        "reviewer_hud_position": None,  # None = bottom-center, or {"x": pct, "y": pct}
    },
    "hexagon_land": {
        "enabled": False,
        "theme": "island",
        "sounds_enabled": True,
    },
    "oneko": {"enabled": False},
    "heatmapShape": "square.svg",
    "heatmapStreakIcon": "system:fire.svg",
    "heatmapStreakIconColor": "#ff6b35",
    "heatmapStreakIconZeroColor": "#8f8f8f",
    "heatmapShowStreak": True,
    "heatmapShowMonths": True,
    "heatmapShowWeekdays": True,
    "heatmapShowWeekHeader": True,
    "heatmapParticlesAnimation": False,
    "heatmapTerrainEnabled": False,
    "heatmapDefaultView": "year",
    "heatmapWeekStart": "monday",
    "markerColors": {
        "red": "#FF4B4B",
        "blue": "#4488FF",
        "green": "#44BB66",
        "yellow": "#FFB800",
    },
    "onigiriWidgetLayout": {
    "grid": {
        "stats_title": {"pos": 0, "row": 1, "col": 4},
        "studied": {"pos": 4, "row": 1, "col": 1},
        "time": {"pos": 5, "row": 1, "col": 1},
        "pace": {"pos": 6, "row": 1, "col": 1},
        "retention": {"pos": 7, "row": 1, "col": 1},
        "heatmap": {"pos": 8, "row": 2, "col": 4}
        },
    "archive": ["favorites", "onigimon", "ankimon_team", "hexagon_land", "deck_stats", "prep_station", "hashi_notes", "ready_to_go", "berry", "global", "hours", "power", "sticky"],
    "grid_width": 250,
    "grid_alignment": "center",
    "widget_height": 150,
    },
    "externalWidgetLayout": {}, 
    "onigiriDecklineAutoEmbed": True,
    "bento_migrated": [],
    "bento_berry": {
        "widget_title": "Berry",
        "background_opacity_percent": 100,
        "theme": "system",
        "match_onigiri_theme": True,
        "show_disconnected": True,
        "device_visibility": {},
        "known_devices": {},
        "colors": {
            "light": {
                "background": "#e8e8ed",
                "title": "#1d1d1f",
                "item_background": "rgba(0, 0, 0, 0.05)",
                "item_text": "#1d1d1f",
                "icon": "#6e6e73",
                "empty_text": "#86868b",
                "connected_background": "rgba(52, 199, 89, 0.22)",
                "connected_dot": "#34C759",
            },
            "dark": {
                "background": "#2c2d30",
                "title": "#f5f5f7",
                "item_background": "rgba(255, 255, 255, 0.1)",
                "item_text": "#f5f5f7",
                "icon": "#f5f5f7",
                "empty_text": "#a1a1a6",
                "connected_background": "rgba(48, 209, 88, 0.24)",
                "connected_dot": "#30D158",
            },
        },
    },
    "bento_global": {
        "units": "metric",
        "use_custom_url": False,
        "custom_api_url": "",
        "manual_location": None,
        "enable_gradients": True,
        "card_opacity": 1.0,
        "colors": {
            "light": {"card_background": "#FFFFFF"},
            "dark": {"card_background": "#2C2F33"},
        },
    },
    "bento_hours": {
        "style": "Classic",
        "font": "System",
        "clock_color": "#FFFFFF",
        "second_hand_color": "#ff4d4d",
        "use_bg_color": True,
        "bg_color": "#333333",
        "use_bg_gradient": False,
        "bg_gradient_start": "#6a11cb",
        "bg_gradient_end": "#2575fc",
        "use_bg_image": False,
        "bg_image": "",
        "bg_gallery": [],
        "bg_opacity": 0.85,
        "time_format": "24-Hour",
        "gmt_offset_hours": 0,
    },
    "bento_power": {
        "layout": "layout1",
        "theme": "auto",
        "bg_opacity": 100,
        "layout1_light_fg": "#02FF68",
        "layout1_dark_fg": "#02FF68",
        "layout2_light_fg": "#a855f7",
        "layout2_dark_fg": "#c084fc",
        "layout3_light_fg": "#22c55e",
        "layout3_dark_fg": "#4ade80",
        "bg_light_color": "#ffffff",
        "bg_dark_color": "#202020",
    },
    "bento_sticky": {
        "note_text": "Welcome to Sticky! Open settings to edit this note.",
        "font": "system",
        "font_size": "Medium",
        "text_align": "Left",
        "bg_color": "#fef3c7",
        "opacity": 1.0,
        "active_index": 0,
        "notes": [],
    },

    # --- NEW: Sidebar Action Buttons Mode ---
    # "list" (default), "collapsed" (toolbar icons), "archived" (hidden)
    "sidebarActionsMode": "list",

    # Dashed call-to-action outline around the sidebar "Add" button (list mode).
    "sidebarAddDashed": False,

    # --- ADDED: Sidebar Button Layout ---
    "sidebarButtonLayout": {
        "visible": [
            "profile",
            "add",
            "browse",
            "stats",
            "sync",
            "settings",
            "gamification",
            "more"
        ],
        # These actions start inside More. The Action Buttons organizer can
        # move any of them into ``visible`` to show it directly on the sidebar.
        "more": ["get_shared", "create_deck", "import_file"],
        "archived": []
    },


    # --- NEW: Reviewer Background Settings ---
    "onigiri_reviewer_bg_mode": "main", # "main", "color", "image_color"
    # --- Fonts ---
    "onigiri_font_main": "system",
    "onigiri_font_subtle": "system",
    "onigiri_font_small_title": "system",
    "onigiri_font_size_main": 14,
    "onigiri_font_size_subtle": 20,
    "onigiri_font_size_small_title": 15,
    # -------------
    "onigiri_reviewer_bg_main_blur": 0, # Blur when using main background
    "onigiri_reviewer_bg_main_opacity": 100, # Opacity when using main background
    "onigiri_reviewer_bg_light_color": "#ececeb",
    "onigiri_reviewer_bg_dark_color": "#202124",
    "onigiri_reviewer_bg_image": "",
    "onigiri_reviewer_bg_image_light": "",
    "onigiri_reviewer_bg_image_dark": "",
    "onigiri_reviewer_bg_image_mode": "single", # "single" or "separate"
    "onigiri_reviewer_bg_color_theme_mode": "separate",
    "onigiri_reviewer_bg_image_theme_mode": "separate",
    "onigiri_reviewer_bg_blur": 0,
    "onigiri_reviewer_bg_opacity": 100,
    "onigiri_reviewer_slideshow_images": [],
    "onigiri_reviewer_slideshow_interval": 10,
    # --- Reviewer Header Dock ---
    "onigiri_reviewer_dock_mode": None,  # Follow the platform until a style is saved.
    "onigiri_island_notification_style": "expanding",
    "onigiri_reviewer_dock_icons": {},
    "onigiri_reviewer_dock_icon_colors_light": {},
    "onigiri_reviewer_dock_icon_colors_dark": {},
    "onigiri_reviewer_dock_goo_color_light": "#17181a",
    "onigiri_reviewer_dock_goo_color_dark": "#ffffff",
    "onigiri_web_rdock_goo_theme_mode": "separate",
    # --- Reviewer Notification Position ---
    "onigiri_reviewer_notification_mode": "classic",  # "classic" or "mini"
    "onigiri_reviewer_notification_position": "top-center", # top-left, top-center, top-right, bottom-left, bottom-center, bottom-right
    "onigiri_reviewer_silent_notifications": False,
    "onigiri_notification_duration_ms": 5200,
    # --- Reviewer Bottom Bar Settings ---
    "onigiri_reviewer_bottom_bar_bg_mode": "match_reviewer_bg", # "main", "color", "image", "image_color", "match_overview_bg", "match_reviewer_bg"
    "onigiri_reviewer_bottom_bar_bg_light_color": "#ececeb",
    "onigiri_reviewer_bottom_bar_bg_dark_color": "#202124",
    "onigiri_reviewer_bottom_bar_bg_image": "",
    "onigiri_reviewer_bottom_bar_bg_blur": 0,
    "onigiri_reviewer_bottom_bar_bg_opacity": 100,
    "onigiri_reviewer_bottom_bar_match_main_blur": 0,
    "onigiri_reviewer_bottom_bar_match_main_opacity": 100,
    "onigiri_reviewer_bottom_bar_match_reviewer_bg_blur": 0,
    "onigiri_reviewer_bottom_bar_match_reviewer_bg_opacity": 100,
    "onigiri_reviewer_bottom_bar_match_overview_bg_blur": 0,
    "onigiri_reviewer_bottom_bar_match_overview_bg_opacity": 100,
    "restaurant_countdown_hour": 4,  # Default to 4 AM
    "restaurant_countdown_minute": 0,  # Default to 0 minutes
    
    # --- NEW: Overviewer Background Settings ---
    "onigiri_overview_bg_mode": "main", # "main", "color", "image_color"
    "onigiri_overview_bg_main_blur": 0,
    "onigiri_overview_bg_main_opacity": 100,
    "onigiri_overview_bg_light_color": "#ececeb",
    # The following lines appear to be UI setup code and cannot be directly inserted into a dictionary.
    # Assuming the intent was to add a default for 'onigiri_reviewer_btn_custom_enabled' if not already present.
    # The other lines are likely from a different context (e.g., a settings dialog setup).
    "onigiri_reviewer_btn_border_size": 0,
    "onigiri_reviewer_btn_custom_enabled": True, # Global toggle (Default OFF)
    "language": "English (Default)",
    "deck_indentation_mode": "default", # default, smaller, bigger, custom
    "deck_indentation_custom_px": 20, # px per level
    "onigiri_reviewer_btn_radius": 12, # px
    "onigiri_reviewer_btn_padding": 5, # px (affects size)
    "onigiri_reviewer_btn_height": 40, # px (button height)
    "onigiri_reviewer_bar_height": 60, # px (default height)

    # --- Reviewer header progress bar ---
    # The "end of the tunnel" gauge in the reviewer header. `left` mirrors the
    # bottom bar's new/learning/review counts; `done` is either this session's
    # answers or today's whole revlog for the deck (see progress_scope).
    "onigiri_reviewer_progress_enabled": True,
    "onigiri_reviewer_progress_style": "bar",        # bar | segments | ring | text
    "onigiri_reviewer_progress_label": "fraction",   # fraction | percent | remaining | done | none
    "onigiri_reviewer_progress_scope": "session",    # session | today
    "onigiri_reviewer_progress_position": "right",   # right | left
    "onigiri_reviewer_progress_width": 96,           # px, bar/segments only
    "onigiri_reviewer_progress_thickness": 6,        # px
    "onigiri_reviewer_progress_radius": 999,         # px
    "onigiri_reviewer_progress_ring_size": 16,       # px, ring only
    "onigiri_reviewer_progress_chrome": True,        # draw the button-style chip behind it
    "onigiri_reviewer_progress_animate": True,
    "onigiri_reviewer_progress_gradient": True,
    "onigiri_reviewer_progress_hide_when_done": False,
    "onigiri_reviewer_progress_fill_light": "#19c96b",
    "onigiri_reviewer_progress_fill_dark": "#12b765",
    "onigiri_reviewer_progress_fill_end_light": "#5ad6f0",
    "onigiri_reviewer_progress_fill_end_dark": "#4bc4de",
    "onigiri_reviewer_progress_track_light": "rgba(0, 0, 0, 0.12)",
    "onigiri_reviewer_progress_track_dark": "rgba(255, 255, 255, 0.16)",
    "onigiri_reviewer_progress_text_light": "#2c2c2c",
    "onigiri_reviewer_progress_text_dark": "#e8e8e8",
    # "counts" borrows the very colours the count bubbles use, so the segmented
    # gauge and the bottom bar agree on what blue/red/green mean.
    "onigiri_reviewer_progress_segment_source": "counts",  # counts | custom
    "onigiri_reviewer_progress_seg_new_light": "#1e8cff",
    "onigiri_reviewer_progress_seg_new_dark": "#0a84ff",
    "onigiri_reviewer_progress_seg_learn_light": "#ff5757",
    "onigiri_reviewer_progress_seg_learn_dark": "#ff453a",
    "onigiri_reviewer_progress_seg_review_light": "#19c96b",
    "onigiri_reviewer_progress_seg_review_dark": "#12b765",
    "onigiri_reviewer_btn_interval_color_light": "#555555",
    "onigiri_reviewer_btn_interval_color_dark": "#dddddd",
    "onigiri_reviewer_btn_border_color_light": "#DBDBDB",
    "onigiri_reviewer_btn_border_color_dark": "#444444",
    # Empty family colours inherit the existing shared reviewer border colour.
    "onigiri_reviewer_show_answer_border_light": "",
    "onigiri_reviewer_show_answer_border_dark": "",
    "onigiri_reviewer_again_border_light": "",
    "onigiri_reviewer_again_border_dark": "",
    "onigiri_reviewer_hard_border_light": "",
    "onigiri_reviewer_hard_border_dark": "",
    "onigiri_reviewer_good_border_light": "",
    "onigiri_reviewer_good_border_dark": "",
    "onigiri_reviewer_easy_border_light": "",
    "onigiri_reviewer_easy_border_dark": "",
    "onigiri_reviewer_other_border_light": "",
    "onigiri_reviewer_other_border_dark": "",
    "onigiri_reviewer_timer_border_light": "",
    "onigiri_reviewer_timer_border_dark": "",
    "onigiri_reviewer_btn_again_bg_light": "#ffb3b3",
    "onigiri_reviewer_btn_again_text_light": "#4d0000",
    "onigiri_reviewer_btn_again_bg_dark": "#ffcccb",
    "onigiri_reviewer_btn_again_text_dark": "#4a0000",
    "onigiri_reviewer_btn_hard_bg_light": "#ffe0b3",
    "onigiri_reviewer_btn_hard_text_light": "#4d2600",
    "onigiri_reviewer_btn_hard_bg_dark": "#ffd699",
    "onigiri_reviewer_btn_hard_text_dark": "#4d1d00",
    "onigiri_reviewer_btn_good_bg_light": "#b3ffb3",
    "onigiri_reviewer_btn_good_text_light": "#004d00",
    "onigiri_reviewer_btn_good_bg_dark": "#90ee90",
    "onigiri_reviewer_btn_good_text_dark": "#004000",
    "onigiri_reviewer_btn_easy_bg_light": "#b3d9ff",
    "onigiri_reviewer_btn_easy_text_light": "#00264d",
    "onigiri_reviewer_btn_easy_bg_dark": "#add8e6",
    "onigiri_reviewer_btn_easy_text_dark": "#002952",
    
    # --- Show Answer button ---
    "onigiri_reviewer_show_answer_btn_bg_light": "#ffffff",
    "onigiri_reviewer_show_answer_btn_text_light": "#2c2c2c",
    "onigiri_reviewer_show_answer_btn_bg_dark": "#3a3a3a",
    "onigiri_reviewer_show_answer_btn_text_dark": "#e0e0e0",
    "onigiri_reviewer_show_answer_btn_hover_bg_light": "#2c2c2c",
    "onigiri_reviewer_show_answer_btn_hover_text_light": "#f0f0f0",
    "onigiri_reviewer_show_answer_btn_hover_bg_dark": "#e0e0e0",
    "onigiri_reviewer_show_answer_btn_hover_text_dark": "#3a3a3a",

    # --- Other Bottom Bar Buttons (Edit, More, etc.) ---
    "onigiri_reviewer_other_btn_bg_light": "#ffffff",
    "onigiri_reviewer_other_btn_text_light": "#2c2c2c",
    "onigiri_reviewer_other_btn_bg_dark": "#3a3a3a",
    "onigiri_reviewer_other_btn_text_dark": "#e0e0e0",
    "onigiri_reviewer_other_btn_hover_bg_light": "#2c2c2c",
    "onigiri_reviewer_other_btn_hover_text_light": "#f0f0f0",
    "onigiri_reviewer_other_btn_hover_bg_dark": "#e0e0e0",
    "onigiri_reviewer_other_btn_hover_text_dark": "#3a3a3a",

    # --- Stats Bar Background (timer + New/Learn/Review pills panel behind the
    # Show Answer button). Independent color, unless synced with the "Other"
    # active Show Answer background above. ---
    "onigiri_reviewer_show_answer_bar_bg_sync": True,
    "onigiri_reviewer_show_answer_bar_bg_light": "#2c2c2c",
    "onigiri_reviewer_show_answer_bar_bg_dark": "#e0e0e0",

    # --- Stat Text (.stattxt) Colors (intervals like "10m", "4d" and "+" signs) ---
    "onigiri_reviewer_stattxt_mode": "hover",  # "hover" | "inverted" | "fixed" | "off"
    "onigiri_reviewer_show_answer_counts": True,
    "onigiri_reviewer_stattxt_color_light": "#666666",
    "onigiri_reviewer_stattxt_color_dark": "#aaaaaa",

    # --- Timer (deck options "Show answer timer") adaptation ---
    "onigiri_reviewer_timer_position": "right",  # "right" | "left" | "out" | "off"
    "onigiri_reviewer_timer_bg_light": "#e5e5e5",
    "onigiri_reviewer_timer_text_light": "#2c2c2c",
    "onigiri_reviewer_timer_bg_dark": "#3a3a3a",
    "onigiri_reviewer_timer_text_dark": "#e0e0e0",

    "onigiri_overview_bg_dark_color": "#202124",
    "onigiri_overview_bg_image_light": "",
    "onigiri_overview_bg_image_dark": "",
    "onigiri_overview_bg_image": "",
    "onigiri_overview_bg_image_mode": "single",
    "onigiri_overview_bg_blur": 0,
    "onigiri_overview_bg_opacity": 100,
    "onigiri_overview_bg_color_theme_mode": "separate",
    "onigiri_overview_bg_image_theme_mode": "separate",
    "overview_style": {
        "sync_box_effect": False,
        "dynamic": True,
        "blur": 0,
        "opacity": 100,
        "radius": 20,
        "stroke": 1,
        "study_button_opacity": 100,
        "study_button_stroke": 0,
        "study_button_dashed": False,
        "study_button_animated": True,
        "colors": {
            "light": {
                "box_bg": "#ffffff",
                "box_border": "#e3e4e7",
                "study_button": DEFAULT_ACCENT_COLOR,
                "study_button_stroke": "#e3e4e7",
                "options_button": "#f7f7f6",
                "custom_study_button": "#f7f7f6",
                "description_button": "#f7f7f6",
                "reveal_button": DEFAULT_ACCENT_COLOR,
                "new_bubble": "#1e8cff",
                "new_text": "#ffffff",
                "learn_bubble": "#ff5757",
                "learn_text": "#ffffff",
                "review_bubble": "#19c96b",
                "review_text": "#ffffff",
            },
            "dark": {
                "box_bg": "#202020",
                "box_border": "#45464b",
                "study_button": DEFAULT_ACCENT_COLOR,
                "study_button_stroke": "#45464b",
                "options_button": "#1d1d1d",
                "custom_study_button": "#1d1d1d",
                "description_button": "#1d1d1d",
                "reveal_button": "#0a84ff",
                "new_bubble": DEFAULT_ACCENT_COLOR,
                "new_text": "#f7fbff",
                "learn_bubble": "#ff453a",
                "learn_text": "#fff5f5",
                "review_bubble": "#12b765",
                "review_text": "#f4fff8",
            },
        },
    },
    # Today's Stats widgets (Studied / Time / Pace / Retention) look & colors.
    #
    # "design" picks the card layout:
    #   "minimal"    - label + value only, left aligned, tight. Closest to the
    #                  original cards but better distributed.
    #   "expressive" - icon chip, oversized value, unit suffix and an optional
    #                  7-day sparkline; each widget carries its own accent.
    "stats_widgets_style": {
        "design": "minimal",
        "sync_box_effect": True,
        "dynamic": True,
        "blur": 0,
        "opacity": 100,
        "radius": 20,
        "stroke": 1,
        # `font` is retained as a legacy fallback for configs written before
        # labels and numbers gained independent typography controls.
        "font": "sync",
        "label_font": "sync",
        "value_font": "sync",
        "number_font": "sync",
        # Each Stats Fonts role may retain its own pixel size or inherit the
        # matching Widget Fonts role. The old percentage scales are migrated
        # below for existing profiles.
        "label_size_sync": True,
        "label_size": 15,
        "number_size_sync": True,
        "number_size": 30,
        "show_icons": True,
        "show_units": True,
        "show_sparkline": True,
        # Expressive only: the tinted linear-gradient wash behind each card.
        "show_wash": True,
        # Expressive only: how the 7-day trend line is drawn.
        #   "sharp"  - straight segments between days, angular corners.
        #   "smooth" - a Catmull-Rom curve through the same points.
        "chart_shape": "sharp",
        "show_retention_stars": True,
        "value_size_sync": True,
        "value_size": 30,
        "icons": {
            "studied": "system:stats-widget-studied.svg",
            "time": "system:stats-widget-time.svg",
            "pace": "system:stats-widget-pace.svg",
            "retention": "system:stats-widget-retention.svg",
            # The rating row owns a separate glyph from the Retention card
            # heading, so the two picker choices never affect one another.
            "retention_star": "system:star.svg",
        },
        "colors": {
            "light": {
                "box_bg": "#ffffff",
                "box_border": "#e3e4e7",
                "label": "#63666c",
                "value": "#202124",
                "studied": "#5eaadf",
                "time": "#8b7bd8",
                "pace": "#f5a05a",
                "retention": "#26a641",
                "retention_star": "#FFD700",
                "retention_star_empty": "#8f9299",
            },
            "dark": {
                "box_bg": "#202020",
                "box_border": "#45464b",
                "label": "#b0b3ba",
                "value": "#f1f2f4",
                "studied": "#6bb6ec",
                "time": "#a294ea",
                "pace": "#f7ad6b",
                "retention": "#35b850",
                "retention_star": "#FFD700",
                "retention_star_empty": "#8f9299",
            },
        },
    },
    # Prep Station's Study Plans dashboard widget. It follows the shared widget
    # surface by default, but can be styled independently from its own page.
    "prep_widget_style": {
        "sync_box_effect": True,
        "dynamic": True,
        "blur": 0,
        "opacity": 100,
        "radius": 20,
        "stroke": 1,
        "colors": {
            "light": {
                "box_bg": "#ffffff",
                "box_border": "#e3e4e7",
            },
            "dark": {
                "box_bg": "#202020",
                "box_border": "#45464b",
            },
        },
    },
    # Hashi Notes dashboard widget. "gallery" shows a small card grid of recent
    # notes; "single" pins one note and shows a longer excerpt.
    "hashi_widget_style": {
        "mode": "gallery",
        "note_id": "",
        "limit": 4,
        "show_excerpt": True,
        "show_icon": True,
        "show_date": True,
        # Lets a pinned single note be edited without leaving the main menu.
        # Disabled by default so existing widgets keep their click-to-open flow.
        "direct_edit": False,
        # Keeps a pinned note's text while using the dashboard widget surface.
        "single_use_widget_surface": False,
        "sync_box_effect": True,
        "dynamic": True,
        "blur": 0,
        "opacity": 100,
        "radius": 20,
        "stroke": 1,
        "colors": {
            "light": {
                "box_bg": "#ffffff",
                "box_border": "#e3e4e7",
                "card_bg": "#f7f7f6",
                "title": "#202124",
                "excerpt": "#63666c",
                "accent": DEFAULT_ACCENT_COLOR,
            },
            "dark": {
                "box_bg": "#202020",
                "box_border": "#45464b",
                "card_bg": "#1d1d1d",
                "title": "#f1f2f4",
                "excerpt": "#b0b3ba",
                "accent": "#4da3e8",
            },
        },
    },
    # Deck Stats widget (learner_stats_widget) look & colors. The category
    # colors default to Anki's own Card Counts palette so an untouched install
    # matches the native graph.
    "deck_stats_style": {
        # "minimal" keeps the In Progress / Mastered grouping; "full" drops it
        # and charts every card category on its own.
        "chart_type": "minimal",
        "sync_box_effect": True,
        "dynamic": True,
        "blur": 0,
        "opacity": 100,
        "radius": 20,
        "stroke": 1,
        "colors": {
            "light": {
                "box_bg": "#ffffff",
                "box_border": "#e3e4e7",
                "in_progress": "#5eaadf",
                "mastered": "#26a641",
                "new": "#5eaadf",
                "learning": "#f5a05a",
                "relearning": "#f4685f",
                "young": "#7cc87c",
                "mature": "#26a641",
                "unseen": "#b0b4b9",
                "suspended": "#ffdc41",
                "buried": "#9e9e9e",
                "total": "#202124",
            },
            "dark": {
                "box_bg": "#202020",
                "box_border": "#45464b",
                "in_progress": "#6bb6ec",
                "mastered": "#35b850",
                "new": "#6bb6ec",
                "learning": "#f7ad6b",
                "relearning": "#f8776e",
                "young": "#8ad48a",
                "mature": "#35b850",
                "unseen": "#7a7f85",
                "suspended": "#ffe066",
                "buried": "#a8a8a8",
                "total": "#f1f2f4",
            },
        },
    },
    # -----------------------------------------
    # --- REMOVED: Top-level focusDango was here ---
    # Default theme surface palette. Accent, status colors, and shadows
    # retain their existing defaults.
    "colors": {
        "light": {
            "--accent-color": DEFAULT_ACCENT_COLOR,
            "--bg": "#ffffff",
            "--fg": "#202124",
            "--icon-color": "#63666c",
            "--icon-color-filtered": DEFAULT_ACCENT_COLOR,
            "--fg-subtle": "#63666c",
            "--font-small-title-color": "#202124",
            "--border": "#e3e4e7",
            "--highlight-bg": "#f7f7f6",
            "--canvas-inset": "#ffffff",
            "--button-primary-bg": DEFAULT_ACCENT_COLOR,
            "--button-primary-gradient-start": "#00C49A",
            "--button-primary-gradient-end": "#008E72",
            "--new-count-bubble-bg": "#a3c5e8",
            "--new-count-bubble-fg": "#13375b",
            "--learn-count-bubble-bg": "#e8a3a3",
            "--learn-count-bubble-fg": "#731717",
            "--review-count-bubble-bg": "#a3e8b8",
            "--review-count-bubble-fg": "#1b7a38",
            "--heatmap-color": DEFAULT_ACCENT_COLOR,
            "--heatmap-color-zero": "#E6E6E6",
            "--star-color": "#FFD700",
            "--empty-star-color": "#8f9299",
            "--stats-fg": "#202124",
            # Shadow and overlay colors
            "--shadow-sm": "rgba(0, 0, 0, 0.1)",
            "--shadow-md": "rgba(0, 0, 0, 0.1)",
            "--shadow-lg": "rgba(0, 0, 0, 0.1)",
            "--overlay-dark": "rgba(0, 0, 0, 0.4)",
            "--overlay-light": "rgba(0, 0, 0, 0.4)",
            # Profile page specific colors
            "--profile-page-bg": "#ffffff",
            "--profile-card-bg": "#ffffff",
            "--profile-pill-placeholder-bg": "#f7f7f6",
            "--profile-export-btn-bg": "#ffffff",
            "--profile-export-btn-fg": "#202124",
            "--profile-export-btn-border": "#ededec",
            "--overlay-close-btn-bg": "#f7f7f6",
            "--overlay-close-btn-fg": "#202124",
            # Deck list specific colors
            "--deck-hover-bg": "#f7f7f6",
            "--deck-dragging-bg": "#ffffff",
            "--deck-edit-mode-bg": "#f7f7f6",
            # Text shadow colors
            "--text-shadow-light": "rgba(0, 0, 0, 0.5)",
            "--profile-pic-border": "#ededec",
        },
        "dark": {
            "--accent-color": DEFAULT_ACCENT_COLOR,
            "--bg": "#171717",
            "--fg": "#f1f2f4",
            "--icon-color": "#b0b3ba",
            "--icon-color-filtered": DEFAULT_ACCENT_COLOR,
            "--fg-subtle": "#b0b3ba",
            "--font-small-title-color": "#f1f2f4",
            "--border": "#45464b",
            "--highlight-bg": "#1d1d1d",
            "--canvas-inset": "#202020",
            "--button-primary-bg": DEFAULT_ACCENT_COLOR,
            "--button-primary-gradient-start": "#00C49A",
            "--button-primary-gradient-end": "#008E72",
            "--new-count-bubble-bg": "#68a0d9",
            "--new-count-bubble-fg": "#13375b",
            "--learn-count-bubble-bg": "#d96868",
            "--learn-count-bubble-fg": "#731717",
            "--review-count-bubble-bg": "#68d98a",
            "--review-count-bubble-fg": "#1b7a38",
            "--heatmap-color": DEFAULT_ACCENT_COLOR,
            "--heatmap-color-zero": "#2A2A2A",
            "--star-color": "#FFD700",
            "--empty-star-color": "#8f9299",
            "--stats-fg": "#f1f2f4",
            # Shadow and overlay colors
            "--shadow-sm": "rgba(0, 0, 0, 0.1)",
            "--shadow-md": "rgba(0, 0, 0, 0.15)",
            "--shadow-lg": "rgba(0, 0, 0, 0.4)",
            "--overlay-dark": "rgba(0, 0, 0, 0.7)",
            "--overlay-light": "rgba(0, 0, 0, 0.4)",
            # Profile page specific colors
            "--profile-page-bg": "#171717",
            "--profile-card-bg": "#202020",
            "--profile-pill-placeholder-bg": "#1d1d1d",
            "--profile-export-btn-bg": "#202020",
            "--profile-export-btn-fg": "#f1f2f4",
            "--profile-export-btn-border": "#35363a",
            "--overlay-close-btn-bg": "#1d1d1d",
            "--overlay-close-btn-fg": "#f1f2f4",
            # Deck list specific colors
            "--deck-hover-bg": "#1d1d1d",
            "--deck-dragging-bg": "#202020",
            "--deck-edit-mode-bg": "#1d1d1d",
            # Text shadow colors
            "--text-shadow-light": "rgba(0, 0, 0, 0.5)",
            "--profile-pic-border": "#35363a",
        }
    }
}



def normalize_overview_style_defaults(conf):
    """Migrate legacy dynamic Overviewer colors whose dark defaults matched light."""
    overview_style = conf.get("overview_style")
    if not isinstance(overview_style, dict):
        return conf

    colors = overview_style.get("colors")
    if not isinstance(colors, dict):
        return conf

    light_colors = colors.get("light")
    dark_colors = colors.get("dark")
    if not isinstance(light_colors, dict) or not isinstance(dark_colors, dict):
        return conf

    defaults = DEFAULTS.get("overview_style", {}).get("colors", {})
    default_light = defaults.get("light", {})
    default_dark = defaults.get("dark", {})
    legacy_light_values = {
        key: {str(value).lower()}
        for key, value in default_light.items()
        if isinstance(value, str)
    }
    legacy_light_values.setdefault("box_bg", set()).add("#e0e0e0")

    for key, dark_default in default_dark.items():
        light_value = light_colors.get(key)
        dark_value = dark_colors.get(key)
        if not isinstance(light_value, str) or not isinstance(dark_value, str):
            continue
        if dark_value.lower() != light_value.lower():
            continue
        if light_value.lower() not in legacy_light_values.get(key, set()):
            continue
        if dark_value.lower() != str(dark_default).lower():
            dark_colors[key] = dark_default

    return conf


def normalize_learning_review_color_roles(conf):
    """Swap the former default Learning/Review color roles once.

    Only the exact old default pair is migrated. If either bubble was changed
    by the user, both values are preserved as an intentional custom palette.
    """
    colors = conf.get("overview_style", {}).get("colors", {})
    if not isinstance(colors, dict):
        return conf

    legacy = {
        "light": {
            "learn_bubble": "#19c96b",
            "learn_text": "#ffffff",
            "review_bubble": "#ff5757",
            "review_text": "#ffffff",
        },
        "dark": {
            "learn_bubble": "#12b765",
            "learn_text": "#f4fff8",
            "review_bubble": "#ff453a",
            "review_text": "#fff5f5",
        },
    }
    defaults = DEFAULTS.get("overview_style", {}).get("colors", {})
    for mode, old in legacy.items():
        palette = colors.get(mode)
        new = defaults.get(mode, {})
        if not isinstance(palette, dict) or not isinstance(new, dict):
            continue
        if (
            str(palette.get("learn_bubble", "")).lower() == old["learn_bubble"].lower()
            and str(palette.get("review_bubble", "")).lower() == old["review_bubble"].lower()
        ):
            for key in ("learn_bubble", "learn_text", "review_bubble", "review_text"):
                if key in new:
                    palette[key] = new[key]
    return conf


def normalize_accent_color_defaults(conf):
    """Move saved legacy blue defaults to the current default accent."""
    legacy_color_defaults = {
        "light": {
            "--accent-color": "#007aff",
            "--icon-color-filtered": "#007aff",
            "--button-primary-bg": "#007aff",
            "--button-primary-gradient-start": "#0088ff",
            "--button-primary-gradient-end": "#0065c7",
            "--heatmap-color": "#007aff",
        },
        "dark": {
            "--accent-color": "#0a84ff",
            "--icon-color-filtered": "#0a84ff",
            "--button-primary-bg": "#0a84ff",
            "--button-primary-gradient-start": "#0a94ff",
            "--button-primary-gradient-end": "#0a74d9",
            "--heatmap-color": "#0a84ff",
        },
    }
    colors = conf.get("colors")
    if isinstance(colors, dict):
        for mode, legacy_values in legacy_color_defaults.items():
            palette = colors.get(mode)
            defaults = DEFAULTS.get("colors", {}).get(mode, {})
            if not isinstance(palette, dict):
                continue
            for key, legacy_value in legacy_values.items():
                value = palette.get(key)
                default_value = defaults.get(key)
                if (
                    isinstance(value, str)
                    and isinstance(default_value, str)
                    and value.lower() == legacy_value.lower()
                ):
                    palette[key] = default_value

    legacy_overview_defaults = {
        ("light", "study_button"): "#007aff",
        ("dark", "study_button"): "#0a84ff",
        ("dark", "new_bubble"): "#0a84ff",
    }
    overview_colors = conf.get("overview_style", {}).get("colors", {})
    if isinstance(overview_colors, dict):
        overview_defaults = DEFAULTS.get("overview_style", {}).get("colors", {})
        for (mode, key), legacy_value in legacy_overview_defaults.items():
            palette = overview_colors.get(mode)
            default_value = overview_defaults.get(mode, {}).get(key)
            if not isinstance(palette, dict) or not isinstance(default_value, str):
                continue
            value = palette.get(key)
            if isinstance(value, str) and value.lower() == legacy_value.lower():
                palette[key] = default_value

    return conf


def _widget_layout_occupied_cells(grid_conf, col_count, skip_id=None):
    """Every (row, col) cell the grid's widgets currently cover."""
    cells = set()
    for widget_id, widget_conf in grid_conf.items():
        if widget_id == skip_id or not isinstance(widget_conf, dict):
            continue
        try:
            pos = int(widget_conf.get("pos", 0))
            row_span = max(1, int(widget_conf.get("row", 1)))
            col_span = max(1, int(widget_conf.get("col", 1)))
        except (TypeError, ValueError):
            continue
        row, col = divmod(max(0, pos), col_count)
        for r in range(row, row + row_span):
            for c in range(col, min(col + col_span, col_count)):
                cells.add((r, c))
    return cells


def _place_stats_title_widget(layout_conf):
    """Keep the Stats Title widget on a free slot.

    It used to render above the grid, so layouts saved before it became a
    widget have nothing reserved for it and the default position collides with
    whatever already sits there. CSS grid would silently stack them, so move it
    to the first free run of cells instead.
    """
    grid_conf = layout_conf.get("grid")
    if not isinstance(grid_conf, dict):
        return
    title_conf = grid_conf.get("stats_title")
    if not isinstance(title_conf, dict):
        return

    try:
        col_count = int(layout_conf.get("column_count", 4))
    except (TypeError, ValueError):
        col_count = 4
    if col_count < 1:
        # Sidebar-only mode renders no grid at all; leave the config untouched.
        return

    title_conf["row"] = 1
    try:
        col_span = int(title_conf.get("col", 4))
    except (TypeError, ValueError):
        col_span = 4
    col_span = max(1, min(col_count, col_span))
    title_conf["col"] = col_span

    occupied = _widget_layout_occupied_cells(grid_conf, col_count, skip_id="stats_title")

    def fits(candidate):
        row, col = divmod(candidate, col_count)
        if col + col_span > col_count:
            return False
        return all((row, c) not in occupied for c in range(col, col + col_span))

    try:
        current_pos = int(title_conf.get("pos", 0))
    except (TypeError, ValueError):
        current_pos = 0
    if current_pos >= 0 and fits(current_pos):
        title_conf["pos"] = current_pos
        return

    for candidate in range(col_count * 200):
        if fits(candidate):
            title_conf["pos"] = candidate
            return


def _place_external_widgets(layout_conf, external_grid_conf):
    """Keep external widgets out of occupied Onigiri grid cells.

    External add-ons commonly add their first widget at position zero. That
    was safe when Anki rendered their ``content.stats`` below the deck list,
    but it overlaps Onigiri's title card in the unified CSS grid. Preserve a
    valid user placement and move only conflicting external entries to the
    first available run of cells. This also handles two add-ons choosing the
    same default position during startup.
    """
    if not isinstance(layout_conf, dict) or not isinstance(external_grid_conf, dict):
        return

    grid_conf = layout_conf.get("grid", {})
    if not isinstance(grid_conf, dict):
        return

    try:
        col_count = int(layout_conf.get("column_count", 4))
    except (TypeError, ValueError):
        col_count = 4
    if col_count < 1:
        return

    occupied = _widget_layout_occupied_cells(grid_conf, col_count)

    def fits(position, row_span, col_span):
        row, col = divmod(position, col_count)
        if col + col_span > col_count:
            return False
        return all(
            (candidate_row, candidate_col) not in occupied
            for candidate_row in range(row, row + row_span)
            for candidate_col in range(col, col + col_span)
        )

    for widget_conf in external_grid_conf.values():
        if not isinstance(widget_conf, dict):
            continue
        try:
            row_span = max(2, int(widget_conf.get("row_span", 2)))
        except (TypeError, ValueError):
            row_span = 2
        try:
            col_span = int(widget_conf.get("column_span", 1))
        except (TypeError, ValueError):
            col_span = 1
        col_span = max(1, min(col_count, col_span))
        try:
            position = max(0, int(widget_conf.get("grid_position", 0)))
        except (TypeError, ValueError):
            position = 0

        if not fits(position, row_span, col_span):
            for candidate in range(col_count * 200):
                if fits(candidate, row_span, col_span):
                    position = candidate
                    break

        widget_conf["grid_position"] = position
        widget_conf["row_span"] = row_span
        widget_conf["column_span"] = col_span
        row, col = divmod(position, col_count)
        for occupied_row in range(row, row + row_span):
            for occupied_col in range(col, col + col_span):
                occupied.add((occupied_row, occupied_col))


# A unique ID for our add-on's configuration
config_id = None
def get_config_id():
    global config_id
    if config_id is None:
        config_id = mw.addonManager.addonFromModule(__name__)
    return config_id

def _settings_profile_name() -> str:
    """Profile whose settings file is current: "default" until a collection is open."""
    if mw.col and mw.pm and mw.pm.name:
        return mw.pm.name
    return "default"


def _get_settings_path() -> str:
    """Get the path to the profile-specific settings file."""
    try:
        # Calculate addon_path dynamically
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        user_files = os.path.join(current_dir, 'user_files')
        os.makedirs(user_files, exist_ok=True)
        return os.path.join(user_files, f'settings_{_settings_profile_name()}.json')
    except Exception as e:
        print(f"Error determining settings path: {e}")
        return ""

# Cached result of _build_config(). Rebuilding costs a deepcopy of DEFAULTS plus
# a JSON read on every call, and the render path calls get_config() dozens of
# times per screen change, so the result is memoised until the settings file
# changes on disk (or write_config()/invalidate_config_cache() clears it).
_CONFIG_CACHE = None
_CONFIG_CACHE_KEY = None
# Profile the cache was built for. The TTL shortcut must not outlive a profile
# open: startup reads the "default" profile before the collection loads, and
# the first deck-browser render follows within the TTL.
_CONFIG_CACHE_PROFILE = None
_CONFIG_STAT_CHECKED_AT = 0.0
_CONFIG_STAT_TTL = 0.25


def invalidate_config_cache():
    """Drops the memoised config so the next read rebuilds it from disk."""
    global _CONFIG_CACHE, _CONFIG_CACHE_KEY, _CONFIG_CACHE_PROFILE, _CONFIG_STAT_CHECKED_AT
    _CONFIG_CACHE = None
    _CONFIG_CACHE_KEY = None
    _CONFIG_CACHE_PROFILE = None
    _CONFIG_STAT_CHECKED_AT = 0.0
    bump_config_revision()


def _config_cache_key():
    """Identity of the on-disk settings, so external edits are picked up."""
    settings_path = _get_settings_path()
    try:
        stat = os.stat(settings_path)
        return (settings_path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return (settings_path, 0, 0)


def _cached_config():
    """The shared, merged config. Never hand this out to a caller that mutates."""
    global _CONFIG_CACHE, _CONFIG_CACHE_KEY, _CONFIG_CACHE_PROFILE, _CONFIG_STAT_CHECKED_AT
    now = time.monotonic()
    profile = _settings_profile_name()
    if (
        _CONFIG_CACHE is not None
        and profile == _CONFIG_CACHE_PROFILE
        and (now - _CONFIG_STAT_CHECKED_AT) < _CONFIG_STAT_TTL
    ):
        return _CONFIG_CACHE
    key = _config_cache_key()
    _CONFIG_STAT_CHECKED_AT = now
    if _CONFIG_CACHE is None or key != _CONFIG_CACHE_KEY:
        _CONFIG_CACHE = _build_config()
        _CONFIG_CACHE_KEY = key
        bump_config_revision()
    _CONFIG_CACHE_PROFILE = profile
    return _CONFIG_CACHE


def get_config_readonly():
    """
    Shared config for read-only callers on hot paths (event filters, CSS
    generators). The returned dict MUST NOT be mutated - use get_config() when
    the caller intends to change and save settings.
    """
    return _cached_config()


def get_config():
    """
    Loads the add-on's configuration from the profile-specific JSON file,
    falling back to Anki's shared config for migration or defaults.
    """
    return copy.deepcopy(_cached_config())


def _discard_legacy_weather_cache(config):
    # Older profiles and sync snapshots included the source computer's location.
    weather = config.get("bento_global")
    if isinstance(weather, dict):
        weather.pop("last_weather_data", None)
        weather.pop("last_fetch_time", None)


def _build_config():
    # Even callers that run before profile_did_open may migrate or repair a
    # save. Preserve the actual old files before the first such read.
    shared_config = None
    if getattr(mw, "col", None):
        try:
            shared_config = mw.addonManager.getConfig(get_config_id())
        except Exception:
            pass
        safe_storage.backup_before_upgrade(shared_config)
    # Start with a clean copy of the defaults
    clean_config = copy.deepcopy(DEFAULTS)


    
    # helper to merge dictionaries
    def merge_config(target, source):
        for key, value in source.items():
            if key in target and isinstance(target[key], dict) and isinstance(value, dict):
                merge_config(target[key], value)
            else:
                target[key] = value

    user_config = {}
    settings_path = _get_settings_path()
    
    # Try to load from profile specific file. read_json walks the .bak, the
    # dated snapshots and the external mirror before it gives up, so a
    # truncated settings file no longer reads as "brand new user".
    loaded_from_file = False
    if settings_path:
        user_config = safe_storage.read_json(
            settings_path, default={}, label="Your Onigiri settings"
        )
        if user_config:
            loaded_from_file = True
        else:
            raw, valid = safe_storage._try_load(settings_path)
            loaded_from_file = valid and isinstance(raw, dict)

    # If not found (First run for this profile), try migration from legacy shared config
    if not loaded_from_file and mw.col:
        try:
            legacy_config = shared_config
            if isinstance(legacy_config, dict) and legacy_config:
                print(f"Migrating legacy settings to {settings_path}")
                user_config = copy.deepcopy(legacy_config)
                _discard_legacy_weather_cache(user_config)
                # Save immediately to establish the new file
                safe_storage.atomic_write_json(settings_path, user_config)
        except Exception as e:
            print(f"Error reading legacy config: {e}")

    # Merge user settings into defaults.
    if user_config:
        merge_config(clean_config, user_config)
    _discard_legacy_weather_cache(clean_config)
    if "oneko" not in user_config and getattr(mw, "col", None):
        legacy_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "Oneko")
        if os.path.isfile(os.path.join(legacy_dir, "manifest.json")):
            try:
                from ..gamification.oneko.preferences import sanitize

                legacy_oneko = mw.addonManager.getConfig("Oneko")
                if isinstance(legacy_oneko, dict) and legacy_oneko:
                    clean_config["oneko"] = sanitize(legacy_oneko)
            except Exception as exc:
                print(f"Onigiri: could not read old Oneko settings: {exc}")
    try:
        from ..bento_widgets import migrate_legacy_configs as _migrate_bento_configs

        _migrate_bento_configs(clean_config, user_config)
    except Exception as exc:
        print(f"Onigiri: could not migrate legacy Bento widget settings: {exc}")
    try:
        from ..bento_widgets import sticky as _sticky_widget

        clean_config["bento_sticky"] = _sticky_widget.normalize_config(
            clean_config.get("bento_sticky")
        )
    except Exception as exc:
        print(f"Onigiri: could not normalize Sticky widget settings: {exc}")
    if clean_config["heatmapDefaultView"] == "terrain":
        if "heatmapTerrainEnabled" not in user_config:
            clean_config["heatmapTerrainEnabled"] = True
        clean_config["heatmapDefaultView"] = "year"
    # Middle synced the whole data folder. Preserve that opt-in scope when
    # introducing category controls, including its saved widget placement.
    if user_config.get("ankiweb_sync_enabled"):
        for category in ("theme", "profile", "games", "study_tools", "assets", "layout"):
            key = "ankiweb_sync_" + category
            if key not in user_config:
                clean_config[key] = True
    # Layout maps are complete user selections, not dictionaries of default
    # overrides. Deep-merging them reintroduces widgets the user removed.
    saved_layout = user_config.get("onigiriWidgetLayout", {})
    if isinstance(saved_layout, dict) and isinstance(saved_layout.get("grid"), dict):
        clean_config["onigiriWidgetLayout"]["grid"] = copy.deepcopy(saved_layout["grid"])
        if "archive" not in saved_layout:
            clean_config["onigiriWidgetLayout"]["archive"] = []
        # Original rendered the stats title outside the widget grid. Carry
        # that visible title into its new tile without reintroducing other
        # default widgets, and respect an explicitly archived title.
        if not user_config.get("_widget_title_migrated_v2"):
            archive = saved_layout.get("archive", [])
            if not isinstance(archive, (dict, list)):
                archive = []
            if "stats_title" not in saved_layout["grid"] and "stats_title" not in archive:
                clean_config["onigiriWidgetLayout"]["grid"]["stats_title"] = copy.deepcopy(
                    DEFAULTS["onigiriWidgetLayout"]["grid"]["stats_title"]
                )
    clean_config["_widget_title_migrated_v2"] = True

    # Overviewer slideshows were retired in favour of one image background.
    # Normalizing old profiles here keeps the mode picker valid on first open
    # and preserves the existing colour, blur, and opacity values.
    if clean_config.get("onigiri_overview_bg_mode") == "slideshow":
        clean_config["onigiri_overview_bg_mode"] = "image_color"
        images = user_config.get("onigiri_overview_slideshow_images", [])
        first_image = next((name for name in images if isinstance(name, str) and name), "") if isinstance(images, list) else ""
        for suffix in ("light", "dark"):
            key = "onigiri_overview_bg_image_" + suffix
            if first_image and not clean_config.get(key):
                clean_config[key] = first_image

    # Onigimon scenes used to have only one image field. Preserve a previous
    # custom upload when moving to bundled presets; profiles with no uploaded
    # image receive the new Nature default through DEFAULTS.
    legacy_onigimon = user_config.get("onigimon", {})
    if (
        isinstance(legacy_onigimon, dict)
        and "scene_background_mode" not in legacy_onigimon
        and str(legacy_onigimon.get("scene_background_image", "") or "").strip()
    ):
        clean_config.setdefault("onigimon", {})["scene_background_mode"] = "custom"

    # Show Answer formerly shared the More/Edit palette. Seed the new,
    # independent controls from each profile's existing utility-button colors
    # so the split does not visually change an established setup.
    for new_key, legacy_key in (
        ("onigiri_reviewer_show_answer_btn_bg_light", "onigiri_reviewer_other_btn_bg_light"),
        ("onigiri_reviewer_show_answer_btn_text_light", "onigiri_reviewer_other_btn_text_light"),
        ("onigiri_reviewer_show_answer_btn_bg_dark", "onigiri_reviewer_other_btn_bg_dark"),
        ("onigiri_reviewer_show_answer_btn_text_dark", "onigiri_reviewer_other_btn_text_dark"),
        ("onigiri_reviewer_show_answer_btn_hover_bg_light", "onigiri_reviewer_other_btn_hover_bg_light"),
        ("onigiri_reviewer_show_answer_btn_hover_text_light", "onigiri_reviewer_other_btn_hover_text_light"),
        ("onigiri_reviewer_show_answer_btn_hover_bg_dark", "onigiri_reviewer_other_btn_hover_bg_dark"),
        ("onigiri_reviewer_show_answer_btn_hover_text_dark", "onigiri_reviewer_other_btn_hover_text_dark"),
    ):
        if new_key not in user_config and legacy_key in user_config:
            clean_config[new_key] = user_config[legacy_key]

    # Stats Widgets used one shared font before labels and numbers received
    # separate controls. Only copy it when the corresponding new key is truly
    # absent from the user's file; an explicit new "sync" choice must win.
    user_stats_style = user_config.get("stats_widgets_style", {})
    clean_stats_style = clean_config.get("stats_widgets_style", {})
    if isinstance(user_stats_style, dict) and isinstance(clean_stats_style, dict):
        # Retention's rating glyph used to live in the menu-wide icon setting.
        # Carry an existing choice into the new, Stats Widgets-local picker;
        # untouched profiles receive the independent default above.
        user_stats_icons = user_stats_style.get("icons", {})
        clean_stats_icons = clean_stats_style.setdefault("icons", {})
        legacy_retention_star = str(user_config.get("modern_menu_icon_retention_star", "") or "")
        if (
            isinstance(user_stats_icons, dict)
            and isinstance(clean_stats_icons, dict)
            and "retention_star" not in user_stats_icons
            and legacy_retention_star
        ):
            clean_stats_icons["retention_star"] = legacy_retention_star
        legacy_stats_font = user_stats_style.get("font")
        if legacy_stats_font:
            for role_key in ("label_font", "value_font", "number_font"):
                if role_key not in user_stats_style:
                    clean_stats_style[role_key] = legacy_stats_font
        # Stats Fonts formerly stored type size as a percentage. Preserve an
        # existing custom value as pixels when moving to the direct px control;
        # untouched profiles use the new calm defaults above.
        for old_key, new_key, base_size, sync_key in (
            ("label_scale", "label_size", 15, "label_size_sync"),
            ("value_scale", "value_size", 30, "value_size_sync"),
        ):
            if old_key not in user_stats_style or new_key in user_stats_style:
                continue
            try:
                clean_stats_style[new_key] = max(
                    8, min(72, round(base_size * float(user_stats_style[old_key]) / 100))
                )
                clean_stats_style[sync_key] = False
            except (TypeError, ValueError):
                pass
        # Split the former combined value role into supporting labels/units
        # and the numeric figure. Existing custom value styling carries to the
        # new number role so the split does not alter an established layout.
        for suffix in ("font", "size_sync", "size"):
            number_key = f"number_{suffix}"
            value_key = f"value_{suffix}"
            if number_key not in user_stats_style:
                clean_stats_style[number_key] = clean_stats_style.get(
                    value_key, clean_stats_style.get(number_key)
                )

    # Before this split, the one notice toggle only controlled the Congrats
    # screen. Preserve an existing user's choice when introducing the two
    # independent placements.
    legacy_notice_setting = user_config.get("showOverviewDueLaterNotice")
    if legacy_notice_setting is not None:
        for key in (
            "showNextLearningCardNoticeOnCongrats",
            "showNextLearningCardNoticeOnOverview",
        ):
            if key not in user_config:
                clean_config[key] = bool(legacy_notice_setting)
    # These two are ONE-TIME legacy migrations (move old blue accent/light defaults
    # to the current dark defaults). Running them on every load also reverted a
    # user who *deliberately* sets e.g. dark "new_bubble" to the light color
    # (#1e8cff) or the legacy blue (#0a84ff) back to the dark default (#00A982).
    # Gate them so they run once; the flag rides along in current_config and is
    # persisted on the next save, after which user edits stick.
    if not clean_config.get("_legacy_color_defaults_migrated"):
        normalize_accent_color_defaults(clean_config)
        normalize_overview_style_defaults(clean_config)
        clean_config["_legacy_color_defaults_migrated"] = True
    if not clean_config.get("_learning_review_color_roles_migrated"):
        normalize_learning_review_color_roles(clean_config)
        clean_config["_learning_review_color_roles_migrated"] = True
    # A stored color may deliberately equal an old default. Equality cannot
    # distinguish that choice from an untouched profile. New defaults fill
    # missing keys; all explicitly saved palette values remain authoritative.
    for palette_key in ("colors", "overview_style"):
        if isinstance(user_config.get(palette_key), dict):
            merge_config(clean_config[palette_key], user_config[palette_key])

    # Shima's quiet layout keeps Action Buttons hidden and exposes their menu
    # through the small Home control in the deck header. Correct profiles that
    # briefly received the intermediate collapsed-toolbar default.
    if not clean_config.get("_shima_actions_hidden_migrated"):
        if (
            clean_config.get("onigiri_ui_theme") == "shima"
            and clean_config.get("sidebarActionsMode") == "collapsed"
        ):
            clean_config["sidebarActionsMode"] = "archived"
        clean_config["_shima_actions_hidden_migrated"] = True

    # A theme's --bg is authoritative. It may intentionally match the main
    # background; never replace it with gray while loading a saved palette.

    # Compatibility migrations (logic preserved from original)
    custom_goals_conf = clean_config.get("achievements", {}).get("custom_goals", {})
    if "last_modified_at" not in custom_goals_conf:
        custom_goals_conf["last_modified_at"] = None
        if "achievements" in clean_config:
            clean_config["achievements"].setdefault("custom_goals", custom_goals_conf)

    if "gamification" in user_config and "achievements" not in user_config:
        if isinstance(user_config["gamification"], dict):
            merge_config(clean_config["achievements"], user_config["gamification"])

    if "hexagon_world" in user_config and "hexagon_land" not in user_config:
        if isinstance(user_config["hexagon_world"], dict):
            merge_config(clean_config["hexagon_land"], user_config["hexagon_world"])

    # Compatibility: Check for old profile page visibility settings and migrate them
    # This ensures users updating the addon don't lose their settings
    if "showHeatmapOnProfile" not in user_config:
         if mw.col and "onigiri_profile_show_stats" in mw.col.conf:
            clean_config["showHeatmapOnProfile"] = mw.col.conf.get("onigiri_profile_show_stats", True)
        
    # Compatibility: Migrate restaurant_level and daily_special from achievements to top-level
    if "achievements" in clean_config:
        achievements_conf = clean_config["achievements"]
        
        # Migrate restaurant_level
        if "restaurant_level" in achievements_conf:
            legacy_level = copy.deepcopy(achievements_conf["restaurant_level"])
            merge_config(legacy_level, user_config.get("restaurant_level", {}))
            merge_config(clean_config["restaurant_level"], legacy_level)
            del achievements_conf["restaurant_level"]
            
        # Migrate daily_special
        if "daily_special" in achievements_conf:
            legacy_special = copy.deepcopy(achievements_conf["daily_special"])
            merge_config(legacy_special, user_config.get("daily_special", {}))
            merge_config(clean_config["daily_special"], legacy_special)
            del achievements_conf["daily_special"]

    # Nook Level used to keep this particular Profile Sidebar visibility flag
    # inside its game settings, while the other rows lived in
    # ``onigiriProfilePanel``. Preserve that existing preference as we move
    # all Profile Sidebar controls under the same config object.
    saved_panel = user_config.get("onigiriProfilePanel", {})
    if not isinstance(saved_panel, dict) or "show_nook_level" not in saved_panel:
        restaurant_conf = clean_config.get("restaurant_level", {})
        legacy_show_nook = (
            restaurant_conf.get("show_profile_page_progress", True)
            if isinstance(restaurant_conf, dict)
            else True
        )
        clean_config.setdefault("onigiriProfilePanel", {})["show_nook_level"] = bool(
            legacy_show_nook
        )

    # Transfer legacy coins before removing their settings copy. An existing
    # balance (including zero after a purchase/reset) is always authoritative.
    legacy_restaurant = clean_config.get("restaurant_level", {})
    if settings_path and isinstance(legacy_restaurant, dict) and "taiyaki_coins" in legacy_restaurant:
        game_path = os.path.join(os.path.dirname(settings_path),
                                 os.path.basename(settings_path).replace("settings_", "gamification_", 1))
        game_data = safe_storage.read_progress_json(game_path)
        game_restaurant = game_data.setdefault("restaurant_level", {})
        if game_restaurant.get("taiyaki_coins") is None and legacy_restaurant["taiyaki_coins"] is not None:
            game_restaurant["taiyaki_coins"] = legacy_restaurant["taiyaki_coins"]
            if not safe_storage.atomic_write_json(game_path, game_data):
                # Retain the source if the transfer could not be persisted.
                return clean_config
        del clean_config["restaurant_level"]["taiyaki_coins"]

    # --- NEW FIX: Enforce Archive Exclusivity ---
    # Ensure items in 'archive' are NOT in 'grid'. The merge process might have
    # kept default grid positions for items the user wanted to archive.
    layout_conf = clean_config.get("onigiriWidgetLayout", {})
    if "grid" in layout_conf and "archive" in layout_conf:
        grid_conf = layout_conf["grid"]
        archive_conf = layout_conf["archive"]
        
        # Get set of archived IDs
        if isinstance(archive_conf, dict):
            archived_ids = set(archive_conf.keys())
        elif isinstance(archive_conf, list):
            archived_ids = set(archive_conf)
        else:
            archived_ids = set()
            
        # Remove them from grid
        for widget_id in archived_ids:
            if widget_id in grid_conf:
                del grid_conf[widget_id]
    if isinstance(layout_conf, dict):
        grid_conf = layout_conf.setdefault("grid", {})
        archive_conf = layout_conf.get("archive", [])
        if isinstance(archive_conf, dict):
            archived_ids = set(archive_conf.keys())
        elif isinstance(archive_conf, list):
            archived_ids = set(archive_conf)
        else:
            archived_ids = set()
        for missing_widget_id in ("deck_stats", "ankimon_team", "ready_to_go", "berry", "global", "hours", "power", "sticky"):
            if isinstance(grid_conf, dict) and missing_widget_id not in grid_conf and missing_widget_id not in archived_ids:
                if isinstance(archive_conf, list):
                    archive_conf.append(missing_widget_id)
                elif isinstance(archive_conf, dict):
                    archive_conf.setdefault(missing_widget_id, {"pos": 12, "row": 2, "col": 2})
                layout_conf["archive"] = archive_conf
        # Deck Stats instances use `deck_stats` for the original widget and
        # `deck_stats_2`, `deck_stats_3`, ... for copies added in Organize.
        # Keep their dimensions within the widget's supported range on load,
        # just as we did for the original singleton.
        deck_stats_entries = (
            (widget_id, widget_conf)
            for widget_id, widget_conf in (grid_conf.items() if isinstance(grid_conf, dict) else ())
            if widget_id == "deck_stats"
            or (widget_id.startswith("deck_stats_") and widget_id[11:].isdigit())
        )
        for _widget_id, deck_stats_conf in deck_stats_entries:
            if not isinstance(deck_stats_conf, dict):
                continue
            try:
                deck_stats_conf["row"] = max(1, min(2, int(deck_stats_conf.get("row", 2))))
            except (TypeError, ValueError):
                deck_stats_conf["row"] = 2
            try:
                deck_stats_conf["col"] = max(1, min(2, int(deck_stats_conf.get("col", 1))))
            except (TypeError, ValueError):
                deck_stats_conf["col"] = 1

        _place_stats_title_widget(layout_conf)

        try:
            widget_height = int(layout_conf.get("widget_height", 150))
        except (TypeError, ValueError):
            widget_height = 150
        layout_conf["widget_height"] = max(120, widget_height)

        # Ankimon's old overview_team hook renders a self-contained flex grid
        # with fixed sprite sizes and its own palette. Its dimensions conflict
        # with Onigiri's grid, so migrate any saved placement to our native
        # team widget once. The old hook remains registered for Ankimon's
        # standalone UI, but Onigiri will no longer render its markup.
        external_layout = clean_config.get("externalWidgetLayout", {})
        if isinstance(external_layout, dict):
            external_grid = external_layout.get("grid", external_layout)
            external_archive = external_layout.get("archive", [])
            if isinstance(external_grid, dict):
                ankimon_hook_ids = [
                    hook_id for hook_id in external_grid
                    if "overview_team" in str(hook_id).lower()
                ]
                for hook_id in ankimon_hook_ids:
                    old_position = external_grid.pop(hook_id, {})
                    if "ankimon_team" not in grid_conf:
                        try:
                            pos = int(old_position.get("grid_position", 0))
                        except (AttributeError, TypeError, ValueError):
                            pos = 0
                        try:
                            row = max(1, int(old_position.get("row_span", 2)))
                        except (AttributeError, TypeError, ValueError):
                            row = 2
                        try:
                            col = max(1, int(old_position.get("column_span", 1)))
                        except (AttributeError, TypeError, ValueError):
                            col = 1
                        grid_conf["ankimon_team"] = {"pos": pos, "row": row, "col": col}
                    if isinstance(archive_conf, dict):
                        archive_conf.pop("ankimon_team", None)
                    elif isinstance(archive_conf, list):
                        archive_conf[:] = [
                            item for item in archive_conf if item != "ankimon_team"
                        ]
                    layout_conf["archive"] = archive_conf
                    if isinstance(external_archive, dict):
                        external_archive.pop(hook_id, None)
                    elif isinstance(external_archive, list):
                        external_archive[:] = [item for item in external_archive if item != hook_id]
                # Migrate any legacy standalone Bento Widget placements into
                # the native grid and drop their old external hook entries.
                try:
                    from ..bento_widgets import legacy_widget_id_for_hook

                    for hook_id in list(external_grid.keys()):
                        bento_wid = legacy_widget_id_for_hook(hook_id)
                        if not bento_wid:
                            continue
                        old_position = external_grid.pop(hook_id, {})
                        if bento_wid not in grid_conf:
                            try:
                                pos = int(old_position.get("grid_position", 0))
                            except (AttributeError, TypeError, ValueError):
                                pos = 0
                            try:
                                row = max(1, int(old_position.get("row_span", 2)))
                            except (AttributeError, TypeError, ValueError):
                                row = 2
                            try:
                                col = max(1, int(old_position.get("column_span", 1)))
                            except (AttributeError, TypeError, ValueError):
                                col = 1
                            grid_conf[bento_wid] = {"pos": pos, "row": row, "col": col}
                        if isinstance(archive_conf, dict):
                            archive_conf.pop(bento_wid, None)
                        elif isinstance(archive_conf, list):
                            archive_conf[:] = [item for item in archive_conf if item != bento_wid]
                        layout_conf["archive"] = archive_conf
                        if isinstance(external_archive, dict):
                            external_archive.pop(hook_id, None)
                        elif isinstance(external_archive, list):
                            external_archive[:] = [item for item in external_archive if item != hook_id]
                    if isinstance(external_archive, dict):
                        for hook_id in list(external_archive.keys()):
                            if legacy_widget_id_for_hook(hook_id):
                                external_archive.pop(hook_id, None)
                    elif isinstance(external_archive, list):
                        external_archive[:] = [
                            item for item in external_archive if not legacy_widget_id_for_hook(item)
                        ]
                except Exception as exc:
                    print(f"Onigiri: could not migrate Bento layout entries: {exc}")
            if "grid" in external_layout:
                external_layout["grid"] = external_grid
                external_layout["archive"] = external_archive
            else:
                clean_config["externalWidgetLayout"] = external_grid
    # --------------------------------------------

    external_layout_conf = clean_config.get("externalWidgetLayout", {})
    if isinstance(external_layout_conf, dict):
        external_grid_conf = external_layout_conf.get("grid", external_layout_conf)
        if isinstance(external_grid_conf, dict):
            for widget_conf in external_grid_conf.values():
                if not isinstance(widget_conf, dict):
                    continue
                try:
                    row_span = int(widget_conf.get("row_span", 2))
                except (TypeError, ValueError):
                    row_span = 2
                widget_conf["row_span"] = max(2, row_span)
            _place_external_widgets(layout_conf, external_grid_conf)
    _migrate_oneko_layout(clean_config)

    # --- NEW: Sidebar Gamification Button Migration ---
    # Ensure "gamification" is in the visible list if not present anywhere
    sidebar_conf = clean_config.setdefault("sidebarButtonLayout", {"visible": [], "archived": []})
    visible_btns = sidebar_conf.get("visible", [])
    archived_btns = sidebar_conf.get("archived", [])
    more_btns = sidebar_conf.get("more", [])
    
    if "gamification" not in visible_btns and "gamification" not in archived_btns and "gamification" not in more_btns:
        # Insert before "more" if more exists, else append
        if "more" in visible_btns:
            idx = visible_btns.index("more")
            visible_btns.insert(idx, "gamification")
        else:
            visible_btns.append("gamification")
    # --------------------------------------------------

    # Compatibility: the old "Show numbers" boolean toggle became a 3-way
    # "Stats Numbers" mode (hover / fixed / off).
    if "onigiri_reviewer_stattxt_mode" not in user_config and "onigiri_reviewer_stattxt_visible" in user_config:
        clean_config["onigiri_reviewer_stattxt_mode"] = "hover" if user_config["onigiri_reviewer_stattxt_visible"] else "off"

    return clean_config


def write_config(config) -> bool:
    """Save profile settings atomically and report whether they reached disk."""
    _discard_legacy_weather_cache(config)
    settings_path = _get_settings_path()
    if not settings_path or not safe_storage.atomic_write_json(settings_path, config):
        return False
    invalidate_config_cache()
    return True


def log_perf(message: str):
    """
    Writes performance log messages with high precision to user_files/perf.log.
    """
    import datetime
    import time
    try:
        addon_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_dir = os.path.join(addon_dir, "user_files")
        if not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "perf.log")

        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        perf_t = time.perf_counter()
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] [Perf={perf_t:.6f}] {message}\n")
    except Exception as e:
        print(f"Error writing to perf.log: {e}")
