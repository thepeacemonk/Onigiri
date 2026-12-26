# fonts.py

import os
from aqt.qt import QFontDatabase

"""
Defines the font configurations available in the Onigiri settings.

Each font is defined with:
- name: The display name shown on the font card in the settings UI.
- family: The exact CSS font-family value to be used.
- file: The filename located in 'user_files/fonts/system_fonts/'. 
        Set to None for the default system font.
"""

# Allo Variable is the add-on's default typeface. The "system" font key
# resolves to this full stack (Allo Variable first, apple-system as fallback),
# so every surface that inherits the default renders Allo Variable once the
# @font-face / Qt fonts are registered. See register_default_font_qt() and
# default_font_face_css().
DEFAULT_FONT_FAMILY = "Allo Variable"
DEFAULT_FONT_FILE = "AlloVariable.ttf"
DEFAULT_FONT_SUBDIR = ("system_files", "fonts", "system_fonts")

ALLO_STACK = (
    "'Allo Variable', -apple-system, BlinkMacSystemFont, \"Segoe UI\", "
    "Roboto, Helvetica, Arial, sans-serif"
)

# Backward-compatible alias for any callers importing POPPINS_STACK.
POPPINS_STACK = ALLO_STACK

FONTS = {
    "system": {
        "name": "Allo Variable",
        "family": ALLO_STACK,
        "file": None,
    },
    "nunito": {
        "name": "Nunito",
        "family": "Nunito",
        "file": "Nunito.ttf",
    },
    "montserrat": {
        "name": "Montserrat",
        "family": "Montserrat",
        "file": "Montserrat.ttf",
    },
    "instrument_serif": {
        "name": "Instrument",
        "family": "Instrument Serif",
        "file": "Instrument.ttf",
    },
    # Keep the legacy key so saved SpaceMono selections now resolve to PaperMono.
    "space_mono": {
        "name": "PaperMono",
        "family": "Paper Mono",
        "file": "PaperMono-Regular.ttf",
    },
    "silkscreen": {
        "name": "Silkscreen",
        "family": "Silkscreen",
        "file": "Silkscreen.ttf",
    },
}

_USER_FONTS_CACHE = {}
_REGISTERED_FONTS = {}


def register_application_font(font_path: str) -> list:
    """Keep a single Qt registration for the current version of a font file."""
    if not font_path:
        return []
    abs_path = os.path.abspath(font_path)
    try:
        st = os.stat(abs_path)
    except OSError:
        return []
    signature = (st.st_mtime_ns, st.st_size)
    cached = _REGISTERED_FONTS.get(abs_path)
    if cached is not None and cached[0] == signature:
        return list(cached[2])
    _unregister_application_font(abs_path)
    font_id = QFontDatabase.addApplicationFont(abs_path)
    families = list(QFontDatabase.applicationFontFamilies(font_id)) if font_id != -1 else []
    if font_id != -1:
        _REGISTERED_FONTS[abs_path] = (signature, font_id, tuple(families))
    return families


def _unregister_application_font(abs_path: str) -> None:
    registered = _REGISTERED_FONTS.pop(abs_path, None)
    if registered is not None:
        QFontDatabase.removeApplicationFont(registered[1])


def _fonts_dir_signature(fonts_dir: str):
    try:
        entries = []
        for entry in os.scandir(fonts_dir):
            if not entry.name.lower().endswith((".ttf", ".otf", ".woff", ".woff2")):
                continue
            try:
                stat = entry.stat()
                entries.append((entry.name, stat.st_mtime_ns, stat.st_size))
            except OSError:
                entries.append((entry.name, 0, 0))
        return tuple(sorted(entries))
    except OSError:
        return ()


def load_user_fonts(addon_path: str) -> dict:
    """Scans for user-added fonts and returns a dictionary."""
    fonts_dir = os.path.join(addon_path, "user_files", "fonts")
    os.makedirs(fonts_dir, exist_ok=True)

    signature = _fonts_dir_signature(fonts_dir)
    cached = _USER_FONTS_CACHE.get(addon_path)
    if cached and cached[0] == signature:
        return cached[1].copy()
    if cached:
        removed_files = cached[1].keys() - {filename for filename, _, _ in signature}
        for filename in removed_files:
            _unregister_application_font(os.path.abspath(os.path.join(fonts_dir, filename)))

    user_fonts = {}
    for filename, _, _ in signature:
        font_path = os.path.join(fonts_dir, filename)
        font_families = register_application_font(font_path)
        if font_families:
            display_name = font_families[0]
            pretty_name = os.path.splitext(filename)[0].replace("_", " ").replace("-", " ").title()
            user_fonts[filename] = {
                "name": pretty_name,
                "family": display_name,
                "file": filename,
                "user": True,  # Flag to identify as a user-added font
            }
    _USER_FONTS_CACHE[addon_path] = (signature, user_fonts.copy())
    return user_fonts

def get_all_fonts(addon_path: str) -> dict:
    """Returns a merged dictionary of system and user fonts."""
    all_fonts = FONTS.copy()
    user_fonts = load_user_fonts(addon_path)
    all_fonts.update(user_fonts)
    return all_fonts


_DEFAULT_QT_REGISTERED = set()


def register_default_font_qt(addon_path: str) -> None:
    """Registers Allo Variable into Qt so 'Allo Variable' resolves in QSS.

    Idempotent per addon_path. Safe to call at profile open. Native dialogs
    that set font-family: 'Allo Variable' rely on this."""
    if addon_path in _DEFAULT_QT_REGISTERED:
        return
    path = os.path.join(addon_path, *DEFAULT_FONT_SUBDIR, DEFAULT_FONT_FILE)
    try:
        if register_application_font(path):
            _DEFAULT_QT_REGISTERED.add(addon_path)
    except Exception:
        pass


def default_font_face_css(addon_package: str) -> str:
    """Returns @font-face rule for Allo Variable (variable wght 100-900), for webview <style>.

    addon_package is the addon folder name (e.g. '1011095603')."""
    subdir = "/".join(DEFAULT_FONT_SUBDIR)
    url = f"/_addons/{addon_package}/{subdir}/{DEFAULT_FONT_FILE}"
    return (
        "@font-face {"
        f"font-family: '{DEFAULT_FONT_FAMILY}';"
        f"src: url('{url}') format('truetype');"
        "font-weight: 100 900;"
        "font-style: normal;"
        "font-display: swap;"
        "}"
    )


# Backward-compatible aliases.
register_poppins_qt = register_default_font_qt
poppins_font_face_css = default_font_face_css


def import_user_font(addon_path: str, source: str) -> str:
    """Copy a validated TTF into the persistent font library without replacing files."""
    import shutil

    filename = os.path.basename(source)
    stem, extension = os.path.splitext(filename)
    if extension.lower() != ".ttf":
        raise ValueError("Select a .ttf font file.")
    fonts_dir = os.path.join(addon_path, "user_files", "fonts")
    os.makedirs(fonts_dir, exist_ok=True)
    counter = 1
    while True:
        filename = stem + (f"_{counter}" if counter > 1 else "") + extension
        destination = os.path.join(fonts_dir, filename)
        try:
            output = open(destination, "xb")
            break
        except FileExistsError:
            counter += 1
    try:
        with output, open(source, "rb") as input_file:
            shutil.copyfileobj(input_file, output)
        if not register_application_font(destination):
            raise ValueError("This file could not be loaded as a font.")
    except Exception:
        _unregister_application_font(os.path.abspath(destination))
        try:
            os.remove(destination)
        except OSError:
            pass
        raise
    return filename
