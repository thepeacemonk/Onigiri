"""Oneko WebView lifecycle, review reactions, and coalesced progress saves."""

import json
import math
import random
import time
import weakref
from collections import deque

from aqt import gui_hooks, mw
from aqt.qt import QTimer

from ...core import config
from ...core.translations import tr
from .preferences import ASSET_DIR, birthday_month_day, sanitize

_FOLDER = ASSET_DIR.removeprefix("web/")
_STOP_SCRIPT = "window.__onigiriOnekoRequest = null; window.OnigiriOnekoController?.sync(null);"
_STATES = {"deckBrowser": "deck_browser", "overview": "overview", "review": "reviewer"}
_CONTEXTS = {"DeckBrowser": "deck_browser", "Overview": "overview", "Reviewer": "reviewer"}
_OTHER_CONTEXTS = {"Editor", "AddCards", "Browser", "Previewer", "CardPreviewer", "EditCurrent"}
_OTHER_ROUTES = {
    "graphs", "statistics", "deck-options", "import", "export",
    "image-occlusion", "change-notetype",
}
_OTHER_VIEWS = weakref.WeakKeyDictionary()
_pending = {}
_save_timer = None
_profile_serial = 0
_dock = None
_review = {"streak": 0, "wrong": 0, "last": 0.0}
_recent_lines = deque(maxlen=8)
_last_raw = None
_last_clean = None


def preferences(conf=None):
    """Read the profile's Oneko data without copying the full Onigiri config."""
    global _last_raw, _last_clean
    conf = config.get_config_readonly() if conf is None else conf
    raw = conf.get("oneko")
    if _last_clean is None or raw is not _last_raw:
        _last_raw = raw
        _last_clean = sanitize(raw if isinstance(raw, dict) else {"enabled": False})
    return {**_last_clean, **_pending, "birthday": birthday_month_day(conf.get("userBirthday"))}


def _enabled(prefs, screen):
    return prefs["enabled"] and prefs[f"show_in_{screen}"]


def _main_web():
    return getattr(mw, "web", None)


def _bottom_web():
    web = getattr(mw, "bottomWeb", None)
    return web if web is not None and web.isVisible() and web.height() >= 20 else None


def _eval(web, source):
    if web is not None:
        try:
            web.eval(source)
        except RuntimeError:
            # Anki can destroy a native view while its Python wrapper is alive.
            pass


def _assets():
    from ... import versioned_web_asset, web_assets_root

    return (
        versioned_web_asset(f"{_FOLDER}/controller.js"),
        versioned_web_asset(f"{_FOLDER}/oneko-engine.js"),
        f"{web_assets_root}/{_FOLDER}/",
    )


def _js(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).replace("</", "<\\/")


def _sync_script(prefs=None, *, screen="", dock=None, widget=False):
    if prefs is None:
        return _STOP_SCRIPT
    controller, engine, asset_base = _assets()
    live = not (prefs["paused"] or prefs["hidden"])
    payload = {
        "prefs": {
            **prefs,
            "assetBase": asset_base,
            "soundBase": asset_base + "cat-sounds/",
            "storageKey": "onigiri:oneko:" + str(mw.pm.name),
            "petLabel": tr("oneko_pet", "Pet"),
            "contextThoughts": _context_lines(screen) if prefs["anki_dialogs"] else [],
            "soundClips": prefs["soundClips"] if live and prefs["meow"] else {},
        },
        "engine": engine,
        "profile": _profile_serial,
        "dock": dock,
        "widget": widget,
        "screen": screen,
    }
    if widget:
        from .widget import BED_KEYS, _pixel_bed_svg

        payload["bed"] = {
            "key": "|".join(prefs[key] for key in BED_KEYS),
            "svg": _pixel_bed_svg(prefs),
        }
    # A disable or another settings change can arrive while the script loads.
    # Both load callbacks read the latest request, regardless of arrival order.
    return f"""
    (() => {{
      window.__onigiriOnekoRequest = {_js(payload)};
      if (window.OnigiriOnekoController) {{
        window.OnigiriOnekoController.sync(window.__onigiriOnekoRequest);
        return;
      }}
      if (document.querySelector('script[data-onigiri-oneko-controller]')) return;
      const script = document.createElement('script');
      script.src = {_js(controller)};
      script.dataset.onigiriOnekoController = '';
      script.addEventListener('error', () => script.remove(), {{once: true}});
      document.head.appendChild(script);
    }})();
    """


def _context_lines(screen):
    key = {
        "deck_browser": "oneko_line_decks",
        "overview": "oneko_line_overview",
        "reviewer": "oneko_line_review",
    }.get(screen)
    return [tr(key)] if key else []


def _screen_script(prefs, screen):
    live = not (prefs["hidden"] or prefs["paused"])
    roam = live and prefs["roam_mode"] == "screen" and _enabled(prefs, screen)
    widget = screen == "deck_browser" and prefs["enabled"] and _bed_in_grid()
    if widget or roam:
        return _sync_script(prefs, screen=screen, widget=widget)
    return _sync_script()


def _inject_content(content, context):
    if getattr(mw, "col", None) is None:
        return
    raw = config.get_config_readonly().get("oneko")
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return
    name = type(context).__name__
    if _dock and name in {"BottomBar", "ReviewerBottomBar"}:
        prefs = preferences()
        if (getattr(mw, "state", "") == "review" and _enabled(prefs, "reviewer")
                and prefs["roam_mode"] == "screen" and not prefs["paused"] and not prefs["hidden"]):
            content.body += f"<script>{_sync_script(prefs, screen='reviewer', dock=_dock)}</script>"
        return
    if name not in _CONTEXTS and name not in _OTHER_CONTEXTS:
        return
    screen = _CONTEXTS.get(name, "other_screens")
    if _dock and screen == "reviewer":
        return
    prefs = preferences()
    if screen == "other_screens":
        web = getattr(context, "web", None) or getattr(context, "_web", None)
        if web is not None and web is not _main_web():
            _OTHER_VIEWS[web] = screen
    script = _screen_script(prefs, screen)
    if script != _STOP_SCRIPT:
        content.body += f"<script>{script}</script>"


def _inject_dynamic(web):
    if getattr(mw, "col", None) is None:
        return
    raw = config.get_config_readonly().get("oneko")
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return
    url = web.page().url()
    # Only Anki's service routes. Embedded browser pages may also run this hook.
    if url.host() not in {"127.0.0.1", "localhost", "::1"}:
        return
    route = url.path().strip("/").split("/")[0]
    if route == "congrats":
        screen = "overview"
    elif route in _OTHER_ROUTES:
        screen = "other_screens"
    else:
        return
    if web is not _main_web():
        _OTHER_VIEWS[web] = screen
    _eval(web, _screen_script(preferences(), screen))


def _bed_in_grid(conf=None):
    conf = config.get_config_readonly() if conf is None else conf
    return "oneko" in (conf.get("onigiriWidgetLayout", {}).get("grid") or {})


def refresh(conf=None):
    global _dock
    if getattr(mw, "col", None) is None:
        return
    prefs = preferences(conf)
    screen = _STATES.get(getattr(mw, "state", ""))
    bottom = _bottom_web() if _dock else None
    if _dock and (not bottom or screen != "reviewer" or not _enabled(prefs, screen)
                  or prefs["roam_mode"] != "screen" or prefs["paused"] or prefs["hidden"]):
        _eval(getattr(mw, "bottomWeb", None), _sync_script())
        _dock = None
    if _dock:
        _eval(_main_web(), _sync_script())
        _eval(bottom, _sync_script(prefs, screen=screen, dock=_dock))
    elif screen:
        _eval(_main_web(), _screen_script(prefs, screen))
    for web, other_screen in list(_OTHER_VIEWS.items()):
        _eval(web, _screen_script(prefs, other_screen))


def _queue_progress(**values):
    global _save_timer
    cfg = config.get_config_readonly().get("oneko") or {}
    for key, val in values.items():
        if _pending.get(key, cfg.get(key)) != val:
            _pending[key] = val
    if not _pending:
        return
    if _save_timer is None:
        _save_timer = QTimer(mw)
        _save_timer.setSingleShot(True)
        _save_timer.timeout.connect(_save_progress)
    _save_timer.start(850)


def _save_progress():
    if not _pending or getattr(mw, "col", None) is None:
        return
    current = config.get_config()
    prefs = current.get("oneko")
    if not isinstance(prefs, dict):
        prefs = {"enabled": False}
        current["oneko"] = prefs
    prefs.update(_pending)
    if config.write_config(current):
        _pending.clear()


def _profile_close():
    global _dock, _profile_serial, _last_raw, _last_clean
    if _save_timer:
        _save_timer.stop()
    _save_progress()
    _pending.clear()
    _profile_serial += 1
    _dock = None
    _last_raw = _last_clean = None
    _reset_review()
    for web in (_main_web(), getattr(mw, "bottomWeb", None), *list(_OTHER_VIEWS)):
        _eval(web, _sync_script())
    _OTHER_VIEWS.clear()


def _reset_review():
    _review.update(streak=0, wrong=0, last=0.0)
    _recent_lines.clear()


def _end_review(*_args):
    global _dock
    if _dock:
        _eval(getattr(mw, "bottomWeb", None), _sync_script())
        _dock = None
    _reset_review()


def _review_answer(reviewer, _card, ease):
    raw = config.get_config_readonly().get("oneko")
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return
    prefs = preferences()
    if (not _enabled(prefs, "reviewer") or prefs["hidden"] or prefs["paused"]
            or prefs["roam_mode"] != "screen" or not prefs["bubbleEnabled"] or not prefs["anki_dialogs"]):
        return
    wrong = ease == 1
    _review["streak"] = 0 if wrong else _review["streak"] + 1
    _review["wrong"] = _review["wrong"] + 1 if wrong else 0
    now = time.monotonic()
    streak = _review["streak"]
    if streak in {3, 5, 10, 15, 20, 30, 50, 75, 100}:
        message = tr("oneko_reaction_streak").format(count=streak)
    elif wrong and (now - _review["last"] >= 2 or _review["wrong"] == 1):
        message = tr("oneko_reaction_retry")
    elif not wrong and now - _review["last"] >= 6 and random.random() <= .30:
        message = tr({2: "oneko_reaction_hard", 4: "oneko_reaction_easy"}.get(ease, "oneko_reaction_good"))
    else:
        return
    if message in _recent_lines and now - _review["last"] < 10:
        return
    _recent_lines.append(message)
    _review["last"] = now
    data = {"kind": "wrong" if wrong else "right", "message": message}
    web = _bottom_web() if _dock else reviewer.web
    _eval(web, f"window.OnigiriOneko?.reactToReview({_js(data)});")


def _command(handled, message, _context):
    global _dock
    if handled[0] or not message.startswith("onigiri-oneko:"):
        return handled
    pieces = message.split(":")
    if len(pieces) < 3 or pieces[1] != str(_profile_serial) or getattr(mw, "col", None) is None:
        return True, None
    action, *args = pieces[2:]
    if action == "settings":
        from ...settings_web import open_settings

        open_settings("oneko")
        return True, None
    prefs = preferences()
    if not prefs["enabled"]:
        return True, None
    if action == "pet" and prefs["affection"]:
        count = min(999999, prefs["affectionCount"] + 1)
        _queue_progress(affectionCount=count)
        return True, count
    if action == "wake" and prefs["paused"]:
        _queue_progress(paused=False, resting_in_bed=False)
        _save_progress()
        refresh()
        return True, None
    if action == "rest" and len(args) == 1:
        _queue_progress(resting_in_bed=args[0] == "1")
    elif action in {"dock", "move"} and len(args) == 2:
        if (getattr(mw, "state", "") != "review" or not _bottom_web()
                or prefs["roam_mode"] != "screen" or not _enabled(prefs, "reviewer")
                or prefs["hidden"] or prefs["paused"]):
            return True, None
        try:
            x, y = (float(part) for part in args)
        except (ValueError, OverflowError):
            return True, None
        if not (math.isfinite(x) and math.isfinite(y)):
            return True, None
        _dock = {"x": max(.02, min(.98, x)), "y": max(4, min(150, y))}
        if action == "dock":
            _queue_progress(resting_in_bed=False)
            refresh()
    elif action == "undock" and _dock:
        _eval(getattr(mw, "bottomWeb", None), _sync_script())
        _dock = None
        refresh()
    return True, None


def register():
    gui_hooks.webview_will_set_content.append(_inject_content)
    if hasattr(gui_hooks, "webview_did_inject_style_into_page"):
        gui_hooks.webview_did_inject_style_into_page.append(_inject_dynamic)
    gui_hooks.webview_did_receive_js_message.append(_command)
    gui_hooks.reviewer_did_answer_card.append(_review_answer)
    gui_hooks.reviewer_will_end.append(_end_review)
    gui_hooks.profile_will_close.append(_profile_close)
