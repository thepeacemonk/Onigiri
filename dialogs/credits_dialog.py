import os
from aqt import mw, utils
from aqt.qt import QVBoxLayout, QTimer
from aqt.webview import AnkiWebView

from ..core.translations import tr, render_html_strings, web_direction_script
from .info_dialog import CenteredInfoDialog, effective_info_theme

class CreditsDialog(CenteredInfoDialog):
    """
    A pop-up dialog that shows the Credits and Acknowledgements.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("credits_title"))
        self.setMinimumSize(600, 500)
        self.setMaximumSize(700, 600)
        self.setModal(True)

        # Main layout
        vbox = QVBoxLayout()
        vbox.setContentsMargins(0, 0, 0, 0)
        self.setLayout(vbox)

        # Webview for the content
        self.web = AnkiWebView(self)
        vbox.addWidget(self.web)

        addon_package = mw.addonManager.addonFromModule(__name__)

        # Load the HTML content from the file
        html_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web", "credits.html")
        with open(html_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        # Replace placeholders
        html_content = html_content.replace("%%ADDON_PACKAGE%%", addon_package)
        html_content = html_content.replace("%%THEME%%", effective_info_theme())
        html_content = render_html_strings(html_content)

        self._cleaned_up = False
        self.web.stdHtml(html_content, head=web_direction_script())
        self.web.set_bridge_command(self._on_bridge_cmd, self)
        self.finished.connect(self._cleanup)

    def _cleanup(self, *_args):
        global _credits_dialog
        if self._cleaned_up:
            return
        self._cleaned_up = True
        if _credits_dialog is self:
            _credits_dialog = None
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
        """Handles commands sent from the webview's JavaScript."""
        if cmd.startswith("open_link:"):
            url = cmd.split(":", 1)[1]
            utils.openLink(url)
        elif cmd == "close":
            QTimer.singleShot(0, self.accept)

_credits_dialog: CreditsDialog = None

def show_credits_dialog():
    """Creates and shows the credits dialog."""
    global _credits_dialog
    if _credits_dialog:
        try:
            _credits_dialog.close()
        except RuntimeError:
            _credits_dialog = None

    _credits_dialog = CreditsDialog(mw)
    _credits_dialog.show()
