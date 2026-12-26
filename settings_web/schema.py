# Declarative description of the Onigiri settings dialog.
#
# This is the whole point of the WebUI migration: pages are data, not 2,000-line
# Qt builder methods. `web/settings.js` renders whatever this file describes and
# `store.py` knows how to persist each field's `bind`, so a new setting is one
# dict entry rather than a widget + a save line + a stylesheet rule.
#
# Field types the renderer understands:
#   toggle      bool switch
#   mode_card   bool switch presented as a big card (icon, title, desc, notes)
#   choice      grid of selectable cards      (options: [{value,label,sub,emoji}])
#   select      dropdown                      (options: [{value,label}])
#   number      numeric input                 (min/max/step/suffix/default_hint)
#   text        single-line text
#   color       colour chip -> native picker  (bind per light/dark handled by
#                                              two separate fields)
#   font        font chip -> native picker
#   note        static explanatory block, no binding
#   game_choice picture cards, one per option    (Games pages' difficulty picker)
#   message_list  reorderable list of one-line strings
#   notif_position  the six reviewer-notification anchors, with a live preview
#
# The Games pages (the former standalone "Gamification Settings" window) live in
# games.py and are appended by build_pages() below.
#
# A page with "legacy_page" set has not been ported yet: it renders an explainer
# plus a button that opens the classic PyQt dialog on the matching page. Removing
# that key (and adding sections) is what "porting a page" means.

import copy

from aqt import mw

from ..core import config
from ..study_tools.pomodoro_tones import TONE_PAIRS
from ..core.translations import LANGUAGES, tr
from . import games

# ── constants mirrored from the legacy pages ───────────────────────────────────
# Duplicated on purpose: importing settings/_page_languages.py would drag the
# entire 41k-line PyQt tree in, which is exactly what this package replaces.

LANGUAGE_FLAGS = {
    "English (Default)": "🇺🇸",
    "Português (Brasil)": "🇧🇷",
    "Español (España)": "🇪🇸",
    "简体中文": "🇨🇳",
    "日本語": "🇯🇵",
    "Français": "🇫🇷",
    "한국어": "🇰🇷",
    "Deutsch": "🇩🇪",
    "עברית": "🇮🇱",
    "العربية": "🇸🇦",
}

LANGUAGE_ORDER = [
    "English (Default)",
    "Français",
    "Español (España)",
    "Português (Brasil)",
    "Deutsch",
    "简体中文",
    "日本語",
    "한국어",
    "עברית",
    "العربية",
]

# A greeting in each language's own script. The Languages page leads with this
# rather than the language's name, so every card looks like the thing it selects
# instead of a column of the same Latin typeface.
LANGUAGE_GREETINGS = {
    "en": "Hello",
    "pt-BR": "Olá",
    "es-ES": "¡Hola!",
    "zh-CN": "你好",
    "ja-JP": "こんにちは",
    "fr-FR": "Bonjour",
    "ko-KR": "안녕하세요",
    "de-DE": "Hallo",
    "he": "שלום",
    "ar": "مرحبا",
}

# Four strings the user will recognise from the UI, shown as English -> target
# pairs so a language can be judged before it is applied.
LANGUAGE_PREVIEW_KEYS = ("save", "search", "modes", "themes")

FONT_ROLES = (
    # (config_key, label_key, label_fallback, default_size, colour token)
    ("main", "text", "Text", 14, "--fg"),
    ("subtle", "titles", "Titles", 20, "--fg-subtle"),
    ("small_title", "small_titles", "Small titles", 15, "--font-small-title-color"),
)

# Component typography is distributed to the page it affects. Each tuple is
# (key, label key, fallback label, legacy shared role); that last value supplies
# a stable default for profiles created before the standalone Fonts page was
# removed.
ADVANCED_FONT_ROLES = (
    ("sidebar_small", "sidebar_small_fonts", "Sidebar text", "main"),
    ("deck_title", "deck_title", "Deck title", "subtle"),
    ("deck_names", "deck_names", "Deck names", "main"),
    ("action_buttons", "action_buttons", "Action buttons", "main"),
    ("dashboard_title", "dashboard_titles", "Dashboard titles", "subtle"),
    ("widget_title", "widget_titles", "Widget titles", "small_title"),
    ("widget_small", "widget_small_fonts", "Widget text", "main"),
    ("heatmap_title", "heatmap_title", "Heatmap title", "small_title"),
    ("heatmap_labels", "heatmap_labels", "Heatmap labels", "main"),
    ("stats_title", "stats_title", "Stats title", "small_title"),
    ("stats_labels", "stats_titles", "Stats Titles", "main"),
    ("stats_values", "stats_labels", "Stats Labels", "main"),
    ("profile_name", "profile_name", "Profile name", "main"),
    ("overview_title", "overview_title", "Overview title", "subtle"),
    ("overview_text", "overview_text", "Overview text", "main"),
    ("congrats_title", "congrats_title", "Congratulations title", "subtle"),
    ("congrats_text", "congrats_text", "Congratulations text", "main"),
    ("reviewer_controls", "reviewer_controls", "Reviewer controls", "main"),
    ("notifications", "notifications", "Notifications", "main"),
)

SIMPLE_FONT_DEFAULTS = {role[0]: role[3] for role in FONT_ROLES}
COMPONENT_FONT_SIZE_DEFAULTS = {
    "deck_title": 13,
}


def _current_simple_font_size(role):
    default = SIMPLE_FONT_DEFAULTS[role]
    if mw is None or getattr(mw, "col", None) is None:
        return default
    try:
        return max(
            8,
            min(72, int(mw.col.conf.get(f"onigiri_font_size_{role}", default))),
        )
    except (TypeError, ValueError):
        return default


# ── availability probes ────────────────────────────────────────────────────────

def _mac_titlebar_supported():
    try:
        from ..integrations import mac_titlebar

        return bool(mac_titlebar.is_supported())
    except Exception:
        return False


def _mac_app_icon_supported():
    try:
        from ..integrations import mac_app_icon

        return bool(mac_app_icon.is_supported())
    except Exception:
        return False


def _synapsepro_present():
    try:
        from ..rendering import patcher

        return bool(patcher.is_synapsepro_identified())
    except Exception:
        return False


# ── field helpers ──────────────────────────────────────────────────────────────

def _language_parts(lang_name):
    """Splits 'Português (Brasil)' into a clean title and a code-led caption."""
    title, note = lang_name, ""
    if " (" in lang_name and lang_name.endswith(")"):
        title, note = lang_name[:-1].split(" (", 1)
    code = LANGUAGES.get(lang_name, "en").upper()
    subtitle = f"{code} · {note.upper()}" if note else code
    return title, subtitle


def _language_preview(code):
    """English -> target pairs for a handful of familiar UI strings."""
    from ..core.translations import TRANSLATIONS

    english = TRANSLATIONS.get("en", {})
    target = TRANSLATIONS.get(code, {})
    pairs = []
    for key in LANGUAGE_PREVIEW_KEYS:
        source = english.get(key)
        if not source:
            continue
        pairs.append({
            "from": source,
            "to": target.get(key, source),
            "missing": key not in target,
        })
    return pairs


def _language_options():
    ordered = [name for name in LANGUAGE_ORDER if name in LANGUAGES]
    ordered += [name for name in LANGUAGES if name not in LANGUAGE_ORDER]
    options = []
    for name in ordered:
        code = LANGUAGES.get(name, "en")
        title, subtitle = _language_parts(name)
        options.append({
            "value": name,
            "label": title,
            "sub": subtitle,
            "code": code,
            "emoji": LANGUAGE_FLAGS.get(name, "🌐"),
            "greeting": LANGUAGE_GREETINGS.get(code, title),
            "preview": _language_preview(code),
        })
    return options


def _font_options():
    """Every registered font key, ordered with the default first."""
    try:
        from ..ui_kit.fonts import get_all_fonts

        fonts = get_all_fonts(_addon_root())
    except Exception:
        fonts = {}
    options = []
    for key, info in fonts.items():
        label = str((info or {}).get("name") or (info or {}).get("family") or key)
        options.append({
            "value": key,
            "label": label,
            "family": str((info or {}).get("family", "") or ""),
        })
    options.sort(key=lambda o: (o["value"] != "system", o["label"].lower()))
    return options


def _addon_root():
    import os

    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── pages ──────────────────────────────────────────────────────────────────────

def _modes_page():
    # Focus / Flow / Zen are a ladder, not three independent switches: each one
    # contains the previous (see the `cascade` rules, which mirror the old
    # dialog's _on_*_toggled handlers). `level` tells the renderer where each
    # sits, so the nesting is visible instead of implied.
    immersion = [
        {
            "id": "hideNativeHeaderAndBottomBar",
            "type": "mode_card",
            "level": 1,
            "label": tr("mode_focus", "Focus"),
            "desc": tr("hide_anki_bars", "Hide Anki's bars"),
            "notes": [tr("replaces_top_bar", ""), tr("best_onigiri_experience", "The best Onigiri experience")],
            "icon": "mode-focus-eye.svg",
            "bind": {"kind": "config", "key": "hideNativeHeaderAndBottomBar"},
            "default": True,
            # Focus is the base level: switching it off collapses Flow and Zen too.
            "cascade": {"off": {"flowMode": False, "maxHide": False}},
        },
        {
            "id": "flowMode",
            "type": "mode_card",
            "level": 2,
            "label": tr("mode_flow", "Flow"),
            "desc": tr("everything_in_focus", ""),
            "notes": [tr("hides_onigiri_top_bar", ""), tr("restart_anki_note", "")],
            "icon": "mode-flow-wind.svg",
            "bind": {"kind": "config", "key": "flowMode"},
            "default": False,
            "cascade": {
                "on": {"hideNativeHeaderAndBottomBar": True},
                "off": {"maxHide": False},
            },
        },
        {
            "id": "maxHide",
            "type": "mode_card",
            "level": 3,
            "label": tr("mode_zen", "Zen"),
            "desc": tr("everything_in_flow", ""),
            "notes": [
                tr("hides_reviewer_bottom_bar", ""),
                tr("button_only_navigation", ""),
                tr("restart_anki_note", ""),
            ],
            "icon": "mode-zen-moon-regular.svg",
            "bind": {"kind": "config", "key": "maxHide"},
            "default": False,
            "cascade": {"on": {"flowMode": True, "hideNativeHeaderAndBottomBar": True}},
        },
    ]

    # These hide things too, but they stack with any immersion level rather than
    # being part of the ladder, so they get their own plain section.
    extras = [
        {
            "id": "fullHideMode",
            "type": "mode_card",
            "label": tr("mode_full", "Full"),
            "desc": tr("hide_top_menu_bar", ""),
            "notes": [
                tr("menu_bar_items_example", ""),
                tr("windows_linux_only", ""),
            ],
            "icon": "mode-full-window-maximize-regular.svg",
            "bind": {"kind": "config", "key": "fullHideMode"},
            "default": False,
        },
    ]

    if _mac_titlebar_supported():
        extras.append({
            "id": "hideMacTitleBar",
            "type": "mode_card",
            "label": tr("mode_seamless", "Seamless"),
            "desc": tr("hide_mac_title_bar", ""),
            "notes": [tr("mac_title_bar_keeps_buttons", ""), tr("macos_only", "")],
            "icon": "top_bar.svg",
            "bind": {"kind": "config", "key": "hideMacTitleBar"},
            "default": False,
        })

    if _synapsepro_present():
        extras.append({
            "id": "hideSynapseProSidebar",
            "type": "mode_card",
            "label": tr("synapsepro_sidebar", "SynapsePro sidebar"),
            "desc": tr("hide_synapsepro_sidebar", ""),
            "notes": [tr("synapsepro_sidebar_desc", "")],
            "icon": "sidebar_left_hidden.svg",
            "bind": {"kind": "config", "key": "hideSynapseProSidebar"},
            "default": False,
        })

    return {
        "id": "modes",
        "legacy_name": "Modes",
        "title": tr("modes", "Modes"),
        "icon": "modes.svg",
        "group": "general",
        "description": tr("modes_description", ""),
        "sections": [
            {
                "id": "immersion",
                "title": "",
                "layout": "ladder",
                "fields": immersion,
            },
            {
                "id": "modes_extras",
                "title": tr("settings_web_modes_extras", "Independent"),
                "fields": extras,
            },
        ],
        "post_save": ["modes"],
    }


def _languages_page():
    return {
        "id": "languages",
        "legacy_name": "Languages",
        "title": tr("languages", "Languages"),
        "icon": "languages.svg",
        "group": "general",
        "description": tr("language_description", ""),
        "sections": [{
            "id": "language",
            "title": "",
            "fields": [{
                "id": "language",
                "type": "language",
                "label": "",
                "bind": {"kind": "config", "key": "language"},
                "default": "English (Default)",
                "options": _language_options(),
            }],
        }],
        "post_save": ["language"],
    }


def _sync_page():
    made_by = tr("sync_made_by", "Made by h0tp")
    custom_cascade = {
        "on": {"ankiweb_sync_preset": "custom"},
        "off": {"ankiweb_sync_preset": "custom"},
    }
    return {
        "id": "sync",
        "legacy_name": "Sync",
        "title": tr("sync_button", "Sync"),
        "icon": "sync.svg",
        "group": "general",
        "description": "",
        "sections": [{
            "id": "sync",
            "title": "",
            "fields": [
                {
                    "id": "ankiweb_sync_enabled",
                    "type": "toggle",
                    "hero": True,
                    "icon": "sync.svg",
                    "label": tr("sync_title", "AnkiWeb sync"),
                    "desc": made_by,
                    "desc_link": {"text": "h0tp", "href": "https://github.com/h0tp-ftw"},
                    "bind": {"kind": "config", "key": "ankiweb_sync_enabled"},
                    "default": True,
                },
                {
                    "id": "ankiweb_sync_preset",
                    "type": "choice",
                    "advanced": True,
                    "label": tr("sync_what", "What should sync?"),
                    "desc": tr(
                        "sync_what_desc",
                        "Choose a ready-made policy, or use Advanced settings "
                        "to select each category.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_preset"},
                    "default": "custom",
                    "options": [
                        {"value": "theme_only", "label": tr("sync_theme_only", "Theme only")},
                        {"value": "games_only", "label": tr("sync_games_only", "Mini-games only")},
                        {"value": "everything", "label": tr("sync_everything", "Everything")},
                        {"value": "custom", "label": tr("custom", "Custom")},
                    ],
                    "cascade": {
                        "theme_only": {
                            "ankiweb_sync_theme": True,
                            "ankiweb_sync_profile": False,
                            "ankiweb_sync_games": False,
                            "ankiweb_sync_study_tools": False,
                            "ankiweb_sync_assets": True,
                            "ankiweb_sync_layout": False,
                        },
                        "games_only": {
                            "ankiweb_sync_theme": False,
                            "ankiweb_sync_profile": False,
                            "ankiweb_sync_games": True,
                            "ankiweb_sync_study_tools": False,
                            "ankiweb_sync_assets": False,
                            "ankiweb_sync_layout": False,
                        },
                        "everything": {
                            "ankiweb_sync_theme": True,
                            "ankiweb_sync_profile": True,
                            "ankiweb_sync_games": True,
                            "ankiweb_sync_study_tools": True,
                            "ankiweb_sync_assets": True,
                            "ankiweb_sync_layout": True,
                        },
                    },
                },
                {
                    "id": "sync_state_note",
                    "type": "note",
                    "label": tr("sync_bullet_1", ""),
                    "desc": tr("sync_bullet_4", ""),
                },
                {
                    "id": "sync_notes",
                    "type": "note",
                    "layout": "grid",
                    "items": [tr("sync_bullet_2", ""), tr("sync_bullet_3", "")],
                },
            ],
        }, {
            "id": "sync_categories",
            "advanced_only": True,
            "title": tr("sync_categories", "Sync categories"),
            "description": tr(
                "sync_categories_desc",
                "These choices are local to this computer and are not copied to other devices.",
            ),
            "fields": [
                {
                    "id": "ankiweb_sync_theme", "type": "toggle", "advanced": True,
                    "label": tr("sync_theme_settings", "Theme & appearance settings"),
                    "desc": tr(
                        "sync_theme_settings_desc",
                        "Colors, backgrounds, fonts, modes, and visual behavior.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_theme"}, "default": True,
                    "cascade": custom_cascade,
                },
                {
                    "id": "ankiweb_sync_profile", "type": "toggle", "advanced": True,
                    "label": tr("sync_profile", "Profile personalization"),
                    "desc": tr(
                        "sync_profile_desc",
                        "Profile name, picture choices, bio, status, and "
                        "profile presentation.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_profile"}, "default": True,
                    "cascade": custom_cascade,
                },
                {
                    "id": "ankiweb_sync_games", "type": "toggle", "advanced": True,
                    "label": tr("sync_game_data", "Mini-game settings & progress"),
                    "desc": tr(
                        "sync_game_data_desc",
                        "Onigimon, Nook Level, Mochi, achievements, and "
                        "Hexagon Land data.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_games"}, "default": True,
                    "cascade": custom_cascade,
                },
                {
                    "id": "ankiweb_sync_study_tools", "type": "toggle", "advanced": True,
                    "label": tr("sync_study_tools", "Study-tool data"),
                    "desc": tr(
                        "sync_study_tools_desc",
                        "Prep Station plans, Hashi Notes, and Pomodoro settings.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_study_tools"}, "default": True,
                    "cascade": custom_cascade,
                },
                {
                    "id": "ankiweb_sync_assets", "type": "toggle", "advanced": True,
                    "label": tr("sync_custom_assets", "Custom images, icons, fonts & themes"),
                    "desc": tr(
                        "sync_custom_assets_desc",
                        "Copies the files used by your appearance settings.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_assets"}, "default": True,
                    "cascade": custom_cascade,
                },
                {
                    "id": "ankiweb_sync_layout", "type": "toggle", "advanced": True,
                    "label": tr("sync_layout_settings", "Layout settings"),
                    "desc": tr(
                        "sync_layout_settings_desc",
                        "Widget placement, font sizes, margins, scaling, and other "
                        "screen-specific dimensions. Off keeps each computer's "
                        "layout local.",
                    ),
                    "bind": {"kind": "config", "key": "ankiweb_sync_layout"}, "default": False,
                    "cascade": custom_cascade,
                },
            ],
        }],
    }


def _image_field(field_id, folder, label, **extra):
    """A picture slot backed by the gallery popover.

    `light_field` / `dark_field` name the two keys used while Dynamic mode is
    on; without them (or with it off) the field stores one filename in its own
    key. Those companion keys are declared as `hidden` fields so the store
    still persists them — the popover writes them, nothing renders them."""
    field = {
        "id": field_id,
        "type": "image",
        "label": label,
        "folder": folder,
        "bind": {"kind": "col", "key": field_id},
        "default": "",
    }
    field.update(extra)
    if field.get("light_field"):
        field.setdefault("theme_mode_field", field_id + "_theme_mode")
    return field


def _designer_preview_section(
    section_id, preview_kind, fields, title="", icon="", dynamic_keys=None,
    sync_toggle_id=None, sync_hidden_fields=None, stage_side=False,
    icon_colors_inline=False, head_to_deck=False, subsections=None,
    hide_deck_when=None, preview_dynamic_field="", full_width_color_grid=False,
    show_when=None,
):
    """One of Main menu's self-contained "designer" cards: a live preview stage
    (painted client-side by PREVIEW_PAINTERS[preview_kind] in settings.js) plus
    its own controls, all in one section — unlike Profile's preview, which pulls
    fields from sibling sections into embedded tabs, Main menu's designers are
    single stacked cards, so the fields simply live on this same section.

    `dynamic_keys`, when given, is a list of "single"/"separate" theme-mode
    field ids that a single header switch (mirroring Profile's grouped Dynamic
    mode toggle — see PROFILE_DYNAMIC_KEYS in settings.js) sets together,
    matching how the legacy dialog's one Dynamic-mode toggle drove several
    theme-mode keys at once (e.g. Main Background's color AND image).

    `sync_toggle_id` + `sync_hidden_fields`: Stats Widgets and Deck Stats each
    have a "Sync with widgets" toggle that, when on, takes its
    blur/opacity/radius/stroke/box-colour values from Organize Widgets —
    so those rows collapse away entirely rather than sitting there greyed out,
    the same way a setting the current design cannot use disappears."""
    section = {
        "id": section_id,
        "title": title,
        # Sub-menu tab glyph, used when the labels no longer fit beside the
        # page title (settings.js measures and swaps the strip to icons).
        "icon": icon,
        "layout": "designer_preview",
        "preview_kind": preview_kind,
        # An optional regular toggle that determines whether the preview has
        # separate light and dark states. Unlike `dynamic_keys`, it already
        # persists its own boolean value and remains a normal deck control.
        "preview_dynamic_field": preview_dynamic_field,
        # Stage beside the controls instead of above them, and one column of
        # controls in schema order. For a preview whose subject is tall and
        # narrow — the sidebar — a full-width stage above a two-column deck
        # wastes the height that is the whole point of the picture.
        "stage_side": bool(stage_side),
        # Some previews have many option controls. Keep their configuration
        # rows in the deck below the stage while reserving the header for the
        # preview-only state selector and the shared utility controls.
        "head_to_deck": bool(head_to_deck),
        # Show an icon field's companion colour under its tile, not only inside
        # its popover (settings.js renderIconTileColors).
        "icon_colors_inline": bool(icon_colors_inline),
        # A compact color palette can span both deck columns below the regular
        # controls instead of leaving half the card empty.
        "full_width_color_grid": bool(full_width_color_grid),
        # Some background modes inherit every value from another surface. In
        # that state their local controls are not applicable and the whole
        # settings deck should be removed, not left as an empty panel.
        "hide_deck_when": hide_deck_when or {},
        # Optional labelled groups inside the controls deck. Each entry is
        # {"id": ..., "title": ..., "fields": [...]} and keeps grouping
        # declarative without changing the field bindings.
        "subsections": subsections or [],
        "dynamic_keys": dynamic_keys or [],
        "sync_toggle_id": sync_toggle_id or "",
        "sync_hidden_fields": sync_hidden_fields or [],
        "fields": fields,
    }
    if show_when:
        section["show_when"] = show_when
    return section


def _image_list_field(field_id, folder, label, **extra):
    """A reorderable list of pictures backed by the same gallery popover as
    `_image_field`, for a setting that holds several images at once (Main
    Background's slideshow) instead of exactly one."""
    field = {
        "id": field_id,
        "type": "image_list",
        "label": label,
        "folder": folder,
        "bind": {"kind": "col", "key": field_id},
        "default": [],
    }
    field.update(extra)
    return field


def _hidden_field(field_id, default=""):
    return {
        "id": field_id,
        "type": "hidden",
        "label": "",
        "bind": {"kind": "col", "key": field_id},
        "default": default,
    }


def _hidden_config_field(field_id, path, default=""):
    """Like `_hidden_field`, but for a value that lives in the addon config
    (`conf.get(...)`) instead of `mw.col.conf`."""
    return {
        "id": field_id,
        "type": "hidden",
        "label": "",
        "bind": {"kind": "config", "path": path},
        "default": default,
    }


def _color_pair_field(field_id, label, light_field, dark_field, dynamic_field, **extra):
    """The light/dark colour pair, rendered as one control.

    Two independent colour rows made the light/dark relationship something the
    user had to infer from the labels, and gave nowhere to hang "use the same
    colour for both". This is the colour twin of `_image_field`: one row, one or
    two swatches, one link switch. The two real keys stay as `hidden` fields so
    every existing reader keeps finding them where it always did."""
    field = {
        "id": field_id,
        "type": "color_pair",
        "label": label,
        "light_field": light_field,
        "dark_field": dark_field,
        "dynamic_field": dynamic_field,
        # Remembers an explicit "same for both" across sessions. Left unset it
        # is inferred from the values themselves, so nothing has to be migrated
        # and a profile saved before this existed opens exactly as it was.
        "theme_mode_field": field_id + "_theme_mode",
    }
    field.update(extra)
    return field


def _profile_page():
    return {
        "id": "profile",
        "legacy_name": "Profile",
        "title": tr("profile", "Profile"),
        "icon": "person.svg",
        "group": "general",
        "description": tr("profile_description", "Manage your profile information, layout styles, pictures, and panel modules."),
        "sections": [
            {
                "id": "profile_preview_section",
                "title": "",
                "layout": "profile_preview",
                "fields": [],
            },
            {
                "id": "profile_info",
                "title": tr("profile_information", "Profile Information"),
                "fields": [
                    {
                        "id": "userName",
                        "type": "text",
                        "label": tr("user_name", "User Name"),
                        "bind": {"kind": "config", "key": "userName"},
                        "default": "USER",
                    },
                    {
                        "id": "userBirthday",
                        "type": "text",
                        "label": tr("birthday", "Birthday"),
                        "bind": {"kind": "config", "key": "userBirthday"},
                        "default": "",
                        "placeholder": "YYYY-MM-DD",
                    },
                    {
                        "id": "profile_bio",
                        "type": "text",
                        "advanced": True,
                        "label": tr("profile_bio", "Bio"),
                        "multiline": True,
                        "bind": {"kind": "config", "path": ["onigiriProfile", "bio"]},
                        "default": "",
                    },
                    {
                        "id": "profile_music",
                        "type": "text",
                        "advanced": True,
                        "label": tr("profile_music", "Music Link"),
                        "placeholder": "https://open.spotify.com/... | https://music.apple.com/...",
                        "bind": {"kind": "config", "path": ["onigiriProfile", "spotifyLink"]},
                        "default": "",
                    },
                ],
            },
            {
                "id": "profile_panel_toggles",
                "advanced_only": True,
                "title": tr("profile_panel_toggles_header", "Show in Profile Sidebar"),
                "fields": [
                    {
                        "id": "profile_sidebar_active_cards",
                        "type": "toggle",
                        "label": tr("profile_sidebar_active_cards", "Active Cards"),
                        "bind": {"kind": "config", "path": ["onigiriProfilePanel", "show_active_cards"]},
                        "default": True,
                    },
                    {
                        "id": "profile_sidebar_today_stats",
                        "type": "toggle",
                        "label": tr("profile_sidebar_today_stats", "Today's Study Stats"),
                        "bind": {"kind": "config", "path": ["onigiriProfilePanel", "show_today_stats"]},
                        "default": True,
                    },
                    {
                        "id": "profile_panel_weekly_chart",
                        "type": "toggle",
                        "label": tr("profile_panel_weekly_chart", "Weekly Study Chart"),
                        "bind": {"kind": "config", "path": ["onigiriProfilePanel", "show_weekly_chart"]},
                        "default": True,
                    },
                    {
                        "id": "profile_panel_nook_level",
                        "type": "toggle",
                        "label": tr("profile_panel_nook_level", "Nook Level Progress"),
                        "bind": {"kind": "config", "path": ["onigiriProfilePanel", "show_nook_level"]},
                        "default": True,
                    },
                    {
                        "id": "profile_panel_hexagon_land",
                        "type": "toggle",
                        "label": tr("profile_panel_hexagon_land", "Hexagon Land Count"),
                        "bind": {"kind": "config", "path": ["onigiriProfilePanel", "show_hexagon_land"]},
                        "default": True,
                    },
                    {
                        "id": "profile_panel_onigimon_hp",
                        "type": "toggle",
                        "label": tr("profile_panel_onigimon_hp", "Onigimon HP"),
                        "bind": {"kind": "config", "path": ["onigiriProfilePanel", "show_onigimon_hp"]},
                        "default": True,
                    },
                ],
            },
            {
                # The Profile Sidebar panel's backdrop. These colours paint
                # the panel itself; its cover image below is an independent
                # image that stays at the top of that panel.
                "id": "profile_page_background",
                "advanced_only": True,
                "title": tr("profile_page_background", "Profile Page Background"),
                "fields": [
                    {
                        "id": "onigiri_profile_page_bg_mode",
                        "type": "choice",
                        "label": tr("bg_mode", "Background Mode"),
                        "bind": {"kind": "col", "key": "onigiri_profile_page_bg_mode"},
                        "default": "color",
                        "options": [
                            {"value": "color", "label": tr("color_only", "Color only")},
                            {"value": "gradient", "label": tr("gradient", "Gradient")},
                        ],
                    },
                    {
                        "id": "onigiri_profile_page_bg_dynamic_mode",
                        "type": "toggle",
                        "label": tr("dynamic_mode", "Dynamic mode"),
                        "bind": {"kind": "col", "key": "onigiri_profile_page_bg_dynamic_mode"},
                        "default": True,
                    },
                    _color_pair_field(
                        "onigiri_profile_page_bg_color1",
                        tr("color", "Color"),
                        "onigiri_profile_page_bg_light_color1",
                        "onigiri_profile_page_bg_dark_color1",
                        "onigiri_profile_page_bg_dynamic_mode",
                    ),
                    _hidden_field("onigiri_profile_page_bg_light_color1", "#F5F5F5"),
                    _hidden_field("onigiri_profile_page_bg_dark_color1", "#2C2C2C"),
                    _hidden_field("onigiri_profile_page_bg_color1_theme_mode"),
                    _color_pair_field(
                        "onigiri_profile_page_bg_color2",
                        tr("gradient_second_color", "Second Color"),
                        "onigiri_profile_page_bg_light_color2",
                        "onigiri_profile_page_bg_dark_color2",
                        "onigiri_profile_page_bg_dynamic_mode",
                        show_when={"field": "onigiri_profile_page_bg_mode", "values": ["gradient"]},
                    ),
                    _hidden_field("onigiri_profile_page_bg_light_color2", "#E0E0E0"),
                    _hidden_field("onigiri_profile_page_bg_dark_color2", "#1A1A1A"),
                    _hidden_field("onigiri_profile_page_bg_color2_theme_mode"),
                    _image_field(
                        "onigiri_profile_sidebar_cover_image",
                        "profile_bg",
                        tr("profile_sidebar_cover", "Profile Sidebar Cover"),
                        dynamic_field="onigiri_profile_page_bg_dynamic_mode",
                        light_field="onigiri_profile_sidebar_cover_image_light",
                        dark_field="onigiri_profile_sidebar_cover_image_dark",
                        empty_label=tr("none_default", "Default"),
                    ),
                    _hidden_field("onigiri_profile_sidebar_cover_image_light"),
                    _hidden_field("onigiri_profile_sidebar_cover_image_dark"),
                    _hidden_field("onigiri_profile_sidebar_cover_image_theme_mode"),
                ],
            },
            {
                "id": "profile_type_section",
                "title": tr("profile_layout_type", "Profile Layout"),
                "fields": [
                    {
                        "id": "modern_menu_profile_type",
                        "type": "choice",
                        "label": tr("profile_type", "Profile Type"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_type"},
                        "default": "bar",
                        "options": [
                            {"value": "bar", "label": tr("profile_type_bar", "Bar")},
                            {"value": "ring", "label": tr("profile_type_ring", "Ring")},
                            {"value": "minimal", "label": tr("profile_type_minimal", "Minimal")},
                        ],
                    },
                ],
            },
            {
                "id": "profile_name_appearance",
                "title": tr("profile_name_appearance", "Profile Name Appearance"),
                "fields": [
                    {
                        "id": "onigiri_font_profile_name",
                        "type": "font",
                        "advanced": True,
                        "label": tr("profile_name_font", "Name Font"),
                        "bind": {"kind": "col", "key": "onigiri_font_profile_name"},
                        "default": "sync",
                        "options": [
                            {"value": "sync", "label": tr("sync_with_theme", "Sync with theme")},
                        ] + _font_options(),
                    },
                    {
                        "id": "onigiri_font_size_profile_name",
                        "type": "number",
                        "advanced": True,
                        "label": tr("font_size", "Size"),
                        "bind": {"kind": "col", "key": "onigiri_font_size_profile_name"},
                        "default": _current_simple_font_size("main"),
                        "min": 8,
                        "max": 72,
                        "step": 1,
                        "suffix": "px",
                        "reset_to": _current_simple_font_size("main"),
                    },
                    {
                        "id": "onigiri_font_profile_level",
                        "type": "font",
                        "advanced": True,
                        "label": tr("profile_level_font", "Level Font"),
                        "bind": {"kind": "col", "key": "onigiri_font_profile_level"},
                        "default": "sync",
                        "options": [
                            {"value": "sync", "label": tr("sync_with_theme", "Sync with theme")},
                        ] + _font_options(),
                    },
                    {
                        "id": "onigiri_font_size_profile_level",
                        "type": "number",
                        "advanced": True,
                        "label": tr("font_size", "Size"),
                        "bind": {"kind": "col", "key": "onigiri_font_size_profile_level"},
                        "default": 11,
                        "min": 8,
                        "max": 72,
                        "step": 1,
                        "suffix": "px",
                        "reset_to": 11,
                    },
                    # One of the four legacy per-asset Dynamic mode flags. The
                    # WebUI shows a single Dynamic mode switch in the profile
                    # preview header that writes all four; they stay registered
                    # here because that is what binds them to the collection.
                    # Renderers still read each key individually.
                    {
                        "id": "modern_menu_profile_name_dynamic_mode",
                        "type": "toggle",
                        "label": tr("dynamic_mode", "Dynamic mode"),
                        "desc": tr(
                            "profile_name_dynamic_desc",
                            "Use separate colors for light and dark themes",
                        ),
                        "bind": {"kind": "col", "key": "modern_menu_profile_name_dynamic_mode"},
                        "default": True,
                    },
                    _color_pair_field(
                        "modern_menu_profile_name_color",
                        tr("color", "Color"),
                        "modern_menu_profile_name_color_light",
                        "modern_menu_profile_name_color_dark",
                        "modern_menu_profile_name_dynamic_mode",
                    ),
                    _hidden_field(
                        "modern_menu_profile_name_color_light",
                        config.DEFAULTS["colors"]["light"]["--fg"],
                    ),
                    _hidden_field(
                        "modern_menu_profile_name_color_dark",
                        config.DEFAULTS["colors"]["dark"]["--fg"],
                    ),
                    _hidden_field("modern_menu_profile_name_color_theme_mode"),
                    _color_pair_field(
                        "modern_menu_profile_level_color",
                        tr("color", "Color"),
                        "modern_menu_profile_level_color_light",
                        "modern_menu_profile_level_color_dark",
                        "modern_menu_profile_name_dynamic_mode",
                    ),
                    _hidden_field(
                        "modern_menu_profile_level_color_light",
                        config.DEFAULT_PROFILE_LEVEL_COLOR,
                    ),
                    _hidden_field(
                        "modern_menu_profile_level_color_dark",
                        config.DEFAULT_PROFILE_LEVEL_COLOR,
                    ),
                    _hidden_field("modern_menu_profile_level_color_theme_mode"),
                ],
            },
            {
                "id": "profile_fill_appearance",
                "title": tr("profile_ring_color", "Ring Color"),
                "fields": [
                    # Read-only: whether the classic dialog's Nook Level minigame
                    # is on. This section only makes sense (and is only shown —
                    # see updateProfileVisibility in settings.js) when it's off
                    # and Ring is the selected Profile Type, so JS needs the
                    # current value even though nothing here edits it.
                    _hidden_config_field("restaurant_level_nook_enabled_ro", ["restaurant_level", "enabled"], False),
                    # Written by the shared Dynamic mode switch — see the note on
                    # modern_menu_profile_name_dynamic_mode above.
                    {
                        "id": "modern_menu_profile_fill_dynamic_mode",
                        "type": "toggle",
                        "label": tr("dynamic_mode", "Dynamic mode"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_fill_dynamic_mode"},
                        "default": True,
                    },
                    _color_pair_field(
                        "modern_menu_profile_fill_color",
                        tr("color", "Color"),
                        "modern_menu_profile_fill_color_light",
                        "modern_menu_profile_fill_color_dark",
                        "modern_menu_profile_fill_dynamic_mode",
                    ),
                    _hidden_field("modern_menu_profile_fill_color_light", "#4f7cff"),
                    _hidden_field("modern_menu_profile_fill_color_dark", "#4f7cff"),
                    _hidden_field("modern_menu_profile_fill_color_theme_mode"),
                ],
            },
            {
                "id": "profile_picture_appearance",
                "title": tr("profile_picture", "Profile Picture"),
                "fields": [
                    {
                        "id": "modern_menu_profile_picture_mode",
                        "type": "choice",
                        "label": tr("picture_mode", "Picture Mode"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_picture_mode"},
                        "default": "image",
                        "options": [
                            {"value": "image", "label": tr("image", "Image")},
                            {"value": "custom", "label": tr("color_only", "Color only")},
                            {"value": "accent", "label": tr("accent_color", "Accent color")},
                        ],
                    },
                    # Written by the shared Dynamic mode switch — see the note on
                    # modern_menu_profile_name_dynamic_mode above.
                    {
                        "id": "modern_menu_profile_picture_dynamic_mode",
                        "type": "toggle",
                        "label": tr("dynamic_mode", "Dynamic mode"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_picture_dynamic_mode"},
                        "default": True,
                    },
                    _image_field(
                        "modern_menu_profile_picture",
                        "profile",
                        tr("profile_picture", "Profile Picture"),
                        dynamic_field="modern_menu_profile_picture_dynamic_mode",
                        light_field="modern_menu_profile_picture_light",
                        dark_field="modern_menu_profile_picture_dark",
                        empty_label=tr("none_default", "Default"),
                    ),
                    _hidden_field("modern_menu_profile_picture_light"),
                    _hidden_field("modern_menu_profile_picture_dark"),
                    _hidden_field("modern_menu_profile_picture_theme_mode"),
                    _color_pair_field(
                        "modern_menu_profile_picture_color",
                        tr("color", "Color"),
                        "modern_menu_profile_picture_color_light",
                        "modern_menu_profile_picture_color_dark",
                        "modern_menu_profile_picture_dynamic_mode",
                        # Color only has no per-colour link control. When the
                        # shared Dynamic Mode is on, always show both theme
                        # values even if they currently match.
                        always_split=True,
                    ),
                    _hidden_field("modern_menu_profile_picture_color_light", "#8CACB4"),
                    _hidden_field("modern_menu_profile_picture_color_dark", "#B8BDC3"),
                    _hidden_field("modern_menu_profile_picture_color_theme_mode"),
                    {
                        "id": "modern_menu_profile_picture_content_type",
                        "type": "choice",
                        "label": tr("profile_avatar_content", "Avatar Content"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_picture_content_type"},
                        "default": "letter",
                        "options": [
                            {"value": "letter", "label": tr("profile_avatar_letter", "Letter/Emoji")},
                            {"value": "icon", "label": tr("profile_avatar_icon", "Icon")},
                        ],
                    },
                    {
                        "id": "modern_menu_profile_picture_letter",
                        "type": "text",
                        "label": tr("profile_avatar_letter", "Letter/Emoji"),
                        "desc": tr(
                            "profile_avatar_letter_desc",
                            "Leave blank to use your initial. Type ... to hide it.",
                        ),
                        "bind": {"kind": "col", "key": "modern_menu_profile_picture_letter"},
                        "default": "",
                        "max_graphemes": 1,
                        "blank_token": "...",
                    },
                    {
                        "id": "modern_menu_profile_picture_icon",
                        "type": "icon",
                        "label": tr("profile_avatar_icon", "Icon"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_picture_icon"},
                        "default": "system:onigiri.svg",
                    },
                    _color_pair_field(
                        "modern_menu_profile_picture_icon_color",
                        tr("profile_avatar_icon_color", "Icon Color"),
                        "modern_menu_profile_picture_icon_color_light",
                        "modern_menu_profile_picture_icon_color_dark",
                        "modern_menu_profile_picture_dynamic_mode",
                        # Keep both theme slots visible even when their
                        # current values match, so the icon picker can be
                        # configured independently for light and dark mode.
                        always_split=True,
                    ),
                    _hidden_field("modern_menu_profile_picture_icon_color_light", "#FFFFFF"),
                    _hidden_field("modern_menu_profile_picture_icon_color_dark", "#FFFFFF"),
                    _hidden_field("modern_menu_profile_picture_icon_color_theme_mode"),
                ],
            },
            {
                "id": "profile_bg_appearance",
                "title": tr("profile_bar_bg", "Profile Bar Background"),
                "fields": [
                    {
                        "id": "modern_menu_profile_bg_mode",
                        "type": "choice",
                        "label": tr("bg_mode", "Background Mode"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_bg_mode"},
                        "default": "image",
                        "options": [
                            {"value": "image", "label": tr("image", "Image")},
                            {"value": "custom", "label": tr("color_only", "Color only")},
                            {"value": "accent", "label": tr("accent_color", "Accent color")},
                        ],
                    },
                    # Written by the shared Dynamic mode switch — see the note on
                    # modern_menu_profile_name_dynamic_mode above.
                    {
                        "id": "modern_menu_profile_bg_dynamic_mode",
                        "type": "toggle",
                        "label": tr("dynamic_mode", "Dynamic mode"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_bg_dynamic_mode"},
                        "default": True,
                    },
                    _image_field(
                        "modern_menu_profile_bg_image",
                        "profile_bg",
                        tr("select_bg_image", "Background Image"),
                        dynamic_field="modern_menu_profile_bg_dynamic_mode",
                        light_field="modern_menu_profile_bg_image_light",
                        dark_field="modern_menu_profile_bg_image_dark",
                        empty_label=tr("none_default", "Default"),
                    ),
                    _hidden_field("modern_menu_profile_bg_image_light"),
                    _hidden_field("modern_menu_profile_bg_image_dark"),
                    _hidden_field("modern_menu_profile_bg_image_theme_mode"),
                    # Shown in Image mode too, not only in Color-only: it fills
                    # the bar *behind* the picture, so it is what the user sees
                    # blending through as the opacity slider comes down. Having
                    # to leave Image mode to set it was the reason a low opacity
                    # looked like it faded to nothing in particular.
                    _color_pair_field(
                        "modern_menu_profile_bg_color",
                        tr("color", "Color"),
                        "modern_menu_profile_bg_color_light",
                        "modern_menu_profile_bg_color_dark",
                        "modern_menu_profile_bg_dynamic_mode",
                        desc_alt=tr(
                            "settings_web_bg_color_behind_image",
                            "Sits behind the image — it blends through as opacity drops.",
                        ),
                    ),
                    _hidden_field(
                        "modern_menu_profile_bg_color_light",
                        config.DEFAULTS["colors"]["light"]["--profile-page-bg"],
                    ),
                    _hidden_field(
                        "modern_menu_profile_bg_color_dark",
                        config.DEFAULTS["colors"]["dark"]["--profile-page-bg"],
                    ),
                    _hidden_field("modern_menu_profile_bg_color_theme_mode"),
                    {
                        "id": "modern_menu_profile_bg_blur",
                        "type": "slider",
                        "label": tr("blur", "Blur"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_bg_blur"},
                        "default": 0,
                        "min": 0,
                        "max": 100,
                        "step": 1,
                        "suffix": "%",
                        "min_label": "0%",
                        "max_label": "100%",
                    },
                    {
                        "id": "modern_menu_profile_bg_opacity",
                        "type": "slider",
                        "label": tr("opacity", "Opacity"),
                        "bind": {"kind": "col", "key": "modern_menu_profile_bg_opacity"},
                        "default": 50,
                        "min": 0,
                        "max": 100,
                        "step": 1,
                        "suffix": "%",
                        "min_label": "0%",
                        "max_label": "100%",
                    },
                ],
            },
        ],
        "post_save": ["profile"],
    }


def _mac_app_icon_page():
    from ..integrations import mac_app_icon

    plat = mac_app_icon.platform_name()
    options = []
    for item in mac_app_icon.ICON_DEFINITIONS:
        options.append({
            "value": item["id"],
            "group": item["group"],
            "label": tr(item["label_key"], item["label_fallback"]),
            "preview_path": mac_app_icon.icon_svg_path(item["id"]),
        })

    custom_cfg = mac_app_icon.current_custom_config()
    custom_preview_path = mac_app_icon.user_image_preview_path(
        custom_cfg.get("image_file", "")
    )

    if plat == "windows":
        page_desc = tr(
            "app_icon_page_desc_win",
            "Customize Anki’s icon in the Windows taskbar, title bar, and Alt+Tab switcher.",
        )
        field_desc = tr(
            "app_icon_desc_win",
            "Choose Anki’s icon in the taskbar, window title bar, and Alt+Tab while Anki is running.",
        )
        system_section_title = tr("app_icon_system_section_win", "Windows Integration")
        persist_desc = tr(
            "app_icon_persist_desc_win",
            "Updates writable Anki shortcuts (Desktop, Start Menu, and pinned Taskbar) with the chosen icon so it persists after quitting.",
        )
        dock_light_label = tr("app_icon_dock_light_win", "Light Taskbar")
        dock_dark_label = tr("app_icon_dock_dark_win", "Dark Taskbar")
    elif plat == "linux":
        page_desc = tr(
            "app_icon_page_desc_linux",
            "Customize Anki’s icon in the dock, panel, title bar, and application switcher.",
        )
        field_desc = tr(
            "app_icon_desc_linux",
            "Choose Anki’s icon in your dock, panel, and window switcher while Anki is running.",
        )
        system_section_title = tr("app_icon_system_section_linux", "Linux Integration")
        persist_desc = tr(
            "app_icon_persist_desc_linux",
            "Updates your user Anki desktop entry (~/.local/share/applications) with the chosen icon so it persists in launchers and Wayland docks.",
        )
        dock_light_label = tr("mac_app_icon_dock_light", "Light Dock")
        dock_dark_label = tr("mac_app_icon_dock_dark", "Dark Dock")
    else:
        page_desc = tr(
            "mac_app_icon_page_desc",
            "Customize Anki’s icon in the macOS Dock, App Switcher, and Finder.",
        )
        field_desc = tr(
            "mac_app_icon_desc",
            "Choose Anki’s icon in the macOS Dock and App Switcher while Anki is running.",
        )
        system_section_title = tr("mac_app_icon_system_section", "macOS Integration")
        persist_desc = tr(
            "mac_app_icon_persist_desc",
            "Applies the chosen icon to Anki.app so it stays visible in Finder, Spotlight, and the Dock after quitting. Briefly refreshes the Dock when changed.",
        )
        dock_light_label = tr("mac_app_icon_dock_light", "Light Dock")
        dock_dark_label = tr("mac_app_icon_dock_dark", "Dark Dock")

    return {
        "id": "app_icon",
        "title": tr("mac_app_icon_title", "App Icon"),
        "icon": "mac_app_icon.svg",
        "group": "general",
        "description": page_desc,
        "sections": [
            {
                "id": "app_icon_studio",
                "title": "",
                "fields": [
                    {
                        "id": "macAppIcon",
                        "type": "mac_app_icon",
                        "label": "",
                        "desc": field_desc,
                        "default_label": tr("mac_app_icon_default", "Default Anki"),
                        "dock_light_label": dock_light_label,
                        "dock_dark_label": dock_dark_label,
                        "upload_formats": tr(
                            "app_icon_upload_formats_all",
                            "PNG, JPG, WebP, SVG, ICO or ICNS",
                        ),
                        "groups": [
                            {"id": "onigiri", "label": tr("mac_app_icon_group_onigiri", "Onigiri")},
                            {"id": "anki", "label": tr("mac_app_icon_group_anki", "Anki")},
                        ],
                        "vectors": mac_app_icon.studio_vector_assets(),
                        "custom_preview_path": custom_preview_path,
                        "bind": {"kind": "config", "key": "macAppIcon"},
                        "default": mac_app_icon.DEFAULT_ICON_ID,
                        "options": options,
                    },
                    _hidden_config_field(
                        "macAppIconShape",
                        ["macAppIconCustom", "shape"],
                        mac_app_icon.CUSTOM_DEFAULTS["shape"],
                    ),
                    _hidden_config_field(
                        "macAppIconBgColor",
                        ["macAppIconCustom", "bg_color"],
                        mac_app_icon.CUSTOM_DEFAULTS["bg_color"],
                    ),
                    _hidden_config_field(
                        "macAppIconPrimaryColor",
                        ["macAppIconCustom", "primary_color"],
                        mac_app_icon.CUSTOM_DEFAULTS["primary_color"],
                    ),
                    _hidden_config_field(
                        "macAppIconSecondaryColor",
                        ["macAppIconCustom", "secondary_color"],
                        mac_app_icon.CUSTOM_DEFAULTS["secondary_color"],
                    ),
                    _hidden_config_field(
                        "macAppIconAccentColor",
                        ["macAppIconCustom", "accent_color"],
                        mac_app_icon.CUSTOM_DEFAULTS["accent_color"],
                    ),
                    _hidden_config_field(
                        "macAppIconImageFile",
                        ["macAppIconCustom", "image_file"],
                        mac_app_icon.CUSTOM_DEFAULTS["image_file"],
                    ),
                    _hidden_config_field(
                        "macAppIconImageFit",
                        ["macAppIconCustom", "image_fit"],
                        mac_app_icon.CUSTOM_DEFAULTS["image_fit"],
                    ),
                    _hidden_config_field(
                        "macAppIconImageBgColor",
                        ["macAppIconCustom", "image_bg_color"],
                        mac_app_icon.CUSTOM_DEFAULTS["image_bg_color"],
                    ),
                ],
            },
            {
                "id": "app_icon_persistence",
                "title": system_section_title,
                "fields": [
                    {
                        "id": "macAppIconPersist",
                        "type": "toggle",
                        "label": tr("mac_app_icon_persist", "Keep icon when Anki is closed"),
                        "desc": persist_desc,
                        "bind": {"kind": "config", "key": "macAppIconPersist"},
                        "default": False,
                    },
                ],
            },
        ],
        "post_save": ["mac_app_icon"],
    }


def _themes_page():
    sections = [
        {
            "id": "theme_style_selector",
            "title": tr("theme_style", "Theme style"),
            "layout": "theme_style",
            "fields": [{
                "id": "onigiri_ui_theme",
                "type": "choice",
                "label": tr("theme_style", "Theme style"),
                "bind": {"kind": "config", "key": "onigiri_ui_theme"},
                "default": "classic",
                # Shima starts with quiet supporting UI: sidebar actions
                # use the compact icon strip and reviewer notifications use
                # their compact presentation. Notification size remains an
                # ordinary editable control after the theme is selected.
                "cascade": {
                    "shima": {
                        "sidebarActionsMode": "archived",
                        "g_notification_mode": "mini",
                    },
                },
                "options": [
                    {
                        "value": "classic",
                        "label": tr("theme_classic", "Onigiri"),
                        "sub": tr(
                            "theme_classic_desc",
                            "Onigiri's flexible widget dashboard",
                        ),
                    },
                    {
                        "value": "things3",
                        "label": "Kome (米)",
                        "sub": tr(
                            "theme_things3_desc",
                            "A calm, focused study ledger",
                        ),
                    },
                    {
                        "value": "shima",
                        "label": "Shima (島)",
                        "sub": tr(
                            "theme_shima_desc",
                            "A centered island for your decks",
                        ),
                    },
                ],
            }],
        },
        {
            "id": "theme_color_mode",
            "title": tr("theme_mode", "Color mode"),
            "fields": [{
                "id": "onigiri_theme_mode",
                "type": "choice",
                # The section heading already labels this control.
                "label": "",
                "desc": tr(
                    "theme_mode_desc",
                    "Follow Anki's light/dark mode or choose a fixed mode "
                    "for Onigiri.",
                ),
                # One shared preference for every visual style. Keep the
                # existing config key so saved Kome preferences carry over.
                "bind": {"kind": "config", "key": "onigiriThemeMode"},
                "default": "system",
                "options": [
                    {
                        "value": "system",
                        "label": tr("theme_mode_anki", "Sync with Anki"),
                    },
                    {
                        "value": "light",
                        "label": tr("theme_mode_light", "Force light mode"),
                    },
                    {
                        "value": "dark",
                        "label": tr("theme_mode_dark", "Force dark mode"),
                    },
                ],
            }],
        },
        {
            "id": "theme_gallery",
            "title": "",
            "layout": "themes",
            # Shared palette values used as live fallbacks by colour
            # controls that intentionally store an empty value to mean
            # "inherit". The Themes renderer does not draw these fields.
            "fields": [
                _hidden_config_field(
                    "theme_accent_light",
                    ["colors", "light", "--accent-color"],
                    config.DEFAULT_ACCENT_COLOR,
                ),
                _hidden_config_field(
                    "theme_accent_dark",
                    ["colors", "dark", "--accent-color"],
                    config.DEFAULT_ACCENT_COLOR,
                ),
                _hidden_config_field(
                    "theme_fg_light", ["colors", "light", "--fg"], "#212121"
                ),
                _hidden_config_field(
                    "theme_fg_dark", ["colors", "dark", "--fg"], "#e0e0e0"
                ),
                _hidden_config_field(
                    "theme_bg_light", ["colors", "light", "--bg"], "#f3f3f3"
                ),
                _hidden_config_field(
                    "theme_bg_dark", ["colors", "dark", "--bg"], "#171717"
                ),
                _hidden_config_field(
                    "theme_inset_light",
                    ["colors", "light", "--canvas-inset"],
                    "#ffffff",
                ),
                _hidden_config_field(
                    "theme_inset_dark",
                    ["colors", "dark", "--canvas-inset"],
                    "#2c2c2c",
                ),
                _hidden_config_field(
                    "theme_subtle_light",
                    ["colors", "light", "--fg-subtle"],
                    "#757575",
                ),
                _hidden_config_field(
                    "theme_subtle_dark",
                    ["colors", "dark", "--fg-subtle"],
                    "#9e9e9e",
                ),
                _hidden_config_field(
                    "theme_border_light",
                    ["colors", "light", "--border"],
                    "#e0e0e0",
                ),
                _hidden_config_field(
                    "theme_border_dark",
                    ["colors", "dark", "--border"],
                    "#424242",
                ),
            ],
        },
    ]

    return {
        "id": "themes",
        "legacy_name": "Themes",
        "title": tr("themes", "Themes"),
        "icon": "themes.svg",
        "group": "general",
        "description": tr(
            "themes_description",
            "Choose the visual system for Onigiri, then tune its appearance.",
        ),
        "sections": sections,
    }


def _kome_theme_section():
    """Focused Kome controls: visibility, surfaces, and chart palette."""
    def path(*parts):
        return {
            "kind": "config",
            "path": ["things_theme", *parts],
        }

    return {
        "id": "things3_appearance",
        "title": "Kome",
        "icon": "themes.svg",
        "layout": "kome_theme",
        "show_when": {
            "field": "onigiri_ui_theme",
            "values": ["things3"],
        },
        "description": tr(
            "things3_customization_desc",
            "Choose what the focused dashboard shows and tune the "
            "dashboard colors.",
        ),
        "fields": [
            {
                "id": "things_show_due",
                "type": "toggle",
                "label": tr("things_show_due", "Due today"),
                "bind": path("sidebar_hero"),
                "default": True,
            },
            {
                "id": "things_show_ready_to_go",
                "type": "toggle",
                "label": tr("ready_to_go", "Ready to go"),
                "bind": {"kind": "col", "key": "modern_menu_ready_enabled"},
                "default": True,
            },
            {
                "id": "things_show_tasks",
                "type": "toggle",
                "label": tr("things_show_tasks", "Tasks"),
                "bind": path("sidebar_tasks"),
                "default": True,
            },
            {
                "id": "things_show_active_cards",
                "type": "toggle",
                "label": tr("things_show_active_cards", "Active Cards"),
                "bind": path("sidebar_donut"),
                "default": True,
            },
            {
                "id": "things_show_progress",
                "type": "toggle",
                "label": tr("things_show_progress", "Recent progress"),
                "bind": path("sidebar_progress"),
                "default": True,
            },
            {
                "id": "things_show_review_chart",
                "type": "toggle",
                "label": tr(
                    "things_show_review_chart", "Cards reviewed chart"
                ),
                "bind": path("show_review_chart"),
                "default": True,
            },
            {
                "id": "things_show_heatmap",
                "type": "toggle",
                "label": tr(
                    "things_show_heatmap", "Review activity heatmap"
                ),
                "bind": path("show_heatmap"),
                "default": True,
            },
            {
                "id": "things_show_advanced_stats",
                "type": "toggle",
                "label": tr(
                    "things_show_advanced_stats", "Advanced statistics"
                ),
                "desc": tr(
                    "things_show_advanced_stats_desc",
                    "Show the expanded retention, consistency, efficiency, "
                    "session, topic, and timing dashboard on the main menu.",
                ),
                "bind": path("advanced_stats"),
                "default": False,
            },
            _color_pair_field(
                "things_main_background",
                tr("main_background", "Main background"),
                "things_main_background_light",
                "things_main_background_dark",
                None,
                theme_mode_field="things_main_background_theme_mode",
                fallback_light="theme_bg_light",
                fallback_dark="theme_bg_dark",
            ),
            _hidden_config_field(
                "things_main_background_light",
                ["things_theme", "background_light"],
                "",
            ),
            _hidden_config_field(
                "things_main_background_dark",
                ["things_theme", "background_dark"],
                "",
            ),
            _hidden_config_field(
                "things_main_background_theme_mode",
                ["things_theme", "background_theme_mode"],
                "separate",
            ),
            _color_pair_field(
                "things_sidebar_background",
                tr("sidebar_background", "Sidebar background"),
                "things_sidebar_background_light",
                "things_sidebar_background_dark",
                None,
                theme_mode_field="things_sidebar_background_theme_mode",
                inherit_main_background=True,
            ),
            _hidden_config_field(
                "things_sidebar_background_light",
                ["things_theme", "sidebar_background_light"],
                "",
            ),
            _hidden_config_field(
                "things_sidebar_background_dark",
                ["things_theme", "sidebar_background_dark"],
                "",
            ),
            _hidden_config_field(
                "things_sidebar_background_theme_mode",
                ["things_theme", "sidebar_background_theme_mode"],
                "separate",
            ),
            _image_field(
                "things_background_image",
                "main_bg",
                tr("select_bg_image", "Background Image"),
                empty_label=tr("none_default", "Default"),
                bind=path("background_image"),
            ),
            {
                "id": "things_sidebar_opacity",
                "type": "slider",
                "label": tr("things_sidebar_opacity", "Sidebar opacity"),
                "bind": path("surface_effects", "sidebar", "opacity"),
                "default": 100,
                "min": 0,
                "max": 100,
                "suffix": "%",
            },
            {
                "id": "things_sidebar_blur",
                "type": "slider",
                "label": tr("things_sidebar_blur", "Sidebar blur"),
                "bind": path("surface_effects", "sidebar", "blur"),
                "default": 0,
                "min": 0,
                "max": 100,
                "suffix": "%",
            },
            {
                "id": "things_deck_opacity",
                "type": "slider",
                "label": tr("things_deck_opacity", "Deck opacity"),
                "bind": path("surface_effects", "decks", "opacity"),
                "default": 100,
                "min": 0,
                "max": 100,
                "suffix": "%",
            },
            {
                "id": "things_deck_blur",
                "type": "slider",
                "label": tr("things_deck_blur", "Deck blur"),
                "bind": path("surface_effects", "decks", "blur"),
                "default": 0,
                "min": 0,
                "max": 100,
                "suffix": "%",
            },
            {
                "id": "things_widgets_opacity",
                "type": "slider",
                "label": tr("things_widgets_opacity", "Widgets opacity"),
                "bind": path("surface_effects", "widgets", "opacity"),
                "default": 100,
                "min": 0,
                "max": 100,
                "suffix": "%",
            },
            {
                "id": "things_widgets_blur",
                "type": "slider",
                "label": tr("things_widgets_blur", "Widgets blur"),
                "bind": path("surface_effects", "widgets", "blur"),
                "default": 0,
                "min": 0,
                "max": 100,
                "suffix": "%",
            },
            {
                "id": "things_heatmap_color",
                "type": "color_pair",
                "label": tr("things_heatmap_color", "Heatmap"),
                "bind": path("heatmap_color"),
                "default": config.DEFAULT_ACCENT_COLOR,
            },
            {
                "id": "things_weekly_reviews_color",
                "type": "color_pair",
                "label": tr(
                    "things_weekly_reviews_color", "Weekly Reviews"
                ),
                "bind": path("weekly_reviews_color"),
                "default": config.DEFAULT_ACCENT_COLOR,
            },
            {
                "id": "things_progress_color",
                "type": "color_pair",
                "label": tr("things_progress_color", "Progress bar"),
                "bind": path("progress_color"),
                "default": config.DEFAULT_ACCENT_COLOR,
            },
            {
                "id": "things_active_new_color",
                "type": "color_pair",
                "label": tr("new", "New"),
                "bind": path("active_cards_colors", "new"),
                "default": "#55a8ee",
            },
            {
                "id": "things_active_learning_color",
                "type": "color_pair",
                "label": tr("learning", "Learning"),
                "bind": path("active_cards_colors", "learning"),
                "default": "#ffd33d",
            },
            {
                "id": "things_active_relearning_color",
                "type": "color_pair",
                "label": tr("relearning", "Relearning"),
                "bind": path("active_cards_colors", "relearning"),
                "default": "#eb3f70",
            },
            {
                "id": "things_active_young_color",
                "type": "color_pair",
                "label": tr("young", "Young"),
                "bind": path("active_cards_colors", "young"),
                "default": "#6fc66f",
            },
            {
                "id": "things_active_mature_color",
                "type": "color_pair",
                "label": tr("mature", "Mature"),
                "bind": path("active_cards_colors", "mature"),
                "default": "#78b8b4",
            },
        ],
    }


def _things_sections_by_page():
    """Split Kome controls between focused Main Menu and Sidebar tabs.

    The field definitions remain centralized in `_kome_theme_section()` so
    bindings and defaults have one source of truth. This function only assigns
    each control to the surface it actually changes.
    """
    source = _kome_theme_section()
    fields = {field["id"]: field for field in source["fields"]}
    show_when = source["show_when"]

    def section(section_id, title, icon, field_ids, *, preview=False, desc=""):
        result = {
            "id": section_id,
            "title": title,
            "icon": icon,
            "show_when": show_when,
            "fields": [fields[field_id] for field_id in field_ids],
        }
        if preview:
            result["layout"] = "kome_theme"
        if desc:
            result["description"] = desc
        return result

    main_menu = [
        section(
            "kome_dashboard",
            tr("dashboard", "Dashboard"),
            "main_menu.svg",
            (
                "things_show_review_chart",
                "things_show_heatmap",
                "things_show_advanced_stats",
            ),
            preview=True,
            desc=tr(
                "things3_customization_desc",
                "Choose what the focused dashboard shows.",
            ),
        ),
        section(
            "kome_main_appearance",
            tr("appearance", "Appearance"),
            "themes.svg",
            (
                "things_main_background",
                "things_main_background_light",
                "things_main_background_dark",
                "things_main_background_theme_mode",
                "things_background_image",
                "things_deck_opacity",
                "things_deck_blur",
                "things_widgets_opacity",
                "things_widgets_blur",
            ),
            preview=True,
        ),
        section(
            "kome_charts",
            tr("charts", "Charts"),
            "stats.svg",
            (
                "things_heatmap_color",
                "things_weekly_reviews_color",
            ),
            preview=True,
        ),
    ]
    sidebar = [
        section(
            "kome_sidebar_content",
            tr("content", "Content"),
            "sidebar.svg",
            (
                "things_show_due",
                "things_show_tasks",
                "things_show_active_cards",
                "things_show_progress",
            ),
            preview=True,
        ),
        section(
            "kome_sidebar_appearance",
            tr("appearance", "Appearance"),
            "themes.svg",
            (
                "things_sidebar_background",
                "things_sidebar_background_light",
                "things_sidebar_background_dark",
                "things_sidebar_background_theme_mode",
                "things_sidebar_opacity",
                "things_sidebar_blur",
            ),
            preview=True,
        ),
        section(
            "kome_sidebar_colors",
            tr("colors", "Colors"),
            "stats.svg",
            (
                "things_progress_color",
                "things_active_new_color",
                "things_active_learning_color",
                "things_active_relearning_color",
                "things_active_young_color",
                "things_active_mature_color",
            ),
            preview=True,
        ),
    ]
    return main_menu, sidebar


def _legacy_page(page_id, legacy_name, title, icon, group):
    """A page still served by the classic PyQt dialog."""
    return {
        "id": page_id,
        "legacy_name": legacy_name,
        "title": title,
        "icon": icon,
        "group": group,
        "legacy_page": legacy_name,
        "sections": [],
    }


# ── Study Tools ───────────────────────────────────────────────────────────────
#
# These pages deliberately bind to the same collection/config locations as the
# former Qt pages.  The WebUI is therefore the sole editable surface; no
# conversion or duplicated preference document is involved.

def _col_path(key, *path):
    return {"kind": "col_path", "key": key, "path": list(path)}


def _tool_action(field_id, label, button_label, action, desc="", button_icon=""):
    field = {
        "id": field_id,
        "type": "action",
        "label": label,
        "desc": desc,
        "button_label": button_label,
        "action": action,
    }
    if button_icon:
        field["button_icon"] = button_icon
    return field


def _tool_visibility_section(tool_id, title, header_field=None):
    visible_id = tool_id + "_visible"
    fields = [{
        "id": visible_id, "type": "toggle",
        "label": tr("study_tool_show", "Show {tool}").format(tool=title),
        "desc": tr("study_tool_visibility_desc"),
        "bind": {"kind": "config", "path": ["study_tools_visibility", tool_id]},
        "default": True,
    }]
    if header_field:
        fields.append({
            "id": header_field,
            "type": "toggle",
            "label": tr("pomodoro_show_in_header", "Show in Reviewer header"),
            "desc": tr("study_tool_header_visibility_desc"),
            "bind": ({"kind": "config", "path": ["hashi_notes", "show_in_reviewer_header"]}
                     if tool_id == "hashi_notes" else
                     {"kind": "config", "key": "onigiri_pomodoro_show_in_reviewer_header"}),
            "default": True,
            "show_when": {"field": visible_id, "values": [True]},
        })
    if tool_id == "pomodoro":
        fields.append({
            "id": "pomodoro_hidden_note", "type": "note",
            "label": tr("study_tool_timer_hidden"),
            "show_when": {"field": visible_id, "values": [False]},
        })
    return {
        "id": tool_id + "_visibility",
        "title": tr("study_tool_visibility", "Visibility"),
        "fields": fields,
    }


def _prep_station_page():
    col = lambda key, _default: {"kind": "col", "key": key}
    path = lambda *parts: {"kind": "config", "path": ["prep_widget_style", *parts]}

    def color(key, label, light, dark):
        field_id = "prep_widget_color_" + key
        return [
            _color_pair_field(
                field_id,
                label,
                field_id + "_light",
                field_id + "_dark",
                "prep_widget_dynamic",
            ),
            {
                "id": field_id + "_light",
                "type": "hidden",
                "label": "",
                "bind": path("colors", "light", key),
                "default": light,
            },
            {
                "id": field_id + "_dark",
                "type": "hidden",
                "label": "",
                "bind": path("colors", "dark", key),
                "default": dark,
            },
        ]

    widget_fields = [
        {
            "id": "prep_widget_font_scale", "type": "number",
            "label": tr("prep_widget_font_label", "Font Size"),
            "head": True,
            "head_label": tr("prep_widget_font_label", "Font Size"),
            # Keep the persisted percentage for existing users, but expose the
            # main 17px plan title as an editable absolute size in the UI.
            "scale": 100 / 17,
            "bind": col("onigiri_prep_station_widget_font_scale", 100), "default": 100,
            "min": 10, "max": 27, "step": 1, "suffix": "px",
        },
        {
            "id": "prep_widget_sync", "type": "toggle",
            "head": True,
            "head_label": tr("sync_with_widgets", "Sync with Widgets"),
            "label": tr("sync_with_widgets", "Sync with Widgets"),
            "bind": path("sync_box_effect"), "default": True,
        },
        {
            "id": "prep_widget_dynamic", "type": "toggle",
            "label": tr("dynamic_mode", "Dynamic mode"),
            "bind": path("dynamic"), "default": True,
        },
        {
            "id": "prep_widget_blur", "type": "slider",
            "label": tr("blur", "Blur"), "bind": path("blur"),
            "default": 0, "min": 0, "max": 100, "suffix": "%",
        },
        {
            "id": "prep_widget_opacity", "type": "slider",
            "label": tr("opacity", "Opacity"), "bind": path("opacity"),
            "default": 100, "min": 0, "max": 100, "suffix": "%",
        },
        {
            "id": "prep_widget_radius", "type": "slider",
            "label": tr("border_radius", "Border Radius"), "bind": path("radius"),
            "default": 20, "min": 0, "max": 60, "suffix": "px",
        },
        {
            "id": "prep_widget_stroke", "type": "slider",
            "label": tr("border_width", "Border Width"), "bind": path("stroke"),
            "default": 1, "min": 0, "max": 10, "suffix": "px",
        },
    ]
    widget_fields += color(
        "box_bg", tr("box_background", "Box Background"), "#ffffff", "#2c2c2c"
    )
    widget_fields += color(
        "box_border", tr("border_color", "Border Color"), "#e0e0e0", "#424242"
    )

    return {
        "id": "prepstation",
        "legacy_name": "Prep Station",
        "title": tr("prep_station_title", "Prep Station"),
        "icon": "stats.svg",
        "group": "tools",
        "description": tr("prep_station_intro", "Plan your exam preparation and tune the Prep Station widget."),
        "post_save": ["study_tool_visibility"],
        "sections": [
            _tool_visibility_section("prep_station", tr("prep_station_title", "Prep Station")),
            {
                "id": "prep_pace", "title": tr("prep_pace_section_title", "Pace & Statistics"),
                "fields": [
                    {
                        "id": "prep_include_suspended", "type": "toggle",
                        "label": tr("prep_suspended_label", "Count suspended cards"),
                        "desc": tr("prep_suspended_setting_desc", "When on, suspended cards count toward each plan's pace calculation and statistics."),
                        "bind": col("onigiri_prep_station_include_suspended", False), "default": False,
                    },
                    {
                        "id": "prep_week_start", "type": "choice",
                        "label": tr("week_start_label", "Week Starts On"),
                        "desc": tr("prep_week_start_desc", "Sets the first day shown in Prep Station's weekly charts."),
                        "bind": col("onigiri_prep_station_week_start", "monday"), "default": "monday",
                        "options": [
                            {"value": "monday", "label": tr("week_start_monday", "Monday")},
                            {"value": "sunday", "label": tr("week_start_sunday", "Sunday")},
                        ],
                    },
                ],
            },
            _designer_preview_section(
                "prep_widget",
                "prep_widget",
                title=tr("prep_station_title", "Prep Station"),
                icon="square.svg",
                preview_dynamic_field="prep_widget_dynamic",
                sync_toggle_id="prep_widget_sync",
                sync_hidden_fields=[
                    "prep_widget_dynamic",
                    "prep_widget_blur", "prep_widget_opacity",
                    "prep_widget_radius", "prep_widget_stroke",
                    "prep_widget_color_box_bg", "prep_widget_color_box_border",
                ],
                show_when={
                    "field": "onigiri_ui_theme",
                    "values": ["classic"],
                },
                fields=widget_fields,
            ),
        ],
    }


def _hashi_note_options():
    options = [{"value": "", "label": tr("hashi_widget_newest_note", "Most recent note")}]
    try:
        from ..study_tools import hashi_notes
        for note in hashi_notes.load_notes():
            note_id = str(note.get("id") or "")
            if note_id:
                options.append({"value": note_id, "label": str(note.get("title") or tr("hashi_untitled", "Untitled"))})
    except Exception:
        pass
    return options


def _hashi_notes_page():
    path = lambda *parts: {"kind": "config", "path": ["hashi_widget_style", *parts]}
    def color(key, label, light, dark):
        return [
            _color_pair_field("hashi_widget_color_" + key, label, "hashi_widget_color_" + key + "_light", "hashi_widget_color_" + key + "_dark", "hashi_widget_dynamic"),
            {"id": "hashi_widget_color_" + key + "_light", "type": "hidden", "label": "", "bind": path("colors", "light", key), "default": light},
            {"id": "hashi_widget_color_" + key + "_dark", "type": "hidden", "label": "", "bind": path("colors", "dark", key), "default": dark},
        ]
    widget_fields = [
        {
            "id": "hashi_note_font_size",
            "type": "number",
            "label": tr("font_size", "Font Size"),
            "desc": tr(
                "hashi_note_font_size_desc",
                "Text size in Hashi Notes and its dashboard preview.",
            ),
            "bind": {
                "kind": "config",
                "path": ["hashi_notes", "font_size"],
            },
            "default": 14,
            "min": 12,
            "max": 24,
            "step": 1,
            "suffix": "px",
        },
        {"id": "hashi_widget_mode", "type": "choice", "head": True, "head_label": tr("hashi_widget_mode", "Layout"), "label": tr("hashi_widget_mode", "Layout"), "bind": path("mode"), "default": "gallery", "options": [{"value": "gallery", "label": tr("hashi_widget_mode_gallery", "Gallery")}, {"value": "single", "label": tr("hashi_widget_mode_single", "Single note")}]},
        {
            "id": "hashi_widget_note_id",
            "type": "select",
            "label": tr("hashi_widget_pinned_note", "Pinned note"),
            "control_style": "modern",
            "bind": path("note_id"),
            "default": "",
            "options": _hashi_note_options(),
            "show_when": {
                "field": "hashi_widget_mode",
                "values": ["single"],
            },
        },
        {"id": "hashi_widget_direct_edit", "type": "toggle", "label": tr("hashi_widget_direct_edit", "Edit in widget"), "bind": path("direct_edit"), "default": False, "show_when": {"field": "hashi_widget_mode", "values": ["single"]}},
        {"id": "hashi_widget_single_surface", "type": "toggle", "label": tr("hashi_widget_single_surface", "Match widget appearance"), "bind": path("single_use_widget_surface"), "default": False, "show_when": {"field": "hashi_widget_mode", "values": ["single"]}},
        {"id": "hashi_widget_limit", "type": "slider", "label": tr("hashi_widget_limit", "Notes shown"), "bind": path("limit"), "default": 4, "min": 1, "max": 4, "suffix": "", "show_when": {"field": "hashi_widget_mode", "values": ["gallery"]}},
        {"id": "hashi_widget_sync", "type": "toggle", "label": tr("sync_with_widgets", "Sync with Widgets"), "bind": path("sync_box_effect"), "default": True},
        {"id": "hashi_widget_dynamic", "type": "toggle", "label": tr("dynamic_mode", "Dynamic mode"), "bind": path("dynamic"), "default": True},
        {"id": "hashi_widget_show_icon", "type": "toggle", "label": tr("hashi_widget_show_icon", "Show note icons"), "bind": path("show_icon"), "default": True},
        {"id": "hashi_widget_show_excerpt", "type": "toggle", "label": tr("hashi_widget_show_excerpt", "Show excerpt"), "bind": path("show_excerpt"), "default": True},
        {"id": "hashi_widget_show_date", "type": "toggle", "label": tr("hashi_widget_show_date", "Show date"), "bind": path("show_date"), "default": True},
        {"id": "hashi_widget_blur", "type": "slider", "label": tr("blur", "Blur"), "bind": path("blur"), "default": 0, "min": 0, "max": 100, "suffix": "%"},
        {"id": "hashi_widget_opacity", "type": "slider", "label": tr("opacity", "Opacity"), "bind": path("opacity"), "default": 100, "min": 0, "max": 100, "suffix": "%"},
        {"id": "hashi_widget_radius", "type": "slider", "label": tr("border_radius", "Border Radius"), "bind": path("radius"), "default": 20, "min": 0, "max": 60, "suffix": "px"},
        {"id": "hashi_widget_stroke", "type": "slider", "label": tr("border_width", "Border Width"), "bind": path("stroke"), "default": 1, "min": 0, "max": 10, "suffix": "px"},
    ]
    widget_fields += color("box_bg", tr("box_background", "Box Background"), "#ffffff", "#2c2c2c")
    widget_fields += color("box_border", tr("border_color", "Border Color"), "#e0e0e0", "#424242")
    widget_fields += color("card_bg", tr("hashi_widget_card_color", "Note Card Color"), "#f5f5f5", "#363636")
    widget_fields += color("accent", tr("hashi_widget_accent_color", "Accent"), config.DEFAULT_ACCENT_COLOR, "#4da3e8")
    widget_fields += color("title", tr("hashi_widget_title_color", "Title Color"), "#212121", "#f0f0f0")
    widget_fields += color("excerpt", tr("hashi_widget_excerpt_color", "Excerpt Color"), "#757575", "#9c9c9c")
    return {
        "id": "hashinotes", "legacy_name": "Hashi Notes", "title": tr("hashi_notes_title", "Hashi Notes"), "icon": "hashi_notes.svg", "group": "tools",
        "description": tr("hashi_settings_intro", "Hashi Notes are quick, temporary study notes."),
        "post_save": ["study_tool_visibility"],
        "sections": [
            _tool_visibility_section("hashi_notes", tr("hashi_notes_title", "Hashi Notes"), "hashi_show_header"),
            _designer_preview_section(
                "hashi_widget",
                "hashi_widget",
                title=tr("hashi_widget_section", "Dashboard Widget"),
                icon="square.svg",
                preview_dynamic_field="hashi_widget_dynamic",
                sync_toggle_id="hashi_widget_sync",
                sync_hidden_fields=[
                    "hashi_widget_blur", "hashi_widget_opacity",
                    "hashi_widget_radius", "hashi_widget_stroke",
                    "hashi_widget_color_box_bg", "hashi_widget_color_box_border",
                ],
                full_width_color_grid=True,
                show_when={
                    "field": "onigiri_ui_theme",
                    "values": ["classic"],
                },
                fields=widget_fields,
            ),
        ],
    }


def _pomodoro_page():
    path = lambda *parts: _col_path("onigiri_pomodoro_settings", *parts)

    def tone_options(event):
        """Matching numbers indicate a pair, not a linked selection."""
        options = []
        for number, (family, label, start_key, end_key) in enumerate(TONE_PAIRS, 1):
            options.append({
                "value": start_key if event == "start" else end_key,
                "label": f"{number}. {tr('pomodoro_tone_pair_' + family, label)}",
            })
        if event == "end":
            options.append({"value": "custom", "label": tr("custom", "Custom")})
        options.append({"value": "none", "label": tr("none", "None")})
        return options

    def color(key, label, light, dark, *, fallback=None, fallback_fields=None):
        pair = _color_pair_field(
            "pomodoro_color_" + key,
            label,
            "pomodoro_color_" + key + "_light",
            "pomodoro_color_" + key + "_dark",
            "pomodoro_dynamic",
            # Unlike background assets, Pomodoro's Dynamic Mode explicitly
            # means independently editable light and dark appearance roles.
            # Empty inherited values used to make the pair look "linked",
            # hiding the two slots even while Dynamic Mode was on.
            always_split=True,
        )
        # Empty remains "inherit" in storage. The picker still shows the
        # effective colour, so an inherited role never looks broken or blank.
        if fallback:
            pair["static_fallback"] = {"light": fallback[0], "dark": fallback[1]}
        if fallback_fields:
            pair["fallback_light"], pair["fallback_dark"] = fallback_fields
        return [
            pair,
            {"id": "pomodoro_color_" + key + "_light", "type": "hidden", "label": "", "bind": path("colors", "light", key), "default": light},
            {"id": "pomodoro_color_" + key + "_dark", "type": "hidden", "label": "", "bind": path("colors", "dark", key), "default": dark},
        ]
    appearance = [
        {
            "id": "pomodoro_style",
            "type": "choice",
            "head": True,
            "head_label": tr("style", "Style"),
            "label": tr("style", "Style"),
            "bind": path("style"),
            "default": "minimal",
            "options": [
                {"value": "minimal", "label": tr("minimal", "Minimal"), "sub": tr("pomodoro_style_minimal_sub", "Time and controls")},
                {"value": "dashboard", "label": tr("pomodoro_style_dashboard", "Dashboard"), "sub": tr("pomodoro_style_dashboard_sub", "Progress and session context")},
            ],
        },
        {"id": "pomodoro_icon", "type": "icon", "label": tr("pomodoro_icon", "Timer Icon"), "bind": path("icon"), "default": "system:pomodoro.svg"},
        {
            "id": "pomodoro_font",
            "type": "font",
            "advanced": True,
            "label": tr("pomodoro_font", "Timer Font"),
            "bind": path("font_key"),
            "default": "system",
            "options": _font_options(),
        },
        {"id": "pomodoro_dynamic", "type": "toggle", "label": tr("pomodoro_dynamic_mode", "Dynamic Mode"), "bind": path("dynamic_mode"), "default": True},
        {"id": "pomodoro_opacity", "type": "slider", "label": tr("pomodoro_opacity", "Opacity"), "bind": path("shell_opacity"), "default": 100, "min": 0, "max": 100, "suffix": "%"},
        {"id": "pomodoro_blur", "type": "slider", "label": tr("pomodoro_blur", "Blur"), "bind": path("shell_blur"), "default": 0, "min": 0, "max": 100, "suffix": "%"},
    ]
    appearance += color(
        "shell", tr("pomodoro_color_shell", "Background"), "", "",
        # Must stay in lockstep with theme_palette.chrome_palette(), which is
        # also the source of the native Pomodoro chrome.
        fallback=("#f7f7f6", "#202020"),
    )
    appearance += color(
        "accent", tr("pomodoro_color_accent", "Accent"), "", "",
        fallback_fields=("theme_accent_light", "theme_accent_dark"),
    )
    appearance += color(
        "digits", tr("pomodoro_color_digits", "Timer Numbers"), "", "",
        fallback=("#202124", "#f1f2f4"),
    )
    appearance += color(
        "icon", tr("pomodoro_color_icon", "Icon & Text"), "", "",
        fallback=("#63666c", "#b0b3ba"),
    )

    choose_sound = _tool_action(
        "pomodoro_choose_sound_action",
        tr("pomodoro_custom_sound", "Custom end tone"),
        tr("pomodoro_choose_sound", "Choose Sound File…"),
        "pomodoro_choose_sound",
    )
    choose_sound["show_when"] = {
        "field": "pomodoro_end_sound",
        "values": ["custom"],
    }

    return {
        "id": "pomodoro", "legacy_name": "Pomodoro", "title": tr("pomodoro_title", "Pomodoro"), "icon": "pomodoro.svg", "group": "tools",
        "description": tr("pomodoro_page_intro", "A minimal focus timer. Open the floating island with Shift+P, the Reviewer header button, or the Study Tools menu."),
        "post_save": ["study_tool_visibility", "pomodoro"],
        "sections": [
            _tool_visibility_section("pomodoro", tr("pomodoro_title", "Pomodoro"), "pomodoro_show_header"),
            {
                "id": "pomodoro_setup",
                "title": tr("pomodoro_quick_setup", "Quick Setup"),
                "description": tr(
                    "pomodoro_quick_setup_desc",
                    "Choose a routine, then fine-tune it with one tap.",
                ),
                "layout": "pomodoro_setup",
                "presets": [
                    {
                        "mode": "time",
                        "label": tr("pomodoro_preset_classic", "Classic"),
                        "sub": "25 / 5",
                        "values": {
                            "pomodoro_focus": 25,
                            "pomodoro_short_break": 5,
                            "pomodoro_long_break": 15,
                            "pomodoro_cycle": 4,
                        },
                    },
                    {
                        "mode": "time",
                        "label": tr("pomodoro_preset_sprint", "Quick Sprint"),
                        "sub": "15 / 5",
                        "values": {
                            "pomodoro_focus": 15,
                            "pomodoro_short_break": 5,
                            "pomodoro_long_break": 10,
                            "pomodoro_cycle": 4,
                        },
                    },
                    {
                        "mode": "time",
                        "label": tr("pomodoro_preset_deep", "Deep Focus"),
                        "sub": "50 / 10",
                        "values": {
                            "pomodoro_focus": 50,
                            "pomodoro_short_break": 10,
                            "pomodoro_long_break": 20,
                            "pomodoro_cycle": 3,
                        },
                    },
                    {
                        "mode": "cards",
                        "label": tr("pomodoro_preset_light", "Light"),
                        "sub": "10 / 5m",
                        "values": {
                            "pomodoro_focus_cards": 10,
                            "pomodoro_short_break": 5,
                            "pomodoro_long_break": 10,
                            "pomodoro_cycle": 4,
                        },
                    },
                    {
                        "mode": "cards",
                        "label": tr("pomodoro_preset_steady", "Steady"),
                        "sub": "20 / 5m",
                        "values": {
                            "pomodoro_focus_cards": 20,
                            "pomodoro_short_break": 5,
                            "pomodoro_long_break": 15,
                            "pomodoro_cycle": 4,
                        },
                    },
                    {
                        "mode": "cards",
                        "label": tr("pomodoro_preset_deep", "Deep Focus"),
                        "sub": "40 / 10m",
                        "values": {
                            "pomodoro_focus_cards": 40,
                            "pomodoro_short_break": 10,
                            "pomodoro_long_break": 20,
                            "pomodoro_cycle": 3,
                        },
                    },
                ],
                "groups": [
                    {"mode": "time", "field": "pomodoro_focus", "label": tr("pomodoro_focus", "Focus"), "unit": tr("pomodoro_unit_min", "min"), "options": [15, 25, 45, 50, 60]},
                    {"mode": "cards", "field": "pomodoro_focus_cards", "label": tr("pomodoro_focus", "Focus"), "unit": tr("pomodoro_unit_cards", "cards"), "options": [10, 15, 20, 30, 50]},
                    {"field": "pomodoro_short_break", "label": tr("pomodoro_short_break", "Short Break"), "unit": tr("pomodoro_unit_min", "min"), "options": [5, 10, 15, 20]},
                    {"field": "pomodoro_long_break", "label": tr("pomodoro_long_break", "Long Break"), "unit": tr("pomodoro_unit_min", "min"), "options": [10, 15, 20, 30]},
                    {"field": "pomodoro_cycle", "label": tr("pomodoro_sessions", "Sessions"), "unit": "", "options": [2, 3, 4, 5, 6, 8]},
                ],
                "fields": [
                    {
                        "id": "pomodoro_mode",
                        "type": "choice",
                        "label": tr("pomodoro_focus_mode", "Focus Mode"),
                        "bind": path("focus_mode"),
                        "default": "time",
                        "options": [
                            {"value": "time", "label": tr("pomodoro_mode_time", "Minutes")},
                            {"value": "cards", "label": tr("pomodoro_mode_cards", "Cards")},
                        ],
                    },
                    {"id": "pomodoro_focus", "type": "number", "label": tr("pomodoro_focus", "Focus"), "bind": path("focus_minutes"), "default": 25, "min": 1, "max": 180, "suffix": tr("pomodoro_unit_min", "min")},
                    {"id": "pomodoro_focus_cards", "type": "number", "label": tr("pomodoro_focus", "Focus"), "bind": path("focus_cards"), "default": 20, "min": 1, "max": 500, "suffix": tr("pomodoro_unit_cards", "cards")},
                    {"id": "pomodoro_short_break", "type": "number", "label": tr("pomodoro_short_break", "Short Break"), "bind": path("short_break_minutes"), "default": 5, "min": 1, "max": 60, "suffix": tr("pomodoro_unit_min", "min")},
                    {"id": "pomodoro_long_break", "type": "number", "label": tr("pomodoro_long_break", "Long Break"), "bind": path("long_break_minutes"), "default": 15, "min": 1, "max": 90, "suffix": tr("pomodoro_unit_min", "min")},
                    {"id": "pomodoro_cycle", "type": "number", "label": tr("pomodoro_sessions_until_long", "Sessions until Long Break"), "bind": path("sessions_until_long_break"), "default": 4, "min": 1, "max": 12, "suffix": tr("pomodoro_unit_sessions", "sessions")},
                ],
            },
            {"id": "pomodoro_options", "title": tr("pomodoro_options", "Options"), "description": "Choose how the timer fits into your study flow.", "fields": [
                {"id": "pomodoro_auto_start", "type": "toggle", "label": tr("pomodoro_auto_start", "Auto-start next timer"), "desc": tr("pomodoro_auto_start_desc"), "bind": path("auto_start_next_phase"), "default": True},
            ]},
            _designer_preview_section(
                "pomodoro_appearance",
                "pomodoro",
                title=tr("pomodoro_appearance", "Appearance"),
                icon="pomodoro.svg",
                preview_dynamic_field="pomodoro_dynamic",
                fields=appearance,
            ),
            {"id": "pomodoro_sound", "title": tr("pomodoro_sound", "Sound"), "description": tr("pomodoro_sound_pairs_desc", "Matching numbers share a sound family. Choose Start and End independently."), "fields": [
                {"id": "pomodoro_sound_enabled", "type": "toggle", "label": tr("pomodoro_sound_enabled", "Play Sound"), "bind": path("sound_enabled"), "default": True},
                {
                    "id": "pomodoro_start_sound", "type": "select",
                    "label": tr("pomodoro_start_tone", "Start tone"),
                    "control_style": "modern", "bind": path("start_sound"),
                    "default": "soft_start", "options": tone_options("start"),
                },
                {
                    "id": "pomodoro_end_sound", "type": "select",
                    "label": tr("pomodoro_end_tone", "End tone"),
                    "control_style": "modern", "bind": path("end_sound"),
                    "default": "soft_bell", "options": tone_options("end"),
                },
                {"id": "pomodoro_sound_file", "type": "hidden", "label": "", "bind": path("sound_file"), "default": ""},
                choose_sound,
                _tool_action("pomodoro_test_start_sound_action", tr("pomodoro_start_tone", "Start tone"), tr("pomodoro_preview_tone", "Preview"), "pomodoro_test_start_sound", button_icon="play"),
                _tool_action("pomodoro_test_end_sound_action", tr("pomodoro_end_tone", "End tone"), tr("pomodoro_preview_tone", "Preview"), "pomodoro_test_end_sound", button_icon="play"),
            ]},
        ],
    }


def _mainmenu_background_section():
    """Main Background designer. Config keys match the legacy page exactly
    (settings/_page_backgrounds.py, settings/_page_mainmenu.py:2201-2241) with
    one deliberate simplification: the legacy "Color only" / "Slideshow"
    toggle pair (which only ever produced one of three `modern_menu_background_mode`
    values) becomes a single 3-way choice writing that same key directly.

    `modern_menu_bg_image_theme_mode` is the canonical dynamic-mode key (what
    every OTHER reader already prefers — see `_page_backgrounds.py:2050`'s
    fallback chain); `modern_menu_background_image_mode` is kept as a hidden
    mirror purely for old readers that only know that key, exactly as legacy's
    own save path writes both (`_page_mainmenu.py:2213-2214`)."""
    section = _designer_preview_section(
        "mainmenu_background",
        "background",
        title=tr("main_background_section", "Main Background"),
        icon="lucide-image.svg",
        dynamic_keys=[
            "modern_menu_bg_color_theme_mode",
            "modern_menu_bg_image_theme_mode",
            "modern_menu_background_image_mode",
        ],
        fields=[
            {
                "id": "modern_menu_background_mode",
                "type": "choice",
                # Sits in the card header as a segmented control, not as a row
                # below the stage — it is what the whole card is *about*.
                "head": True,
                "head_label": tr("style", "Style"),
                "label": tr("bg_mode", "Background Mode"),
                "bind": {"kind": "col", "key": "modern_menu_background_mode"},
                "default": "image_color",
                "options": [
                    {"value": "image_color", "label": tr("image", "Image")},
                    {"value": "color", "label": tr("color_only", "Color only")},
                    {"value": "slideshow", "label": tr("slideshow", "Slideshow")},
                ],
            },
            _color_pair_field(
                "modern_menu_bg_color",
                tr("color", "Color"),
                "modern_menu_bg_color_light",
                "modern_menu_bg_color_dark",
                None,
                show_when={"field": "modern_menu_background_mode", "values": ["color", "image_color"]},
            ),
            _hidden_field(
                "modern_menu_bg_color_light",
                config.DEFAULTS["colors"]["light"]["--bg"],
            ),
            _hidden_field(
                "modern_menu_bg_color_dark",
                config.DEFAULTS["colors"]["dark"]["--bg"],
            ),
            _hidden_field("modern_menu_bg_color_theme_mode", "separate"),
            _image_field(
                "modern_menu_background_image",
                "main_bg",
                tr("select_bg_image", "Background Image"),
                light_field="modern_menu_background_image_light",
                dark_field="modern_menu_background_image_dark",
                theme_mode_field="modern_menu_bg_image_theme_mode",
                empty_label=tr("none_default", "Default"),
                show_when={"field": "modern_menu_background_mode", "values": ["image_color"]},
            ),
            _hidden_field("modern_menu_background_image_light"),
            _hidden_field("modern_menu_background_image_dark"),
            _hidden_field("modern_menu_bg_image_theme_mode", "separate"),
            _hidden_field("modern_menu_background_image_mode", "separate"),
            _image_list_field(
                "modern_menu_slideshow_images",
                "main_bg",
                tr("slideshow_images", "Slideshow Images"),
                show_when={"field": "modern_menu_background_mode", "values": ["slideshow"]},
            ),
            {
                # Stored in seconds, edited as amount + unit (seconds/minutes/
                # hours) — the renderer derives the unit from the value, so the
                # stored key stays exactly what every reader expects.
                "id": "modern_menu_slideshow_interval",
                "type": "duration",
                "label": tr("slideshow_interval", "Slide Interval"),
                "bind": {"kind": "col", "key": "modern_menu_slideshow_interval"},
                "default": 5,
                "show_when": {"field": "modern_menu_background_mode", "values": ["slideshow"]},
            },
            {
                "id": "modern_menu_background_blur",
                "type": "slider",
                "label": tr("blur_intensity", "Blur Intensity"),
                "bind": {"kind": "col", "key": "modern_menu_background_blur"},
                "default": 0,
                "min": 0,
                "max": 100,
                "step": 1,
                "suffix": "%",
            },
            {
                "id": "modern_menu_background_opacity",
                "type": "slider",
                "label": tr("opacity", "Opacity"),
                "bind": {"kind": "col", "key": "modern_menu_background_opacity"},
                "default": 100,
                "min": 0,
                "max": 100,
                "step": 1,
                "suffix": "%",
            },
        ],
    )
    return section


def _overview_background_section():
    """Overview background; Match Main Menu inherits the complete source appearance."""
    section = _designer_preview_section(
        "overview_background",
        "overview_background",
        title=tr("overviewer_background_section", "Overviewer Background"),
        icon="lucide-paintbrush.svg",
        dynamic_keys=[
            "overview_bg_color_theme_mode",
            "overview_bg_image_theme_mode",
        ],
        fields=[
            {
                "id": "overview_background_mode",
                "type": "choice",
                "head": True,
                "head_label": tr("style", "Style"),
                "label": tr("bg_mode", "Background Mode"),
                "bind": {"kind": "config", "key": "onigiri_overview_bg_mode"},
                "default": "color",
                "options": [
                    {"value": "image_color", "label": tr("image", "Image")},
                    {"value": "color", "label": tr("color_only", "Color only")},
                    {"value": "main", "label": tr("match_main_menu", "Match Main Menu")},
                ],
            },
            _color_pair_field(
                "overview_bg_color",
                tr("color", "Color"),
                "overview_bg_color_light",
                "overview_bg_color_dark",
                None,
                show_when={"field": "overview_background_mode", "values": ["color", "image_color"]},
            ),
            _hidden_config_field("overview_bg_color_light", ["onigiri_overview_bg_light_color"], "#f2f2f2"),
            _hidden_config_field("overview_bg_color_dark", ["onigiri_overview_bg_dark_color"], "#2C2C2C"),
            _hidden_config_field("overview_bg_color_theme_mode", ["onigiri_overview_bg_color_theme_mode"], "separate"),
            _image_field(
                "overview_background_image",
                # Same on-disk folder as Main Background (GALLERY_ASSET_FOLDERS
                # groups both under "Main Menu & Overviewer") — one shared pool
                # of pictures, not a separate "overview_bg" folder.
                "main_bg",
                tr("select_bg_image", "Background Image"),
                light_field="overview_background_image_light",
                dark_field="overview_background_image_dark",
                theme_mode_field="overview_bg_image_theme_mode",
                empty_label=tr("none_default", "Default"),
                show_when={"field": "overview_background_mode", "values": ["image_color"]},
                bind={"kind": "config", "key": "onigiri_overview_bg_image"},
            ),
            _hidden_config_field("overview_background_image_light", ["onigiri_overview_bg_image_light"]),
            _hidden_config_field("overview_background_image_dark", ["onigiri_overview_bg_image_dark"]),
            _hidden_config_field("overview_bg_image_theme_mode", ["onigiri_overview_bg_image_theme_mode"], "separate"),
            _hidden_config_field("overview_background_image_mode", ["onigiri_overview_bg_image_mode"], "separate"),
            {
                "id": "overview_background_blur",
                "type": "slider",
                "label": tr("blur_intensity", "Blur Intensity"),
                "bind": {"kind": "config", "key": "onigiri_overview_bg_blur"},
                "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": {"not": {"field": "overview_background_mode", "values": ["main"]}},
            },
            {
                "id": "overview_background_opacity",
                "type": "slider",
                "label": tr("opacity", "Opacity"),
                "bind": {"kind": "config", "key": "onigiri_overview_bg_opacity"},
                "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": {"not": {"field": "overview_background_mode", "values": ["main"]}},
            },
            # Keep legacy keys loadable without exposing independent Match effects.
            _hidden_config_field("overview_background_main_blur", ["onigiri_overview_bg_main_blur"], 0),
            _hidden_config_field("overview_background_main_opacity", ["onigiri_overview_bg_main_opacity"], 100),
        ],
        hide_deck_when={"field": "overview_background_mode", "values": ["main"]},
    )
    # This page is shared verbatim by Simple and Advanced settings. Keep its
    # controls and layout available in both modes, including any detailed
    # controls added to this designer later.
    section["mode_parity"] = True
    return section


def _overview_style_section():
    """Overview Style designer (settings/_page_overviews.py:587-1525): the
    Overviewer/Congrats card's box, Study Now button and card-count colours,
    ported onto the shared designer_preview + sync-with-widgets shape (see
    _mainmenu_deck_stats_section). `dynamic` stays fixed True as in legacy —
    Overview Style always keeps separate light/dark colours, so unlike Stats
    Widgets/Deck Stats there is no user-facing Dynamic mode toggle here."""
    path = lambda *parts: {"kind": "config", "path": ["overview_style", *parts]}

    def color(key, label, default_light, default_dark, show_when=None, always_split=False):
        pair_extra = {"always_split": True} if always_split else {}
        return [
            _color_pair_field(
                f"ovstyle_color_{key}", label,
                f"ovstyle_color_{key}_light", f"ovstyle_color_{key}_dark", None,
                **pair_extra,
                **({"show_when": show_when} if show_when else {}),
            ),
            {"id": f"ovstyle_color_{key}_light", "type": "hidden", "label": "",
             "bind": path("colors", "light", key), "default": default_light},
            {"id": f"ovstyle_color_{key}_dark", "type": "hidden", "label": "",
             "bind": path("colors", "dark", key), "default": default_dark},
            # The shared Dynamic mode switch below writes each colour pair's
            # state independently.  Keep that presentation state separate
            # from the legacy light/dark colour values, which remain the only
            # values the overview renderer consumes.
            {"id": f"ovstyle_color_{key}_theme_mode", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"onigiri_web_ovstyle_color_{key}_theme_mode"},
             "default": "separate"},
        ]

    compact_only = {"any": [{"field": "overview_compact_actions", "values": [True]},
                            {"field": "ovstyle_design", "values": ["micro"]}]}
    action_fields = [{
        "id": "overview_compact_actions", "type": "toggle", "advanced": False,
        "label": tr("overview_compact_actions", "Compact action menu"),
        "show_when": {"field": "ovstyle_design", "values": ["pro", "mini"]},
        "bind": {"kind": "col", "key": "onigiri_overview_compact_actions"}, "default": False,
    }]
    for key, label, glyph in (
        ("study", tr("study_now", "Study Now"), "play"),
        ("options", tr("options", "Options"), "settings-2"),
        ("custom", tr("custom_study", "Custom Study"), "book-open"),
        ("description", tr("description", "Description"), "file-text"),
        ("reveal", tr("click_to_reveal", "Click to reveal"), "eye"),
        ("rebuild", tr("rebuild", "Rebuild"), "rotate-cw"),
        ("empty", tr("empty", "Empty"), "trash-2"),
    ):
        action_fields.extend([
            {"id": "overview_icon_" + key, "type": "icon", "label": label,
             "advanced": False, "show_when": compact_only,
             "bind": {"kind": "col", "key": "onigiri_overview_icon_" + key},
             "default": "system:lucide-overview-" + glyph + ".svg"},
            {"id": "overview_icon_color_" + key, "type": "color", "label": tr("color", "Color"),
             "advanced": False, "show_when": compact_only,
             "bind": {"kind": "col", "key": "onigiri_overview_icon_color_" + key}, "default": ""},
        ])

    fields = action_fields + [
        {
            "id": "ovstyle_design", "type": "choice", "label": tr("design", "Design"),
            # Rendered in the settings deck; the preview header is reserved
            # for its local Overview/Congrats selector and utility controls.
            "head": False,
            "bind": {"kind": "col", "key": "onigiri_overview_style"}, "default": "pro",
            "options": [
                {"value": "pro", "label": tr("overview_style_pro", "Pro")},
                {"value": "mini", "label": tr("overview_style_mini", "Mini")},
                {"value": "micro", "label": "Micro"},
            ],
        },
        {
            "id": "ovstyle_sync_box_effect", "type": "toggle",
            # Rendered below the preview alongside the other style controls.
            "head": False,
            "label": tr("sync_with_widgets", "Sync with widgets"),
            "bind": path("sync_box_effect"), "default": False,
        },
        {
            "id": "ovstyle_blur", "type": "slider", "label": tr("blur", "Blur"),
            "bind": path("blur"), "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "ovstyle_opacity", "type": "slider", "label": tr("opacity", "Opacity"),
            "bind": path("opacity"), "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "ovstyle_radius", "type": "slider", "label": tr("border_radius", "Border Radius"),
            "bind": path("radius"), "default": 20, "min": 0, "max": 60, "step": 1, "suffix": "px",
        },
        {
            "id": "ovstyle_stroke", "type": "slider", "label": tr("border_width", "Border Width"),
            "bind": path("stroke"), "default": 1, "min": 0, "max": 10, "step": 1, "suffix": "px",
        },
        {
            "id": "ovstyle_study_button_opacity", "type": "slider",
            "label": tr("study_button_opacity", "Study Button Opacity"),
            "bind": path("study_button_opacity"), "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "ovstyle_study_button_radius", "type": "slider",
            "label": tr("study_button_radius", "Study Button Radius"),
            "bind": path("study_button_radius"), "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "ovstyle_study_button_stroke", "type": "slider",
            "label": tr("study_button_stroke", "Study Button Stroke"),
            "bind": path("study_button_stroke"), "default": 0, "min": 0, "max": 10, "step": 1, "suffix": "px",
        },
        # As soon as the button has a visible stroke, expose its own colour
        # pair so both themes can be tuned independently.
        _color_pair_field(
            "ovstyle_color_study_button_stroke",
            tr("study_button_stroke_color", "Study Button Stroke Color"),
            "ovstyle_color_study_button_stroke_light",
            "ovstyle_color_study_button_stroke_dark",
            None,
            show_when={"field": "ovstyle_study_button_stroke", "greater_than": 0},
        ),
        {"id": "ovstyle_color_study_button_stroke_light", "type": "hidden", "label": "",
         "bind": path("colors", "light", "study_button_stroke"), "default": "#e0e0e0"},
        {"id": "ovstyle_color_study_button_stroke_dark", "type": "hidden", "label": "",
         "bind": path("colors", "dark", "study_button_stroke"), "default": "#565656"},
        {
            "id": "ovstyle_study_button_dashed", "type": "toggle",
            "advanced": True,
            "label": tr("dashed_stroke", "Dashed stroke"),
            "bind": path("study_button_dashed"), "default": False,
        },
        {
            "id": "ovstyle_study_button_animated", "type": "toggle",
            "advanced": True,
            "label": tr("animated_hover_effect", "Animated (hover effect)"),
            "bind": path("study_button_animated"), "default": True,
        },
        {
            "id": "show_congrats_due_later_notice", "type": "toggle",
            "advanced": True,
            "label": tr("show_congrats_due_later_notice", "Show next learning card notice on Congrats"),
            "desc": tr(
                "show_overview_due_later_notice_desc",
                "Show when the next learning card is ready, how many are due later today, and an expandable upcoming-card list.",
            ),
            "bind": {"kind": "config", "key": "showNextLearningCardNoticeOnCongrats"}, "default": True,
        },
        {
            "id": "show_overview_due_later_notice", "type": "toggle",
            "advanced": True,
            "label": tr("show_overview_due_later_notice", "Show next learning card notice on Overview"),
            "desc": tr(
                "show_overview_due_later_notice_desc",
                "Show when the next learning card is ready, how many are due later today, and an expandable upcoming-card list.",
            ),
            "bind": {"kind": "config", "key": "showNextLearningCardNoticeOnOverview"}, "default": True,
        },
        {
            "id": "overview_study_now_text", "type": "text",
            "advanced": True,
            "label": tr("custom_stats_title_study_now", "Custom Stats Title (Study Now)"),
            "bind": {"kind": "col", "key": "modern_menu_studyNowText"}, "default": "Study Now",
        },
        {
            "id": "overview_congrats_message", "type": "text",
            "advanced": True,
            "label": tr("congrats_message", "Congrats Message"),
            "multiline": True,
            "bind": {"kind": "config", "key": "congratsMessage"},
            "default": "Congratulations! You have finished this deck for now.",
        },
    ]
    fields += color("box_bg", tr("box_background", "Box Background"), "#f3f3f3", "#2c2c2c")
    fields += color("box_border", tr("border_color", "Border Color"), "#e0e0e0", "#565656")
    # Unlike the other colours, the Study Now button should always expose its
    # light and dark values.  Its defaults intentionally match, but hiding the
    # second swatch made it impossible to discover that each theme is editable.
    fields += color(
        "study_button", tr("study_button_color", "Study Button Color"),
        config.DEFAULT_ACCENT_COLOR, config.DEFAULT_ACCENT_COLOR, always_split=True,
    )
    fields += color(
        "options_button", tr("options_button_color", "Options Button Color"),
        "#f5f5f5", "#2a2a2a", always_split=True,
    )
    fields += color(
        "custom_study_button", tr("custom_study_button_color", "Custom Study Button Color"),
        "#f5f5f5", "#2a2a2a", always_split=True,
    )
    fields += color(
        "description_button", tr("description_button_color", "Description Button Color"),
        "#f5f5f5", "#2a2a2a", always_split=True,
    )
    fields += color("new_bubble", tr("new_count_label", "New Count"), "#1e8cff", config.DEFAULT_ACCENT_COLOR)
    fields += color("new_text", tr("new_count_fg_label", "New Count Text"), "#ffffff", "#f7fbff")
    fields += color("learn_bubble", tr("learn_count_label", "Learning Count"), "#ff5757", "#ff453a")
    fields += color("learn_text", tr("learn_count_fg_label", "Learning Count Text"), "#ffffff", "#fff5f5")
    fields += color("review_bubble", tr("review_count_label", "Review Count"), "#19c96b", "#12b765")
    fields += color("review_text", tr("review_count_fg_label", "Review Count Text"), "#ffffff", "#f4fff8")

    section = _designer_preview_section(
        "overview_style",
        "overview_style",
        title=tr("overview_style_section", "Overview Style"),
        icon="stats.svg",
        dynamic_keys=[
            "ovstyle_color_box_bg_theme_mode", "ovstyle_color_box_border_theme_mode",
            "ovstyle_color_study_button_theme_mode", "ovstyle_color_new_bubble_theme_mode",
            "ovstyle_color_new_text_theme_mode", "ovstyle_color_learn_bubble_theme_mode",
            "ovstyle_color_learn_text_theme_mode", "ovstyle_color_review_bubble_theme_mode",
            "ovstyle_color_review_text_theme_mode",
        ],
        head_to_deck=True,
        sync_toggle_id="ovstyle_sync_box_effect",
        sync_hidden_fields=[
            "ovstyle_blur", "ovstyle_opacity", "ovstyle_radius", "ovstyle_stroke",
            "ovstyle_color_box_bg", "ovstyle_color_box_border",
        ],
        subsections=[
            {
                "id": "overview_layout",
                "title": tr("overview_layout", "Overview Layout"),
                "fields": ["ovstyle_design", "ovstyle_sync_box_effect", "overview_compact_actions"],
            },
            {
                "id": "overview_action_icons",
                "title": tr("icons", "Icons"),
                "fields": [field["id"] for field in action_fields if field["id"] != "overview_compact_actions"],
            },
            {
                "id": "box_appearance",
                "title": tr("box_appearance", "Box Appearance"),
                "fields": ["ovstyle_blur", "ovstyle_opacity", "ovstyle_radius", "ovstyle_stroke"],
            },
            {
                "id": "study_button",
                "title": tr("study_button", "Study Button"),
                "fields": [
                    "ovstyle_study_button_opacity", "ovstyle_study_button_radius",
                    "ovstyle_study_button_stroke", "ovstyle_color_study_button_stroke",
                    "ovstyle_study_button_dashed", "ovstyle_study_button_animated",
                ],
            },
            {
                "id": "notifications",
                "title": tr("notifications", "Notifications"),
                "column": "right",
                "fields": ["show_congrats_due_later_notice", "show_overview_due_later_notice"],
            },
            {
                "id": "text",
                "title": tr("text", "Text"),
                "column": "right",
                "fields": ["overview_study_now_text", "overview_congrats_message"],
            },
            {
                "id": "colors",
                "title": tr("colors", "Colors"),
                "fields": [
                    "ovstyle_color_box_bg", "ovstyle_color_box_border",
                    "ovstyle_color_study_button", "ovstyle_color_options_button",
                    "ovstyle_color_custom_study_button", "ovstyle_color_description_button",
                    "ovstyle_color_new_bubble",
                    "ovstyle_color_new_text", "ovstyle_color_learn_bubble",
                    "ovstyle_color_learn_text", "ovstyle_color_review_bubble",
                    "ovstyle_color_review_text",
                ],
            },
        ],
        fields=fields,
    )
    # Keep the Overviewer palette scannable: select the element from a visual
    # catalogue, then edit only the light/dark colour pairs that affect it.
    # This is the same interaction used by Reviewer Colors and avoids making
    # the main designer deck several screens tall.
    section["color_menu_label"] = tr("overview_colors", "Overview Colors")
    section["color_groups"] = [
        {
            "id": "ovstyle_colors_box",
            "title": tr("overview_box", "Overview Box"),
            "preview_label": tr("overview", "Overview"),
            "preview_bg": "ovstyle_color_box_bg",
            "preview_border": "ovstyle_color_box_border",
            "show_when": {"field": "ovstyle_sync_box_effect", "values": [False]},
            "field_ids": ["ovstyle_color_box_bg", "ovstyle_color_box_border"],
        },
        {
            "id": "ovstyle_colors_study_button",
            "title": tr("study_button", "Study Button"),
            "preview_label": tr("study_now", "Study Now"),
            "preview_bg": "ovstyle_color_study_button",
            "field_ids": [
                "ovstyle_color_study_button",
                "ovstyle_color_study_button_stroke",
            ],
        },
        {
            "id": "ovstyle_colors_options_button",
            "title": tr("options_button", "Options Button"),
            "preview_label": tr("options", "Options"),
            "preview_bg": "ovstyle_color_options_button",
            "field_ids": ["ovstyle_color_options_button"],
        },
        {
            "id": "ovstyle_colors_custom_study_button",
            "title": tr("custom_study_button", "Custom Study Button"),
            "preview_label": tr("custom_study", "Custom Study"),
            "preview_bg": "ovstyle_color_custom_study_button",
            "field_ids": ["ovstyle_color_custom_study_button"],
        },
        {
            "id": "ovstyle_colors_description_button",
            "title": tr("description_button", "Description Button"),
            "preview_label": tr("description", "Description"),
            "preview_bg": "ovstyle_color_description_button",
            "field_ids": ["ovstyle_color_description_button"],
        },
        {
            "id": "ovstyle_colors_new_count",
            "title": tr("new_count_label", "New Cards Bubble"),
            "preview_label": tr("lstats_new", "New"),
            "preview_bg": "ovstyle_color_new_bubble",
            "preview_text": "ovstyle_color_new_text",
            "field_ids": ["ovstyle_color_new_bubble", "ovstyle_color_new_text"],
        },
        {
            "id": "ovstyle_colors_learning_count",
            "title": tr("learn_count_label", "Learning Cards Bubble"),
            "preview_label": tr("learning", "Learning"),
            "preview_bg": "ovstyle_color_learn_bubble",
            "preview_text": "ovstyle_color_learn_text",
            "field_ids": ["ovstyle_color_learn_bubble", "ovstyle_color_learn_text"],
        },
        {
            "id": "ovstyle_colors_review_count",
            "title": tr("review_count_label", "Review Cards Bubble"),
            "preview_label": tr("to_review", "To Review"),
            "preview_bg": "ovstyle_color_review_bubble",
            "preview_text": "ovstyle_color_review_text",
            "field_ids": ["ovstyle_color_review_bubble", "ovstyle_color_review_text"],
        },
    ]
    return _attach_compact_font_roles(
        section,
        ("overview_title", "overview_text", "congrats_title", "congrats_text"),
        tr("overview_fonts", "Overview Fonts"),
    )


def _reviewer_background_section():
    """Reviewer background; Match Main Menu inherits the complete source appearance."""
    section = _designer_preview_section(
        "reviewer_background",
        "reviewer_background",
        title=tr("reviewer_bg", "Reviewer Background"),
        icon="lucide-paintbrush.svg",
        dynamic_keys=[
            "reviewer_bg_color_theme_mode",
            "reviewer_bg_image_theme_mode",
        ],
        fields=[
            {
                "id": "reviewer_background_mode",
                "type": "choice",
                "head": True,
                "head_label": tr("style", "Style"),
                "label": tr("bg_mode", "Background Mode"),
                "bind": {"kind": "config", "key": "onigiri_reviewer_bg_mode"},
                "default": "color",
                "options": [
                    {"value": "image_color", "label": tr("image", "Image")},
                    {"value": "color", "label": tr("color_only", "Color only")},
                    {"value": "slideshow", "label": tr("slideshow", "Slideshow")},
                    {"value": "main", "label": tr("match_main_menu", "Match Main Menu")},
                ],
            },
            _color_pair_field(
                "reviewer_bg_color",
                tr("color", "Color"),
                "reviewer_bg_color_light",
                "reviewer_bg_color_dark",
                None,
                show_when={"field": "reviewer_background_mode", "values": ["color", "image_color"]},
            ),
            _hidden_config_field("reviewer_bg_color_light", ["onigiri_reviewer_bg_light_color"], "#f2f2f2"),
            _hidden_config_field("reviewer_bg_color_dark", ["onigiri_reviewer_bg_dark_color"], "#2C2C2C"),
            _hidden_config_field("reviewer_bg_color_theme_mode", ["onigiri_reviewer_bg_color_theme_mode"], "separate"),
            _image_field(
                "reviewer_background_image",
                "reviewer_bg",
                tr("select_bg_image", "Background Image"),
                light_field="reviewer_background_image_light",
                dark_field="reviewer_background_image_dark",
                theme_mode_field="reviewer_bg_image_theme_mode",
                empty_label=tr("none_default", "Default"),
                show_when={"field": "reviewer_background_mode", "values": ["image_color"]},
                bind={"kind": "config", "key": "onigiri_reviewer_bg_image"},
            ),
            _hidden_config_field("reviewer_background_image_light", ["onigiri_reviewer_bg_image_light"]),
            _hidden_config_field("reviewer_background_image_dark", ["onigiri_reviewer_bg_image_dark"]),
            _hidden_config_field("reviewer_bg_image_theme_mode", ["onigiri_reviewer_bg_image_theme_mode"], "separate"),
            _hidden_config_field("reviewer_background_image_mode", ["onigiri_reviewer_bg_image_mode"], "separate"),
            _image_list_field(
                "reviewer_slideshow_images",
                "reviewer_bg",
                tr("slideshow_images", "Slideshow Images"),
                show_when={"field": "reviewer_background_mode", "values": ["slideshow"]},
                bind={"kind": "config", "key": "onigiri_reviewer_slideshow_images"},
            ),
            {
                "id": "reviewer_slideshow_interval",
                "type": "duration",
                "label": tr("slideshow_interval", "Slide Interval"),
                "bind": {"kind": "config", "key": "onigiri_reviewer_slideshow_interval"},
                "default": 5,
                "show_when": {"field": "reviewer_background_mode", "values": ["slideshow"]},
            },
            {
                "id": "reviewer_background_blur",
                "type": "slider",
                "label": tr("blur_intensity", "Blur Intensity"),
                "bind": {"kind": "config", "key": "onigiri_reviewer_bg_blur"},
                "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": {"not": {"field": "reviewer_background_mode", "values": ["main"]}},
            },
            {
                "id": "reviewer_background_opacity",
                "type": "slider",
                "label": tr("opacity", "Opacity"),
                "bind": {"kind": "config", "key": "onigiri_reviewer_bg_opacity"},
                "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": {"not": {"field": "reviewer_background_mode", "values": ["main"]}},
            },
            # Keep legacy keys loadable without exposing independent Match effects.
            _hidden_config_field("reviewer_background_main_blur", ["onigiri_reviewer_bg_main_blur"], 0),
            _hidden_config_field("reviewer_background_main_opacity", ["onigiri_reviewer_bg_main_opacity"], 100),
        ],
        hide_deck_when={"field": "reviewer_background_mode", "values": ["main"]},
    )
    # Keep the full Reviewer Background designer available in both settings modes.
    section["mode_parity"] = True
    return section


def _reviewer_bottom_bar_section():
    """Bottom bar background and buttons. Every Match mode follows its source,
    including effects and sources that themselves match Main Menu."""

    def color(suffix, config_key, label, default_light, default_dark, show_when=None):
        return [
            _color_pair_field(
                f"bbar_{suffix}", label, f"bbar_{suffix}_light", f"bbar_{suffix}_dark", None,
                **({"show_when": show_when} if show_when else {}),
            ),
            # Dynamic mode writes this companion value from the preview header.
            # It is deliberately persisted independently of the legacy colour
            # keys: the patcher consumes the light/dark colours, while this
            # flag records whether the web UI should present them as linked.
            {"id": f"bbar_{suffix}_theme_mode", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"onigiri_web_bbar_{suffix}_theme_mode"}, "default": "separate"},
            {"id": f"bbar_{suffix}_light", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"{config_key}_light"}, "default": default_light},
            {"id": f"bbar_{suffix}_dark", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"{config_key}_dark"}, "default": default_dark},
        ]

    CUSTOM_ONLY = {"field": "bbar_bg_mode", "values": ["color", "image_color"]}
    fields = [
        {
            "id": "bbar_bg_mode", "type": "select",
            # Keep configuration controls in the deck below the preview.
            "head": False,
            "label": tr("style", "Style"),
            "control_style": "modern",
            "bind": {"kind": "config", "key": "onigiri_reviewer_bottom_bar_bg_mode"},
            "default": "match_reviewer_bg",
            "options": [
                {"value": "image_color", "label": tr("image", "Image")},
                {"value": "color", "label": tr("color_only", "Color only")},
                {"value": "main", "label": tr("bbar_match_main", "Match Main Menu")},
                {"value": "match_overview_bg", "label": tr("bbar_match_overview", "Match Overviewer")},
                {"value": "match_reviewer_bg", "label": tr("bbar_match_reviewer", "Match Reviewer Background")},
            ],
        },
        _color_pair_field(
            "bbar_bg_color", tr("color", "Color"), "bbar_bg_color_light", "bbar_bg_color_dark", None,
            show_when=CUSTOM_ONLY,
        ),
        {"id": "bbar_bg_color_theme_mode", "type": "hidden", "label": "",
         "bind": {"kind": "config", "key": "onigiri_web_bbar_bg_color_theme_mode"}, "default": "separate"},
        {"id": "bbar_bg_color_light", "type": "hidden", "label": "",
         "bind": {"kind": "config", "key": "onigiri_reviewer_bottom_bar_bg_light_color"}, "default": "#f2f2f2"},
        {"id": "bbar_bg_color_dark", "type": "hidden", "label": "",
         "bind": {"kind": "config", "key": "onigiri_reviewer_bottom_bar_bg_dark_color"}, "default": "#2C2C2C"},
        _image_field(
            "bbar_bg_image", "reviewer_bar_bg", tr("select_bg_image", "Background Image"),
            empty_label=tr("none_default", "Default"),
            show_when={"field": "bbar_bg_mode", "values": ["image_color"]},
            bind={"kind": "config", "key": "onigiri_reviewer_bottom_bar_bg_image"},
        ),
        {
            "id": "bbar_bg_blur", "type": "slider", "label": tr("blur_intensity", "Blur Intensity"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_bottom_bar_bg_blur"},
            "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
            "show_when": CUSTOM_ONLY,
        },
        {
            "id": "bbar_bg_opacity", "type": "slider", "label": tr("opacity", "Opacity"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_bottom_bar_bg_opacity"},
            "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
            "show_when": CUSTOM_ONLY,
        },
        _hidden_config_field("bbar_match_main_blur", ["onigiri_reviewer_bottom_bar_match_main_blur"], 0),
        _hidden_config_field("bbar_match_main_opacity", ["onigiri_reviewer_bottom_bar_match_main_opacity"], 100),
        {
            "id": "bbar_match_overview_note", "type": "note", "label": "",
            "desc": tr("bbar_inherits_overview", "Blur and opacity are inherited from the Overviewer Background."),
            "show_when": {"field": "bbar_bg_mode", "values": ["match_overview_bg"]},
        },
        {
            "id": "bbar_match_reviewer_note", "type": "note", "label": "",
            "desc": tr("bbar_inherits_reviewer", "Blur and opacity are inherited from the Reviewer Background."),
            "show_when": {"field": "bbar_bg_mode", "values": ["match_reviewer_bg"]},
        },
        {
            "id": "bbar_custom_enabled", "type": "toggle",
            "head": False,
            "label": tr("enable_custom_buttons_label", "Enable custom buttons"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_btn_custom_enabled"}, "default": True,
        },
        {
            "id": "bbar_stattxt_mode", "type": "choice",
            "head": False,
            "label": tr("stats_numbers_label", "Stats Numbers"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_stattxt_mode"}, "default": "hover",
            "options": [
                {"value": "hover", "label": tr("stats_numbers_hover_short", "Hover")},
                {"value": "inverted", "label": tr("stats_numbers_inverted_short", "Inverted")},
                {"value": "fixed", "label": tr("stats_numbers_fixed_short", "Fixed")},
                {"value": "off", "label": tr("stats_numbers_off_short", "Off")},
            ],
        },
        {
            "id": "bbar_show_answer_counts", "type": "toggle",
            "head": False,
            "label": tr("show_answer_counts_label", "Show counts on Show Answer"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_show_answer_counts"}, "default": True,
        },
        {
            "id": "bbar_timer_position", "type": "choice",
            "head": False,
            "label": tr("timer_position_label", "Timer Position"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_timer_position"}, "default": "right",
            "options": [
                {"value": "left", "label": tr("timer_position_left_short", "Left")},
                {"value": "right", "label": tr("timer_position_right_short", "Right")},
                {"value": "out", "label": tr("timer_position_out_short", "Out")},
                {"value": "off", "label": tr("timer_position_off_short", "Off")},
            ],
        },
        {
            "id": "bbar_btn_radius", "type": "slider", "label": tr("border_radius_label", "Border Radius"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_btn_radius"},
            "default": 12, "min": 0, "max": 100, "step": 1, "suffix": "px",
        },
        {
            "id": "bbar_btn_border_size", "type": "slider", "label": tr("button_border", "Button border"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_btn_border_size"},
            "default": 0, "min": 0, "max": 10, "step": 1, "suffix": "px",
        },
        {
            "id": "bbar_btn_padding", "type": "slider", "label": tr("button_padding_label", "Button Padding"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_btn_padding"},
            "default": 5, "min": 0, "max": 100, "step": 1, "suffix": "px",
        },
        {
            "id": "bbar_btn_height", "type": "slider", "label": tr("min_height_label", "Min Height"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_btn_height"},
            "default": 40, "min": 0, "max": 200, "step": 1, "suffix": "px",
        },
        {
            "id": "bbar_bar_height", "type": "slider", "label": tr("bar_height_label", "Bar Height"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_bar_height"},
            "default": 60, "min": 20, "max": 300, "step": 1, "suffix": "px",
        },
    ]
    fields += color("border", "onigiri_reviewer_btn_border_color", tr("border_color", "Border Color"), "#DBDBDB", "#444444")
    fields += color("timer_bg", "onigiri_reviewer_timer_bg", tr("bbar_timer_bg", "Timer Background"), "#e5e5e5", "#3a3a3a")
    fields += color("timer_text", "onigiri_reviewer_timer_text", tr("bbar_timer_text", "Timer Text"), "#2c2c2c", "#e0e0e0")
    fields += color("interval_text", "onigiri_reviewer_stattxt_color", tr("bbar_interval_text", "Interval Text"), "#666666", "#aaaaaa")
    fields += color(
        "show_answer_bg", "onigiri_reviewer_show_answer_btn_bg",
        tr("bbar_show_answer_button", "Button Background"), "#ffffff", "#3a3a3a",
    )
    fields += color(
        "show_answer_text", "onigiri_reviewer_show_answer_btn_text",
        tr("bbar_show_answer_text", "Button Text"), "#2c2c2c", "#e0e0e0",
    )
    fields += color(
        "show_answer_hover_bg", "onigiri_reviewer_show_answer_btn_hover_bg",
        tr("bbar_show_answer_hover_bg", "Active Background"), "#2c2c2c", "#e0e0e0",
    )
    fields += color(
        "show_answer_hover_text", "onigiri_reviewer_show_answer_btn_hover_text",
        tr("bbar_show_answer_hover_text", "Active Text"), "#f0f0f0", "#3a3a3a",
    )
    fields += [
        {
            "id": "bbar_stats_sync", "type": "toggle",
            "head": False,
            "label": tr("sync_stats_bar_bg_label", "Sync with Stats Bar"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_show_answer_bar_bg_sync"}, "default": True,
        },
    ]
    fields += color(
        "stats_bar_bg", "onigiri_reviewer_show_answer_bar_bg", tr("stats_bar_bg_section_title", "Stats Bar Background"),
        "#2c2c2c", "#e0e0e0", show_when={"field": "bbar_stats_sync", "values": [False]},
    )
    fields += color("again_bg", "onigiri_reviewer_btn_again_bg", tr("bbar_again_button", "Again Button"), "#ffb3b3", "#ffcccb")
    fields += color("again_text", "onigiri_reviewer_btn_again_text", tr("bbar_again_text", "Again Text"), "#4d0000", "#4a0000")
    fields += color("hard_bg", "onigiri_reviewer_btn_hard_bg", tr("bbar_hard_button", "Hard Button"), "#ffe0b3", "#ffd699")
    fields += color("hard_text", "onigiri_reviewer_btn_hard_text", tr("bbar_hard_text", "Hard Text"), "#4d2600", "#4d1d00")
    fields += color("good_bg", "onigiri_reviewer_btn_good_bg", tr("bbar_good_button", "Good Button"), "#b3ffb3", "#90ee90")
    fields += color("good_text", "onigiri_reviewer_btn_good_text", tr("bbar_good_text", "Good Text"), "#004d00", "#004000")
    fields += color("easy_bg", "onigiri_reviewer_btn_easy_bg", tr("bbar_easy_button", "Easy Button"), "#b3d9ff", "#add8e6")
    fields += color("easy_text", "onigiri_reviewer_btn_easy_text", tr("bbar_easy_text", "Easy Text"), "#00264d", "#002952")
    fields += color("other_bg", "onigiri_reviewer_other_btn_bg", tr("bbar_other_button", "Other Button"), "#ffffff", "#3a3a3a")
    fields += color("other_text", "onigiri_reviewer_other_btn_text", tr("bbar_other_text", "Other Text"), "#2c2c2c", "#e0e0e0")
    fields += color("other_hover_bg", "onigiri_reviewer_other_btn_hover_bg", tr("bbar_other_hover_bg", "Hover Background"), "#2c2c2c", "#e0e0e0")
    fields += color("other_hover_text", "onigiri_reviewer_other_btn_hover_text", tr("bbar_other_hover_text", "Hover Text"), "#f0f0f0", "#3a3a3a")

    section = _designer_preview_section(
        "reviewer_bottom_bar",
        "reviewer_bottom_bar",
        title=tr("bottom_bar_background_and_buttons", "Bottom Bar"),
        icon="lucide-file-pen-line.svg",
        dynamic_keys=[
            "bbar_bg_color_theme_mode", "bbar_border_theme_mode", "bbar_timer_bg_theme_mode", "bbar_timer_text_theme_mode",
            "bbar_interval_text_theme_mode",
            "bbar_show_answer_bg_theme_mode", "bbar_show_answer_text_theme_mode",
            "bbar_show_answer_hover_bg_theme_mode", "bbar_show_answer_hover_text_theme_mode",
            "bbar_stats_bar_bg_theme_mode",
            "bbar_again_bg_theme_mode", "bbar_again_text_theme_mode",
            "bbar_hard_bg_theme_mode", "bbar_hard_text_theme_mode",
            "bbar_good_bg_theme_mode", "bbar_good_text_theme_mode",
            "bbar_easy_bg_theme_mode", "bbar_easy_text_theme_mode",
            "bbar_other_bg_theme_mode", "bbar_other_text_theme_mode",
            "bbar_other_hover_bg_theme_mode", "bbar_other_hover_text_theme_mode",
        ],
        head_to_deck=True,
        fields=fields,
    )
    # Each button family owns its border colour; a transparent colour can
    # omit one family's border while retaining the shared width elsewhere.
    for family in ("show_answer", "again", "hard", "good", "easy", "other", "timer"):
        section["fields"] += color(
            family + "_border", "onigiri_reviewer_" + family + "_border",
            tr("border_color", "Border Color"), "", "",
        )
        section["dynamic_keys"].append("bbar_" + family + "_border_theme_mode")
    section = _attach_compact_font_roles(
        section,
        ("reviewer_controls",),
        tr("reviewer_fonts", "Reviewer Fonts"),
    )
    section["color_menu_label"] = tr("reviewer_colors", "Reviewer Colors")
    section["color_groups"] = [
        {
            "id": "bbar_colors_bar",
            "title": tr("bottom_bar", "Bottom Bar"),
            "description": tr(
                "reviewer_bar_colors_desc",
                "Bottom-bar background and answer interval colors.",
            ),
            "preview_label": tr("bottom_bar", "Bottom Bar"),
            "preview_bg": "bbar_bg_color",
            "field_ids": [
                "bbar_bg_color", "bbar_interval_text", "bbar_border",
            ],
        },
        {
            "id": "bbar_colors_timer",
            "title": tr("timer_button_active", "Timer Button (When Active)"),
            "description": tr(
                "reviewer_timer_colors_desc",
                "Colors for the visible timer, including its standalone button.",
            ),
            "preview_label": "0:07",
            "preview_bg": "bbar_timer_bg",
            "preview_text": "bbar_timer_text",
            "field_ids": ["bbar_timer_bg", "bbar_timer_text"],
        },
        {
            "id": "bbar_colors_show_answer",
            "title": tr("show_answer_button", "Show Answer Button"),
            "description": tr(
                "reviewer_show_answer_colors_desc",
                "Idle and active colors for Show Answer and its stats panel.",
            ),
            "preview_label": tr("show_answer", "Show Answer"),
            "preview_bg": "bbar_show_answer_bg",
            "preview_text": "bbar_show_answer_text",
            "field_ids": [
                "bbar_show_answer_bg", "bbar_show_answer_text",
                "bbar_show_answer_hover_bg", "bbar_show_answer_hover_text",
                "bbar_stats_bar_bg",
            ],
        },
        {
            "id": "bbar_colors_again",
            "title": tr("again", "Again"),
            "preview_label": tr("again", "Again"),
            "preview_bg": "bbar_again_bg",
            "preview_text": "bbar_again_text",
            "field_ids": ["bbar_again_bg", "bbar_again_text"],
        },
        {
            "id": "bbar_colors_hard",
            "title": tr("hard", "Hard"),
            "preview_label": tr("hard", "Hard"),
            "preview_bg": "bbar_hard_bg",
            "preview_text": "bbar_hard_text",
            "field_ids": ["bbar_hard_bg", "bbar_hard_text"],
        },
        {
            "id": "bbar_colors_good",
            "title": tr("good", "Good"),
            "preview_label": tr("good", "Good"),
            "preview_bg": "bbar_good_bg",
            "preview_text": "bbar_good_text",
            "field_ids": ["bbar_good_bg", "bbar_good_text"],
        },
        {
            "id": "bbar_colors_easy",
            "title": tr("easy", "Easy"),
            "preview_label": tr("easy", "Easy"),
            "preview_bg": "bbar_easy_bg",
            "preview_text": "bbar_easy_text",
            "field_ids": ["bbar_easy_bg", "bbar_easy_text"],
        },
        {
            "id": "bbar_colors_other",
            "title": tr("other_buttons_more_edit", "Other Buttons (More / Edit)"),
            "preview_label": tr("edit_more", "Edit / More"),
            "preview_bg": "bbar_other_bg",
            "preview_text": "bbar_other_text",
            "field_ids": [
                "bbar_other_bg", "bbar_other_text",
                "bbar_other_hover_bg", "bbar_other_hover_text",
            ],
        },
    ]
    for group in section["color_groups"]:
        family = group["id"].replace("bbar_colors_", "")
        if family != "bar":
            group["field_ids"].append("bbar_" + family + "_border")
            group["preview_border"] = "bbar_" + family + "_border"
    return section


def _reviewer_progress_fields():
    """The reviewer header's progress gauge fields (merged under Dock)."""
    IS_BAR = {"field": "rprog_style", "values": ["bar", "segments"]}
    IS_RING = {"field": "rprog_style", "values": ["ring"]}
    NOT_TEXT = {"not": {"field": "rprog_style", "values": ["text"]}}

    fields = [
        {
            "id": "rprog_enabled", "type": "toggle",
            "head": True,
            "head_label": tr("progress_bar", "Progress Bar"),
            "label": tr("progress_enable", "Show progress bar"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_enabled"},
            "default": True,
        },
        {
            "id": "rprog_style", "type": "choice",
            "head": False,
            "label": tr("progress_style", "Style"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_style"},
            "default": "bar",
            "options": [
                {"value": "bar", "label": tr("progress_style_bar", "Bar"),
                 "sub": tr("progress_style_bar_sub", "One filling track")},
                {"value": "segments", "label": tr("progress_style_segments", "Segments"),
                 "sub": tr("progress_style_segments_sub", "Split by card type")},
                {"value": "ring", "label": tr("progress_style_ring", "Ring"),
                 "sub": tr("progress_style_ring_sub", "Compact circle")},
                {"value": "text", "label": tr("progress_style_text", "Text only"),
                 "sub": tr("progress_style_text_sub", "Just the numbers")},
            ],
        },
        {
            "id": "rprog_label", "type": "choice",
            "head": False,
            "label": tr("progress_label", "Label"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_label"},
            "default": "fraction",
            "options": [
                {"value": "fraction", "label": tr("progress_label_fraction", "12/40")},
                {"value": "percent", "label": tr("progress_label_percent", "30%")},
                {"value": "remaining", "label": tr("progress_label_remaining", "28 left")},
                {"value": "done", "label": tr("progress_label_done", "12 done")},
                {"value": "none", "label": tr("progress_label_none", "None")},
            ],
        },
        {
            "id": "rprog_scope", "type": "choice",
            "head": False,
            "label": tr("progress_scope", "Counts from"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_scope"},
            "default": "session",
            "options": [
                {"value": "session", "label": tr("progress_scope_session", "This session"),
                 "sub": tr("progress_scope_session_sub", "Resets on every deck")},
                {"value": "today", "label": tr("progress_scope_today", "Today"),
                 "sub": tr("progress_scope_today_sub", "Includes earlier reviews")},
            ],
        },
        {
            "id": "rprog_position", "type": "choice",
            "head": False,
            "label": tr("progress_position", "Position"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_position"},
            "default": "right",
            "options": [
                {"value": "right", "label": tr("progress_position_right", "Right of buttons")},
                {"value": "left", "label": tr("progress_position_left", "Left of buttons")},
            ],
        },
        {
            "id": "rprog_width", "type": "slider", "label": tr("progress_width", "Bar Width"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_width"},
            "default": 96, "min": 40, "max": 320, "step": 1, "suffix": "px",
            "show_when": IS_BAR,
        },
        {
            "id": "rprog_ring_size", "type": "slider", "label": tr("progress_ring_size", "Ring Size"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_ring_size"},
            "default": 16, "min": 12, "max": 40, "step": 1, "suffix": "px",
            "show_when": IS_RING,
        },
        {
            "id": "rprog_thickness", "type": "slider", "label": tr("progress_thickness", "Thickness"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_thickness"},
            "default": 6, "min": 2, "max": 20, "step": 1, "suffix": "px",
            "show_when": NOT_TEXT,
        },
        {
            "id": "rprog_radius", "type": "slider", "label": tr("progress_radius", "Corner Radius"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_radius"},
            "default": 999, "min": 0, "max": 999, "step": 1, "suffix": "px",
            "show_when": IS_BAR,
        },
        {
            "id": "rprog_chrome", "type": "toggle",
            "head": False,
            "label": tr("progress_chrome", "Button-style background"),
            "desc": tr("progress_chrome_desc", "Wrap the gauge in the same chip the header buttons use."),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_chrome"},
            "default": True,
        },
        {
            "id": "rprog_animate", "type": "toggle",
            "head": False,
            "label": tr("progress_animate", "Animate changes"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_animate"},
            "default": True,
        },
        {
            "id": "rprog_hide_when_done", "type": "toggle",
            "head": False,
            "label": tr("progress_hide_when_done", "Hide when the deck is finished"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_hide_when_done"},
            "default": False,
        },
        {
            "id": "rprog_gradient", "type": "toggle",
            "head": False,
            "label": tr("progress_gradient", "Gradient fill"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_gradient"},
            "default": True,
            "show_when": NOT_TEXT,
        },
    ]

    def color(suffix, config_key, label, default_light, default_dark, show_when=None):
        return [
            _color_pair_field(
                f"rprog_{suffix}", label, f"rprog_{suffix}_light", f"rprog_{suffix}_dark", None,
                **({"show_when": show_when} if show_when else {}),
            ),
            {"id": f"rprog_{suffix}_theme_mode", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"onigiri_web_rprog_{suffix}_theme_mode"}, "default": "separate"},
            {"id": f"rprog_{suffix}_light", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"{config_key}_light"}, "default": default_light},
            {"id": f"rprog_{suffix}_dark", "type": "hidden", "label": "",
             "bind": {"kind": "config", "key": f"{config_key}_dark"}, "default": default_dark},
        ]

    fields += color(
        "fill", "onigiri_reviewer_progress_fill", tr("progress_fill", "Fill"),
        "#19c96b", "#12b765", show_when=NOT_TEXT,
    )
    fields += color(
        "fill_end", "onigiri_reviewer_progress_fill_end", tr("progress_fill_end", "Gradient End"),
        "#5ad6f0", "#4bc4de",
        show_when={"all": [NOT_TEXT, {"field": "rprog_gradient", "values": [True]}]},
    )
    fields += color(
        "track", "onigiri_reviewer_progress_track", tr("progress_track", "Track"),
        "rgba(0, 0, 0, 0.12)", "rgba(255, 255, 255, 0.16)", show_when=NOT_TEXT,
    )
    fields += color(
        "text", "onigiri_reviewer_progress_text", tr("progress_text_color", "Label Text"),
        "#2c2c2c", "#e8e8e8",
    )
    fields += [
        {
            "id": "rprog_segment_source", "type": "choice",
            "head": False,
            "label": tr("progress_segment_source", "Segment Colors"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_progress_segment_source"},
            "default": "counts",
            "options": [
                {"value": "counts", "label": tr("progress_segment_counts", "Follow count bubbles"),
                 "sub": tr("progress_segment_counts_sub", "Same colors as the bottom bar")},
                {"value": "custom", "label": tr("progress_segment_custom", "Custom")},
            ],
            "show_when": {"field": "rprog_style", "values": ["segments"]},
        },
    ]
    SEG_CUSTOM = {"all": [
        {"field": "rprog_style", "values": ["segments"]},
        {"field": "rprog_segment_source", "values": ["custom"]},
    ]}
    fields += color("seg_new", "onigiri_reviewer_progress_seg_new", tr("new_count_label", "New Count"),
                    "#1e8cff", "#0a84ff", show_when=SEG_CUSTOM)
    fields += color("seg_learn", "onigiri_reviewer_progress_seg_learn", tr("learn_count_label", "Learning Count"),
                    "#ff5757", "#ff453a", show_when=SEG_CUSTOM)
    fields += color("seg_review", "onigiri_reviewer_progress_seg_review", tr("review_count_label", "Review Count"),
                    "#19c96b", "#12b765", show_when=SEG_CUSTOM)

    return fields, [
        "rprog_fill_theme_mode", "rprog_fill_end_theme_mode", "rprog_track_theme_mode",
        "rprog_text_theme_mode", "rprog_seg_new_theme_mode", "rprog_seg_learn_theme_mode",
        "rprog_seg_review_theme_mode",
    ]


def _reviewer_flags_section():
    colors = (
        ("red", "Red", "#ff6666"),
        ("orange", "Orange", "#f5aa53"),
        ("green", "Green", "#77cc77"),
        ("blue", "Blue", "#77aaff"),
        ("pink", "Pink", "#ff77dd"),
        ("turquoise", "Turquoise", "#55cccc"),
        ("purple", "Purple", "#aa88ff"),
    )
    return {
        "id": "reviewer_flags",
        "title": tr("reviewer_flags", "Flags"),
        "icon": "flag.svg",
        "description_in_tab": True,
        "description": tr(
            "reviewer_flags_desc",
            "Choose an icon for each flag in the reviewer. Icons keep the flag's color. Use Default restores Onigiri's flag icon.",
        ),
        "fields": [
            {
                "id": f"reviewer_flag_icon_{number}",
                "type": "icon",
                "label": tr(f"reviewer_flag_{name}", label),
                "bind": {"kind": "config", "path": ["onigiri_reviewer_flag_icons", str(number)]},
                "default": "",
                "default_icon": "system:flag.svg",
                "icon_tint": tint,
                "advanced": False,
            }
            for number, (name, label, tint) in enumerate(colors, 1)
        ],
    }


_DOCK_BUTTON_SPECS = (
    ("decks", "decks", "Decks", "system:deck.svg"),
    ("add", "add", "Add", "system:add.svg"),
    ("browse", "browse", "Browse", "system:browse.svg"),
    ("stats", "stats", "Stats", "system:stats.svg"),
    ("sync", "sync", "Sync", "system:sync.svg"),
    ("hashi_notes", "hashi_notes_title", "Hashi Notes", "system:hashi_notes.svg"),
    ("pomodoro", "pomodoro_title", "Pomodoro", "system:pomodoro.svg"),
)


def _dock_icon_tint_fields(button_id):
    """Independent light/dark icon tint slots backed by addon config maps."""
    light_id = f"rdock_icon_color_{button_id}_light"
    dark_id = f"rdock_icon_color_{button_id}_dark"
    return [
        _color_pair_field(
            f"rdock_icon_color_{button_id}",
            tr("icon_color", "Icon Color"),
            light_id,
            dark_id,
            None,
            always_split=True,
            static_fallback={"light": "#17181a", "dark": "#ffffff"},
            show_when={"field": "reviewer_dock_mode", "values": ["minimal", "island"]},
        ),
        _hidden_config_field(
            light_id,
            ["onigiri_reviewer_dock_icon_colors_light", button_id],
            "",
        ),
        _hidden_config_field(
            dark_id,
            ["onigiri_reviewer_dock_icon_colors_dark", button_id],
            "",
        ),
    ]


def _reviewer_dock_section():
    """Reviewer top dock layout, icons/colors, goo palette, and Header Progress Bar."""
    IS_DOCK_STYLED = {"field": "reviewer_dock_mode", "values": ["minimal", "island"]}
    IS_ISLAND = {"field": "reviewer_dock_mode", "values": ["island"]}
    progress_fields, progress_dynamic_keys = _reviewer_progress_fields()

    fields = [
        {
            "id": "reviewer_dock_mode",
            "type": "choice",
            "label": tr("reviewer_dock_mode", "Dock Style"),
            "bind": {"kind": "config", "key": "onigiri_reviewer_dock_mode"},
            "default": config.default_reviewer_dock_mode(),
            "advanced": False,
            "options": [
                {"value": "static", "label": tr("reviewer_dock_static", "Static")},
                {"value": "minimal", "label": tr("reviewer_dock_minimal", "Minimal")},
                {"value": "island", "label": tr("reviewer_dock_island", "Island")},
            ],
        },
        {
            "id": "island_notification_style",
            "type": "choice",
            "label": tr("island_notification_style", "Notification Style"),
            "bind": {"kind": "config", "key": "onigiri_island_notification_style"},
            "default": "expanding",
            "advanced": False,
            "show_when": IS_ISLAND,
            "options": [
                {"value": "expanding", "label": tr("island_notification_expanding", "Island Expanding")},
                {"value": "minimal", "label": tr("island_notification_minimal", "Island Minimal")},
            ],
        },
        _color_pair_field(
            "rdock_goo_color",
            tr("dock_goo_color", "Animated Goo Color"),
            "rdock_goo_color_light",
            "rdock_goo_color_dark",
            None,
            static_fallback={"light": "#17181a", "dark": "#ffffff"},
            show_when=IS_ISLAND,
            advanced=False,
        ),
        _hidden_config_field("rdock_goo_color_theme_mode", ["onigiri_web_rdock_goo_theme_mode"], "separate"),
        _hidden_config_field("rdock_goo_color_light", ["onigiri_reviewer_dock_goo_color_light"], "#17181a"),
        _hidden_config_field("rdock_goo_color_dark", ["onigiri_reviewer_dock_goo_color_dark"], "#ffffff"),
    ]

    # Icons must form one contiguous run so rebalanceDeck groups them into one grid,
    # followed by their companion color pairs.
    for button_id, label_key, fallback_label, default_icon in _DOCK_BUTTON_SPECS:
        fields.append({
            "id": f"rdock_icon_{button_id}",
            "type": "icon",
            "label": tr(label_key, fallback_label),
            "bind": {"kind": "config", "path": ["onigiri_reviewer_dock_icons", button_id]},
            "default": "",
            "default_icon": default_icon,
            "icon_group": "dock_icons",
            "icon_group_title": tr("dock_icons", "Dock Icons"),
            "advanced": False,
            "show_when": IS_DOCK_STYLED,
        })
    for button_id, _label_key, _fallback_label, _default_icon in _DOCK_BUTTON_SPECS:
        fields.extend(_dock_icon_tint_fields(button_id))

    fields.extend(progress_fields)

    dock_icon_ids = [f"rdock_icon_{button_id}" for button_id, *_ in _DOCK_BUTTON_SPECS]
    shared_badge = tr("dock_scope_shared", "Reviewer & Overview")
    reviewer_badge = tr("dock_scope_reviewer", "Reviewer only")

    return _designer_preview_section(
        "reviewer_dock",
        "reviewer_dock",
        title=tr("reviewer_dock", "Dock"),
        icon="top_bar.svg",
        icon_colors_inline=True,
        head_to_deck=True,
        dynamic_keys=["rdock_goo_color_theme_mode", *progress_dynamic_keys],
        subsections=[
            {
                "id": "dock_style",
                "title": tr("reviewer_dock", "Dock"),
                "badge": shared_badge,
                "badge_tone": "shared",
                "band": "top",
                "column": "left",
                "fields": ["reviewer_dock_mode"],
            },
            {
                "id": "dock_island",
                "title": tr("dock_island_group", "Floating Island"),
                "badge": shared_badge,
                "badge_tone": "shared",
                "band": "top",
                "column": "right",
                "fields": ["island_notification_style", "rdock_goo_color"],
            },
            {
                "id": "dock_icons",
                "title": tr("dock_icons", "Dock Icons"),
                "badge": shared_badge,
                "badge_tone": "shared",
                "band": "top",
                "column": "full",
                "icon_grid": True,
                "fields": dock_icon_ids,
            },
            {
                "id": "progress_bar",
                "title": tr("dock_progress_group", "Progress Bar"),
                "badge": reviewer_badge,
                "badge_tone": "reviewer",
                "column": "left",
                "fields": [
                    "rprog_enabled",
                    "rprog_style",
                    "rprog_label",
                    "rprog_scope",
                    "rprog_position",
                    "rprog_animate",
                    "rprog_hide_when_done",
                ],
            },
            {
                "id": "progress_bar_shape",
                "title": tr("dock_progress_shape_group", "Progress Bar Shape"),
                "badge": reviewer_badge,
                "badge_tone": "reviewer",
                "column": "right",
                "fields": [
                    "rprog_width",
                    "rprog_ring_size",
                    "rprog_thickness",
                    "rprog_radius",
                    "rprog_chrome",
                ],
            },
            {
                "id": "progress_bar_colors",
                "title": tr("dock_progress_colors_group", "Progress Bar Colors"),
                "badge": reviewer_badge,
                "badge_tone": "reviewer",
                "column": "right",
                "fields": [
                    "rprog_gradient",
                    "rprog_fill",
                    "rprog_fill_end",
                    "rprog_track",
                    "rprog_text",
                    "rprog_segment_source",
                    "rprog_seg_new",
                    "rprog_seg_learn",
                    "rprog_seg_review",
                ],
            },
        ],
        fields=fields,
    )


def _reviewer_page():
    """settings/_page_reviewer.py's transference, split into two sub-pages the
    same way Overviewer is (see _overviewer_page): Background
    (create_reviewer_tab's own Reviewer Background SectionGroup at
    _page_reviewer.py:2059-2088) and Bottom Bar Background and Buttons
    (_reviewer_bottom_bar_section)."""
    return {
        "id": "reviewer",
        "legacy_name": "Reviewer",
        "title": tr("reviewer", "Reviewer"),
        "icon": "add-card.svg",
        "group": "study",
        "description": "",
        "tabbed": True,
        "sections": [
            _reviewer_background_section(),
            _reviewer_dock_section(),
            _reviewer_bottom_bar_section(),
            _reviewer_flags_section(),
        ],
        "post_save": ["reviewer_progress", "reviewer_flags", "reviewer_dock"],
    }


def _overviewer_page():
    """settings/_page_overviews.py's transference, split into two sub-pages
    matching the legacy page's own two SectionGroups — Background (the
    designer at _page_overviews.py:15-44) and Style (the box/button/count
    colour designer at _page_overviews.py:587-1525) — the same way Main menu
    is split into its own sub-menu tabs (see _mainmenu_page)."""
    return {
        "id": "overviewer",
        "legacy_name": "Overviewer",
        "title": tr("overviewer", "Overviewer"),
        "icon": "stats.svg",
        "group": "study",
        "description": "",
        "tabbed": True,
        "sections": [
            _overview_background_section(),
            _overview_style_section(),
        ],
    }


def _widget_effect_fields():
    """Compact shared glass-card controls embedded in Organize Widgets.

    The bindings deliberately remain unchanged so moving the controls does not
    reset an existing theme. Both colour pairs stay permanently split into
    light and dark slots; this compact surface has no extra mode switch.
    """
    return [
        _color_pair_field(
            "widget_box_color",
            tr("color", "Color"),
            "widget_box_color_light",
            "widget_box_color_dark",
            None,
            theme_mode_field="onigiri_canvas_inset_color_theme_mode",
            always_split=True,
        ),
        _hidden_config_field(
            "widget_box_color_light",
            ["colors", "light", "--canvas-inset"],
            "#ffffff",
        ),
        _hidden_config_field(
            "widget_box_color_dark",
            ["colors", "dark", "--canvas-inset"],
            "#2c2c2c",
        ),
        _color_pair_field(
            "widget_border_color",
            tr("border_color", "Border Color"),
            "widget_border_color_light",
            "widget_border_color_dark",
            None,
            theme_mode_field="onigiri_canvas_inset_color_theme_mode",
            always_split=True,
        ),
        _hidden_config_field(
            "widget_border_color_light",
            ["colors", "light", "--border"],
            "#e0e0e0",
        ),
        _hidden_config_field(
            "widget_border_color_dark",
            ["colors", "dark", "--border"],
            "#424242",
        ),
        _hidden_field("onigiri_canvas_inset_color_theme_mode", "separate"),
        {
            "id": "onigiri_canvas_inset_effect_blur",
            "type": "slider",
            "advanced": False,
            "label": tr("blur", "Blur"),
            "bind": {"kind": "col", "key": "onigiri_canvas_inset_effect_blur"},
            "default": 0,
            "min": 0,
            "max": 100,
            "step": 1,
            "suffix": "%",
        },
        {
            "id": "onigiri_canvas_inset_effect_opacity",
            "type": "slider",
            "advanced": False,
            "label": tr("opacity", "Opacity"),
            "bind": {"kind": "col", "key": "onigiri_canvas_inset_effect_opacity"},
            "default": 100,
            "min": 0,
            "max": 100,
            "step": 1,
            "suffix": "%",
        },
        {
            "id": "onigiri_canvas_inset_border_radius",
            "type": "slider",
            "advanced": True,
            "label": tr("border_radius", "Border Radius"),
            "bind": {"kind": "col", "key": "onigiri_canvas_inset_border_radius"},
            "default": 20,
            "min": 0,
            "max": 60,
            "step": 1,
            "suffix": "px",
        },
        {
            "id": "onigiri_canvas_inset_border_width",
            "type": "slider",
            "advanced": True,
            "label": tr("border_width", "Border Width"),
            "bind": {"kind": "col", "key": "onigiri_canvas_inset_border_width"},
            "default": 1,
            "min": 0,
            "max": 10,
            "step": 1,
            "suffix": "px",
        },
    ]


# Which design a Stats Widgets setting belongs to. Shared by the field list
# and by the conditions on the per-metric colours below it.
EXPRESSIVE_ONLY = {"field": "swidget_design", "values": ["expressive"]}
MINIMAL_ONLY = {"field": "swidget_design", "values": ["minimal"]}


def _mainmenu_stats_widgets_section():
    """Today's Stats cards (settings/_page_stats_widgets.py:201-1241). Storage
    root is `stats_widgets_style` (defaults: config.py:415-464). Retention star
    colors live here so they can be edited in either card design."""
    path = lambda *parts: {"kind": "config", "path": ["stats_widgets_style", *parts]}

    def color(key, label, default_light, default_dark, show_when=None):
        pair = _color_pair_field(
            f"swidget_color_{key}", label,
            f"swidget_color_{key}_light", f"swidget_color_{key}_dark", None,
            **({"show_when": show_when} if show_when else {}),
        )
        if key == "label":
            # Keep Label Color beneath the retention-star toggle in the right
            # settings column, rather than separated on the left.
            pair["deck_placement"] = "right"
        return [
            pair,
            {"id": f"swidget_color_{key}_light", "type": "hidden", "label": "",
             "bind": path("colors", "light", key), "default": default_light},
            {"id": f"swidget_color_{key}_dark", "type": "hidden", "label": "",
             "bind": path("colors", "dark", key), "default": default_dark},
        ]

    font_options = [
        {"value": "sync", "label": tr("sync_with_theme", "Sync with theme")},
    ] + _font_options()

    fields = [
        {
            "id": "swidget_design", "type": "choice", "label": tr("design", "Design"),
            "head": True, "head_label": tr("style", "Style"),
            "bind": path("design"), "default": "minimal",
            "options": [
                {"value": "minimal", "label": tr("minimal", "Minimal")},
                {"value": "expressive", "label": tr("expressive", "Expressive")},
            ],
        },
        {
            # Two shapes, so the control shows the shapes themselves instead of
            # the words for them (icon-only segment, label as its tooltip). It
            # sits with the other switches below the stage rather than in the
            # header: only one of the two designs draws a chart at all.
            "id": "swidget_chart_shape", "type": "choice", "label": tr("chart", "Chart"),
            "show_when": EXPRESSIVE_ONLY,
            "bind": path("chart_shape"), "default": "sharp",
            "options": [
                {"value": "smooth", "label": tr("curved", "Curved"), "icon": "circle.svg"},
                {"value": "sharp", "label": tr("angular", "Angular"), "icon": "square.svg"},
            ],
        },
        {
            "id": "swidget_label_font", "type": "font", "advanced": True,
            "label": tr("font", "Font"),
            "bind": path("label_font"), "default": "sync", "options": font_options,
        },
        {
            "id": "swidget_label_size_sync", "type": "toggle", "advanced": True,
            "label": tr("sync_with_widgets", "Sync with Widgets"),
            "bind": path("label_size_sync"), "default": True,
        },
        {
            "id": "swidget_label_size", "type": "number", "advanced": True,
            "label": tr("font_size", "Font Size"),
            "show_when": {"field": "swidget_label_size_sync", "values": [False]},
            "bind": path("label_size"), "default": 15,
            "min": 8, "max": 72, "step": 1, "suffix": "px", "reset_to": 15,
        },
        {
            "id": "swidget_value_font", "type": "font", "advanced": True,
            "label": tr("font", "Font"),
            "bind": path("value_font"), "default": "sync", "options": font_options,
        },
        {
            "id": "swidget_value_size_sync", "type": "toggle", "advanced": True,
            "label": tr("sync_with_widgets", "Sync with Widgets"),
            "bind": path("value_size_sync"), "default": True,
        },
        {
            "id": "swidget_value_size", "type": "number", "advanced": True,
            "label": tr("font_size", "Font Size"),
            "show_when": {"field": "swidget_value_size_sync", "values": [False]},
            "bind": path("value_size"), "default": 30,
            "min": 8, "max": 72, "step": 1, "suffix": "px", "reset_to": 30,
        },
        {
            "id": "swidget_number_font", "type": "font", "advanced": True,
            "label": tr("font", "Font"),
            "bind": path("number_font"), "default": "sync", "options": font_options,
        },
        {
            "id": "swidget_number_size_sync", "type": "toggle", "advanced": True,
            "label": tr("sync_with_widgets", "Sync with Widgets"),
            "bind": path("number_size_sync"), "default": True,
        },
        {
            "id": "swidget_number_size", "type": "number", "advanced": True,
            "label": tr("font_size", "Font Size"),
            "show_when": {"field": "swidget_number_size_sync", "values": [False]},
            "bind": path("number_size"), "default": 30,
            "min": 8, "max": 72, "step": 1, "suffix": "px", "reset_to": 30,
        },
        {
            "id": "swidget_sync_box_effect", "type": "toggle",
            "head": True, "head_label": tr("sync_with_widgets", "Sync with widgets"),
            "label": tr("sync_with_widgets", "Sync with widgets"),
            "bind": path("sync_box_effect"), "default": True,
        },
        {
            # Dynamic mode governs which of this card's OWN light/dark colours
            # apply — moot once Sync with Widgets hands that over to Widget
            # Color and Effect's own dynamic mode instead.
            "id": "swidget_dynamic", "type": "toggle",
            "head": True, "head_label": tr("dynamic_mode", "Dynamic mode"),
            "show_when": {"field": "swidget_sync_box_effect", "values": [False]},
            "label": tr("dynamic_mode", "Dynamic mode"),
            "bind": path("dynamic"), "default": True,
        },
        # Icons, units and the trend line exist only in the Expressive card;
        # the retention star row is available in both designs.
        {
            "id": "swidget_show_icons", "type": "toggle", "label": tr("show_icons", "Show icons"),
            "show_when": EXPRESSIVE_ONLY,
            "bind": path("show_icons"), "default": True,
        },
        {
            "id": "swidget_show_units", "type": "toggle", "label": tr("show_units", "Show units"),
            "show_when": EXPRESSIVE_ONLY,
            "bind": path("show_units"), "default": True,
        },
        {
            "id": "swidget_show_sparkline", "type": "toggle", "label": tr("show_7day_trend", "Show 7-day trend"),
            "show_when": EXPRESSIVE_ONLY,
            "bind": path("show_sparkline"), "default": True,
        },
        {
            "id": "swidget_show_wash", "type": "toggle", "label": tr("show_background_wash", "Background wash"),
            "show_when": EXPRESSIVE_ONLY,
            "bind": path("show_wash"), "default": True,
        },
        {
            "id": "swidget_show_retention_stars", "type": "toggle",
            "label": tr("show_retention_stars", "Show retention stars"),
            "bind": path("show_retention_stars"), "default": True,
        },
        {
            "id": "swidget_blur", "type": "slider", "label": tr("blur", "Blur"),
            "bind": path("blur"), "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "swidget_opacity", "type": "slider", "label": tr("opacity", "Opacity"),
            "bind": path("opacity"), "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "swidget_radius", "type": "slider", "label": tr("border_radius", "Border Radius"),
            "bind": path("radius"), "default": 20, "min": 0, "max": 60, "step": 1, "suffix": "px",
        },
        {
            "id": "swidget_stroke", "type": "slider", "label": tr("border_width", "Border Width"),
            "bind": path("stroke"), "default": 1, "min": 0, "max": 10, "step": 1, "suffix": "px",
        },
    ]
    fields += color("box_bg", tr("box_background", "Box Background"), "#ffffff", "#2c2c2c")
    fields += color("box_border", tr("border_color", "Border Color"), "#e0e0e0", "#424242")
    fields += color("label", tr("label_color", "Label Color"), "#757575", "#9c9c9c")
    # Expressive paints each value with that metric's own accent, so this colour
    # is not what is on screen there — it belongs to Minimal only.
    fields += color("value", tr("value_color", "Value Color"), "#212121", "#f0f0f0", MINIMAL_ONLY)
    # Only the Expressive design paints per-metric accents. Retention star
    # colours are separate because the stars should remain yellow by default
    # even though the Retention metric keeps its own green accent.
    fields += color("studied", tr("studied_color", "Studied Color"), "#5eaadf", "#6bb6ec", EXPRESSIVE_ONLY)
    fields += color("time", tr("time_color", "Time Color"), "#8b7bd8", "#a294ea", EXPRESSIVE_ONLY)
    fields += color("pace", tr("pace_color", "Pace Color"), "#f5a05a", "#f7ad6b", EXPRESSIVE_ONLY)
    fields += color("retention", tr("retention_color", "Retention Color"), "#26a641", "#35b850", EXPRESSIVE_ONLY)
    fields += color("retention_star", tr("retention_star_color", "Retention Star Color"), "#FFD700", "#FFD700")
    fields += color("retention_star_empty", tr("retention_empty_star_color", "Empty Retention Star Color"), "#e0e0e0", "#4a4a4a")
    fields += [
        {
            "id": f"swidget_icon_{key}", "type": "icon", "label": label,
            # Icon choice is a simple visual preference: keep these pickers
            # available in Simple mode alongside the Show icons toggle.
            "advanced": False,
            "show_when": {"all": [EXPRESSIVE_ONLY, {"field": "swidget_show_icons", "values": [True]}]},
            "bind": path("icons", key), "default": default,
        }
        for key, label, default in (
            ("studied", tr("studied_icon", "Studied Icon"), "system:stats-widget-studied.svg"),
            ("time", tr("time_icon", "Time Icon"), "system:stats-widget-time.svg"),
            ("pace", tr("pace_icon", "Pace Icon"), "system:stats-widget-pace.svg"),
            ("retention", tr("retention_icon", "Retention Icon"), "system:stats-widget-retention.svg"),
        )
    ]
    fields += [{
        "id": "swidget_icon_retention_star", "type": "icon",
        "label": tr("retention_stars_section", "Retention Stars"),
        "advanced": False,
        "show_when": {"field": "swidget_show_retention_stars", "values": [True]},
        "bind": path("icons", "retention_star"), "default": "system:star.svg",
    }]

    section = _designer_preview_section(
        "mainmenu_stats_widgets",
        "stats_widgets",
        title=tr("stats_widgets_section", "Stats Widgets"),
        icon="lucide-chart-columns.svg",
        # Metric accents and retention-star colors stay in their respective
        # icon pickers; the tile strip is reserved for the five icon selectors.
        icon_colors_inline=False,
        sync_toggle_id="swidget_sync_box_effect",
        sync_hidden_fields=[
            "swidget_blur", "swidget_opacity", "swidget_radius", "swidget_stroke",
            "swidget_color_box_bg", "swidget_color_box_border",
        ],
        fields=fields,
    )
    section["font_menu_label"] = tr("stats_fonts", "Stats Fonts")
    section["font_roles"] = [
        {
            "id": "swidget_font_labels",
            "title": tr("stats_titles", "Stats Titles"),
            "field_ids": [
                "swidget_label_font", "swidget_label_size_sync",
                "swidget_label_size",
            ],
        },
        {
            "id": "swidget_font_values",
            "title": tr("stats_labels", "Stats Labels"),
            "field_ids": [
                "swidget_value_font", "swidget_value_size_sync",
                "swidget_value_size",
            ],
        },
        {
            "id": "swidget_font_numbers",
            "title": tr("stats_numbers", "Stats Numbers"),
            "field_ids": [
                "swidget_number_font", "swidget_number_size_sync",
                "swidget_number_size",
            ],
        },
    ]
    return section


DECK_STATS_CATEGORY_KEYS = (
    "new", "learning", "relearning", "young", "mature", "unseen", "suspended", "buried",
)


def _mainmenu_deck_stats_section():
    """Deck Stats widget (learner_stats_widget.py's "grouped" view; CSS vars
    from patcher.py's _deck_stats_rules). Same sync/dynamic/effect-slider
    shape as Stats Widgets, plus the two group accents (In Progress/Mastered)
    and the Total tile's colour, which the real widget also draws with but
    this section did not previously expose."""
    path = lambda *parts: {"kind": "config", "path": ["deck_stats_style", *parts]}
    light_defaults = {
        "box_bg": "#ffffff", "box_border": "#e0e0e0", "new": "#5eaadf", "learning": "#f5a05a",
        "relearning": "#f4685f", "young": "#7cc87c", "mature": "#26a641", "unseen": "#b0b4b9",
        "suspended": "#ffdc41", "buried": "#9e9e9e", "in_progress": "#5eaadf", "mastered": "#26a641",
        "total": "#6f7177",
    }
    dark_defaults = {
        "box_bg": "#2c2c2c", "box_border": "#424242", "new": "#6bb6ec", "learning": "#f7ad6b",
        "relearning": "#f8776e", "young": "#8ad48a", "mature": "#35b850", "unseen": "#7a7f85",
        "suspended": "#ffe066", "buried": "#a8a8a8", "in_progress": "#6bb6ec", "mastered": "#35b850",
        "total": "#c4c4c4",
    }

    def color(key, label, show_when=None):
        return [
            _color_pair_field(
                f"dstats_color_{key}", label,
                f"dstats_color_{key}_light", f"dstats_color_{key}_dark", None,
                **({"show_when": show_when} if show_when else {}),
            ),
            {"id": f"dstats_color_{key}_light", "type": "hidden", "label": "",
             "bind": path("colors", "light", key), "default": light_defaults[key]},
            {"id": f"dstats_color_{key}_dark", "type": "hidden", "label": "",
             "bind": path("colors", "dark", key), "default": dark_defaults[key]},
        ]

    category_labels = {
        "new": tr("new", "New"), "learning": tr("learning", "Learning"),
        "relearning": tr("relearning", "Relearning"), "young": tr("young", "Young"),
        "mature": tr("mature", "Mature"), "unseen": tr("unseen", "Unseen"),
        "suspended": tr("suspended", "Suspended"), "buried": tr("buried", "Buried"),
    }

    # The two group accents (bar segments + group titles) only appear in the
    # Minimal chart's two-tone grouping — Full breaks every category out on
    # its own, with nothing left to call "In Progress" or "Mastered".
    minimal_only = {"field": "dstats_chart_type", "values": ["minimal"]}

    fields = [
        {
            "id": "dstats_chart_type", "type": "choice", "label": tr("chart_type", "Chart Type"),
            "head": True, "head_label": tr("chart", "Chart"),
            "bind": path("chart_type"), "default": "minimal",
            "options": [
                {"value": "minimal", "label": tr("minimal_chart", "Minimal Chart")},
                {"value": "full", "label": tr("full_chart", "Full Chart")},
            ],
        },
        {
            "id": "dstats_sync_box_effect", "type": "toggle",
            "head": True, "head_label": tr("sync_with_widgets", "Sync with widgets"),
            "label": tr("sync_with_widgets", "Sync with widgets"),
            "bind": path("sync_box_effect"), "default": True,
        },
        {
            # Moot once Sync hands the card's colours to Widget Color and
            # Effect's own dynamic mode instead — see swidget_dynamic's twin
            # of this note in _mainmenu_stats_widgets_section.
            "id": "dstats_dynamic", "type": "toggle",
            "head": True, "head_label": tr("dynamic_mode", "Dynamic mode"),
            "show_when": {"field": "dstats_sync_box_effect", "values": [False]},
            "label": tr("dynamic_mode", "Dynamic mode"),
            "bind": path("dynamic"), "default": True,
        },
        {
            "id": "dstats_blur", "type": "slider", "label": tr("blur", "Blur"),
            "bind": path("blur"), "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "dstats_opacity", "type": "slider", "label": tr("opacity", "Opacity"),
            "bind": path("opacity"), "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
        },
        {
            "id": "dstats_radius", "type": "slider", "label": tr("border_radius", "Border Radius"),
            "bind": path("radius"), "default": 20, "min": 0, "max": 60, "step": 1, "suffix": "px",
        },
        {
            "id": "dstats_stroke", "type": "slider", "label": tr("border_width", "Border Width"),
            "bind": path("stroke"), "default": 1, "min": 0, "max": 10, "step": 1, "suffix": "px",
        },
    ]
    fields += color("box_bg", tr("box_background", "Box Background"))
    fields += color("box_border", tr("border_color", "Border Color"))
    fields += color("in_progress", tr("group_in_progress_color", "In Progress Color"), minimal_only)
    fields += color("mastered", tr("group_mastered_color", "Mastered Color"), minimal_only)
    fields += color("total", tr("total_color", "Total Color"))
    for key in DECK_STATS_CATEGORY_KEYS:
        fields += color(key, category_labels[key])

    section = _designer_preview_section(
        "mainmenu_deck_stats",
        "deck_stats",
        title=tr("deck_stats_section", "Deck Stats"),
        icon="lucide-chart-pie.svg",
        sync_toggle_id="dstats_sync_box_effect",
        sync_hidden_fields=[
            "dstats_blur", "dstats_opacity", "dstats_radius", "dstats_stroke",
            "dstats_color_box_bg", "dstats_color_box_border",
        ],
        fields=fields,
    )
    return _attach_compact_font_roles(
        section,
        ("stats_labels", "stats_values"),
        tr("stats_fonts", "Stats Fonts"),
    )


def _mainmenu_heatmap_section():
    """Activity heatmap (settings/_page_mainmenu.py:234-1432; defaults:
    config.py:193-202, 568-569/616-617). Sync with widgets on (default)
    follows Widget Color and Effect's glass-card chrome, same as legacy;
    off gives the card its own blur/opacity/radius/stroke/box colours,
    same sync/dynamic shape as Deck Stats. Dynamic Mode governs the two
    heatmap cell colours (light/dark split vs one shared value)."""
    path = lambda *parts: {"kind": "config", "path": ["heatmap_style", *parts]}
    box_defaults = {"light": "#ffffff", "dark": "#2c2c2c"}
    border_defaults = {"light": "#e0e0e0", "dark": "#424242"}
    section = _designer_preview_section(
        "mainmenu_heatmap",
        "heatmap",
        title=tr("heatmap_section", "Heatmap"),
        icon="lucide-calendar-days.svg",
        sync_toggle_id="heatmap_sync_box_effect",
        sync_hidden_fields=[
            "heatmap_blur", "heatmap_opacity", "heatmap_radius", "heatmap_stroke",
            "heatmap_color_box_bg", "heatmap_color_box_border",
        ],
        fields=[
            {
                "id": "heatmapWeekStart", "type": "choice",
                "head": True, "head_label": tr("start", "Start"),
                "label": tr("week_start_label", "Week Starts On"),
                "bind": {"kind": "config", "key": "heatmapWeekStart"}, "default": "monday",
                "options": [
                    {"value": "monday", "label": tr("week_start_monday", "Monday"), "short": tr("week_start_monday_short", "M")},
                    {"value": "sunday", "label": tr("week_start_sunday", "Sunday"), "short": tr("week_start_sunday_short", "S")},
                ],
            },
            {
                "id": "heatmapTerrainEnabled", "type": "toggle",
                "head": True, "head_label": tr("view_terrain", "Terrain"),
                "label": tr("view_terrain", "Terrain"),
                "bind": {"kind": "config", "key": "heatmapTerrainEnabled"}, "default": False,
            },
            {
                "id": "heatmapDefaultView", "type": "choice",
                "head": True, "head_label": tr("view", "View"),
                "label": tr("default_view", "Default View"),
                "show_when": {"field": "heatmapTerrainEnabled", "values": [False]},
                "bind": {"kind": "config", "key": "heatmapDefaultView"}, "default": "year",
                "options": [
                    {"value": "year", "label": tr("view_year", "Year"), "short": tr("view_year_short", "Y")},
                    {"value": "month", "label": tr("view_month", "Month"), "short": tr("view_month_short", "M")},
                    {"value": "week", "label": tr("view_week", "Week"), "short": tr("view_week_short", "W")},
                ],
            },
            {
                "id": "heatmap_sync_box_effect", "type": "toggle",
                "head": True, "head_label": tr("sync_with_widgets", "Sync with widgets"),
                "label": tr("sync_with_widgets", "Sync with widgets"),
                "bind": path("sync_box_effect"), "default": True,
            },
            {
                "id": "heatmap_dynamic", "type": "toggle",
                "head": True, "head_label": tr("dynamic_mode", "Dynamic mode"),
                "show_when": {"field": "heatmap_sync_box_effect", "values": [False]},
                "label": tr("dynamic_mode", "Dynamic mode"),
                "bind": path("dynamic"), "default": True,
            },
            {
                "id": "heatmap_blur", "type": "slider", "label": tr("blur", "Blur"),
                "bind": path("blur"), "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
            },
            {
                "id": "heatmap_opacity", "type": "slider", "label": tr("opacity", "Opacity"),
                "bind": path("opacity"), "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
            },
            {
                "id": "heatmap_radius", "type": "slider", "label": tr("border_radius", "Border Radius"),
                "bind": path("radius"), "default": 15, "min": 0, "max": 60, "step": 1, "suffix": "px",
            },
            {
                "id": "heatmap_stroke", "type": "slider", "label": tr("border_width", "Border Width"),
                "bind": path("stroke"), "default": 1, "min": 0, "max": 10, "step": 1, "suffix": "px",
            },
            {
                "id": "heatmapShowStreak", "type": "toggle", "label": tr("show_streak_counter", "Show streak counter"),
                "bind": {"kind": "config", "key": "heatmapShowStreak"}, "default": True,
            },
            {
                "id": "heatmapShowMonths", "type": "toggle", "label": tr("show_month_labels", "Show month labels"),
                "bind": {"kind": "config", "key": "heatmapShowMonths"}, "default": True,
            },
            {
                "id": "heatmapShowWeekdays", "type": "toggle", "label": tr("show_weekday_labels", "Show weekday labels"),
                "bind": {"kind": "config", "key": "heatmapShowWeekdays"}, "default": True,
            },
            {
                "id": "heatmapShowWeekHeader", "type": "toggle", "label": tr("show_day_labels", "Show day labels"),
                "bind": {"kind": "config", "key": "heatmapShowWeekHeader"}, "default": True,
            },
            {
                "id": "heatmapParticlesAnimation", "type": "toggle",
                "label": "Particles Hetamap Animation",
                "bind": {"kind": "config", "key": "heatmapParticlesAnimation"}, "default": False,
            },
            {
                "id": "heatmapShape", "type": "icon", "label": tr("heatmap_shape_icon", "Heatmap Shape"),
                "advanced": False,
                "bind": {"kind": "config", "key": "heatmapShape"}, "default": "square.svg",
            },
            {
                "id": "heatmapStreakIcon", "type": "icon", "label": tr("heatmap_streak_icon", "Streak Icon"),
                "advanced": False,
                "bind": {"kind": "config", "key": "heatmapStreakIcon"}, "default": "system:fire.svg",
            },
            {
                "id": "heatmapStreakIconColor", "type": "color",
                "label": tr("heatmap_streak_icon_color", "Streak Icon Color"),
                "bind": {"kind": "config", "key": "heatmapStreakIconColor"}, "default": "#ff6b35",
            },
            {
                "id": "heatmapStreakIconZeroColor", "type": "color",
                "label": tr("heatmap_streak_icon_zero_color", "Streak Icon Color (0 days)"),
                "bind": {"kind": "config", "key": "heatmapStreakIconZeroColor"}, "default": "#8f8f8f",
            },
            _color_pair_field(
                # dynamic_field is a virtual, unbound flag (settings.js
                # stashes it into `values` right before this pair renders) —
                # neither Dynamic Mode nor Sync with Widgets is a single
                # plain boolean field this pair could bind to directly, since
                # which one applies depends on the sync toggle itself.
                "heatmap_color", tr("heatmap_shape_color", "Color"),
                "heatmap_color_light", "heatmap_color_dark", "heatmap_color_dynamic_virtual",
            ),
            _hidden_config_field("heatmap_color_light", ["colors", "light", "--heatmap-color"], config.DEFAULT_ACCENT_COLOR),
            _hidden_config_field("heatmap_color_dark", ["colors", "dark", "--heatmap-color"], config.DEFAULT_ACCENT_COLOR),
            _color_pair_field(
                "heatmap_color_zero", tr("heatmap_shape_zero_color", "Color (0 reviews)"),
                "heatmap_color_zero_light", "heatmap_color_zero_dark", "heatmap_color_dynamic_virtual",
            ),
            _hidden_config_field("heatmap_color_zero_light", ["colors", "light", "--heatmap-color-zero"], "#E6E6E6"),
            _hidden_config_field("heatmap_color_zero_dark", ["colors", "dark", "--heatmap-color-zero"], "#2A2A2A"),
            _color_pair_field(
                "heatmap_color_box_bg", tr("box_background", "Box Background"),
                "heatmap_color_box_bg_light", "heatmap_color_box_bg_dark", None,
            ),
            {"id": "heatmap_color_box_bg_light", "type": "hidden", "label": "",
             "bind": path("colors", "light", "box_bg"), "default": box_defaults["light"]},
            {"id": "heatmap_color_box_bg_dark", "type": "hidden", "label": "",
             "bind": path("colors", "dark", "box_bg"), "default": box_defaults["dark"]},
            _color_pair_field(
                "heatmap_color_box_border", tr("border_color", "Border Color"),
                "heatmap_color_box_border_light", "heatmap_color_box_border_dark", None,
            ),
            {"id": "heatmap_color_box_border_light", "type": "hidden", "label": "",
             "bind": path("colors", "light", "box_border"), "default": border_defaults["light"]},
            {"id": "heatmap_color_box_border_dark", "type": "hidden", "label": "",
             "bind": path("colors", "dark", "box_border"), "default": border_defaults["dark"]},
        ],
    )
    # The Heatmap card deliberately has identical controls in Simple and
    # Advanced modes, including its compact typography menu.
    section["mode_parity"] = True
    return _attach_compact_font_roles(
        section,
        ("heatmap_title", "heatmap_labels"),
        tr("heatmap_fonts", "Heatmap Fonts"),
        advanced_only=False,
        sync_label=tr("sync_with_widget_fonts", "Sync with Widget Fonts"),
    )


def _mainmenu_organize_section():
    """Organize Widgets: the drag-and-drop grid editor
    (settings/_widget_grid_v2.py + _widget_grid_core.py). Layout state is 4
    whole-object config fields the `widget_grid` section (web/settings.js)
    reads/writes directly — there's no per-field control for grid contents,
    only for the global column/row/alignment/size settings below it.

    The Menu Title fields ride along here because the title *is* one of the
    grid's widgets (`stats_title`). Its own title/font/size stay in the tile's
    compact context menu."""
    section = {
        "id": "mainmenu_organize",
        "title": tr("organize_widgets_section", "Organize Widgets"),
        "icon": "lucide-layout-dashboard.svg",
        "layout": "widget_grid",
        # Rendered as the compact appearance container between the grid toolbar
        # and the widget grid. Hidden light/dark companion fields remain
        # in this section so the regular settings store persists them.
        "compact_fields": [
            "onigiri_canvas_inset_effect_blur",
            "onigiri_canvas_inset_effect_opacity",
            "onigiri_canvas_inset_border_radius",
            "onigiri_canvas_inset_border_width",
            "widget_box_color",
            "widget_border_color",
        ],
        "fields": [
            {
                # Saved verbatim, exactly as the legacy dialog did: the word cap
                # belongs to the editor, and clamping again here would silently
                # truncate a longer title carried over from before the cap
                # (settings/_page_mainmenu.py:2149-2153).
                "id": "modern_menu_statsTitle",
                "type": "text",
                "label": tr("menu_title", "Menu Title"),
                "bind": {"kind": "col", "key": "modern_menu_statsTitle"},
                "default": config.DEFAULTS["statsTitle"],
            },
            {
                "id": "onigiri_font_dashboard_title",
                "type": "font",
                "advanced": True,
                "label": tr("font", "Font"),
                "bind": {"kind": "col", "key": "onigiri_font_dashboard_title"},
                "default": "sync",
                "options": [
                    {"value": "sync", "label": tr("sync_with_theme", "Sync with theme")},
                ] + _font_options(),
            },
            {
                "id": "onigiri_font_size_dashboard_title",
                "type": "number",
                "advanced": True,
                "label": tr("font_size", "Size"),
                "bind": {"kind": "col", "key": "onigiri_font_size_dashboard_title"},
                "default": _current_simple_font_size("subtle"),
                "min": 8,
                "max": 72,
                "step": 1,
                "suffix": "px",
            },
            {
                "id": "modern_menu_title_alignment", "type": "choice", "advanced": True,
                "label": tr("text_alignment", "Text Alignment"),
                "bind": {"kind": "col", "key": "modern_menu_title_alignment"},
                "default": "left",
                "options": [
                    {"value": "left", "label": tr("align_left", "Left")},
                    {"value": "center", "label": tr("align_center", "Center")},
                    {"value": "right", "label": tr("align_right", "Right")},
                ],
            },
            {
                "id": "modern_menu_title_background_enabled", "type": "toggle", "advanced": True,
                "label": tr("background", "Background"),
                "bind": {"kind": "col", "key": "modern_menu_title_background_enabled"},
                "default": False,
            },
            {
                "id": "modern_menu_title_sync_widgets", "type": "toggle", "advanced": True,
                "label": tr("menu_title_sync_widgets", "Sync appearance with widgets"),
                "bind": {"kind": "col", "key": "modern_menu_title_sync_widgets"},
                "default": False,
                "show_when": {"field": "modern_menu_title_background_enabled", "values": [True]},
            },
            {
                "id": "modern_menu_title_background_type", "type": "choice", "advanced": True,
                "label": tr("background_type", "Background Type"),
                "bind": {"kind": "col", "key": "modern_menu_title_background_type"},
                "default": "color",
                "show_when": {"all": [
                    {"field": "modern_menu_title_background_enabled", "values": [True]},
                    {"field": "modern_menu_title_sync_widgets", "values": [False]},
                ]},
                "options": [
                    {"value": "color", "label": tr("color", "Color")},
                    {"value": "image", "label": tr("image", "Image")},
                ],
            },
            {
                "id": "modern_menu_title_background_color", "type": "color", "advanced": True,
                "label": tr("color", "Color"),
                "bind": {"kind": "col", "key": "modern_menu_title_background_color"},
                "default": "#FFFFFF",
                "show_when": {"all": [
                    {"field": "modern_menu_title_background_enabled", "values": [True]},
                    {"field": "modern_menu_title_sync_widgets", "values": [False]},
                    {"field": "modern_menu_title_background_type", "values": ["color"]},
                ]},
            },
            _image_field(
                "modern_menu_title_background_image", "main_bg", tr("image", "Image"),
                advanced=True,
                show_when={"all": [
                    {"field": "modern_menu_title_background_enabled", "values": [True]},
                    {"field": "modern_menu_title_sync_widgets", "values": [False]},
                    {"field": "modern_menu_title_background_type", "values": ["image"]},
                ]},
            ),
            *[
                {
                    "id": f"modern_menu_title_background_{effect}", "type": "slider", "advanced": True,
                    "label": label,
                    "bind": {"kind": "col", "key": f"modern_menu_title_background_{effect}"},
                    "default": default, "min": 0, "max": maximum, "step": 1, "suffix": suffix,
                    "show_when": {"all": [
                        {"field": "modern_menu_title_background_enabled", "values": [True]},
                        {"field": "modern_menu_title_sync_widgets", "values": [False]},
                    ]},
                }
                for effect, label, default, maximum, suffix in (
                    ("opacity", tr("opacity", "Opacity"), 100, 100, "%"),
                    ("blur", tr("blur", "Blur"), 0, 40, "px"),
                )
            ],
            {
                # Presets make the common choices one click, while Custom
                # exposes the four existing per-edge values below.  Keeping
                # the old values means existing profiles and themes remain
                # fully compatible with the renderer.
                "id": "modern_menu_widget_layout",
                "type": "choice",
                "advanced": True,
                "label": tr("layout_items", "Layout Items"),
                "bind": {"kind": "col", "key": "modern_menu_widget_layout"},
                "default": "compressed",
                "options": [
                    {"value": "compressed", "label": tr("compressed", "Compressed")},
                    {"value": "spacious", "label": tr("spacious", "Spacious")},
                    {"value": "custom", "label": tr("custom", "Custom")},
                ],
                "cascade": {
                    "compressed": {
                        "modern_menu_widget_margin_top": 0,
                        "modern_menu_widget_margin_right": 0,
                        "modern_menu_widget_margin_bottom": 0,
                        "modern_menu_widget_margin_left": 0,
                    },
                    "spacious": {
                        "modern_menu_widget_margin_top": 24,
                        "modern_menu_widget_margin_right": 24,
                        "modern_menu_widget_margin_bottom": 24,
                        "modern_menu_widget_margin_left": 24,
                    },
                },
            },
            *[
                {
                    "id": f"modern_menu_widget_margin_{edge}",
                    "type": "number",
                    "advanced": True,
                    "label": tr(edge, edge.title()),
                    "bind": {"kind": "col", "key": f"modern_menu_widget_margin_{edge}"},
                    "default": 0,
                    "min": 0,
                    "max": 240,
                    "step": 1,
                    "suffix": "px",
                    "show_when": {
                        "field": "modern_menu_widget_layout",
                        "values": ["custom"],
                    },
                }
                for edge in ("top", "right", "bottom", "left")
            ],
            {
                # Automatic keeps the distance between the widget grid and the
                # sidebar equal to the distance to the outer window border.
                # Manual restores the explicit distance slider below.
                "id": "modern_menu_sidebar_widget_gap_mode",
                "type": "choice",
                "advanced": True,
                "label": tr("sidebar_gap", "Sidebar Gap"),
                "desc": tr(
                    "sidebar_gap_mode_desc",
                    "Keep the spacing between the sidebar and the window border equal automatically, or set a manual gap.",
                ),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_widget_gap_mode"},
                "default": "auto",
                "options": [
                    {"value": "auto", "label": tr("sidebar_gap_auto", "Automatic")},
                    {"value": "manual", "label": tr("sidebar_gap_manual", "Manual")},
                ],
                "show_when": {
                    "field": "modern_menu_sidebar_position",
                    "values": ["left", "right"],
                },
            },
            {
                # Manual pixel offset added between the sidebar and widgets when
                # the user switches Sidebar Gap from Automatic to Manual.
                "id": "modern_menu_sidebar_widget_gap",
                "type": "slider",
                "advanced": True,
                "label": tr("sidebar_gap_manual_label", "Manual Gap"),
                "desc": tr(
                    "sidebar_gap_desc",
                    "Move widgets nearer to or farther from the sidebar.",
                ),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_widget_gap"},
                "default": 0,
                "min": 0,
                "max": 240,
                "step": 1,
                "suffix": "px",
                "show_when": {"all": [
                    {
                        "field": "modern_menu_sidebar_position",
                        "values": ["left", "right"],
                    },
                    {
                        "field": "modern_menu_sidebar_widget_gap_mode",
                        "values": ["manual"],
                    },
                ]},
            },
        ] + _widget_effect_fields() + [
            {
                "id": "onigiriWidgetLayout", "type": "hidden", "label": "",
                "bind": {"kind": "config", "key": "onigiriWidgetLayout"},
                "default": {"grid": {}, "archive": {}, "column_count": 4, "grid_width": 250,
                            "grid_alignment": "center", "widget_height": 150},
            },
            {
                "id": "externalWidgetLayout", "type": "hidden", "label": "",
                "bind": {"kind": "config", "key": "externalWidgetLayout"},
                "default": {"grid": {}, "archive": {}},
            },
            {
                "id": "externalWidgetIdentity", "type": "hidden", "label": "",
                "bind": {"kind": "config", "key": "externalWidgetIdentity"},
                "default": {},
            },
            {
                "id": "unifiedGridRows", "type": "hidden", "label": "",
                "bind": {"kind": "config", "key": "unifiedGridRows"},
                "default": 6,
            },
        ],
    }
    # Widget Fonts stays beside the grid it affects in both modes.
    return _attach_compact_font_roles(
        section,
        ("widget_title", "widget_small"),
        tr("widget_fonts", "Widget Fonts"),
    )


def _theme_color_pair(field_id, label, token, light_default, dark_default,
                      theme_mode_field=None, **extra):
    """One row for `colors.light[token]` + `colors.dark[token]`.

    The two real keys stay as `hidden` fields exactly like `_color_pair_field`'s
    docstring describes, so every existing reader keeps finding them where it
    always did. Without an explicit `theme_mode_field` the pair gets its own
    registered one (default "separate", i.e. both slots always visible) — a
    plain page has no grouped Dynamic-mode switch to drive a shared key, and an
    unregistered theme-mode field would fail to persist when a slot is split."""
    mode_field = theme_mode_field or f"{field_id}_theme_mode"
    fields = [
        _color_pair_field(
            field_id, label, f"{field_id}_light", f"{field_id}_dark", None,
            theme_mode_field=mode_field, **extra,
        ),
        _hidden_config_field(f"{field_id}_light", ["colors", "light", token], light_default),
        _hidden_config_field(f"{field_id}_dark", ["colors", "dark", token], dark_default),
    ]
    if theme_mode_field is None:
        fields.append(_hidden_config_field(mode_field, [mode_field], "separate"))
    return fields


def _single_color_slot(field_id, label, bind, default, **extra):
    """A colour that is one value for both themes, rendered as the same slot the
    light/dark pairs use instead of the smaller `color` chip.

    Declaring no light/dark companions is what marks it single —
    `renderColorPair` then reads and writes this field's own key (settings.js's
    `single` branch). Used for the marker colours and the heatmap streak icon
    colours, which sat on the Gallery page looking unlike every colour beside
    them."""
    field = {
        "id": field_id,
        "type": "color_pair",
        "label": label,
        "bind": bind,
        "default": default,
    }
    field.update(extra)
    return field


def _key_color_pair(field_id, label, light_key, dark_key, light_default, dark_default,
                    theme_mode_field=None, **extra):
    """Like `_theme_color_pair`, but for a setting stored as two flat config
    keys (`onigiri_reviewer_btn_again_bg_light` / `…_dark`) rather than as one
    token under `colors`."""
    mode_field = theme_mode_field or f"{field_id}_theme_mode"
    fields = [
        _color_pair_field(
            field_id, label, f"{field_id}_light", f"{field_id}_dark", None,
            theme_mode_field=mode_field, **extra,
        ),
        _hidden_config_field(f"{field_id}_light", [light_key], light_default),
        _hidden_config_field(f"{field_id}_dark", [dark_key], dark_default),
    ]
    if theme_mode_field is None:
        fields.append(_hidden_config_field(mode_field, [mode_field], "separate"))
    return fields


# ── Sidebar ───────────────────────────────────────────────────────────────────
#
# Ported from settings/_page_sidebar.py (+ the sidebar halves of _infra.py and
# _page_backgrounds.py), which between them ran to ~2,600 lines of Qt builders
# for what is four groups of settings: the sidebar frame's own background, the
# action buttons, the deck list, and the four favourite markers.

# The action buttons that sit on the sidebar, in the order the legacy reorder
# list offered them (settings/_legacy.py's ACTION_BUTTON_ORDER_IDS).
# "profile" is deliberately absent: it lives in `sidebarButtonLayout` but is not
# an action button, so the order editor carries it through untouched.
SIDEBAR_ACTION_BUTTONS = (
    ("add", "add_card", "Add", "add-card.svg"),
    ("browse", "browse", "Browse", "browse.svg"),
    ("stats", "stats", "Stats", "stats.svg"),
    ("sync", "sync", "Sync", "sync.svg"),
    ("settings", "settings", "Settings", "settings.svg"),
    ("gamification", "gamification", "Gamification", "gamepad.svg"),
    ("more", "more", "More", "more.svg"),
)

# Entries that can live inside the "More" menu or directly on the sidebar
# (settings/_legacy.py's ACTION_BUTTON_MORE_CHILDREN).
SIDEBAR_MORE_BUTTONS = (
    ("get_shared", "get_shared", "Get Shared", "get_shared.svg"),
    ("create_deck", "create_deck", "Create Deck", "add-deck.svg"),
    ("import_file", "import_file", "Import File", "import_file.svg"),
)

READY_TO_GO_BUTTONS = (
    ("inbox", "Inbox", "lucide-inbox.svg"),
    ("warm_up", "Warm up", "lucide-flame.svg"),
    ("today", "Today", "lucide-calendar-check.svg"),
    ("cool_down", "Cool-Down", "lucide-droplet.svg"),
)

SIDEBAR_SECTIONS = (
    ("profile", "Profile", "person.svg"),
    ("actions", "Actions", "organise.svg"),
    ("ready_to_go", "Ready to go", "bolt.svg"),
    ("decks", "Decks", "folder.svg"),
)

# Deck-list glyphs the legacy page let the user swap (its
# `deck_icons_to_configure` map), with the default each one falls back to
# (constants.ICON_DEFAULTS).
SIDEBAR_DECK_ICONS = (
    ("folder", "folder_icon", "Folder", "folder.svg"),
    ("deck", "deck_icon", "Deck", "deck.svg"),
    ("subdeck", "subdeck_icon", "Subdeck", "subdeck.svg"),
    ("filtered_deck", "filtered_deck_icon", "Filtered Deck", "filtered-deck.svg"),
    ("options", "options_icon", "Options", "options.svg"),
    ("collapse_closed", "collapse_icon", "Collapse", "right.svg"),
    ("collapse_open", "expand_icon", "Expand", "down.svg"),
)

MARKER_DEFINITIONS = (
    ("red", "#FF4B4B"),
    ("blue", "#4488FF"),
    ("green", "#44BB66"),
    ("yellow", "#FFB800"),
)


def _icon_field(field_id, label, default, **extra):
    """An icon slot backed by the icon popover. `default` is the fallback glyph
    written as a "system:<file>" reference, which every reader already resolves
    (patcher.py:4619, onigiri_renderer.py:1102)."""
    field = {
        "id": field_id,
        "type": "icon",
        "label": label,
        "bind": {"kind": "col", "key": field_id},
        "default": default,
    }
    field.update(extra)
    return field


def _icon_tint_fields(field_id, fallback_light, fallback_dark):
    """Independent tint slots; the light slot keeps the legacy storage key."""
    light = _hidden_field(field_id + "_light")
    light["bind"]["key"] = field_id
    light["bind"]["preserve_key"] = field_id + "_dark"
    dark = _hidden_field(field_id + "_dark")
    dark["bind"]["fallback_key"] = field_id
    return [
        _color_pair_field(
            field_id, tr("icon_color", "Icon Color"),
            light["id"], dark["id"], None, always_split=True,
            fallback_light=fallback_light, fallback_dark=fallback_dark,
        ),
        light,
        dark,
    ]


# The sidebar card is really two cards in one: a custom background (its own
# colour/picture/effect) or the main menu's background seen through a tint. Every
# row belongs to exactly one of them, so both conditions are named once here
# rather than repeated inline a dozen times.
_SIDEBAR_CUSTOM = {"field": "modern_menu_sidebar_bg_mode", "values": ["independent"]}
_SIDEBAR_MAIN = {"field": "modern_menu_sidebar_bg_mode", "values": ["main"]}


def _sidebar_background_section():
    """Sidebar layout and appearance. The persisted "custom" source is labelled
    Match Widgets and inherits its full surface; "main" is the Custom overlay.
    Keep legacy keys dormant and hide their controls while matching."""
    layout_fields = _sidebar_layout_fields()
    section = _designer_preview_section(
        "sidebar_background",
        "sidebar_background",
        title=tr("sidebar_customization", "Sidebar Customization"),
        icon="lucide-panel-left.svg",
        dynamic_keys=[
            "modern_menu_sidebar_bg_color_theme_mode",
            "modern_menu_sidebar_bg_image_theme_mode",
            # Deck colours use the Sidebar frame's light/dark policy. Keeping
            # their mode here makes this the Sidebar page's single Dynamic
            # mode control instead of surfacing a second switch in Decks.
            "onigiri_sidebar_deck_colors_theme_mode",
        ],
        sync_toggle_id="modern_menu_sidebar_sync_box_effect",
        sync_hidden_fields=[
            "modern_menu_sidebar_bg_type",
            "modern_menu_sidebar_sync_box_effect",
            "modern_menu_sidebar_bg_color",
            "modern_menu_sidebar_bg_image",
            "modern_menu_sidebar_bg_blur",
            "modern_menu_sidebar_bg_opacity",
            "modern_menu_sidebar_border_custom",
            "modern_menu_sidebar_radius",
            "modern_menu_sidebar_stroke",
        ],
        stage_side=True,
        # Order matters here: `stage_side` renders one column in schema order, so
        # this list *is* the layout — the four things that decide what the
        # sidebar is, then what fills it, then the effect and geometry sliders.
        fields=[
            {
                "id": "modern_menu_sidebar_position",
                "type": "choice",
                "label": tr("sidebar_position", "Sidebar position"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_position"},
                "default": "left",
                "options": [
                    {"value": "left", "label": tr("sidebar_position_left_short", "Left")},
                    {"value": "center", "label": tr("sidebar_position_center_short", "Center")},
                    {"value": "right", "label": tr("sidebar_position_right_short", "Right")},
                ],
            },
            {
                "id": "modern_menu_sidebar_width_pinned",
                "type": "toggle",
                "label": tr("pin_sidebar_width", "Pin sidebar width"),
                "desc": tr(
                    "pin_sidebar_width_desc",
                    "Keep the sidebar at a chosen width and disable edge resizing.",
                ),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_width_pinned"},
                "default": False,
                # The width value is shared with the edge-resize handler. Do
                # not leave a previously pinned width behind when pinning is
                # disabled: restore the normal sidebar size in the same
                # auto-save patch as the toggle change.
                "cascade": {
                    "off": {"modern_menu_sidebar_width": 600},
                },
            },
            {
                "id": "modern_menu_sidebar_width",
                "type": "number",
                "label": tr("sidebar_width", "Sidebar width"),
                "desc": tr(
                    "sidebar_width_desc",
                    "Choose a width from 320 to 1,200 px.",
                ),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_width"},
                "default": 600,
                "min": 320,
                "max": 1200,
                "step": 1,
                "suffix": "px",
                "show_when": {
                    "field": "modern_menu_sidebar_width_pinned",
                    "values": [True],
                },
            },
            {
                "id": "modern_menu_hide_profile_bar",
                "type": "toggle",
                "label": tr("hide_profile_sidebar", "Hide profile on sidebar"),
                "bind": {"kind": "col", "key": "modern_menu_hide_profile_bar"},
                "default": False,
            },
            {
                "id": "modern_menu_sidebar_section_layout",
                "type": "button_order",
                "label": tr("sidebar_section_order", "Sidebar section order"),
                "desc": tr(
                    "sidebar_section_order_desc",
                    "Drag the sections into their preferred top-to-bottom order.",
                ),
                "bind": {
                    "kind": "col",
                    "key": "modern_menu_sidebar_section_layout",
                },
                "default": {
                    "visible": ["profile", "actions", "ready_to_go", "decks"],
                    "archived": [],
                },
                "allow_archive": False,
                "advanced": False,
                "options": [
                    {"value": key, "label": label, "icon": icon}
                    for key, label, icon in SIDEBAR_SECTIONS
                ],
            },
            {
                # `modern_menu_sidebar_bg_mode` and `modern_menu_sidebar_bg_type`
                # are two different keys in the collection config: the first
                # decides where the fill comes from; the second describes an
                # independent fill. Preserve the stored "custom" value as
                # Match Widgets and "main" as Match Main Menu. The new
                # "independent" value restores custom images without changing
                # the appearance of existing saved selections.
                "id": "modern_menu_sidebar_bg_mode",
                "type": "choice",
                "label": tr("sidebar_bg_source", "Background Source"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_bg_mode"},
                "default": "custom",
                "options": [
                    {"value": "custom", "label": tr("match_widgets", "Match Widgets")},
                    {"value": "main", "label": tr("match_main_menu", "Match Main Menu")},
                    {"value": "independent", "label": tr("custom", "Custom")},
                ],
            },
            {
                "id": "modern_menu_sidebar_bg_type",
                "type": "choice",
                "label": tr("bg_mode", "Background Mode"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_bg_type"},
                "default": "color",
                "show_when": _SIDEBAR_CUSTOM,
                "options": [
                    {"value": "image", "label": tr("image", "Image")},
                    {"value": "image_color", "label": tr("image", "Image") + " + " + tr("color", "Color")},
                    {"value": "color", "label": tr("color_only", "Color only")},
                    {"value": "accent", "label": tr("accent_color", "Accent")},
                ],
            },
            {
                "id": "modern_menu_sidebar_sync_box_effect",
                "type": "toggle",
                "label": tr("sync_with_widgets", "Sync with widgets"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_sync_box_effect"},
                "default": True,
                "show_when": _SIDEBAR_CUSTOM,
            },
            _color_pair_field(
                "modern_menu_sidebar_bg_color",
                tr("color", "Color"),
                "modern_menu_sidebar_bg_color_light",
                "modern_menu_sidebar_bg_color_dark",
                None,
                theme_mode_field="modern_menu_sidebar_bg_color_theme_mode",
                show_when={"all": [_SIDEBAR_CUSTOM,
                                   {"field": "modern_menu_sidebar_bg_type",
                                    "values": ["color", "image_color"]}]},
            ),
            _hidden_field(
                "modern_menu_sidebar_bg_color_light",
                config.DEFAULTS["colors"]["light"]["--profile-page-bg"],
            ),
            _hidden_field(
                "modern_menu_sidebar_bg_color_dark",
                config.DEFAULTS["colors"]["dark"]["--profile-page-bg"],
            ),
            _hidden_field("modern_menu_sidebar_bg_color_theme_mode", "separate"),
            _image_field(
                "modern_menu_sidebar_bg_image",
                "sidebar_bg",
                tr("select_bg_image", "Background Image"),
                light_field="modern_menu_sidebar_bg_image_light",
                dark_field="modern_menu_sidebar_bg_image_dark",
                theme_mode_field="modern_menu_sidebar_bg_image_theme_mode",
                empty_label=tr("none_default", "Default"),
                show_when={"all": [_SIDEBAR_CUSTOM,
                                   {"field": "modern_menu_sidebar_bg_type",
                                    "values": ["image", "image_color"]}]},
            ),
            _hidden_field("modern_menu_sidebar_bg_image_light"),
            _hidden_field("modern_menu_sidebar_bg_image_dark"),
            _hidden_field("modern_menu_sidebar_bg_image_theme_mode", "separate"),
            # ── Match Main Menu ───────────────────────────────────────────────
            # The main menu's own background shows through the sidebar; these
            # decide what is laid over it. patcher.py reads them only while
            # `modern_menu_sidebar_bg_mode` is "main".
            {
                "id": "onigiri_sidebar_main_bg_effect_mode",
                "type": "choice",
                "label": tr("effect", "Effect"),
                "bind": {"kind": "col", "key": "onigiri_sidebar_main_bg_effect_mode"},
                "default": "opaque",
                "show_when": _SIDEBAR_MAIN,
                "options": [
                    {"value": "opaque", "label": tr("color_overlay", "Color overlay")},
                    {"value": "glassmorphism", "label": tr("glassmorphism", "Glassmorphism")},
                ],
            },
            {
                "id": "onigiri_sidebar_main_bg_effect_intensity",
                "type": "slider",
                "label": tr("effect_intensity", "Effect Intensity"),
                "bind": {"kind": "col", "key": "onigiri_sidebar_main_bg_effect_intensity"},
                "default": 50, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": {"all": [_SIDEBAR_MAIN,
                                      {"field": "onigiri_sidebar_main_bg_effect_mode",
                                       "values": ["glassmorphism"]}]},
            },
            _color_pair_field(
                "onigiri_sidebar_opaque_tint_color",
                tr("overlay_color", "Overlay Color"),
                "onigiri_sidebar_opaque_tint_color_light",
                "onigiri_sidebar_opaque_tint_color_dark",
                None,
                show_when={"all": [_SIDEBAR_MAIN,
                                   {"field": "onigiri_sidebar_main_bg_effect_mode",
                                    "values": ["opaque"]}]},
            ),
            _hidden_field("onigiri_sidebar_opaque_tint_color_light", "#FFFFFF"),
            _hidden_field("onigiri_sidebar_opaque_tint_color_dark", "#1D1D1D"),
            _hidden_field("onigiri_sidebar_opaque_tint_color_theme_mode", "separate"),
            {
                "id": "onigiri_sidebar_opaque_tint_intensity",
                "type": "slider",
                "label": tr("overlay_intensity", "Overlay Intensity"),
                "bind": {"kind": "col", "key": "onigiri_sidebar_opaque_tint_intensity"},
                "default": 30, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": {"all": [_SIDEBAR_MAIN,
                                      {"field": "onigiri_sidebar_main_bg_effect_mode",
                                       "values": ["opaque"]}]},
            },
            # Legacy zeroed this on every save through the designer: it is a
            # leftover of the pre-designer page, and a stale value would make
            # the frame semi-transparent behind the user's back. The `sidebar`
            # post-save hook keeps doing exactly that.
            _hidden_field("modern_menu_sidebar_bg_transparency", 0),
            {
                "id": "modern_menu_sidebar_bg_blur",
                "type": "slider",
                "label": tr("blur_intensity", "Blur Intensity"),
                # A flat fill has nothing to blur, so the slider goes away
                # instead of sitting there doing nothing. patcher.py reads both
                # of these only inside its `sidebar_mode == 'custom'` branch.
                "show_when": {"all": [_SIDEBAR_CUSTOM,
                                      {"field": "modern_menu_sidebar_bg_type",
                                       "values": ["image", "image_color"]}]},
                "bind": {"kind": "col", "key": "modern_menu_sidebar_bg_blur"},
                "default": 0, "min": 0, "max": 100, "step": 1, "suffix": "%",
            },
            {
                "id": "modern_menu_sidebar_bg_opacity",
                "type": "slider",
                "label": tr("opacity", "Opacity"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_bg_opacity"},
                "default": 100, "min": 0, "max": 100, "step": 1, "suffix": "%",
                "show_when": _SIDEBAR_CUSTOM,
            },
            {
                "id": "modern_menu_sidebar_border_custom",
                "type": "toggle",
                "label": tr("sidebar_border_custom", "Customize sidebar border"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_border_custom"},
                "default": False,
                "description": tr(
                    "sidebar_border_custom_desc",
                    "Set the sidebar border independently of synced widget styling.",
                ),
            },
            {
                "id": "modern_menu_sidebar_radius",
                "type": "number",
                "show_when": {"any": [
                    {"field": "modern_menu_sidebar_border_custom", "values": [True]},
                    {"field": "modern_menu_sidebar_sync_box_effect", "values": [False]},
                ]},
                "label": tr("border_radius", "Border Radius"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_radius"},
                "default": 15, "min": 0, "max": 60, "step": 1, "suffix": "px",
            },
            {
                "id": "modern_menu_sidebar_stroke",
                "type": "number",
                "show_when": {"any": [
                    {"field": "modern_menu_sidebar_border_custom", "values": [True]},
                    {"field": "modern_menu_sidebar_sync_box_effect", "values": [False]},
                ]},
                "label": tr("border_width", "Border Width"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_stroke"},
                "default": 1, "min": 0, "max": 10, "step": 1, "suffix": "px",
            },
            {
                "id": "modern_menu_sidebar_margin",
                "type": "slider",
                "label": tr("margin", "Margin"),
                "bind": {"kind": "col", "key": "modern_menu_sidebar_margin"},
                "default": 10, "min": 0, "max": 48, "step": 1, "suffix": "px",
            },
        ] + layout_fields,
        subsections=[
            {
                "id": "sidebar_border",
                "title": tr("sidebar_border", "Sidebar Border"),
                "fields": [
                    "modern_menu_sidebar_border_custom",
                    "modern_menu_sidebar_radius",
                    "modern_menu_sidebar_stroke",
                ],
            },
            {
                "id": "sidebar_item_layout",
                "title": tr("layout_sidebar_items", "Layout · Sidebar Items"),
                "fields": ["modern_menu_sidebar_item_layout"] + [
                    f"modern_menu_sidebar_item_margin_{edge}"
                    for edge in ("top", "right", "bottom", "left")
                ],
            },
        ],
    )
    return _attach_compact_font_roles(
        section,
        ("profile_name", "sidebar_small"),
        tr("sidebar_fonts", "Sidebar Fonts"),
        field_roles=("sidebar_small",),
    )


def _sidebar_layout_fields():
    """Sidebar-item spacing presets and their custom per-edge fallback."""
    fields = [{
        "id": "modern_menu_sidebar_item_layout",
        "type": "choice",
        "label": tr("layout_items", "Layout Items"),
        "bind": {"kind": "col", "key": "modern_menu_sidebar_item_layout"},
        "default": "compressed",
        "options": [
            {"value": "compressed", "label": tr("compressed", "Compressed")},
            {"value": "spacious", "label": tr("spacious", "Spacious")},
            {"value": "custom", "label": tr("custom", "Custom")},
        ],
        "cascade": {
            "compressed": {
                "modern_menu_sidebar_item_margin_top": 0,
                "modern_menu_sidebar_item_margin_right": 0,
                "modern_menu_sidebar_item_margin_bottom": 0,
                "modern_menu_sidebar_item_margin_left": 0,
            },
            "spacious": {
                "modern_menu_sidebar_item_margin_top": 12,
                "modern_menu_sidebar_item_margin_right": 12,
                "modern_menu_sidebar_item_margin_bottom": 12,
                "modern_menu_sidebar_item_margin_left": 12,
            },
        },
    }]

    def edge_fields(prefix, defaults):
        for edge, default in zip(("top", "right", "bottom", "left"), defaults):
            fields.append({
                "id": f"{prefix}_{edge}",
                "type": "number",
                "label": tr(edge, edge.title()),
                "bind": {"kind": "col", "key": f"{prefix}_{edge}"},
                "default": default,
                "min": 0,
                "max": 96,
                "step": 1,
                "suffix": "px",
                "show_when": {
                    "field": "modern_menu_sidebar_item_layout",
                    "values": ["custom"],
                },
            })

    edge_fields(
        "modern_menu_sidebar_item_margin",
        (0, 0, 5, 0),
    )
    return fields


def _advanced_font_role(role, sync_label=None):
    """Build one component font card, inheriting its Simple role defaults."""
    spec = next(item for item in ADVANCED_FONT_ROLES if item[0] == role)
    role, label_key, fallback, fallback_role = spec
    sync_option = [{
        "value": "sync",
        "label": sync_label or tr("sync_with_theme", "Sync with theme"),
    }]
    size = COMPONENT_FONT_SIZE_DEFAULTS.get(
        role,
        _current_simple_font_size(fallback_role),
    )
    return {
        "id": f"font_{role}",
        "title": tr(label_key, fallback),
        "role_key": role,
        "fallback_role_key": fallback_role,
        "fields": [{
            "id": f"onigiri_font_{role}",
            "type": "font",
            "advanced": True,
            "label": tr("font", "Font"),
            "bind": {"kind": "col", "key": f"onigiri_font_{role}"},
            "default": "sync",
            "options": sync_option + _font_options(),
        }, {
            "id": f"onigiri_font_size_{role}",
            "type": "number",
            "advanced": True,
            "label": tr("font_size", "Size"),
            "bind": {"kind": "col", "key": f"onigiri_font_size_{role}"},
            "default": size,
            "min": 8,
            "max": 72,
            "step": 1,
            "suffix": "px",
            "reset_to": size,
        }],
    }


def _advanced_typography_section(section_id, roles, title=None, icon="text.svg"):
    """Group component font cards into one Advanced-only page tab."""
    cards = [_advanced_font_role(role) for role in roles]
    return {
        "id": section_id,
        "title": title or tr("typography", "Typography"),
        "icon": icon,
        "layout": "font_roles",
        "advanced_only": True,
        "font_roles": [{
            "id": card["id"],
            "title": card["title"],
            "role_key": card["role_key"],
            "fallback_role_key": card["fallback_role_key"],
            "field_ids": [field["id"] for field in card["fields"]],
        } for card in cards],
        "fields": [field for card in cards for field in card["fields"]],
    }


def _attach_compact_font_roles(section, roles, label, advanced_only=True,
                               sync_label=None, field_roles=None):
    """Attach font-role data to a designer card's compact typography menu."""
    cards = [_advanced_font_role(role, sync_label=sync_label) for role in roles]
    field_roles = set(roles if field_roles is None else field_roles)
    if not advanced_only:
        for card in cards:
            for field in card["fields"]:
                field.pop("advanced", None)
    section["font_menu_label"] = label
    section["font_roles"] = [{
        "id": card["id"],
        "title": card["title"],
        "role_key": card["role_key"],
        "fallback_role_key": card["fallback_role_key"],
        "field_ids": [field["id"] for field in card["fields"]],
    } for card in cards]
    section.setdefault("fields", []).extend(
        field for card in cards if card["role_key"] in field_roles
        for field in card["fields"]
    )
    return section


def _sidebar_actions_section():
    """Action Button Customization (settings/_infra.py:683-828). The 3-zone
    drag/drop editor plus the per-button icon cards become one `button_order`
    field (the visible/archived split, reorderable) plus one icon slot per
    button — each carrying its own tint as an icon-popover companion, which is
    where the legacy right-click "customize" menu put it."""
    fields = [
        {
            "id": "sidebarActionsMode",
            "type": "choice",
            "label": tr("action_buttons_position_label", "Action Buttons Position"),
            "bind": {"kind": "config", "key": "sidebarActionsMode"},
            "default": "list",
            "options": [
                {"value": "list", "label": tr("list_default_short", "List")},
                {"value": "collapsed", "label": tr("collapsed_toolbar_short", "Collapsed")},
                {"value": "archived", "label": tr("archived_hidden_short", "Hidden")},
            ],
        },
        {
            "id": "modern_menu_icon_size_action_button",
            "type": "slider",
            "label": tr("action_button_icons", "Action button icons"),
            "bind": {"kind": "col", "key": "modern_menu_icon_size_action_button"},
            "default": 14, "min": 8, "max": 40, "step": 1, "suffix": "px",
        },
        _icon_field(
            "modern_menu_icon_header_search",
            tr("search_icon", "Search icon"),
            "system:search.svg",
            icon_group="deck_header",
            icon_group_title=tr("deck_header_icons", "Deck-list header icons"),
            show_when={"field": "sidebarActionsMode", "values": ["archived"]},
        ),
        _icon_field(
            "modern_menu_icon_header_sort",
            tr("sort_icon", "Sort icon"),
            "system:sort_default.svg",
            icon_group="deck_header",
            icon_group_title=tr("deck_header_icons", "Deck-list header icons"),
            show_when={"field": "sidebarActionsMode", "values": ["archived"]},
        ),
        _icon_field(
            "modern_menu_icon_header_home",
            tr("home_icon", "Home icon"),
            "system:home.svg",
            icon_group="deck_header",
            icon_group_title=tr("deck_header_icons", "Deck-list header icons"),
            show_when={"field": "sidebarActionsMode", "values": ["archived"]},
        ),
        {
            "id": "sidebarAddDashed",
            "type": "toggle",
            "label": tr("add_button_dashed_label", "Dashed outline on Add"),
            "bind": {"kind": "config", "key": "sidebarAddDashed"},
            "default": False,
            "show_when": {"field": "sidebarActionsMode", "values": ["list", "collapsed"]},
        },
        {
            # The whole layout object, edited as one control: drag to reorder,
            # click the eye to archive. Entries this dialog does not know about
            # (the "profile" pill, sidebar-API buttons from other add-ons) are
            # carried through untouched — see renderButtonOrder in settings.js.
            "id": "sidebarButtonLayout",
            "type": "button_order",
            "label": tr("organize_action_buttons", "Organize Action Buttons"),
            # Its own string rather than the legacy page's
            # `action_buttons_reorder_help_v2`, which describes a right-click
            # menu this editor does not have.
            "desc": tr(
                "settings_web_button_order_help",
                "Drag buttons between Outside More, More, and Archived.",
            ),
            "bind": {"kind": "config", "key": "sidebarButtonLayout"},
            "default": {
                "visible": ["profile", "add", "browse", "stats", "sync", "settings",
                            "gamification", "more"],
                "more": ["get_shared", "create_deck", "import_file"],
                "archived": [],
            },
            # The generic order editor grows a third drop bucket for actions
            # that should remain under the More disclosure.
            "more_bucket": True,
            "options": [
                {"value": key, "label": tr(string_key, fallback), "icon": icon}
                for key, string_key, fallback, icon in (
                    SIDEBAR_ACTION_BUTTONS + SIDEBAR_MORE_BUTTONS
                )
            ],
            "show_when": {"field": "sidebarActionsMode", "values": ["list", "collapsed"]},
        },
    ]
    # Icons first, then their tints: the deck's column balancer reads the field
    # list as contiguous runs of one type (see rebalanceDeck in settings.js), so
    # interleaving icon/colour/icon/colour would break the icon grid into ten
    # separate one-tile blocks.
    all_buttons = SIDEBAR_ACTION_BUTTONS + SIDEBAR_MORE_BUTTONS
    for key, string_key, fallback, icon in all_buttons:
        fields.append(_icon_field(
            f"modern_menu_icon_{key}", tr(string_key, fallback), f"system:{icon}",
            icon_group="action_buttons",
            icon_group_title=tr("action_button_icon_group", "Action Button icons"),
        ))
    for key, _string_key, _fallback, _icon in all_buttons:
        fields.extend(_icon_tint_fields(
            f"modern_menu_icon_color_{key}",
            "sb_icon_color_light", "sb_icon_color_dark",
        ))
    section = _designer_preview_section(
        "sidebar_actions",
        "sidebar_actions",
        title=tr("settings_web_tab_action_buttons", "Action Buttons"),
        icon="lucide-mouse-pointer-2.svg",
        stage_side=True,
        fields=fields,
    )
    section = _attach_compact_font_roles(
        section,
        ("action_buttons",),
        tr("action_button_fonts", "Action Button Fonts"),
    )
    # This page, including its compact typography controls, is shared by both modes.
    section["mode_parity"] = True
    return section


def _sidebar_ready_section():
    """Appearance controls for Classic's collection-wide study shortcuts."""
    ready_enabled_cond = {
        "field": "modern_menu_ready_enabled",
        "values": [True],
    }
    fields = [
        {
            "id": "modern_menu_ready_enabled",
            "type": "toggle",
            "label": tr("enable_ready_to_go", "Enable Ready to Go"),
            "desc": tr(
                "enable_ready_to_go_desc",
                "Turn Ready to Go on or off completely (removes the sidebar section, header icon, and widget).",
            ),
            "bind": {
                "kind": "col",
                "key": "modern_menu_ready_enabled",
            },
            "default": True,
            "advanced": False,
        },
        {
            "id": "modern_menu_ready_layout_mode",
            "type": "choice",
            "label": tr("ready_layout", "Ready to Go Layout"),
            "desc": tr(
                "ready_layout_desc",
                "Show labeled actions, four compact icons, or hide the sidebar section behind a header icon.",
            ),
            "bind": {
                "kind": "col",
                "key": "modern_menu_ready_layout_mode",
            },
            "default": "list",
            "options": [
                {"value": "list", "label": tr("list_default_short", "List")},
                {
                    "value": "collapsed",
                    "label": tr("collapsed_toolbar_short", "Collapsed"),
                },
                {"value": "hidden", "label": tr("hidden", "Hidden")},
            ],
        },
        _icon_field(
            "modern_menu_icon_ready_section",
            tr("ready_section_icon", "Ready To Go section icon"),
            "system:lucide-zap.svg",
            icon_group="ready_header",
            icon_group_title=tr("ready_header_icon_group", "Ready To Go header icon"),
            show_when={"field": "modern_menu_ready_layout_mode", "values": ["hidden"]},
        ),
        {
            "id": "modern_menu_ready_show_title",
            "type": "toggle",
            "label": tr("show_ready_title", "Show Ready to Go title"),
            "desc": tr(
                "show_ready_title_desc",
                "Show or hide the heading above the Ready to Go actions.",
            ),
            "bind": {"kind": "col", "key": "modern_menu_ready_show_title"},
            "default": True,
            "advanced": False,
        },
        {
            "id": "modern_menu_ready_title",
            "type": "text",
            "label": tr("section_title", "Section title"),
            "bind": {"kind": "col", "key": "modern_menu_ready_title"},
            "default": "Ready to go",
            "show_when": {
                "field": "modern_menu_ready_show_title",
                "values": [True],
            },
        },
        {
            "id": "modern_menu_ready_icon_size",
            "type": "slider",
            "label": tr("icon_size", "Icon size"),
            "bind": {"kind": "col", "key": "modern_menu_ready_icon_size"},
            "default": 16, "min": 8, "max": 40, "step": 1, "suffix": "px",
        },
        {
            "id": "modern_menu_ready_gap",
            "type": "slider",
            "label": tr("button_gap", "Button gap"),
            "bind": {"kind": "col", "key": "modern_menu_ready_gap"},
            "default": 6, "min": 0, "max": 24, "step": 1, "suffix": "px",
        },
        {
            "id": "modern_menu_ready_radius",
            "type": "number",
            "label": tr("button_radius", "Button radius"),
            "bind": {"kind": "col", "key": "modern_menu_ready_radius"},
            "default": 9, "min": 0, "max": 30, "step": 1, "suffix": "px",
        },
        {
            "id": "modern_menu_ready_show_border",
            "type": "toggle",
            "label": tr("button_border", "Button border"),
            "desc": tr(
                "button_border_desc",
                "Show or remove the outline around each Ready to Go action.",
            ),
            "bind": {
                "kind": "col",
                "key": "modern_menu_ready_show_border",
            },
            "default": True,
        },
        {
            "id": "modern_menu_ready_text_color",
            "type": "color",
            "label": tr("text_color", "Text color"),
            "bind": {"kind": "col", "key": "modern_menu_ready_text_color"},
            "default": "",
            "fallback_light": "theme_subtle_light",
            "fallback_dark": "theme_subtle_dark",
            "control_style": "designer_color_slot",
        },
        {
            "id": "modern_menu_ready_border_color",
            "type": "color",
            "label": tr("border_color", "Border color"),
            "bind": {"kind": "col", "key": "modern_menu_ready_border_color"},
            "default": "",
            "fallback_light": "theme_border_light",
            "fallback_dark": "theme_border_dark",
            "show_when": {
                "field": "modern_menu_ready_show_border",
                "values": [True],
            },
        },
        {
            "id": "modern_menu_ready_button_background",
            "type": "color",
            "label": tr("button_background", "Button background"),
            "bind": {
                "kind": "col",
                "key": "modern_menu_ready_button_background",
            },
            "default": "",
            "control_style": "designer_color_slot",
        },
        {
            "id": "modern_menu_ready_warm_up_filter_mode",
            "type": "choice",
            "label": tr("ready_warm_up_deck_filter", "Warm up deck filter"),
            "desc": tr(
                "ready_warm_up_deck_filter_desc",
                "Choose whether Warm up uses all decks, only selected decks, or excludes selected decks.",
            ),
            "bind": {
                "kind": "col",
                "key": "modern_menu_ready_warm_up_filter_mode",
            },
            "default": "all",
            "advanced": False,
            "options": [
                {"value": "all", "label": tr("ready_warm_up_filter_all", "All decks")},
                {"value": "include", "label": tr("ready_warm_up_filter_include", "Include")},
                {"value": "exclude", "label": tr("ready_warm_up_filter_exclude", "Exclude")},
            ],
        },
        {
            "id": "modern_menu_ready_warm_up_decks",
            "type": "deck_list",
            "label": tr("ready_warm_up_decks", "Warm up decks"),
            "desc": tr(
                "ready_warm_up_decks_desc",
                "Select decks to include or exclude during Warm up sessions.",
            ),
            "bind": {
                "kind": "col",
                "key": "modern_menu_ready_warm_up_decks",
            },
            "default": [],
            "advanced": False,
            "mode_field": "modern_menu_ready_warm_up_filter_mode",
            "show_when": {
                "field": "modern_menu_ready_warm_up_filter_mode",
                "values": ["include", "exclude"],
            },
        },
    ]
    for key, label, icon in READY_TO_GO_BUTTONS:
        fields.append(_icon_field(
            f"modern_menu_icon_ready_{key}", label, f"system:{icon}",
            icon_group="ready_actions",
            icon_group_title=tr("ready_action_icon_group", "Ready To Go action icons"),
        ))
    for key, _label, _icon in READY_TO_GO_BUTTONS:
        fields.extend(_icon_tint_fields(
            f"modern_menu_icon_color_ready_{key}",
            "sb_icon_color_light", "sb_icon_color_dark",
        ))
    for field in fields:
        if field.get("id") == "modern_menu_ready_enabled":
            continue
        existing_cond = field.get("show_when")
        if existing_cond:
            field["show_when"] = {"all": [ready_enabled_cond, existing_cond]}
        else:
            field["show_when"] = ready_enabled_cond
    section = _designer_preview_section(
        "sidebar_ready",
        "sidebar_ready",
        title="Ready to go",
        icon="lucide-zap.svg",
        stage_side=True,
        fields=fields,
    )
    return _attach_compact_font_roles(
        section,
        ("action_buttons",),
        tr("action_button_fonts", "Action Button Fonts"),
    )


def _sidebar_decks_section():
    """Deck Icons / Deck Customization (settings/_infra.py:1844-2123): the deck
    list's own glyphs, sizes, indentation, count bubbles and palette. All five
    colour pairs follow Sidebar Customization's single Dynamic-mode switch,
    so the deck palette never gets an independent light/dark policy."""
    fields = [
        {
            "id": "sidebarContentMode",
            "type": "choice",
            "label": tr("sidebar_content", "Sidebar content"),
            "desc": tr(
                "sidebar_content_desc",
                "Show the deck tree or start study sessions by tag.",
            ),
            "bind": {"kind": "config", "key": "sidebarContentMode"},
            "default": "decks",
            "options": [
                {"value": "decks", "label": tr("decks", "Decks")},
                {"value": "tags", "label": tr("tags", "Tags")},
            ],
        },
        {
            "id": "deck_indentation_mode",
            "type": "choice",
            "label": tr("decks_indentation", "Deck indentation"),
            "advanced": True,
            "bind": {"kind": "config", "key": "deck_indentation_mode"},
            "default": "default",
            "options": [
                {"value": "default", "label": tr("default", "Default")},
                {"value": "smaller", "label": tr("smaller", "Smaller")},
                {"value": "bigger", "label": tr("bigger", "Bigger")},
                {"value": "custom", "label": tr("custom", "Custom")},
            ],
        },
        {
            "id": "deck_indentation_custom_px",
            "type": "number",
            "label": tr("custom_indentation_px", "Custom indentation"),
            "advanced": True,
            "bind": {"kind": "config", "key": "deck_indentation_custom_px"},
            "default": 20, "min": 0, "max": 100, "step": 1, "suffix": "px",
            "show_when": {"field": "deck_indentation_mode", "values": ["custom"]},
        },
        {
            "id": "modern_menu_count_badge_size",
            "type": "choice",
            "label": tr("count_badge_size", "Bubble Size"),
            "bind": {"kind": "col", "key": "modern_menu_count_badge_size"},
            "default": "small",
            "options": [
                {"value": "small", "label": tr("badge_size_small", "Small")},
                {"value": "medium", "label": tr("badge_size_medium", "Medium")},
                {"value": "big", "label": tr("badge_size_big", "Big")},
                {"value": "custom", "label": tr("custom", "Custom")},
            ],
        },
        {
            "id": "modern_menu_count_badge_size_custom_px",
            "type": "number",
            "label": tr("custom_badge_size_px", "Custom bubble size"),
            "bind": {"kind": "col", "key": "modern_menu_count_badge_size_custom_px"},
            "default": 16, "min": 8, "max": 40, "step": 1, "suffix": "px",
            "show_when": {"field": "modern_menu_count_badge_size", "values": ["custom"]},
        },
        {
            "id": "modern_menu_icon_size_deck_folder",
            "type": "slider",
            "label": tr("deck_folder_icons_label", "Deck & folder icons"),
            "bind": {"kind": "col", "key": "modern_menu_icon_size_deck_folder"},
            "default": 20, "min": 8, "max": 40, "step": 1, "suffix": "px",
        },
        {
            "id": "modern_menu_icon_size_collapse",
            "type": "slider",
            "label": tr("expand_collapse_icons_label", "Expand & collapse icons"),
            "bind": {"kind": "col", "key": "modern_menu_icon_size_collapse"},
            "default": 12, "min": 6, "max": 32, "step": 1, "suffix": "px",
        },
        {
            "id": "hideDeckCounts",
            "type": "toggle",
            "label": tr("hide_zero_counts", "Hide zero counts"),
            "advanced": True,
            "bind": {"kind": "config", "key": "hideDeckCounts"},
            "default": True,
        },
        {
            "id": "hideAllDeckCounts",
            "type": "toggle",
            "label": tr("hide_all_counts", "Hide all counts"),
            "advanced": True,
            "bind": {"kind": "config", "key": "hideAllDeckCounts"},
            "default": False,
        },
        {
            "id": "modern_menu_hide_folder_icon",
            "type": "toggle",
            "label": tr("hide_folder_icon", "Hide folder icon"),
            "advanced": True,
            "bind": {"kind": "col", "key": "modern_menu_hide_folder_icon"},
            "default": False,
        },
        {
            "id": "modern_menu_hide_subdeck_icon",
            "type": "toggle",
            "label": tr("hide_subdeck_icon", "Hide subdeck icon"),
            "advanced": True,
            "bind": {"kind": "col", "key": "modern_menu_hide_subdeck_icon"},
            "default": False,
        },
        {
            "id": "modern_menu_hide_deck_icon",
            "type": "toggle",
            "label": tr("hide_deck_icon", "Hide deck icon"),
            "advanced": True,
            "bind": {"kind": "col", "key": "modern_menu_hide_deck_icon"},
            "default": False,
        },
        {
            "id": "modern_menu_hide_filtered_deck_icon",
            "type": "toggle",
            "label": tr("hide_filtered_deck_icon", "Hide filtered deck icon"),
            "advanced": True,
            "bind": {"kind": "col", "key": "modern_menu_hide_filtered_deck_icon"},
            "default": False,
        },
        {
            "id": "modern_menu_hide_default_icons",
            "type": "toggle",
            "label": tr("hide_default_show_custom", "Hide default icons, keep custom ones"),
            "advanced": True,
            "desc": tr(
                "hide_default_show_custom_desc",
                "Default icons disappear; a deck's own custom icon still shows.",
            ),
            "bind": {"kind": "col", "key": "modern_menu_hide_default_icons"},
            "default": False,
        },
    ]
    palette_mode = "onigiri_sidebar_deck_colors_theme_mode"
    # Keep the theme palette values available to the JS preview painter as
    # fallbacks. The visible bubble controls below alias the Overview Style
    # values that the live sidebar uses when explicit colors are set.
    for role, token, light, dark in (
        ("new", "--new-count-bubble", "#a3c5e8", "#68a0d9"),
        ("learn", "--learn-count-bubble", "#e8a3a3", "#d96868"),
        ("review", "--review-count-bubble", "#a3e8b8", "#68d98a"),
    ):
        bg_id = f"sb_count_{role}_bg"
        fg_id = f"sb_count_{role}_fg"
        role_label = {
            "new": tr("new_count_label", "New Cards Bubble"),
            "learn": tr("learn_count_label", "Learning Cards Bubble"),
            "review": tr("review_count_label", "Review Cards Bubble"),
        }[role]
        fg_label = {
            "new": tr("new_count_fg_label", "New Bubble Text"),
            "learn": tr("learn_count_fg_label", "Learning Bubble Text"),
            "review": tr("review_count_fg_label", "Review Bubble Text"),
        }[role]
        # The live Sidebar follows Overview Style when its bubble colors are
        # explicitly set. Bind this second entry point to those same values so
        # controls opened from either section stay in sync.
        bg_control = f"sidebar_{role}_bubble"
        fg_control = f"sidebar_{role}_bubble_text"
        for control_id, label, key, default, mode_field in (
            (bg_control, role_label, f"{role}_bubble", light,
             f"ovstyle_color_{role}_bubble_theme_mode"),
            (fg_control, fg_label, f"{role}_text",
             {"new": "#13375b", "learn": "#731717", "review": "#1b7a38"}[role],
             f"ovstyle_color_{role}_text_theme_mode"),
        ):
            fields.append(_color_pair_field(
                control_id, label, f"{control_id}_light", f"{control_id}_dark", None,
                theme_mode_field=mode_field,
            ))
            fields.extend([
                _hidden_config_field(
                    f"{control_id}_light", ["overview_style", "colors", "light", key], default,
                ),
                _hidden_config_field(
                    f"{control_id}_dark", ["overview_style", "colors", "dark", key], default,
                ),
            ])
    # `--deck-list-bg` and `--highlight-fg` are stored empty by default, meaning
    # "inherit": the deck list lets the sidebar's own background through, and a
    # highlighted row keeps the normal text colour. `fallback_*` names where that
    # inherited colour lives so the row can show it (with its hex) instead of a
    # blank swatch, without writing a value that would stop the inheriting.
    for field_id, token, label, light, dark, fallback in (
        ("sb_deck_list_bg", "--deck-list-bg", tr("deck_list_bg_label", "Deck list background"),
         "", "", ("modern_menu_sidebar_bg_color_light", "modern_menu_sidebar_bg_color_dark")),
        ("sb_highlight_bg", "--highlight-bg", tr("highlight_bg_label", "Row highlight"),
         "#eeeeee", "#3c3c3c", None),
        ("sb_highlight_fg", "--highlight-fg", tr("highlight_fg_label", "Row highlight text"),
         "", "", ("theme_fg_light", "theme_fg_dark")),
    ):
        extra = {}
        if fallback:
            extra["fallback_light"], extra["fallback_dark"] = fallback
        fields.extend(_theme_color_pair(
            field_id, label, token, light, dark, theme_mode_field=palette_mode, **extra,
        ))
    fields.append(_hidden_config_field(palette_mode, [palette_mode], "separate"))
    # `--icon-color` / `--icon-color-filtered` have no rows of their own any
    # more: an icon's colour is set inside that icon's picker. They stay as
    # storage because they are still what an untinted glyph is painted with —
    # every picker shows the matching one as its "unchanged" colour.
    fields.extend([
        _hidden_config_field("sb_icon_color_light", ["colors", "light", "--icon-color"], "#333333"),
        _hidden_config_field("sb_icon_color_dark", ["colors", "dark", "--icon-color"], "#E0E0E0"),
        _hidden_config_field("sb_icon_color_filtered_light", ["colors", "light", "--icon-color-filtered"], config.DEFAULT_ACCENT_COLOR),
        _hidden_config_field("sb_icon_color_filtered_dark", ["colors", "dark", "--icon-color-filtered"], config.DEFAULT_ACCENT_COLOR),
    ])
    for key, string_key, fallback, icon in SIDEBAR_DECK_ICONS:
        fields.append(_icon_field(
            f"modern_menu_icon_{key}", tr(string_key, fallback).removesuffix(" Icon"), f"system:{icon}",
            advanced=False,
        ))
    # Each glyph's own tint, shown inside that glyph's picker (the colour and the
    # icon are one decision). Left empty it falls through to the palette keys
    # above — which `fallback_light`/`fallback_dark` name, so the picker can show
    # that colour instead of an empty swatch — and which
    # patcher.generate_icon_css paints with when the tint is unset.
    for key, _string_key, _fallback, _icon in SIDEBAR_DECK_ICONS:
        filtered = key == "filtered_deck"
        fields.extend(_icon_tint_fields(
            f"modern_menu_icon_color_{key}",
            "sb_icon_color_filtered_light" if filtered else "sb_icon_color_light",
            "sb_icon_color_filtered_dark" if filtered else "sb_icon_color_dark",
        ))
    section = _designer_preview_section(
        "sidebar_decks",
        "deck_list",
        title=tr("sidebar_decks_and_tags", "Decks & Tags"),
        icon="lucide-folder.svg",
        stage_side=True,
        fields=fields,
    )
    section["color_menu_label"] = tr("sidebar_bubble_colors", "Bubble Colors")
    section["color_groups"] = [
        {
            "id": f"sidebar_bubble_colors_{role}",
            "title": title,
            "preview_label": preview,
            "preview_bg": f"sidebar_{role}_bubble",
            "preview_text": f"sidebar_{role}_bubble_text",
            "field_ids": [f"sidebar_{role}_bubble", f"sidebar_{role}_bubble_text"],
        }
        for role, title, preview in (
            ("new", tr("new_count_label", "New Cards Bubble"), tr("lstats_new", "New")),
            ("learn", tr("learn_count_label", "Learning Cards Bubble"), tr("learning", "Learning")),
            ("review", tr("review_count_label", "Review Cards Bubble"), tr("to_review", "To Review")),
        )
    ]
    return _attach_compact_font_roles(
        section,
        ("deck_title", "deck_names"),
        tr("deck_fonts", "Deck Fonts"),
    )


def _sidebar_markers_section():
    """The four favourite markers (settings/_page_sidebar.py:85-291).

    One card per marker, not twelve rows: a marker is a single thing the user
    recognises by how it looks in the deck list, so each card leads with that —
    a deck row drawn exactly as `patcher.py:6120-6141` draws it (the coloured
    dot, or the chosen glyph masked in that colour) — with its colour, glyph and
    name edited underneath. The `markers` list below tells the renderer which
    three fields belong to which marker."""
    fields = []
    for key, fallback_color in MARKER_DEFINITIONS:
        label = tr(f"marker_{key}", key.title())
        fields.append({
            "id": f"marker_color_{key}",
            "type": "color",
            "label": tr("color", "Color"),
            "bind": {"kind": "config", "path": ["markerColors", key]},
            "default": fallback_color,
        })
        fields.append({
            "id": f"marker_icon_{key}",
            "type": "icon",
            "label": tr("icon", "Icon"),
            "bind": {"kind": "config", "path": ["markerIcons", key]},
            # "default" is the plain coloured dot the deck list draws when no
            # glyph is chosen (patcher.py:6124) — not a missing value.
            "default": "default",
        })
        fields.append({
            "id": f"marker_name_{key}",
            "type": "text",
            "label": tr("name", "Name"),
            "placeholder": label,
            "bind": {"kind": "config", "path": ["markerNames", key]},
            "default": "",
        })
    section = {
        "id": "sidebar_markers",
        "title": tr("markers", "Markers"),
        "icon": "lucide-tags.svg",
        "layout": "markers",
        "preview_kind": "sidebar_markers",
        "markers": [
            {
                "key": key,
                "label": tr(f"marker_{key}", key.title()),
                "color_field": f"marker_color_{key}",
                "icon_field": f"marker_icon_{key}",
                "name_field": f"marker_name_{key}",
            }
            for key, _fallback in MARKER_DEFINITIONS
        ],
        "fields": fields,
    }
    # Marker controls remain the same in Simple and Advanced settings.
    section["mode_parity"] = True
    return section


def _sidebar_page():
    classic_sections = [
        _sidebar_background_section(),
        _sidebar_actions_section(),
        _sidebar_ready_section(),
        _sidebar_decks_section(),
        _sidebar_markers_section(),
    ]
    for section in classic_sections:
        section["show_when"] = {
            "field": "onigiri_ui_theme",
            "values": ["classic"],
        }
    # Shima reuses both the deck appearance and the island surface controls,
    # while keeping profile, Ready to Go, markers, and the rest of the sidebar
    # content out of the theme.
    background_section = next(
        section for section in classic_sections
        if section.get("id") == "sidebar_background"
    )
    background_section["show_when"]["values"] = ["classic", "shima"]
    deck_section = next(
        section for section in classic_sections
        if section.get("id") == "sidebar_decks"
    )
    deck_section["show_when"]["values"] = ["classic", "shima"]
    for field in deck_section.get("fields", []):
        if field.get("id") == "sidebarContentMode":
            field["show_when"] = {
                "field": "onigiri_ui_theme",
                "values": ["classic"],
            }
    _kome_main, kome_sidebar = _things_sections_by_page()
    return {
        "id": "sidebar",
        "legacy_name": "Sidebar",
        "title": tr("sidebar", "Sidebar"),
        "icon": "sidebar.svg",
        "group": "menu",
        "description": "",
        "tabbed": True,
        "sections": classic_sections + kome_sidebar,
        "post_save": ["sidebar"],
    }


# ── Gallery ───────────────────────────────────────────────────────────────────
#
# The legacy Gallery page (settings/_page_gallery.py:332-627) was a read-out of
# every colour in use plus every picture on disk, where a tile was a shortcut to
# the page that owned it. Here the colours are editable in place — a tile that
# only navigates somewhere else to be changed is a detour, not a feature — and
# the images become one browser over the same folders, wired to the gallery
# commands the picture popover already uses.
#
# Do not maintain a second hand-written list of colours here. The Gallery is
# derived from the actual editable colour controls. That makes a colour added to
# a settings page automatically available from the Gallery too.

GALLERY_ASSET_FOLDERS = (
    ("profile", "profile_pictures", "Profile Pictures"),
    ("profile_bg", "profile_backgrounds", "Profile Backgrounds"),
    ("main_bg", "main_menu_overviewer_images", "Main Menu & Overviewer"),
    ("sidebar_bg", "sidebar_backgrounds", "Sidebar Backgrounds"),
    ("reviewer_bg", "reviewer_backgrounds", "Reviewer Backgrounds"),
    ("reviewer_bar_bg", "reviewer_bar_backgrounds", "Reviewer Bar Backgrounds"),
    ("toolbar_bg", "toolbar_backgrounds", "Toolbar Backgrounds"),
)


COLOR_FIELD_TYPES = {"color", "color_pair"}


def _config_bind_path(field):
    """Return a hashable config path for a field, if it has one."""
    bind = field.get("bind") or {}
    if bind.get("kind") != "config":
        return None
    if "path" in bind:
        return tuple(bind["path"])
    if "key" in bind:
        return (bind["key"],)
    return None


def _color_bindings(field, fields_by_id):
    """Every stored value used by an editable colour control."""
    bindings = []
    candidates = [field]
    for key in ("light_field", "dark_field", "single_field"):
        candidate = fields_by_id.get(field.get(key))
        if candidate:
            candidates.append(candidate)
    for candidate in candidates:
        path = _config_bind_path(candidate)
        if path:
            bindings.append(path)
    return tuple(sorted(set(bindings)))


def _gallery_color_sections(source_pages):
    """Build one editable Gallery inventory from all colour settings.

    Colour controls are copied rather than linked as navigation shortcuts. Their
    bindings (or hidden light/dark companion bindings) remain the source of
    truth, so clicking a Gallery swatch opens the same native picker and writes
    the same setting as clicking it on its owning page.
    """
    all_fields = {
        field["id"]: field
        for _page, _section, field in iter_fields(source_pages)
    }
    seen_bindings = set()
    sections = []

    for page in source_pages:
        page_fields = []
        for _page, section, field in iter_fields([page]):
            if field.get("type") not in COLOR_FIELD_TYPES:
                continue

            bindings = _color_bindings(field, all_fields)
            # Some legacy settings persist in mw.col.conf rather than add-on
            # config. They have no config-path signature, but each is still a
            # distinct Gallery colour and must not collapse into one entry.
            identity = bindings or (("field", field["id"]),)
            if identity in seen_bindings:
                continue
            seen_bindings.add(identity)

            gallery_field = copy.deepcopy(field)
            gallery_field["id"] = f"gallery_{page['id']}_{field['id']}"
            # A Gallery is an inventory: a colour must remain available here
            # even when a mode switch hides it on its original page.
            gallery_field.pop("show_when", None)
            gallery_field.pop("head", None)
            gallery_field.pop("head_label", None)
            if section.get("title"):
                context = [section["title"]]
                field_id = field["id"]
                if field_id.startswith("modern_menu_icon_color_"):
                    icon_id = field_id.replace("modern_menu_icon_color_", "modern_menu_icon_", 1)
                    icon_field = all_fields.get(icon_id) or {}
                    icon_label = icon_field.get("label")
                    if icon_label:
                        context.append(icon_label)
                elif field_id.startswith("marker_color_"):
                    marker = field_id.removeprefix("marker_color_")
                    context.append(tr(f"marker_{marker}", marker.title()))
                if field.get("desc"):
                    context.append(field["desc"])
                gallery_field["desc"] = " — ".join(context)
            page_fields.append(gallery_field)

        if page_fields:
            sections.append({
                "id": f"gallery_{page['id']}_colors",
                "title": page["title"],
                "icon": page.get("icon", "themes.svg"),
                "layout": "color_gallery",
                "fields": page_fields,
            })

    return sections


def _gallery_images_section():
    return {
        "id": "gallery_images",
        "title": tr("images_gallery", "Images"),
        "icon": "folder.svg",
        "layout": "gallery_assets",
        # Read by settings.js's renderGalleryAssets and by render.gallery_context,
        # which ships each folder's contents with the page.
        "folders": [
            {"id": folder, "title": tr(string_key, fallback)}
            for folder, string_key, fallback in GALLERY_ASSET_FOLDERS
        ],
        "fields": [],
    }


def _gallery_page(source_pages):
    return {
        "id": "gallery",
        "legacy_name": "Gallery",
        "title": tr("gallery", "Gallery"),
        "icon": "folder.svg",
        "group": "general",
        "tabbed": True,
        "sections": _gallery_color_sections(source_pages) + [
            _gallery_images_section(),
            {
                "id": "gallery_fonts",
                "title": tr("fonts", "Fonts"),
                "icon": "font.svg",
                "layout": "font_gallery",
                "fields": [],
            },
        ],
    }


def _mainmenu_page():
    """Main menu: Organize Widgets, Background, Stats Widgets, Deck Stats and
    Heatmap — built up section by section as each
    is ported; not wired into `build_pages()` until every section lands (see
    the plan's "removing the legacy stub" step)."""
    classic_sections = [
        _mainmenu_organize_section(),
        _mainmenu_background_section(),
        _mainmenu_stats_widgets_section(),
        _mainmenu_deck_stats_section(),
        _mainmenu_heatmap_section(),
    ]
    for section in classic_sections:
        section["show_when"] = {
            "field": "onigiri_ui_theme",
            "values": ["classic"],
        }
    # The surrounding canvas is Shima's only non-deck surface, so the existing
    # image/color/slideshow designer is the one appearance panel it exposes.
    background_section = next(
        section for section in classic_sections
        if section.get("id") == "mainmenu_background"
    )
    background_section["show_when"]["values"] = ["classic", "shima"]

    kome_main_menu, _kome_sidebar = _things_sections_by_page()
    return {
        "id": "mainmenu",
        "legacy_name": "Main menu",
        "title": tr("main_menu", "Main menu"),
        "icon": "main_menu.svg",
        "group": "menu",
        "description": "",
        # Sections are sub-menu tabs, one mounted at a time (settings.js
        # renderTabbedPage) instead of one long scrolling page.
        "tabbed": True,
        # Mirrors the Stats Widgets retention-star toggle into the older
        # `hideRetentionStars` key the renderer still gives priority to.
        "post_save": ["stats_widgets"],
        "sections": classic_sections + kome_main_menu,
    }


def _attach_font_colors(pages):
    """Every font picker edits its own text color, preserving inherited ink."""
    for _page, section, field in list(iter_fields(pages)):
        if field.get("type") != "font":
            continue
        if not field.get("options"):
            field["options"] = _font_options()
        font_id = field["id"]
        if font_id == "g_mochi_font":
            field["color_fields"] = [{"id": "g_mochi_text_color", "label": tr("color", "Color")}]
            continue
        if font_id == "pomodoro_font":
            prefix = "pomodoro_color_digits"
            field["color_dynamic_field"] = "pomodoro_dynamic"
        elif font_id in ("onigiri_font_profile_name", "onigiri_font_profile_level"):
            prefix = "modern_menu_" + font_id.removeprefix("onigiri_font_") + "_color"
            field["color_dynamic_field"] = "modern_menu_profile_name_dynamic_mode"
        else:
            prefix = font_id + "_color"
            for mode in ("light", "dark"):
                section["fields"].append(_hidden_field(prefix + "_" + mode, ""))
        field["color_fields"] = [
            {"id": prefix + "_" + mode, "label": tr(mode + "_mode", mode.title())}
            for mode in ("light", "dark")
        ]


def build_pages():
    """Every nav entry, in order. Called fresh on each dialog open so
    translations, font lists and platform probes are current."""
    game_pages = games.build_pages()
    gamification = next(
        (page for page in game_pages if page.get("id") == "gamification"),
        None,
    )
    if gamification is not None:
        gamification.setdefault("sections", []).append(
            _advanced_typography_section(
                "notification_typography",
                ("notifications",),
            )
        )

    from . import bento_widgets as bento_settings

    source_pages = [
        _profile_page(),
        _sync_page(),
        _modes_page(),
        _languages_page(),
        _themes_page(),
        _mainmenu_page(),
        _sidebar_page(),
        _overviewer_page(),
        _reviewer_page(),
        _prep_station_page(),
        _hashi_notes_page(),
        _pomodoro_page(),
    ] + bento_settings.build_pages() + games.build_bridge_pages() + game_pages
    _attach_font_colors(source_pages)
    gallery = _gallery_page(source_pages)
    pages = source_pages[:5] + [gallery] + source_pages[5:]
    if _mac_app_icon_supported():
        themes_idx = next(
            (i for i, p in enumerate(pages) if p.get("id") == "themes"),
            4,
        )
        pages.insert(themes_idx + 1, _mac_app_icon_page())
    return pages


NAV_GROUPS = [
    ("general", lambda: tr("general", "General")),
    ("menu", lambda: tr("menu", "Menu")),
    ("study", lambda: tr("study_pages", "Study pages")),
    ("tools", lambda: tr("study_tools", "Study Tools")),
    ("widgets", lambda: tr("widgets_and_bridges", "Widgets & Bridges")),
    ("games", lambda: tr("games", "Games")),
]


def nav_groups():
    return [{"id": gid, "title": label()} for gid, label in NAV_GROUPS]


def iter_fields(pages):
    for page in pages:
        for section in page.get("sections", []):
            for field in section.get("fields", []):
                yield page, section, field
