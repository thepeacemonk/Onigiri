"""The Oneko bed for Onigiri’s native dashboard grid."""

from __future__ import annotations

import html
import json
from datetime import date
from typing import Dict

from ...core.translations import tr
from .preferences import ASSET_DIR

BED_KEYS = ("bed_frame_color", "bed_cushion_color", "bed_pillow_color", "bed_pillow")


def _shade_hex(hex_color: str, delta: int) -> str:
    raw = str(hex_color or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return "#9D633B"
    try:
        r = max(0, min(255, int(raw[0:2], 16) + delta))
        g = max(0, min(255, int(raw[2:4], 16) + delta))
        b = max(0, min(255, int(raw[4:6], 16) + delta))
        return f"#{r:02X}{g:02X}{b:02X}"
    except ValueError:
        return "#9D633B"


def _pillow_rects(side: str, fill: str, shade: str) -> str:
    if side == "left":
        return (
            f'<rect x="5" y="8" width="9" height="5" data-oneko-tone="pillow_shade" fill="{shade}"/>'
            f'<rect x="6" y="7" width="7" height="5" data-oneko-tone="pillow" fill="{fill}"/>'
            f'<rect x="5" y="9" width="9" height="3" data-oneko-tone="pillow" fill="{fill}"/>'
            f'<rect x="7" y="8" width="4" height="1" fill="rgba(255,255,255,0.65)"/>'
        )
    if side == "right":
        return (
            f'<rect x="22" y="8" width="9" height="5" data-oneko-tone="pillow_shade" fill="{shade}"/>'
            f'<rect x="23" y="7" width="7" height="5" data-oneko-tone="pillow" fill="{fill}"/>'
            f'<rect x="22" y="9" width="9" height="3" data-oneko-tone="pillow" fill="{fill}"/>'
            f'<rect x="25" y="8" width="4" height="1" fill="rgba(255,255,255,0.65)"/>'
        )
    return ""


def _pixel_bed_svg(cfg: Dict | None = None) -> str:
    """Crisp 36x22 pixel-art cat sofa/bed SVG matching Oneko's pixel aesthetic."""
    c = cfg or {}
    frame_base = html.escape(str(c.get("bed_frame_color") or "#9D633B"), quote=True)
    frame_mid = _shade_hex(frame_base, 28)
    frame_hi = _shade_hex(frame_base, 52)
    frame_dark = _shade_hex(frame_base, -20)
    frame_deep = _shade_hex(frame_base, -36)
    cushion = html.escape(str(c.get("bed_cushion_color") or "#E89F5E"), quote=True)
    pillow_fill = html.escape(str(c.get("bed_pillow_color") or "#F7F4EC"), quote=True)
    pillow_shade = _shade_hex(pillow_fill, -30)
    pillow_mode = str(c.get("bed_pillow") or "left")

    pillows = "".join(
        f'<g data-oneko-pillow="{side}" display="{("inline" if pillow_mode in (side, "both") else "none")}">'
        + _pillow_rects(side, pillow_fill, pillow_shade) + '</g>'
        for side in ("left", "right")
    )

    return (
        '<svg class="oneko-pixel-bed" viewBox="0 0 36 22" width="108" height="66" '
        'shape-rendering="crispEdges" aria-hidden="true">'
        # Soft drop shadow
        '<rect x="3" y="20" width="30" height="2" fill="rgba(0,0,0,0.16)"/>'
        '<rect x="5" y="19" width="26" height="1" fill="rgba(0,0,0,0.22)"/>'
        # Pixelated dark outer outline
        '<rect x="3" y="7" width="30" height="12" fill="#2b2523"/>'
        '<rect x="2" y="9" width="32" height="9" fill="#2b2523"/>'
        '<rect x="1" y="11" width="34" height="6" fill="#2b2523"/>'
        # Sofa rim & woven frame derived from frame_base
        f'<rect x="4" y="8" width="28" height="2" data-oneko-tone="frame_mid" fill="{frame_mid}"/>'
        f'<rect x="5" y="7" width="26" height="1" data-oneko-tone="frame_hi" fill="{frame_hi}"/>'
        f'<rect x="2" y="10" width="32" height="7" data-oneko-tone="frame_base" fill="{frame_base}"/>'
        f'<rect x="3" y="9" width="30" height="2" data-oneko-tone="frame_mid" fill="{frame_mid}"/>'
        # Front dip & lower frame shadow pixels
        f'<rect x="4" y="17" width="28" height="1" data-oneko-tone="frame_deep" fill="{frame_deep}"/>'
        f'<rect x="3" y="14" width="30" height="3" data-oneko-tone="frame_dark" fill="{frame_dark}"/>'
        # Cozy cushion filling the interior
        f'<rect x="5" y="9" width="26" height="7" data-oneko-tone="cushion" fill="{cushion}"/>'
        f'<rect x="4" y="10" width="28" height="5" data-oneko-tone="cushion" fill="{cushion}"/>'
        '<rect x="6" y="10" width="24" height="4" fill="rgba(255,255,255,0.24)"/>'
        '<rect x="7" y="11" width="22" height="2" fill="rgba(255,255,255,0.16)"/>'
        '<rect x="5" y="15" width="26" height="1" fill="rgba(0,0,0,0.18)"/>'
        # Front rim notch so the cushion peeks cozily over the sofa edge
        f'<rect x="10" y="15" width="16" height="2" data-oneko-tone="cushion" fill="{cushion}"/>'
        '<rect x="11" y="15" width="14" height="1" fill="rgba(255,255,255,0.20)"/>'
        f'{pillows}'
        # Frame weave highlight bricks
        f'<rect x="5" y="17" width="3" height="1" data-oneko-tone="frame_mid" fill="{frame_mid}"/>'
        f'<rect x="12" y="17" width="4" height="1" data-oneko-tone="frame_mid" fill="{frame_mid}"/>'
        f'<rect x="20" y="17" width="4" height="1" data-oneko-tone="frame_mid" fill="{frame_mid}"/>'
        f'<rect x="28" y="17" width="3" height="1" data-oneko-tone="frame_mid" fill="{frame_mid}"/>'
        '</svg>'
    )


def render_widget(prefs, grid_style, dark=False):
    if not prefs["enabled"]:
        return ""
    from ... import versioned_web_asset

    def button(command, label, attrs=""):
        return (
            f'<button type="button" data-oneko-action="{command}" '
            f'aria-label="{html.escape(label)}" title="{html.escape(label)}"{attrs}>'
            f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{icons[command]}</svg></button>'
        )

    cat = prefs["spriteSrc"] or versioned_web_asset(
        f"gamification/oneko/skins/{prefs['skin']}.png"
    )
    style = (
        f"background-image:url({json.dumps(cat)});opacity:{prefs['opacity']};"
        f"filter:hue-rotate({prefs['hueRotate']}deg)"
    )
    widget_style = grid_style
    if not prefs["sync_onigiri_style"]:
        widget_style += (
            f"--oneko-surface:{prefs['surface_dark' if dark else 'surface_light']};"
            f"--oneko-accent:{prefs['accent_dark' if dark else 'accent_light']};"
        )
    icons = {
        "pet": '<path d="M12 21c1 0 10-5.023 10-12.056 0-5.437-6.837-8.282-10-3.517C8.832.653 2 3.502 2 8.944 2 15.977 11 21 12 21Z"/>',
        "treat": '<path d="M7 12c2-3.5 5-5 8-5s5 2.5 6 5c-1 2.5-3 5-6 5s-6-1.5-8-5Zm0 0L3 8v8l4-4Zm10 0h.01"/>',
        "rest": '<path d="M3 20v-5c0-1.4 0-2.1.272-2.635a2.5 2.5 0 0 1 1.093-1.092C4.9 11 5.6 11 7 11h10c1.4 0 2.1 0 2.635.273a2.5 2.5 0 0 1 1.092 1.092C21 12.9 21 13.6 21 15v5"/><path d="M5 11V9.2c0-1.12 0-1.68.218-2.108a2 2 0 0 1 .874-.874C6.52 6 7.08 6 8.2 6h7.6c1.12 0 1.68 0 2.108.218a2 2 0 0 1 .874.874C19 7.52 19 8.08 19 9.2V11"/><path d="M3 18h18"/><path d="M12 6v5"/>',
        "settings": '<path d="M6 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/><path d="M13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/><path d="M20 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/>',
    }
    labels = {
        "settings": tr("settings", "Settings"),
        "pet": tr("oneko_pet", "Pet"),
        "treat": tr("oneko_treat", "Treat"),
        "rest": tr("oneko_bed", "Bed"),
    }
    actions = ""
    if prefs["show_quick_actions"]:
        actions = (
            button("pet", labels["pet"])
            + button("treat", labels["treat"])
            + button(
                "rest",
                tr("oneko_wake") if prefs["paused"] or prefs["resting_in_bed"] else labels["rest"],
                f' data-wake-label="{html.escape(tr("oneko_wake"))}"'
                f' data-rest-label="{html.escape(tr("oneko_rest_bed"))}"',
            )
        )
    affection = ""
    if prefs["show_affection_badge"] and prefs["affection"]:
        affection = (
            f'<span class="oneko-affection" title="{html.escape(tr("oneko_affection"))}">'
            f'♡ <b>{prefs["affectionCount"]}</b></span>'
        )
    settings = button("settings", labels["settings"])
    css = versioned_web_asset(f"{ASSET_DIR.removeprefix('web/')}/widget.css")
    birthday = prefs.get("birthday") == date.today().strftime("%m-%d")
    return f"""
    <section id="oneko-bento-widget" class="oneko-card" style="{html.escape(widget_style)}"
             data-oneko-widget="true" data-oneko-mode="{prefs["roam_mode"]}"
             data-oneko-hidden="{int(prefs["hidden"])}" data-oneko-paused="{int(prefs["paused"])}"
             data-oneko-birthday="{int(birthday)}">
      <link rel="stylesheet" href="{html.escape(css)}">
      <header class="oneko-head">
        <h3>{html.escape(prefs["widget_title"])}</h3>
        {affection}
        {settings}
      </header>
      <div class="oneko-room">
        <div class="oneko-bed-spot" data-oneko-box="true" data-oneko-rest="true"
             data-oneko-bed-key="{html.escape("|".join(prefs[key] for key in BED_KEYS))}">
          {_pixel_bed_svg(prefs)}
          <span class="oneko-mini-cat" style="{html.escape(style)}" aria-hidden="true"></span>
        </div>
      </div>
      {f'<div class="oneko-actions">{actions}</div>' if actions else ''}
    </section>
    """
