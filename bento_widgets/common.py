"""Shared helpers, asset loaders, and metadata for built-in Bento Widgets."""

from __future__ import annotations

import base64
from collections import OrderedDict
import colorsys
import copy
import os
import re
import sys
from typing import Any, Dict, Optional
from urllib.parse import quote

from aqt import mw
from aqt.theme import theme_manager

from ..core import config as onigiri_config

PACKAGE_ROOT = os.path.dirname(os.path.abspath(__file__))
ADDON_ROOT = os.path.dirname(PACKAGE_ROOT)
ADDON_PACKAGE = os.path.basename(ADDON_ROOT)
ASSETS_DIR = os.path.join(PACKAGE_ROOT, "assets")
LOGOS_DIR = os.path.join(ASSETS_DIR, "logos")
BENTO_FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
SYSTEM_FONTS_DIR = os.path.join(ADDON_ROOT, "system_files", "fonts", "system_fonts")
USER_FONTS_DIR = os.path.join(ADDON_ROOT, "user_files", "fonts")
HOURS_GALLERY_DIR = os.path.join(ADDON_ROOT, "user_files", "hours_watch_gallery")

LEGACY_ADDON_IDS = {
    "berry": "73838120",
    "global": "519723565",
    "hours": "691162538",
    "power": "643961895",
    "sticky": "629799722",
}
LEGACY_ADDON_ID_SET = set(LEGACY_ADDON_IDS.values())

WIDGET_SPECS: Dict[str, Dict[str, Any]] = {
    "berry": {
        "id": "berry",
        "config_key": "bento_berry",
        "page_id": "bento_berry",
        "name": "Berry",
        "subtitle": "Bluetooth devices at a glance",
        "accent": "#BD87FA",
        "logo": "berry_logo.svg",
        "mini_logo": "berry_mini_logo.svg",
        "legacy_addon_id": "73838120",
        "default_span": (2, 1),
        "min_span": (1, 1),
        "max_span": (4, 4),
    },
    "global": {
        "id": "global",
        "config_key": "bento_global",
        "page_id": "bento_global",
        "name": "Global",
        "subtitle": "Weather on your Anki menu",
        "accent": "#56B0F8",
        "logo": "global_logo.svg",
        "mini_logo": "global_mini_logo.svg",
        "legacy_addon_id": "519723565",
        "default_span": (2, 1),
        "min_span": (1, 1),
        "max_span": (4, 4),
    },
    "hours": {
        "id": "hours",
        "config_key": "bento_hours",
        "page_id": "bento_hours",
        "name": "Hours",
        "subtitle": "A customizable clock for Anki",
        "accent": "#ff4d4d",
        "logo": "hours_logo.svg",
        "mini_logo": "hours_mini_logo.svg",
        "legacy_addon_id": "691162538",
        "default_span": (2, 1),
        "min_span": (1, 1),
        "max_span": (4, 4),
    },
    "power": {
        "id": "power",
        "config_key": "bento_power",
        "page_id": "bento_power",
        "name": "Power",
        "subtitle": "Battery status on your Anki menu",
        "accent": "#38DC75",
        "logo": "power_logo.svg",
        "mini_logo": "power_mini_logo.svg",
        "legacy_addon_id": "643961895",
        "default_span": (2, 1),
        "min_span": (1, 1),
        "max_span": (4, 4),
    },
    "sticky": {
        "id": "sticky",
        "config_key": "bento_sticky",
        "page_id": "bento_sticky",
        "name": "Sticky",
        "subtitle": "Quick notes on your Anki menu",
        "accent": "#D7B94A",
        "logo": "sticky_logo.svg",
        "mini_logo": "sticky_mini_logo.svg",
        "legacy_addon_id": "629799722",
        "default_span": (2, 1),
        "min_span": (1, 1),
        "max_span": (4, 4),
    },
}

class _AssetCache:
    """Bound preview strings by actual Python size and replace stale versions."""

    def __init__(self, budget: int):
        self.budget = budget
        self.size = 0
        self.entries = OrderedDict()

    def get(self, key, signature):
        entry = self.entries.get(key)
        if entry is None or entry[0] != signature:
            return None
        self.entries.move_to_end(key)
        return entry[1]

    def put(self, key, signature, value):
        old = self.entries.pop(key, None)
        if old is not None:
            self.size -= sys.getsizeof(old[1])
        size = sys.getsizeof(value)
        if size > self.budget:
            return
        while len(self.entries) >= 32 or self.size + size > self.budget:
            _, evicted = self.entries.popitem(last=False)
            self.size -= sys.getsizeof(evicted[1])
        self.entries[key] = (signature, value)
        self.size += size

    def clear(self):
        self.entries.clear()
        self.size = 0


_FONT_CACHE = _AssetCache(8 * 1024 * 1024)
_DATA_URI_CACHE = _AssetCache(16 * 1024 * 1024)
_TEXT_CACHE: Dict[str, str] = {}


def clear_asset_caches() -> None:
    _FONT_CACHE.clear()
    _DATA_URI_CACHE.clear()
    _TEXT_CACHE.clear()


def deep_merge(base: dict, overlay: dict) -> dict:
    out = copy.deepcopy(base if isinstance(base, dict) else {})
    for key, value in (overlay or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def is_dark_mode() -> bool:
    try:
        return bool(onigiri_config.effective_night_mode())
    except Exception:
        try:
            return bool(theme_manager.night_mode)
        except Exception:
            return bool(getattr(mw.pm, "night_mode", lambda: False)())


def get_widget_config(widget_id: str, defaults: dict, conf: Optional[dict] = None) -> dict:
    spec = WIDGET_SPECS[widget_id]
    root_conf = conf if isinstance(conf, dict) else onigiri_config.get_config_readonly()
    stored = root_conf.get(spec["config_key"], {})
    if not isinstance(stored, dict):
        stored = {}
    return deep_merge(defaults, stored)


def save_widget_config(widget_id: str, value: dict) -> None:
    spec = WIDGET_SPECS[widget_id]
    root_conf = onigiri_config.get_config()
    root_conf[spec["config_key"]] = copy.deepcopy(value)
    onigiri_config.write_config(root_conf)


def hex_to_rgba(hex_color: str, alpha: float) -> str:
    """Convert a hex color string to rgba() using a 0..1 alpha."""
    raw = str(hex_color or "").strip()
    if raw.startswith(("rgba", "rgb")):
        parts = raw[raw.find("(") + 1 : raw.rfind(")")].split(",")
        if len(parts) >= 3:
            return f"rgba({parts[0].strip()}, {parts[1].strip()}, {parts[2].strip()}, {max(0.0, min(1.0, alpha)):.3f})"
    h = raw.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return f"rgba(0, 0, 0, {max(0.0, min(1.0, alpha)):.3f})"
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {max(0.0, min(1.0, alpha)):.3f})"


def hex_to_rgba_percent(hex_color: str, alpha_percent: float) -> str:
    return hex_to_rgba(hex_color, max(0.0, min(100.0, float(alpha_percent))) / 100.0)


def darken_color(color_str: str, factor: float = 0.7) -> str:
    r, g, b = 0, 0, 0
    raw = str(color_str or "").strip()
    if raw.startswith(("rgba", "rgb")):
        try:
            parts = raw[raw.find("(") + 1 : raw.rfind(")")].split(",")
            r, g, b = int(float(parts[0])), int(float(parts[1])), int(float(parts[2]))
        except (ValueError, IndexError):
            return "#000000"
    elif raw.startswith("#"):
        h = raw.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if re.fullmatch(r"[0-9a-fA-F]{6}", h):
            r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
        else:
            return "#000000"
    else:
        return "#000000"
    hue, light, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    light = max(0.0, min(1.0, light * factor))
    nr, ng, nb = colorsys.hls_to_rgb(hue, light, sat)
    return f"#{int(nr * 255):02x}{int(ng * 255):02x}{int(nb * 255):02x}"


def load_text_asset(path: str) -> str:
    if path in _TEXT_CACHE:
        return _TEXT_CACHE[path]
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.read()
        _TEXT_CACHE[path] = content
        return content
    except OSError:
        return ""


def addon_asset_url(rel_path: str) -> str:
    clean = str(rel_path or "").replace("\\", "/").lstrip("/")
    encoded = "/".join(quote(part) for part in clean.split("/"))
    return f"/_addons/{ADDON_PACKAGE}/{encoded}"


def load_file_data_uri(path: str) -> str:
    if not path:
        return ""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    cache_key = os.path.abspath(path)
    signature = (st.st_mtime_ns, st.st_size)
    cached = _DATA_URI_CACHE.get(cache_key, signature)
    if cached is not None:
        return cached
    ext = os.path.splitext(path)[1].lower()
    mime = {
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(ext)
    if not mime:
        return ""
    try:
        with open(path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("ascii")
        uri = f"data:{mime};base64,{encoded}"
        _DATA_URI_CACHE.put(cache_key, signature, uri)
        return uri
    except OSError:
        return ""


def logo_url(widget_id: str, mini: bool = False) -> str:
    spec = WIDGET_SPECS.get(widget_id)
    if not spec:
        return ""
    filename = spec["mini_logo"] if mini else spec["logo"]
    return addon_asset_url(f"bento_widgets/assets/logos/{filename}")


def logo_data_uri(widget_id: str, mini: bool = False) -> str:
    spec = WIDGET_SPECS.get(widget_id)
    if not spec:
        return ""
    filename = spec["mini_logo"] if mini else spec["logo"]
    return load_file_data_uri(os.path.join(LOGOS_DIR, filename))


def gallery_image_url(filename: str) -> str:
    safe = os.path.basename(str(filename or ""))
    if not safe:
        return ""
    path = os.path.join(HOURS_GALLERY_DIR, safe)
    if not os.path.isfile(path):
        return ""
    return addon_asset_url(f"user_files/hours_watch_gallery/{safe}")


def find_font_file(font_name: str) -> Optional[str]:
    """Find a bundled or user-added font file for a Bento widget font."""
    if not font_name or font_name.lower() == "system":
        return None
    raw = str(font_name).strip()
    safe_name = os.path.basename(raw)
    if safe_name and safe_name == raw and os.path.isdir(USER_FONTS_DIR):
        user_path = os.path.join(USER_FONTS_DIR, safe_name)
        if os.path.isfile(user_path) and safe_name.lower().endswith((".ttf", ".otf", ".woff", ".woff2")):
            return user_path
    target = raw.lower().replace(" ", "")
    for directory in (BENTO_FONTS_DIR, SYSTEM_FONTS_DIR, USER_FONTS_DIR):
        if not os.path.isdir(directory):
            continue
        files = sorted(
            os.listdir(directory),
            key=lambda fn: (0 if fn.lower().endswith(".woff2") else 1, fn.lower()),
        )
        for filename in files:
            low = filename.lower()
            if not low.endswith((".woff2", ".woff", ".ttf", ".otf")):
                continue
            stem = os.path.splitext(filename)[0].lower().replace(" ", "")
            if stem == target or stem.startswith(target):
                return os.path.join(directory, filename)
    return None


def font_face_css_for_path(family_name: str, path: str, *, inline_data_uri: bool = True) -> str:
    if not family_name or not path or not os.path.isfile(path):
        return ""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    safe_family = str(family_name).replace("\\", "").replace("'", "\\'").replace("\n", " ").strip()
    if not safe_family:
        return ""
    key = (safe_family, os.path.abspath(path), bool(inline_data_uri))
    signature = (st.st_mtime_ns, st.st_size)
    cached = _FONT_CACHE.get(key, signature)
    if cached is not None:
        return cached
    ext = os.path.splitext(path)[1].lower()
    fmt, mime = {
        ".woff2": ("woff2", "font/woff2"),
        ".woff": ("woff", "font/woff"),
        ".otf": ("opentype", "font/otf"),
        ".ttf": ("truetype", "font/truetype"),
    }.get(ext, ("truetype", "font/truetype"))
    if not inline_data_uri:
        try:
            rel = os.path.relpath(path, ADDON_ROOT)
            url = addon_asset_url(rel)
            rule = (
                f"@font-face {{ font-family: '{safe_family}'; "
                f"src: url('{url}') format('{fmt}'); font-display: swap; }}"
            )
            _FONT_CACHE.put(key, signature, rule)
            return rule
        except Exception:
            pass
    try:
        with open(path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("ascii")
        rule = (
            f"@font-face {{ font-family: '{safe_family}'; "
            f"src: url(data:{mime};charset=utf-8;base64,{encoded}) format('{fmt}'); font-display: swap; }}"
        )
        _FONT_CACHE.put(key, signature, rule)
        return rule
    except OSError:
        return ""


def font_face_css(selected_font: Optional[str], *, inline_data_uri: bool = True) -> str:
    if not selected_font or selected_font.lower() == "system":
        return ""
    path = find_font_file(selected_font)
    if not path:
        return ""
    return font_face_css_for_path(selected_font, path, inline_data_uri=inline_data_uri)


def onigiri_widget_radius(default: int = 20) -> int:
    try:
        value = _col_get("onigiri_canvas_inset_border_radius", default)
        return max(0, min(60, int(default if value in (None, "") else value)))
    except Exception:
        return default


def onigiri_widget_border_width(default: int = 1) -> int:
    try:
        value = _col_get("onigiri_canvas_inset_border_width", default)
        return max(0, min(10, int(default if value in (None, "") else value)))
    except Exception:
        return default


def onigiri_theme_tokens(is_dark: bool) -> dict:
    from ..api import bento as bento_api

    conf = onigiri_config.get_config_readonly()
    colors = conf.get("colors", {}) if isinstance(conf, dict) else {}
    mode = "dark" if is_dark else "light"
    palette = colors.get(mode, {}) if isinstance(colors, dict) else {}
    if not isinstance(palette, dict):
        palette = {}

    effect = bento_api.get_widget_effect(mode) or {}
    inset = palette.get("--canvas-inset", "#2c2c2c" if is_dark else "#ffffff")
    border = palette.get("--border", "#424242" if is_dark else "#e0e0e0")
    stroke_px = onigiri_widget_border_width(1)
    radius_px = onigiri_widget_radius(20)
    blur_px = effect.get("blur_px", 0) or 0
    return {
        "fg": palette.get("--fg", "#f4f4f5" if is_dark else "#202124"),
        "fg_subtle": palette.get("--fg-subtle", "#a1a1a4" if is_dark else "#63666c"),
        "accent": palette.get("--accent-color", onigiri_config.DEFAULT_ACCENT_COLOR),
        "inset": inset,
        "border": border,
        "box_bg": effect.get("background", inset),
        "stroke": f"{stroke_px}px",
        "blur": f"{blur_px}px",
        "radius": f"{radius_px}px",
    }


def widget_outline_css(selector: str, is_dark: bool, *, include_radius: bool = True) -> str:
    """Apply Onigiri's default widget outline (border width, color, and radius)."""
    t = onigiri_theme_tokens(is_dark)
    radius_rule = (
        f"border-radius: var(--onigiri-box-effect-radius, {t['radius']}) !important;"
        if include_radius
        else ""
    )
    return f"""
        {selector} {{
            border: var(--onigiri-box-effect-stroke, {t['stroke']}) solid var(--onigiri-box-effect-border, var(--border, {t['border']})) !important;
            {radius_rule}
            box-sizing: border-box !important;
        }}
    """


def _col_get(key: str, default=None):
    col = getattr(mw, "col", None)
    if col is None:
        return default
    try:
        value = col.get_config(key)
        return default if value is None else value
    except Exception:
        try:
            return col.conf.get(key, default)
        except Exception:
            return default


def main_menu_wallpaper(is_dark: bool) -> dict:
    """Resolve the active Main Menu background descriptor using Onigiri's real keys."""
    conf = onigiri_config.get_config_readonly()
    mode = "dark" if is_dark else "light"
    fallback = "#2C2C2C" if is_dark else "#F5F5F5"
    try:
        colors = conf.get("colors", {}) if isinstance(conf, dict) else {}
        palette = colors.get(mode, {}) if isinstance(colors, dict) else {}
        theme_bg = (palette.get("--bg") or palette.get("--canvas")) if isinstance(palette, dict) else None
        default_bg = theme_bg or fallback

        color_theme_mode = _col_get("modern_menu_bg_color_theme_mode", "separate")
        if color_theme_mode == "single":
            bg_color = (
                _col_get("modern_menu_bg_color_light")
                or _col_get("modern_menu_bg_color_dark")
                or default_bg
            )
        else:
            key = "modern_menu_bg_color_dark" if is_dark else "modern_menu_bg_color_light"
            bg_color = _col_get(key) or default_bg

        bg_mode = _col_get("modern_menu_background_mode", "image_color")
        filename = ""
        if bg_mode == "slideshow":
            images = _col_get("modern_menu_slideshow_images", []) or []
            if isinstance(images, list) and images:
                filename = str(images[0] or "")
        elif bg_mode in ("image", "image_color"):
            img_theme_mode = _col_get(
                "modern_menu_background_image_mode",
                _col_get("modern_menu_bg_image_theme_mode", "separate"),
            )
            if img_theme_mode == "separate":
                img_key = "modern_menu_background_image_dark" if is_dark else "modern_menu_background_image_light"
                filename = str(_col_get(img_key) or _col_get("modern_menu_background_image") or "")
            else:
                filename = str(
                    _col_get("modern_menu_background_image")
                    or _col_get("modern_menu_background_image_dark" if is_dark else "modern_menu_background_image_light")
                    or ""
                )

        if filename:
            safe_name = os.path.basename(filename)
            for folder in ("main_bg", "main_menu_bgs"):
                path = os.path.join(ADDON_ROOT, "user_files", folder, safe_name)
                if os.path.isfile(path):
                    opacity_val = _col_get("modern_menu_background_opacity", 100)
                    blur_val = _col_get("modern_menu_background_blur", 0) or 0
                    return {
                        "kind": "image",
                        "color": bg_color,
                        "url": path,
                        "opacity": max(0.0, min(1.0, float(100 if opacity_val is None else opacity_val) / 100.0)),
                        "blur_px": round(max(0.0, min(100.0, float(blur_val))) * 0.2, 2),
                    }
        return {"kind": "color", "color": bg_color}
    except Exception:
        return {"kind": "color", "color": fallback}


def cell_fill_css(root_selector: str, inner_selector: Optional[str] = None, radius_var: Optional[str] = None) -> str:
    """Force a built-in Bento widget to fill its Onigiri grid cell cleanly."""
    radius = radius_var or f"var(--onigiri-box-effect-radius, {onigiri_widget_radius()}px)"
    css = f"""
        .onigiri-bento-native-container {root_selector} {{
            width: 100% !important;
            height: 100% !important;
            max-width: none !important;
            max-height: none !important;
            min-width: 0 !important;
            min-height: 0 !important;
            margin: 0 !important;
            box-sizing: border-box !important;
            border-radius: {radius} !important;
        }}
    """
    if inner_selector:
        css += f"""
            .onigiri-bento-native-container {inner_selector} {{
                width: 100% !important;
                height: 100% !important;
                max-width: none !important;
                max-height: none !important;
                min-width: 0 !important;
                min-height: 0 !important;
                margin: 0 !important;
                box-sizing: border-box !important;
            }}
        """
    return css
