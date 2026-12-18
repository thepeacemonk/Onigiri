"""Platform checks for Kioku's replacements for desktop Qt WebEngine."""

import sys


def uses_kioku_webviews() -> bool:
    # Native Kioku is the Anki desktop host on these phone platforms.
    # Termux and the streamed desktop use the regular Linux Qt WebEngine.
    return sys.platform in ("ios", "android") or (
        sys.platform == "emscripten" and "kioku.webengine" in sys.modules
    )
