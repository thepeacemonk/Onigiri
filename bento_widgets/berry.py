"""Built-in Berry widget (redesigned Bluetooth devices card)."""

from __future__ import annotations

import copy
import html as html_lib
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List

from aqt import mw
from aqt.qt import QTimer

from . import common

WIDGET_ID = "berry"
ICONS_DIR = os.path.join(common.ASSETS_DIR, "berry_icons")
LIVE_REFRESH_SECONDS = 15

DEFAULT_CONFIG: Dict[str, Any] = {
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
            "connected_background": "rgba(189, 135, 250, 0.20)",
            "connected_dot": "#34C759",
        },
        "dark": {
            "background": "#2c2d30",
            "title": "#f5f5f7",
            "item_background": "rgba(255, 255, 255, 0.08)",
            "item_text": "#f5f5f7",
            "icon": "#d1d5db",
            "empty_text": "#a1a1a6",
            "connected_background": "rgba(189, 135, 250, 0.24)",
            "connected_dot": "#30D158",
        },
    },
}

TYPE_LABELS = {
    "headphone": "Audio",
    "keyboard": "Keyboard",
    "mouse": "Mouse",
    "controller": "Controller",
    "computer": "Computer",
    "bluetooth": "Bluetooth",
}

PREVIEW_DEVICE_SETS = {
    "devices": [
        {"name": "AirPods Pro", "type": "headphone", "key": "preview_airpods", "connected": True},
        {"name": "Magic Keyboard", "type": "keyboard", "key": "preview_keyboard", "connected": False},
        {"name": "8BitDo Micro", "type": "controller", "key": "preview_pad", "connected": False},
    ],
    "empty": [],
}

_CACHE: Dict[str, Any] = {"time": 0.0, "devices": None}
_ICONS_CACHE: Dict[str, str] = {}
_scan_in_flight = False
_last_signature = None
_poll_timer = None


def device_key(address: str, name: str = "") -> str:
    text = str(address or "")
    match = re.search(r"([0-9A-Fa-f]{2}[:\-_]?){5}[0-9A-Fa-f]{2}", text)
    if match:
        return "mac_" + re.sub(r"[^0-9a-f]", "", match.group(0).lower())
    base = re.sub(r"[^0-9a-z]+", "_", (name or text).lower()).strip("_")
    return "name_" + (base or "unknown")


def classify_device(name: str) -> str:
    name_lower = str(name or "").lower()
    if "keyboard" in name_lower:
        return "keyboard"
    if "mouse" in name_lower or "trackpad" in name_lower:
        return "mouse"
    if any(tok in name_lower for tok in ("headphone", "headset", "buds", "airpods", "wh-1000xm5")):
        return "headphone"
    if "controller" in name_lower or "gamepad" in name_lower or "8bitdo" in name_lower:
        return "controller"
    if any(tok in name_lower for tok in ("imac", "macbook", "pc")):
        return "computer"
    return "bluetooth"


def _make_device(name: str, address: str, connected: bool) -> Dict[str, Any]:
    return {
        "name": str(name or "").strip(),
        "type": classify_device(name),
        "address": address,
        "key": device_key(address, name),
        "connected": bool(connected),
    }


def _hidden_startupinfo():
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return si


def _get_windows_devices_paired():
    ps_script = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$key = '{83DA6326-97A6-4088-9453-A1923F573B29} 15'
$devs = @(Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue |
  Where-Object { $_.InstanceId -match '^(BTHENUM|BTHLE)\\DEV_' })
$props = @{}
if ($devs.Count -gt 0) {
  $devs | Get-PnpDeviceProperty -KeyName $key -ErrorAction SilentlyContinue |
    ForEach-Object { $props[$_.InstanceId] = $_.Data }
}
$out = @($devs | ForEach-Object {
  [pscustomobject]@{ Name = $_.FriendlyName; Id = $_.InstanceId; Connected = $props[$_.InstanceId] }
})
ConvertTo-Json -InputObject @($out) -Compress
"""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True, check=True, timeout=15,
            startupinfo=_hidden_startupinfo(), encoding="utf-8", errors="replace",
        )
        raw = result.stdout.strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        return [
            _make_device(info["Name"], info.get("Id", ""), info.get("Connected") is True)
            for info in (data or []) if (info or {}).get("Name")
        ]
    except Exception:
        return None


def _get_windows_devices_pnp() -> List[Dict[str, Any]]:
    devices: List[Dict[str, Any]] = []
    try:
        cmd = [
            "powershell", "-Command",
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "Get-PnpDevice -Class 'Bluetooth' | Where-Object { $_.Status -eq 'OK' } | "
            "Select-Object FriendlyName, DeviceID | ConvertTo-Json",
        ]
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True, timeout=10,
            startupinfo=_hidden_startupinfo(), encoding="utf-8", errors="replace",
        )
        data = json.loads(result.stdout)
        if isinstance(data, dict):
            data = [data]
        invalid = (
            "enumerator", "enumerador", "avrcp", "a2dp", "hfp", "hands-free",
            "le bluetooth", "le_bluetooth", "rfcomm", "protocol", "tdi",
            "service", "serviço", "intel", "realtek", "qualcomm", "mediatek",
            "wireless bluetooth", "microsoft bluetooth", "generic bluetooth",
            "oobe", "gatt", "endpoint", "generic", "aadp", "iap", "spp",
        )
        for info in data:
            name = info.get("FriendlyName")
            if name and not any(k in name.lower() for k in invalid):
                devices.append(_make_device(name, info.get("DeviceID", ""), False))
    except Exception as exc:
        print(f"Onigiri [Berry]: Windows scan failed: {exc}")
    return devices


def _bluetoothctl_devices(*args) -> Dict[str, str]:
    found: Dict[str, str] = {}
    result = subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=10)
    pattern = re.compile(r"Device\s([0-9A-Fa-f:]{17})\s(.+)")
    for line in result.stdout.splitlines():
        match = pattern.search(line)
        if match:
            address, name = match.groups()
            found[address.strip()] = name.strip()
    return found


def _get_linux_devices() -> List[Dict[str, Any]]:
    devices: List[Dict[str, Any]] = []
    try:
        connected = _bluetoothctl_devices("devices", "Connected")
        paired = _bluetoothctl_devices("devices", "Paired") or _bluetoothctl_devices("paired-devices")
        merged = dict(paired)
        merged.update(connected)
        for address, name in merged.items():
            devices.append(_make_device(name, address, address in connected))
    except Exception as exc:
        print(f"Onigiri [Berry]: Linux scan failed: {exc}")
    return devices


def _get_macos_devices() -> List[Dict[str, Any]]:
    devices: List[Dict[str, Any]] = []
    try:
        result = subprocess.run(
            ["system_profiler", "SPBluetoothDataType", "-json"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        data = json.loads(result.stdout)
        sections = data.get("SPBluetoothDataType", [])
        if not sections:
            return []
        section = sections[0]
        groups = (
            (section.get("device_connected") or section.get("devices_connected") or [], True),
            (section.get("device_not_connected") or section.get("devices_not_connected") or [], False),
        )
        for device_list, is_connected in groups:
            for device_dict in device_list:
                for dev_name, dev_info in device_dict.items():
                    address = (dev_info or {}).get("device_address", "")
                    devices.append(_make_device(dev_name, address, is_connected))
    except Exception as exc:
        print(f"Onigiri [Berry]: macOS scan failed: {exc}")
    return devices


def _scan_devices() -> List[Dict[str, Any]]:
    platform = sys.platform
    if platform == "darwin":
        devices = _get_macos_devices()
    elif platform == "win32":
        paired = _get_windows_devices_paired()
        devices = _get_windows_devices_pnp() if paired is None else paired
    elif platform.startswith("linux"):
        devices = _get_linux_devices()
    else:
        return []
    merged: Dict[str, Dict[str, Any]] = {}
    for device in devices:
        existing = merged.get(device["key"])
        if existing is None:
            merged[device["key"]] = device
        elif device.get("connected") and not existing.get("connected"):
            existing["connected"] = True
    return list(merged.values())


def get_devices(max_age: float = 15.0) -> List[Dict[str, Any]]:
    now = time.monotonic()
    if _CACHE["devices"] is not None and now - _CACHE["time"] < max_age:
        return [dict(d) for d in _CACHE["devices"]]
    devices = _scan_devices()
    _CACHE["time"] = time.monotonic()
    _CACHE["devices"] = [dict(d) for d in devices]
    return devices


def cached_devices():
    if _CACHE["devices"] is None:
        return None
    return [dict(d) for d in _CACHE["devices"]]


def get_icons() -> Dict[str, str]:
    if _ICONS_CACHE:
        return _ICONS_CACHE
    if not os.path.isdir(ICONS_DIR):
        return {}
    for filename in os.listdir(ICONS_DIR):
        if filename.endswith(".svg"):
            icon_name = os.path.splitext(filename)[0]
            content = common.load_text_asset(os.path.join(ICONS_DIR, filename))
            if content:
                _ICONS_CACHE[icon_name] = content
    return _ICONS_CACHE


def get_config(conf: dict | None = None) -> dict:
    cfg = common.get_widget_config(WIDGET_ID, DEFAULT_CONFIG, conf)
    if str(cfg.get("widget_title") or "").strip().lower() in ("", "bluetooth devices"):
        cfg["widget_title"] = "Berry"
    return cfg


def prepare_devices(devices, config: dict) -> List[Dict[str, Any]]:
    visibility = config.get("device_visibility", {}) or {}
    show_disconnected = config.get("show_disconnected", True)
    visible = []
    for device in devices or []:
        key = device.get("key") or device_key(device.get("address", ""), device.get("name", ""))
        if visibility.get(key, True) is False:
            continue
        if not device.get("connected") and not show_disconnected:
            continue
        visible.append(device)
    visible.sort(key=lambda d: (not d.get("connected"), str(d.get("name", "")).lower()))
    return visible


def remember_devices(devices, write: bool = True) -> bool:
    cfg = get_config()
    known = cfg.setdefault("known_devices", {})
    changed = False
    for device in devices or []:
        key = device.get("key")
        if not key:
            continue
        entry = {"name": device.get("name", "Unknown Device"), "type": device.get("type", "bluetooth")}
        if known.get(key) != entry:
            known[key] = entry
            changed = True
    if changed and write:
        try:
            common.save_widget_config(WIDGET_ID, cfg)
        except Exception as exc:
            print(f"Onigiri [Berry]: could not save known devices: {exc}")
    return changed


def scan_known_devices(config: dict, max_age: float = 10.0):
    try:
        live = get_devices(max_age=max_age)
    except Exception as exc:
        print(f"Onigiri [Berry]: device scan failed: {exc}")
        live = []
    known = copy.deepcopy(config.get("known_devices", {}) or {})
    status: Dict[str, bool] = {}
    for device in live:
        key = device.get("key")
        if not key:
            continue
        known[key] = {"name": device.get("name", "Unknown Device"), "type": device.get("type", "bluetooth")}
        status[key] = bool(device.get("connected"))
    return known, status


def sorted_known_devices(known: dict, status: dict):
    def rank(item):
        key, info = item
        group = 0 if status.get(key) else (1 if key in status else 2)
        return (group, str(info.get("name", "")).lower())

    return sorted((known or {}).items(), key=rank)


def device_status_text(key: str, info: dict, status: dict) -> str:
    kind = TYPE_LABELS.get(info.get("type", "bluetooth"), "Bluetooth")
    state = "Connected now" if status.get(key) else ("Paired" if key in status else "Not currently paired")
    return f"{state} · {kind}"


def resolve_is_dark(theme_setting: str, config: dict) -> bool:
    if theme_setting == "system" or bool(config.get("match_onigiri_theme", True)):
        return common.is_dark_mode()
    return theme_setting == "dark"


def generate_css(is_dark: bool, config: dict, for_grid: bool = True) -> str:
    mode = "dark" if is_dark else "light"
    colors = (config.get("colors", {}) or {}).get(mode, {}) or {}
    match_onigiri = bool(config.get("match_onigiri_theme", True))

    if match_onigiri:
        t = common.onigiri_theme_tokens(is_dark)
        fg = f"var(--fg, {t['fg']})"
        subtle = f"var(--fg-subtle, {t['fg_subtle']})"
        accent = f"var(--accent-color, {t['accent']})"
        bg_val = f"var(--onigiri-box-effect-bg, {t['box_bg']})"
        item_bg = f"color-mix(in srgb, {fg} 5%, transparent)"
        item_bg_hover = f"color-mix(in srgb, {fg} 9%, transparent)"
        conn_bg = f"color-mix(in srgb, {accent} 16%, transparent)"
        conn_dot = accent
        title_color = f"var(--swidget-label-color, {subtle})"
        icon_color = subtle
        empty_color = subtle
        dot_ring = f"var(--canvas-inset, {t['inset']})"
        blur_rule = (
            f"backdrop-filter: blur(var(--onigiri-box-effect-blur, {t['blur']}));"
            f"-webkit-backdrop-filter: blur(var(--onigiri-box-effect-blur, {t['blur']}));"
        )
    else:
        bg_raw = colors.get("background", "#2c2d30" if is_dark else "#e8e8ed")
        bg_opacity = config.get("background_opacity_percent", 100)
        bg_val = bg_raw if str(bg_raw).startswith("rgba") else common.hex_to_rgba_percent(bg_raw, bg_opacity)
        fg = colors.get("item_text", "#f5f5f7" if is_dark else "#1d1d1f")
        subtle = colors.get("empty_text", "#a1a1a6" if is_dark else "#6e6e73")
        title_color = colors.get("title", fg)
        item_bg = colors.get("item_background", "rgba(255,255,255,0.08)" if is_dark else "rgba(0,0,0,0.05)")
        item_bg_hover = "rgba(255,255,255,0.14)" if is_dark else "rgba(0,0,0,0.09)"
        conn_bg = colors.get("connected_background", "rgba(48,209,88,0.22)")
        conn_dot = colors.get("connected_dot", "#30D158")
        icon_color = colors.get("icon", subtle)
        empty_color = subtle
        dot_ring = "#2c2d30" if is_dark else "#ffffff"
        blur_rule = "backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);"

    radius_val = f"var(--onigiri-box-effect-radius, {common.onigiri_widget_radius()}px)"
    css = f"""
        @keyframes berry-pulse {{
            0%, 100% {{ transform: scale(1); opacity: 0.72; }}
            50%      {{ transform: scale(1.28); opacity: 1; }}
        }}
        #Berry-widget-container {{
            position: relative;
            display: flex;
            flex-direction: column;
            width: {'100%' if for_grid else '220px'};
            height: {'100%' if for_grid else '210px'};
            min-width: 0;
            min-height: 0;
            padding: 13px 14px;
            margin: 0;
            box-sizing: border-box;
            background: {bg_val};
            color: {fg};
            border-radius: {radius_val};
            font-family: var(--font-main, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif);
            overflow: hidden;
            {blur_rule}
        }}
        .Berry-head {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 10px;
            flex: 0 0 auto;
        }}
        #Berry-title {{
            margin: 0;
            padding: 0;
            font-family: var(--font-small-title, var(--font-main, inherit));
            font-size: 11.5px;
            font-weight: 600;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            color: {title_color};
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            min-width: 0;
        }}
        .Berry-count-pill {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            flex: 0 0 auto;
            height: 20px;
            padding: 0 7px;
            border-radius: 999px;
            background: {item_bg};
            font-size: 10px;
            font-weight: 700;
            color: {subtle};
            font-variant-numeric: tabular-nums;
        }}
        .Berry-count-pill.has-live {{
            background: {conn_bg};
            color: {conn_dot};
        }}
        .Berry-count-dot {{
            width: 6px;
            height: 6px;
            border-radius: 50%;
            background: currentColor;
            opacity: 0.45;
        }}
        .Berry-count-pill.has-live .Berry-count-dot {{
            opacity: 1;
            animation: berry-pulse 2.2s ease-in-out infinite;
        }}

        .Berry-list-wrap {{
            position: relative;
            flex: 1 1 auto;
            min-height: 0;
            width: 100%;
            display: flex;
        }}
        #Berry-device-list {{
            display: flex;
            flex-direction: column;
            gap: 6px;
            width: 100%;
            flex: 1 1 auto;
            min-height: 0;
            overflow-y: auto;
            padding: 0;
            box-sizing: border-box;
            scrollbar-width: none;
            -ms-overflow-style: none;
        }}
        #Berry-device-list::-webkit-scrollbar {{
            display: none;
            width: 0;
            height: 0;
        }}
        .Berry-scroll-track {{
            position: absolute;
            top: 2px;
            right: -8px;
            bottom: 2px;
            width: 6px;
            border-radius: 999px;
            opacity: 0;
            pointer-events: none;
            transition: opacity 0.2s ease;
            z-index: 3;
        }}
        .Berry-scroll-track.is-needed {{
            pointer-events: auto;
        }}
        #Berry-widget-container:hover .Berry-scroll-track.is-needed,
        .Berry-scroll-track.is-scrolling {{
            opacity: 1;
        }}
        .Berry-scroll-thumb {{
            position: absolute;
            top: 0;
            right: 1px;
            width: 4px;
            min-height: 22px;
            border-radius: 999px;
            background: {subtle};
            opacity: 0.42;
            cursor: grab;
            transition: opacity 0.16s ease, width 0.16s ease, right 0.16s ease, background-color 0.16s ease;
        }}
        .Berry-scroll-track:hover .Berry-scroll-thumb,
        .Berry-scroll-track.is-dragging .Berry-scroll-thumb {{
            width: 5px;
            right: 0.5px;
            opacity: 0.82;
            background: {conn_dot};
        }}
        .Berry-scroll-track.is-dragging .Berry-scroll-thumb {{
            cursor: grabbing;
            will-change: transform;
        }}

        .Berry-device-item {{
            display: flex;
            align-items: center;
            gap: 9px;
            padding: 7px 9px;
            border-radius: 11px;
            background: {item_bg};
            color: {fg};
            transition: background-color 0.16s ease, transform 0.16s ease;
            flex: 0 0 auto;
            min-width: 0;
        }}
        .Berry-device-item:hover {{
            background: {item_bg_hover};
            transform: translateX(2px);
        }}
        .Berry-device-item.is-connected {{
            background: {conn_bg};
        }}
        .Berry-device-icon {{
            position: relative;
            flex: 0 0 28px;
            width: 28px;
            height: 28px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            background: {item_bg};
        }}
        .Berry-device-item.is-connected .Berry-device-icon {{
            background: rgba(255,255,255,0.16);
        }}
        .Berry-device-icon svg {{
            width: 16px;
            height: 16px;
            fill: {icon_color};
        }}
        .Berry-device-item.is-connected .Berry-device-icon svg {{
            fill: {conn_dot};
        }}
        .Berry-status-dot {{
            position: absolute;
            right: -2px;
            bottom: -2px;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: {conn_dot};
            border: 2px solid {dot_ring};
            box-sizing: content-box;
        }}
        .Berry-device-meta {{
            display: flex;
            flex-direction: column;
            min-width: 0;
            flex: 1 1 auto;
            line-height: 1.2;
            text-align: left;
        }}
        .Berry-device-name {{
            font-size: 12.5px;
            font-weight: 600;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .Berry-device-sub {{
            font-size: 10.5px;
            color: {subtle};
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .Berry-device-item.is-connected .Berry-device-sub {{
            color: {conn_dot};
            font-weight: 600;
        }}
        .Berry-device-item-empty {{
            margin: auto;
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 8px;
            text-align: center;
            color: {empty_color};
            font-size: 12px;
        }}
        .Berry-empty-icon {{
            width: 34px;
            height: 34px;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            background: {item_bg};
        }}
        .Berry-empty-icon svg {{
            width: 18px;
            height: 18px;
            fill: {empty_color};
            opacity: 0.7;
        }}
        @media (prefers-reduced-motion: reduce) {{
            .Berry-count-pill.has-live .Berry-count-dot {{ animation: none !important; }}
            .Berry-device-item {{ transition: none !important; }}
        }}
    """
    css += common.widget_outline_css("#Berry-widget-container", is_dark)
    if for_grid:
        css += common.cell_fill_css("#Berry-widget-container")
    return css


def generate_list_html(devices, searching: bool = False) -> str:
    icons = get_icons()
    if not devices:
        text = "Scanning…" if searching else "No devices to show"
        bt_icon = icons.get("bluetooth", "")
        return (
            f'<div class="Berry-device-item-empty">'
            f'<span class="Berry-empty-icon">{bt_icon}</span>'
            f'<span>{text}</span>'
            f'</div>'
        )
    items = []
    for device in devices:
        name = html_lib.escape(str(device.get("name", "Unknown Device")))
        dev_type = device.get("type", "bluetooth")
        type_label = TYPE_LABELS.get(dev_type, "Bluetooth")
        icon_svg = icons.get(dev_type, icons.get("bluetooth", ""))
        connected = bool(device.get("connected"))
        css_class = "Berry-device-item is-connected" if connected else "Berry-device-item"
        dot = '<span class="Berry-status-dot"></span>' if connected else ""
        sub = f"Connected · {type_label}" if connected else f"Paired · {type_label}"
        items.append(
            f'<div class="{css_class}" title="{html_lib.escape(sub)}">'
            f'<div class="Berry-device-icon">{icon_svg}{dot}</div>'
            f'<div class="Berry-device-meta">'
            f'<span class="Berry-device-name">{name}</span>'
            f'<span class="Berry-device-sub">{sub}</span>'
            f'</div>'
            f'</div>'
        )
    return "".join(items)


def generate_html(devices, config: dict, is_dark: bool = False, searching: bool = False) -> str:
    mode = "dark" if is_dark else "light"
    title = html_lib.escape(str(config.get("widget_title") or "Berry"))
    live_count = sum(1 for d in (devices or []) if d.get("connected"))
    pill_cls = "Berry-count-pill has-live" if live_count > 0 else "Berry-count-pill"
    classes = f"{mode}-theme"
    if bool(config.get("match_onigiri_theme", True)):
        classes += " onigiri-themed"
    return (
        f'<div id="Berry-widget-container" class="{classes}">'
        f'<div class="Berry-head">'
        f'<h3 id="Berry-title">{title}</h3>'
        f'<span class="{pill_cls}" id="Berry-live-pill"><i class="Berry-count-dot"></i><span>{live_count}</span></span>'
        f'</div>'
        f'<div class="Berry-list-wrap">'
        f'<div id="Berry-device-list">{generate_list_html(devices, searching)}</div>'
        f'<div class="Berry-scroll-track" id="Berry-scroll-track" aria-hidden="true">'
        f'<div class="Berry-scroll-thumb" id="Berry-scroll-thumb"></div>'
        f'</div>'
        f'</div>'
        f'</div>'
        f'<script>'
        f'(function(){{'
        f'function init(){{'
        f'if(window.__berryCleanup)window.__berryCleanup();'
        f'var root=document.getElementById("Berry-widget-container");'
        f'var list=document.getElementById("Berry-device-list");'
        f'var track=document.getElementById("Berry-scroll-track");'
        f'var thumb=document.getElementById("Berry-scroll-thumb");'
        f'if(!root||!list||!track||!thumb)return;'
        f'root.dataset.berrySb="1";'
        f'var initialFrame=0,initialTimer=0,hideTimer=null,dragging=false,dragStartY=0,dragStartScroll=0,ro=null,mo=null,rafId=0;'
        f'function update(){{'
        f'if(!root.isConnected){{cleanup();return;}}'
        f'var sh=list.scrollHeight,ch=list.clientHeight,th=track.clientHeight;'
        f'if(sh<=ch+1||th<=0){{track.classList.remove("is-needed");return;}}'
        f'track.classList.add("is-needed");'
        f'var ratio=ch/sh;'
        f'var thumbH=Math.max(22,Math.round(th*ratio));'
        f'var maxThumb=Math.max(1,th-thumbH);'
        f'var maxScroll=Math.max(1,sh-ch);'
        f'var y=Math.round((list.scrollTop/maxScroll)*maxThumb);'
        f'thumb.style.height=thumbH+"px";'
        f'thumb.style.transform="translateY("+y+"px)";'
        f'}}'
        f'function ping(){{'
        f'track.classList.add("is-scrolling");'
        f'if(hideTimer)clearTimeout(hideTimer);'
        f'if(!dragging)hideTimer=setTimeout(function(){{track.classList.remove("is-scrolling");}},850);'
        f'}}'
        f'function onScroll(){{update();ping();}}'
        f'function onThumbDown(e){{'
        f'e.preventDefault();e.stopPropagation();'
        f'dragging=true;dragStartY=e.clientY;dragStartScroll=list.scrollTop;'
        f'track.classList.add("is-dragging","is-scrolling");'
        f'if(thumb.setPointerCapture)thumb.setPointerCapture(e.pointerId);'
        f'}}'
        f'function onMove(e){{'
        f'if(!dragging)return;'
        f'var th=track.clientHeight,thumbH=thumb.offsetHeight||22;'
        f'var maxThumb=Math.max(1,th-thumbH),maxScroll=Math.max(1,list.scrollHeight-list.clientHeight);'
        f'list.scrollTop=dragStartScroll+((e.clientY-dragStartY)/maxThumb)*maxScroll;'
        f'}}'
        f'function onUp(){{'
        f'if(!dragging)return;dragging=false;'
        f'track.classList.remove("is-dragging");ping();'
        f'}}'
        f'function onTrackDown(e){{'
        f'if(e.target===thumb)return;'
        f'var rect=track.getBoundingClientRect();'
        f'var thumbH=thumb.offsetHeight||22;'
        f'var maxThumb=Math.max(1,rect.height-thumbH);'
        f'var pct=Math.max(0,Math.min(1,(e.clientY-rect.top-thumbH/2)/maxThumb));'
        f'list.scrollTo({{top:pct*(list.scrollHeight-list.clientHeight),behavior:"smooth"}});'
        f'}}'
        f'function cleanup(){{'
        f'window.removeEventListener("pagehide",cleanup);'
        f'list.removeEventListener("scroll",onScroll);'
        f'thumb.removeEventListener("pointerdown",onThumbDown);'
        f'track.removeEventListener("pointerdown",onTrackDown);'
        f'if(initialFrame){{cancelAnimationFrame(initialFrame);initialFrame=0;}}'
        f'if(initialTimer){{clearTimeout(initialTimer);initialTimer=0;}}'
        f'if(window.__berryUpdateScrollbar===update)delete window.__berryUpdateScrollbar;'
        f'if(hideTimer){{clearTimeout(hideTimer);hideTimer=null;}}'
        f'if(rafId){{cancelAnimationFrame(rafId);rafId=0;}}'
        f'window.removeEventListener("pointermove",onMove);'
        f'window.removeEventListener("pointerup",onUp);'
        f'if(ro){{ro.disconnect();ro=null;}}'
        f'if(mo){{mo.disconnect();mo=null;}}'
        f'if(window.__berryCleanup===cleanup)delete window.__berryCleanup;'
        f'}}'
        f'list.addEventListener("scroll",onScroll,{{passive:true}});'
        f'thumb.addEventListener("pointerdown",onThumbDown);'
        f'window.addEventListener("pointermove",onMove);'
        f'window.addEventListener("pointerup",onUp);'
        f'track.addEventListener("pointerdown",onTrackDown);'
        f'if(window.ResizeObserver){{ro=new ResizeObserver(update);ro.observe(list);ro.observe(track);}}'
        f'if(window.MutationObserver){{mo=new MutationObserver(function(){{if(!rafId)rafId=requestAnimationFrame(function(){{rafId=0;update();}});}});mo.observe(list,{{childList:true,subtree:true}});}}'
        f'window.__berryCleanup=cleanup;'
        f'window.__berryUpdateScrollbar=update;'
        f'window.addEventListener("pagehide",cleanup,{{once:true}});'
        f'initialFrame=requestAnimationFrame(function(){{initialFrame=0;update();}});'
        f'initialTimer=setTimeout(function(){{initialTimer=0;update();}},80);'
        f'}}'
        f'init();'
        f'}})();'
        f'</script>'
    )


def _signature(devices):
    return tuple(sorted((d.get("key"), d.get("name"), bool(d.get("connected"))) for d in devices or []))


def _push_list_to_webview(devices):
    deck_browser = getattr(mw, "deckBrowser", None)
    web = getattr(deck_browser, "web", None)
    if web is None or getattr(mw, "state", "") != "deckBrowser":
        return
    cfg = get_config()
    prepared = prepare_devices(devices, cfg)
    live_count = sum(1 for d in prepared if d.get("connected"))
    list_html = generate_list_html(prepared)
    web.eval(
        "(function(){"
        f"var l=document.getElementById('Berry-device-list');if(l)l.innerHTML={json.dumps(list_html)};"
        "var p=document.getElementById('Berry-live-pill');"
        f"if(p){{p.classList.toggle('has-live',{str(live_count > 0).lower()});"
        f"var s=p.querySelector('span');if(s)s.textContent={json.dumps(str(live_count))};}}"
        "if(window.__berryUpdateScrollbar)window.__berryUpdateScrollbar();"
        "})();"
    )


def refresh_devices_async():
    global _scan_in_flight
    if _scan_in_flight or not getattr(mw, "taskman", None):
        return
    _scan_in_flight = True

    def on_done(future):
        global _scan_in_flight, _last_signature
        _scan_in_flight = False
        try:
            devices = future.result()
        except Exception as exc:
            print(f"Onigiri [Berry]: background scan failed: {exc}")
            return
        signature = _signature(devices)
        if signature == _last_signature:
            return
        _last_signature = signature
        remember_devices(devices)
        _push_list_to_webview(devices)

    mw.taskman.run_in_background(lambda: get_devices(max_age=0), on_done)


def stop_polling():
    global _poll_timer
    if _poll_timer is not None:
        try:
            _poll_timer.stop()
            _poll_timer.deleteLater()
        except Exception:
            pass
        _poll_timer = None
    _ICONS_CACHE.clear()


def _on_poll_timer():
    from ..core import config as onigiri_config

    grid = (onigiri_config.get_config_readonly().get("onigiriWidgetLayout", {}) or {}).get("grid", {})
    if "berry" not in grid:
        stop_polling()
        return
    if getattr(mw, "state", "") != "deckBrowser" or mw.isMinimized() or not mw.isActiveWindow():
        return
    refresh_devices_async()


def _start_polling():
    global _poll_timer
    if _poll_timer is None and mw is not None:
        _poll_timer = QTimer(mw)
        _poll_timer.timeout.connect(_on_poll_timer)
        _poll_timer.start(LIVE_REFRESH_SECONDS * 1000)


def render_widget_html(row_span: int = 2, col_span: int = 1, conf: dict | None = None) -> str:
    global _last_signature
    cfg = get_config(conf)
    cached = cached_devices()
    devices = prepare_devices(cached or [], cfg)
    is_dark = resolve_is_dark(cfg.get("theme", "system"), cfg)
    css = generate_css(is_dark, cfg, for_grid=True)
    body = generate_html(devices, cfg, is_dark=is_dark, searching=cached is None)
    _last_signature = _signature(cached) if cached is not None else None
    if cached is None or (time.monotonic() - _CACHE["time"]) >= LIVE_REFRESH_SECONDS:
        refresh_devices_async()
    _start_polling()
    return f"<style>{css}</style>{body}"


def render_preview(config: dict, variant: str = "devices", theme: str = "light") -> dict:
    cfg = common.deep_merge(DEFAULT_CONFIG, config or {})
    dark = theme == "dark"
    devices = prepare_devices(PREVIEW_DEVICE_SETS.get(variant, PREVIEW_DEVICE_SETS["devices"]), cfg)
    return {
        "body": generate_html(devices, cfg, is_dark=dark),
        "css": generate_css(dark, cfg, for_grid=False),
        "dark": dark,
        "wallpaper": common.main_menu_wallpaper(dark),
    }
