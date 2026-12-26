"""Built-in Bento Widgets integrated directly into Onigiri.

Replaces the five standalone Bento add-ons (Berry, Global, Hours, Power, Sticky)
with native dashboard widgets and centralized settings inside Onigiri Settings.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
from typing import Dict, Optional

from . import berry, common, global_weather, hours, power, sticky
from .common import LEGACY_ADDON_IDS, LEGACY_ADDON_ID_SET, WIDGET_SPECS

BUILTIN_WIDGET_IDS = ("berry", "global", "hours", "power", "sticky")

MODULES = {
    "berry": berry,
    "global": global_weather,
    "hours": hours,
    "power": power,
    "sticky": sticky,
}

DEFAULT_CONFIGS: Dict[str, dict] = {
    WIDGET_SPECS[wid]["config_key"]: copy.deepcopy(mod.DEFAULT_CONFIG)
    for wid, mod in MODULES.items()
}

_LEGACY_HOOK_MARKERS = {
    "berry": ("73838120", "add_berry_widget"),
    "global": ("519723565", "add_weather_to_deck_browser"),
    "hours": ("691162538", "add_clock_to_deck_browser"),
    "power": ("643961895", "add_battery_widget"),
    "sticky": ("629799722", "add_sticky_to_deck_browser"),
}


def legacy_widget_id_for_hook(hook_id: str) -> Optional[str]:
    """Return the built-in widget id if *hook_id* belongs to an absorbed Bento add-on."""
    raw = str(hook_id or "")
    normalized = raw.lower()
    pkg = raw.split(".", 1)[0]
    for wid, addon_id in LEGACY_ADDON_IDS.items():
        if pkg == addon_id:
            return wid
        markers = _LEGACY_HOOK_MARKERS[wid]
        if any(marker in normalized for marker in markers):
            return wid
    return None


def is_legacy_bento_hook_id(hook_id: str) -> bool:
    return legacy_widget_id_for_hook(hook_id) is not None


def _read_legacy_addon_config(addon_id: str) -> Optional[dict]:
    """Read saved config from a standalone add-on's meta.json or config.json."""
    addons_root = os.path.dirname(common.ADDON_ROOT)
    addon_dir = os.path.join(addons_root, addon_id)
    if not os.path.isdir(addon_dir):
        return None
    meta_path = os.path.join(addon_dir, "meta.json")
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                meta = json.load(handle)
            cfg = meta.get("config")
            if isinstance(cfg, dict) and cfg:
                return cfg
        except Exception:
            pass
    cfg_path = os.path.join(addon_dir, "config.json")
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as handle:
                cfg = json.load(handle)
            if isinstance(cfg, dict) and cfg:
                return cfg
        except Exception:
            pass
    return None


def _copy_hours_gallery_if_needed() -> None:
    addons_root = os.path.dirname(common.ADDON_ROOT)
    legacy_dir = os.path.join(addons_root, LEGACY_ADDON_IDS["hours"], "user_files", "watch_gallery")
    if not os.path.isdir(legacy_dir):
        return
    os.makedirs(common.HOURS_GALLERY_DIR, exist_ok=True)
    for name in os.listdir(legacy_dir):
        if not name.lower().endswith((".png", ".gif")):
            continue
        src = os.path.join(legacy_dir, name)
        dst = os.path.join(common.HOURS_GALLERY_DIR, name)
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
            except OSError:
                pass


def _sanitize_legacy_config(widget_id: str, legacy_cfg: dict, defaults: dict) -> dict:
    cleaned = common.deep_merge(defaults, {
        k: v for k, v in legacy_cfg.items()
        if k in defaults
    })
    if widget_id == "berry" and str(cleaned.get("widget_title") or "").strip().lower() in ("", "bluetooth devices"):
        cleaned["widget_title"] = "Berry"
    if widget_id == "global":
        cleaned.pop("view_mode", None)
        if cleaned.get("units") not in ("metric", "imperial"):
            cleaned["units"] = "metric"
    return cleaned


def migrate_legacy_configs(clean_config: dict, user_config: dict) -> None:
    """One-time migration of standalone Berry/Global/Hours/Power/Sticky configs."""
    migrated = set(clean_config.get("bento_migrated") or [])
    changed = False
    for wid in BUILTIN_WIDGET_IDS:
        spec = WIDGET_SPECS[wid]
        cfg_key = spec["config_key"]
        if cfg_key in user_config or wid in migrated:
            continue
        legacy_cfg = _read_legacy_addon_config(spec["legacy_addon_id"])
        if not legacy_cfg:
            continue
        clean_config[cfg_key] = _sanitize_legacy_config(wid, legacy_cfg, MODULES[wid].DEFAULT_CONFIG)
        if wid == "hours":
            _copy_hours_gallery_if_needed()
        migrated.add(wid)
        changed = True
    if changed:
        clean_config["bento_migrated"] = sorted(migrated)


def render_widget_html(widget_id: str, row_span: int = 2, col_span: int = 1, conf: Optional[dict] = None) -> str:
    module = MODULES.get(widget_id)
    if module is None:
        return ""
    return module.render_widget_html(row_span=row_span, col_span=col_span, conf=conf)


def render_preview_document(widget_id: str, config: Optional[dict] = None, variant: str = "", theme: str = "light") -> str:
    module = MODULES.get(widget_id)
    if module is None:
        return ""
    from ..api import widget_settings as bws

    cfg = config if isinstance(config, dict) else module.get_config()
    payload = module.render_preview(cfg, variant=variant, theme=theme)
    return bws.preview_document(
        payload.get("body", ""),
        payload.get("css", ""),
        dark=bool(payload.get("dark", False)),
        wallpaper=payload.get("wallpaper"),
    )


def widget_meta(widget_id: str) -> dict:
    spec = dict(WIDGET_SPECS[widget_id])
    spec["logo_uri"] = common.logo_url(widget_id, mini=False)
    spec["mini_logo_uri"] = common.logo_url(widget_id, mini=True)
    return spec
