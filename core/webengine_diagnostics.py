"""Small local-only termination record for otherwise unreported renderer exits."""

import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_MAX_LOG_BYTES = 64 * 1024


def _record(mw, surface, status, exit_code):
    # Normal renderer shutdowns are not crashes and must not generate noise.
    if getattr(status, "value", status) == 0:
        return
    try:
        from . import config
        import anki
        from aqt.qt import QT_VERSION_STR, PYQT_VERSION_STR

        try:
            conf = config.get_config_readonly()
        except Exception:
            conf = {}
        try:
            addon_version = json.loads((_ROOT / "manifest.json").read_text(encoding="utf-8")).get("version", "unknown")
        except (OSError, ValueError, AttributeError):
            addon_version = "unknown"
        record = {
            "time": datetime.now(timezone.utc).isoformat(),
            "event": "renderer_terminated",
            "surface": surface,
            "status": getattr(status, "name", str(status)),
            "exit_code": int(exit_code),
            "platform": sys.platform,
            "python": platform.python_version(),
            "anki": str(getattr(anki, "version", "unknown")),
            "onigiri": str(addon_version),
            "qt": QT_VERSION_STR,
            "pyqt": PYQT_VERSION_STR,
            "state": str(getattr(mw, "state", "")),
            "focus": bool(conf.get("hideNativeHeaderAndBottomBar", False)),
            "zen": bool(conf.get("maxHide", False)),
        }
        # Deliberately exclude URLs, card contents, deck/profile names and paths.
        path = _ROOT / "user_files" / "diagnostics" / "webengine.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size >= _MAX_LOG_BYTES:
            os.replace(path, path.with_name("webengine.log.1"))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")
    except Exception:
        # A read-only disk or a disappearing profile cannot disrupt the host.
        pass


def install(mw):
    """Watch existing pages without changing rendering or restarting a renderer."""
    surfaces = (
        ("main", getattr(mw, "web", None)),
        ("top", getattr(getattr(mw, "toolbar", None), "web", None)),
        ("bottom", getattr(mw, "bottomWeb", None)),
    )
    for label, web in surfaces:
        try:
            page = web.page() if web is not None else None
            if page is None or getattr(page, "_onigiri_termination_hook", None):
                continue
            def terminated(status, exit_code, surface=label):
                _record(mw, surface, status, exit_code)
            page.renderProcessTerminated.connect(terminated)
            page._onigiri_termination_hook = terminated
        except (AttributeError, RuntimeError):
            pass  # Alternate hosts can provide a page without this Qt signal.
