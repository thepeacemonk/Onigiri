"""Lazy-loaded localization catalog for Onigiri.

Per-language tables live in ``core/locales/<lang>.json.gz`` and are decompressed
only when that language is actually requested, cutting startup import time,
bytecode size, and resident memory.
"""

from __future__ import annotations

from collections.abc import Mapping
import gzip
import html as _html
import json
import os
import re
from pathlib import Path
from typing import Dict, Iterator

from aqt import mw

LANGUAGES = {
    "English (Default)": "en",
    "Português (Brasil)": "pt-BR",
    "Español (España)": "es-ES",
    "简体中文": "zh-CN",
    "日本語": "ja-JP",
    "Français": "fr-FR",
    "한국어": "ko-KR",
    "Deutsch": "de-DE",
    "עברית": "he",
    "العربية": "ar",
}

LANGUAGE_CODES = ("en", "pt-BR", "es-ES", "zh-CN", "ja-JP", "fr-FR", "ko-KR", "de-DE", "he", "ar")
RTL_LANGUAGE_CODES = frozenset({"he", "ar", "fa", "ur", "yi", "ps", "sd", "ug", "ckb", "dv", "iw", "ji"})

_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
_LOCALE_SET = frozenset(LANGUAGE_CODES)
_HTML_MARKER_RE = re.compile(r"%%T:([A-Za-z0-9_]+)%%")


class _LazyTranslations(Mapping):
    """Mapping from language code to dict, loading each locale file on demand."""

    def __init__(self) -> None:
        self._loaded: Dict[str, Dict[str, str]] = {}

    def _load(self, code: str) -> Dict[str, str]:
        table = self._loaded.get(code)
        if table is not None:
            return table
        path = _LOCALES_DIR / f"{code}.json.gz"
        if not path.is_file():
            raise KeyError(code)
        with gzip.open(path, "rb") as handle:
            data = json.loads(handle.read().decode("utf-8"))
        self._loaded[code] = data
        return data

    def __getitem__(self, code: str) -> Dict[str, str]:
        if code not in _LOCALE_SET:
            raise KeyError(code)
        return self._load(code)

    def __contains__(self, code: object) -> bool:
        return code in _LOCALE_SET

    def __iter__(self) -> Iterator[str]:
        return iter(LANGUAGE_CODES)

    def __len__(self) -> int:
        return len(LANGUAGE_CODES)

    def get(self, code: str, default=None):
        if code not in _LOCALE_SET:
            return default
        return self._load(code)

    def loaded_languages(self) -> tuple[str, ...]:
        return tuple(self._loaded.keys())


TRANSLATIONS = _LazyTranslations()

ALIASES = {
    "autosave_error": "settings_web_autosave_error",
    "autosave_idle": "settings_web_autosave_idle",
    "autosave_saved": "settings_web_autosave_saved",
    "autosave_saving": "settings_web_autosave_saving",
    "bento_detected": "settings_web_bento_detected",
    "bento_detected_desc": "settings_web_bento_detected_desc",
    "bento_missing_desc": "settings_web_bento_missing_desc",
    "bento_not_found": "settings_web_bento_not_found",
    "done": "settings_web_done",
    "gallery_change": "settings_web_gallery_change",
    "gallery_choose": "settings_web_gallery_choose",
    "gallery_count": "settings_web_gallery_count",
    "gallery_count_one": "settings_web_gallery_count_one",
    "gallery_delete": "settings_web_gallery_delete",
    "gallery_delete_ask": "settings_web_gallery_delete_ask",
    "gallery_deleted": "settings_web_gallery_deleted",
    "gallery_empty_desc": "settings_web_gallery_empty_desc",
    "gallery_empty_title": "settings_web_gallery_empty_title",
    "gallery_hint_dynamic": "settings_web_gallery_hint_dynamic",
    "gallery_hint_list": "settings_web_gallery_hint_list",
    "gallery_hint_single": "settings_web_gallery_hint_single",
    "games_action_failed": "settings_web_games_action_failed",
    "hold_to_confirm": "settings_web_hold_to_confirm",
    "immersion": "settings_web_immersion",
    "immersion_off": "settings_web_immersion_off",
    "immersion_off_caption": "settings_web_immersion_off_caption",
    "import_button": "settings_web_import_button",
    "lang_active": "settings_web_lang_active",
    "lang_preview": "settings_web_lang_preview",
    "message_add": "settings_web_message_add",
    "message_move_down": "settings_web_message_move_down",
    "message_move_up": "settings_web_message_move_up",
    "message_remove": "settings_web_message_remove",
    "no_custom_themes_hint": "settings_web_no_custom_themes_hint",
    "simple_mode_notice": "settings_web_simple_mode_notice",
    "theme_card_sub": "settings_web_theme_card_sub",
    "theme_export_name_placeholder": "settings_web_theme_export_name_placeholder",
    "theme_export_name_title": "settings_web_theme_export_name_title",
    "sort": "hashi_default_sort",
    "reset_to_default": "reset_to_default_tooltip",
    "profile_reset_default": "restore_default",
    "reset_default": "restore_default",
    "gallery_onigiri": "onigiri_widgets",
    "marker_icon_custom": "custom",
    "prep_reviews_per_day_unit": "prep_daily_result",
    "profile_sidebar_cards_new": "lstats_new",
    "profile_sidebar_cards_learning": "lstats_learning",
    "profile_sidebar_cards_relearning": "lstats_relearning",
    "profile_sidebar_cards_young": "lstats_young",
    "profile_sidebar_cards_mature": "lstats_mature",
    "columns": "columns_label",
    "profile_page_bg": "profile_page_background",
    "profile_page_bg_label": "profile_page_background",
    "onigimon_background_type": "background_type",
    "onigimon_scene_color_only": "color_only",
    "onigimon_scene_image": "image",
    "show_answer": "show_answer_label",
    "again": "again_label",
    "hard": "hard_label",
    "good": "good_label",
    "easy": "easy_label",
    "stats_numbers": "stats_numbers_label",
    "text_color": "level_chip_text_color",
    "things_show_active_cards": "profile_sidebar_active_cards",
    "things_heatmap_color": "heatmap",
    "hidden": "archived_hidden_short",
    "profile_avatar_icon": "icon",
    "profile_avatar_icon_color": "icon_color",
    "pomodoro_preset_classic": "notification_mode_classic",
    "pomodoro_preview_tone": "preview",
    "pomodoro_style_dashboard": "dashboard",
    "background": "background_label",
    "theme_classic": "notif_preview_title",
    "bbar_show_answer_button": "button_background",
    "bbar_show_answer_text": "level_chip_text_color",
    "bbar_show_answer_hover_bg": "active_background",
    "bbar_show_answer_hover_text": "active_text",
}

_LITERAL_ALIASES = {
    "Options…": "ctx_deck_options",
    "Type to search decks, cards, tags, actions.": "kome_search_palette",
    "d streak": "heatmap_day_streak",
    "Add card": "kome_add_card",
    "Manage note types…": "kome_manage_types",
    "Active cards": "profile_sidebar_active_cards",
    "Custom study": "custom_study",
    "Due Today": "things_show_due",
    "In Learning": "learning",
    "Learn": "learning",
    "New Cards": "new",
    "Loading…": "loading",
    "Open full editor": "kome_full_editor",
    "Open Anki's full editor": "kome_full_editor",
    "Choose deck icon": "select_icon",
    "Change icon…": "change_icon",
    "Delete deck": "ctx_delete_deck",
    "Edit card": "fd_edit_current_card",
    "Export deck…": "ctx_export_deck",
    "Import file": "import_file",
    "Import File": "import_file",
    "Move to…": "move_action",
    "Rename deck": "rename_deck_title",
    "New deck…": "kome_new_deck",
    "Home page": "home",
    "Today panel": "today",
    "Streak counter": "pomodoro_streak_short",
    "Light": "light_mode",
    "Dark": "dark_mode",
    "Background (light)": "background_light_mode",
    "Background (dark)": "background_dark_mode",
    "Font size": "font_size",
    "Answer buttons": "answer_buttons",
    "Collapsed": "collapsed_toolbar_short",
    "Show review-activity heatmap": "things_show_heatmap",
    "The daily-review activity grid on the deck homepage.": "kome_heatmap_hint",
    "Restore Anki Design defaults": "restore_default",
    "Open deck options": "ctx_deck_options",
    "Command palette (⌘K / Ctrl+K)": "kome_palette",
    "STATISTICS": "stats",
}

_LITERAL_STRINGS_CACHE: Dict[str, Dict[str, str]] = {}
_EN_LITERAL_TO_KEY: Dict[str, str] = {}
_EN_LITERAL_TO_KEY_COUNT = -1
_WEB_LOC_SCRIPT_CACHE: Dict[tuple, str] = {}


def current_language() -> str:
    # The saved settings are authoritative; the profile code is a legacy
    # mirror and can lag after an AnkiWeb restore or profile migration.
    try:
        from . import config

        selected = config.get_config_readonly().get("language")
        code = LANGUAGES.get(selected, selected)
        if code in _LOCALE_SET:
            return code
    except Exception:
        pass
    try:
        lang = mw.pm.profile.get("onigiri_language", "en")
    except Exception:
        lang = "en"
    return lang if lang in _LOCALE_SET else "en"


def tr(key: str, default: str = None):
    lang = current_language()
    fallback = key if default is None else default
    table = TRANSLATIONS[lang]
    val = table.get(key)
    if val is not None:
        return val
    if lang != "en":
        en_val = TRANSLATIONS["en"].get(key)
        if en_val is not None:
            return en_val
    return fallback


def render_html_strings(html: str) -> str:
    """Replaces %%T:key%% markers in a static dialog page with translated text."""
    def _sub(match):
        return _html.escape(tr(match.group(1)), quote=False)

    return _HTML_MARKER_RE.sub(_sub, html)


def localized_default(value: str, keys) -> str:
    """Translate bundled defaults saved by older versions; preserve custom copy."""
    lang = current_language()
    # Fast path: check active language and English first without loading other locales.
    fast_langs = (lang, "en") if lang != "en" else ("en",)
    for key in keys:
        for code in fast_langs:
            if value == TRANSLATIONS[code].get(key):
                return tr(key)
    for key in keys:
        for code in LANGUAGE_CODES:
            if code in fast_langs:
                continue
            if value == TRANSLATIONS[code].get(key):
                return tr(key)
    return value


def _ensure_en_literal_index() -> dict:
    global _EN_LITERAL_TO_KEY, _EN_LITERAL_TO_KEY_COUNT
    en = TRANSLATIONS["en"]
    count = len(en)
    if count != _EN_LITERAL_TO_KEY_COUNT:
        index = {}
        for key, source in en.items():
            if source not in index:
                index[source] = key
        _EN_LITERAL_TO_KEY = index
        _EN_LITERAL_TO_KEY_COUNT = count
        _LITERAL_STRINGS_CACHE.clear()
        _WEB_LOC_SCRIPT_CACHE.clear()
    return _EN_LITERAL_TO_KEY


def literal_strings() -> dict:
    """Localize source-authored UI literals, not user text or rendered DOM."""
    _ensure_en_literal_index()
    lang = current_language()
    cached = _LITERAL_STRINGS_CACHE.get(lang)
    if cached is not None:
        return dict(cached)
    entries = TRANSLATIONS[lang]
    en = TRANSLATIONS["en"]
    strings = {source: entries.get(key, source) for key, source in en.items()}
    strings.update({source: tr(key) for source, key in _LITERAL_ALIASES.items()})
    for source, key, shortcut in (
        ("Bold (⌘B)", "hashi_bold", "⌘B"),
        ("Italic (⌘I)", "hashi_italic", "⌘I"),
        ("Underline (⌘U)", "kome_underline", "⌘U"),
        ("Save (⌘↩)", "save", "⌘↩"),
        ("Cancel (Esc)", "cancel", "Esc"),
    ):
        strings[source] = f"{tr(key)} ({shortcut})"
    strings["14 days ago"] = tr("kome_days_ago").format(n=14)
    _LITERAL_STRINGS_CACHE[lang] = strings
    return dict(strings)


def tr_literal(value: str) -> str:
    if value in _LITERAL_ALIASES:
        return tr(_LITERAL_ALIASES[value])
    key = _ensure_en_literal_index().get(value)
    if key is not None:
        return tr(key)
    return value


def web_localization_script() -> str:
    _ensure_en_literal_index()
    lang = current_language()
    js_path = Path(__file__).resolve().parents[1] / "web" / "localization.js"
    try:
        mtime = js_path.stat().st_mtime_ns
    except OSError:
        mtime = 0
    cache_key = (lang, mtime)
    cached = _WEB_LOC_SCRIPT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    data = json.dumps(
        {
            "locale": lang,
            "dir": text_direction(lang),
            "literals": literal_strings(),
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    runtime = js_path.read_text(encoding="utf-8")
    script = f"<script>window.ONIGIRI_LOCALIZATION={data};\n{runtime}</script>"
    if len(_WEB_LOC_SCRIPT_CACHE) >= 16:
        _WEB_LOC_SCRIPT_CACHE.clear()
    _WEB_LOC_SCRIPT_CACHE[cache_key] = script
    return script


def is_rtl(code: str = None) -> bool:
    """Return True when the given (or active) language uses right-to-left script."""
    lang = current_language() if code is None else LANGUAGES.get(code, code)
    base = str(lang or "en").replace("_", "-").split("-", 1)[0].lower()
    return base in RTL_LANGUAGE_CODES


def text_direction(code: str = None) -> str:
    """Return ``'rtl'`` or ``'ltr'`` for the given (or active) language."""
    return "rtl" if is_rtl(code) else "ltr"


def web_direction_script() -> str:
    """Apply RTL direction/lang on Onigiri-owned pages when the active locale is RTL.

    Never forces ``dir='ltr'`` so Anki's own RTL mode stays intact when Anki is
    set to an RTL interface language while Onigiri remains in an LTR language.
    """
    lang = current_language()
    if not is_rtl(lang):
        return ""
    return (
        "<script>(function(){var d=document.documentElement;"
        f"d.lang={json.dumps(lang)};d.dir='rtl';"
        "})();</script>"
    )


def current_locale():
    """QLocale matching the add-on's configured language (not the OS locale)."""
    from PyQt6.QtCore import QLocale

    return QLocale(current_language())
