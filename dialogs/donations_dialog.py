import os

from aqt import mw, utils
from aqt.qt import QVBoxLayout, QTimer
from aqt.webview import AnkiWebView

from ..core.translations import tr, render_html_strings, web_direction_script
from .info_dialog import CenteredInfoDialog, effective_info_theme


class DonationsDialog(CenteredInfoDialog):
    """A pop-up webview that shows Onigiri donation channels."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("donations_title", "Donations"))
        self.setMinimumSize(640, 760)
        self.setMaximumSize(760, 820)
        self.setModal(True)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        self.web = AnkiWebView(self)
        layout.addWidget(self.web)

        addon_package = mw.addonManager.addonFromModule(__name__)
        html_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web", "donations.html")
        with open(html_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        html_content = html_content.replace("%%ADDON_PACKAGE%%", addon_package)
        html_content = html_content.replace("%%THEME%%", effective_info_theme())
        html_content = render_html_strings(html_content)
        self._cleaned_up = False
        self.web.stdHtml(html_content, head=web_direction_script())
        self.web.set_bridge_command(self._on_bridge_cmd, self)
        self.finished.connect(self._cleanup)

    def _cleanup(self, *_args):
        global _donations_dialog
        if self._cleaned_up:
            return
        self._cleaned_up = True
        if _donations_dialog is self:
            _donations_dialog = None
        web = getattr(self, "web", None)
        if web is not None:
            try:
                web.cleanup()
            except Exception:
                pass
        try:
            self.deleteLater()
        except Exception:
            pass

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)

    def _on_bridge_cmd(self, cmd: str):
        if cmd.startswith("open_link:"):
            url = cmd.split(":", 1)[1]
            utils.openLink(url)
        elif cmd == "close":
            QTimer.singleShot(0, self.accept)


_donations_dialog: DonationsDialog = None


def show_donations_dialog():
    """Creates and shows the donations dialog."""
    global _donations_dialog
    if _donations_dialog:
        try:
            _donations_dialog.close()
        except RuntimeError:
            _donations_dialog = None

    _donations_dialog = DonationsDialog(mw)
    _donations_dialog.show()
