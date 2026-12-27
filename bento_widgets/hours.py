"""Built-in Hours widget (redesigned Classic / Flip Clock / Analog clock)."""

from __future__ import annotations

import os
from typing import Any, Dict, List

from aqt.qt import QColor

from . import common

WIDGET_ID = "hours"

DEFAULT_CONFIG: Dict[str, Any] = {
    "style": "Classic",
    "font": "System",
    "clock_color": "#FFFFFF",
    "second_hand_color": "#ff4d4d",
    "use_bg_color": True,
    "bg_color": "#1E2024",
    "use_bg_gradient": False,
    "bg_gradient_start": "#6a11cb",
    "bg_gradient_end": "#2575fc",
    "use_bg_image": False,
    "bg_image": "",
    "bg_gallery": [],
    "bg_opacity": 0.92,
    "time_format": "24-Hour",
    "gmt_offset_hours": 0,
}


def get_config(conf: dict | None = None) -> dict:
    return common.get_widget_config(WIDGET_ID, DEFAULT_CONFIG, conf)


def gallery_images() -> List[str]:
    os.makedirs(common.HOURS_GALLERY_DIR, exist_ok=True)
    try:
        return sorted(
            name for name in os.listdir(common.HOURS_GALLERY_DIR)
            if name.lower().endswith((".png", ".gif"))
        )
    except OSError:
        return []


def background_type(cfg: dict) -> str:
    if cfg.get("use_bg_image"):
        return "Image"
    if cfg.get("use_bg_gradient"):
        return "Gradient"
    return "Solid"


def _font_setup(font: str, *, for_grid: bool = True) -> tuple[str, str]:
    if not font or font == "System":
        return "", 'var(--font-main, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif)'
    return common.font_face_css(font, inline_data_uri=not for_grid), f"'{font}', -apple-system, BlinkMacSystemFont, \"Segoe UI\", Roboto, Helvetica, Arial, sans-serif"


def generate_css(config: dict, for_grid: bool = True, is_dark: bool | None = None) -> str:
    opacity = max(0.0, min(1.0, float(config.get("bg_opacity", 0.85))))
    font = config.get("font", "System")
    clock_color = config.get("clock_color", "#FFFFFF")
    second_color = config.get("second_hand_color", "#ff4d4d")
    radius = common.onigiri_widget_radius()
    radius_val = f"var(--onigiri-box-effect-radius, {radius}px)"
    font_face, font_family = _font_setup(font, for_grid=for_grid)

    bg_color = config.get("bg_color", "#1E2024")
    background_style = ""
    pseudo_style = ""
    if config.get("use_bg_image") and config.get("bg_image"):
        filename = os.path.basename(str(config["bg_image"]))
        if for_grid:
            img_uri = common.gallery_image_url(filename)
        else:
            img_path = os.path.join(common.HOURS_GALLERY_DIR, filename)
            img_uri = common.load_file_data_uri(img_path)
        if img_uri:
            pseudo_style = f"""
                #watch-container::before {{
                    content: '';
                    position: absolute;
                    inset: 0;
                    background: url('{img_uri}') center/cover no-repeat;
                    opacity: {opacity};
                    border-radius: {radius_val};
                    z-index: 0;
                }}
                #watch-container::after {{
                    content: '';
                    position: absolute;
                    inset: 0;
                    background: linear-gradient(to bottom, rgba(0,0,0,0.08), rgba(0,0,0,0.22));
                    border-radius: {radius_val};
                    pointer-events: none;
                    z-index: 0;
                }}
            """
            background_style = "background-color: transparent;"
        else:
            background_style = f"background-color: {common.hex_to_rgba(bg_color, opacity)};"
    elif config.get("use_bg_gradient"):
        start = config.get("bg_gradient_start", "#6a11cb")
        end = config.get("bg_gradient_end", "#2575fc")
        background_style = (
            f"background: linear-gradient(135deg, {common.hex_to_rgba(start, opacity)}, "
            f"{common.hex_to_rgba(end, opacity)});"
        )
    else:
        background_style = f"background-color: {common.hex_to_rgba(bg_color, opacity)};"

    style = config.get("style", "Classic")
    try:
        card_q = QColor(bg_color)
        flip_top = card_q.lighter(116).name()
        flip_bot = card_q.darker(118).name()
    except Exception:
        flip_top, flip_bot = "#2b2e35", "#1c1e23"

    style_css = ""
    if style == "Flip Clock":
        style_css = f"""
            @keyframes hr-flip-pulse {{
                0%   {{ transform: rotateX(0deg); opacity: 1; }}
                45%  {{ transform: rotateX(-85deg); opacity: 0.45; }}
                55%  {{ transform: rotateX(85deg); opacity: 0.45; }}
                100% {{ transform: rotateX(0deg); opacity: 1; }}
            }}
            .hr-flip-wrap {{
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 8px;
                perspective: 420px;
            }}
            .flip-unit {{
                position: relative;
                width: clamp(62px, 34%, 82px);
                aspect-ratio: 0.88;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: clamp(34px, 5vw, 48px);
                font-weight: 700;
                letter-spacing: -0.03em;
                font-variant-numeric: tabular-nums;
                border-radius: 12px;
                color: {clock_color};
                background: linear-gradient(180deg, {flip_top} 0%, {flip_top} 49.5%, {flip_bot} 50.5%, {flip_bot} 100%);
                border: 1px solid rgba(255,255,255,0.12);
                box-shadow: 0 8px 18px rgba(0,0,0,0.28), inset 0 1px 0 rgba(255,255,255,0.16);
                overflow: hidden;
            }}
            .flip-unit::after {{
                content: '';
                position: absolute;
                left: 0; right: 0; top: 50%;
                height: 1.5px;
                background: rgba(0,0,0,0.42);
                box-shadow: 0 1px 0 rgba(255,255,255,0.08);
            }}
            .flip-unit.flipping {{
                animation: hr-flip-pulse 0.56s ease-in-out;
            }}
            .hr-flip-sep {{
                display: flex;
                flex-direction: column;
                gap: 7px;
                opacity: 0.55;
            }}
            .hr-flip-sep i {{
                width: 4px;
                height: 4px;
                border-radius: 50%;
                background: {clock_color};
                animation: hr-colon 2s ease-in-out infinite;
            }}
        """
    elif style == "Analog":
        style_css = f"""
            .hr-analog-wrap {{
                position: relative;
                width: min(148px, 76%);
                aspect-ratio: 1;
                display: flex;
                align-items: center;
                justify-content: center;
            }}
            .hr-dial {{
                width: 100%;
                height: 100%;
                overflow: visible;
                filter: drop-shadow(0 6px 14px rgba(0,0,0,0.18));
            }}
            .hr-dial-ring {{
                fill: rgba(255,255,255,0.04);
                stroke: {clock_color};
                stroke-opacity: 0.22;
                stroke-width: 1.5;
            }}
            .hr-tick-minor {{
                stroke: {clock_color};
                stroke-opacity: 0.28;
                stroke-width: 1.2;
                stroke-linecap: round;
            }}
            .hr-tick-major {{
                stroke: {clock_color};
                stroke-opacity: 0.88;
                stroke-width: 2.2;
                stroke-linecap: round;
            }}
            .hr-num {{
                fill: {clock_color};
                font-size: 9.5px;
                font-weight: 600;
                text-anchor: middle;
                dominant-baseline: central;
                opacity: 0;
                transition: opacity 0.22s ease;
            }}
            #watch-container:hover .hr-num {{
                opacity: 0.78;
            }}
            .hr-hand-hour {{
                stroke: {clock_color};
                stroke-width: 4;
                stroke-linecap: round;
            }}
            .hr-hand-min {{
                stroke: {clock_color};
                stroke-width: 2.6;
                stroke-linecap: round;
            }}
            .hr-hand-sec {{
                stroke: {second_color};
                stroke-width: 1.6;
                stroke-linecap: round;
            }}
            .hr-cap-outer {{ fill: {second_color}; }}
            .hr-cap-inner {{ fill: {clock_color}; }}
        """
    else:
        style_css = f"""
            .hr-classic {{
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                gap: 0;
                line-height: 0.92;
                font-variant-numeric: tabular-nums;
            }}
            #watch-hours, #watch-minutes {{
                font-size: clamp(46px, 8vw, 66px);
                font-weight: 700;
                letter-spacing: -0.04em;
            }}
            #watch-minutes {{
                opacity: 0.78;
            }}
            .hr-minutes-row {{
                display: flex;
                flex-direction: column;
                align-items: center;
                gap: 6px;
            }}
            .hr-sec-pill {{
                display: none;
                font-size: 11px;
                font-weight: 700;
                line-height: 1.2;
                padding: 2px 6px;
                border-radius: 999px;
                background: {common.hex_to_rgba(clock_color, 0.14)};
                color: {clock_color};
                opacity: 0.72;
                font-variant-numeric: tabular-nums;
                letter-spacing: 0.02em;
            }}
            #watch-container[data-show-sec="1"] .hr-sec-pill {{
                display: inline-flex;
            }}
        """

    outline_dark = common.is_dark_mode() if is_dark is None else bool(is_dark)
    css = f"""
        {font_face}
        @keyframes hr-colon {{
            0%, 100% {{ opacity: 0.28; }}
            50%      {{ opacity: 0.95; }}
        }}
        {pseudo_style}
        #watch-container {{
            position: relative;
            width: {'100%' if for_grid else '220px'};
            height: {'100%' if for_grid else '210px'};
            min-width: 0;
            min-height: 0;
            margin: 0;
            overflow: hidden;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            padding: 12px 14px;
            border-radius: {radius_val};
            color: {clock_color};
            font-family: {font_family};
            box-sizing: border-box;
            user-select: none;
            cursor: pointer;
            {background_style}
        }}
        .hr-top, .hr-stage, .hr-foot {{
            position: relative;
            z-index: 1;
        }}
        .hr-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 10px;
            font-weight: 600;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            opacity: 0.65;
            min-height: 14px;
        }}
        .hr-tz-badge {{
            padding: 1px 6px;
            border-radius: 999px;
            background: rgba(255,255,255,0.14);
            font-variant-numeric: tabular-nums;
        }}
        .hr-stage {{
            flex: 1 1 auto;
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 0;
        }}
        .hr-foot {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 11px;
            font-weight: 600;
            opacity: 0.72;
            min-height: 14px;
        }}
        #watch-ampm {{
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 0.06em;
            padding: 2px 6px;
            border-radius: 999px;
            background: rgba(255,255,255,0.14);
        }}
        #watch-ampm:empty {{ display: none; }}
        {style_css}
        @media (prefers-reduced-motion: reduce) {{
            #watch-container, .flip-unit, .hr-flip-sep i {{ animation: none !important; }}
        }}
    """
    css += common.widget_outline_css("#watch-container", outline_dark)
    if for_grid:
        css += common.cell_fill_css("#watch-container")
    return css


def _tz_label(offset_hours) -> str:
    try:
        off = float(offset_hours or 0)
    except (TypeError, ValueError):
        return ""
    if abs(off) < 0.01:
        return ""
    sign = "+" if off > 0 else ""
    if off.is_integer():
        return f"GMT{sign}{int(off)}"
    return f"GMT{sign}{off:.1f}"


def generate_html(config: dict) -> str:
    try:
        gmt_offset_hours = float(config.get("gmt_offset_hours", 0) or 0)
    except (TypeError, ValueError):
        gmt_offset_hours = 0.0
    gmt_offset_minutes = int(gmt_offset_hours * 60)
    use_12_hour = "true" if config.get("time_format", "24-Hour") == "12-Hour" else "false"
    tz_label = _tz_label(gmt_offset_hours)
    tz_html = f'<span class="hr-tz-badge">{tz_label}</span>' if tz_label else ""
    style = config.get("style", "Classic")

    if style == "Flip Clock":
        stage = """
            <div class="hr-flip-wrap">
                <div id="flip-hours" class="flip-unit">--</div>
                <span class="hr-flip-sep" aria-hidden="true"><i></i><i></i></span>
                <div id="flip-minutes" class="flip-unit">--</div>
            </div>
        """
    elif style == "Analog":
        ticks = []
        nums = []
        for i in range(60):
            angle = i * 6
            is_major = i % 5 == 0
            r1 = 41 if is_major else 43.5
            cls = "hr-tick-major" if is_major else "hr-tick-minor"
            ticks.append(
                f'<line class="{cls}" x1="50" y1="{50 - r1:.1f}" x2="50" y2="3.5" '
                f'transform="rotate({angle} 50 50)" />'
            )
        import math

        for n in range(1, 13):
            rad = math.radians(n * 30 - 90)
            x = 50 + 34 * math.cos(rad)
            y = 50 + 34 * math.sin(rad)
            nums.append(f'<text class="hr-num" x="{x:.1f}" y="{y:.1f}">{n}</text>')
        stage = f"""
            <div class="hr-analog-wrap">
                <svg class="hr-dial" viewBox="0 0 100 100" aria-hidden="true">
                    <circle class="hr-dial-ring" cx="50" cy="50" r="48" />
                    {''.join(ticks)}
                    {''.join(nums)}
                    <line id="hour-hand" class="hr-hand-hour" x1="50" y1="50" x2="50" y2="27" />
                    <line id="minute-hand" class="hr-hand-min" x1="50" y1="50" x2="50" y2="16" />
                    <line id="second-hand" class="hr-hand-sec" x1="50" y1="56" x2="50" y2="12" />
                    <circle class="hr-cap-outer" cx="50" cy="50" r="3.4" />
                    <circle class="hr-cap-inner" cx="50" cy="50" r="1.4" />
                </svg>
            </div>
        """
    else:
        stage = """
            <div class="hr-classic">
                <div id="watch-hours">--</div>
                <div class="hr-minutes-row">
                    <div id="watch-minutes">--</div>
                    <span id="watch-seconds" class="hr-sec-pill">--</span>
                </div>
            </div>
        """

    return f"""
        <div class="hr-top">
            <span id="hr-weekday">---</span>
            {tz_html}
        </div>
        <div class="hr-stage">{stage}</div>
        <div class="hr-foot">
            <span id="hr-date">-- ---</span>
            <span id="watch-ampm"></span>
        </div>
        <script>
            (function() {{
                const gmtOffsetMinutes = {gmt_offset_minutes};
                const use12Hour = {use_12_hour};
                const styleMode = {style!r};
                if (window.__onigiriHoursCleanup) window.__onigiriHoursCleanup();
                const root = document.getElementById('watch-container');
                if (!root) return;
                function toggleSeconds() {{
                    root.dataset.showSec = root.dataset.showSec === '1' ? '0' : '1';
                    tick();
                }}
                root.addEventListener('click', toggleSeconds);
                const weekEl = document.getElementById('hr-weekday');
                const dateEl = document.getElementById('hr-date');
                const ampmEl = document.getElementById('watch-ampm');
                const hHand = document.getElementById('hour-hand');
                const mHand = document.getElementById('minute-hand');
                const sHand = document.getElementById('second-hand');
                const fh = document.getElementById('flip-hours');
                const fm = document.getElementById('flip-minutes');
                const wh = document.getElementById('watch-hours');
                const wm = document.getElementById('watch-minutes');
                const ws = document.getElementById('watch-seconds');
                const days = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
                const mons = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
                let prevH = null, prevM = null, prevWeek = null, prevDate = null, prevAmpm = null;
                let timer = 0, hourFlip = 0, minuteFlip = 0;
                function finishFlip() {{ this.classList.remove('flipping'); }}

                function pad(n) {{ return n < 10 ? '0' + n : '' + n; }}
                function cleanup() {{
                    if (timer) {{ clearInterval(timer); timer = 0; }}
                    window.removeEventListener('pagehide', cleanup);
                    document.removeEventListener('visibilitychange', onVis);
                    root.removeEventListener('click', toggleSeconds);
                    if (hourFlip) clearTimeout(hourFlip);
                    if (minuteFlip) clearTimeout(minuteFlip);
                    for (const node of [fh, fm]) {{
                        if (!node) continue;
                        node.removeEventListener('animationend', finishFlip);
                        node.classList.remove('flipping');
                    }}
                    if (window.__onigiriHoursCleanup === cleanup) delete window.__onigiriHoursCleanup;
                }}
                function tick() {{
                    if (!root.isConnected) {{ cleanup(); return; }}
                    if (document.hidden) return;
                    const now = new Date();
                    const utc = now.getTime() + now.getTimezoneOffset() * 60000;
                    const t = new Date(utc + gmtOffsetMinutes * 60000);
                    const h = t.getHours(), m = t.getMinutes(), s = t.getSeconds();
                    const wk = days[t.getDay()];
                    if (weekEl && wk !== prevWeek) {{ weekEl.textContent = wk; prevWeek = wk; }}
                    const dt = pad(t.getDate()) + ' ' + mons[t.getMonth()];
                    if (dateEl && dt !== prevDate) {{ dateEl.textContent = dt; prevDate = dt; }}
                    const ampm = use12Hour ? (h >= 12 ? 'PM' : 'AM') : '';
                    if (ampmEl && ampm !== prevAmpm) {{ ampmEl.textContent = ampm; prevAmpm = ampm; }}
                    let dh = h;
                    if (use12Hour) {{ dh = h % 12; dh = dh ? dh : 12; }}
                    const hh = pad(dh), mm = pad(m), ss = pad(s);

                    if (styleMode === 'Analog') {{
                        const sr = s / 60;
                        const mr = (sr + m) / 60;
                        const hr = (mr + (h % 12)) / 12;
                        if (hHand) hHand.setAttribute('transform', 'rotate(' + (hr * 360) + ' 50 50)');
                        if (mHand) mHand.setAttribute('transform', 'rotate(' + (mr * 360) + ' 50 50)');
                        if (sHand) sHand.setAttribute('transform', 'rotate(' + (sr * 360) + ' 50 50)');
                    }} else if (styleMode === 'Flip Clock') {{
                        if (fh && fm) {{
                            if (prevH === null) {{ fh.textContent = hh; fm.textContent = mm; }}
                            else {{
                                if (hh !== prevH) {{
                                    fh.classList.add('flipping');
                                    hourFlip = setTimeout(() => {{ hourFlip = 0; if (fh.isConnected) fh.textContent = hh; }}, 260);
                                    fh.addEventListener('animationend', finishFlip, {{ once: true }});
                                }}
                                if (mm !== prevM) {{
                                    fm.classList.add('flipping');
                                    minuteFlip = setTimeout(() => {{ minuteFlip = 0; if (fm.isConnected) fm.textContent = mm; }}, 260);
                                    fm.addEventListener('animationend', finishFlip, {{ once: true }});
                                }}
                            }}
                        }}
                    }} else {{
                        if (wh && hh !== prevH) wh.textContent = hh;
                        if (wm && mm !== prevM) wm.textContent = mm;
                        if (ws && root.dataset.showSec === '1') ws.textContent = ss;
                    }}
                    prevH = hh; prevM = mm;
                }}
                function onVis() {{
                    if (document.hidden) {{
                        if (timer) {{ clearInterval(timer); timer = 0; }}
                    }} else if (!timer && root.isConnected) {{
                        tick();
                        timer = setInterval(tick, 1000);
                    }}
                }}
                window.__onigiriHoursCleanup = cleanup;
                document.addEventListener('visibilitychange', onVis);
                window.addEventListener('pagehide', cleanup, {{ once: true }});
                tick();
                if (!document.hidden) timer = setInterval(tick, 1000);
            }})();
        </script>
    """


def render_widget_html(row_span: int = 2, col_span: int = 1, conf: dict | None = None) -> str:
    cfg = get_config(conf)
    css = generate_css(cfg, for_grid=True)
    body = generate_html(cfg)
    return f'<div id="watch-container" title="Click to toggle seconds"><style>{css}</style>{body}</div>'


def render_preview(config: dict, variant: str = "", theme: str = "light") -> dict:
    cfg = common.deep_merge(DEFAULT_CONFIG, config or {})
    dark = theme == "dark"
    return {
        "body": f'<div id="watch-container">{generate_html(cfg)}</div>',
        "css": generate_css(cfg, for_grid=False, is_dark=dark),
        "dark": dark,
        "wallpaper": common.main_menu_wallpaper(dark),
    }
