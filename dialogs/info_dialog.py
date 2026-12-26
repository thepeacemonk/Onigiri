"""Window positioning and theme detection for Onigiri information dialogs."""

from aqt.qt import QApplication, QDialog, QTimer


def effective_info_theme() -> str:
    """Return 'dark' or 'light' matching Onigiri's effective theme mode."""
    try:
        from ..core import config

        return "dark" if config.effective_night_mode() else "light"
    except Exception:
        try:
            from aqt.theme import theme_manager

            return "dark" if theme_manager.night_mode else "light"
        except Exception:
            return "light"


class CenteredInfoDialog(QDialog):
    def showEvent(self, event):
        super().showEvent(event)
        self._center_on_screen()
        # Recalculate once the native window frame has been laid out.
        QTimer.singleShot(0, self._center_on_screen)

    def _center_on_screen(self):
        if not self.isVisible():
            return
        parent = self.parentWidget()
        screen = (parent.screen() if parent is not None else self.screen())
        screen = screen or QApplication.primaryScreen()
        if screen is None:
            return
        frame = self.frameGeometry()
        available = screen.availableGeometry()
        self.move(
            available.x() + (available.width() - frame.width()) // 2,
            available.y() + (available.height() - frame.height()) // 2,
        )
