"""Built-in Power widget (redesigned battery status card with animated charging)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, Optional, Tuple

from aqt import mw

from . import common

WIDGET_ID = "power"
ICONS_DIR = os.path.join(common.ASSETS_DIR, "power_icons")
_BATTERY_CACHE_TTL = 30.0
_BATTERY_REFRESHING = False

DEFAULT_CONFIG: Dict[str, Any] = {
    "layout": "layout1",
    "theme": "auto",
    "bg_opacity": 100,
    "layout1_light_fg": "#10B981",
    "layout1_dark_fg": "#34D399",
    "layout2_light_fg": "#8B5CF6",
    "layout2_dark_fg": "#A78BFA",
    "layout3_light_fg": "#22C55E",
    "layout3_dark_fg": "#4ADE80",
    "bg_light_color": "#ffffff",
    "bg_dark_color": "#202020",
}

_BATTERY_CACHE: Dict[str, Any] = {"time": 0.0, "info": None, "valid": False}
_MAC_PCT_RE = re.compile(r"(\d{1,3})%")
_MAC_TIME_RE = re.compile(r"(\d+):(\d{2})\s+remaining")


def _read_battery_windows() -> Optional[Tuple[int, bool, Optional[int]]]:
    import ctypes

    class _SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_ubyte),
            ("BatteryFlag", ctypes.c_ubyte),
            ("BatteryLifePercent", ctypes.c_ubyte),
            ("SystemStatusFlag", ctypes.c_ubyte),
            ("BatteryLifeTime", ctypes.c_ulong),
            ("BatteryFullLifeTime", ctypes.c_ulong),
        ]

    status = _SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return None
    # 128 = No system battery, 255 = Unknown status
    if status.BatteryFlag == 128 or status.BatteryLifePercent == 255:
        return None
    plugged = status.ACLineStatus == 1
    secs = None if status.BatteryLifeTime == 0xFFFFFFFF else int(status.BatteryLifeTime)
    return int(status.BatteryLifePercent), plugged, secs


def _read_battery_macos() -> Optional[Tuple[int, bool, Optional[int]]]:
    try:
        res = subprocess.run(
            ["/usr/bin/pmset", "-g", "batt"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
    except Exception:
        return None
    output = res.stdout or ""
    if not output:
        return None
    ac_power = "AC Power" in output
    for line in output.splitlines():
        if "InternalBattery" not in line and "Battery-" not in line:
            continue
        pct_match = _MAC_PCT_RE.search(line)
        if not pct_match:
            continue
        percent = int(pct_match.group(1))
        lower = line.lower()
        plugged = ac_power or "charging" in lower or "charged" in lower or "ac attached" in lower
        if "discharging" in lower:
            plugged = False
        secs: Optional[int] = None
        time_match = _MAC_TIME_RE.search(lower)
        if time_match:
            hrs, mins = int(time_match.group(1)), int(time_match.group(2))
            secs = hrs * 3600 + mins * 60
        return percent, plugged, secs
    return None


def _read_int_file(path: str) -> Optional[int]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return int(handle.read().strip())
    except Exception:
        return None


def _read_str_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read().strip()
    except Exception:
        return ""


def _read_battery_linux() -> Optional[Tuple[int, bool, Optional[int]]]:
    base = "/sys/class/power_supply"
    if not os.path.isdir(base):
        return None
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return None
    bat_dirs = [os.path.join(base, e) for e in entries if e.startswith("BAT")]
    if not bat_dirs:
        return None
    bat = bat_dirs[0]
    pct = _read_int_file(os.path.join(bat, "capacity"))
    energy_now = _read_int_file(os.path.join(bat, "energy_now")) or _read_int_file(os.path.join(bat, "charge_now"))
    energy_full = _read_int_file(os.path.join(bat, "energy_full")) or _read_int_file(os.path.join(bat, "charge_full"))
    power_now = _read_int_file(os.path.join(bat, "power_now")) or _read_int_file(os.path.join(bat, "current_now"))
    if pct is None and energy_now is not None and energy_full and energy_full > 0:
        pct = round(energy_now * 100.0 / energy_full)
    if pct is None:
        return None
    status = _read_str_file(os.path.join(bat, "status")).lower()
    plugged = status in ("charging", "full", "not charging")
    if status == "unknown":
        for e in entries:
            if e.startswith(("AC", "ADP", "ACAD")):
                online = _read_int_file(os.path.join(base, e, "online"))
                if online is not None:
                    plugged = online == 1
                    break
    secs: Optional[int] = None
    if power_now and power_now > 0 and energy_now is not None:
        if plugged and energy_full and energy_full > energy_now:
            secs = int((energy_full - energy_now) * 3600 / power_now)
        elif not plugged:
            secs = int(energy_now * 3600 / power_now)
    return pct, plugged, secs


def _read_raw_battery() -> Optional[Tuple[int, bool, Optional[int]]]:
    try:
        if sys.platform == "darwin":
            res = _read_battery_macos()
        elif sys.platform.startswith("win"):
            res = _read_battery_windows()
        elif sys.platform.startswith("linux"):
            res = _read_battery_linux()
        else:
            res = None
        if res is not None:
            return res
    except Exception:
        pass
    try:
        import psutil  # Optional fallback if installed in the host environment

        bat = psutil.sensors_battery()
        if bat is not None:
            secs = bat.secsleft if (bat.secsleft is not None and bat.secsleft >= 0) else None
            return int(bat.percent), bool(bat.power_plugged), secs
    except Exception:
        pass
    return None


def get_config(conf: dict | None = None) -> dict:
    return common.get_widget_config(WIDGET_ID, DEFAULT_CONFIG, conf)


def _load_icon(name: str) -> str:
    for candidate in (f"{name}.svg", f"{name.replace('_', '-')}.svg"):
        path = os.path.join(ICONS_DIR, candidate)
        if os.path.isfile(path):
            return common.load_text_asset(path)
    return ""


def _format_battery_info(raw: Optional[Tuple[int, bool, Optional[int]]]) -> Optional[dict]:
    if raw is None:
        return None
    percent_raw, power_plugged, secs_left = raw
    percent = max(0, min(100, int(percent_raw)))
    is_full = percent >= 100 and power_plugged
    if power_plugged:
        icon_name = "battery_bolt"
        status_text = "Full" if is_full else "Charging"
        if secs_left is not None and secs_left > 0 and not is_full:
            mins = max(1, int(secs_left // 60))
            hrs, rem = divmod(mins, 60)
            time_left_long = f"{hrs}h {rem:02d}m to full" if hrs else f"{rem} min to full"
        else:
            time_left_long = "Ready to go"
    else:
        icon_name = "battery_alert" if percent <= 20 else "battery"
        status_text = "Low Battery" if percent <= 20 else "On Battery"
        if secs_left is not None and secs_left > 0:
            hrs = secs_left / 3600
            time_left_long = f"~{hrs:.1f}h remaining"
        else:
            time_left_long = "On battery"

    return {
        "percent": percent,
        "charging": bool(power_plugged),
        "status_text": status_text,
        "time_left_long": time_left_long,
        "is_fully_charged": is_full,
        "icon_name": icon_name,
    }


def _refresh_battery_async() -> None:
    # Only the OS probe runs on a worker. Cache and webview access stay on Qt.
    global _BATTERY_REFRESHING
    if _BATTERY_REFRESHING or not getattr(mw, "taskman", None):
        return
    _BATTERY_REFRESHING = True

    def on_done(future):
        global _BATTERY_REFRESHING
        _BATTERY_REFRESHING = False
        try:
            info = _format_battery_info(future.result())
        except Exception as exc:
            print(f"Onigiri [Power]: battery read failed: {exc}")
            info = None
        previous = _BATTERY_CACHE["info"]
        valid = _BATTERY_CACHE["valid"]
        _BATTERY_CACHE.update(time=time.monotonic(), info=info, valid=True)
        if valid and previous == info:
            return
        if getattr(mw, "state", "") != "deckBrowser":
            return
        web = getattr(getattr(mw, "deckBrowser", None), "web", None)
        if web is None:
            return
        html = _battery_html(get_config(), info) if info else ""
        web.eval(
            "(() => {const tile=document.querySelector('[data-bento-widget=power]');"
            "if(!tile)return;"
            f"const html={json.dumps(html)};"
            "if(html)tile.innerHTML=html;else tile.remove();})();"
        )

    try:
        mw.taskman.run_in_background(_read_raw_battery, on_done, uses_collection=False)
    except Exception as exc:
        _BATTERY_REFRESHING = False
        print(f"Onigiri [Power]: could not schedule battery read: {exc}")


def get_battery_info(max_age: float = _BATTERY_CACHE_TTL) -> Optional[dict]:
    if not _BATTERY_CACHE["valid"] or time.monotonic() - _BATTERY_CACHE["time"] >= max_age:
        _refresh_battery_async()
    cached = _BATTERY_CACHE["info"]
    return dict(cached) if cached is not None else None


def _preview_battery_info(charging: bool = False) -> dict:
    if charging:
        return {
            "percent": 76,
            "charging": True,
            "status_text": "Charging",
            "time_left_long": "34 min to full",
            "is_fully_charged": False,
            "icon_name": "battery_bolt",
        }
    return {
        "percent": 76,
        "charging": False,
        "status_text": "On Battery",
        "time_left_long": "~5.2h remaining",
        "is_fully_charged": False,
        "icon_name": "battery",
    }


def _resolve_dark(config: dict, env_dark: bool) -> bool:
    setting = str(config.get("theme", "auto") or "auto").lower()
    if setting == "light":
        return False
    if setting == "dark":
        return True
    return env_dark


def generate_html(config: dict, battery_info: dict, is_dark: bool, for_grid: bool = True) -> str:
    icon_svg = _load_icon(battery_info["icon_name"])
    pct = battery_info["percent"]
    charging = bool(battery_info.get("charging"))
    opacity = max(0.0, min(100.0, float(config.get("bg_opacity", 100))))
    base_bg = config.get("bg_dark_color", "#202020") if is_dark else config.get("bg_light_color", "#ffffff")
    bg_rgba = common.hex_to_rgba_percent(base_bg, opacity)
    fg = "#f4f4f5" if is_dark else "#111827"
    subtle = "rgba(244,244,245,0.62)" if is_dark else "rgba(17,24,39,0.58)"
    track = "rgba(255,255,255,0.11)" if is_dark else "rgba(17,24,39,0.08)"
    pill_bg = "rgba(255,255,255,0.09)" if is_dark else "rgba(17,24,39,0.06)"
    glow_alpha = 0.28 if charging else 0.14
    radius_val = f"var(--onigiri-box-effect-radius, {common.onigiri_widget_radius()}px)"
    layout = config.get("layout", "layout1")

    shared = f"""
        @keyframes pw-shimmer {{
            0%   {{ transform: translateX(-110%); }}
            100% {{ transform: translateX(210%); }}
        }}
        @keyframes pw-bolt {{
            0%, 100% {{ transform: scale(1); opacity: 0.92; }}
            50%      {{ transform: scale(1.12); opacity: 1; }}
        }}
        @keyframes pw-seg-pulse {{
            0%, 100% {{ opacity: 0.52; }}
            50%      {{ opacity: 1; }}
        }}
        .b-widget-container {{
            position: relative;
            overflow: hidden;
            width: {'100%' if for_grid else '220px'};
            height: {'100%' if for_grid else '210px'};
            min-width: 0;
            min-height: 0;
            background: {bg_rgba};
            color: {fg};
            border-radius: {radius_val};
            padding: 14px 15px;
            margin: 0;
            font-family: var(--font-main, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif);
            box-sizing: border-box;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            user-select: none;
        }}
        .pw-glow {{
            position: absolute;
            inset: 0;
            pointer-events: none;
            z-index: 0;
        }}
        .pw-top, .pw-mid, .pw-bot {{ position: relative; z-index: 1; }}
        .pw-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }}
        .pw-pill {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 3px 8px;
            border-radius: 999px;
            background: {pill_bg};
            font-size: 10.5px;
            font-weight: 600;
            color: {subtle};
        }}
        .pw-pill svg {{ width: 13px; height: 13px; fill: currentColor; }}
        .pw-pill.is-charging svg {{ animation: pw-bolt 1.8s ease-in-out infinite; }}
        .pw-time {{
            font-size: 11px;
            font-weight: 500;
            color: {subtle};
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        @media (prefers-reduced-motion: reduce) {{
            .pw-pill.is-charging svg, .pw-shimmer, .pw-seg.is-active-charge .pw-seg-fill {{
                animation: none !important;
            }}
        }}
    """
    shared += common.widget_outline_css(".b-widget-container", is_dark)
    if for_grid:
        shared += common.cell_fill_css(".b-widget-container")

    pill_cls = "pw-pill is-charging" if charging else "pw-pill"

    if layout == "layout2":
        accent = config.get("layout2_dark_fg", "#A78BFA") if is_dark else config.get("layout2_light_fg", "#8B5CF6")
        segs = []
        for i in range(5):
            lo, hi = i * 20, (i + 1) * 20
            if pct >= hi:
                w = 100.0
                active_charge = False
            elif pct > lo:
                w = ((pct - lo) / 20.0) * 100.0
                active_charge = charging
            else:
                w = 0.0
                active_charge = False
            cls = "pw-seg is-active-charge" if active_charge else "pw-seg"
            fill = f'<i class="pw-seg-fill" style="width:{w:.1f}%;background:{accent};box-shadow:0 0 10px {common.hex_to_rgba(accent, 0.45)};"></i>' if w > 0 else ""
            segs.append(f'<div class="{cls}">{fill}</div>')
        return f"""
            <style>
                {shared}
                .pw-glow {{ background: radial-gradient(circle at 86% 10%, {common.hex_to_rgba(accent, glow_alpha)} 0%, {common.hex_to_rgba(accent, 0.0)} 68%); }}
                .pw-pill.is-charging {{ color: {accent}; background: {common.hex_to_rgba(accent, 0.16)}; }}
                .pw-l2-num {{
                    font-size: 40px;
                    font-weight: 700;
                    letter-spacing: -0.04em;
                    line-height: 1;
                    font-variant-numeric: tabular-nums;
                }}
                .pw-l2-num small {{ font-size: 20px; font-weight: 600; opacity: 0.65; margin-left: 1px; }}
                .pw-segs {{
                    display: grid;
                    grid-template-columns: repeat(5, minmax(0, 1fr));
                    gap: 6px;
                    height: 30px;
                    margin-top: 8px;
                }}
                .pw-seg {{
                    position: relative;
                    border-radius: 8px;
                    background: {track};
                    overflow: hidden;
                }}
                .pw-seg-fill {{
                    position: absolute;
                    inset: 0 auto 0 0;
                    border-radius: inherit;
                    transition: width 0.45s ease;
                }}
                .pw-seg.is-active-charge .pw-seg-fill {{
                    animation: pw-seg-pulse 1.5s ease-in-out infinite;
                }}
            </style>
            <div id="bw-l2" class="b-widget-container">
                <div class="pw-glow"></div>
                <div class="pw-top">
                    <span class="{pill_cls}">{icon_svg}<span>{battery_info["status_text"]}</span></span>
                </div>
                <div class="pw-mid">
                    <div class="pw-l2-num">{pct}<small>%</small></div>
                    <div class="pw-segs">{''.join(segs)}</div>
                </div>
                <div class="pw-bot"><span class="pw-time">{battery_info["time_left_long"]}</span></div>
            </div>
        """

    if layout == "layout3":
        accent = config.get("layout3_dark_fg", "#4ADE80") if is_dark else config.get("layout3_light_fg", "#22C55E")
        radius_svg = 40
        circ = 2 * 3.14159265 * radius_svg
        offset = circ * (1 - pct / 100.0)
        return f"""
            <style>
                {shared}
                .pw-glow {{ background: radial-gradient(circle at 86% 10%, {common.hex_to_rgba(accent, glow_alpha)} 0%, {common.hex_to_rgba(accent, 0.0)} 68%); }}
                .pw-pill.is-charging {{ color: {accent}; background: {common.hex_to_rgba(accent, 0.16)}; }}
                #bw-l3 {{ align-items: center; text-align: center; }}
                .pw-top {{ width: 100%; justify-content: center; }}
                .pw-ring-wrap {{
                    position: relative;
                    width: min(116px, 68%);
                    aspect-ratio: 1;
                    display: grid;
                    place-items: center;
                }}
                .pw-ring-svg {{
                    width: 100%;
                    height: 100%;
                    transform: rotate(-90deg);
                    overflow: visible;
                }}
                .pw-ring-track {{ fill: none; stroke: {track}; stroke-width: 9; }}
                .pw-ring-arc {{
                    fill: none;
                    stroke: {accent};
                    stroke-width: 9;
                    stroke-linecap: round;
                    stroke-dasharray: {circ:.2f};
                    stroke-dashoffset: {offset:.2f};
                    filter: drop-shadow(0 0 8px {common.hex_to_rgba(accent, 0.5)});
                    transition: stroke-dashoffset 0.7s cubic-bezier(0.22, 1, 0.36, 1);
                }}
                .pw-ring-val {{
                    position: absolute;
                    display: flex;
                    align-items: baseline;
                    font-size: 26px;
                    font-weight: 700;
                    letter-spacing: -0.03em;
                    font-variant-numeric: tabular-nums;
                }}
                .pw-ring-val small {{ font-size: 13px; opacity: 0.65; margin-left: 1px; }}
                .pw-bot {{ width: 100%; text-align: center; }}
            </style>
            <div id="bw-l3" class="b-widget-container">
                <div class="pw-glow"></div>
                <div class="pw-top">
                    <span class="{pill_cls}">{icon_svg}<span>{battery_info["status_text"]}</span></span>
                </div>
                <div class="pw-mid pw-ring-wrap">
                    <svg class="pw-ring-svg" viewBox="0 0 100 100" aria-hidden="true">
                        <circle class="pw-ring-track" cx="50" cy="50" r="{radius_svg}" />
                        <circle class="pw-ring-arc" cx="50" cy="50" r="{radius_svg}" />
                    </svg>
                    <span class="pw-ring-val">{pct}<small>%</small></span>
                </div>
                <div class="pw-bot"><span class="pw-time">{battery_info["time_left_long"]}</span></div>
            </div>
        """

    accent = config.get("layout1_dark_fg", "#34D399") if is_dark else config.get("layout1_light_fg", "#10B981")
    shimmer = '<i class="pw-shimmer"></i>' if charging else ""
    return f"""
        <style>
            {shared}
            .pw-glow {{ background: radial-gradient(circle at 86% 10%, {common.hex_to_rgba(accent, glow_alpha)} 0%, {common.hex_to_rgba(accent, 0.0)} 68%); }}
            .pw-pill.is-charging {{ color: {accent}; background: {common.hex_to_rgba(accent, 0.16)}; }}
            .pw-l1-num {{
                font-size: 42px;
                font-weight: 700;
                letter-spacing: -0.04em;
                line-height: 0.98;
                font-variant-numeric: tabular-nums;
            }}
            .pw-l1-num small {{ font-size: 20px; font-weight: 600; opacity: 0.6; margin-left: 2px; }}
            .pw-l1-track {{
                position: relative;
                width: 100%;
                height: 36px;
                border-radius: 12px;
                background: {track};
                overflow: hidden;
            }}
            .pw-l1-fill {{
                position: relative;
                height: 100%;
                width: {pct}%;
                border-radius: inherit;
                background: linear-gradient(90deg, {common.hex_to_rgba(accent, 0.78)}, {accent});
                box-shadow: 0 0 18px {common.hex_to_rgba(accent, 0.45)};
                overflow: hidden;
                transition: width 0.55s cubic-bezier(0.22, 1, 0.36, 1);
            }}
            .pw-shimmer {{
                position: absolute;
                inset: 0;
                width: 50%;
                background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,0.38), rgba(255,255,255,0));
                animation: pw-shimmer 2.1s ease-in-out infinite;
            }}
            .pw-l1-scale {{
                display: flex;
                justify-content: space-between;
                margin-top: 5px;
                font-size: 10px;
                font-weight: 600;
                color: {subtle};
                font-variant-numeric: tabular-nums;
            }}
        </style>
        <div id="bw-l1" class="b-widget-container">
            <div class="pw-glow"></div>
            <div class="pw-top">
                <span class="{pill_cls}">{icon_svg}<span>{battery_info["status_text"]}</span></span>
                <span class="pw-time">{battery_info["time_left_long"]}</span>
            </div>
            <div class="pw-mid">
                <div class="pw-l1-num">{pct}<small>%</small></div>
            </div>
            <div class="pw-bot">
                <div class="pw-l1-track"><div class="pw-l1-fill">{shimmer}</div></div>
                <div class="pw-l1-scale"><span>0</span><span>50</span><span>100</span></div>
            </div>
        </div>
    """


def _battery_html(cfg: dict, info: dict) -> str:
    is_dark = _resolve_dark(cfg, common.is_dark_mode())
    return generate_html(cfg, info, is_dark, for_grid=True)


def render_widget_html(row_span: int = 2, col_span: int = 1, conf: dict | None = None) -> str:
    info = get_battery_info()
    if info is not None:
        return _battery_html(get_config(conf), info)
    # Keep a mount point for a cold read. Devices without a battery keep no tile.
    return '<span hidden aria-busy="true"></span>' if _BATTERY_REFRESHING else ""


def render_preview(config: dict, variant: str = "battery", theme: str = "light") -> dict:
    cfg = common.deep_merge(DEFAULT_CONFIG, config or {})
    env_dark = theme == "dark"
    widget_dark = _resolve_dark(cfg, env_dark)
    info = _preview_battery_info(charging=(variant == "charging"))
    return {
        "body": generate_html(cfg, info, widget_dark, for_grid=False),
        "css": "",
        "dark": env_dark,
        "wallpaper": common.main_menu_wallpaper(env_dark),
    }
