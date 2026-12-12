"""Hold shortcut (Shift+S for 3s) for Onigiri settings without a global QApplication eventFilter."""

from aqt import mw
from aqt.qt import QEvent, QObject, Qt, QTimer


class SettingsHoldShortcut(QObject):
    """Watches only the currently focused widget inside `mw` rather than installing
    an eventFilter on `QApplication` (which would force every mouse move, paint,
    and timer event across all of Anki through Python)."""

    def __init__(self, parent):
        super().__init__(parent)
        self._held = False
        self._watched = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(3000)
        self._timer.timeout.connect(self._open_settings)

    def attach(self):
        app = getattr(mw, "app", None)
        if app is None:
            return
        try:
            app.focusChanged.connect(self._on_focus_changed)
        except Exception:
            pass
        try:
            app.applicationStateChanged.connect(self._on_app_state_changed)
        except Exception:
            pass
        try:
            self._watch(app.focusWidget())
        except Exception:
            pass

    def _watch(self, widget):
        prev = self._watched
        if prev is widget:
            return
        if prev is not None:
            try:
                prev.removeEventFilter(self)
            except RuntimeError:
                pass
            self._watched = None
        if widget is not None:
            try:
                if widget.window() is mw:
                    widget.installEventFilter(self)
                    self._watched = widget
            except RuntimeError:
                pass

    def _on_focus_changed(self, _old, now):
        self._cancel()
        self._watch(now)

    def _on_app_state_changed(self, state):
        if state != Qt.ApplicationState.ApplicationActive:
            self._cancel()

    def _cancel(self):
        self._held = False
        self._timer.stop()

    def _open_settings(self):
        if self._held and mw.col is not None:
            from ..api.bento import open_settings

            self._held = False
            open_settings()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.FocusOut:
            self._cancel()
            return False
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return False
        # Qt emits synthetic releases/presses while a key repeats.
        if event.isAutoRepeat():
            return False
        key = event.key()
        if kind == QEvent.Type.KeyRelease:
            if key in (Qt.Key.Key_S, Qt.Key.Key_Shift):
                self._cancel()
        elif key == Qt.Key.Key_S and event.modifiers() == Qt.KeyboardModifier.ShiftModifier:
            if not self._held:
                self._held = True
                self._timer.start()
        elif key != Qt.Key.Key_Shift:
            self._cancel()
        return False


def install_settings_shortcut():
    """Keep one focus-scoped filter alive for the lifetime of the Anki main window."""
    if getattr(mw, "_onigiri_settings_hold_shortcut", None) is None:
        shortcut = SettingsHoldShortcut(mw)
        shortcut.attach()
        mw._onigiri_settings_hold_shortcut = shortcut
