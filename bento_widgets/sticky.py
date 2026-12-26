"""Built-in Sticky widget (quick sticky note with subtle stacked notes)."""

from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
import uuid
from typing import Any, Dict, List, Tuple

from aqt.qt import QColor

from . import common

WIDGET_ID = "sticky"
MAX_NOTES = 50
NOTE_FIELDS = ("note_text", "font", "font_size", "text_align", "bg_color", "opacity")
VALID_FONT_SIZES = ("Small", "Medium", "Large")
VALID_TEXT_ALIGNS = ("Left", "Center", "Right")

# Subtle paper palette cycled when creating a new stacked note.
STACK_PALETTE = (
    "#fef3c7",
    "#c7f8fe",
    "#fce7f3",
    "#dcfce7",
    "#ede9fe",
    "#ffedd5",
)

DEFAULT_NOTE: Dict[str, Any] = {
    "note_text": "Welcome to Sticky! Open settings to edit this note.",
    "font": "system",
    "font_size": "Medium",
    "text_align": "Left",
    "bg_color": "#fef3c7",
    "opacity": 1.0,
}

DEFAULT_CONFIG: Dict[str, Any] = {
    **DEFAULT_NOTE,
    "active_index": 0,
    "notes": [],
}

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_FONT_CLEAN_RE = re.compile(r"[^a-zA-Z0-9 ._-]")

_ICONS = {
    "prev": (
        '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M10 3.5L5.5 8 10 12.5"/></svg>'
    ),
    "next": (
        '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M6 3.5L10.5 8 6 12.5"/></svg>'
    ),
    "plus": (
        '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M8 3.2v9.6M3.2 8h9.6"/></svg>'
    ),
    "edit": (
        '<svg viewBox="0 0 16 16" width="11" height="11" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M11.3 2.5a1.5 1.5 0 0 1 2.1 2.1L5.8 12.2 2.8 13l.8-3 7.7-7.5z"/></svg>'
    ),
    "check": (
        '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M3.2 8.4l3.1 3.1 6.5-6.6"/></svg>'
    ),
    "trash": (
        '<svg viewBox="0 0 16 16" width="11" height="11" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M2.8 4.4h10.4M6.2 4.4V3h3.6v1.4M4.3 4.4l.6 8.3a1 1 0 0 0 1 .9h4.2a1 1 0 0 0 1-.9l.6-8.3"/></svg>'
    ),
}


def _new_note_id() -> str:
    return f"n_{uuid.uuid4().hex[:10]}"


def _sanitize_hex(value: Any, fallback: str = "#fef3c7") -> str:
    raw = str(value or "").strip()
    if _HEX_RE.match(raw):
        return raw
    return fallback


def _sanitize_font(value: Any, fallback: str = "system") -> str:
    raw = os.path.basename(str(value or "").strip())
    cleaned = _FONT_CLEAN_RE.sub("", raw).strip()
    if not cleaned or ".." in cleaned:
        return fallback
    low = cleaned.lower()
    if low in ("onigiri", "default", "system"):
        return "system"
    if low in ("nunito", "montserrat"):
        return low
    return cleaned


def _sanitize_opacity(value: Any, fallback: float = 1.0) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        num = fallback
    return round(max(0.0, min(1.0, num)), 3)


def _sanitize_font_size(value: Any, fallback: str = "Medium") -> str:
    text = str(value or "").strip()
    return text if text in VALID_FONT_SIZES else fallback


def _sanitize_text_align(value: Any, fallback: str = "Left") -> str:
    text = str(value or "").strip().capitalize()
    return text if text in VALID_TEXT_ALIGNS else fallback


def _normalize_note(
    raw: dict | None,
    fallback: dict | None = None,
    *,
    default_id: str | None = None,
    default_text: str = "",
) -> dict:
    src = raw if isinstance(raw, dict) else {}
    fb = fallback if isinstance(fallback, dict) else DEFAULT_NOTE
    raw_id = str(src.get("id") or "").strip()
    note_id = raw_id if raw_id else (default_id or _new_note_id())
    if "note_text" in src and src.get("note_text") is not None:
        note_text = str(src.get("note_text"))
    else:
        note_text = str(default_text)
    return {
        "id": note_id,
        "note_text": note_text,
        "font": _sanitize_font(src.get("font", fb.get("font", "Onigiri"))),
        "font_size": _sanitize_font_size(src.get("font_size", fb.get("font_size", "Medium"))),
        "text_align": _sanitize_text_align(src.get("text_align", fb.get("text_align", "Left"))),
        "bg_color": _sanitize_hex(src.get("bg_color", fb.get("bg_color", "#fef3c7"))),
        "opacity": _sanitize_opacity(src.get("opacity", fb.get("opacity", 1.0))),
    }


def _apply_active_to_top_level(cfg: dict) -> dict:
    notes = cfg["notes"]
    idx = max(0, min(len(notes) - 1, int(cfg.get("active_index", 0) or 0)))
    cfg["active_index"] = idx
    active = notes[idx]
    for key in NOTE_FIELDS:
        cfg[key] = active[key]
    return cfg


def normalize_config(raw: dict | None) -> dict:
    """Normalize legacy single-note or multi-note Sticky config into a consistent shape."""
    src = raw if isinstance(raw, dict) else {}
    top_fallback = {
        "note_text": src.get("note_text", DEFAULT_NOTE["note_text"]),
        "font": src.get("font", DEFAULT_NOTE["font"]),
        "font_size": src.get("font_size", DEFAULT_NOTE["font_size"]),
        "text_align": src.get("text_align", DEFAULT_NOTE["text_align"]),
        "bg_color": src.get("bg_color", DEFAULT_NOTE["bg_color"]),
        "opacity": src.get("opacity", DEFAULT_NOTE["opacity"]),
    }

    raw_notes = src.get("notes")
    notes: List[dict] = []
    seen_ids = set()
    if isinstance(raw_notes, list):
        for idx, entry in enumerate(raw_notes):
            if not isinstance(entry, dict):
                continue
            note = _normalize_note(
                entry,
                fallback=DEFAULT_NOTE,
                default_id=f"n_{idx + 1}",
                default_text="",
            )
            if note["id"] in seen_ids:
                note["id"] = _new_note_id()
            seen_ids.add(note["id"])
            notes.append(note)

    if not notes:
        notes = [
            _normalize_note(
                top_fallback,
                fallback=DEFAULT_NOTE,
                default_id="n_default",
                default_text=DEFAULT_NOTE["note_text"],
            )
        ]

    try:
        active_index = int(src.get("active_index", 0) or 0)
    except (TypeError, ValueError):
        active_index = 0
    active_index = max(0, min(len(notes) - 1, active_index))

    out: Dict[str, Any] = {
        **DEFAULT_NOTE,
        "active_index": active_index,
        "notes": notes,
    }
    return _apply_active_to_top_level(out)


def sync_active_note_from_top_level(raw: dict | None) -> dict:
    """Copy top-level edits from Settings into ``notes[active_index]``."""
    src = raw if isinstance(raw, dict) else {}
    normalized = normalize_config(src)
    idx = normalized["active_index"]
    current = normalized["notes"][idx]
    updated = _normalize_note(
        {
            "id": current["id"],
            **{key: src.get(key, current[key]) for key in NOTE_FIELDS},
        },
        fallback=current,
        default_id=current["id"],
        default_text="",
    )
    normalized["notes"][idx] = updated
    return _apply_active_to_top_level(normalized)


def get_config(conf: dict | None = None) -> dict:
    return normalize_config(common.get_widget_config(WIDGET_ID, DEFAULT_CONFIG, conf))


def note_snippet(text: Any, index: int, limit: int = 28) -> str:
    collapsed = " ".join(str(text or "").split())
    if not collapsed:
        return f"Note {index + 1}"
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def _next_paper_color(notes: List[dict], active_index: int) -> str:
    current_color = ""
    if 0 <= active_index < len(notes):
        current_color = str(notes[active_index].get("bg_color", "")).lower()
    start = len(notes) % len(STACK_PALETTE)
    for offset in range(len(STACK_PALETTE)):
        candidate = STACK_PALETTE[(start + offset) % len(STACK_PALETTE)]
        if candidate.lower() != current_color:
            return candidate
    return STACK_PALETTE[0]


def select_note(cfg: dict, index: int) -> dict:
    out = normalize_config(cfg)
    try:
        idx = int(index)
    except (TypeError, ValueError):
        idx = out["active_index"]
    out["active_index"] = max(0, min(len(out["notes"]) - 1, idx))
    return _apply_active_to_top_level(out)


def add_note(cfg: dict, *, note_text: str = "") -> Tuple[dict, bool, str]:
    out = normalize_config(cfg)
    if len(out["notes"]) >= MAX_NOTES:
        return out, False, f"Maximum of {MAX_NOTES} stacked notes reached."
    active = out["notes"][out["active_index"]]
    new_note = {
        "id": _new_note_id(),
        "note_text": str(note_text),
        "font": active["font"],
        "font_size": active["font_size"],
        "text_align": active["text_align"],
        "bg_color": _next_paper_color(out["notes"], out["active_index"]),
        "opacity": active["opacity"],
    }
    out["notes"].append(new_note)
    out["active_index"] = len(out["notes"]) - 1
    return _apply_active_to_top_level(out), True, ""


def duplicate_note(cfg: dict, target: str | int) -> Tuple[dict, bool, str]:
    out = normalize_config(cfg)
    if len(out["notes"]) >= MAX_NOTES:
        return out, False, f"Maximum of {MAX_NOTES} stacked notes reached."
    src_idx = -1
    target_str = str(target or "").strip()
    if isinstance(target, int):
        if 0 <= target < len(out["notes"]):
            src_idx = target
    else:
        for idx, note in enumerate(out["notes"]):
            if note["id"] == target_str:
                src_idx = idx
                break
    if src_idx == -1:
        return out, False, "Note not found."
    clone = dict(out["notes"][src_idx])
    clone["id"] = _new_note_id()
    insert_at = src_idx + 1
    out["notes"].insert(insert_at, clone)
    out["active_index"] = insert_at
    return _apply_active_to_top_level(out), True, ""


def delete_note(cfg: dict, target: str | int) -> Tuple[dict, bool, str]:
    out = normalize_config(cfg)
    if len(out["notes"]) <= 1:
        return out, False, "Keep at least one note in the stack."
    remove_idx = -1
    target_str = str(target or "").strip()
    if isinstance(target, int):
        if 0 <= target < len(out["notes"]):
            remove_idx = target
    else:
        for idx, note in enumerate(out["notes"]):
            if note["id"] == target_str:
                remove_idx = idx
                break
        if remove_idx == -1:
            try:
                parsed = int(target_str)
                if 0 <= parsed < len(out["notes"]):
                    remove_idx = parsed
            except ValueError:
                pass
    if remove_idx == -1:
        return out, False, "Note not found."
    out["notes"].pop(remove_idx)
    if out["active_index"] >= len(out["notes"]):
        out["active_index"] = len(out["notes"]) - 1
    elif remove_idx < out["active_index"]:
        out["active_index"] -= 1
    return _apply_active_to_top_level(out), True, ""


def move_note(cfg: dict, index: int, delta: int) -> Tuple[dict, bool]:
    out = normalize_config(cfg)
    notes = out["notes"]
    try:
        idx = int(index)
        step = -1 if int(delta) < 0 else 1
    except (TypeError, ValueError):
        return out, False
    dst = idx + step
    if not (0 <= idx < len(notes) and 0 <= dst < len(notes)):
        return out, False
    notes[idx], notes[dst] = notes[dst], notes[idx]
    if out["active_index"] == idx:
        out["active_index"] = dst
    elif out["active_index"] == dst:
        out["active_index"] = idx
    return _apply_active_to_top_level(out), True


def update_note(cfg: dict, note_id: str, patch: dict) -> Tuple[dict, bool]:
    out = normalize_config(cfg)
    target_id = str(note_id or "").strip()
    for idx, note in enumerate(out["notes"]):
        if note["id"] != target_id:
            continue
        merged = dict(note)
        for key in NOTE_FIELDS:
            if key in patch:
                merged[key] = patch[key]
        out["notes"][idx] = _normalize_note(merged, fallback=note, default_id=note["id"], default_text="")
        return _apply_active_to_top_level(out), True
    return out, False


def contrasting_font_color(hex_color: str) -> str:
    try:
        color = QColor(hex_color)
        hue, sat, light, _ = color.getHslF()
        if light > 0.55:
            new_l = max(0.0, light - 0.5)
            new_s = max(0.0, sat - 0.2)
        else:
            new_l = min(1.0, light + 0.6)
            new_s = max(0.0, sat - 0.1)
        return QColor.fromHslF(hue, new_s, new_l, 1.0).name()
    except Exception:
        return "#000000"


def _font_rules_and_family(font: str, *, for_grid: bool = True) -> tuple[str, str]:
    normalized = _sanitize_font(font, "system")
    if normalized == "system":
        if for_grid:
            # Deck Browser already loads Allo Variable / --font-main globally.
            font_face = ""
        else:
            font_face = common.font_face_css_for_path(
                "Allo Variable",
                os.path.join(common.SYSTEM_FONTS_DIR, "AlloVariable.ttf"),
                inline_data_uri=True,
            )
        family = (
            'var(--font-main, "Allo Variable", -apple-system, BlinkMacSystemFont, '
            '"Segoe UI", Roboto, Helvetica, Arial, sans-serif)'
        )
        return font_face, family

    # Resolve keys from Onigiri's central font registry (system + user-imported fonts).
    try:
        from ..ui_kit import fonts as onigiri_fonts

        all_fonts = onigiri_fonts.get_all_fonts(common.ADDON_ROOT)
        info = all_fonts.get(normalized)
        if isinstance(info, dict) and info.get("file"):
            base_dir = common.SYSTEM_FONTS_DIR if normalized in onigiri_fonts.FONTS else common.USER_FONTS_DIR
            font_path = os.path.join(base_dir, str(info["file"]))
            css_family = str(info.get("family") or normalized).replace("'", "")
            if os.path.isfile(font_path):
                face = common.font_face_css_for_path(css_family, font_path, inline_data_uri=not for_grid)
                return face, f"'{css_family}', system-ui, sans-serif"
    except Exception:
        pass

    return common.font_face_css(normalized, inline_data_uri=not for_grid), f"'{normalized}', system-ui, sans-serif"


def _font_size_px(label: str) -> str:
    return {"Small": "12px", "Medium": "14px", "Large": "16px"}.get(label, "14px")


def _note_visual_payload(note: dict, *, for_grid: bool) -> dict:
    font_face, font_family = _font_rules_and_family(note["font"], for_grid=for_grid)
    bg_color = note["bg_color"]
    opacity = _sanitize_opacity(note["opacity"])
    return {
        "id": note["id"],
        "note_text": note["note_text"],
        "font": note["font"],
        "font_family": font_family,
        "font_face": font_face,
        "font_size": _font_size_px(note["font_size"]),
        "text_align": note["text_align"].lower(),
        "bg_color": bg_color,
        "bg_rgba": common.hex_to_rgba(bg_color, opacity),
        "ink": contrasting_font_color(bg_color),
        "opacity": opacity,
    }


def _client_state(cfg: dict, *, for_grid: bool = True) -> dict:
    normalized = normalize_config(cfg)
    notes_payload = []
    for note in normalized["notes"]:
        vis = _note_visual_payload(note, for_grid=for_grid)
        vis.pop("font_face", None)
        notes_payload.append(vis)
    return {
        "active_index": normalized["active_index"],
        "notes": notes_payload,
        "max_notes": MAX_NOTES,
    }


def client_state(cfg: dict, *, for_grid: bool = True) -> dict:
    return _client_state(cfg, for_grid=for_grid)


def handle_js_command(cmd: str) -> dict:
    """Handle ``bento_sticky:*`` commands sent from the Deck Browser widget."""
    _, _, rest = str(cmd or "").partition(":")
    action, _, arg = rest.partition(":")
    cfg = get_config()

    if action == "select":
        try:
            idx = int(arg)
        except ValueError:
            return {"ok": False, "error": "Invalid note index."}
        cfg = select_note(cfg, idx)
        common.save_widget_config(WIDGET_ID, cfg)
        return {"ok": True, "state": _client_state(cfg, for_grid=True)}

    if action == "add":
        cfg, ok, err = add_note(cfg)
        if not ok:
            return {"ok": False, "error": err, "state": _client_state(cfg, for_grid=True)}
        common.save_widget_config(WIDGET_ID, cfg)
        return {"ok": True, "state": _client_state(cfg, for_grid=True)}

    if action == "update":
        try:
            payload = json.loads(urllib.parse.unquote(arg or "{}"))
        except ValueError:
            return {"ok": False, "error": "Invalid note payload."}
        if not isinstance(payload, dict):
            return {"ok": False, "error": "Invalid note payload."}
        cfg, ok = update_note(cfg, str(payload.get("id") or ""), payload)
        if not ok:
            return {"ok": False, "error": "Note not found."}
        common.save_widget_config(WIDGET_ID, cfg)
        return {"ok": True, "state": _client_state(cfg, for_grid=True)}

    if action == "delete":
        target_id = urllib.parse.unquote(arg or "")
        cfg, ok, err = delete_note(cfg, target_id)
        if not ok:
            return {"ok": False, "error": err, "state": _client_state(cfg, for_grid=True)}
        common.save_widget_config(WIDGET_ID, cfg)
        return {"ok": True, "state": _client_state(cfg, for_grid=True)}

    return {"ok": False, "error": f"Unknown Sticky action: {action}"}


def _safe_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def generate_css(config: dict, for_grid: bool = True, is_dark: bool | None = None) -> str:
    cfg = normalize_config(config)
    radius = common.onigiri_widget_radius()
    radius_val = f"var(--onigiri-box-effect-radius, {radius}px)"
    outline_dark = common.is_dark_mode() if is_dark is None else bool(is_dark)

    seen_faces = set()
    font_faces: List[str] = []
    for note in cfg["notes"]:
        face, _ = _font_rules_and_family(note["font"], for_grid=for_grid)
        if face and face not in seen_faces:
            seen_faces.add(face)
            font_faces.append(face)
    font_face_css = "\n".join(font_faces)

    back_shade = "rgba(0, 0, 0, 0.045)" if not outline_dark else "rgba(0, 0, 0, 0.10)"
    back_shade_deep = "rgba(0, 0, 0, 0.085)" if not outline_dark else "rgba(0, 0, 0, 0.16)"
    front_shadow = "0 2px 6px rgba(0, 0, 0, 0.07)" if not outline_dark else "0 4px 10px rgba(0, 0, 0, 0.28)"
    back_shadow = "0 1px 3px rgba(0, 0, 0, 0.05)" if not outline_dark else "0 2px 6px rgba(0, 0, 0, 0.20)"

    css = f"""
        {font_face_css}
        #sticky-wrapper {{
            width: 100%;
            height: 100%;
            min-width: 0;
            min-height: 0;
            display: flex;
            box-sizing: border-box;
            position: relative;
        }}
        #sticky-container {{
            width: {'100%' if for_grid else '200px'};
            height: {'100%' if for_grid else '200px'};
            margin: 0;
            position: relative;
            flex: 1 1 auto;
            min-width: 0;
            min-height: 0;
            container-type: inline-size;
            --stack-step: 6px;
            --sticky-radius: {radius_val};
            --stack-depth: 0;
        }}
        #sticky-container[data-stack-depth="1"] {{ --stack-depth: 1; }}
        #sticky-container[data-stack-depth="2"] {{ --stack-depth: 2; }}
        #sticky-container:focus-visible {{
            outline: 2px solid var(--accent-color, CanvasText);
            outline-offset: -2px;
            border-radius: var(--sticky-radius);
        }}
        #sticky-container .sticky-card {{
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            bottom: calc(var(--stack-step) * var(--stack-depth));
            background-color: var(--sticky-bg, #fef3c7);
            color: var(--sticky-ink, #1f1f1f);
            border-radius: var(--sticky-radius);
            box-sizing: border-box;
            overflow: hidden;
            transform-origin: bottom center;
            will-change: transform, opacity;
        }}
        @media (prefers-reduced-motion: no-preference) {{
            #sticky-container .sticky-card {{
                transition:
                    transform 240ms cubic-bezier(0.22, 1, 0.36, 1),
                    opacity 190ms ease,
                    box-shadow 200ms ease;
            }}
        }}
        #sticky-container .sticky-card[data-pos="0"] {{
            z-index: 3;
            opacity: 1;
            transform: translate3d(0, 0, 0) scaleX(1);
            border-radius: var(--sticky-radius) !important;
        }}
        #sticky-container:not([data-stack-depth="0"]) .sticky-card[data-pos="0"] {{
            box-shadow: {front_shadow};
        }}
        #sticky-container .sticky-card[data-pos="1"] {{
            z-index: 2;
            opacity: 1;
            cursor: pointer;
            transform: translate3d(0, var(--stack-step), 0) scaleX(0.94);
            border-radius: max(0px, calc(var(--sticky-radius) - 2px)) !important;
            box-shadow: {back_shadow};
            background-image: linear-gradient(to top, {back_shade}, transparent 42%);
        }}
        #sticky-container .sticky-card[data-pos="2"] {{
            z-index: 1;
            opacity: 1;
            cursor: pointer;
            transform: translate3d(0, calc(var(--stack-step) * 2), 0) scaleX(0.88);
            border-radius: max(0px, calc(var(--sticky-radius) - 4px)) !important;
            box-shadow: {back_shadow};
            background-image: linear-gradient(to top, {back_shade_deep}, transparent 45%);
        }}
        #sticky-container .sticky-card[data-pos="hidden"] {{
            z-index: 0;
            opacity: 0;
            pointer-events: none;
            transform: translate3d(0, calc(var(--stack-step) * 2 + 4px), 0) scaleX(0.84);
            border-radius: max(0px, calc(var(--sticky-radius) - 4px)) !important;
        }}
        @container (min-width: 300px) {{
            #sticky-container .sticky-card[data-pos="1"] {{
                transform: translate3d(0, var(--stack-step), 0) scaleX(0.965);
            }}
            #sticky-container .sticky-card[data-pos="2"] {{
                transform: translate3d(0, calc(var(--stack-step) * 2), 0) scaleX(0.93);
            }}
        }}
        #sticky-container .sticky-card:not([data-pos="0"]) .sticky-card-inner {{
            visibility: hidden;
            pointer-events: none;
        }}
        #sticky-container .sticky-card-inner {{
            width: 100%;
            height: 100%;
            display: flex;
            flex-direction: column;
            min-width: 0;
            min-height: 0;
            position: relative;
            box-sizing: border-box;
        }}
        #sticky-container .sticky-note-display {{
            flex: 1 1 auto;
            min-width: 0;
            min-height: 0;
            padding: 16px;
            font-size: var(--sticky-font-size, 14px);
            text-align: var(--sticky-align, left);
            line-height: 1.5;
            box-sizing: border-box;
            color: var(--sticky-ink, #1f1f1f);
            font-family: var(--sticky-font, system-ui, sans-serif);
            white-space: pre-wrap;
            word-wrap: break-word;
            overflow-wrap: anywhere;
            overflow-y: auto;
        }}
        #sticky-container:not([data-stack-depth="0"]) .sticky-note-display {{
            padding: 14px 16px 4px 16px;
        }}
        #sticky-container .sticky-note-display.is-empty::before {{
            content: attr(data-placeholder);
            opacity: 0.45;
            pointer-events: none;
        }}
        #sticky-container .sticky-note-editor {{
            display: none;
            flex: 1 1 auto;
            width: 100%;
            min-width: 0;
            min-height: 0;
            margin: 0;
            border: 0;
            background: transparent;
            resize: none;
            padding: 14px 16px 4px 16px;
            font-size: var(--sticky-font-size, 14px);
            text-align: var(--sticky-align, left);
            line-height: 1.5;
            box-sizing: border-box;
            color: var(--sticky-ink, #1f1f1f);
            font-family: var(--sticky-font, system-ui, sans-serif);
            outline: none;
            box-shadow: none;
        }}
        #sticky-container .sticky-note-editor::placeholder {{
            color: var(--sticky-ink, #1f1f1f);
            opacity: 0.42;
        }}
        #sticky-container .sticky-card.is-editing .sticky-note-display {{
            display: none;
        }}
        #sticky-container .sticky-card.is-editing .sticky-note-editor {{
            display: block;
        }}
        #sticky-container .sticky-footer {{
            flex: 0 0 auto;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            padding: 2px 9px 7px 14px;
            min-height: 22px;
            box-sizing: border-box;
        }}
        #sticky-container[data-stack-depth="0"] .sticky-footer {{
            position: absolute;
            right: 7px;
            bottom: 7px;
            left: auto;
            padding: 0;
            min-height: 0;
            pointer-events: none;
        }}
        #sticky-container[data-stack-depth="0"] .sticky-card.is-editing .sticky-footer {{
            position: static;
            padding: 2px 9px 7px 14px;
            pointer-events: auto;
        }}
        #sticky-container .sticky-pager {{
            display: flex;
            align-items: center;
            gap: 4px;
            min-width: 0;
            opacity: 0.62;
            transition: opacity 150ms ease;
        }}
        #sticky-container[data-stack-depth="0"] .sticky-pager,
        #sticky-container .sticky-card.is-editing .sticky-pager {{
            display: none;
        }}
        #sticky-container:hover .sticky-pager,
        #sticky-container:focus-within .sticky-pager {{
            opacity: 0.95;
        }}
        #sticky-container .sticky-dot {{
            appearance: none;
            -webkit-appearance: none;
            border: 0;
            padding: 0;
            margin: 0;
            width: 5px;
            height: 5px;
            border-radius: 999px;
            background: var(--sticky-ink, #000);
            opacity: 0.34;
            cursor: pointer;
            transition: opacity 140ms ease, transform 140ms ease, width 180ms ease;
        }}
        #sticky-container .sticky-dot:hover {{
            opacity: 0.68;
        }}
        #sticky-container .sticky-dot.is-active {{
            width: 12px;
            opacity: 0.9;
        }}
        #sticky-container .sticky-counter {{
            font-size: 10.5px;
            font-weight: 600;
            font-variant-numeric: tabular-nums;
            letter-spacing: 0.01em;
            color: var(--sticky-ink, #000);
            user-select: none;
        }}
        #sticky-container .sticky-actions {{
            display: flex;
            align-items: center;
            gap: 2px;
            margin-left: auto;
            opacity: 0;
            pointer-events: none;
            transition: opacity 150ms ease;
        }}
        #sticky-container:hover .sticky-actions,
        #sticky-container:focus-within .sticky-actions,
        #sticky-container .sticky-card.is-editing .sticky-actions {{
            opacity: 1;
            pointer-events: auto;
        }}
        @media (hover: none) {{
            #sticky-container .sticky-actions {{
                opacity: 0.85;
                pointer-events: auto;
            }}
        }}
        #sticky-container .sticky-btn {{
            appearance: none;
            -webkit-appearance: none;
            border: 0;
            margin: 0;
            padding: 0;
            width: 22px;
            height: 22px;
            border-radius: 7px;
            background: transparent;
            color: var(--sticky-ink, #000);
            opacity: 0.72;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            transition: background-color 140ms ease, opacity 140ms ease, transform 120ms ease;
        }}
        #sticky-container .sticky-btn:hover {{
            background-color: color-mix(in srgb, var(--sticky-ink, #000) 12%, transparent);
            opacity: 1;
        }}
        #sticky-container .sticky-btn:active {{
            transform: scale(0.92);
        }}
        #sticky-container .sticky-btn:focus-visible,
        #sticky-container .sticky-dot:focus-visible {{
            outline: 2px solid var(--sticky-ink, CanvasText);
            outline-offset: 1px;
            opacity: 1;
        }}
        #sticky-container .sticky-btn[hidden] {{
            display: none;
        }}
        #sticky-container .sticky-card.is-editing .sticky-nav-btn,
        #sticky-container .sticky-card.is-editing .sticky-add-btn,
        #sticky-container .sticky-card.is-editing .sticky-edit-btn {{
            display: none;
        }}
        #sticky-container .sticky-card:not(.is-editing) .sticky-done-btn,
        #sticky-container .sticky-card:not(.is-editing) .sticky-delete-btn {{
            display: none;
        }}
        #sticky-container[data-stack-depth="0"] .sticky-nav-btn {{
            display: none;
        }}
        #sticky-container .sticky-note-display::-webkit-scrollbar {{
            width: 4px;
        }}
        #sticky-container .sticky-note-display::-webkit-scrollbar-thumb {{
            background: color-mix(in srgb, var(--sticky-ink, #000) 20%, transparent);
            border-radius: 999px;
        }}
    """
    css += common.widget_outline_css("#sticky-container .sticky-card", outline_dark, include_radius=False)
    if for_grid:
        css += common.cell_fill_css("#sticky-wrapper", "#sticky-container")
    return css


def _render_cards_markup(state: dict, *, interactive: bool) -> str:
    notes = state["notes"]
    total = len(notes)
    active_idx = state["active_index"]
    cards_html: List[str] = []

    for idx, note in enumerate(notes):
        rel = (idx - active_idx) % total
        pos = str(rel) if rel <= 2 else "hidden"
        is_front = rel == 0
        text = note["note_text"]
        empty_cls = " is-empty" if not text else ""
        style = (
            f"--sticky-bg:{html.escape(note['bg_rgba'], quote=True)};"
            f"--sticky-ink:{html.escape(note['ink'], quote=True)};"
            f"--sticky-font:{html.escape(note['font_family'], quote=True)};"
            f"--sticky-font-size:{html.escape(note['font_size'], quote=True)};"
            f"--sticky-align:{html.escape(note['text_align'], quote=True)};"
        )
        if total <= 5:
            pager_inner = "".join(
                f'<button type="button" class="sticky-dot{" is-active" if d == idx else ""}" '
                f'data-action="goto" data-index="{d}" '
                f'aria-label="Note {d + 1} of {total}" '
                f'aria-current="{"true" if d == idx else "false"}"></button>'
                for d in range(total)
            )
        else:
            pager_inner = f'<span class="sticky-counter" aria-live="polite">{idx + 1} / {total}</span>'

        edit_controls = ""
        if interactive:
            edit_controls = (
                f'<button type="button" class="sticky-btn sticky-edit-btn" data-action="edit" '
                f'title="Edit note" aria-label="Edit note">{_ICONS["edit"]}</button>'
                f'<button type="button" class="sticky-btn sticky-add-btn" data-action="add" '
                f'title="Add stacked note" aria-label="Add stacked note">{_ICONS["plus"]}</button>'
                f'<button type="button" class="sticky-btn sticky-delete-btn" data-action="delete" '
                f'title="Delete note" aria-label="Delete note"{" hidden" if total <= 1 else ""}>'
                f'{_ICONS["trash"]}</button>'
                f'<button type="button" class="sticky-btn sticky-done-btn" data-action="save" '
                f'title="Done" aria-label="Save note">{_ICONS["check"]}</button>'
            )
        editor_html = (
            f'<textarea class="sticky-note-editor" placeholder="New note…" '
            f'aria-label="Sticky note text" spellcheck="false"></textarea>'
            if interactive
            else ""
        )
        aria_hidden = ' aria-hidden="true"' if not is_front else ""
        cards_html.append(
            f'<article class="sticky-card" data-note-id="{html.escape(note["id"], quote=True)}" '
            f'data-index="{idx}" data-pos="{pos}" style="{style}"{aria_hidden}>'
            f'<div class="sticky-card-inner">'
            f'<div class="sticky-note-display{empty_cls}" data-placeholder="New note…">'
            f'{html.escape(text)}</div>'
            f'{editor_html}'
            f'<div class="sticky-footer">'
            f'<div class="sticky-pager">{pager_inner}</div>'
            f'<div class="sticky-actions">'
            f'<button type="button" class="sticky-btn sticky-nav-btn" data-action="prev" '
            f'title="Previous note" aria-label="Previous note">{_ICONS["prev"]}</button>'
            f'<button type="button" class="sticky-btn sticky-nav-btn" data-action="next" '
            f'title="Next note" aria-label="Next note">{_ICONS["next"]}</button>'
            f'{edit_controls}'
            f'</div></div></div></article>'
        )
    return "".join(cards_html)


def _widget_script() -> str:
    icons_json = _safe_json(_ICONS)
    return f"""
<script>
(function() {{
    const root = document.getElementById('sticky-container');
    if (!root || root.dataset.stickyInit === '1') return;
    root.dataset.stickyInit = '1';
    const dataEl = root.querySelector('.sticky-data');
    if (!dataEl) return;
    let state;
    try {{
        state = JSON.parse(dataEl.textContent || '{{}}');
    }} catch (_err) {{
        return;
    }}
    const interactive = root.dataset.interactive === '1';
    const ICONS = {icons_json};
    let editingId = null;
    let editOriginal = '';
    let busy = false;

    function sendCmd(cmd, cb) {{
        if (!interactive || typeof pycmd !== 'function') {{
            if (cb) cb(null);
            return;
        }}
        try {{
            pycmd(cmd, function(res) {{
                if (typeof res === 'string') {{
                    try {{ res = JSON.parse(res); }} catch (_e) {{ res = null; }}
                }}
                if (cb) cb(res || null);
            }});
        }} catch (_err) {{
            if (cb) cb(null);
        }}
    }}

    function findCardById(noteId) {{
        return Array.prototype.find.call(
            root.querySelectorAll('.sticky-card'),
            function(c) {{ return c.getAttribute('data-note-id') === noteId; }}
        ) || null;
    }}

    function updateDepth() {{
        const total = state.notes.length;
        const depth = Math.min(Math.max(total - 1, 0), 2);
        root.setAttribute('data-stack-depth', String(depth));
        if (total > 1) root.setAttribute('tabindex', '0');
        else root.removeAttribute('tabindex');
    }}

    function applyCardStyle(card, note) {{
        card.style.setProperty('--sticky-bg', note.bg_rgba);
        card.style.setProperty('--sticky-ink', note.ink);
        card.style.setProperty('--sticky-font', note.font_family);
        card.style.setProperty('--sticky-font-size', note.font_size);
        card.style.setProperty('--sticky-align', note.text_align);
    }}

    function buildPager(idx, total) {{
        if (total <= 5) {{
            const frag = document.createDocumentFragment();
            for (let d = 0; d < total; d++) {{
                const dot = document.createElement('button');
                dot.type = 'button';
                dot.className = 'sticky-dot' + (d === idx ? ' is-active' : '');
                dot.setAttribute('data-action', 'goto');
                dot.setAttribute('data-index', String(d));
                dot.setAttribute('aria-label', 'Note ' + (d + 1) + ' of ' + total);
                dot.setAttribute('aria-current', d === idx ? 'true' : 'false');
                frag.appendChild(dot);
            }}
            return frag;
        }}
        const counter = document.createElement('span');
        counter.className = 'sticky-counter';
        counter.setAttribute('aria-live', 'polite');
        counter.textContent = (idx + 1) + ' / ' + total;
        return counter;
    }}

    function buildCard(note, idx, total) {{
        const card = document.createElement('article');
        card.className = 'sticky-card';
        card.setAttribute('data-note-id', note.id);
        card.setAttribute('data-index', String(idx));
        applyCardStyle(card, note);

        const inner = document.createElement('div');
        inner.className = 'sticky-card-inner';

        const display = document.createElement('div');
        display.className = 'sticky-note-display' + (note.note_text ? '' : ' is-empty');
        display.setAttribute('data-placeholder', 'New note…');
        display.textContent = note.note_text || '';
        inner.appendChild(display);

        if (interactive) {{
            const editor = document.createElement('textarea');
            editor.className = 'sticky-note-editor';
            editor.placeholder = 'New note…';
            editor.setAttribute('aria-label', 'Sticky note text');
            editor.spellcheck = false;
            inner.appendChild(editor);
        }}

        const footer = document.createElement('div');
        footer.className = 'sticky-footer';
        const pager = document.createElement('div');
        pager.className = 'sticky-pager';
        pager.appendChild(buildPager(idx, total));
        footer.appendChild(pager);

        const actions = document.createElement('div');
        actions.className = 'sticky-actions';
        const specs = [
            ['sticky-nav-btn', 'prev', 'Previous note', ICONS.prev],
            ['sticky-nav-btn', 'next', 'Next note', ICONS.next],
        ];
        if (interactive) {{
            specs.push(
                ['sticky-edit-btn', 'edit', 'Edit note', ICONS.edit],
                ['sticky-add-btn', 'add', 'Add stacked note', ICONS.plus],
                ['sticky-delete-btn', 'delete', 'Delete note', ICONS.trash],
                ['sticky-done-btn', 'save', 'Save note', ICONS.check]
            );
        }}
        specs.forEach(function(spec) {{
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'sticky-btn ' + spec[0];
            btn.setAttribute('data-action', spec[1]);
            btn.setAttribute('title', spec[2]);
            btn.setAttribute('aria-label', spec[2]);
            btn.innerHTML = spec[3];
            if (spec[1] === 'delete' && total <= 1) btn.hidden = true;
            actions.appendChild(btn);
        }});
        footer.appendChild(actions);
        inner.appendChild(footer);
        card.appendChild(inner);
        return card;
    }}

    function syncPositions() {{
        const total = state.notes.length;
        updateDepth();
        const cards = root.querySelectorAll('.sticky-card');
        cards.forEach(function(card) {{
            const idx = Number(card.getAttribute('data-index'));
            const rel = (idx - state.active_index + total) % total;
            const pos = rel <= 2 ? String(rel) : 'hidden';
            card.setAttribute('data-pos', pos);
            if (rel === 0) card.removeAttribute('aria-hidden');
            else card.setAttribute('aria-hidden', 'true');
            const delBtn = card.querySelector('.sticky-delete-btn');
            if (delBtn) delBtn.hidden = total <= 1;
        }});
    }}

    function syncCardsSmoothly(nextState) {{
        const prevById = new Map();
        root.querySelectorAll('.sticky-card').forEach(function(card) {{
            prevById.set(card.getAttribute('data-note-id'), card);
        }});
        state = nextState;
        editingId = null;
        const total = state.notes.length;
        const keepIds = new Set();
        const newCards = [];
        state.notes.forEach(function(note, idx) {{
            keepIds.add(note.id);
            let card = prevById.get(note.id);
            if (card) {{
                card.setAttribute('data-index', String(idx));
                applyCardStyle(card, note);
                const display = card.querySelector('.sticky-note-display');
                if (display) {{
                    display.textContent = note.note_text || '';
                    display.classList.toggle('is-empty', !note.note_text);
                }}
                const pager = card.querySelector('.sticky-pager');
                if (pager) {{
                    pager.innerHTML = '';
                    pager.appendChild(buildPager(idx, total));
                }}
            }} else {{
                card = buildCard(note, idx, total);
                card.setAttribute('data-pos', 'hidden');
                root.appendChild(card);
                newCards.push(card);
            }}
        }});
        prevById.forEach(function(card, id) {{
            if (!keepIds.has(id)) {{
                card.setAttribute('data-pos', 'hidden');
                card.style.pointerEvents = 'none';
                setTimeout(function() {{ if (card.parentNode) card.remove(); }}, 260);
            }}
        }});
        if (newCards.length) {{
            requestAnimationFrame(function() {{
                requestAnimationFrame(syncPositions);
            }});
        }} else {{
            syncPositions();
        }}
    }}

    function rebuildFromState(nextState, editLast) {{
        state = nextState;
        editingId = null;
        root.querySelectorAll('.sticky-card').forEach(function(c) {{ c.remove(); }});
        const total = state.notes.length;
        state.notes.forEach(function(note, idx) {{
            root.appendChild(buildCard(note, idx, total));
        }});
        syncPositions();
        if (editLast && interactive) {{
            const active = state.notes[state.active_index];
            if (active) enterEdit(active.id);
        }}
    }}

    function selectIndex(nextIdx, persist) {{
        if (!state.notes.length || editingId) return;
        const total = state.notes.length;
        const wrapped = ((nextIdx % total) + total) % total;
        if (wrapped === state.active_index) return;
        state.active_index = wrapped;
        syncPositions();
        if (persist) sendCmd('bento_sticky:select:' + wrapped);
    }}

    function enterEdit(noteId) {{
        if (!interactive) return;
        const card = findCardById(noteId);
        const note = state.notes.find(function(n) {{ return n.id === noteId; }});
        if (!card || !note) return;
        const editor = card.querySelector('.sticky-note-editor');
        if (!editor) return;
        editingId = noteId;
        editOriginal = note.note_text || '';
        editor.value = editOriginal;
        card.classList.add('is-editing');
        editor.focus();
        const len = editor.value.length;
        editor.setSelectionRange(len, len);
    }}

    function finishEdit(save) {{
        if (!editingId) return;
        const noteId = editingId;
        const card = findCardById(noteId);
        const note = state.notes.find(function(n) {{ return n.id === noteId; }});
        editingId = null;
        if (!card || !note) return;
        const editor = card.querySelector('.sticky-note-editor');
        const display = card.querySelector('.sticky-note-display');
        const nextText = save && editor ? editor.value : editOriginal;
        card.classList.remove('is-editing');
        if (save && nextText !== note.note_text) {{
            note.note_text = nextText;
            if (display) {{
                display.textContent = nextText;
                display.classList.toggle('is-empty', !nextText);
            }}
            const payload = encodeURIComponent(JSON.stringify({{ id: noteId, note_text: nextText }}));
            sendCmd('bento_sticky:update:' + payload);
        }}
    }}

    root.addEventListener('click', function(ev) {{
        const btn = ev.target.closest('button[data-action]');
        if (btn) {{
            ev.stopPropagation();
            const action = btn.getAttribute('data-action');
            if (action === 'prev') selectIndex(state.active_index - 1, true);
            else if (action === 'next') selectIndex(state.active_index + 1, true);
            else if (action === 'goto') selectIndex(Number(btn.getAttribute('data-index')), true);
            else if (action === 'edit') {{
                const active = state.notes[state.active_index];
                if (active) enterEdit(active.id);
            }} else if (action === 'save') {{
                finishEdit(true);
            }} else if (action === 'add' && !busy) {{
                busy = true;
                sendCmd('bento_sticky:add', function(res) {{
                    busy = false;
                    if (res && res.ok && res.state) rebuildFromState(res.state, true);
                }});
            }} else if (action === 'delete' && !busy && state.notes.length > 1) {{
                const idToDelete = editingId || (state.notes[state.active_index] && state.notes[state.active_index].id);
                if (!idToDelete) return;
                busy = true;
                editingId = null;
                sendCmd('bento_sticky:delete:' + encodeURIComponent(idToDelete), function(res) {{
                    busy = false;
                    if (res && res.ok && res.state) rebuildFromState(res.state, false);
                }});
            }}
            return;
        }}
        const backCard = ev.target.closest('.sticky-card[data-pos="1"], .sticky-card[data-pos="2"]');
        if (backCard && !editingId) {{
            ev.stopPropagation();
            selectIndex(Number(backCard.getAttribute('data-index')), true);
        }}
    }});

    root.addEventListener('dblclick', function(ev) {{
        if (!interactive || editingId) return;
        const display = ev.target.closest('.sticky-note-display');
        if (!display) return;
        const active = state.notes[state.active_index];
        if (active) enterEdit(active.id);
    }});

    root.addEventListener('keydown', function(ev) {{
        if (editingId) {{
            ev.stopPropagation();
            if (ev.key === 'Escape') {{
                ev.preventDefault();
                finishEdit(false);
            }} else if (ev.key === 'Enter' && (ev.metaKey || ev.ctrlKey)) {{
                ev.preventDefault();
                finishEdit(true);
            }}
            return;
        }}
        if (state.notes.length <= 1) return;
        if (ev.key === 'ArrowRight') {{
            ev.preventDefault();
            selectIndex(state.active_index + 1, true);
        }} else if (ev.key === 'ArrowLeft') {{
            ev.preventDefault();
            selectIndex(state.active_index - 1, true);
        }}
    }});

    root.addEventListener('focusout', function(ev) {{
        if (!editingId) return;
        const editor = ev.target;
        if (!editor.classList || !editor.classList.contains('sticky-note-editor')) return;
        const next = ev.relatedTarget;
        if (next && root.contains(next) && next.closest('[data-action="delete"], [data-action="save"]')) return;
        finishEdit(true);
    }});

    if (!interactive) {{
        const onMessage = function(ev) {{
            if (ev.source !== window.parent) return;
            const data = ev.data;
            if (!data || typeof data !== 'object') return;
            if (data.type === 'onigiri-sticky-select' && typeof data.index === 'number') {{
                selectIndex(data.index, false);
            }} else if (data.type === 'onigiri-sticky-sync' && data.state && Array.isArray(data.state.notes)) {{
                syncCardsSmoothly(data.state);
            }}
        }};
        window.addEventListener('message', onMessage);
        window.addEventListener('pagehide', function() {{
            window.removeEventListener('message', onMessage);
        }}, {{ once: true }});
    }}
}})();
</script>
"""


def generate_html(config: dict, *, for_grid: bool = True) -> str:
    cfg = normalize_config(config)
    state = _client_state(cfg, for_grid=for_grid)
    depth = min(max(len(state["notes"]) - 1, 0), 2)
    interactive = "1" if for_grid else "0"
    cards = _render_cards_markup(state, interactive=for_grid)
    data_tag = f'<script type="application/json" class="sticky-data">{_safe_json(state)}</script>'
    tab_idx = ' tabindex="0"' if len(state["notes"]) > 1 else ""
    return (
        f'<div id="sticky-container" data-stack-depth="{depth}" data-interactive="{interactive}"'
        f' role="region" aria-label="Sticky notes"{tab_idx}>'
        f'{data_tag}{cards}</div>{_widget_script()}'
    )


def render_widget_html(row_span: int = 2, col_span: int = 1, conf: dict | None = None) -> str:
    cfg = get_config(conf)
    css = generate_css(cfg, for_grid=True)
    body = generate_html(cfg, for_grid=True)
    return f'<div id="sticky-wrapper"><style>{css}</style>{body}</div>'


def render_preview(config: dict, variant: str = "", theme: str = "light") -> dict:
    cfg = normalize_config(common.deep_merge(DEFAULT_CONFIG, config or {}))
    dark = theme == "dark"
    return {
        "body": f'<div id="sticky-wrapper">{generate_html(cfg, for_grid=False)}</div>',
        "css": generate_css(cfg, for_grid=False, is_dark=dark),
        "dark": dark,
        "wallpaper": common.main_menu_wallpaper(dark),
    }
