"""Anki Design — keep embeds in place while the Cmd-K palette is up.

The palette is rendered in mw.web's DOM, and the embeds (Add/Browse/Stats/
Settings) are Qt frames overlaid on top of mw.web. Opening the palette while
an embed is up would normally leave the palette invisible behind the embed —
the original workaround (tearing the embed down) is what produced the
"switches to the decks page" complaint.

This module avoids the destroy/recreate and avoids the abrupt visual
swap that comes with just hiding the embed:

  1. Inject a stylesheet into mw.web that hides every body child except
     the sidebar and the palette, AND hides `body::before` (which carries
     the addon's `--rf-glow` radial gradient — a yellow blob at the top
     in light mode).
  2. Snapshot the embed (QWidget.grab() works on QWebEngineView via the
     backing store) and display the snapshot as a QLabel above the
     embed. Hide the embed underneath the snapshot.
  3. Fade the snapshot QLabel from opacity 1 → 0 over ~240ms while the
     palette springs in via its existing CSS animation. The user sees a
     smooth cross-fade from embed to paper-bg + palette, instead of
     an instant snap.
  4. On close: snapshot the (hidden) embed again, fade the snapshot from
     0 → 1, then swap to the real embed and strip the hide-content CSS.

QGraphicsOpacityEffect applied directly to the embed's QFrame would be
simpler, but the embed contains a QWebEngineView whose GPU-composited
surface doesn't honour QGraphicsEffect on macOS Qt6 — the chrome would
fade while the webview area stayed opaque, an ugly visual glitch. The
QLabel-pixmap approach sidesteps that entirely: a QLabel is plain Qt
and accepts opacity effects without surprises.
"""

from __future__ import annotations

import json
from typing import List

from aqt import mw
from aqt.qt import (
    QEasingCurve,
    QGraphicsOpacityEffect,
    QLabel,
    QPropertyAnimation,
    Qt,
    QTimer,
)


# Embed overlays that we hid when the palette opened (in stack order;
# in practice only one embed is ever up at a time).
_hidden: List = []

# Whether the hide-content CSS is currently injected into mw.web.
_css_active: bool = False

# Active QPropertyAnimations kept alive while running (Qt will GC them
# otherwise and the fade stops mid-way).
_animations: list = []

# Cross-fade duration. Matches the modal entrance long enough to feel
# continuous, short enough to stay snappy.
_FADE_MS = 280


def _embed_modules() -> List[str]:
    return ["addcard_embed", "browse_embed", "stats_embed", "settings_embed"]


def _start_fade(snap: QLabel, start: float, end: float, on_done=None) -> None:
    """Animate a QLabel's opacity from `start` to `end` over _FADE_MS,
    calling `on_done` when finished."""
    effect = QGraphicsOpacityEffect(snap)
    snap.setGraphicsEffect(effect)
    effect.setOpacity(start)
    anim = QPropertyAnimation(effect, b"opacity", snap)
    anim.setDuration(_FADE_MS)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _cleanup():
        try:
            _animations.remove(anim)
        except ValueError:
            pass
        if on_done is not None:
            try:
                on_done()
            except Exception:
                pass

    anim.finished.connect(_cleanup)
    _animations.append(anim)
    anim.start()


# Generation counter so rapid close->reopen never lets a stale close callback
# strip #ba-cmdk-overlay-mode while the palette is open.
_generation: int = 0


def _hide_embeds_with_fade() -> None:
    """Hide visible inline embeds so cmdk in mw.web can take focus without a
    heavy synchronous Retina `overlay.grab()` GPU readback."""
    for mod_name in _embed_modules():
        try:
            import sys as _sys
            mod = _sys.modules.get(f"{__package__}.{mod_name}")
            if mod is None:
                continue
            st = getattr(mod, "_state", None)
            if not isinstance(st, dict):
                continue
            overlay = st.get("overlay")
            if overlay is None or not overlay.isVisible():
                continue
            overlay.hide()
            if overlay not in _hidden:
                _hidden.append(overlay)
        except Exception:
            continue


def _show_embeds_with_fade() -> None:
    """Restore previously hidden inline embeds without a GPU readback."""
    while _hidden:
        overlay = _hidden.pop()
        try:
            overlay.show()
            overlay.raise_()
        except RuntimeError:
            # Embed was destroyed (e.g. action torn it down). Nothing to do.
            pass
        except Exception:
            pass


# CSS injected into mw.web while the palette is open. Two rules:
#   1. Hide body's direct children except the sidebar and palette so
#      mw.web reads as a blank paper page once the embed is hidden.
#   2. Hide `body::before`, which paints the addon's --rf-glow radial
#      gradient over the whole viewport (visible as a big yellow blob
#      at the top in light mode). Pseudo-elements aren't matched by
#      the first rule's `body > *` selector, hence the separate
#      `display:none`.
# visibility (not display) on body children so the layout isn't reflowed.
_INJECT_CSS_JS = (
    "(function(){if(document.getElementById('ba-cmdk-overlay-mode'))return true;"
    "var s=document.createElement('style');s.id='ba-cmdk-overlay-mode';"
    "s.textContent='body>*:not(.ba-side):not(.ba-cmdk-back)"
    "{visibility:hidden !important;}"
    "body::before{display:none !important;}';"
    "document.head.appendChild(s);return true;})();"
)

_REMOVE_CSS_JS = (
    "(function(){var s=document.getElementById('ba-cmdk-overlay-mode');"
    "if(s)s.remove();})();"
)


def open(initial: str = "") -> None:
    """Inject the hide-content CSS, hide any open embed, then open the palette."""
    global _css_active, _generation
    target = getattr(mw, "web", None)
    if target is None:
        return

    _generation += 1
    gen = _generation

    palette_js = (
        "if (window.__baCmdkOpen) window.__baCmdkOpen("
        + json.dumps(initial or "") + ");"
    )

    def _continue() -> None:
        if gen != _generation:
            return
        _hide_embeds_with_fade()
        try:
            target.eval(palette_js)
        except Exception:
            pass

    def _on_inject(_r) -> None:
        global _css_active
        if gen != _generation:
            return
        _css_active = True
        _continue()

    try:
        target.evalWithCallback(_INJECT_CSS_JS, _on_inject)
    except Exception:
        # No callback support — synchronous inject (may show 1-frame flash).
        try:
            target.eval(_INJECT_CSS_JS)
        except Exception:
            pass
        _css_active = True
        _continue()


def close() -> None:
    """Restore hidden embeds and strip the hide-content CSS cleanly."""
    global _css_active, _generation
    _generation += 1
    gen = _generation
    _show_embeds_with_fade()
    if not _css_active:
        return
    target = getattr(mw, "web", None)
    if target is None:
        _css_active = False
        return
    QTimer.singleShot(60, lambda g=gen, t=target: _strip_css(t, g))


def _strip_css(target, gen: int = -1) -> None:
    global _css_active
    if gen != -1 and gen != _generation:
        return
    try:
        target.eval(_REMOVE_CSS_JS)
    except Exception:
        pass
    _css_active = False


def webview():
    """For symmetry with the earlier AnkiWebView-backed version: no
    dedicated webview exists in this implementation, so cmdk.py's
    `_push_results` correctly skips it."""
    return None


def is_visible() -> bool:
    return bool(_hidden) or _css_active
