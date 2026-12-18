"""Bundled skins and validation for the settings carried over from Oneko."""

from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Any, Dict

ASSET_DIR = "web/gamification/oneko"
LEGACY_HOOK = "Oneko.widget.add_dashboard_widget"
PRESET_KEYS = (
    "paused", "followCursor", "sleepEnabled", "bubblePlacement", "bubbleScale",
    "skin", "spriteSrc", "spriteName", "speed", "persistPosition", "scale",
    "opacity", "rotationAmount", "idleThreshold", "meow", "volume",
    "laserPointer", "bubbleChance", "followDistance", "animationSpeed",
    "bubbleText", "freerunChance", "freerunDuration", "bubbleEnabled",
    "bubbleDisplayFrames", "bubbleCooldown", "hueRotate", "napWhileTyping",
    "followFocus", "perchOnHover", "pettable", "seasonal", "grabbable",
    "treats", "timeOfDay", "affection", "friend",
)


def birthday_month_day(value):
    try:
        birthday = date.fromisoformat(value)
    except (TypeError, ValueError):
        return ""
    return f"{birthday.month:02d}-{birthday.day:02d}"


SKINS = [
    {"id": "classic", "name": "Classic", "description": "The little cat that started it all"},
    {"id": "black", "name": "Black", "description": "A tiny midnight shadow"},
    {"id": "gray", "name": "Gray", "description": "Soft fur, softer footsteps"},
    {"id": "calico", "name": "Calico", "description": "A patchwork of mischief"},
    {"id": "tora", "name": "Tora", "description": "A little tiger at heart"},
    {"id": "catppuccin", "name": "Catppuccin", "description": "A warm cup of cat"},
    {"id": "ghost", "name": "Ghost", "description": "A pleasantly spooky companion"},
    {"id": "silver", "name": "Silver", "description": "Moonlight on little paws"},
    {"id": "spirit", "name": "Spirit", "description": "A curious little daydream"},
    {"id": "valentine", "name": "Valentine", "description": "Wears a heart on every paw"},
    {"id": "maia", "name": "Maia", "description": "Small paws, big personality"},
    {"id": "vaporwave", "name": "Vaporwave", "description": "Dreaming in pink and purple"},
    {"id": "ginger", "name": "Ginger", "description": "Marmalade fur and a cream-colored chest"},
    {"id": "sage", "name": "Sage", "description": "A little garden companion"},
    {"id": "siamese", "name": "Siamese", "description": "Chocolate points and bright blue eyes"},
    {"id": "strawberry-milk", "name": "Strawberry Milk", "description": "Soft pink with a splash of cream"},
    {"id": "blue-frost", "name": "Blue Frost", "description": "Snowy paws and an icy blue coat"},
    {"id": "lavender", "name": "Lavender", "description": "Lilac fur and a little daydream"},
    {"id": "tuxedo", "name": "Tuxedo", "description": "Dressed up in a white bib and socks"},
    {"id": "peach", "name": "Peach", "description": "Apricot fur with a touch of vanilla"},
    {"id": "honey", "name": "Honey", "description": "Golden fur and a sunny disposition"},
    {"id": "mocha", "name": "Mocha", "description": "Cocoa fur with a splash of milk"},
    {"id": "mint", "name": "Mint", "description": "Fresh turquoise and snowy little paws"},
    {"id": "midnight-blue", "name": "Midnight Blue", "description": "Navy fur with a silver lining"},
]
SKIN_IDS = {entry["id"] for entry in SKINS}

DEFAULTS: Dict[str, Any] = {
    "enabled": True,
    "hidden": False,
    "paused": False,
    "roam_mode": "screen",
    "show_in_deck_browser": True,
    "show_in_overview": False,
    "show_in_reviewer": False,
    "show_in_other_screens": False,
    "skin": "classic",
    "spriteSrc": "",
    "spriteName": "",
    "scale": 1.0,
    "opacity": 1.0,
    "hueRotate": 0,
    "rotationAmount": 15,
    "speed": 10,
    "followDistance": 20,
    "idleThreshold": 1000,
    "animationSpeed": 1.0,
    "freerunChance": 0.06,
    "freerunDuration": 40,
    "followCursor": True,
    "sleepEnabled": True,
    "friend": False,
    "laserPointer": False,
    "napWhileTyping": True,
    "followFocus": False,
    "perchOnHover": True,
    "pettable": True,
    "grabbable": True,
    "treats": True,
    "timeOfDay": True,
    "affection": True,
    "affectionCount": 0,
    "persistPosition": True,
    "resting_in_bed": False,
    "avoidObstacles": False,
    "seasonal": True,
    "reducedMotion": "hide",
    "meow": False,
    "volume": 0.5,
    "soundClips": {},
    "bubbleEnabled": True,
    "bubblePlacement": "auto",
    "bubbleScale": 1.0,
    "bubbleChance": 0.5,
    "bubbleDisplayFrames": 20,
    "bubbleCooldown": 120,
    "bubbleText": "",
    "anki_dialogs": True,
    "widget_title": "Oneko",
    "sync_onigiri_style": True,
    "show_quick_actions": True,
    "show_affection_badge": True,
    "accent_light": "#43414E",
    "accent_dark": "#D0D2D0",
    "surface_light": "#FFFFFF",
    "surface_dark": "#242426",
    "bed_cushion_color": "#E89F5E",
    "bed_frame_color": "#9D633B",
    "bed_pillow": "left",
    "bed_pillow_color": "#F7F4EC",
    "manual_widget_width": 240,
    "manual_widget_height": 220,
}

NUMERIC_RANGES = {
    "scale": (0.5, 3.0),
    "opacity": (0.1, 1.0),
    "hueRotate": (0, 360),
    "rotationAmount": (0, 45),
    "speed": (1, 30),
    "followDistance": (10, 200),
    "idleThreshold": (100, 5000),
    "animationSpeed": (0.5, 2.0),
    "freerunChance": (0.0, 0.3),
    "freerunDuration": (10, 200),
    "volume": (0.0, 1.0),
    "bubbleScale": (0.5, 2.0),
    "bubbleChance": (0.0, 1.0),
    "bubbleDisplayFrames": (5, 600),
    "bubbleCooldown": (0, 500),
    "affectionCount": (0, 999999),
    "manual_widget_width": (160, 900),
    "manual_widget_height": (140, 900),
}

_SOUND_MOMENTS = {
    "idle", "moving", "sleeping", "scratchSelf", "scratchWall",
    "tired", "freerun", "alert", "pet", "eat", "hiss",
}

def _clamp_num(value: Any, lo: float, hi: float, fallback: float) -> float:
    try:
        num = float(value)
    except (OverflowError, TypeError, ValueError):
        return fallback
    if not isfinite(num):
        return fallback
    clamped = max(lo, min(hi, num))
    if isinstance(fallback, int) and float(clamped).is_integer():
        return int(clamped)
    return clamped


def _sanitize_sound_clips(raw: Any) -> dict:
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for key, val in raw.items():
        if key not in _SOUND_MOMENTS or not isinstance(val, dict):
            continue
        mode = val.get("mode")
        if mode == "mute":
            out[key] = {"mode": "mute"}
        elif mode == "custom" and isinstance(val.get("dataUrl"), str):
            data_url = val["dataUrl"]
            if data_url.startswith("data:audio/") and len(data_url) <= 512 * 1024:
                out[key] = {
                    "mode": "custom",
                    "name": str(val.get("name") or "Custom clip")[:120],
                    "dataUrl": data_url,
                }
    return out


_HEX_COLOR_KEYS = {
    "accent_light",
    "accent_dark",
    "surface_light",
    "surface_dark",
    "bed_cushion_color",
    "bed_frame_color",
    "bed_pillow_color",
}


def _normalize_hex_color(raw: Any, fallback: str) -> str:
    txt = str(raw or "").strip()
    if len(txt) == 4 and txt.startswith("#"):
        txt = "#" + "".join(ch * 2 for ch in txt[1:])
    if len(txt) == 7 and txt.startswith("#"):
        try:
            int(txt[1:], 16)
            return txt.upper()
        except ValueError:
            pass
    return fallback


def sanitize(raw: Dict[str, Any] | None) -> Dict[str, Any]:
    cfg = {**DEFAULTS, "soundClips": {}}
    if not isinstance(raw, dict):
        return cfg
    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        val = raw[key]
        if key == "skin":
            cfg[key] = val if isinstance(val, str) and val in SKIN_IDS else default
        elif key == "spriteSrc":
            if isinstance(val, str) and (
                val == ""
                or (val.startswith("data:image/png;base64,") and len(val) <= 380_000)
                or (val.startswith("https://") and len(val) <= 2048)
            ):
                cfg[key] = val
        elif key == "spriteName":
            cfg[key] = str(val or "")[:255]
        elif key == "roam_mode":
            cfg[key] = val if val in ("screen", "widget_only") else default
        elif key == "bed_pillow":
            cfg[key] = val if val in ("left", "right", "both", "none") else default
        elif key in _HEX_COLOR_KEYS:
            cfg[key] = _normalize_hex_color(val, default)
        elif key == "bubblePlacement":
            cfg[key] = val if val in ("auto", "above", "below") else default
        elif key == "reducedMotion":
            cfg[key] = val if val in ("hide", "rest") else default
        elif key == "seasonal":
            if isinstance(val, bool) or val in ("halloween", "winter", "newYear"):
                cfg[key] = bool(val)
        elif key == "soundClips":
            cfg[key] = _sanitize_sound_clips(val)
        elif key == "bubbleText":
            cfg[key] = str(val or "").replace("\0", "")[:6200]
        elif key == "widget_title":
            cfg[key] = str(val or "Oneko")[:60]
        elif key in NUMERIC_RANGES:
            lo, hi = NUMERIC_RANGES[key]
            clamped = _clamp_num(val, lo, hi, default)
            if key in ("hueRotate", "rotationAmount", "speed", "followDistance", "idleThreshold", "freerunDuration", "bubbleDisplayFrames", "bubbleCooldown", "affectionCount", "manual_widget_width", "manual_widget_height"):
                clamped = int(round(clamped))
            cfg[key] = clamped
        elif isinstance(default, bool):
            cfg[key] = bool(val)
        elif isinstance(default, str):
            cfg[key] = str(val or default)[:64]
    return cfg



def migrate_layout(conf):
    """Move the old Bento placement into the same cells of the native grid."""
    layout = conf.get("onigiriWidgetLayout")
    external = conf.get("externalWidgetLayout")
    if not isinstance(layout, dict) or not isinstance(external, dict):
        return
    grid, archive = layout.get("grid"), layout.get("archive")
    if not isinstance(grid, dict) or not isinstance(archive, (dict, list)):
        return
    external_grid = external.get("grid", external)
    previous = external_grid.pop(LEGACY_HOOK, None) if isinstance(external_grid, dict) else None
    external_archive = external.get("archive")
    archived = isinstance(external_archive, (dict, list)) and LEGACY_HOOK in external_archive
    if archived:
        if isinstance(external_archive, dict):
            external_archive.pop(LEGACY_HOOK)
        else:
            external_archive.remove(LEGACY_HOOK)
    if isinstance(previous, dict) and "oneko" not in grid and "oneko" not in archive:
        grid["oneko"] = {
            "pos": previous.get("grid_position", 0),
            "row": previous.get("row_span", 2),
            "col": previous.get("column_span", 1),
        }
    if "oneko" not in grid and "oneko" not in archive:
        if isinstance(archive, dict):
            archive["oneko"] = {"row": 1, "col": 1, "pos": 0}
        else:
            archive.append("oneko")
    identity = conf.get("externalWidgetIdentity")
    if isinstance(identity, dict):
        identity.pop(LEGACY_HOOK, None)
