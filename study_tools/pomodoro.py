"""
Pomodoro — a minimal floating focus-timer island plus a stats dashboard.

The countdown lives in PomodoroTimer, a QObject singleton independent of any
window, so it keeps running while the floating island is closed. Settings and
completed-session history live in mw.col.conf (mirrors Prep Station's plan
storage), so they sync via AnkiWeb. They are also mirrored to
user_files/pomodoro/ (mirrors Hashi Notes' pattern), so they are safe on disk
too and ride the existing Onigiri media-zip sync (sync.py).
"""

from __future__ import annotations

import json
import os
import math
import shutil
import time
import uuid
from datetime import date, datetime, timedelta, timezone

from aqt import gui_hooks, mw
from aqt.qt import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QIcon,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPainter,
    QPixmap,
    QPushButton,
    Qt,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import QLocale, QObject, QPoint, QRect, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QFontDatabase, QPainterPath, QPen
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene

from ..core import config
from ..integrations import kioku
from ..core import safe_storage
from ..ui_kit.fonts import register_poppins_qt
from ..rendering.theme_palette import utility_chrome_palette
from .pomodoro_tones import BUILTIN_SOUNDS, ensure_builtin_sound_path
from ..ui_kit.onigiri_notifications import notify as tooltip
from .prep_station_ui import WeeklyChart, render_icon_pixmap
from ..core.translations import current_locale, tr

SETTINGS_CONF_KEY = "onigiri_pomodoro_settings"
SESSIONS_CONF_KEY = "onigiri_pomodoro_sessions"
MAX_HISTORY = 500
SOUNDS_SUBDIR = "pomodoro_sounds"
DEFAULT_ICON = "system:pomodoro.svg"

MIN_FOCUS_MINUTES = 1
MAX_FOCUS_MINUTES = 180
MIN_SHORT_BREAK_MINUTES = 1
MAX_SHORT_BREAK_MINUTES = 60
MIN_LONG_BREAK_MINUTES = 1
MAX_LONG_BREAK_MINUTES = 90
MIN_SESSIONS_UNTIL_LONG_BREAK = 1
MAX_SESSIONS_UNTIL_LONG_BREAK = 12
ISLAND_OUTER_MARGIN = 8
DOT_BASE_SPACING = 5
DOT_MIN_SIZE = 8
DOT_MIN_SPACING = 2

# The two user-facing timer styles share the same shell machinery. Legacy
# size presets stay available for existing profiles, while the style setting
# picks the intentional layouts exposed in Appearance.
SIZE_PRESETS = {
    "small": {
        "window": (230, 200),
        "pad": (14, 10, 14, 14),
        "spacing": 8,
        "radius": 18,
        "topbar_h": 26,
        "icon": 16,
        "chip": 22,
        "phase_px": 11,
        "time_px": 40,
        "dot": 13,
        "btn": 30,
        "play": 38,
        "rows": (),
    },
    "medium": {
        "window": (270, 264),
        "pad": (16, 12, 16, 16),
        "spacing": 9,
        "radius": 20,
        "topbar_h": 28,
        "icon": 17,
        "chip": 24,
        "phase_px": 11,
        "time_px": 48,
        "dot": 14,
        "btn": 32,
        "play": 42,
        "rows": ("progress", "meta"),
    },
    "big": {
        "window": (330, 372),
        "pad": (20, 14, 20, 20),
        "spacing": 11,
        "radius": 24,
        "topbar_h": 30,
        "icon": 19,
        "chip": 26,
        "phase_px": 12,
        "time_px": 60,
        "dot": 16,
        "btn": 36,
        "play": 48,
        "rows": ("progress", "meta", "stats"),
    },
}
DEFAULT_SIZE = "small"
STYLE_PRESETS = {
    "minimal": "small",
    "dashboard": "medium",
}
DEFAULT_STYLE = "minimal"
FOCUS_MODES = ("time", "cards")
DEFAULT_FOCUS_MODE = "time"
DEFAULT_FOCUS_CARDS = 20

DEFAULT_SETTINGS = {
    "focus_mode": DEFAULT_FOCUS_MODE,
    "focus_minutes": 25,
    "focus_cards": DEFAULT_FOCUS_CARDS,
    "short_break_minutes": 5,
    "long_break_minutes": 15,
    "sessions_until_long_break": 4,
    # When True (default), the next phase begins running automatically the
    # moment the current one ends. When False, the next phase is prepared but
    # left paused so the user must press play to continue (see _advance).
    "auto_start_next_phase": True,
    "icon": DEFAULT_ICON,
    "font_key": "system",
    # `size` is retained for profile compatibility. New UI uses `style`.
    "size": DEFAULT_SIZE,
    "style": DEFAULT_STYLE,
    "sound_enabled": True,
    "start_sound": "soft_start",
    "end_sound": "soft_bell",
    "sound_file": "",
    # When True, the shell/accent/digits/icon roles switch between the
    # "light" and "dark" color sets automatically with Anki's theme. When
    # False, the "light" set is used everywhere (see _palette).
    "dynamic_mode": True,
    # 0-100: alpha transparency of the shell background.
    "shell_opacity": 100,
    # 0-100: real blur radius applied to a live capture of whatever is
    # behind the floating island (see PomodoroWidget._refresh_shell_backdrop
    # / blur_pixmap) - refreshed on open and continuously while dragging.
    "shell_blur": 0,
    # Empty string = inherit the built-in default for that role/mode (see
    # _palette); a non-empty hex means the user explicitly overrode it.
    "colors": {
        "light": {"shell": "", "accent": "", "digits": "", "icon": ""},
        "dark": {"shell": "", "accent": "", "digits": "", "icon": ""},
    },
}

_widget = None
_stats_dialog = None
_timer = None
_tone_player = None
_font_family_cache = {}


# ─── Small utilities (mirrors hashi_notes.py's helpers) ───────────────────────

def _addon_root():
    return os.path.dirname(os.path.dirname(__file__))


def _system_icon_path(filename):
    return os.path.join(_addon_root(), "system_files", "system_icons", "unavailable_for_users", filename)


def _tinted_icon(path, color, size=16):
    try:
        with open(path, "r", encoding="utf-8") as f:
            svg_xml = f.read().replace("currentColor", color)
        renderer = QSvgRenderer(svg_xml.encode("utf-8"))
        pixmap = QPixmap(size * 2, size * 2)
        pixmap.setDevicePixelRatio(2.0)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        return QIcon(pixmap)
    except Exception:
        return QIcon(path)


def _is_dark_mode(conf=None):
    try:
        from ..core.config import effective_night_mode

        return effective_night_mode(conf or config.get_config_readonly())
    except Exception:
        return False


def _accent_color(conf=None):
    conf = conf or config.get_config_readonly()
    mode = "dark" if _is_dark_mode(conf) else "light"
    return conf.get("colors", {}).get(mode, {}).get("--accent-color", config.DEFAULT_ACCENT_COLOR)


def base_chrome_palette(dark):
    mode = "dark" if dark else "light"
    colors = config.get_config_readonly().get("colors", {}).get(mode, {})
    return utility_chrome_palette(colors, dark)


def _palette(dark, settings=None):
    """Chrome colors (surfaces/borders/secondary text) stay fixed per theme;
    shell/accent/digits/icon are the four user-customizable roles (Settings ->
    Pomodoro -> Appearance) and fall back to the chrome defaults when the
    user hasn't overridden them (empty string = inherit). When Dynamic Mode
    is off, the "light" set is used regardless of the real theme."""
    base = base_chrome_palette(dark)
    settings = settings if settings is not None else get_settings()
    dynamic = settings.get("dynamic_mode", True)
    mode = "dark" if (dark and dynamic) else "light"
    custom = ((settings.get("colors") or {}).get(mode) or {})
    base["shell"] = custom.get("shell") or base["shell"]
    base["accent"] = custom.get("accent") or base["accent"]
    base["digits"] = custom.get("digits") or base["fg"]
    base["icon"] = custom.get("icon") or base["fg2"]
    return base


def shell_alpha_color(hex_color, opacity_pct):
    """Plain alpha transparency, no tint blending - used by the Settings
    preview, which blurs an actual (stand-in) backdrop layer behind the
    shell instead of approximating blur through color."""
    color = QColor(hex_color)
    if not color.isValid():
        color = QColor("#ffffff")
    a = round(255 * max(0.0, min(1.0, opacity_pct / 100.0)))
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {a})"


def shell_alpha_qcolor(hex_color, opacity_pct):
    """Same as shell_alpha_color but returns a QColor for custom painting
    (the real floating shell's paintEvent) instead of a CSS rgba() string."""
    color = QColor(hex_color)
    if not color.isValid():
        color = QColor("#ffffff")
    color.setAlpha(round(255 * max(0.0, min(1.0, opacity_pct / 100.0))))
    return color


def blur_pixmap(pixmap, radius):
    """Bakes a Gaussian blur into an offscreen copy of pixmap via a throwaway
    QGraphicsScene (QGraphicsBlurEffect only applies live to on-screen
    widgets/items, not to a QPixmap directly). Downscales large pixmaps before
    blurring so CPU blur cost drops sharply on HiDPI displays."""
    if pixmap is None or pixmap.isNull() or radius <= 0:
        return pixmap
    dpr = pixmap.devicePixelRatio() or 1.0
    scale_factor = 0.5 if (pixmap.width() >= 120 and pixmap.height() >= 120) else 1.0
    if scale_factor < 1.0:
        sw = max(1, int(pixmap.width() * scale_factor))
        sh = max(1, int(pixmap.height() * scale_factor))
        work = pixmap.scaled(
            sw, sh,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        work.setDevicePixelRatio(1.0)
        work_radius = max(1.0, radius * scale_factor)
    else:
        work = pixmap
        work_radius = radius

    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(work)
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(work_radius)
    item.setGraphicsEffect(effect)
    scene.addItem(item)

    blurred = QPixmap(work.size())
    blurred.fill(Qt.GlobalColor.transparent)
    painter = QPainter(blurred)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    src_rect = QRectF(0, 0, work.width(), work.height())
    scene.render(painter, src_rect, src_rect)
    painter.end()

    if scale_factor < 1.0:
        result = blurred.scaled(
            pixmap.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        result.setDevicePixelRatio(dpr)
        return result
    blurred.setDevicePixelRatio(dpr)
    return blurred


def get_preset(settings):
    """Layout metrics for the selected timer style.

    Profiles created before styles existed still fall back to their stored
    size; once a style is saved, its layout is authoritative.
    """
    settings = settings or {}
    style = settings.get("style")
    key = STYLE_PRESETS.get(style) or settings.get("size") or DEFAULT_SIZE
    return SIZE_PRESETS.get(key, SIZE_PRESETS[DEFAULT_SIZE])


def format_minutes(total_minutes):
    h, m = divmod(int(round(total_minutes)), 60)
    return f"{h}h {m}m" if h else f"{m}m"


def _clamp_int(value, default, minimum, maximum):
    """Safely convert a persisted setting value to an integer in range."""
    if isinstance(value, bool):
        return default
    try:
        parsed = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, min(maximum, parsed))


def normalize_cycle_settings(settings):
    """Return a copy of settings with cycle fields clamped to supported bounds.

    Preserves all unrelated and unknown keys so older/newer profiles stay intact.
    """
    normalized = dict(settings or {})
    normalized["focus_minutes"] = _clamp_int(
        normalized.get("focus_minutes"),
        DEFAULT_SETTINGS["focus_minutes"],
        MIN_FOCUS_MINUTES,
        MAX_FOCUS_MINUTES,
    )
    normalized["short_break_minutes"] = _clamp_int(
        normalized.get("short_break_minutes"),
        DEFAULT_SETTINGS["short_break_minutes"],
        MIN_SHORT_BREAK_MINUTES,
        MAX_SHORT_BREAK_MINUTES,
    )
    normalized["long_break_minutes"] = _clamp_int(
        normalized.get("long_break_minutes"),
        DEFAULT_SETTINGS["long_break_minutes"],
        MIN_LONG_BREAK_MINUTES,
        MAX_LONG_BREAK_MINUTES,
    )
    normalized["sessions_until_long_break"] = _clamp_int(
        normalized.get("sessions_until_long_break"),
        DEFAULT_SETTINGS["sessions_until_long_break"],
        MIN_SESSIONS_UNTIL_LONG_BREAK,
        MAX_SESSIONS_UNTIL_LONG_BREAK,
    )
    return normalized


def completed_focus_today(sessions, today_iso=None):
    """Count completed focus sessions recorded for the given local ISO date."""
    target_date = today_iso or date.today().isoformat()
    count = 0
    for entry in sessions or ():
        if not isinstance(entry, dict):
            continue
        if entry.get("date") != target_date:
            continue
        entry_type = entry.get("type")
        if entry_type is None or entry_type == "focus":
            count += 1
    return count


def restore_focus_count(sessions, sessions_until_long_break, today_iso=None):
    """Restore today's in-cycle focus block count from saved session history."""
    cycle_total = _clamp_int(
        sessions_until_long_break,
        DEFAULT_SETTINGS["sessions_until_long_break"],
        MIN_SESSIONS_UNTIL_LONG_BREAK,
        MAX_SESSIONS_UNTIL_LONG_BREAK,
    )
    return completed_focus_today(sessions, today_iso) % cycle_total


def compute_dot_layout(
    total,
    base_dot,
    available_width,
    base_spacing=DOT_BASE_SPACING,
    min_dot=DOT_MIN_SIZE,
    min_spacing=DOT_MIN_SPACING,
):
    """Return (dot_size, spacing, compact) so cycle dots fit without overflow."""
    total = max(1, int(total))
    base_dot = max(min_dot, int(base_dot))
    available_width = max(1, int(available_width))
    if total * base_dot + (total - 1) * base_spacing <= available_width:
        return base_dot, base_spacing, False
    for spacing in range(base_spacing - 1, min_spacing - 1, -1):
        if total * base_dot + (total - 1) * spacing <= available_width:
            return base_dot, spacing, False
    if total > 1:
        max_dot = (available_width - (total - 1) * min_spacing) // total
        if max_dot >= min_dot:
            return min(base_dot, max_dot), min_spacing, False
    return base_dot, base_spacing, True


def session_stats(sessions=None):
    """Aggregates used by the medium/big island's extra rows."""
    sessions = get_sessions() if sessions is None else sessions
    today = date.today().isoformat()
    minutes_today = sum(s.get("actual_minutes", 0) for s in sessions if s.get("date") == today)
    count_today = sum(1 for s in sessions if s.get("date") == today)
    days = {s.get("date") for s in sessions if s.get("date")}
    streak = 0
    cursor = date.today()
    while cursor.isoformat() in days:
        streak += 1
        cursor -= timedelta(days=1)
    return {
        "minutes_today": minutes_today,
        "count_today": count_today,
        "streak": streak,
        "total_minutes": sum(s.get("actual_minutes", 0) for s in sessions),
    }


def _resolve_font_family(font_key):
    """Registers a bundled/user .ttf with Qt and returns its family name for
    use in native QSS (font-family:). Mirrors prep_station_ui.py's
    small_title_font_css() registration recipe. None means "system default"."""
    if not font_key or font_key == "system":
        return None
    if font_key in _font_family_cache:
        return _font_family_cache[font_key]
    family = None
    try:
        from ..ui_kit.fonts import get_all_fonts, register_application_font

        info = get_all_fonts(_addon_root()).get(font_key)
        if info and info.get("file"):
            if info.get("user"):
                font_path = os.path.join(_addon_root(), "user_files", "fonts", info["file"])
            else:
                font_path = os.path.join(_addon_root(), "system_files", "fonts", "system_fonts", info["file"])
            if os.path.exists(font_path):
                families = register_application_font(font_path)
                if families:
                    family = families[0]
    except Exception:
        family = None
    _font_family_cache[font_key] = family
    return family


def _sounds_dir():
    path = os.path.join(_addon_root(), "user_files", SOUNDS_SUBDIR)
    os.makedirs(path, exist_ok=True)
    return path


def _builtin_sound_path(sound_key):
    filename = BUILTIN_SOUNDS.get(sound_key)
    if not filename:
        return None
    bundled = os.path.join(_addon_root(), "system_files", "sounds", filename)
    if os.path.isfile(bundled):
        return bundled
    return ensure_builtin_sound_path(sound_key)


def _resolve_sound_path(settings, event="end"):
    sound_key = settings.get(f"{event}_sound") or (
        "soft_start" if event == "start" else "soft_bell"
    )
    if sound_key == "none":
        return None
    if sound_key != "custom":
        return _builtin_sound_path(sound_key)

    sound_file = (settings.get("sound_file") or "").strip()
    if sound_file:
        candidate = os.path.join(_sounds_dir(), sound_file)
        if os.path.exists(candidate):
            return candidate
    return _builtin_sound_path("soft_bell") if event == "end" else None


def import_sound_file(source_path):
    """Copies a user-picked audio file into user_files/pomodoro_sounds/ (so it
    rides the addon's media-zip sync, like Hashi Notes' note JSON mirrors) and
    returns the stored filename."""
    os.makedirs(_sounds_dir(), exist_ok=True)
    ext = os.path.splitext(source_path)[1].lower() or ".mp3"
    filename = f"{uuid.uuid4().hex}{ext}"
    shutil.copy(source_path, os.path.join(_sounds_dir(), filename))
    return filename


def _play_tone_fallback(path):
    """Use Anki's player if the native multimedia backend is unavailable."""
    try:
        from aqt.sound import av_player

        abs_path = os.path.abspath(path)
        if hasattr(av_player, "play_file"):
            av_player.play_file(abs_path)
            return
        from anki.sound import SoundOrVideoTag

        av_player.append_tags([SoundOrVideoTag(filename=abs_path)])
    except Exception as exc:
        print(f"Pomodoro: sound playback error: {exc}")


_macos_afplay_proc = None


def _reap_macos_afplay():
    global _macos_afplay_proc
    proc = _macos_afplay_proc
    _macos_afplay_proc = None
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=0.5)
            except Exception:
                proc.kill()
                try:
                    proc.wait(timeout=0.5)
                except Exception:
                    pass
    except Exception:
        pass


def _play_sound_macos(abs_path):
    """Play a cue asynchronously with macOS's built-in afplay utility."""
    global _macos_afplay_proc
    import subprocess
    import sys

    if sys.platform != "darwin" or not os.path.isfile("/usr/bin/afplay"):
        return False
    try:
        _reap_macos_afplay()
        _macos_afplay_proc = subprocess.Popen(
            ["/usr/bin/afplay", abs_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as exc:
        print(f"Pomodoro: afplay playback error: {exc}")
        return False


def _release_tone_player():
    """Release the audio backend, including device handles invalidated by sleep."""
    global _tone_player
    player, _tone_player = _tone_player, None
    if player is not None:
        try:
            player.stop()
            player.deleteLater()
        except RuntimeError:
            pass


def _tone_playback_error(_error, message, player=None):
    if player is not None and player is not _tone_player:
        return
    print(f"Pomodoro: native sound playback error: {message}")
    if _tone_player is not None:
        path = _tone_player.source().toLocalFile()
        _release_tone_player()
        if path:
            _play_tone_fallback(path)


def _play_sound(settings, event="end"):
    """Play cues independently of Anki's interruptible card-audio queue."""
    global _tone_player

    if not settings.get("sound_enabled", True):
        return
    path = _resolve_sound_path(settings, event)
    if not path:
        return
    if not os.path.isfile(path):
        print(f"Pomodoro: sound file not found: {path}")
        return
    abs_path = os.path.abspath(path)
    if _play_sound_macos(abs_path):
        return
    try:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

        # Reopen the current output for each cue: a long-lived device handle
        # can become silent after sleep or an audio-device change. Retain one
        # player at a time and release its output with it.
        _release_tone_player()
        player = QMediaPlayer(mw)
        _tone_player = player
        output = QAudioOutput(player)
        output.setVolume(1.0)
        player.setAudioOutput(output)
        player.errorOccurred.connect(lambda error, message: _tone_playback_error(error, message, player))
        player.setSource(QUrl.fromLocalFile(abs_path))
        if _tone_player is not player:
            return  # A synchronous load error already played the fallback.
        player.setPosition(0)
        player.play()
    except Exception as exc:
        print(f"Pomodoro: native audio unavailable: {exc}")
        _release_tone_player()
        _play_tone_fallback(abs_path)


def play_test_sound(event="end", sound_file=None, settings_override=None):
    """Preview a start/end tone regardless of the master sound toggle."""
    settings = dict(get_settings())
    if settings_override:
        for key in ("start_sound", "end_sound", "sound_file"):
            if key in settings_override:
                settings[key] = settings_override[key]
    settings["sound_enabled"] = True
    if sound_file is not None:
        settings["sound_file"] = sound_file
        settings["end_sound"] = "custom"
    _play_sound(settings, event)


def _position_centered(dialog, anchor=None):
    from aqt.qt import QApplication

    screen = None
    try:
        if anchor is not None:
            screen = anchor.window().screen()
    except Exception:
        screen = None
    if screen is None:
        screen = dialog.screen() or (QApplication.instance() and QApplication.instance().primaryScreen())
    if screen is None:
        return
    avail = screen.availableGeometry()
    x = avail.left() + (avail.width() - dialog.width()) // 2
    y = avail.top() + (avail.height() - dialog.height()) // 2
    dialog.move(x, y)


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ─── Persistence ────────────────────────────────────────────────────────────

def _default_settings():
    import copy

    return copy.deepcopy(DEFAULT_SETTINGS)


def get_settings():
    if not mw or not mw.col:
        return _default_settings()
    try:
        saved = mw.col.conf.get(SETTINGS_CONF_KEY, {}) or {}
        merged = _default_settings()
        merged.update(saved)

        # Migrate the old size-only model without rewriting the collection on
        # read. A custom legacy chime remains selected as the end tone.
        if "style" not in saved:
            merged["style"] = (
                "minimal" if saved.get("size", DEFAULT_SIZE) == "small"
                else "dashboard"
            )
        elif merged.get("style") not in STYLE_PRESETS:
            # The retired pet style opens in Dashboard. Existing profiles
            # open in Dashboard, the closest equivalent, without preserving an
            # unreachable value in the running timer.
            merged["style"] = "dashboard"
        if "end_sound" not in saved and saved.get("sound_file"):
            merged["end_sound"] = "custom"

        if merged.get("focus_mode") not in FOCUS_MODES:
            merged["focus_mode"] = DEFAULT_FOCUS_MODE
        try:
            merged["focus_cards"] = max(1, min(500, int(merged.get("focus_cards", DEFAULT_FOCUS_CARDS))))
        except (TypeError, ValueError):
            merged["focus_cards"] = DEFAULT_FOCUS_CARDS

        merged_colors = merged["colors"]
        saved_colors = saved.get("colors") or {}
        for mode in ("light", "dark"):
            merged_colors[mode].update(saved_colors.get(mode) or {})
        return normalize_cycle_settings(merged)
    except Exception:
        return _default_settings()


def save_settings(settings):
    if not mw or not mw.col:
        return
    settings = normalize_cycle_settings(settings)
    try:
        from ..core import config as _onigiri_config
        _onigiri_config.set_collection_config(SETTINGS_CONF_KEY, settings)
    except Exception as e:
        print(f"Pomodoro: settings save error: {e}")
    _write_json_mirror("settings.json", settings)


def get_sessions():
    if not mw or not mw.col:
        return []
    try:
        return list(mw.col.conf.get(SESSIONS_CONF_KEY, []))
    except Exception:
        return []


def _log_session(started_at, planned_minutes, actual_minutes, mode="time", planned_cards=None, cards_completed=None):
    sessions = get_sessions()
    entry = {
        "id": str(uuid.uuid4()),
        "date": date.today().isoformat(),
        "started_at": started_at,
        "completed_at": _now_iso(),
        "planned_minutes": planned_minutes,
        "actual_minutes": round(actual_minutes, 2),
        "type": "focus",
    }
    if mode == "cards":
        entry["mode"] = "cards"
        entry["planned_cards"] = int(planned_cards or 0)
        entry["cards_completed"] = int(cards_completed or 0)
    sessions.append(entry)
    sessions = sessions[-MAX_HISTORY:]
    if not mw or not mw.col:
        return
    try:
        from ..core import config as _onigiri_config
        _onigiri_config.set_collection_config(SESSIONS_CONF_KEY, sessions)
    except Exception as e:
        print(f"Pomodoro: session log error: {e}")
    _write_json_mirror("sessions.json", sessions)


# ─── Persistence: user_files JSON mirror ──────────────────────────────────────

def _mirror_dir():
    path = os.path.join(_addon_root(), "user_files", "pomodoro")
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass
    return path


def _write_json_mirror(filename, data):
    try:
        path = os.path.join(_mirror_dir(), filename)
        safe_storage.atomic_write_json(path, data)
    except Exception as e:
        print(f"Pomodoro: mirror write error: {e}")


# ─── Timer state machine (window-independent singleton) ───────────────────────

class PomodoroTimer(QObject):
    tick = pyqtSignal()
    phase_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.session_type = "focus"
        self._state_date = date.today().isoformat()
        self._col_loaded = bool(mw and mw.col)
        self.focus_count = restore_focus_count(
            get_sessions(),
            self.settings["sessions_until_long_break"],
            self._state_date,
        )
        self._phase_started_at = None
        self.running = False
        self._paused_by_user = False
        self._deadline = None
        self.cards_completed = 0
        self._elapsed_focus_seconds = 0.0
        self._focus_run_started_at = None
        self.remaining_seconds = self.phase_length_seconds()
        self._qtimer = QTimer(self)
        self._qtimer.setInterval(1000)
        self._qtimer.timeout.connect(self._on_tick)
        self._hooks_registered = False
        self._register_hooks()

    def _register_hooks(self):
        if self._hooks_registered:
            return
        try:
            gui_hooks.reviewer_did_answer_card.append(self._on_card_answered)
        except Exception:
            pass
        try:
            if hasattr(gui_hooks, "state_did_undo"):
                gui_hooks.state_did_undo.append(self._on_undo)
        except Exception:
            pass
        self._hooks_registered = True

    def dispose(self):
        if not self._hooks_registered:
            return
        self._hooks_registered = False
        try:
            gui_hooks.reviewer_did_answer_card.remove(self._on_card_answered)
        except Exception:
            pass
        try:
            if hasattr(gui_hooks, "state_did_undo"):
                gui_hooks.state_did_undo.remove(self._on_undo)
        except Exception:
            pass

    def is_card_mode(self):
        return self.settings.get("focus_mode", DEFAULT_FOCUS_MODE) == "cards"

    def is_card_focus(self):
        return self.session_type == "focus" and self.is_card_mode()

    def focus_cards_target(self):
        try:
            return max(1, min(500, int(self.settings.get("focus_cards", DEFAULT_FOCUS_CARDS))))
        except (TypeError, ValueError):
            return DEFAULT_FOCUS_CARDS

    def cards_remaining(self):
        return max(0, self.focus_cards_target() - self.cards_completed)

    def _accum_focus_elapsed(self):
        if self._focus_run_started_at is not None:
            self._elapsed_focus_seconds += max(0.0, time.monotonic() - self._focus_run_started_at)
            self._focus_run_started_at = None

    def sync_from_collection(self):
        """Hydrate settings and today's completed focus count from mw.col."""
        self.settings = get_settings()
        self._state_date = date.today().isoformat()
        self._col_loaded = bool(mw and mw.col)
        if not self.running and self._phase_started_at is None:
            self.focus_count = restore_focus_count(
                get_sessions(),
                self.settings["sessions_until_long_break"],
                self._state_date,
            )
            self.remaining_seconds = self.phase_length_seconds()
        self.tick.emit()

    def refresh_day(self):
        """Roll over the in-cycle counter when the local calendar date changes."""
        today = date.today().isoformat()
        if today == self._state_date:
            return False
        self._state_date = today
        self.focus_count = restore_focus_count(
            get_sessions(),
            self.settings["sessions_until_long_break"],
            today,
        )
        self.tick.emit()
        return True

    def phase_length_seconds(self):
        minutes = {
            "focus": self.settings["focus_minutes"],
            "short_break": self.settings["short_break_minutes"],
            "long_break": self.settings["long_break_minutes"],
        }[self.session_type]
        return max(1, int(minutes)) * 60

    def apply_settings(self, settings):
        """Update timer configuration and refresh idle duration immediately."""
        old_mode = self.settings.get("focus_mode", DEFAULT_FOCUS_MODE)
        new_mode = settings.get("focus_mode", DEFAULT_FOCUS_MODE)
        previous_cycle = self.settings["sessions_until_long_break"]
        self.settings = normalize_cycle_settings(settings)
        if not self.refresh_day() and previous_cycle != self.settings["sessions_until_long_break"]:
            self.focus_count = restore_focus_count(
                get_sessions(), self.settings["sessions_until_long_break"], self._state_date
            )
        if not self.running and self._phase_started_at is None:
            self.remaining_seconds = self.phase_length_seconds()
            self.cards_completed = 0
            self._elapsed_focus_seconds = 0.0
            self._focus_run_started_at = None
        elif self.session_type == "focus" and old_mode != new_mode:
            if new_mode == "cards":
                self._qtimer.stop()
                self._deadline = None
                if self.running:
                    self._focus_run_started_at = time.monotonic()
            else:
                self._accum_focus_elapsed()
                self.remaining_seconds = self.phase_length_seconds()
                if self.running:
                    self._deadline = time.time() + self.remaining_seconds
                    self._qtimer.start()
        self.tick.emit()

    def start(self):
        if self.running:
            return
        self.refresh_day()
        if self.is_card_focus():
            beginning_phase = self.cards_completed == 0 and self._phase_started_at is None
            if self._phase_started_at is None:
                self._phase_started_at = _now_iso()
            self.running = True
            self._paused_by_user = False
            self._deadline = None
            self._focus_run_started_at = time.monotonic()
            self._qtimer.stop()
            if beginning_phase:
                _play_sound(self.settings, "start")
            self.tick.emit()
            return
        beginning_phase = self.remaining_seconds >= self.phase_length_seconds()
        if self.session_type == "focus" and self._phase_started_at is None:
            self._phase_started_at = _now_iso()
        self.running = True
        self._paused_by_user = False
        # Wall time includes system suspension; QTimer only emits once on
        # wake even if hundreds of intervals elapsed while the laptop slept.
        self._deadline = time.time() + self.remaining_seconds
        self._qtimer.start()
        if beginning_phase:
            _play_sound(self.settings, "start")
        self.tick.emit()

    def pause(self):
        if self.running:
            if self.is_card_focus():
                self._accum_focus_elapsed()
            else:
                self._update_remaining()
        self.running = False
        self._paused_by_user = True
        self._deadline = None
        self._qtimer.stop()
        self.tick.emit()

    def reset(self):
        self.refresh_day()
        self.running = False
        self._paused_by_user = False
        self._deadline = None
        self._qtimer.stop()
        self.remaining_seconds = self.phase_length_seconds()
        self.cards_completed = 0
        self._elapsed_focus_seconds = 0.0
        self._focus_run_started_at = None
        self._phase_started_at = None
        self.tick.emit()

    def skip(self):
        # Skip is an explicit user action, so it always starts the next phase
        # immediately regardless of the auto-start-next preference.
        self._advance(auto_start=True)

    def _on_card_answered(self, reviewer=None, card=None, ease=None):
        if not self.is_card_focus() or self._paused_by_user:
            return
        self.refresh_day()
        if not self.running:
            beginning_phase = self.cards_completed == 0 and self._phase_started_at is None
            if self._phase_started_at is None:
                self._phase_started_at = _now_iso()
            self.running = True
            self._deadline = None
            self._focus_run_started_at = time.monotonic()
            self._qtimer.stop()
            if beginning_phase:
                _play_sound(self.settings, "start")
        self.cards_completed += 1
        if self.cards_completed >= self.focus_cards_target():
            self._complete_phase()
        else:
            self.tick.emit()

    def _on_undo(self, changes=None):
        if not self.is_card_focus() or self._paused_by_user:
            return
        if not mw or getattr(mw, "state", None) != "review":
            return
        if changes is not None and hasattr(changes, "study_queues") and not changes.study_queues:
            return
        if self.cards_completed > 0:
            self.cards_completed -= 1
            self.tick.emit()

    def _update_remaining(self):
        if self._deadline is not None:
            self.remaining_seconds = max(0, math.ceil(self._deadline - time.time()))

    def _on_tick(self):
        if not self.running or self.is_card_focus():
            return
        self.refresh_day()
        self._update_remaining()
        if self.remaining_seconds <= 0:
            self._complete_phase()
        else:
            self.tick.emit()

    def _complete_phase(self):
        self.refresh_day()
        # Stop before emitting signals/notifications so queued timeouts cannot
        # log or announce the same phase twice.
        was_card_focus = self.is_card_focus()
        if was_card_focus:
            self._accum_focus_elapsed()
        self.running = False
        self._deadline = None
        self._qtimer.stop()
        if self.session_type == "focus":
            if was_card_focus:
                actual_minutes = self._elapsed_focus_seconds / 60.0
                _log_session(
                    self._phase_started_at or _now_iso(),
                    self.settings["focus_minutes"],
                    actual_minutes,
                    mode="cards",
                    planned_cards=self.focus_cards_target(),
                    cards_completed=self.cards_completed,
                )
                tooltip(tr("pomodoro_focus_cards_done", "Card goal complete! Time for a break."))
            else:
                planned = self.settings["focus_minutes"]
                _log_session(self._phase_started_at or _now_iso(), planned, planned)
                tooltip(tr("pomodoro_focus_done", "Focus session complete! Time for a break."))
        else:
            tooltip(tr("pomodoro_break_done", "Break's over. Ready to focus?"))
        _play_sound(self.settings, "end")
        self._advance(auto_start=self.settings.get("auto_start_next_phase", True))

    def _advance(self, auto_start=True):
        self.refresh_day()
        if self.session_type == "focus":
            self.focus_count += 1
            if self.focus_count >= self.settings["sessions_until_long_break"]:
                self.session_type = "long_break"
                self.focus_count = 0
            else:
                self.session_type = "short_break"
        else:
            self.session_type = "focus"
        self._phase_started_at = None
        self._paused_by_user = False
        self.cards_completed = 0
        self._elapsed_focus_seconds = 0.0
        self._focus_run_started_at = None
        self.remaining_seconds = self.phase_length_seconds()
        self.running = bool(auto_start)
        if self.running:
            if self.session_type == "focus":
                self._phase_started_at = _now_iso()
            if self.is_card_focus():
                self._deadline = None
                self._focus_run_started_at = time.monotonic()
                self._qtimer.stop()
            else:
                self._deadline = time.time() + self.remaining_seconds
                self._qtimer.start()
        else:
            self._deadline = None
            self._qtimer.stop()
        self.phase_changed.emit()


def get_timer():
    global _timer
    if _timer is None:
        _timer = PomodoroTimer()
    elif not _timer._col_loaded and mw and mw.col:
        _timer.sync_from_collection()
    else:
        _timer.refresh_day()
    return _timer


# ─── Floating island ────────────────────────────────────────────────────────

class _PomoShellFrame(QFrame):
    """Paints its own background/border instead of relying on QSS, so a live
    blurred backdrop pixmap (captured from behind the window - see
    PomodoroWidget._refresh_shell_backdrop) can be layered under the
    translucent shell tint for a real frosted-glass look."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._backdrop = None
        self._tint = QColor(255, 255, 255, 255)
        self._border = QColor("#e5e7eb")
        self._radius = 18.0

    def set_appearance(self, backdrop_pixmap, tint_color, border_color, radius=18.0):
        self._backdrop = backdrop_pixmap
        self._tint = tint_color
        self._border = border_color
        self._radius = radius
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)

        painter.save()
        painter.setClipPath(path)
        if self._backdrop is not None and not self._backdrop.isNull():
            painter.drawPixmap(self.rect(), self._backdrop, self._backdrop.rect())
        painter.fillPath(path, QBrush(self._tint))
        painter.restore()

        pen = QPen(self._border)
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, self._radius, self._radius)


class _PomoProgressBar(QWidget):
    """Thin rounded phase-progress bar (medium/big islands only)."""

    def __init__(self, height, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self._fraction = 0.0
        self._track = QColor(0, 0, 0, 40)
        self._fill = QColor("#00A982")

    def set_colors(self, track, fill):
        next_track = QColor(track)
        next_fill = QColor(fill)
        if next_track != self._track or next_fill != self._fill:
            self._track = next_track
            self._fill = next_fill
            self.update()

    def set_fraction(self, fraction):
        fraction = max(0.0, min(1.0, float(fraction)))
        if abs(fraction - self._fraction) > 0.0005:
            self._fraction = fraction
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        radius = self.height() / 2.0
        painter.setBrush(QBrush(self._track))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        width = self.width() * self._fraction
        if width > 0:
            painter.setBrush(QBrush(self._fill))
            painter.drawRoundedRect(QRectF(0, 0, max(width, self.height()), self.height()), radius, radius)


class PomodoroIslandView(_PomoShellFrame):
    """The island's whole shell content, built purely from a settings dict.

    Both the real floating window (PomodoroWidget) and the Settings preview
    (settings/_page_pomodoro.py) instantiate this same class, so the preview
    is the real thing rather than a look-alike. `callbacks` is None in the
    preview, which also skips wiring the buttons."""

    def __init__(self, settings, dark, callbacks=None, parent=None):
        super().__init__(parent)
        self.callbacks = callbacks or {}
        self.settings = settings
        self.dark = dark
        self.pal = _palette(dark, settings)
        self.preset = get_preset(settings)
        self._state = {
            "phase": "focus",
            "remaining": 0,
            "total": 1,
            "focus_count": 0,
            "cycle_total": 4,
            "running": False,
            "focus_mode": DEFAULT_FOCUS_MODE,
            "cards_completed": 0,
            "cards_target": DEFAULT_FOCUS_CARDS,
        }
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._body = None
        self._build()

    # ─── Construction ────────────────────────────────────────────────────

    def _build(self):
        if self._body is not None:
            self._outer.removeWidget(self._body)
            # setParent(None) first: deleteLater alone leaves the old body
            # painted on top of the new one until the event loop runs.
            self._body.setParent(None)
            self._body.deleteLater()
        preset = self.preset
        # New child widgets, so every refresh() cache is stale.
        self._icon_sig = self._dots_sig = self._stats_sig = self._time_compact = None
        # No stylesheet on the body: a selector-less rule here ("background:
        # transparent") would cascade to every child and beat the shell's
        # QToolButton#pomoPlay / QFrame#pomoIslandTile backgrounds. A plain
        # QWidget paints nothing anyway.
        self._body = body = QWidget(self)
        layout = QVBoxLayout(body)
        left, top, right, bottom = preset["pad"]
        layout.setContentsMargins(left, top, right, bottom)
        layout.setSpacing(preset["spacing"])

        layout.addWidget(self._build_topbar())

        self.time_label = QLabel()
        self.time_label.setObjectName("pomoTime")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        rows = preset["rows"]
        self.time_label.setVisible(True)
        layout.addWidget(self.time_label)

        self.progress_bar = None
        if "progress" in rows:
            self.progress_bar = _PomoProgressBar(6 if preset["dot"] < 16 else 8)
            layout.addWidget(self.progress_bar)

        self.dots_row = QHBoxLayout()
        self.dots_row.setSpacing(5)
        self.dots_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(self.dots_row)

        self.meta_label = None
        if "meta" in rows:
            self.meta_label = QLabel()
            self.meta_label.setObjectName("pomoMeta")
            self.meta_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.meta_label)

        self.stat_values = {}
        if "stats" in rows:
            layout.addWidget(self._build_stats_row())

        layout.addLayout(self._build_controls())

        self._outer.addWidget(body)
        self.setStyleSheet(self._shell_qss())
        self.refresh()

    def _build_topbar(self):
        preset = self.preset
        self.topbar = QFrame()
        self.topbar.setObjectName("pomoTopbar")
        self.topbar.setFixedHeight(preset["topbar_h"])
        self.topbar.setCursor(
            Qt.CursorShape.SizeAllCursor if self.callbacks else Qt.CursorShape.ArrowCursor
        )
        top = QHBoxLayout(self.topbar)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)

        self.topbar_icon = QLabel()
        self.phase_label = QLabel()
        self.phase_label.setObjectName("pomoPhase")

        chip = preset["chip"]
        self.stats_btn = QToolButton()
        self.stats_btn.setFixedSize(chip, chip)
        self.stats_btn.setCursor(Qt.CursorShape.ArrowCursor)
        self.stats_btn.setToolTip(tr("pomodoro_stats_title", "Pomodoro Stats"))

        self.close_btn = QToolButton()
        self.close_btn.setText("✕")
        self.close_btn.setFixedSize(chip, chip)
        self.close_btn.setCursor(Qt.CursorShape.ArrowCursor)
        self.close_btn.setToolTip(tr("pomodoro_close", "Close"))

        self._connect(self.stats_btn, "stats")
        self._connect(self.close_btn, "close")

        top.addWidget(self.topbar_icon)
        top.addWidget(self.phase_label)
        top.addStretch()
        top.addWidget(self.stats_btn)
        top.addWidget(self.close_btn)
        return self.topbar

    def _build_stats_row(self):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        tiles = (
            ("minutes_today", tr("pomodoro_today", "Today")),
            ("count_today", tr("pomodoro_sessions", "Sessions")),
            ("streak", tr("pomodoro_streak_short", "Streak")),
        )
        for key, label_text in tiles:
            tile = QFrame()
            tile.setObjectName("pomoIslandTile")
            tile_layout = QVBoxLayout(tile)
            tile_layout.setContentsMargins(8, 6, 8, 6)
            tile_layout.setSpacing(1)
            caption = QLabel(label_text.upper())
            caption.setObjectName("pomoTileCaption")
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value = QLabel("—")
            value.setObjectName("pomoTileValue")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tile_layout.addWidget(caption)
            tile_layout.addWidget(value)
            self.stat_values[key] = value
            layout.addWidget(tile, 1)
        return row

    def _build_controls(self):
        preset = self.preset
        controls = QHBoxLayout()
        controls.setSpacing(10)

        self.reset_btn = QToolButton()
        self.reset_btn.setText("⟲")
        self.reset_btn.setFixedSize(preset["btn"], preset["btn"])
        self.reset_btn.setToolTip(tr("pomodoro_reset", "Reset"))
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.play_btn = QToolButton()
        self.play_btn.setObjectName("pomoPlay")
        self.play_btn.setFixedSize(preset["play"], preset["play"])
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.skip_btn = QToolButton()
        self.skip_btn.setText("⏭")
        self.skip_btn.setFixedSize(preset["btn"], preset["btn"])
        self.skip_btn.setToolTip(tr("pomodoro_skip", "Skip"))
        self.skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._connect(self.reset_btn, "reset")
        self._connect(self.play_btn, "play")
        self._connect(self.skip_btn, "skip")

        controls.addStretch()
        controls.addWidget(self.reset_btn)
        controls.addWidget(self.play_btn)
        controls.addWidget(self.skip_btn)
        controls.addStretch()
        return controls

    def _connect(self, button, name):
        handler = self.callbacks.get(name)
        if handler is not None:
            button.clicked.connect(handler)
            return
        # No callbacks at all means this is the static Settings preview: kill
        # the hover states too (WA_TransparentForMouseEvents doesn't inherit,
        # so setting it on the island alone wouldn't cover the buttons).
        if not self.callbacks:
            button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            button.setCursor(Qt.CursorShape.ArrowCursor)

    # ─── Styling ─────────────────────────────────────────────────────────

    def _shell_qss(self):
        register_poppins_qt(_addon_root())
        pal = self.pal
        preset = self.preset
        family = _resolve_font_family(self.settings.get("font_key", "system"))
        # Allo Variable is the add-on default; use it unless a custom font is chosen.
        digits_font = f"font-family: '{family}';" if family else "font-family: 'Allo Variable';"
        tile_bg = shell_alpha_color(pal["icon"], 10)
        return f"""
            QWidget {{ font-family: 'Allo Variable'; color: {pal['fg']}; }}
            QFrame#pomoTopbar {{ background: transparent; font-family: 'Allo Variable'; }}
            QLabel#pomoPhase {{ color: {pal['icon']}; font-size: {preset['phase_px']}px; font-weight: 500;
                letter-spacing: 1px; text-transform: uppercase; background: transparent; font-family: 'Allo Variable'; }}
            QLabel#pomoTime {{ color: {pal['digits']}; font-size: {preset['time_px']}px; font-weight: 500; background: transparent; {digits_font} }}
            QLabel#pomoMeta {{ color: {pal['icon']}; font-size: {max(9, preset['phase_px'] - 1)}px; font-weight: 500;
                letter-spacing: 0.5px; background: transparent; font-family: 'Allo Variable'; }}
            QFrame#pomoIslandTile {{ background: {tile_bg}; border: 1px solid {shell_alpha_color(pal['icon'], 18)}; border-radius: 10px; }}
            QLabel#pomoTileCaption {{ color: {pal['icon']}; font-size: 8px; font-weight: 500; letter-spacing: 1px; background: transparent; font-family: 'Allo Variable'; }}
            QLabel#pomoTileValue {{ color: {pal['digits']}; font-size: 14px; font-weight: 500; background: transparent; {digits_font} }}
            QToolButton {{ background: transparent; border: none; border-radius: 8px; color: {pal['icon']}; font-size: {round(preset['btn'] / 2)}px; }}
            QToolButton:hover {{ background: {pal['hover']}; }}
            QToolButton#pomoPlay {{ background: {pal['accent']}; color: white; border-radius: {round(preset['play'] / 2)}px;
                font-size: {round(preset['play'] * 0.42)}px; font-weight: 500; }}
            QToolButton#pomoPlay:hover {{ background: {pal['accent']}; }}
        """

    def apply_settings(self, settings, dark, backdrop_pixmap=None):
        """Re-applies a (possibly edited) settings dict - rebuilds the whole
        body when the size preset changed, restyles in place otherwise."""
        size_changed = get_preset(settings) is not self.preset
        self.settings = settings
        self.dark = dark
        self.pal = _palette(dark, settings)
        self.preset = get_preset(settings)
        if size_changed:
            self._build()
        else:
            self.setStyleSheet(self._shell_qss())
            self.refresh()
        self.apply_shell_appearance(backdrop_pixmap)

    def apply_shell_appearance(self, backdrop_pixmap=None):
        tint = shell_alpha_qcolor(self.pal["shell"], self.settings.get("shell_opacity", 100))
        self.set_appearance(backdrop_pixmap, tint, QColor(self.pal["border"]), self.preset["radius"])

    # ─── State ───────────────────────────────────────────────────────────

    def set_state(
        self,
        phase,
        remaining,
        total,
        focus_count,
        cycle_total,
        running,
        focus_mode=DEFAULT_FOCUS_MODE,
        cards_completed=0,
        cards_target=DEFAULT_FOCUS_CARDS,
    ):
        self._state = {
            "phase": phase,
            "remaining": remaining,
            "total": max(1, total),
            "focus_count": focus_count,
            "cycle_total": max(1, cycle_total),
            "running": running,
            "focus_mode": focus_mode if focus_mode in FOCUS_MODES else DEFAULT_FOCUS_MODE,
            "cards_completed": max(0, int(cards_completed or 0)),
            "cards_target": max(1, int(cards_target or DEFAULT_FOCUS_CARDS)),
        }
        self.refresh()

    @staticmethod
    def _format_time(total_seconds):
        total_seconds = max(0, int(total_seconds))
        m, s = divmod(total_seconds, 60)
        return f"{m:02d}:{s:02d}"

    @staticmethod
    def _phase_name(phase):
        return {
            "focus": tr("pomodoro_focus", "Focus"),
            "short_break": tr("pomodoro_short_break", "Short Break"),
            "long_break": tr("pomodoro_long_break", "Long Break"),
        }.get(phase, phase)

    def _next_phase(self):
        state = self._state
        if state["phase"] != "focus":
            return "focus"
        if state["focus_count"] + 1 >= state["cycle_total"]:
            return "long_break"
        return "short_break"

    def refresh(self):
        """Runs once per second while the timer ticks, so everything costly
        (icon rasterization, dot rebuilds, the collection read behind the stats
        tiles) is guarded by a signature and only redone when it changed."""
        state = self._state
        pal = self.pal
        icon_value = self.settings.get("icon") or DEFAULT_ICON

        icon_sig = (icon_value, pal["accent"], pal["icon"], self.preset["icon"])
        if icon_sig != getattr(self, "_icon_sig", None):
            self._icon_sig = icon_sig
            self.topbar_icon.setPixmap(render_icon_pixmap(_addon_root(), icon_value, pal["accent"], self.preset["icon"]))
            self.stats_btn.setIcon(_tinted_icon(_system_icon_path("stats.svg"), pal["icon"], self.preset["icon"] - 2))

        is_card_focus = state["phase"] == "focus" and state.get("focus_mode") == "cards"
        if is_card_focus:
            completed = state.get("cards_completed", 0)
            target = max(1, state.get("cards_target", DEFAULT_FOCUS_CARDS))
            phase_text = tr("pomodoro_cards", "Cards")
            time_text = f"{completed}/{target}"
            progress_fraction = completed / float(target)
            cards_left = max(0, target - completed)
            time_tooltip = tr("pomodoro_cards_left", "{n} cards left").replace("{n}", str(cards_left))
        else:
            phase_text = self._phase_name(state["phase"])
            time_text = self._format_time(state["remaining"])
            progress_fraction = 1.0 - state["remaining"] / float(state["total"])
            time_tooltip = ""

        if self.phase_label.text() != phase_text:
            self.phase_label.setText(phase_text)
        if self.time_label.text() != time_text:
            self.time_label.setText(time_text)
        if self.time_label.toolTip() != time_tooltip:
            self.time_label.setToolTip(time_tooltip)
        compact_time = len(time_text) > 5
        if compact_time != getattr(self, "_time_compact", None):
            self._time_compact = compact_time
            if compact_time:
                px = max(24, round(self.preset["time_px"] * 0.76))
                self.time_label.setStyleSheet(f"font-size: {px}px;")
            else:
                self.time_label.setStyleSheet("")
        play_text = "⏸" if state["running"] else "▶"
        if self.play_btn.text() != play_text:
            self.play_btn.setText(play_text)

        if self.progress_bar is not None:
            # QColor can't parse an "rgba(...)" string - the track needs the
            # QColor-returning helper, not the CSS one.
            bar_color_sig = (pal["icon"], pal["accent"])
            if bar_color_sig != getattr(self, "_bar_color_sig", None):
                self._bar_color_sig = bar_color_sig
                self.progress_bar.set_colors(shell_alpha_qcolor(pal["icon"], 22), pal["accent"])
            self.progress_bar.set_fraction(progress_fraction)

        dots_sig = (icon_sig, state["focus_count"], state["cycle_total"])
        if dots_sig != getattr(self, "_dots_sig", None):
            self._dots_sig = dots_sig
            self._rebuild_dots()

        if self.meta_label is not None:
            meta_sig = (state["phase"], state["focus_count"], state["cycle_total"])
            if meta_sig != getattr(self, "_meta_sig", None):
                self._meta_sig = meta_sig
                self.meta_label.setText("{}  ·  {} {}".format(
                    tr("pomodoro_session_of", "Session {n} of {total}")
                    .replace("{n}", str(min(state["focus_count"] + 1, state["cycle_total"])))
                    .replace("{total}", str(state["cycle_total"])),
                    tr("pomodoro_next", "Next:"),
                    self._phase_name(self._next_phase()),
                ))

        # Sessions are only ever logged when a focus phase completes, so the
        # tiles only need refreshing when the phase/cycle position moves.
        stats_sig = (state["phase"], state["focus_count"])
        if self.stat_values and stats_sig != getattr(self, "_stats_sig", None):
            self._stats_sig = stats_sig
            stats = session_stats()
            self.stat_values["minutes_today"].setText(format_minutes(stats["minutes_today"]))
            self.stat_values["count_today"].setText(str(stats["count_today"]))
            self.stat_values["streak"].setText("{}d".format(stats["streak"]))

    def _rebuild_dots(self):
        while self.dots_row.count():
            item = self.dots_row.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        state = self._state
        total = max(1, int(state["cycle_total"]))
        filled = min(max(0, int(state["focus_count"])), total)
        icon_value = self.settings.get("icon") or DEFAULT_ICON
        preset = self.preset
        available_width = (
            preset["window"][0]
            - ISLAND_OUTER_MARGIN * 2
            - preset["pad"][0]
            - preset["pad"][2]
        )
        dot_size, dot_spacing, compact = compute_dot_layout(
            total, preset["dot"], available_width
        )
        self.dots_row.setSpacing(dot_spacing)
        if compact:
            icon_label = QLabel()
            icon_label.setPixmap(
                render_icon_pixmap(_addon_root(), icon_value, self.pal["accent"], preset["dot"])
            )
            count_label = QLabel(f"{filled} / {total}")
            count_label.setObjectName("pomoMeta")
            self.dots_row.addWidget(icon_label)
            self.dots_row.addWidget(count_label)
            return
        for i in range(total):
            label = QLabel()
            filled_slot = i < filled
            color = self.pal["accent"] if filled_slot else self.pal["icon"]
            label.setPixmap(render_icon_pixmap(_addon_root(), icon_value, color, dot_size))
            if not filled_slot:
                effect = QGraphicsOpacityEffect(label)
                effect.setOpacity(0.35)
                label.setGraphicsEffect(effect)
            self.dots_row.addWidget(label)


class PomodoroWidget(QDialog):
    """Frameless floating timer. Copies HashiNotePopup's shell recipe from
    hashi_notes.py: a native Tool window with a slim draggable topbar, since
    the countdown itself owns no state — closing this just hides the view,
    PomodoroTimer keeps ticking underneath."""

    def __init__(self, parent=None):
        super().__init__(parent or mw)
        self._cleaned_up = False
        self.finished.connect(self._cleanup)
        self.dark = _is_dark_mode()
        self.timer = get_timer()
        self._kioku_window = kioku.uses_kioku_webviews()
        self.pal = _palette(self.dark, self.timer.settings)
        self._drag_pos = None
        self._drag_snapshot = None
        self._drag_snapshot_origin = None
        self._last_backdrop_refresh = 0.0
        self._backdrop_throttle_timer = QTimer(self)
        self._backdrop_throttle_timer.setSingleShot(True)
        self._backdrop_throttle_timer.setInterval(40)
        self._backdrop_throttle_timer.timeout.connect(self._flush_drag_backdrop)

        self.setWindowTitle(tr("pomodoro_window_title"))
        self.setWindowFlags(
            (Qt.WindowType.Dialog if self._kioku_window else Qt.WindowType.Tool)
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(*get_preset(self.timer.settings)["window"])

        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            ISLAND_OUTER_MARGIN,
            ISLAND_OUTER_MARGIN,
            ISLAND_OUTER_MARGIN,
            ISLAND_OUTER_MARGIN,
        )

        self.shell = shell = PomodoroIslandView(
            self.timer.settings,
            self.dark,
            callbacks={
                "stats": self._open_stats,
                "close": self.close,
                "play": self._on_play_pause,
                "reset": self._on_reset,
                "skip": self._on_skip,
            },
        )
        shell.setObjectName("pomoShell")
        outer.addWidget(shell)
        self.topbar = shell.topbar

        self.timer.tick.connect(self._refresh)
        self.timer.phase_changed.connect(self._refresh_full)

        self._apply_shell_appearance()
        self._refresh_full()

    def reload_appearance(self):
        """Re-reads the saved settings into the open island (called after the
        Settings dialog saves, so size/colors apply without reopening)."""
        self.timer.apply_settings(get_settings())
        self.pal = _palette(self.dark, self.timer.settings)
        self.setFixedSize(*get_preset(self.timer.settings)["window"])
        self.shell.apply_settings(self.timer.settings, self.dark)
        self.topbar = self.shell.topbar
        self._refresh_full()
        self._refresh_static_backdrop()

    def _apply_shell_appearance(self, backdrop_pixmap=None):
        self.shell.apply_shell_appearance(backdrop_pixmap)

    def _grab_screen_pixmap(self):
        """Grabs the whole current screen, hiding this window (via full
        transparency, not hide()/show(), so an active drag's mouse grab
        isn't dropped) for the instant of the capture so it doesn't capture
        itself."""
        if getattr(self, "_grabbing_screen", False):
            return None, None
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return None, None
        self._grabbing_screen = True
        prior_opacity = self.windowOpacity()
        try:
            self.setWindowOpacity(0.0)
            QApplication.processEvents()
            pixmap = screen.grabWindow(0)
        finally:
            self.setWindowOpacity(prior_opacity)
            self._grabbing_screen = False
        geo = screen.geometry()
        if pixmap is not None and not pixmap.isNull() and geo.width() > 0:
            ratio = pixmap.width() / geo.width()
            pixmap.setDevicePixelRatio(ratio if ratio > 0 else 1.0)
        return pixmap, geo.topLeft()

    def _refresh_shell_backdrop(self):
        """Crops+blurs the region of self._drag_snapshot currently behind the
        shell. Cheap (crop then blur a small region), so it can run on every
        mouseMoveEvent while dragging for a live frosted-glass effect."""
        blur_pct = self.timer.settings.get("shell_blur", 0)
        snapshot = self._drag_snapshot
        if blur_pct <= 0 or snapshot is None or snapshot.isNull():
            self._apply_shell_appearance(None)
            return
        ratio = snapshot.devicePixelRatio() or 1.0
        top_left = self.shell.mapToGlobal(QPoint(0, 0)) - self._drag_snapshot_origin
        crop_rect = QRect(
            round(top_left.x() * ratio),
            round(top_left.y() * ratio),
            round(self.shell.width() * ratio),
            round(self.shell.height() * ratio),
        )
        cropped = snapshot.copy(crop_rect)
        cropped.setDevicePixelRatio(ratio)
        blurred = blur_pixmap(cropped, blur_pct * 0.2 * ratio)
        self._apply_shell_appearance(blurred)

    def _refresh_static_backdrop(self):
        """One-off capture for when the island isn't being dragged (on open) -
        the big full-screen snapshot is discarded right after use."""
        if self._kioku_window or self.timer.settings.get("shell_blur", 0) <= 0:
            self._apply_shell_appearance(None)
            return
        pixmap, origin = self._grab_screen_pixmap()
        if pixmap is None or pixmap.isNull():
            self._apply_shell_appearance(None)
            return
        self._drag_snapshot = pixmap
        self._drag_snapshot_origin = origin
        self._refresh_shell_backdrop()
        self._drag_snapshot = None
        self._drag_snapshot_origin = None

    def present(self, anchor):
        if not self._kioku_window:
            _position_centered(self, anchor)
        self.show()
        self.raise_()
        self.activateWindow()
        self._refresh_static_backdrop()

    def _refresh(self):
        timer = self.timer
        self.shell.set_state(
            timer.session_type,
            timer.remaining_seconds,
            timer.phase_length_seconds(),
            timer.focus_count,
            max(1, timer.settings.get("sessions_until_long_break", 4)),
            timer.running,
            timer.settings.get("focus_mode", DEFAULT_FOCUS_MODE),
            timer.cards_completed,
            timer.focus_cards_target(),
        )

    def _refresh_full(self):
        self._refresh()

    def _on_play_pause(self):
        if self.timer.running:
            self.timer.pause()
        else:
            self.timer.start()

    def _on_reset(self):
        self.timer.reset()

    def _on_skip(self):
        self.timer.skip()

    def _open_stats(self):
        open_stats_dialog(self.parent())

    def _topbar_at(self, event):
        # mapFrom walks the whole ancestor chain (the topbar now lives inside
        # the island view's body widget, not directly under this dialog).
        pos = event.position().toPoint()
        return self.topbar.rect().contains(self.topbar.mapFrom(self, pos))

    def mousePressEvent(self, event):
        if not self._kioku_window and event.button() == Qt.MouseButton.LeftButton and self._topbar_at(event):
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            if self.timer.settings.get("shell_blur", 0) > 0:
                pixmap, origin = self._grab_screen_pixmap()
                if pixmap is not None and not pixmap.isNull():
                    self._drag_snapshot = pixmap
                    self._drag_snapshot_origin = origin
                    self._refresh_shell_backdrop()
            event.accept()
            return
        super().mousePressEvent(event)

    def _flush_drag_backdrop(self):
        if self._drag_snapshot is not None:
            self._last_backdrop_refresh = time.monotonic()
            self._refresh_shell_backdrop()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            if self._drag_snapshot is not None:
                now = time.monotonic()
                if now - self._last_backdrop_refresh >= 0.04:
                    self._backdrop_throttle_timer.stop()
                    self._last_backdrop_refresh = now
                    self._refresh_shell_backdrop()
                elif not self._backdrop_throttle_timer.isActive():
                    self._backdrop_throttle_timer.start()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def _release_drag_snapshot(self):
        self._backdrop_throttle_timer.stop()
        self._drag_pos = None
        self._drag_snapshot = None
        self._drag_snapshot_origin = None

    def mouseReleaseEvent(self, event):
        self._backdrop_throttle_timer.stop()
        if self._drag_snapshot is not None:
            self._refresh_shell_backdrop()
        self._release_drag_snapshot()
        super().mouseReleaseEvent(event)

    def focusOutEvent(self, event):
        self._release_drag_snapshot()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self._release_drag_snapshot()
        super().hideEvent(event)

    def _cleanup(self, *_args):
        if self._cleaned_up:
            return
        self._cleaned_up = True
        try:
            self._release_drag_snapshot()
        except Exception:
            pass
        try:
            self._apply_shell_appearance(None)
        except Exception:
            pass
        try:
            self.timer.tick.disconnect(self._refresh)
        except Exception:
            pass
        try:
            self.timer.phase_changed.disconnect(self._refresh_full)
        except Exception:
            pass
        global _widget
        if _widget is self:
            _widget = None
        try:
            self.deleteLater()
        except Exception:
            pass

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)


# ─── Stats dashboard ────────────────────────────────────────────────────────

def _modern_button(pal, text, primary=False):
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        bg, fg, border = pal["accent"], "#ffffff", pal["accent"]
        hover, pressed = shell_alpha_color(pal["accent"], 88), shell_alpha_color(pal["accent"], 76)
    else:
        bg, fg, border, hover, pressed = pal["surface"], pal["fg"], pal["border"], pal["hover"], pal["border"]
    btn.setStyleSheet(f"""
        QPushButton {{
            background: {bg};
            color: {fg};
            border: 1px solid {border};
            border-radius: 9px;
            padding: 7px 16px;
            font-size: 12px;
            font-weight: 500;
        }}
        QPushButton:hover {{ background: {hover}; }}
        QPushButton:pressed {{ background: {pressed}; }}
    """)
    return btn


def _stat_tile(pal, label, value):
    tile = QFrame()
    tile.setObjectName("pomoStatTile")
    tile.setStyleSheet(
        f"QFrame#pomoStatTile {{ background: {pal['surface']}; border: 1px solid {pal['border']}; border-radius: 14px; }}"
    )
    layout = QVBoxLayout(tile)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(2)
    lab = QLabel(label.upper())
    lab.setStyleSheet(f"font-size: 9px; font-weight: 500; letter-spacing: 1px; color: {pal['fg3']}; background: transparent;")
    val = QLabel(value)
    val.setStyleSheet(f"font-size: 20px; font-weight: 500; color: {pal['fg']}; background: transparent;")
    layout.addWidget(lab)
    layout.addWidget(val)
    return tile


class PomodoroStatsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent or mw)
        self._cleaned_up = False
        self.finished.connect(self._cleanup)
        self.dark = _is_dark_mode()
        # Dashboard chrome stays neutral; timer appearance overrides belong
        # to the floating island, just as in the Settings preview.
        self.pal = pal = base_chrome_palette(self.dark)
        register_poppins_qt(_addon_root())
        self.setWindowTitle(tr("pomodoro_stats_title", "Pomodoro Stats"))
        self.setMinimumSize(640, 580)
        self.resize(680, 640)
        self.setStyleSheet(
            f"QDialog {{ background: {pal['bg']}; }}"
            f"QWidget {{ font-family: 'Allo Variable'; color: {pal['fg']}; }}"
            "QLabel { background: transparent; }"
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel(tr("pomodoro_stats_title", "Pomodoro Stats"))
        title.setStyleSheet(f"font-size: 18px; font-weight: 500; color: {pal['fg']};")
        settings_btn = _modern_button(pal, tr("pomodoro_open_settings", "Settings"), primary=True)
        settings_btn.clicked.connect(self._open_settings)
        open_btn = _modern_button(pal, tr("pomodoro_open_timer", "Open Timer"))
        open_btn.clicked.connect(lambda: toggle_widget(self.parent()))
        header.addWidget(title)
        header.addStretch()
        header.addWidget(settings_btn)
        header.addWidget(open_btn)
        outer.addLayout(header)

        sessions = get_sessions()

        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        tiles.addWidget(_stat_tile(pal, tr("pomodoro_total_focus", "Total Focus"), self._total_focus_text(sessions)))
        tiles.addWidget(_stat_tile(pal, tr("pomodoro_sessions_today", "Sessions Today"), str(self._sessions_today(sessions))))
        tiles.addWidget(_stat_tile(pal, tr("pomodoro_streak", "Current Streak"), self._streak_text(sessions)))
        tiles.addWidget(_stat_tile(pal, tr("pomodoro_best_day", "Most Studied Day"), self._most_studied_day(sessions)))
        outer.addLayout(tiles)

        chart_card = QFrame()
        chart_card.setObjectName("pomoChartCard")
        chart_card.setStyleSheet(
            f"QFrame#pomoChartCard {{ background: {pal['surface']}; border: 1px solid {pal['border']}; border-radius: 16px; }}"
        )
        chart_layout = QVBoxLayout(chart_card)
        chart_layout.setContentsMargins(16, 12, 16, 12)
        chart_label = QLabel(tr("pomodoro_last_7_days", "Last 7 Days (focus minutes)"))
        chart_label.setStyleSheet(f"font-size: 11px; font-weight: 500; color: {pal['fg3']};")
        chart_layout.addWidget(chart_label)
        self.chart = WeeklyChart()
        self.chart.set_colors(pal["accent"], pal["fg3"])
        self.chart.set_tooltip_palette(pal)
        values, labels = self._weekly_focus_minutes(sessions)
        self.chart.set_data(values, labels)
        chart_layout.addWidget(self.chart)
        outer.addWidget(chart_card)

        history_label = QLabel(tr("pomodoro_history", "Session History"))
        history_label.setStyleSheet(f"font-size: 12px; font-weight: 500; color: {pal['fg3']};")
        outer.addWidget(history_label)
        self.history_list = QListWidget()
        self.history_list.setFrameShape(QFrame.Shape.NoFrame)
        self.history_list.setSpacing(6)
        self.history_list.setStyleSheet(f"""
            QListWidget {{ background: transparent; border: none; color: {pal['fg']}; outline: 0; }}
            QListWidget::item {{
                background: {pal['surface']};
                border: 1px solid {pal['border']};
                border-radius: 10px;
                padding: 10px 14px;
            }}
            QListWidget::item:hover {{ background: {pal['hover']}; }}
            QListWidget::item:selected {{ background: {shell_alpha_color(pal['accent'], 14)}; border-color: {pal['accent']}; color: {pal['fg']}; }}
        """)
        if sessions:
            for entry in reversed(sessions[-50:]):
                self.history_list.addItem(QListWidgetItem(self._history_row_text(entry)))
        else:
            empty = QListWidgetItem(tr("pomodoro_no_sessions", "No focus sessions yet."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.history_list.addItem(empty)
        outer.addWidget(self.history_list, 1)

    def _open_settings(self):
        from .. import settings_web

        settings_web.open_settings(
            "Pomodoro", parent=self.parent() or mw, addon_path=_addon_root()
        )

    def _total_focus_text(self, sessions):
        total_minutes = sum(s.get("actual_minutes", 0) for s in sessions)
        h, m = divmod(int(round(total_minutes)), 60)
        return f"{h}h {m}m" if h else f"{m}m"

    def _sessions_today(self, sessions):
        today = date.today().isoformat()
        return sum(1 for s in sessions if s.get("date") == today)

    def _streak_text(self, sessions):
        days = {s.get("date") for s in sessions if s.get("date")}
        if not days:
            return "0"
        streak = 0
        cursor = date.today()
        while cursor.isoformat() in days:
            streak += 1
            cursor -= timedelta(days=1)
        return str(streak)

    def _most_studied_day(self, sessions):
        if not sessions:
            return "—"
        totals = {}
        for s in sessions:
            d = s.get("date")
            if not d:
                continue
            try:
                y, mo, da = (int(x) for x in d.split("-"))
                weekday = date(y, mo, da).isoweekday()
            except Exception:
                continue
            totals[weekday] = totals.get(weekday, 0) + s.get("actual_minutes", 0)
        if not totals:
            return "—"
        best = max(totals, key=totals.get)
        return current_locale().dayName(best, QLocale.FormatType.LongFormat)

    def _weekly_focus_minutes(self, sessions):
        today = date.today()
        locale = current_locale()
        by_date = {}
        for s in sessions:
            d = s.get("date")
            if d:
                by_date[d] = by_date.get(d, 0) + s.get("actual_minutes", 0)
        values, labels = [], []
        for i in range(6, -1, -1):
            day = today - timedelta(days=i)
            values.append(round(by_date.get(day.isoformat(), 0)))
            labels.append(locale.dayName(day.isoweekday(), QLocale.FormatType.ShortFormat))
        return values, labels

    def _history_row_text(self, entry):
        try:
            raw_ts = str(entry.get("started_at", "") or "").strip()
            if raw_ts.endswith("Z"):
                raw_ts = raw_ts[:-1] + "+00:00"
            dt = datetime.fromisoformat(raw_ts)
            if dt.tzinfo is not None:
                dt = dt.astimezone()
            when = dt.strftime("%b %d, %H:%M")
        except Exception:
            when = entry.get("date", "")
        minutes = entry.get("actual_minutes", entry.get("planned_minutes", 0))
        if entry.get("mode") == "cards" or "cards_completed" in entry:
            cards = int(entry.get("cards_completed", entry.get("planned_cards", 0)))
            cards_unit = tr("pomodoro_unit_cards", "cards")
            return f"{when}   ·   {tr('pomodoro_focus', 'Focus')}   ·   {cards} {cards_unit} ({int(round(minutes))} min)"
        return f"{when}   ·   {tr('pomodoro_focus', 'Focus')}   ·   {int(round(minutes))} min"

    def _cleanup(self, *_args):
        global _stats_dialog
        if self._cleaned_up:
            return
        self._cleaned_up = True
        if _stats_dialog is self:
            _stats_dialog = None
        try:
            self.deleteLater()
        except Exception:
            pass

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)


# ─── Entry points ─────────────────────────────────────────────────────────────

def toggle_widget(parent=None):
    from ..core.study_tool_visibility import tool_visible

    if not tool_visible("pomodoro"):
        return None
    global _widget
    if _widget is not None:
        try:
            _widget.close()
        except Exception:
            pass
        _widget = None
        return None
    anchor = parent or mw
    _widget = PomodoroWidget(anchor)
    _widget.present(anchor)
    return _widget


def reload_open_widget():
    """Pushes freshly saved settings into an island that is already on screen
    (called by the Settings page after it saves)."""
    if _widget is None:
        return
    try:
        _widget.reload_appearance()
    except Exception as e:
        print(f"Pomodoro: reload error: {e}")


def open_stats_dialog(parent=None):
    from ..core.study_tool_visibility import tool_visible

    if not tool_visible("pomodoro"):
        return None
    global _stats_dialog
    try:
        if _stats_dialog is not None:
            _stats_dialog.close()
    except Exception:
        pass
    _stats_dialog = PomodoroStatsDialog(parent or mw)
    _stats_dialog.show()
    _stats_dialog.raise_()
    _stats_dialog.activateWindow()
    return _stats_dialog


def cleanup_on_profile_close():
    """Stop timers, close floating windows, and reap audio subprocesses."""
    global _timer, _widget, _stats_dialog
    _reap_macos_afplay()
    _release_tone_player()
    if _widget is not None:
        try:
            _widget.close()
        except Exception:
            pass
        _widget = None
    if _stats_dialog is not None:
        try:
            _stats_dialog.close()
        except Exception:
            pass
        _stats_dialog = None
    if _timer is not None:
        try:
            _timer.running = False
            _timer._qtimer.stop()
            _timer.dispose()
            _timer.deleteLater()
        except Exception:
            pass
        _timer = None
