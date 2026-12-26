"""Onigiri Settings pages for the built-in Bento Widgets (Berry, Global, Hours, Power, Sticky)."""

from __future__ import annotations

import copy
import os
import shutil
from typing import Any, Dict, List

from aqt import mw
from aqt.qt import QFileDialog

from .. import bento_widgets
from ..bento_widgets import berry, common, global_weather, hours, power, sticky
from ..core import config as onigiri_config
from ..core.translations import tr


def _bind(config_key: str, *path, scale: float | None = None) -> dict:
    bind: Dict[str, Any] = {"kind": "config", "path": [config_key, *path]}
    if scale is not None:
        bind["scale"] = scale
    return bind


def _single_color(field_id: str, label: str, bind: dict, default: str, show_when: dict | None = None) -> dict:
    field: Dict[str, Any] = {
        "id": field_id,
        "type": "color_pair",
        "label": label,
        "bind": bind,
        "default": default,
    }
    if show_when:
        field["show_when"] = show_when
    return field


def _color_pair(field_id: str, label: str, light_id: str, dark_id: str, bind_light: dict, bind_dark: dict, default_light: str, default_dark: str, show_when: dict | None = None) -> List[dict]:
    pair: Dict[str, Any] = {
        "id": field_id,
        "type": "color_pair",
        "label": label,
        "light_field": light_id,
        "dark_field": dark_id,
        "dynamic_field": None,
        "always_split": True,
    }
    if show_when:
        pair["show_when"] = show_when
    return [
        pair,
        {"id": light_id, "type": "hidden", "label": "", "bind": bind_light, "default": default_light},
        {"id": dark_id, "type": "hidden", "label": "", "bind": bind_dark, "default": default_dark},
    ]


def _preview_section(widget_id: str, variants: List[dict] | None = None, accent_override: str | None = None) -> dict:
    spec = common.WIDGET_SPECS[widget_id]
    return {
        "id": f"bento_{widget_id}_preview",
        "title": "",
        "layout": "bento_widget_preview",
        "pinned": True,
        "mode_parity": True,
        "bento_widget_id": widget_id,
        "accent": accent_override or spec["accent"],
        "logo": common.logo_url(widget_id, mini=True),
        "subtitle": spec["subtitle"],
        "preview_variants": variants or [],
        "fields": [],
    }


def _compact_section(section_id: str, title: str, fields: List[dict], description: str = "", in_tab: bool = False) -> dict:
    return {
        "id": section_id,
        "title": title,
        "description": description,
        "description_in_tab": in_tab,
        "layout": "bento_compact_grid",
        "mode_parity": True,
        "fields": fields,
    }


def _berry_devices_section(known: dict, status: dict) -> dict:
    fields: List[dict] = [
        {
            "id": "bento_berry_show_disconnected",
            "type": "toggle",
            "label": "Show disconnected",
            "desc": "List paired devices even when offline.",
            "bind": _bind("bento_berry", "show_disconnected"),
            "default": True,
        },
        {
            "id": "bento_berry_rescan",
            "type": "action",
            "label": "Scan Bluetooth",
            "desc": "Refresh paired & connected devices.",
            "button_label": "Rescan",
            "button_icon": "sync",
            "action": "bento_action:berry_rescan",
            "neutral": True,
        },
    ]
    sorted_items = berry.sorted_known_devices(known, status)
    if sorted_items:
        for key, info in sorted_items:
            fields.append({
                "id": f"bento_berry_device_{key}",
                "type": "toggle",
                "label": info.get("name", "Unknown Device"),
                "desc": berry.device_status_text(key, info, status),
                "bind": _bind("bento_berry", "device_visibility", key),
                "default": True,
            })
    else:
        fields.append({
            "id": "bento_berry_devices_empty",
            "type": "note",
            "label": "No Bluetooth devices found yet",
            "desc": "Pair a device in system settings, then press Rescan.",
        })
    return _compact_section("bento_berry_devices", tr("devices", "Devices"), fields)


def _berry_page() -> dict:
    spec = common.WIDGET_SPECS["berry"]
    custom_look = {"field": "bento_berry_match_onigiri_theme", "values": [False]}
    color_labels = (
        ("background", "Background"),
        ("title", "Title"),
        ("item_background", "Item bg"),
        ("item_text", "Item text"),
        ("icon", "Icon"),
        ("empty_text", "Empty text"),
        ("connected_background", "Connected bg"),
        ("connected_dot", "Connected dot"),
    )
    appearance_fields: List[dict] = [
        {
            "id": "bento_berry_title",
            "type": "text",
            "label": "Title",
            "bind": _bind("bento_berry", "widget_title"),
            "default": berry.DEFAULT_CONFIG["widget_title"],
        },
        {
            "id": "bento_berry_match_onigiri_theme",
            "type": "toggle",
            "label": "Match Onigiri theme",
            "bind": _bind("bento_berry", "match_onigiri_theme"),
            "default": True,
        },
        {
            "id": "bento_berry_theme",
            "type": "choice",
            "label": "Theme",
            "bind": _bind("bento_berry", "theme"),
            "default": "system",
            "options": [
                {"value": "system", "label": "System"},
                {"value": "light", "label": "Light"},
                {"value": "dark", "label": "Dark"},
            ],
            "show_when": custom_look,
        },
        {
            "id": "bento_berry_bg_opacity",
            "type": "slider",
            "label": "Background opacity",
            "bind": _bind("bento_berry", "background_opacity_percent"),
            "default": 100,
            "min": 0,
            "max": 100,
            "suffix": "%",
            "show_when": custom_look,
        },
    ]
    for key, label in color_labels:
        appearance_fields.extend(
            _color_pair(
                f"bento_berry_pair_{key}",
                label,
                f"bento_berry_color_light_{key}",
                f"bento_berry_color_dark_{key}",
                _bind("bento_berry", "colors", "light", key),
                _bind("bento_berry", "colors", "dark", key),
                berry.DEFAULT_CONFIG["colors"]["light"][key],
                berry.DEFAULT_CONFIG["colors"]["dark"][key],
                show_when=custom_look,
            )
        )

    current_cfg = berry.get_config()
    cached = berry.cached_devices()
    known = copy.deepcopy(current_cfg.get("known_devices", {}) or {})
    status: Dict[str, bool] = {}
    if cached:
        for dev in cached:
            k = dev.get("key")
            if k:
                known[k] = {"name": dev.get("name", "Unknown Device"), "type": dev.get("type", "bluetooth")}
                status[k] = bool(dev.get("connected"))

    return {
        "id": "bento_berry",
        "legacy_name": "Berry",
        "title": "Berry",
        "group": "widgets",
        "description": spec["subtitle"],
        "accent": spec["accent"],
        "bento_widget_id": "berry",
        "logo_uri": common.logo_url("berry", mini=False),
        "mini_logo_uri": common.logo_url("berry", mini=True),
        "tabbed": True,
        "post_save": ["bento_berry"],
        "sections": [
            _preview_section("berry", [
                {"value": "devices", "label": "Devices"},
                {"value": "empty", "label": "Empty"},
            ]),
            _compact_section("bento_berry_appearance", tr("appearance", "Appearance"), appearance_fields),
            _berry_devices_section(known, status),
        ],
    }


def _global_page() -> dict:
    spec = common.WIDGET_SPECS["global"]
    fields: List[dict] = [
        {
            "id": "bento_global_units",
            "type": "choice",
            "label": "Unit",
            "bind": _bind("bento_global", "units"),
            "default": "metric",
            "options": [
                {"value": "metric", "label": "°C"},
                {"value": "imperial", "label": "°F"},
            ],
        },
        {
            "id": "bento_global_enable_gradients",
            "type": "toggle",
            "label": "Animated sky",
            "bind": _bind("bento_global", "enable_gradients"),
            "default": True,
        },
        {
            "id": "bento_global_card_opacity",
            "type": "slider",
            "label": "Card opacity",
            "bind": _bind("bento_global", "card_opacity", scale=100),
            "default": 100,
            "min": 0,
            "max": 100,
            "suffix": "%",
        },
        {
            "id": "bento_global_refresh",
            "type": "action",
            "label": "Forecast data",
            "button_label": "Refresh",
            "button_icon": "sync",
            "action": "bento_action:global_refresh",
            "neutral": True,
        },
    ]
    fields.extend(
        _color_pair(
            "bento_global_card_color",
            "Card color",
            "bento_global_color_light",
            "bento_global_color_dark",
            _bind("bento_global", "colors", "light", "card_background"),
            _bind("bento_global", "colors", "dark", "card_background"),
            "#FFFFFF",
            "#2C2F33",
            show_when={"field": "bento_global_enable_gradients", "values": [False]},
        )
    )
    fields.extend([
        {
            "id": "bento_global_use_custom_url",
            "type": "toggle",
            "label": "Custom API URL",
            "bind": _bind("bento_global", "use_custom_url"),
            "default": False,
        },
        {
            "id": "bento_global_custom_api_url",
            "type": "text",
            "label": "Open-Meteo URL",
            "placeholder": "https://api.open-meteo.com/v1/forecast…",
            "bind": _bind("bento_global", "custom_api_url"),
            "default": "",
            "show_when": {"field": "bento_global_use_custom_url", "values": [True]},
        },
    ])

    return {
        "id": "bento_global",
        "legacy_name": "Global",
        "title": "Global",
        "group": "widgets",
        "description": spec["subtitle"],
        "accent": spec["accent"],
        "bento_widget_id": "global",
        "logo_uri": common.logo_url("global", mini=False),
        "mini_logo_uri": common.logo_url("global", mini=True),
        "tabbed": False,
        "post_save": ["bento_global"],
        "sections": [
            _preview_section("global", [
                {"value": "sunny", "label": "Sun"},
                {"value": "rain", "label": "Rain"},
                {"value": "snow", "label": "Snow"},
                {"value": "night", "label": "Night"},
            ]),
            _compact_section("bento_global_controls", "", fields),
        ],
    }


def _hours_page() -> dict:
    spec = common.WIDGET_SPECS["hours"]
    cfg = hours.get_config()
    bg_type = hours.background_type(cfg)
    images = [""] + hours.gallery_images()
    clock_fields: List[dict] = [
        {
            "id": "bento_hours_style",
            "type": "choice",
            "label": "Style",
            "bind": _bind("bento_hours", "style"),
            "default": "Classic",
            "options": [
                {"value": "Classic", "label": "Classic"},
                {"value": "Flip Clock", "label": "Flip"},
                {"value": "Analog", "label": "Analog"},
            ],
        },
        {
            "id": "bento_hours_time_format",
            "type": "choice",
            "label": "Format",
            "bind": _bind("bento_hours", "time_format"),
            "default": "24-Hour",
            "options": [
                {"value": "12-Hour", "label": "12h"},
                {"value": "24-Hour", "label": "24h"},
            ],
        },
        {
            "id": "bento_hours_font",
            "type": "select",
            "control_style": "modern",
            "label": "Font",
            "bind": _bind("bento_hours", "font"),
            "default": "System",
            "options": [
                {"value": name, "label": name}
                for name in ("Instrument", "Montserrat", "Nunito", "SpaceMono", "System")
            ],
        },
        {
            "id": "bento_hours_gmt_offset",
            "type": "number",
            "label": "GMT offset",
            "bind": _bind("bento_hours", "gmt_offset_hours"),
            "default": 0,
            "min": -12,
            "max": 14,
            "step": 1,
            "suffix": " h",
        },
        _single_color(
            "bento_hours_clock_color",
            "Clock & hands",
            _bind("bento_hours", "clock_color"),
            "#FFFFFF",
        ),
        _single_color(
            "bento_hours_second_hand_color",
            "Second hand",
            _bind("bento_hours", "second_hand_color"),
            "#ff4d4d",
            show_when={"field": "bento_hours_style", "values": ["Analog"]},
        ),
    ]
    bg_fields: List[dict] = [
        {
            "id": "bento_hours_bg_type",
            "type": "choice",
            "label": "Background",
            "bind": _bind("bento_hours", "background_type"),
            "default": bg_type,
            "options": [
                {"value": "Solid", "label": "Solid"},
                {"value": "Gradient", "label": "Gradient"},
                {"value": "Image", "label": "Image"},
            ],
        },
        {
            "id": "bento_hours_bg_opacity",
            "type": "slider",
            "label": "Opacity",
            "bind": _bind("bento_hours", "bg_opacity", scale=100),
            "default": 85,
            "min": 0,
            "max": 100,
            "suffix": "%",
        },
        _single_color(
            "bento_hours_bg_color",
            "Solid color",
            _bind("bento_hours", "bg_color"),
            "#333333",
            show_when={"field": "bento_hours_bg_type", "values": ["Solid"]},
        ),
        _single_color(
            "bento_hours_bg_gradient_start",
            "Gradient start",
            _bind("bento_hours", "bg_gradient_start"),
            "#6a11cb",
            show_when={"field": "bento_hours_bg_type", "values": ["Gradient"]},
        ),
        _single_color(
            "bento_hours_bg_gradient_end",
            "Gradient end",
            _bind("bento_hours", "bg_gradient_end"),
            "#2575fc",
            show_when={"field": "bento_hours_bg_type", "values": ["Gradient"]},
        ),
        {
            "id": "bento_hours_bg_image",
            "type": "select",
            "control_style": "modern",
            "label": "Gallery image",
            "bind": _bind("bento_hours", "bg_image"),
            "default": "",
            "options": [{"value": name, "label": name or "None"} for name in images],
            "show_when": {"field": "bento_hours_bg_type", "values": ["Image"]},
        },
        {
            "id": "bento_hours_add_image",
            "type": "action",
            "label": "Add image",
            "button_label": "Choose PNG/GIF",
            "button_icon": "import",
            "action": "bento_action:hours_add_image",
            "show_when": {"field": "bento_hours_bg_type", "values": ["Image"]},
        },
        {
            "id": "bento_hours_delete_image",
            "type": "action",
            "label": "Delete image",
            "button_label": "Delete",
            "button_icon": "reset",
            "action": "bento_action:hours_delete_image",
            "danger": True,
            "show_when": {"field": "bento_hours_bg_type", "values": ["Image"]},
        },
    ]
    return {
        "id": "bento_hours",
        "legacy_name": "Hours",
        "title": "Hours",
        "group": "widgets",
        "description": spec["subtitle"],
        "accent": spec["accent"],
        "bento_widget_id": "hours",
        "logo_uri": common.logo_url("hours", mini=False),
        "mini_logo_uri": common.logo_url("hours", mini=True),
        "tabbed": True,
        "post_save": ["bento_hours"],
        "sections": [
            _preview_section("hours"),
            _compact_section("bento_hours_clock", "Clock", clock_fields),
            _compact_section("bento_hours_background", "Background", bg_fields),
        ],
    }


def _power_page() -> dict:
    spec = common.WIDGET_SPECS["power"]
    fields: List[dict] = [
        {
            "id": "bento_power_layout",
            "type": "choice",
            "label": "Layout",
            "bind": _bind("bento_power", "layout"),
            "default": "layout1",
            "options": [
                {"value": "layout1", "label": "Slider"},
                {"value": "layout2", "label": "Bar"},
                {"value": "layout3", "label": "Radial"},
            ],
        },
        {
            "id": "bento_power_theme",
            "type": "choice",
            "label": "Theme",
            "bind": _bind("bento_power", "theme"),
            "default": "auto",
            "options": [
                {"value": "auto", "label": "Auto"},
                {"value": "light", "label": "Light"},
                {"value": "dark", "label": "Dark"},
            ],
        },
    ]
    for layout_key, label in (("layout1", "Slider"), ("layout2", "Bar"), ("layout3", "Radial")):
        fields.extend(
            _color_pair(
                f"bento_power_{layout_key}_pair",
                f"{label} color",
                f"bento_power_{layout_key}_light_fg",
                f"bento_power_{layout_key}_dark_fg",
                _bind("bento_power", f"{layout_key}_light_fg"),
                _bind("bento_power", f"{layout_key}_dark_fg"),
                power.DEFAULT_CONFIG[f"{layout_key}_light_fg"],
                power.DEFAULT_CONFIG[f"{layout_key}_dark_fg"],
                show_when={"field": "bento_power_layout", "values": [layout_key]},
            )
        )
    fields.extend(
        _color_pair(
            "bento_power_bg_pair",
            "Background",
            "bento_power_bg_light_color",
            "bento_power_bg_dark_color",
            _bind("bento_power", "bg_light_color"),
            _bind("bento_power", "bg_dark_color"),
            "#ffffff",
            "#000000",
        )
    )
    fields.append({
        "id": "bento_power_bg_opacity",
        "type": "slider",
        "label": "Background opacity",
        "bind": _bind("bento_power", "bg_opacity"),
        "default": 100,
        "min": 0,
        "max": 100,
        "suffix": "%",
    })
    return {
        "id": "bento_power",
        "legacy_name": "Power",
        "title": "Power",
        "group": "widgets",
        "description": spec["subtitle"],
        "accent": spec["accent"],
        "bento_widget_id": "power",
        "logo_uri": common.logo_url("power", mini=False),
        "mini_logo_uri": common.logo_url("power", mini=True),
        "tabbed": False,
        "sections": [
            _preview_section("power", [
                {"value": "battery", "label": "Battery"},
                {"value": "charging", "label": "Charging"},
            ]),
            _compact_section("bento_power_controls", "", fields),
        ],
    }


def _sticky_font_options() -> List[dict]:
    from . import schema

    return list(schema._font_options())


def _sticky_stack_items(cfg: dict) -> List[dict]:
    notes = cfg["notes"]
    active_index = cfg["active_index"]
    return [
        {
            "id": note["id"],
            "index": idx,
            "bg_color": note["bg_color"],
            "snippet": sticky.note_snippet(note["note_text"], idx, limit=48) if note["note_text"].strip() else "",
            "is_empty": not note["note_text"].strip(),
            "active": idx == active_index,
        }
        for idx, note in enumerate(notes)
    ]


def _sticky_action_reply(cfg: dict, *, mode: str, toast: str = "") -> dict:
    reply: Dict[str, Any] = {
        "ok": True,
        "stickyState": {
            "mode": mode,
            "activeIndex": cfg["active_index"],
            "note": {key: cfg[key] for key in sticky.NOTE_FIELDS},
            "items": _sticky_stack_items(cfg),
            "clientState": sticky.client_state(cfg, for_grid=False),
        },
    }
    if toast:
        reply["toast"] = toast
    return reply


def _sticky_page() -> dict:
    spec = common.WIDGET_SPECS["sticky"]
    cfg = sticky.get_config()
    stack_items = _sticky_stack_items(cfg)
    fields: List[dict] = [
        {
            "id": "bento_sticky_stack",
            "type": "sticky_stack",
            "label": "Stacked notes",
            "items": stack_items,
            "default": 0,
        },
        {
            "id": "bento_sticky_note_text",
            "type": "text",
            "multiline": True,
            "label": "Note text",
            "placeholder": "Write your note here…",
            "bind": _bind("bento_sticky", "note_text"),
            "default": sticky.DEFAULT_NOTE["note_text"],
        },
        {
            "id": "bento_sticky_text_align",
            "type": "choice",
            "label": "Alignment",
            "bind": _bind("bento_sticky", "text_align"),
            "default": "Left",
            "options": [
                {"value": "Left", "label": "Left"},
                {"value": "Center", "label": "Center"},
                {"value": "Right", "label": "Right"},
            ],
        },
        {
            "id": "bento_sticky_font_size",
            "type": "choice",
            "label": "Font size",
            "bind": _bind("bento_sticky", "font_size"),
            "default": "Medium",
            "options": [
                {"value": "Small", "label": "S"},
                {"value": "Medium", "label": "M"},
                {"value": "Large", "label": "L"},
            ],
        },
        {
            "id": "bento_sticky_font",
            "type": "font",
            "label": "Font",
            "bind": _bind("bento_sticky", "font"),
            "default": "system",
            "options": _sticky_font_options(),
        },
        _single_color(
            "bento_sticky_bg_color",
            "Paper color",
            _bind("bento_sticky", "bg_color"),
            "#fef3c7",
        ),
        {
            "id": "bento_sticky_opacity",
            "type": "slider",
            "label": "Opacity",
            "bind": _bind("bento_sticky", "opacity", scale=100),
            "default": 100,
            "min": 10,
            "max": 100,
            "suffix": "%",
        },
    ]
    controls = _compact_section("bento_sticky_controls", "", fields)
    controls["font_menu_label"] = "Note Fonts"
    controls["font_roles"] = [{
        "id": "font_bento_sticky",
        "title": "Note text",
        "role_key": "bento_sticky",
        "fallback_role_key": "",
        "description": "Changes the font family and size for the selected sticky note.",
        "field_ids": ["bento_sticky_font", "bento_sticky_font_size"],
    }]
    return {
        "id": "bento_sticky",
        "legacy_name": "Sticky",
        "title": "Sticky",
        "group": "widgets",
        "description": spec["subtitle"],
        "accent": spec["accent"],
        "bento_widget_id": "sticky",
        "logo_uri": common.logo_url("sticky", mini=False),
        "mini_logo_uri": common.logo_url("sticky", mini=True),
        "tabbed": False,
        "post_save": ["bento_sticky"],
        "sections": [
            _preview_section("sticky"),
            controls,
        ],
    }


_PAGE_BUILDERS = {
    "bento_berry": _berry_page,
    "bento_global": _global_page,
    "bento_hours": _hours_page,
    "bento_power": _power_page,
    "bento_sticky": _sticky_page,
}


def build_page(page_id: str) -> dict | None:
    builder = _PAGE_BUILDERS.get(page_id)
    return builder() if builder else None


def build_pages() -> List[dict]:
    return [builder() for builder in _PAGE_BUILDERS.values()]


def is_widget_placed(widget_id: str, conf: dict | None = None) -> bool:
    root = conf if isinstance(conf, dict) else onigiri_config.get_config_readonly()
    grid = (root.get("onigiriWidgetLayout", {}) or {}).get("grid", {}) or {}
    return widget_id in grid


def widget_placement_map(conf: dict | None = None) -> Dict[str, bool]:
    return {wid: is_widget_placed(wid, conf) for wid in bento_widgets.BUILTIN_WIDGET_IDS}


def _find_free_slot(grid: dict, row_span: int, col_span: int, cols: int) -> int:
    occupied = set()
    for cfg in grid.values():
        if not isinstance(cfg, dict):
            continue
        pos = int(cfg.get("pos", 0) or 0)
        rs = max(1, int(cfg.get("row", 1) or 1))
        cs = max(1, int(cfg.get("col", 1) or 1))
        r0, c0 = pos // cols, pos % cols
        for r in range(r0, r0 + rs):
            for c in range(c0, c0 + cs):
                occupied.add((r, c))
    for r in range(0, 60):
        for c in range(0, max(1, cols - col_span + 1)):
            if all((rr, cc) not in occupied for rr in range(r, r + row_span) for cc in range(c, c + col_span)):
                return r * cols + c
    return len(grid) * cols


def toggle_widget_on_grid(widget_id: str, enabled: bool) -> dict:
    if widget_id not in bento_widgets.BUILTIN_WIDGET_IDS:
        return {"ok": False, "error": "Unknown widget."}
    conf = onigiri_config.get_config()
    layout = conf.setdefault("onigiriWidgetLayout", {})
    grid = layout.setdefault("grid", {})
    archive = layout.get("archive", [])
    cols = max(1, int(layout.get("column_count", 4) or 4))

    if enabled:
        if widget_id not in grid:
            rs, cs = common.WIDGET_SPECS[widget_id]["default_span"]
            pos = _find_free_slot(grid, rs, cs, cols)
            grid[widget_id] = {
                "pos": pos,
                "row": rs,
                "col": cs,
                "display_name": common.WIDGET_SPECS[widget_id]["name"],
            }
        if isinstance(archive, dict):
            archive.pop(widget_id, None)
        elif isinstance(archive, list):
            archive[:] = [w for w in archive if w != widget_id]
    else:
        grid.pop(widget_id, None)
        if isinstance(archive, dict):
            archive[widget_id] = {"display_name": common.WIDGET_SPECS[widget_id]["name"]}
        elif isinstance(archive, list) and widget_id not in archive:
            archive.append(widget_id)
    layout["archive"] = archive
    onigiri_config.write_config(conf)
    if getattr(mw, "state", "") == "deckBrowser":
        from ..core.refresh import schedule_ui_refresh

        schedule_ui_refresh(0)
    return {"ok": True, "placed": is_widget_placed(widget_id, conf), "placement": widget_placement_map(conf)}


def run_action(action: str, parent=None, arg: str = "") -> dict:
    if action == "berry_rescan":
        cfg = berry.get_config()
        known, status = berry.scan_known_devices(cfg, max_age=0)
        cfg["known_devices"] = known
        common.save_widget_config("berry", cfg)
        return {
            "ok": True,
            "toast": f"Found {len(status)} Bluetooth device(s).",
            "reload_bento_page": "bento_berry",
        }

    if action == "global_refresh":
        global_weather.invalidate_cache(clear_data=False)
        global_weather.refresh_weather_async(force=True)
        return {"ok": True, "toast": "Refreshing weather…"}

    if action == "hours_add_image":
        os.makedirs(common.HOURS_GALLERY_DIR, exist_ok=True)
        existing = hours.gallery_images()
        if len(existing) >= 3:
            return {"ok": False, "error": "The gallery can contain up to three images."}
        path, _ = QFileDialog.getOpenFileName(parent or mw, "Add background image", "", "Images (*.png *.gif)")
        if not path:
            return {"ok": True}
        filename = os.path.basename(path)
        shutil.copy2(path, os.path.join(common.HOURS_GALLERY_DIR, filename))
        cfg = hours.get_config()
        cfg["bg_image"] = filename
        cfg["use_bg_color"] = False
        cfg["use_bg_gradient"] = False
        cfg["use_bg_image"] = True
        cfg["background_type"] = "Image"
        common.save_widget_config("hours", cfg)
        return {"ok": True, "reload_bento_page": "bento_hours", "toast": "Image added."}

    if action == "hours_delete_image":
        cfg = hours.get_config()
        filename = str(cfg.get("bg_image") or "")
        if not filename:
            return {"ok": False, "error": "Select an image first."}
        if os.path.basename(filename) != filename:
            return {"ok": False, "error": "Invalid gallery image."}
        target = os.path.join(common.HOURS_GALLERY_DIR, filename)
        if os.path.isfile(target):
            os.remove(target)
        cfg["bg_image"] = ""
        common.save_widget_config("hours", cfg)
        return {"ok": True, "reload_bento_page": "bento_hours", "toast": "Image deleted."}

    if action == "toggle_grid":
        wid, _, flag = arg.partition(":")
        return toggle_widget_on_grid(wid, flag == "1")

    if action == "sticky_select":
        try:
            idx = int(arg)
        except ValueError:
            return {"ok": False, "error": "Invalid note index."}
        cfg = sticky.select_note(sticky.get_config(), idx)
        common.save_widget_config("sticky", cfg)
        if getattr(mw, "state", "") == "deckBrowser":
            from ..core.refresh import schedule_ui_refresh

            schedule_ui_refresh(0)
        return _sticky_action_reply(cfg, mode="select")

    if action == "sticky_add":
        cfg, ok, err = sticky.add_note(sticky.get_config())
        if not ok:
            return {"ok": False, "error": err}
        common.save_widget_config("sticky", cfg)
        if getattr(mw, "state", "") == "deckBrowser":
            from ..core.refresh import schedule_ui_refresh

            schedule_ui_refresh(0)
        return _sticky_action_reply(cfg, mode="sync", toast="Note added to stack.")

    if action == "sticky_duplicate":
        cfg, ok, err = sticky.duplicate_note(sticky.get_config(), arg)
        if not ok:
            return {"ok": False, "error": err}
        common.save_widget_config("sticky", cfg)
        if getattr(mw, "state", "") == "deckBrowser":
            from ..core.refresh import schedule_ui_refresh

            schedule_ui_refresh(0)
        return _sticky_action_reply(cfg, mode="sync", toast="Note duplicated.")

    if action == "sticky_delete":
        cfg, ok, err = sticky.delete_note(sticky.get_config(), arg)
        if not ok:
            return {"ok": False, "error": err}
        common.save_widget_config("sticky", cfg)
        if getattr(mw, "state", "") == "deckBrowser":
            from ..core.refresh import schedule_ui_refresh

            schedule_ui_refresh(0)
        return _sticky_action_reply(cfg, mode="sync", toast="Note removed.")

    if action == "sticky_move":
        idx_raw, _, delta_raw = arg.partition(":")
        try:
            idx = int(idx_raw)
            delta = int(delta_raw)
        except ValueError:
            return {"ok": False, "error": "Invalid move request."}
        cfg, moved = sticky.move_note(sticky.get_config(), idx, delta)
        if not moved:
            return {"ok": True}
        common.save_widget_config("sticky", cfg)
        if getattr(mw, "state", "") == "deckBrowser":
            from ..core.refresh import schedule_ui_refresh

            schedule_ui_refresh(0)
        return _sticky_action_reply(cfg, mode="sync")

    return {"ok": False, "error": f"Unknown Bento action: {action}"}
