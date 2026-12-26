"""Built-in Global weather widget (Open-Meteo API, async, animated & interactive)."""

from __future__ import annotations

import colorsys
import html as html_lib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

import requests
from aqt import mw

from . import common

WIDGET_ID = "global"
ICONS_DIR = os.path.join(common.ASSETS_DIR, "global_icons")
CACHE_TTL_SECONDS = 30 * 60

DEFAULT_CONFIG: Dict[str, Any] = {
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
}

WMO_MAP = {
    0: ("Clear sky", "sun.svg", "moon.svg"),
    1: ("Mainly clear", "sun-cloud.svg", "cloud.svg"),
    2: ("Partly cloudy", "cloud-sun-mix.svg", "cloud.svg"),
    3: ("Overcast", "cloud.svg", "cloud.svg"),
    45: ("Fog", "fog.svg", "fog.svg"),
    48: ("Rime fog", "fog.svg", "fog.svg"),
    51: ("Light drizzle", "sun-rain.svg", "rain.svg"),
    53: ("Drizzle", "sun-rain.svg", "rain.svg"),
    55: ("Dense drizzle", "rain.svg", "rain.svg"),
    56: ("Freezing drizzle", "snow-light.svg", "snow-light.svg"),
    57: ("Freezing drizzle", "snow-light.svg", "snow-light.svg"),
    61: ("Light rain", "sun-rain.svg", "rain.svg"),
    63: ("Rain", "rain.svg", "rain.svg"),
    65: ("Heavy rain", "rain.svg", "rain.svg"),
    66: ("Freezing rain", "snow-light.svg", "snow-light.svg"),
    67: ("Freezing rain", "snow-light.svg", "snow-light.svg"),
    71: ("Light snow", "snow-light.svg", "snow-light.svg"),
    73: ("Snow", "snow.svg", "snow.svg"),
    75: ("Heavy snow", "snow.svg", "snow.svg"),
    77: ("Snow grains", "snow.svg", "snow.svg"),
    80: ("Rain showers", "rain.svg", "rain.svg"),
    81: ("Showers", "rain.svg", "rain.svg"),
    82: ("Heavy showers", "rain.svg", "rain.svg"),
    85: ("Snow showers", "snow-light.svg", "snow-light.svg"),
    86: ("Heavy snow", "snow.svg", "snow.svg"),
    95: ("Thunderstorm", "thunderstorm.svg", "thunderstorm.svg"),
    96: ("Thunderstorm", "thunderstorm.svg", "thunderstorm.svg"),
    99: ("Severe storm", "thunderstorm.svg", "thunderstorm.svg"),
}

_PREVIEW_VARIANTS = {
    "sunny": {
        "current_code": 0,
        "is_day": 1,
        "code_cycle": [0, 1, 2, 0, 1, 2],
        "daily_codes": [0, 1, 2, 1],
        "daily_max": [26, 24, 22, 27],
        "daily_min": [16, 15, 14, 17],
        "temperature_2m": 23.0,
        "apparent_temperature": 23.5,
        "relative_humidity_2m": 52,
        "hourly_temp_base": 22,
        "city": "Tokyo",
    },
    "rain": {
        "current_code": 63,
        "is_day": 1,
        "code_cycle": [63, 61, 80, 63, 55, 3],
        "daily_codes": [63, 61, 3, 1],
        "daily_max": [19, 18, 21, 23],
        "daily_min": [14, 13, 14, 15],
        "temperature_2m": 16.0,
        "apparent_temperature": 15.0,
        "relative_humidity_2m": 86,
        "hourly_temp_base": 15,
        "city": "London",
    },
    "snow": {
        "current_code": 73,
        "is_day": 1,
        "code_cycle": [73, 71, 73, 85, 71, 3],
        "daily_codes": [73, 71, 3, 1],
        "daily_max": [1, 0, 2, 4],
        "daily_min": [-5, -6, -4, -2],
        "temperature_2m": -2.0,
        "apparent_temperature": -5.0,
        "relative_humidity_2m": 78,
        "hourly_temp_base": -2,
        "city": "Sapporo",
    },
    "night": {
        "current_code": 0,
        "is_day": 0,
        "code_cycle": [0, 1, 0, 1, 2, 0],
        "daily_codes": [0, 1, 2, 0],
        "daily_max": [22, 23, 20, 24],
        "daily_min": [13, 14, 12, 14],
        "temperature_2m": 15.0,
        "apparent_temperature": 15.0,
        "relative_humidity_2m": 64,
        "hourly_temp_base": 14,
        "city": "Kyoto",
    },
}

# Forecasts include the detected city and coordinates. Keep them out of
# portable settings and resolve the location afresh on each Anki start.
_weather_cache: dict | None = None
_cache_key: tuple | None = None
_last_fetch = float("-inf")
_fetch_in_flight: tuple | None = None


def get_config(conf: dict | None = None) -> dict:
    cfg = common.get_widget_config(WIDGET_ID, DEFAULT_CONFIG, conf)
    cfg.pop("view_mode", None)
    if cfg.get("units") not in ("metric", "imperial"):
        cfg["units"] = "metric"
    return cfg


def _load_svg(filename: str) -> str:
    return common.load_text_asset(os.path.join(ICONS_DIR, filename))


def _location(value) -> tuple | None:
    if not isinstance(value, dict) or not isinstance(value.get("name"), str):
        return None
    try:
        name = value["name"].strip()
        lat, lon = float(value["latitude"]), float(value["longitude"])
    except (KeyError, ValueError, TypeError, OverflowError):
        return None
    if 0 < len(name) <= 160 and -90 <= lat <= 90 and -180 <= lon <= 180:
        return name, lat, lon
    return None


def _forecast(city: str, params: dict, units: str) -> dict:
    params.update(
        current="temperature_2m,relative_humidity_2m,is_day,weather_code,apparent_temperature",
        hourly="temperature_2m,weather_code",
        daily="weather_code,temperature_2m_max,temperature_2m_min",
    )
    params.setdefault("temperature_unit", "fahrenheit" if units == "imperial" else "celsius")
    response = requests.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=10)
    response.raise_for_status()
    forecast = response.json()
    if not isinstance(forecast, dict) or not all(
        isinstance(forecast.get(k), dict) and forecast[k] for k in ("current", "daily", "hourly")
    ):
        raise ValueError("Incomplete forecast")
    # Air quality is optional. A failure here should not hide a valid forecast.
    try:
        response = requests.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={"latitude": params["latitude"], "longitude": params["longitude"], "hourly": "us_aqi"},
            timeout=5,
        )
        response.raise_for_status()
        aqi = response.json()
    except (requests.RequestException, ValueError):
        aqi = {}
    return {"city": city, "forecast": forecast, "aqi": aqi}


def _fetch_weather(units: str, custom_url: str, location: tuple | None) -> dict:
    if custom_url:
        try:
            params = {k: v[0] for k, v in parse_qs(urlparse(custom_url).query).items()}
            if params.get("latitude") and params.get("longitude"):
                return _forecast("Custom", params, units)
        except (requests.RequestException, ValueError):
            # Keep the existing automatic fallback for unavailable custom URLs.
            pass
    if not location:
        try:
            response = requests.get("http://ip-api.com/json/?fields=status,message,lat,lon,city", timeout=5)
            response.raise_for_status()
            loc = response.json()
            if isinstance(loc, dict) and loc.get("status") == "success":
                location = _location({"name": loc.get("city"), "latitude": loc.get("lat"), "longitude": loc.get("lon")})
        except (requests.RequestException, ValueError):
            pass
        if not location:
            return {"error": "Unable to detect location"}
    city, lat, lon = location
    return _forecast(city, {"latitude": lat, "longitude": lon, "timezone": "auto"}, units)


def _weather_key(cfg: dict) -> tuple:
    profile = getattr(getattr(mw, "pm", None), "name", None)
    url = str(cfg.get("custom_api_url") or "").strip() if cfg.get("use_custom_url") else ""
    return profile, cfg["units"], url, None if url else _location(cfg.get("manual_location"))


def _search_cities(query: str) -> list:
    response = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": query, "count": 8}, timeout=8,
    )
    response.raise_for_status()
    cities = []
    for result in response.json().get("results") or []:
        location = _location(result)
        if location:
            name, lat, lon = location
            region = ", ".join(filter(None, [result.get("admin1"), result.get("country")]))
            cities.append({"name": name, "latitude": lat, "longitude": lon, "region": region})
    return cities


def _deck_web():
    if getattr(mw, "state", "") == "deckBrowser":
        return getattr(getattr(mw, "deckBrowser", None), "web", None)


def handle_js_command(cmd: str) -> bool:
    action, _, payload = cmd.removeprefix("bento_global:").partition(":")
    if not getattr(mw, "taskman", None) or not getattr(mw, "col", None):
        return False
    if action == "search":
        token, _, query = payload.partition(":")
        query = query.strip()
        if not token.isdigit() or len(token) > 20 or not 2 <= len(query) <= 100:
            return False
        key = _weather_key(get_config())

        def on_results(future):
            web = _deck_web()
            if web is None:
                return
            try:
                results = future.result() if key == _weather_key(get_config()) else None
            except Exception:
                results = None
            web.eval(f"window.__globalCities?.({json.dumps(token)}, {json.dumps(results)});")

        mw.taskman.run_in_background(lambda: _search_cities(query), on_results)
        return True
    if action in ("set", "auto"):
        manual = None
        if action == "set":
            try:
                location = _location(json.loads(payload))
            except ValueError:
                return False
            if not location:
                return False
            name, lat, lon = location
            manual = {"name": name, "latitude": lat, "longitude": lon}
        conf = common.onigiri_config.get_config()
        cfg = get_config(conf)
        cfg.update(manual_location=manual, use_custom_url=False)
        conf["bento_global"] = cfg
        if not common.onigiri_config.write_config(conf):
            return False
    elif action != "retry":
        return False
    _push_to_webview(None, get_config())
    refresh_weather_async(force=True)
    return True


def invalidate_cache(clear_data: bool = False) -> None:
    global _last_fetch, _weather_cache
    _last_fetch = float("-inf")
    if clear_data:
        _weather_cache = None


def refresh_weather_async(force: bool = False) -> None:
    global _fetch_in_flight
    if not getattr(mw, "taskman", None):
        return
    key = _weather_key(get_config())
    if _fetch_in_flight == key:
        return
    if not force and key == _cache_key and _weather_cache:
        ttl = 60 if _weather_cache.get("error") else CACHE_TTL_SECONDS
        if time.monotonic() - _last_fetch < ttl:
            return

    _, units, custom_url, location = key
    _fetch_in_flight = key

    def worker():
        try:
            return _fetch_weather(units, custom_url, location)
        except (requests.RequestException, ValueError, TypeError, KeyError):
            return {"error": "Unable to load forecast"}

    def on_done(future):
        global _fetch_in_flight, _cache_key, _weather_cache, _last_fetch
        if _fetch_in_flight is not key:
            return
        _fetch_in_flight = None
        try:
            data = future.result()
        except Exception as exc:
            print(f"Onigiri [Global]: background fetch error: {exc}")
            data = {"error": "Unable to load forecast"}
        latest = get_config()
        if _weather_key(latest) != key:
            return
        if data.get("error") and key == _cache_key and _weather_cache:
            data = {**_weather_cache, **data}
        _cache_key = key
        _weather_cache = data
        _last_fetch = time.monotonic()
        _push_to_webview(data, latest)

    mw.taskman.run_in_background(worker, on_done)


def _render_weather(data: Optional[dict], cfg: dict, is_dark: bool) -> tuple[str, str]:
    active_grad = None
    try:
        body = generate_html(data, cfg)
        if data and not data.get("error"):
            cur = data["forecast"]["current"]
            active_grad = _gradient_key(int(cur.get("weather_code", 0) or 0), bool(cur.get("is_day", 1)))
    except (KeyError, IndexError, ValueError, TypeError, OverflowError):
        # A partial forecast must not leave the widget stuck on its loading card.
        body = generate_html({"error": "Unable to load forecast"}, cfg)
    return generate_css(is_dark, cfg, for_grid=True, active_grad=active_grad), body


def _push_to_webview(weather_data: Optional[dict], cfg: dict) -> None:
    web = _deck_web()
    if web is None:
        return
    css_text, html_body = _render_weather(weather_data, cfg, common.is_dark_mode())
    web.eval(
        "(function(){var c=document.getElementById('global-container');"
        "if(c){var st=c.querySelector('style');if(st)st.textContent="
        f"{json.dumps(css_text)};}}"
        "var w=document.getElementById('global-weather-wrapper');"
        f"if(w){{w.innerHTML={json.dumps(html_body)};if(window.__initGlobalWidget)window.__initGlobalWidget();}}}})();"
    )


def _weather_kind(code: int, is_day: bool) -> str:
    if code >= 95:
        return "stormy"
    if code in (56, 57, 66, 67) or 71 <= code <= 77 or 85 <= code <= 86:
        return "snowy"
    if 51 <= code <= 67 or 80 <= code <= 82:
        return "rainy"
    if code in (0, 1):
        return "sunny" if is_day else "night"
    return "cloudy"


def _gradient_key(code: int, is_day: bool) -> str:
    kind = _weather_kind(code, is_day)
    if kind == "sunny":
        hour = datetime.now().hour
        if 5 <= hour < 12:
            return "sunny-morning"
        if 12 <= hour < 18:
            return "sunny-afternoon"
        return "evening"
    if kind == "night":
        return "sunny-night"
    return kind


def _weather_icon_html(code: int, is_day: bool, extra_class: str = "") -> str:
    _, day_icon, night_icon = WMO_MAP.get(code, ("Unknown", "unknown.svg", "unknown.svg"))
    filename = day_icon if is_day else night_icon
    cls = f"gw-icon {extra_class}".strip()
    return f'<span class="{cls}">{_load_svg(filename)}</span>'


def _atmosphere_html(kind: str) -> str:
    if kind in ("rainy", "stormy"):
        drops = (
            (8, 0.0, 1.05, 18), (20, 0.35, 1.2, 15), (32, 0.7, 0.95, 21),
            (46, 0.15, 1.15, 16), (58, 0.55, 1.0, 19), (71, 0.25, 1.25, 15),
            (83, 0.8, 1.08, 20), (92, 0.45, 1.12, 17), (14, 0.9, 1.3, 13),
            (39, 0.4, 1.22, 14), (65, 0.05, 1.0, 22), (77, 0.65, 1.15, 16),
        )
        items = "".join(
            f'<i class="gw-drop" style="left:{left}%;animation-delay:-{delay}s;animation-duration:{dur}s;height:{h}px;"></i>'
            for left, delay, dur, h in drops
        )
        flash = '<div class="gw-flash"></div>' if kind == "stormy" else ""
        return f'<div class="gw-fx gw-fx-rain" aria-hidden="true">{items}{flash}</div>'
    if kind == "snowy":
        flakes = (
            (10, 0.0, 4.4, 4), (24, 1.2, 5.2, 3), (38, 0.6, 4.8, 5),
            (52, 2.0, 5.6, 3), (66, 0.9, 4.5, 4), (79, 1.8, 5.0, 5),
            (90, 0.3, 4.7, 3), (18, 2.5, 5.4, 3), (60, 3.1, 4.9, 4),
        )
        items = "".join(
            f'<i class="gw-flake" style="left:{left}%;animation-delay:-{delay}s;animation-duration:{dur}s;width:{sz}px;height:{sz}px;"></i>'
            for left, delay, dur, sz in flakes
        )
        return f'<div class="gw-fx gw-fx-snow" aria-hidden="true">{items}</div>'
    if kind == "sunny":
        return '<div class="gw-fx gw-fx-sun" aria-hidden="true"><i class="gw-sun-glow"></i></div>'
    if kind == "night":
        stars = (
            (14, 18, 0.2, 2), (28, 30, 1.4, 3), (48, 14, 0.8, 2),
            (68, 26, 2.1, 2), (82, 16, 0.5, 3), (76, 42, 1.8, 2),
            (22, 48, 2.6, 2), (56, 36, 1.1, 2),
        )
        items = "".join(
            f'<i class="gw-star" style="left:{x}%;top:{y}%;animation-delay:{d}s;width:{sz}px;height:{sz}px;"></i>'
            for x, y, d, sz in stars
        )
        return f'<div class="gw-fx gw-fx-night" aria-hidden="true">{items}</div>'
    return '<div class="gw-fx gw-fx-cloud" aria-hidden="true"><i class="gw-mist gw-mist-a"></i><i class="gw-mist gw-mist-b"></i></div>'


def _gradient_ink_colors(stops):
    def to_rgb01(hx: str):
        hx = (hx or "#FFFFFF").lstrip("#")
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        if len(hx) < 6:
            return (1.0, 1.0, 1.0)
        return tuple(int(hx[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def rel_lum(rgb):
        def lin(c):
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

        return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])

    def contrast(l1: float, l2: float) -> float:
        hi, lo = max(l1, l2), min(l1, l2)
        return (hi + 0.05) / (lo + 0.05)

    rgbs = [to_rgb01(c) for c in stops] or [(1.0, 1.0, 1.0)]
    r = sum(c[0] for c in rgbs) / len(rgbs)
    g = sum(c[1] for c in rgbs) / len(rgbs)
    b = sum(c[2] for c in rgbs) / len(rgbs)
    h, _l, s = colorsys.rgb_to_hls(r, g, b)

    # Candidate foregrounds tinted subtly to match the sky palette (neutral when background is achromatic)
    dark_s = 0.0 if s < 0.05 else min(0.85, s * 0.75 + 0.18)
    light_s = 0.0 if s < 0.05 else min(0.42, s * 0.35 + 0.10)
    dark_rgb = colorsys.hls_to_rgb(h, 0.14, dark_s)
    light_rgb = colorsys.hls_to_rgb(h, 0.96, light_s)
    stop_lums = [rel_lum(c) for c in rgbs]
    dark_min = min(contrast(rel_lum(dark_rgb), sl) for sl in stop_lums)
    light_min = min(contrast(rel_lum(light_rgb), sl) for sl in stop_lums)

    if dark_min >= light_min:
        tr, tg, tb = dark_rgb
        fg_rgb = (int(round(tr * 255)), int(round(tg * 255)), int(round(tb * 255)))
        muted = f"rgba({fg_rgb[0]}, {fg_rgb[1]}, {fg_rgb[2]}, 0.80)"
        avg_lum = sum(stop_lums) / len(stop_lums)
        if avg_lum > 0.78:
            pill_bg = "rgba(0, 0, 0, 0.07)"
            pill_hover = "rgba(0, 0, 0, 0.13)"
        else:
            pill_bg = "rgba(255, 255, 255, 0.26)"
            pill_hover = "rgba(255, 255, 255, 0.40)"
        bar_track = "rgba(0, 0, 0, 0.16)"
        active_fg = "#ffffff"
        range_start = f"rgba({fg_rgb[0]}, {fg_rgb[1]}, {fg_rgb[2]}, 0.24)"
    else:
        tr, tg, tb = light_rgb
        fg_rgb = (int(round(tr * 255)), int(round(tg * 255)), int(round(tb * 255)))
        muted = f"rgba({fg_rgb[0]}, {fg_rgb[1]}, {fg_rgb[2]}, 0.84)"
        pill_bg = "rgba(0, 0, 0, 0.20)"
        pill_hover = "rgba(0, 0, 0, 0.30)"
        bar_track = "rgba(255, 255, 255, 0.24)"
        active_fg = "#11161f"
        range_start = "rgba(255, 255, 255, 0.42)"

    fg_hex = f"#{fg_rgb[0]:02x}{fg_rgb[1]:02x}{fg_rgb[2]:02x}"
    return fg_hex, muted, pill_bg, pill_hover, bar_track, active_fg, range_start


def _aqi_label(weather_data: dict) -> Optional[str]:
    aqi_hourly = (weather_data.get("aqi") or {}).get("hourly")
    if not aqi_hourly:
        return None
    try:
        times = aqi_hourly.get("time") or []
        values = aqi_hourly.get("us_aqi") or []
        if not times or not values:
            return None
        # Hourly timestamps are ISO-8601 "YYYY-MM-DDTHH:00" sorted ascending;
        # matching the current hour prefix avoids parsing 120+ timestamps.
        now_prefix = datetime.now().strftime("%Y-%m-%dT%H")
        idx = -1
        for i, t in enumerate(times):
            if str(t).startswith(now_prefix):
                idx = i
                break
        if idx < 0:
            now_unix = int(time.time())
            best_diff = None
            for i, t in enumerate(times):
                diff = abs(datetime.fromisoformat(t).timestamp() - now_unix)
                if best_diff is None or diff < best_diff:
                    best_diff = diff
                    idx = i
        if idx < 0 or idx >= len(values):
            return None
        val = values[idx]
        if val is None:
            return None
        if val <= 50:
            return f"AQI {val} · Good"
        if val <= 100:
            return f"AQI {val} · Fair"
        return f"AQI {val}"
    except Exception:
        return None


def _range_percent(val: float, lo: float, hi: float) -> float:
    span = hi - lo
    if span <= 0.1:
        return 50.0
    return max(0.0, min(100.0, ((val - lo) / span) * 100.0))


def generate_css(is_dark: bool, config: dict, for_grid: bool = True, active_grad: Optional[str] = None) -> str:
    opacity = max(0.0, min(1.0, float(config.get("card_opacity", 1.0))))
    mode = "dark" if is_dark else "light"
    default_flat = "#2C2F33" if is_dark else "#FFFFFF"
    flat_hex = default_flat
    if not config.get("enable_gradients", True):
        flat_hex = (config.get("colors", {}) or {}).get(mode, {}).get("card_background", default_flat) or default_flat
    card_bg_solid = common.hex_to_rgba(flat_hex, opacity)
    text_color, text_muted, pill_bg, pill_hover, bar_track, active_fg, range_start = _gradient_ink_colors([flat_hex])

    gradient_stops = {
        "light": {
            "sunny-morning":   ["#fde6cc", "#fff1b8", "#c8ecff"],
            "sunny-afternoon": ["#a9d2ff", "#78b4ff", "#c2e4ff"],
            "evening":         ["#ff9b7d", "#ffc288", "#ffe0a3"],
            "rainy":           ["#8ba0b4", "#b4c3d1", "#7e95ab"],
            "cloudy":          ["#c5d5e6", "#dce2ea", "#b8cadc"],
            "snowy":           ["#dfe9f5", "#f3f7fc", "#c9daed"],
            "stormy":          ["#43546b", "#2a3548", "#50647d"],
            "sunny-night":     ["#27345a", "#3f4d82", "#1e2947"],
        },
        "dark": {
            "sunny-morning":   ["#523d3c", "#7c5c4b", "#3f485e"],
            "sunny-afternoon": ["#1d3d6f", "#2b5c9f", "#183059"],
            "evening":         ["#703752", "#9e5947", "#483358"],
            "rainy":           ["#2a3a47", "#3d5160", "#22303b"],
            "cloudy":          ["#323f4b", "#485866", "#2c3842"],
            "snowy":           ["#384858", "#53677c", "#2d3b49"],
            "stormy":          ["#1c2231", "#2f354d", "#141824"],
            "sunny-night":     ["#10192b", "#1e2d4f", "#0c1322"],
        },
    }

    gradient_rules = ""
    mode_stops = gradient_stops[mode]
    if config.get("enable_gradients", True):
        grad_items = (
            [(active_grad, mode_stops[active_grad])]
            if (active_grad and active_grad in mode_stops)
            else mode_stops.items()
        )
        for name, stops in grad_items:
            stops_rgba = [common.hex_to_rgba(c, opacity) for c in stops]
            grad_css = f"linear-gradient(135deg, {', '.join(stops_rgba)})"
            on_text, on_muted, on_pill, on_pill_hover, on_track, on_active_fg, on_range_start = _gradient_ink_colors(stops)
            gradient_rules += f"""
                #global-container .global-card.gw-grad-{name} {{
                    background: {grad_css} !important;
                    --gw-fg: {on_text};
                    --gw-muted: {on_muted};
                    --gw-pill: {on_pill};
                    --gw-pill-hover: {on_pill_hover};
                    --gw-track: {on_track};
                    --gw-active-fg: {on_active_fg};
                    --gw-range-start: {on_range_start};
                }}
            """

    radius = common.onigiri_widget_radius()
    radius_val = f"var(--onigiri-box-effect-radius, {radius}px)"
    css = f"""
        @keyframes gw-float {{
            0%, 100% {{ transform: translateY(0px); }}
            50%      {{ transform: translateY(-3px); }}
        }}
        @keyframes gw-rain-fall {{
            0%   {{ transform: translate3d(0, -28px, 0) rotate(14deg); opacity: 0; }}
            18%  {{ opacity: 0.72; }}
            85%  {{ opacity: 0.55; }}
            100% {{ transform: translate3d(-24px, 230px, 0) rotate(14deg); opacity: 0; }}
        }}
        @keyframes gw-snow-fall {{
            0%   {{ transform: translate3d(0, -14px, 0); opacity: 0; }}
            20%  {{ opacity: 0.85; }}
            50%  {{ transform: translate3d(8px, 110px, 0); }}
            100% {{ transform: translate3d(-6px, 230px, 0); opacity: 0; }}
        }}
        @keyframes gw-sun-pulse {{
            0%, 100% {{ transform: scale(1); opacity: 0.52; }}
            50%      {{ transform: scale(1.16); opacity: 0.76; }}
        }}
        @keyframes gw-twinkle {{
            0%, 100% {{ opacity: 0.25; transform: scale(0.85); }}
            50%      {{ opacity: 0.95; transform: scale(1.2); }}
        }}
        @keyframes gw-mist-drift {{
            0%, 100% {{ transform: translateX(-8%); }}
            50%      {{ transform: translateX(8%); }}
        }}
        @keyframes gw-flash {{
            0%, 92%, 100% {{ opacity: 0; }}
            93% {{ opacity: 0.26; }}
            94% {{ opacity: 0.04; }}
            95% {{ opacity: 0.18; }}
        }}
        @keyframes gw-panel-in {{
            from {{ opacity: 0; transform: translateY(4px); }}
            to   {{ opacity: 1; transform: translateY(0); }}
        }}

        #global-container {{
            {'container: global-weather / size;' if for_grid else ''}
            width: 100%;
            height: 100%;
            min-width: 0;
            min-height: 0;
            display: flex;
            box-sizing: border-box;
        }}
        #global-container #global-weather-wrapper {{
            width: {'100%' if for_grid else '220px'};
            height: {'100%' if for_grid else '210px'};
            min-width: 0;
            min-height: 0;
            display: flex;
            box-sizing: border-box;
            font-family: var(--font-main, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif);
        }}
        #global-container .global-card {{
            --gw-fg: {text_color};
            --gw-muted: {text_muted};
            --gw-pill: {pill_bg};
            --gw-pill-hover: {pill_hover};
            --gw-track: {bar_track};
            --gw-active-fg: {active_fg};
            --gw-range-start: {range_start};
            position: relative;
            overflow: hidden;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            width: 100%;
            height: 100%;
            min-width: 0;
            min-height: 0;
            padding: 14px 15px;
            border-radius: {radius_val};
            background: {card_bg_solid};
            color: var(--gw-fg);
            box-sizing: border-box;
            user-select: none;
            transition: transform 0.22s ease, filter 0.22s ease;
        }}
        #global-container .global-card:hover .gw-icon-hero {{
            transform: scale(1.08);
        }}
        #global-container .global-loading {{
            align-items: center;
            justify-content: center;
            font-size: 13px;
            color: var(--gw-muted);
        }}

        #global-container [hidden] {{ display: none !important; }}
        #global-container .gw-picker,
        #global-container .gw-error {{
            font: 500 12px/1.3 var(--font-main, -apple-system, sans-serif);
            text-align: center;
            padding: 10px;
            gap: 7px;
            overflow: auto;
            overscroll-behavior: contain;
        }}
        #global-container .gw-error {{
            justify-content: safe center;
            align-items: center;
        }}
        #global-container .gw-error > svg {{ width: 26px; height: 26px; flex: none; }}
        #global-container .gw-error strong {{ font-size: 13px; text-wrap: balance; }}
        #global-container .gw-error small {{ color: var(--gw-muted); }}
        #global-container :is(.gw-error, .gw-picker) button,
        #global-container .gw-picker input,
        #global-container button.gw-loc {{
            appearance: none;
            font-family: inherit !important;
            border: 0 !important;
            box-shadow: none !important;
            margin: 0 !important;
            background: transparent !important;
            color: var(--gw-fg) !important;
            padding: 0 !important;
            cursor: pointer;
            min-width: 0;
            box-sizing: border-box;
        }}
        #global-container button.gw-loc {{ color: var(--gw-muted) !important; }}
        #global-container button.gw-loc span {{ overflow: hidden; text-overflow: ellipsis; }}
        #global-container button.gw-loc:hover {{ color: var(--gw-fg) !important; }}
        #global-container :is(.gw-error, .gw-picker) button {{
            font-size: 12px !important;
            font-weight: 600;
            line-height: 1.25;
            padding: 6px 9px !important;
            border-radius: 14px !important;
            background: var(--gw-pill) !important;
        }}
        #global-container :is(.gw-error, .gw-picker) button:hover {{
            background: var(--gw-pill-hover) !important;
        }}
        #global-container .gw-error button {{ width: min(100%, 158px); }}
        #global-container .gw-error button[data-gw-action="retry"],
        #global-container .gw-picker .gw-search button {{
            background: var(--gw-fg) !important;
            color: var(--gw-active-fg) !important;
        }}
        #global-container .gw-error button[data-gw-action="retry"]:hover,
        #global-container .gw-search button:hover {{ opacity: .86; }}
        #global-container :is(button, input):focus-visible {{
            outline: 2px solid var(--gw-fg) !important;
            outline-offset: 1px;
        }}
        #global-container .gw-search, #global-container .gw-options {{
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            gap: 4px;
        }}
        #global-container .gw-search {{
            flex-wrap: nowrap;
            background: var(--gw-pill);
            padding: 3px;
            border-radius: 18px;
        }}
        #global-container .gw-search button {{
            display: grid;
            place-items: center;
            padding: 0 !important;
            width: 26px;
            height: 26px;
            flex: none;
        }}
        #global-container .gw-picker input {{
            font-size: 12px !important;
            flex: 1;
            padding: 0 6px !important;
            border-radius: 12px;
            cursor: text;
            user-select: text;
        }}
        #global-container .gw-picker input::placeholder {{ color: var(--gw-muted); }}
        #global-container .gw-results {{
            flex: 1 0 40px;
            overflow: auto;
            overscroll-behavior: contain;
            color: var(--gw-muted);
            scrollbar-width: thin;
            overflow-wrap: anywhere;
        }}
        #global-container .gw-results button {{
            display: block;
            width: 100%;
            border-radius: 9px !important;
            text-align: left;
            white-space: normal;
            margin-bottom: 3px !important;
        }}
        #global-container .gw-results small {{
            display: block;
            color: var(--gw-muted);
            font-size: 11px;
            font-weight: 400;
        }}
        @container global-weather (max-height: 155px) {{
            #global-container .gw-error, #global-container .gw-picker {{
                gap: 4px;
                padding: 6px;
            }}
            #global-container .gw-error > svg {{ display: none; }}
            #global-container .gw-error strong {{ font-size: 12px; }}
            #global-container :is(.gw-error, .gw-picker) button {{
                font-size: 11px !important;
                padding: 4px 7px !important;
            }}
            #global-container .gw-results {{ flex-basis: 32px; font-size: 11px; }}
            #global-container .gw-results small {{ font-size: 10px; }}
        }}

        /* Subtle atmospheric layer */
        .gw-fx {{
            position: absolute;
            inset: 0;
            overflow: hidden;
            pointer-events: none;
            z-index: 0;
        }}
        .gw-drop {{
            position: absolute;
            top: 0;
            width: 1.5px;
            border-radius: 999px;
            background: linear-gradient(to bottom, rgba(255,255,255,0), rgba(255,255,255,0.72));
            animation: gw-rain-fall linear infinite;
            will-change: transform, opacity;
        }}
        .gw-flake {{
            position: absolute;
            top: 0;
            border-radius: 50%;
            background: rgba(255,255,255,0.88);
            box-shadow: 0 0 6px rgba(255,255,255,0.45);
            animation: gw-snow-fall ease-in-out infinite;
            will-change: transform, opacity;
        }}
        .gw-sun-glow {{
            position: absolute;
            top: -36px;
            right: -36px;
            width: 120px;
            height: 120px;
            border-radius: 50%;
            background: radial-gradient(circle, rgba(255, 240, 175, 0.72) 0%, rgba(255, 224, 130, 0) 70%);
            animation: gw-sun-pulse 5.5s ease-in-out infinite;
            will-change: transform, opacity;
        }}
        .gw-star {{
            position: absolute;
            border-radius: 50%;
            background: #ffffff;
            box-shadow: 0 0 6px rgba(255,255,255,0.7);
            animation: gw-twinkle 3.2s ease-in-out infinite;
        }}
        .gw-mist {{
            position: absolute;
            width: 140%;
            height: 55%;
            left: -20%;
            border-radius: 50%;
            background: radial-gradient(ellipse at center, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0) 72%);
            animation: gw-mist-drift 12s ease-in-out infinite;
        }}
        .gw-mist-a {{ top: -18%; }}
        .gw-mist-b {{ bottom: -22%; animation-delay: -5s; animation-direction: reverse; opacity: 0.75; }}
        .gw-flash {{
            position: absolute;
            inset: 0;
            background: rgba(255, 255, 255, 0.9);
            opacity: 0;
            animation: gw-flash 7s linear infinite;
        }}

        /* Foreground content */
        .gw-top, .gw-panels, .gw-bottom {{
            position: relative;
            z-index: 1;
        }}
        .gw-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            min-width: 0;
        }}
        .gw-loc {{
            display: inline-flex;
            align-items: center;
            gap: 4px;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: var(--gw-muted);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            min-width: 0;
        }}
        .gw-loc-dot {{
            width: 6px;
            height: 6px;
            border-radius: 50%;
            background: var(--gw-fg);
            opacity: 0.75;
            flex: 0 0 auto;
        }}
        #global-container .gw-tabs {{
            display: inline-flex;
            align-items: center;
            gap: 2px;
            padding: 2px;
            border-radius: 999px;
            background: var(--gw-pill);
            backdrop-filter: blur(8px);
            -webkit-backdrop-filter: blur(8px);
            flex: 0 0 auto;
            box-sizing: border-box;
        }}
        #global-container button.gw-tab {{
            appearance: none;
            -webkit-appearance: none;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            height: 18px !important;
            min-height: 18px !important;
            max-height: 18px !important;
            margin: 0 !important;
            padding: 0 7px !important;
            border: 0 !important;
            border-radius: 999px !important;
            outline: none !important;
            box-shadow: none !important;
            background: transparent !important;
            color: var(--gw-muted) !important;
            font-family: inherit !important;
            font-size: 10px !important;
            font-weight: 600 !important;
            line-height: 1 !important;
            box-sizing: border-box !important;
            cursor: pointer;
            transition: background-color 0.16s ease, color 0.16s ease;
        }}
        #global-container button.gw-tab:hover,
        #global-container button.gw-tab:focus-visible,
        #global-container button.gw-tab:active {{
            border: 0 !important;
            box-shadow: none !important;
            outline: none !important;
            transform: none !important;
            background: var(--gw-pill-hover) !important;
            color: var(--gw-fg) !important;
        }}
        #global-container button.gw-tab.is-active,
        #global-container button.gw-tab.is-active:hover,
        #global-container button.gw-tab.is-active:focus-visible,
        #global-container button.gw-tab.is-active:active {{
            background: var(--gw-fg) !important;
            color: var(--gw-active-fg) !important;
        }}

        .gw-panels {{
            flex: 1 1 auto;
            display: flex;
            align-items: center;
            min-height: 0;
            margin: 4px 0;
        }}
        .gw-panel {{
            display: none;
            width: 100%;
            animation: gw-panel-in 0.22s ease;
        }}
        .gw-panel.is-active {{
            display: flex;
            flex-direction: column;
            justify-content: center;
        }}

        /* Panel 1: Now */
        .gw-now-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
        }}
        .gw-temp {{
            font-size: 46px;
            font-weight: 600;
            letter-spacing: -0.04em;
            line-height: 0.96;
        }}
        .gw-feels {{
            margin-top: 4px;
            font-size: 11.5px;
            font-weight: 500;
            color: var(--gw-muted);
        }}
        .gw-icon {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            color: var(--gw-fg);
        }}
        .gw-icon svg {{
            display: block;
            width: 100%;
            height: 100%;
            fill: currentColor;
        }}
        .gw-icon-hero {{
            width: 48px;
            height: 48px;
            flex: 0 0 48px;
            animation: gw-float 4.6s ease-in-out infinite;
            transition: transform 0.25s ease;
            filter: drop-shadow(0 6px 12px rgba(0, 0, 0, 0.14));
        }}

        /* Range bar */
        .gw-range {{
            display: flex;
            align-items: center;
            gap: 7px;
            margin-top: 10px;
            font-size: 11px;
            font-weight: 600;
            color: var(--gw-muted);
        }}
        .gw-range-track {{
            position: relative;
            flex: 1 1 auto;
            height: 5px;
            border-radius: 999px;
            background: var(--gw-track);
        }}
        .gw-range-fill {{
            position: absolute;
            inset: 0;
            border-radius: inherit;
            background: linear-gradient(90deg, var(--gw-range-start), var(--gw-fg));
            opacity: 0.72;
        }}
        .gw-range-dot {{
            position: absolute;
            top: 50%;
            width: 9px;
            height: 9px;
            border-radius: 50%;
            background: var(--gw-fg);
            transform: translate(-50%, -50%);
            box-shadow: 0 0 0 2px var(--gw-pill);
        }}

        /* Panel 2: Hourly */
        .gw-hourly {{
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 4px;
            width: 100%;
        }}
        .gw-hour-col {{
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 4px;
            padding: 8px 2px;
            border-radius: 12px;
            background: var(--gw-pill);
            font-size: 11px;
        }}
        .gw-hour-time {{ font-size: 10px; color: var(--gw-muted); font-weight: 600; }}
        .gw-hour-icon {{ width: 20px; height: 20px; }}
        .gw-hour-temp {{ font-size: 12px; font-weight: 700; }}

        /* Panel 3: Daily */
        .gw-daily {{
            display: flex;
            flex-direction: column;
            gap: 5px;
            width: 100%;
        }}
        .gw-day-row {{
            display: grid;
            grid-template-columns: 34px 18px 26px minmax(20px, 1fr) 26px;
            align-items: center;
            gap: 5px;
            font-size: 11px;
        }}
        .gw-day-name {{ font-weight: 600; }}
        .gw-day-icon {{ width: 16px; height: 16px; }}
        .gw-day-min {{ color: var(--gw-muted); text-align: right; font-variant-numeric: tabular-nums; }}
        .gw-day-max {{ font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }}
        .gw-day-bar {{
            position: relative;
            height: 4px;
            border-radius: 999px;
            background: var(--gw-track);
            overflow: hidden;
        }}
        .gw-day-bar-fill {{
            position: absolute;
            top: 0; bottom: 0;
            border-radius: 999px;
            background: var(--gw-fg);
            opacity: 0.72;
        }}

        /* Bottom bar */
        .gw-bottom {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            padding: 6px 10px;
            border-radius: 12px;
            background: var(--gw-pill);
            backdrop-filter: blur(8px);
            -webkit-backdrop-filter: blur(8px);
            font-size: 11px;
            font-weight: 600;
        }}
        .gw-desc {{
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .gw-meta {{
            color: var(--gw-muted);
            white-space: nowrap;
            flex: 0 0 auto;
        }}

        #global-container.gw-paused .gw-drop,
        #global-container.gw-paused .gw-flake,
        #global-container.gw-paused .gw-sun-glow,
        #global-container.gw-paused .gw-star,
        #global-container.gw-paused .gw-mist,
        #global-container.gw-paused .gw-flash,
        #global-container.gw-paused .gw-icon-hero {{
            animation-play-state: paused !important;
        }}
        @media (prefers-reduced-motion: reduce) {{
            #global-container .global-card,
            .gw-drop, .gw-flake, .gw-sun-glow, .gw-star, .gw-mist, .gw-flash, .gw-icon-hero {{
                animation: none !important;
            }}
        }}
    """
    css += gradient_rules
    css += common.widget_outline_css("#global-container .global-card", is_dark)
    if for_grid:
        css += common.cell_fill_css("#global-container", "#global-container #global-weather-wrapper")
    return css


_LOCATION_PICKER = """
    <form class="global-card gw-picker" hidden>
        <div class="gw-search">
            <input type="text" placeholder="City or postal code" aria-label="City or postal code"
                   maxlength="100" autocomplete="off" spellcheck="false">
            <button type="submit" aria-label="Search" title="Search">
                <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                    <circle cx="8.5" cy="8.5" r="5.75"/><path d="m13 13 4 4" stroke-linecap="round"/>
                </svg>
            </button>
        </div>
        <div class="gw-results" role="status" aria-live="polite"></div>
        <div class="gw-options">
            <button type="button" data-gw-action="cancel">Back</button>
            <button type="button" data-gw-action="auto">Use automatic</button>
        </div>
    </form>
"""


# Bind delegated tab handlers even when the first render only shows the
# loading card. Scripts inserted later through innerHTML do not run.
_WIDGET_SCRIPT = """
        <script>
            (function(){
                function init() {
                    var root = document.getElementById('global-container');
                    if (!root || root.dataset.gwBound === '1') return;
                    root.dataset.gwBound = '1';
                    const picker = root.querySelector('.gw-picker');
                    const wrapper = root.querySelector('#global-weather-wrapper');
                    const input = picker?.querySelector('input');
                    const list = picker?.querySelector('.gw-results');
                    let searchId, opener;
                    function closePicker() {
                        searchId = null;
                        picker.hidden = true;
                        wrapper.hidden = false;
                        if (opener?.isConnected) opener.focus();
                    }
                    function command(action, value = '') {
                        pycmd('bento_global:' + action + ':' + value, function(ok) {
                            if (ok && action !== 'search') closePicker();
                            if (!ok && !picker.hidden) {
                                searchId = null;
                                list.textContent = 'Unable to update location. Try again.';
                            }
                        });
                    }
                    if (picker) {
                        picker.addEventListener('keydown', function(ev) {
                            ev.stopPropagation();
                            if (ev.key === 'Escape') closePicker();
                        });
                        input.addEventListener('input', function() {
                            searchId = null;
                            list.replaceChildren();
                        });
                        picker.addEventListener('submit', function(ev) {
                            ev.preventDefault();
                            const query = input.value.trim();
                            if (query.length < 2) {
                                list.textContent = 'Enter at least two characters.';
                                input.focus();
                                return;
                            }
                            if (searchId) return;
                            searchId = String(Date.now());
                            list.textContent = 'Searching…';
                            command('search', searchId + ':' + query);
                        });
                        window.__globalCities = function(id, cities) {
                            if (id !== searchId || !root.isConnected) return;
                            searchId = null;
                            list.replaceChildren();
                            if (!cities || !cities.length) {
                                list.textContent = cities ? 'No matches. Try another city.' : 'Search failed. Try again.';
                                return;
                            }
                            cities.forEach(function(city) {
                                const button = document.createElement('button');
                                button.type = 'button';
                                button.textContent = city.name;
                                const region = document.createElement('small');
                                region.textContent = city.region;
                                button.appendChild(region);
                                button.addEventListener('click', () => command('set', JSON.stringify(city)));
                                list.appendChild(button);
                            });
                            list.scrollTop = 0;
                        };
                    }
                    root.addEventListener('click', function(ev) {
                        const control = ev.target.closest('[data-gw-action]');
                        if (control && picker) {
                            ev.stopPropagation();
                            const action = control.dataset.gwAction;
                            if (action === 'pick') {
                                opener = control;
                                wrapper.hidden = true;
                                picker.hidden = false;
                                input.value = '';
                                list.textContent = 'Search for a city to see matching locations.';
                                input.focus();
                            } else if (action === 'cancel') {
                                closePicker();
                            } else {
                                command(action);
                            }
                            return;
                        }
                        var btn = ev.target && ev.target.closest ? ev.target.closest('[data-gw-tab]') : null;
                        if (!btn) return;
                        ev.stopPropagation();
                        var target = btn.getAttribute('data-gw-tab');
                        root.querySelectorAll('[data-gw-tab]').forEach(function(b) {
                            b.classList.toggle('is-active', b === btn);
                        });
                        root.querySelectorAll('[data-gw-panel]').forEach(function(p) {
                            p.classList.toggle('is-active', p.getAttribute('data-gw-panel') === target);
                        });
                    });
                    function syncVis() {
                        if (!root.isConnected) {
                            document.removeEventListener('visibilitychange', syncVis);
                            return;
                        }
                        root.classList.toggle('gw-paused', !!document.hidden);
                    }
                    syncVis();
                    document.addEventListener('visibilitychange', syncVis);
                    window.addEventListener('pagehide', function() {
                        document.removeEventListener('visibilitychange', syncVis);
                    }, { once: true });
                }
                window.__initGlobalWidget = init;
                init();
            })();
        </script>
"""


def generate_html(weather_data: Optional[dict], config: dict, *, preview: bool = False) -> str:
    if weather_data and weather_data.get("error"):
        previous = ""
        if weather_data.get("forecast"):
            city = html_lib.escape(weather_data["city"])
            temp = weather_data["forecast"]["current"].get("temperature_2m")
            if isinstance(temp, (float, int)):
                previous = f"<small>Last update · {city} {temp:.0f}°</small>"
        return f"""
            <div class="global-card gw-error">
                {_load_svg("unknown.svg") if not previous else previous}
                <strong role="alert">{html_lib.escape(weather_data["error"])}</strong>
                <button type="button" data-gw-action="retry">Try again</button>
                <button type="button" data-gw-action="pick">Set location</button>
            </div>
        """
    if not weather_data or "forecast" not in weather_data or "current" not in weather_data["forecast"]:
        return '<div class="global-card global-loading">Loading weather…</div>'

    forecast = weather_data["forecast"]
    current = forecast["current"]
    daily = forecast["daily"]
    hourly = forecast["hourly"]
    code = int(current.get("weather_code", 0) or 0)
    is_day = bool(current.get("is_day", 1))
    kind = _weather_kind(code, is_day)
    grad_cls = f"gw-grad-{_gradient_key(code, is_day)}" if config.get("enable_gradients", True) else ""
    desc = WMO_MAP.get(code, ("Unknown",))[0]
    city = html_lib.escape(str(weather_data.get("city") or "Weather"))

    location = f'<i class="gw-loc-dot"></i><span>{city}</span>'
    location = (
        f'<span class="gw-loc">{location}</span>' if preview else
        f'<button type="button" class="gw-loc" data-gw-action="pick" title="Change location">{location}</button>'
    )
    temp = float(current.get("temperature_2m", 0) or 0)
    feels = float(current.get("apparent_temperature", temp) or temp)
    humidity = current.get("relative_humidity_2m", 0)
    today_min = float((daily.get("temperature_2m_min") or [temp])[0])
    today_max = float((daily.get("temperature_2m_max") or [temp])[0])
    dot_pct = _range_percent(temp, today_min, today_max)

    aqi = _aqi_label(weather_data)
    meta_text = f"{humidity}%" + (f" · {aqi}" if aqi else "")

    # Hourly panel (next 4 hours)
    # The chosen city can be in a different time zone from the computer.
    offset = forecast.get("utc_offset_seconds")
    now_dt = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=offset)
              if isinstance(offset, (int, float)) else datetime.now())
    times = hourly.get("time") or []
    start_idx = next((i for i, t in enumerate(times) if datetime.fromisoformat(t) > now_dt), 0)
    hourly_items = []
    for i in range(start_idx, min(start_idx + 4, len(times))):
        h_dt = datetime.fromisoformat(times[i])
        h_code = int((hourly.get("weather_code") or [0])[i] or 0)
        h_temp = float((hourly.get("temperature_2m") or [0])[i] or 0)
        hourly_items.append(
            f'<div class="gw-hour-col">'
            f'<span class="gw-hour-time">{h_dt.strftime("%H")}h</span>'
            f'{_weather_icon_html(h_code, 7 <= h_dt.hour < 19, "gw-hour-icon")}'
            f'<span class="gw-hour-temp">{h_temp:.0f}°</span>'
            f"</div>"
        )

    # Daily panel (next 4 days with normalized range bars)
    d_times = (daily.get("time") or [])[:4]
    d_mins = [float(x) for x in (daily.get("temperature_2m_min") or [])[:4]]
    d_maxs = [float(x) for x in (daily.get("temperature_2m_max") or [])[:4]]
    wk_min = min(d_mins) if d_mins else 0.0
    wk_max = max(d_maxs) if d_maxs else 1.0
    wk_span = max(1.0, wk_max - wk_min)
    daily_items = []
    for i, day_iso in enumerate(d_times):
        label = "Today" if i == 0 else datetime.fromisoformat(day_iso).strftime("%a")
        d_code = int((daily.get("weather_code") or [0])[i] or 0)
        lo = d_mins[i] if i < len(d_mins) else 0.0
        hi = d_maxs[i] if i < len(d_maxs) else 0.0
        left_pct = ((lo - wk_min) / wk_span) * 100.0
        width_pct = max(10.0, ((hi - lo) / wk_span) * 100.0)
        daily_items.append(
            f'<div class="gw-day-row">'
            f'<span class="gw-day-name">{label}</span>'
            f'{_weather_icon_html(d_code, True, "gw-day-icon")}'
            f'<span class="gw-day-min">{lo:.0f}°</span>'
            f'<span class="gw-day-bar"><i class="gw-day-bar-fill" style="left:{left_pct:.1f}%;width:{width_pct:.1f}%;"></i></span>'
            f'<span class="gw-day-max">{hi:.0f}°</span>'
            f"</div>"
        )

    fx_html = _atmosphere_html(kind) if config.get("enable_gradients", True) else ""

    return f"""
        <div class="global-card {grad_cls}" data-gw-kind="{kind}">
            {fx_html}
            <div class="gw-top">
                {location}
                <div class="gw-tabs" role="tablist" aria-label="Forecast view">
                    <button type="button" class="gw-tab is-active" data-gw-tab="now">Now</button>
                    <button type="button" class="gw-tab" data-gw-tab="hourly">Hr</button>
                    <button type="button" class="gw-tab" data-gw-tab="daily">4d</button>
                </div>
            </div>
            <div class="gw-panels">
                <div class="gw-panel is-active" data-gw-panel="now">
                    <div class="gw-now-row">
                        <div>
                            <div class="gw-temp">{temp:.0f}°</div>
                            <div class="gw-feels">Feels {feels:.0f}°</div>
                        </div>
                        {_weather_icon_html(code, is_day, "gw-icon-hero")}
                    </div>
                    <div class="gw-range">
                        <span>{today_min:.0f}°</span>
                        <span class="gw-range-track">
                            <i class="gw-range-fill"></i>
                            <i class="gw-range-dot" style="left:{dot_pct:.1f}%;"></i>
                        </span>
                        <span>{today_max:.0f}°</span>
                    </div>
                </div>
                <div class="gw-panel" data-gw-panel="hourly">
                    <div class="gw-hourly">{''.join(hourly_items)}</div>
                </div>
                <div class="gw-panel" data-gw-panel="daily">
                    <div class="gw-daily">{''.join(daily_items)}</div>
                </div>
            </div>
            <div class="gw-bottom">
                <span class="gw-desc">{html_lib.escape(desc)}</span>
                <span class="gw-meta">{html_lib.escape(meta_text)}</span>
            </div>
        </div>
    """


def _build_preview_weather_data(variant: str = "sunny") -> dict:
    spec = _PREVIEW_VARIANTS.get(variant, _PREVIEW_VARIANTS["sunny"])
    now = datetime.now()
    hours = 12
    hourly_time = [(now + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%S") for i in range(1, hours + 1)]
    hourly_temp = [spec["hourly_temp_base"] + (i % 4) for i in range(hours)]
    hourly_code = [spec["code_cycle"][i % len(spec["code_cycle"])] for i in range(hours)]
    aqi_values = [34 + (i * 3) % 24 for i in range(hours)]
    daily_time = [(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(4)]
    return {
        "city": spec.get("city", "Tokyo"),
        "forecast": {
            "current": {
                "temperature_2m": spec["temperature_2m"],
                "relative_humidity_2m": spec["relative_humidity_2m"],
                "is_day": spec.get("is_day", 1),
                "weather_code": spec["current_code"],
                "apparent_temperature": spec["apparent_temperature"],
            },
            "hourly": {"time": hourly_time, "temperature_2m": hourly_temp, "weather_code": hourly_code},
            "daily": {
                "time": daily_time,
                "weather_code": spec["daily_codes"],
                "temperature_2m_max": spec["daily_max"],
                "temperature_2m_min": spec["daily_min"],
            },
        },
        "aqi": {"hourly": {"time": hourly_time, "us_aqi": aqi_values}},
    }


def render_widget_html(row_span: int = 2, col_span: int = 1, conf: dict | None = None) -> str:
    cfg = get_config(conf)
    is_dark = common.is_dark_mode()
    data = _weather_cache if _weather_key(cfg) == _cache_key else None
    refresh_weather_async(force=False)
    css, body = _render_weather(data, cfg, is_dark)
    cls = "night_mode" if is_dark else ""
    return f'<div id="global-container" class="{cls}"><style>{css}</style><div id="global-weather-wrapper">{body}</div>{_LOCATION_PICKER}{_WIDGET_SCRIPT}</div>'


def render_preview(config: dict, variant: str = "sunny", theme: str = "light") -> dict:
    cfg = common.deep_merge(DEFAULT_CONFIG, config or {})
    dark = theme == "dark"
    data = _build_preview_weather_data(variant)
    cur = data["forecast"]["current"]
    active_grad = _gradient_key(int(cur.get("weather_code", 0) or 0), bool(cur.get("is_day", 1)))
    css = generate_css(dark, cfg, for_grid=False, active_grad=active_grad)
    opacity = max(0.0, min(1.0, float(cfg.get("card_opacity", 1.0))))
    css += f"\n#global-container .global-card {{ opacity: {opacity:.4f} !important; }}"
    body = (
        f'<div id="global-container" class="{"night_mode" if dark else ""}">'
        f'<div id="global-weather-wrapper">{generate_html(data, cfg, preview=True)}</div>{_WIDGET_SCRIPT}</div>'
    )
    return {
        "body": body,
        "css": css,
        "dark": dark,
        "wallpaper": common.main_menu_wallpaper(dark),
    }
