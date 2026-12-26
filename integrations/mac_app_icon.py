"""Cross-platform: swap and customize Anki's application icon on macOS, Windows, and Linux.

On macOS, uses libobjc through ctypes (matching integrations/mac_titlebar.py) so
it has zero third-party dependencies and updates the Dock and Cmd+Tab switcher
instantaneously:

    [[NSApplication sharedApplication] setApplicationIconImage:nsImage]

On Windows and Linux, updates the running Qt application icon and top-level
windows via QApplication.setWindowIcon() / QWidget.setWindowIcon() with a crisp
multi-size QIcon.

Supports:
  - "default"       : restores Anki's original app/bundle icon
  - 8 built-in presets (4 Onigiri + 4 recreated Anki designs)
  - "custom_colors" : live vector icon (Onigiri, Anki Classic, or Anki Outline)
                      with user-chosen background and icon colors, rasterized
                      into a 824x824-in-1024x1024 squircle grid via Qt
  - "custom_image"  : user-uploaded image (PNG/JPG/WebP/SVG/ICO/ICNS) framed
                      inside a squircle or applied as-is

When `macAppIconPersist` is enabled:
  - macOS   : applies the icon to Anki.app via Finder's native custom-icon API
              (`NSWorkspace.setIcon:forFile:options:`), preserving code signature.
  - Windows : encodes a multi-size .ico and updates writable Anki shortcuts
              (Desktop, Start Menu, pinned Taskbar) with backup/restore state.
  - Linux   : copies the icon to ~/.local/share/icons/ and writes/updates the
              user's .desktop entry in ~/.local/share/applications/ (also used
              by Wayland compositors and launchers).
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import weakref

_ADDON_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ICONS_DIR = os.path.join(_ADDON_ROOT, "system_files", "mac_app_icons")
_USER_ICONS_DIR = os.path.join(_ADDON_ROOT, "user_files", "mac_app_icon")
_RENDERED_PNG_NAME = "_rendered_dock_icon.png"
_RENDERED_ICO_NAME = "_rendered_app_icon.ico"
_PREVIEW_PNG_NAME = "_upload_preview.png"
_PERSIST_STATE_NAME = "_persist_state.json"
_LINUX_ICON_FILENAME = "onigiri-anki-icon.png"

DEFAULT_ICON_ID = "default"
CUSTOM_COLORS_ID = "custom_colors"
CUSTOM_IMAGE_ID = "custom_image"

ALLOWED_UPLOAD_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".icns"})
_INTERNAL_USER_FILES = frozenset(
    {_RENDERED_PNG_NAME, _RENDERED_ICO_NAME, _PREVIEW_PNG_NAME, _PERSIST_STATE_NAME}
)
_QT_ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
_WIN_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
VALID_SHAPES = frozenset({"onigiri", "anki_solid", "anki_outline"})
VALID_IMAGE_FITS = frozenset({"squircle_cover", "squircle_contain", "raw"})

CUSTOM_DEFAULTS = {
    "shape": "onigiri",
    "bg_color": "#33AEBF",
    "primary_color": "#FBF5F7",
    "secondary_color": "#123034",
    "accent_color": "#28A4F8",
    "image_file": "",
    "image_fit": "squircle_cover",
    "image_bg_color": "#FFFFFF",
}

ICON_DEFINITIONS = (
    # Onigiri (4 plain-background designs derived from onigiri_mini_logo.svg)
    {
        "id": "onigiri_light",
        "group": "onigiri",
        "label_key": "mac_app_icon_light",
        "label_fallback": "Light",
    },
    {
        "id": "onigiri_dark",
        "group": "onigiri",
        "label_key": "mac_app_icon_dark",
        "label_fallback": "Dark",
    },
    {
        "id": "onigiri_teal",
        "group": "onigiri",
        "label_key": "mac_app_icon_teal",
        "label_fallback": "Teal",
    },
    {
        "id": "onigiri_sakura",
        "group": "onigiri",
        "label_key": "mac_app_icon_sakura",
        "label_fallback": "Sakura",
    },
    # Anki (4 recreated vector designs)
    {
        "id": "anki_light",
        "group": "anki",
        "label_key": "mac_app_icon_light",
        "label_fallback": "Light",
    },
    {
        "id": "anki_dark",
        "group": "anki",
        "label_key": "mac_app_icon_dark",
        "label_fallback": "Dark",
    },
    {
        "id": "anki_blue",
        "group": "anki",
        "label_key": "mac_app_icon_blue",
        "label_fallback": "Blue",
    },
    {
        "id": "anki_tinted",
        "group": "anki",
        "label_key": "mac_app_icon_night",
        "label_fallback": "Night",
    },
)

PRESET_ICON_IDS = frozenset(item["id"] for item in ICON_DEFINITIONS)
VALID_ICON_IDS = frozenset(
    {DEFAULT_ICON_ID, CUSTOM_COLORS_ID, CUSTOM_IMAGE_ID} | PRESET_ICON_IDS
)

# Exact vector paths from system_files/onigiri_mini_logo.svg (viewBox 0 0 133 133)
ONIGIRI_RICE_MAIN = (
    "M16.864 107.044C23.0049 108.707 29.5094 107.886 35.7749 106.805"
    "C50.6439 104.239 65.6168 100.093 77.8881 91.3232C80.9534 89.1308 "
    "83.8212 86.6786 86.6786 84.216C95.0223 77.0569 103.501 69.7523 "
    "109.351 60.4422C114.463 52.296 117.352 42.2483 115.523 32.9279"
    "C112.479 29.8626 109.07 27.1299 105.403 24.7608C93.6091 17.1757 "
    "80.278 10.3387 66.7805 6.49412C60.328 4.65498 52.587 3.04443 "
    "45.459 3.04443C43.8277 3.04443 42.2275 3.12756 40.6689 3.31459"
    "C33.0318 4.22896 25.935 7.35654 20.1578 13.8611C16.1574 18.3602 "
    "12.5727 24.5738 10.692 30.299C8.29173 37.6037 6.73314 45.698 "
    "6.14087 53.3558C5.39274 63.0399 4.14587 72.7448 4.01079 82.4704"
    "C3.92767 87.9566 4.39525 93.5156 5.61095 98.8876C7.95923 102.888 "
    "12.2921 105.808 16.864 107.044Z"
)
ONIGIRI_RICE_SHADE = (
    "M128.47 56.3172C126.579 47.1942 121.872 39.3181 115.523 32.9175"
    "C117.352 42.2379 114.474 52.2856 109.351 60.4319C103.501 69.7419 "
    "95.0327 77.0465 86.6786 84.2056C83.8212 86.6578 80.9534 89.1204 "
    "77.8881 91.3128C65.6168 100.082 50.6439 104.239 35.7749 106.795"
    "C29.5094 107.875 22.9945 108.686 16.864 107.034C12.2921 105.797 "
    "7.95924 102.878 5.61096 98.8772C6.44221 102.566 7.61635 106.171 "
    "9.2269 109.6C12.1571 115.866 17.1134 120.916 23.0568 124.386"
    "C29.8523 128.366 37.3959 129.956 45.033 129.956C51.5999 129.956 "
    "58.2291 128.781 64.4946 126.963C78.5324 122.88 90.9596 114.65 "
    "101.683 104.987C111.658 96.0093 122.838 85.5148 127.316 72.433"
    "C128.958 67.6118 129.519 61.3566 128.47 56.3172Z"
)
ONIGIRI_NORI = (
    "M111.554 69.0145C107.605 63.1541 102.867 57.8238 98.3057 52.4726"
    "C97.5472 51.5894 96.477 50.9971 95.6769 50.1347C94.8768 49.2827 "
    "94.056 48.3787 92.913 48.015C90.5647 47.2773 88.0606 48.8255 "
    "86.0552 49.9477C83.6549 51.2984 81.4106 52.9505 79.0623 54.4052"
    "C74.532 57.1691 70.1263 60.1616 65.7831 63.2373C61.9905 65.9077 "
    "58.2603 68.682 54.4781 71.3627C52.0051 73.1084 48.1502 74.6773 "
    "47.3293 77.9608C46.3942 81.691 54.4988 90.2529 56.5146 93.048"
    "C60.7852 98.9291 78.0856 116.177 70.7498 124.937C82.1067 120.677 "
    "94.8353 111.865 101.236 106.161C108.603 99.5837 114.474 94.1909 "
    "119.305 87.3123C119.295 86.0551 119.18 84.9433 118.775 83.6548"
    "C117.123 78.2829 114.577 73.4928 111.554 69.0145Z"
)
ONIGIRI_GRAINS = (
    "M50.7478 10.9828C50.5919 11.0763 50.4257 11.2114 50.249 11.388"
    "C49.2204 12.4167 49.0853 14.2766 48.1501 15.43C47.1215 16.6769 "
    "44.8667 16.8951 44.5342 18.6615C44.2329 20.2305 46.2798 21.6852 "
    "47.6825 21.841C49.345 22.028 51.5375 20.7916 52.7428 19.7421"
    "C54.2079 18.4537 55.2469 16.1989 54.5819 14.287C54.0728 12.8012 "
    "52.535 9.93336 50.7478 10.9828ZM44.555 39.3388C43.9315 40.5961 "
    "43.7757 42.4872 42.7262 43.1522C41.7911 43.7652 40.8351 44.1809 "
    "40.139 45.1056C39.661 45.7498 39.5675 46.0408 39.5675 46.8305"
    "C39.5571 47.9007 39.7961 47.9319 40.5754 48.6177C42.269 50.062 "
    "44.8251 49.6879 46.5915 48.5761C49.3554 46.8512 51.3504 38.5387 "
    "46.4461 38.1543C45.4693 38.0608 44.929 38.6011 44.555 39.3388Z"
    "M23.462 46.7785C22.8282 48.0358 22.6827 49.9269 21.6333 50.5919"
    "C20.7085 51.1945 19.7422 51.6205 19.046 52.5453C18.5576 53.1895 "
    "18.4641 53.4805 18.4641 54.2702C18.4641 55.3404 18.7031 55.3716 "
    "19.4824 56.0469C21.1761 57.5016 23.7322 57.1172 25.4986 56.0158"
    "C28.2625 54.2805 30.2471 45.968 25.3635 45.5836C24.366 45.5109 "
    "23.8361 46.0408 23.462 46.7785ZM69.3158 35.9619C69.96 35.0059 "
    "70.3237 33.863 70.3445 32.7408C70.3653 31.2237 70.5627 28.5741 "
    "69.3054 27.4208C68.495 26.683 66.6039 26.9844 66.0636 27.9507"
    "C65.7415 28.5222 65.8246 29.5509 65.5752 30.1951C64.9206 31.8784 "
    "61.2735 34.1539 62.1151 36.1073C62.5723 37.188 64.1829 37.9777 "
    "65.2531 38.1023C66.9156 38.3102 68.3911 37.3438 69.3158 35.9619Z"
    "M93.8689 36.3152C94.5131 35.3592 94.8872 34.2059 94.9079 33.0941"
    "C94.9287 31.577 95.1261 28.9274 93.8689 27.7741C93.0688 27.0363 "
    "91.1673 27.3377 90.6166 28.304C90.2945 28.8755 90.3776 29.8937 "
    "90.1179 30.5484C89.484 32.2316 85.8265 34.4968 86.6682 36.471"
    "C87.1254 37.5412 88.7255 38.3309 89.8061 38.466C91.479 38.6634 "
    "92.9441 37.6867 93.8689 36.3152ZM40.2844 71.4043C40.4507 71.1445 "
    "40.5754 70.8536 40.6793 70.573C41.4586 68.3702 41.2404 64.162 "
    "38.4868 63.3827C36.9283 62.9359 35.5983 64.7127 35.1618 65.9596"
    "C34.8086 66.9571 34.6111 67.3208 33.9461 68.2559C33.198 69.3158 "
    "32.6058 70.2405 31.5251 70.9679C30.9329 71.3731 29.3015 72.0901 "
    "29.5925 73.046C29.7483 73.5759 31.3589 74.1682 31.8368 74.3241"
    "C34.6527 75.228 38.7258 74.0747 40.2844 71.4043Z"
)


def _rounded_star_path(cx, cy, r_outer, r_inner, angle_deg, r_tip, r_valley):
    verts = []
    for i in range(10):
        ang = math.radians(angle_deg + i * 36.0)
        rad = r_outer if i % 2 == 0 else r_inner
        verts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    n = len(verts)
    parts = []
    for i in range(n):
        p_prev = verts[(i - 1) % n]
        p_curr = verts[i]
        p_next = verts[(i + 1) % n]
        rad = r_tip if i % 2 == 0 else r_valley
        v1x, v1y = p_prev[0] - p_curr[0], p_prev[1] - p_curr[1]
        v2x, v2y = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
        l1 = math.hypot(v1x, v1y)
        l2 = math.hypot(v2x, v2y)
        u1x, u1y = v1x / l1, v1y / l1
        u2x, u2y = v2x / l2, v2y / l2
        dot = max(-1.0, min(1.0, u1x * u2x + u1y * u2y))
        half_angle = math.acos(dot) / 2.0
        dist = min(rad / math.tan(half_angle), l1 * 0.45, l2 * 0.45)
        t1 = (p_curr[0] + u1x * dist, p_curr[1] + u1y * dist)
        t2 = (p_curr[0] + u2x * dist, p_curr[1] + u2y * dist)
        parts.append(f"{'M' if i == 0 else 'L'} {t1[0]:.2f},{t1[1]:.2f}")
        parts.append(f"Q {p_curr[0]:.2f},{p_curr[1]:.2f} {t2[0]:.2f},{t2[1]:.2f}")
    parts.append("Z")
    return " ".join(parts)


ANKI_STAR_MAIN = _rounded_star_path(528, 488, 444, 252, -116.0, 44, 48)
ANKI_STAR_ECHO = _rounded_star_path(426, 534, 444, 252, -116.0, 40, 46)

_HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")

_objc = None
_appkit = None
_objc_failed = False
_POINTER_RESULT = object()
_last_settings_state = None
_dock_restart_timer = None
_default_qt_app_icon = None
_default_qt_mw_icon = None
_qt_custom_icon_applied = False
_qt_orig_widget_icons = weakref.WeakKeyDictionary()

if sys.platform == "darwin":
    import ctypes
    import ctypes.util


def platform_name() -> str:
    """Return canonical platform key: 'macos', 'windows', 'linux', or ''."""
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return ""


def is_supported() -> bool:
    return bool(platform_name())


def normalize_icon_id(value) -> str:
    icon_id = str(value or "").strip()
    return icon_id if icon_id in VALID_ICON_IDS else DEFAULT_ICON_ID


def normalize_hex_color(value, fallback: str) -> str:
    raw = str(value or "").strip()
    if _HEX_RE.match(raw):
        return ("#" + raw.lstrip("#")).upper()
    return fallback


def normalize_custom_config(raw) -> dict:
    src = raw if isinstance(raw, dict) else {}
    shape = str(src.get("shape") or CUSTOM_DEFAULTS["shape"]).strip()
    if shape not in VALID_SHAPES:
        shape = CUSTOM_DEFAULTS["shape"]
    fit = str(src.get("image_fit") or CUSTOM_DEFAULTS["image_fit"]).strip()
    if fit not in VALID_IMAGE_FITS:
        fit = CUSTOM_DEFAULTS["image_fit"]
    image_file = os.path.basename(str(src.get("image_file") or "").strip())
    return {
        "shape": shape,
        "bg_color": normalize_hex_color(src.get("bg_color"), CUSTOM_DEFAULTS["bg_color"]),
        "primary_color": normalize_hex_color(src.get("primary_color"), CUSTOM_DEFAULTS["primary_color"]),
        "secondary_color": normalize_hex_color(src.get("secondary_color"), CUSTOM_DEFAULTS["secondary_color"]),
        "accent_color": normalize_hex_color(src.get("accent_color"), CUSTOM_DEFAULTS["accent_color"]),
        "image_file": image_file,
        "image_fit": fit,
        "image_bg_color": normalize_hex_color(src.get("image_bg_color"), CUSTOM_DEFAULTS["image_bg_color"]),
    }


def _hex_to_rgb(hex_color: str):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _derive_rice_shade(hex_color: str) -> str:
    """Slightly darkened/toned shade derived from the rice color for grains & underside."""
    r, g, b = _hex_to_rgb(hex_color)
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    if lum > 0.25:
        factor = 0.89
        nr, ng, nb = int(r * factor), int(g * (factor - 0.02)), int(b * (factor - 0.01))
    else:
        nr = min(255, int(r + (255 - r) * 0.18))
        ng = min(255, int(g + (255 - g) * 0.18))
        nb = min(255, int(b + (255 - b) * 0.18))
    return f"#{max(0, min(255, nr)):02X}{max(0, min(255, ng)):02X}{max(0, min(255, nb)):02X}"


def _is_light_hex(hex_color: str) -> bool:
    r, g, b = _hex_to_rgb(hex_color)
    return (0.299 * r + 0.587 * g + 0.114 * b) > 195


def icon_png_path(icon_id: str) -> str:
    clean = normalize_icon_id(icon_id)
    if clean not in PRESET_ICON_IDS:
        return ""
    path = os.path.join(_ICONS_DIR, f"{clean}.png")
    return path if os.path.isfile(path) else ""


def icon_svg_path(icon_id: str) -> str:
    clean = normalize_icon_id(icon_id)
    if clean not in PRESET_ICON_IDS:
        return ""
    path = os.path.join(_ICONS_DIR, f"{clean}.svg")
    return path if os.path.isfile(path) else ""


def user_icon_dir() -> str:
    os.makedirs(_USER_ICONS_DIR, exist_ok=True)
    return _USER_ICONS_DIR


def user_image_path(filename: str) -> str:
    clean = os.path.basename(str(filename or "").strip())
    if not clean or clean in _INTERNAL_USER_FILES:
        return ""
    path = os.path.join(_USER_ICONS_DIR, clean)
    return path if os.path.isfile(path) else ""


def user_image_preview_path(filename: str) -> str:
    """Return a WebView-displayable path for the uploaded image (converting .icns to PNG on macOS)."""
    src = user_image_path(filename)
    if not src:
        return ""
    if not src.lower().endswith(".icns"):
        return src
    if sys.platform != "darwin" or not os.path.isfile("/usr/bin/sips"):
        return ""
    preview = os.path.join(user_icon_dir(), _PREVIEW_PNG_NAME)
    try:
        if (not os.path.isfile(preview)) or os.path.getmtime(preview) < os.path.getmtime(src):
            subprocess.run(
                ["/usr/bin/sips", "-s", "format", "png", src, "--out", preview],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if os.path.isfile(preview):
            return preview
    except Exception:
        pass
    return ""


def import_user_image(source_path: str):
    """Copy a user-selected icon file into user_files/mac_app_icon/.

    Returns (filename, error_message).
    """
    src = str(source_path or "").strip()
    if not src or not os.path.isfile(src):
        return "", "File not found."
    ext = os.path.splitext(src)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        return "", "Unsupported image format."

    dest_dir = user_icon_dir()
    # Keep folder tidy by removing older user uploads before writing the new one.
    for existing in os.listdir(dest_dir):
        if existing in _INTERNAL_USER_FILES or existing.startswith("."):
            continue
        try:
            os.remove(os.path.join(dest_dir, existing))
        except OSError:
            pass
    try:
        preview_old = os.path.join(dest_dir, _PREVIEW_PNG_NAME)
        if os.path.isfile(preview_old):
            os.remove(preview_old)
    except OSError:
        pass

    filename = f"custom_icon_{int(time.time() * 1000)}{ext}"
    dest = os.path.join(dest_dir, filename)
    try:
        shutil.copy2(src, dest)
    except OSError as exc:
        return "", str(exc)

    if ext == ".icns" and sys.platform == "darwin":
        user_image_preview_path(filename)
    return filename, ""


def delete_user_image(filename: str) -> None:
    path = user_image_path(filename)
    if path:
        try:
            os.remove(path)
        except OSError:
            pass
    preview = os.path.join(_USER_ICONS_DIR, _PREVIEW_PNG_NAME)
    if os.path.isfile(preview):
        try:
            os.remove(preview)
        except OSError:
            pass


def studio_vector_assets() -> dict:
    """Exact vector paths shared between Qt rendering and Settings live preview."""
    return {
        "onigiriRiceMain": ONIGIRI_RICE_MAIN,
        "onigiriRiceShade": ONIGIRI_RICE_SHADE,
        "onigiriNori": ONIGIRI_NORI,
        "onigiriGrains": ONIGIRI_GRAINS,
        "ankiStarMain": ANKI_STAR_MAIN,
        "ankiStarEcho": ANKI_STAR_ECHO,
    }


def build_custom_svg_layers(custom_cfg: dict) -> tuple[str, str]:
    """Build QSvgRenderer-safe SVG layers (base_svg, flush_svg).

    Qt's SVG 1.2 Tiny renderer ignores <clipPath>, so the Anki shapes split into
    a base layer (background + rounded card) and a star layer clipped directly
    with QPainter.setClipRect() to x>=112, y<=874.
    """
    cfg = normalize_custom_config(custom_cfg)
    shape = cfg["shape"]
    bg = cfg["bg_color"]
    primary = cfg["primary_color"]
    secondary = cfg["secondary_color"]
    accent = cfg["accent_color"]

    if shape == "onigiri":
        scale = 5.64
        tx = (1000.0 - 133.0 * scale) / 2.0 + 4.0
        ty = (1000.0 - 133.0 * scale) / 2.0 + 6.0
        shade = _derive_rice_shade(primary)
        base = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
            f'<rect width="1000" height="1000" fill="{bg}"/>'
            f'<g transform="translate({tx:.2f},{ty:.2f}) scale({scale:.4f})">'
            f'<path d="{ONIGIRI_RICE_MAIN}" fill="{primary}"/>'
            f'<path d="{ONIGIRI_RICE_SHADE}" fill="{shade}"/>'
            f'<path d="{ONIGIRI_NORI}" fill="{secondary}"/>'
            f'<path d="{ONIGIRI_GRAINS}" fill="{shade}"/>'
            "</g></svg>"
        )
        return base, ""

    card_x, card_y, card_w, card_h, card_r = 112, 218, 666, 656, 148

    if shape == "anki_solid":
        base = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
            f'<rect width="1000" height="1000" fill="{bg}"/>'
            f'<rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="{card_r}" fill="{secondary}"/>'
            "</svg>"
        )
        stars = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
            f'<path d="{ANKI_STAR_ECHO}" fill="{accent}"/>'
            f'<path d="{ANKI_STAR_MAIN}" fill="{bg}" stroke="{bg}" stroke-width="112" stroke-linejoin="round"/>'
            f'<path d="{ANKI_STAR_MAIN}" fill="{primary}"/>'
            "</svg>"
        )
        return base, stars

    # anki_outline
    base = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
        f'<rect width="1000" height="1000" fill="{bg}"/>'
        f'<rect x="{card_x + 31}" y="{card_y + 31}" width="{card_w - 62}" height="{card_h - 62}" rx="{card_r - 30}" '
        f'fill="none" stroke="{primary}" stroke-width="62"/>'
        "</svg>"
    )
    stars = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
        f'<path d="{ANKI_STAR_ECHO}" fill="{primary}"/>'
        f'<path d="{ANKI_STAR_MAIN}" fill="{bg}" stroke="{bg}" stroke-width="110" stroke-linejoin="round"/>'
        f'<path d="{ANKI_STAR_MAIN}" fill="{primary}"/>'
        "</svg>"
    )
    return base, stars


def build_custom_svg(custom_cfg: dict) -> str:
    """Build a single combined 0..1000 SVG (for standard SVG viewers/tests)."""
    base, stars = build_custom_svg_layers(custom_cfg)
    if not stars:
        return base
    inner_stars = stars.split('viewBox="0 0 1000 1000">', 1)[1].rsplit("</svg>", 1)[0]
    return base.replace(
        "</svg>",
        '<defs><clipPath id="ankiFlush"><rect x="112" y="0" width="888" height="874"/></clipPath></defs>'
        f'<g clip-path="url(#ankiFlush)">{inner_stars}</g></svg>',
    )


def _squircle_qpainter_path(x: float, y: float, size: float):
    from aqt.qt import QPainterPath

    path = QPainterPath()
    cx = x + size / 2.0
    cy = y + size / 2.0
    r = size / 2.0
    n = 4.55
    steps = 128
    for i in range(steps):
        t = 2.0 * math.pi * i / steps
        ct = math.cos(t)
        st = math.sin(t)
        px = cx + r * math.copysign(abs(ct) ** (2.0 / n), ct)
        py = cy + r * math.copysign(abs(st) ** (2.0 / n), st)
        if i == 0:
            path.moveTo(px, py)
        else:
            path.lineTo(px, py)
    path.closeSubpath()
    return path


def _paint_macos_squircle_shadow(painter, x: float, y: float, size: float) -> None:
    from aqt.qt import QColor, Qt

    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    # Soft layered drop shadow approximating Apple's Dock icon shadow
    layers = (
        (10.0, 14.0, 10),
        (8.0, 10.0, 14),
        (5.5, 6.5, 18),
        (3.0, 3.5, 22),
        (1.5, 1.5, 26),
    )
    for dy, spread, alpha in layers:
        sp = _squircle_qpainter_path(x - spread * 0.45, y + dy - spread * 0.25, size + spread * 0.9)
        painter.fillPath(sp, QColor(0, 0, 0, alpha))
    painter.restore()


def _load_qimage_any(path: str):
    """Load raster image into QImage, falling back to macOS sips for .icns/.webp."""
    from aqt.qt import QImage

    img = QImage(path)
    if not img.isNull():
        return img
    preview = user_image_preview_path(os.path.basename(path))
    if preview and preview != path:
        img = QImage(preview)
        if not img.isNull():
            return img
    return QImage()


def render_custom_png(icon_id: str, custom_cfg: dict) -> str:
    """Render custom colors or custom image into a 512x512 macOS Dock PNG."""
    clean = normalize_icon_id(icon_id)
    cfg = normalize_custom_config(custom_cfg)

    if clean == CUSTOM_IMAGE_ID:
        src = user_image_path(cfg["image_file"])
        if not src:
            return ""
        # Raw PNG (all platforms), ICNS (macOS), or ICO (Windows) goes directly without re-encoding
        if cfg["image_fit"] == "raw":
            lower = src.lower()
            plat = platform_name()
            if (
                lower.endswith(".png")
                or (plat == "macos" and lower.endswith(".icns"))
                or (plat == "windows" and lower.endswith(".ico"))
            ):
                return src

    try:
        from aqt.qt import QByteArray, QColor, QImage, QPainter, QPen, QRectF, Qt
        from PyQt6.QtSvg import QSvgRenderer
    except Exception as exc:
        print(f"[Onigiri] App icon: Qt SVG/Painter unavailable: {exc}")
        return ""

    canvas_px = 512
    sq_origin = 50.0
    sq_size = 412.0  # Exact 824/1024 macOS icon grid scaled to 512px

    image = QImage(canvas_px, canvas_px, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    try:
        if clean == CUSTOM_COLORS_ID:
            sq_path = _squircle_qpainter_path(sq_origin, sq_origin, sq_size)
            _paint_macos_squircle_shadow(painter, sq_origin, sq_origin, sq_size)

            painter.save()
            painter.setClipPath(sq_path)
            target_rect = QRectF(sq_origin, sq_origin, sq_size, sq_size)
            base_svg, flush_svg = build_custom_svg_layers(cfg)
            QSvgRenderer(QByteArray(base_svg.encode("utf-8"))).render(painter, target_rect)
            if flush_svg:
                flush_rect = QRectF(
                    sq_origin + sq_size * 0.112,
                    sq_origin,
                    sq_size * 0.888,
                    sq_size * 0.874,
                )
                painter.setClipRect(flush_rect, Qt.ClipOperation.IntersectClip)
                QSvgRenderer(QByteArray(flush_svg.encode("utf-8"))).render(painter, target_rect)
            painter.restore()

            rim = QColor(0, 0, 0, 22) if _is_light_hex(cfg["bg_color"]) else QColor(255, 255, 255, 36)
            painter.setPen(QPen(rim, 1.25))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(sq_path)

        elif clean == CUSTOM_IMAGE_ID:
            src = user_image_path(cfg["image_file"])
            if not src:
                return ""
            is_svg = src.lower().endswith(".svg")
            fit = cfg["image_fit"]

            if fit == "raw":
                # Non-PNG/ICNS raw upload (e.g. SVG/JPG/WebP): center inside 412x412 safe area
                target = QRectF(sq_origin, sq_origin, sq_size, sq_size)
                if is_svg:
                    renderer = QSvgRenderer(src)
                    vb = renderer.viewBoxF()
                    if vb.isValid() and vb.width() > 0 and vb.height() > 0:
                        scale = min(target.width() / vb.width(), target.height() / vb.height())
                        w, h = vb.width() * scale, vb.height() * scale
                        rect = QRectF(
                            target.center().x() - w / 2.0,
                            target.center().y() - h / 2.0,
                            w,
                            h,
                        )
                    else:
                        rect = target
                    renderer.render(painter, rect)
                else:
                    src_img = _load_qimage_any(src)
                    if src_img.isNull():
                        return ""
                    scaled = src_img.scaled(
                        int(sq_size),
                        int(sq_size),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    dx = (canvas_px - scaled.width()) / 2.0
                    dy = (canvas_px - scaled.height()) / 2.0
                    painter.drawImage(QRectF(dx, dy, scaled.width(), scaled.height()), scaled)
            else:
                sq_path = _squircle_qpainter_path(sq_origin, sq_origin, sq_size)
                _paint_macos_squircle_shadow(painter, sq_origin, sq_origin, sq_size)

                painter.save()
                painter.setClipPath(sq_path)
                painter.fillRect(
                    QRectF(sq_origin, sq_origin, sq_size, sq_size),
                    QColor(cfg["image_bg_color"]),
                )
                pad = sq_size * 0.12 if fit == "squircle_contain" else 0.0
                inner = QRectF(
                    sq_origin + pad,
                    sq_origin + pad,
                    sq_size - pad * 2.0,
                    sq_size - pad * 2.0,
                )
                if is_svg:
                    renderer = QSvgRenderer(src)
                    vb = renderer.viewBoxF()
                    if vb.isValid() and vb.width() > 0 and vb.height() > 0:
                        scale = (
                            max(inner.width() / vb.width(), inner.height() / vb.height())
                            if fit == "squircle_cover"
                            else min(inner.width() / vb.width(), inner.height() / vb.height())
                        )
                        w, h = vb.width() * scale, vb.height() * scale
                        rect = QRectF(
                            inner.center().x() - w / 2.0,
                            inner.center().y() - h / 2.0,
                            w,
                            h,
                        )
                    else:
                        rect = inner
                    renderer.render(painter, rect)
                else:
                    src_img = _load_qimage_any(src)
                    if src_img.isNull():
                        painter.restore()
                        return ""
                    aspect = (
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding
                        if fit == "squircle_cover"
                        else Qt.AspectRatioMode.KeepAspectRatio
                    )
                    scaled = src_img.scaled(
                        int(round(inner.width())),
                        int(round(inner.height())),
                        aspect,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    dx = inner.center().x() - scaled.width() / 2.0
                    dy = inner.center().y() - scaled.height() / 2.0
                    painter.drawImage(QRectF(dx, dy, scaled.width(), scaled.height()), scaled)
                painter.restore()

                rim = (
                    QColor(0, 0, 0, 22)
                    if _is_light_hex(cfg["image_bg_color"])
                    else QColor(255, 255, 255, 36)
                )
                painter.setPen(QPen(rim, 1.25))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(sq_path)
    finally:
        painter.end()

    out_path = os.path.join(user_icon_dir(), _RENDERED_PNG_NAME)
    if not image.save(out_path, "PNG"):
        return ""
    return out_path


def resolve_icon_asset_path(icon_id: str, custom_cfg: dict | None = None) -> str:
    clean = normalize_icon_id(icon_id)
    if clean == DEFAULT_ICON_ID:
        return ""
    if clean in PRESET_ICON_IDS:
        return icon_png_path(clean)
    cfg = current_custom_config() if custom_cfg is None else normalize_custom_config(custom_cfg)
    return render_custom_png(clean, cfg)


def _runtime():
    """Load libobjc and AppKit once on macOS; returns None if unavailable."""
    global _objc, _appkit, _objc_failed
    if platform_name() != "macos":
        return None
    if _objc is not None or _objc_failed:
        return _objc
    try:
        appkit_path = ctypes.util.find_library("AppKit")
        if appkit_path:
            _appkit = ctypes.CDLL(appkit_path)
        objc_path = ctypes.util.find_library("objc")
        lib = ctypes.CDLL(objc_path)
        lib.objc_getClass.restype = ctypes.c_void_p
        lib.objc_getClass.argtypes = [ctypes.c_char_p]
        lib.sel_registerName.restype = ctypes.c_void_p
        lib.sel_registerName.argtypes = [ctypes.c_char_p]
        _objc = lib
    except Exception as exc:
        print(f"[Onigiri] macOS app icon: objc runtime unavailable: {exc}")
        _objc_failed = True
    return _objc


def _send(obj, selector: str, *args, argtypes=None, restype=_POINTER_RESULT):
    """Call an Objective-C method with an explicit arm64/x86_64-safe prototype."""
    objc = _runtime()
    if objc is None or not obj:
        return None
    if restype is _POINTER_RESULT:
        restype = ctypes.c_void_p
    proto = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *(argtypes or []))
    fn = proto(ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value)
    return fn(obj, objc.sel_registerName(selector.encode("ascii")), *args)


def _ns_string(text: str):
    objc = _runtime()
    if objc is None:
        return None
    ns_string_cls = objc.objc_getClass(b"NSString")
    return _send(
        ns_string_cls,
        "stringWithUTF8String:",
        ctypes.c_char_p(text.encode("utf-8")),
        argtypes=[ctypes.c_char_p],
    )


def _py_string(ns_str) -> str:
    if not ns_str:
        return ""
    raw = _send(ctypes.c_void_p(ns_str), "UTF8String", restype=ctypes.c_char_p)
    return raw.decode("utf-8", errors="replace") if raw else ""


def _load_ns_image(asset_path: str):
    """Return a retained NSImage* (caller must release) or None."""
    objc = _runtime()
    if objc is None or not asset_path:
        return None
    ns_path = _ns_string(asset_path)
    if not ns_path:
        return None
    ns_image_cls = objc.objc_getClass(b"NSImage")
    alloc_img = _send(ns_image_cls, "alloc")
    if not alloc_img:
        return None
    return _send(
        alloc_img,
        "initWithContentsOfFile:",
        ctypes.c_void_p(ns_path),
        argtypes=[ctypes.c_void_p],
    )


def _anki_bundle_path() -> str:
    """Resolve the running Anki.app bundle path, refusing non-Anki bundles."""
    objc = _runtime()
    if objc is None:
        return ""
    try:
        ns_bundle_cls = objc.objc_getClass(b"NSBundle")
        bundle = _send(ns_bundle_cls, "mainBundle")
        if not bundle:
            return ""
        bundle_path = _py_string(_send(ctypes.c_void_p(bundle), "bundlePath"))
        bundle_id = _py_string(_send(ctypes.c_void_p(bundle), "bundleIdentifier")).lower()
        if not bundle_path.endswith(".app"):
            return ""
        if not os.path.isfile(os.path.join(bundle_path, "Contents", "Info.plist")):
            return ""
        if "anki" not in bundle_id and "anki" not in os.path.basename(bundle_path).lower():
            return ""
        return bundle_path
    except Exception:
        return ""


def _bundle_has_custom_icon(bundle_path: str) -> bool:
    if not bundle_path:
        return False
    return os.path.exists(os.path.join(bundle_path, "Icon\r"))


def _restart_dock_now() -> None:
    try:
        subprocess.Popen(
            ["/usr/bin/killall", "Dock"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:
        print(f"[Onigiri] macOS app icon: could not refresh Dock: {exc}")


def _schedule_dock_restart(reassert_icon_id=None, reassert_custom_cfg=None, delay_ms: int = 0) -> None:
    """Restart Dock (optionally debounced so rapid color edits only blink once)."""
    global _dock_restart_timer

    def _run():
        _restart_dock_now()
        if reassert_icon_id and reassert_icon_id != DEFAULT_ICON_ID:
            try:
                from aqt.qt import QTimer

                QTimer.singleShot(
                    1400,
                    lambda: apply(reassert_icon_id, custom_cfg=reassert_custom_cfg),
                )
            except Exception:
                pass

    if delay_ms <= 0:
        _run()
        return

    try:
        from aqt.qt import QTimer

        if _dock_restart_timer is None:
            _dock_restart_timer = QTimer()
            _dock_restart_timer.setSingleShot(True)
        else:
            _dock_restart_timer.stop()
            try:
                _dock_restart_timer.timeout.disconnect()
            except Exception:
                pass
        _dock_restart_timer.timeout.connect(_run)
        _dock_restart_timer.start(delay_ms)
    except Exception:
        _run()


def apply_bundle_icon(
    icon_id=None,
    *,
    custom_cfg: dict | None = None,
    asset_path: str = "",
    bundle_path: str = "",
    refresh_dock: bool = False,
    dock_delay_ms: int = 0,
) -> bool:
    """Apply or clear the Finder/Dock custom icon on Anki.app (macOS only)."""
    if platform_name() != "macos":
        return False
    objc = _runtime()
    if objc is None:
        return False

    target_bundle = bundle_path or _anki_bundle_path()
    if not target_bundle:
        return False

    chosen = DEFAULT_ICON_ID if icon_id is None else normalize_icon_id(icon_id)

    try:
        ns_workspace_cls = objc.objc_getClass(b"NSWorkspace")
        ws = _send(ns_workspace_cls, "sharedWorkspace")
        ns_bundle = _ns_string(target_bundle)
        if not ws or not ns_bundle:
            return False

        if chosen == DEFAULT_ICON_ID:
            had_custom = _bundle_has_custom_icon(target_bundle)
            ok = bool(
                _send(
                    ctypes.c_void_p(ws),
                    "setIcon:forFile:options:",
                    ctypes.c_void_p(0),
                    ctypes.c_void_p(ns_bundle),
                    ctypes.c_ulong(0),
                    argtypes=[ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong],
                    restype=ctypes.c_bool,
                )
            )
            if ok:
                _send(
                    ctypes.c_void_p(ws),
                    "noteFileSystemChanged:",
                    ctypes.c_void_p(ns_bundle),
                    argtypes=[ctypes.c_void_p],
                    restype=None,
                )
                try:
                    os.utime(target_bundle, None)
                except OSError:
                    pass
                if refresh_dock and had_custom:
                    _schedule_dock_restart(delay_ms=dock_delay_ms)
            return ok

        resolved = asset_path or resolve_icon_asset_path(chosen, custom_cfg=custom_cfg)
        if not resolved:
            return False

        img = _load_ns_image(resolved)
        if not img:
            return False

        try:
            ok = bool(
                _send(
                    ctypes.c_void_p(ws),
                    "setIcon:forFile:options:",
                    ctypes.c_void_p(img),
                    ctypes.c_void_p(ns_bundle),
                    ctypes.c_ulong(0),
                    argtypes=[ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong],
                    restype=ctypes.c_bool,
                )
            )
        finally:
            _send(ctypes.c_void_p(img), "release", restype=None)

        if ok:
            _send(
                ctypes.c_void_p(ws),
                "noteFileSystemChanged:",
                ctypes.c_void_p(ns_bundle),
                argtypes=[ctypes.c_void_p],
                restype=None,
            )
            try:
                os.utime(target_bundle, None)
            except OSError:
                pass
            if refresh_dock:
                _schedule_dock_restart(delay_ms=dock_delay_ms)
        return ok
    except Exception as exc:
        print(f"[Onigiri] macOS app icon: could not update Anki.app icon: {exc}")
        return False


def current_icon_id() -> str:
    if not is_supported():
        return DEFAULT_ICON_ID
    try:
        from ..core import config

        return normalize_icon_id(
            config.get_config_readonly().get("macAppIcon", DEFAULT_ICON_ID)
        )
    except Exception:
        return DEFAULT_ICON_ID


def current_custom_config() -> dict:
    if not is_supported():
        return dict(CUSTOM_DEFAULTS)
    try:
        from ..core import config

        return normalize_custom_config(
            config.get_config_readonly().get("macAppIconCustom", {})
        )
    except Exception:
        return dict(CUSTOM_DEFAULTS)


def is_persist_enabled() -> bool:
    if not is_supported():
        return False
    try:
        from ..core import config

        return bool(config.get_config_readonly().get("macAppIconPersist", False))
    except Exception:
        return False


def _persist_state_path() -> str:
    return os.path.join(_USER_ICONS_DIR, _PERSIST_STATE_NAME)


def _read_persist_state() -> dict:
    path = _persist_state_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_persist_state(state: dict) -> bool:
    path = os.path.join(user_icon_dir(), _PERSIST_STATE_NAME)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception as exc:
        print(f"[Onigiri] App icon: could not write persistence state: {exc}")
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def _clear_persist_state() -> None:
    path = _persist_state_path()
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _build_qt_icon(asset_path: str):
    """Build a crisp multi-size QIcon from a PNG/ICO/raster asset path."""
    if not asset_path or not os.path.isfile(asset_path):
        return None
    try:
        from aqt.qt import QIcon, QPixmap, Qt
    except Exception as exc:
        print(f"[Onigiri] App icon: Qt GUI unavailable: {exc}")
        return None

    if asset_path.lower().endswith(".ico") and platform_name() == "windows":
        ico = QIcon(asset_path)
        if not ico.isNull():
            return ico

    img = _load_qimage_any(asset_path)
    if img.isNull():
        return None

    icon = QIcon()
    for sz in _QT_ICON_SIZES:
        scaled = img.scaled(
            sz,
            sz,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        pix = QPixmap.fromImage(scaled)
        if not pix.isNull():
            icon.addPixmap(pix)
    if icon.isNull():
        pix = QPixmap.fromImage(img)
        if not pix.isNull():
            icon.addPixmap(pix)
    return icon if not icon.isNull() else None


def _get_main_window():
    try:
        from aqt import mw

        return mw
    except Exception:
        return None


def _capture_qt_default_icons(app, mw) -> None:
    global _default_qt_app_icon, _default_qt_mw_icon
    from aqt.qt import QIcon

    if _qt_custom_icon_applied:
        return
    if _default_qt_app_icon is None:
        current = app.windowIcon()
        _default_qt_app_icon = QIcon(current) if not current.isNull() else QIcon()
    if mw is not None and (_default_qt_mw_icon is None or _default_qt_mw_icon.isNull()):
        current_mw = mw.windowIcon()
        if not current_mw.isNull():
            _default_qt_mw_icon = QIcon(current_mw)
        elif _default_qt_mw_icon is None:
            _default_qt_mw_icon = QIcon()


def _restore_qt_icons(app, mw) -> None:
    global _qt_custom_icon_applied
    from aqt.qt import QIcon

    if not _qt_custom_icon_applied:
        return
    if _default_qt_app_icon is not None:
        app.setWindowIcon(_default_qt_app_icon)
    if mw is not None:
        fallback = _default_qt_mw_icon if (_default_qt_mw_icon is not None and not _default_qt_mw_icon.isNull()) else (
            _default_qt_app_icon if _default_qt_app_icon is not None else QIcon()
        )
        mw.setWindowIcon(fallback)

    for widget, orig_icon in list(_qt_orig_widget_icons.items()):
        if widget is mw:
            continue
        try:
            widget.setWindowIcon(orig_icon if orig_icon is not None else QIcon())
        except RuntimeError:
            pass
    _qt_orig_widget_icons.clear()
    _qt_custom_icon_applied = False


def _apply_qt_icon(icon_id=None, *, custom_cfg: dict | None = None, asset_path: str = "") -> bool:
    """Apply or restore Anki's runtime icon on Windows and Linux via Qt."""
    global _qt_custom_icon_applied
    try:
        from aqt.qt import QApplication, QIcon, Qt
    except Exception as exc:
        print(f"[Onigiri] App icon: Qt unavailable: {exc}")
        return False

    app = QApplication.instance()
    if app is None:
        return False
    mw = _get_main_window()
    _capture_qt_default_icons(app, mw)

    chosen = current_icon_id() if icon_id is None else normalize_icon_id(icon_id)
    if chosen == DEFAULT_ICON_ID:
        _restore_qt_icons(app, mw)
        return True

    resolved = asset_path or resolve_icon_asset_path(chosen, custom_cfg=custom_cfg)
    if not resolved:
        if chosen == CUSTOM_IMAGE_ID:
            _restore_qt_icons(app, mw)
        return False

    qicon = _build_qt_icon(resolved)
    if qicon is None or qicon.isNull():
        return False

    target_types = (Qt.WindowType.Window, Qt.WindowType.Dialog)
    try:
        top_levels = list(app.topLevelWidgets())
    except Exception:
        top_levels = []

    # Capture per-widget original icons BEFORE updating app.setWindowIcon(),
    # because Qt's widget.windowIcon() falls back to app.windowIcon().
    for widget in top_levels:
        if widget is mw:
            continue
        try:
            if widget.windowType() not in target_types:
                continue
            if widget not in _qt_orig_widget_icons:
                orig = None if _qt_custom_icon_applied else widget.windowIcon()
                try:
                    _qt_orig_widget_icons[widget] = (
                        QIcon(orig) if (orig is not None and not orig.isNull()) else None
                    )
                except TypeError:
                    pass
        except RuntimeError:
            continue

    app.setWindowIcon(qicon)
    if mw is not None:
        mw.setWindowIcon(qicon)

    for widget in top_levels:
        if widget is mw:
            continue
        try:
            if widget.windowType() not in target_types:
                continue
            widget.setWindowIcon(qicon)
        except RuntimeError:
            continue

    _qt_custom_icon_applied = True
    return True


def _apply_macos_icon(icon_id=None, *, custom_cfg: dict | None = None, asset_path: str = "") -> bool:
    """Apply or restore Anki's runtime icon on macOS via AppKit."""
    objc = _runtime()
    if objc is None:
        return False

    chosen = current_icon_id() if icon_id is None else normalize_icon_id(icon_id)

    try:
        ns_app_cls = objc.objc_getClass(b"NSApplication")
        app = _send(ns_app_cls, "sharedApplication")
        if not app:
            return False

        if chosen == DEFAULT_ICON_ID:
            _send(
                app,
                "setApplicationIconImage:",
                ctypes.c_void_p(0),
                argtypes=[ctypes.c_void_p],
                restype=None,
            )
            return True

        resolved = asset_path or resolve_icon_asset_path(chosen, custom_cfg=custom_cfg)
        if not resolved:
            if chosen == CUSTOM_IMAGE_ID:
                _send(
                    app,
                    "setApplicationIconImage:",
                    ctypes.c_void_p(0),
                    argtypes=[ctypes.c_void_p],
                    restype=None,
                )
            return False

        img = _load_ns_image(resolved)
        if not img:
            return False

        try:
            _send(
                app,
                "setApplicationIconImage:",
                ctypes.c_void_p(img),
                argtypes=[ctypes.c_void_p],
                restype=None,
            )
        finally:
            _send(ctypes.c_void_p(img), "release", restype=None)
        return True
    except Exception as exc:
        print(f"[Onigiri] macOS app icon: could not update icon: {exc}")
        return False


def render_ico_file(asset_path: str, out_path: str = "") -> str:
    """Encode a raster icon asset into a valid multi-size PNG-in-ICO file."""
    if not asset_path or not os.path.isfile(asset_path):
        return ""
    dest = out_path or os.path.join(user_icon_dir(), _RENDERED_ICO_NAME)
    if asset_path.lower().endswith(".ico"):
        if os.path.abspath(asset_path) == os.path.abspath(dest):
            return dest
        try:
            tmp = dest + ".tmp"
            shutil.copy2(asset_path, tmp)
            os.replace(tmp, dest)
            return dest
        except Exception as exc:
            print(f"[Onigiri] App icon: could not copy ICO file: {exc}")
            return ""

    try:
        from aqt.qt import QBuffer, QIODevice, Qt
    except Exception as exc:
        print(f"[Onigiri] App icon: Qt unavailable for ICO export: {exc}")
        return ""

    img = _load_qimage_any(asset_path)
    if img.isNull():
        return ""

    frames = []
    for sz in _QT_ICON_SIZES:
        scaled = img.scaled(
            sz,
            sz,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        # Ensure exact square canvas for ICO directory metadata.
        if scaled.width() != sz or scaled.height() != sz:
            from aqt.qt import QImage, QPainter, QRectF

            canvas = QImage(sz, sz, QImage.Format.Format_ARGB32_Premultiplied)
            canvas.fill(Qt.GlobalColor.transparent)
            p = QPainter(canvas)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            dx = (sz - scaled.width()) / 2.0
            dy = (sz - scaled.height()) / 2.0
            p.drawImage(QRectF(dx, dy, scaled.width(), scaled.height()), scaled)
            p.end()
            scaled = canvas

        buf = QBuffer()
        if not buf.open(QIODevice.OpenModeFlag.WriteOnly):
            continue
        ok = scaled.save(buf, "PNG")
        buf.close()
        if ok:
            frames.append((sz, bytes(buf.data())))

    if not frames:
        return ""

    offset = 6 + 16 * len(frames)
    header = struct.pack("<HHH", 0, 1, len(frames))
    entries = []
    payloads = []
    for sz, png_bytes in frames:
        dim = sz if sz < 256 else 0
        entries.append(
            struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png_bytes), offset)
        )
        payloads.append(png_bytes)
        offset += len(png_bytes)

    tmp = dest + ".tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(header)
            for entry in entries:
                fh.write(entry)
            for payload in payloads:
                fh.write(payload)
        os.replace(tmp, dest)
        return dest
    except Exception as exc:
        print(f"[Onigiri] App icon: could not write ICO file: {exc}")
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return ""


# ── Windows Persistence (.lnk shortcuts) ──────────────────────────────────────

_WINDOWS_SHORTCUT_PS = r"""
$ErrorActionPreference = 'Stop'
$mode = $env:ONIGIRI_MODE
$iconPath = $env:ONIGIRI_ICON_PATH
$inFile = $env:ONIGIRI_IN_FILE
$outFile = $env:ONIGIRI_OUT_FILE

$shell = New-Object -ComObject WScript.Shell
$results = @()

if ($mode -eq 'apply') {
    $candidates = @(
        (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Anki.lnk'),
        (Join-Path ([Environment]::GetFolderPath('Programs')) 'Anki.lnk'),
        (Join-Path ([Environment]::GetFolderPath('Programs')) 'Anki\Anki.lnk'),
        (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar\Anki.lnk')
    )
    if ($inFile -and (Test-Path -LiteralPath $inFile)) {
        $extra = Get-Content -LiteralPath $inFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($p in $extra) { if ($p) { $candidates += [string]$p } }
    }
    $seen = @{}
    foreach ($lnkPath in $candidates) {
        if (-not $lnkPath) { continue }
        $norm = $lnkPath.ToLowerInvariant()
        if ($seen.ContainsKey($norm)) { continue }
        $seen[$norm] = $true
        if (-not (Test-Path -LiteralPath $lnkPath)) { continue }
        try {
            $sc = $shell.CreateShortcut($lnkPath)
            $target = [string]$sc.TargetPath
            $leaf = [System.IO.Path]::GetFileName($target).ToLowerInvariant()
            if (-not ($leaf -like '*anki*.exe')) { continue }
            $oldLoc = [string]$sc.IconLocation
            $newLoc = "$iconPath,0"
            if ($oldLoc -ne $newLoc) {
                $sc.IconLocation = $newLoc
                $sc.Save()
            }
            $results += [pscustomobject]@{
                path = $lnkPath
                oldIconLocation = $oldLoc
                updated = $true
            }
        } catch {
            # Skip non-writable or inaccessible shortcuts cleanly.
        }
    }
} elseif ($mode -eq 'restore') {
    if ($inFile -and (Test-Path -LiteralPath $inFile)) {
        $saved = Get-Content -LiteralPath $inFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($item in $saved) {
            $lnkPath = [string]$item.path
            $origLoc = [string]$item.oldIconLocation
            if (-not $lnkPath -or -not (Test-Path -LiteralPath $lnkPath)) { continue }
            try {
                $sc = $shell.CreateShortcut($lnkPath)
                $sc.IconLocation = $origLoc
                $sc.Save()
                $results += [pscustomobject]@{
                    path = $lnkPath
                    restored = $true
                }
            } catch {
            }
        }
    }
}

$json = ConvertTo-Json -InputObject @($results) -Depth 4 -Compress
[System.IO.File]::WriteAllText($outFile, $json, (New-Object System.Text.UTF8Encoding($false)))
"""


def _windows_notify_shell() -> None:
    if platform_name() != "windows":
        return
    try:
        import ctypes as _ctypes

        _ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def _windows_run_shortcut_ps(mode: str, *, icon_path: str = "", input_obj=None) -> list:
    if platform_name() != "windows":
        return []
    ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh.exe") or "powershell.exe"
    dest_dir = user_icon_dir()
    in_file = os.path.join(dest_dir, "_ps_in.tmp.json")
    out_file = os.path.join(dest_dir, "_ps_out.tmp.json")
    try:
        if input_obj is not None:
            with open(in_file, "w", encoding="utf-8") as fh:
                json.dump(input_obj, fh, ensure_ascii=False)
        env = os.environ.copy()
        env["ONIGIRI_MODE"] = mode
        env["ONIGIRI_ICON_PATH"] = icon_path
        env["ONIGIRI_IN_FILE"] = in_file if input_obj is not None else ""
        env["ONIGIRI_OUT_FILE"] = out_file
        subprocess.run(
            [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SHORTCUT_PS],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            creationflags=_WIN_CREATE_NO_WINDOW,
            check=False,
        )
        if os.path.isfile(out_file):
            with open(out_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                return [data]
    except Exception as exc:
        print(f"[Onigiri] Windows app icon: shortcut update failed: {exc}")
    finally:
        for tmp in (in_file, out_file):
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except OSError:
                pass
    return []


def _windows_has_persisted_icon() -> bool:
    state = _read_persist_state()
    if state.get("platform") != "windows":
        return False
    shortcuts = state.get("shortcuts")
    ico_path = os.path.join(_USER_ICONS_DIR, _RENDERED_ICO_NAME)
    return bool(shortcuts) and os.path.isfile(ico_path)


def _windows_persist_apply(asset_path: str) -> bool:
    ico_path = render_ico_file(asset_path)
    if not ico_path:
        return False
    prev_state = _read_persist_state()
    prev_map = {}
    if prev_state.get("platform") == "windows":
        for entry in prev_state.get("shortcuts") or []:
            if isinstance(entry, dict) and entry.get("path"):
                prev_map[entry["path"].lower()] = entry

    results = _windows_run_shortcut_ps(
        "apply",
        icon_path=ico_path,
        input_obj=[e["path"] for e in prev_map.values()] if prev_map else [],
    )
    if not results:
        return False

    merged = dict(prev_map)
    for item in results:
        path = str(item.get("path") or "")
        if not path:
            continue
        key = path.lower()
        if key not in merged:
            merged[key] = {
                "path": path,
                "oldIconLocation": str(item.get("oldIconLocation") or ""),
            }
    _write_persist_state({"platform": "windows", "shortcuts": list(merged.values())})
    _windows_notify_shell()
    return True


def _windows_persist_clear() -> bool:
    state = _read_persist_state()
    if state.get("platform") == "windows" and state.get("shortcuts"):
        _windows_run_shortcut_ps("restore", input_obj=state["shortcuts"])
        _windows_notify_shell()
    ico_path = os.path.join(_USER_ICONS_DIR, _RENDERED_ICO_NAME)
    if os.path.isfile(ico_path):
        try:
            os.remove(ico_path)
        except OSError:
            pass
    if state.get("platform") == "windows":
        _clear_persist_state()
    return True


# ── Linux Persistence (XDG .desktop entry) ────────────────────────────────────

def _linux_xdg_data_home() -> str:
    return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")


def _linux_icon_dest_path() -> str:
    return os.path.join(_linux_xdg_data_home(), "icons", _LINUX_ICON_FILENAME)


def _linux_desktop_candidates() -> list[tuple[str, bool]]:
    """Return list of (desktop_file_path, is_user_local) candidates for Anki."""
    names = []
    try:
        from aqt.qt import QGuiApplication

        df = str(QGuiApplication.desktopFileName() or "").strip()
        if df:
            names.append(df if df.endswith(".desktop") else f"{df}.desktop")
    except Exception:
        pass
    for fallback in ("anki.desktop", "net.ankiweb.Anki.desktop"):
        if fallback not in names:
            names.append(fallback)

    user_apps = os.path.join(_linux_xdg_data_home(), "applications")
    raw_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    sys_dirs = [os.path.join(d, "applications") for d in raw_dirs.split(":") if d]

    found = []
    seen = set()
    for name in names:
        user_path = os.path.join(user_apps, name)
        if os.path.isfile(user_path) and user_path not in seen:
            found.append((user_path, True))
            seen.add(user_path)
    for name in names:
        for d in sys_dirs:
            sys_path = os.path.join(d, name)
            if os.path.isfile(sys_path) and sys_path not in seen:
                found.append((sys_path, False))
                seen.add(sys_path)
    return found


def _linux_update_icon_line(content: str, icon_value: str) -> str:
    """Replace or insert Icon= strictly inside the [Desktop Entry] section."""
    lines = content.splitlines(keepends=True)
    in_entry = False
    entry_found = False
    replaced = False
    out = []
    newline = "\n"
    for line in lines:
        if line.endswith("\r\n"):
            newline = "\r\n"
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_entry and not replaced:
                out.append(f"Icon={icon_value}{newline}")
                replaced = True
            in_entry = stripped == "[Desktop Entry]"
            if in_entry:
                entry_found = True
            out.append(line)
            continue
        if in_entry and re.match(r"^\s*Icon\s*=", line):
            if not replaced:
                out.append(f"Icon={icon_value}{newline}")
                replaced = True
            continue
        out.append(line)
    if in_entry and not replaced:
        if out and not out[-1].endswith(("\n", "\r")):
            out[-1] += newline
        out.append(f"Icon={icon_value}{newline}")
        replaced = True
    if not entry_found:
        return content
    return "".join(out)


def _linux_run_desktop_db_update(apps_dir: str) -> None:
    tool = shutil.which("update-desktop-database")
    if not tool:
        return
    try:
        subprocess.run(
            [tool, apps_dir],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
    except Exception:
        pass


def _linux_has_persisted_icon() -> bool:
    state = _read_persist_state()
    if state.get("platform") != "linux":
        return False
    desktop_path = str(state.get("desktop_path") or "")
    icon_dest = str(state.get("icon_path") or _linux_icon_dest_path())
    return bool(desktop_path) and os.path.isfile(desktop_path) and os.path.isfile(icon_dest)


def _linux_persist_apply(asset_path: str) -> bool:
    if not asset_path or not os.path.isfile(asset_path):
        return False
    icon_dest = _linux_icon_dest_path()
    os.makedirs(os.path.dirname(icon_dest), exist_ok=True)
    tmp_icon = icon_dest + ".tmp"
    try:
        shutil.copy2(asset_path, tmp_icon)
        os.replace(tmp_icon, icon_dest)
    except Exception as exc:
        print(f"[Onigiri] Linux app icon: could not copy icon file: {exc}")
        try:
            if os.path.isfile(tmp_icon):
                os.remove(tmp_icon)
        except OSError:
            pass
        return False

    state = _read_persist_state()
    user_apps = os.path.join(_linux_xdg_data_home(), "applications")
    os.makedirs(user_apps, exist_ok=True)

    desktop_dest = ""
    created = False
    original_content = ""
    base_content = ""

    if state.get("platform") == "linux" and state.get("desktop_path"):
        desktop_dest = str(state["desktop_path"])
        created = bool(state.get("created", False))
        original_content = str(state.get("original_content") or "")
        if os.path.isfile(desktop_dest):
            try:
                with open(desktop_dest, "r", encoding="utf-8", errors="replace") as fh:
                    base_content = fh.read()
            except OSError:
                base_content = original_content

    if not base_content:
        candidates = _linux_desktop_candidates()
        if not candidates:
            # Cannot safely invent Exec=/StartupWMClass without an existing .desktop file
            return False
        src_path, is_user_local = candidates[0]
        try:
            with open(src_path, "r", encoding="utf-8", errors="replace") as fh:
                base_content = fh.read()
        except OSError:
            return False
        desktop_dest = src_path if is_user_local else os.path.join(user_apps, os.path.basename(src_path))
        created = not is_user_local
        original_content = "" if created else base_content

    updated = _linux_update_icon_line(base_content, icon_dest)
    tmp_desktop = desktop_dest + ".tmp"
    try:
        with open(tmp_desktop, "w", encoding="utf-8") as fh:
            fh.write(updated)
        os.replace(tmp_desktop, desktop_dest)
    except Exception as exc:
        print(f"[Onigiri] Linux app icon: could not update desktop entry: {exc}")
        try:
            if os.path.isfile(tmp_desktop):
                os.remove(tmp_desktop)
        except OSError:
            pass
        return False

    _write_persist_state(
        {
            "platform": "linux",
            "desktop_path": desktop_dest,
            "icon_path": icon_dest,
            "created": created,
            "original_content": original_content,
        }
    )
    _linux_run_desktop_db_update(user_apps)
    return True


def _linux_persist_clear() -> bool:
    state = _read_persist_state()
    user_apps = os.path.join(_linux_xdg_data_home(), "applications")
    if state.get("platform") == "linux":
        desktop_path = str(state.get("desktop_path") or "")
        created = bool(state.get("created", False))
        original_content = str(state.get("original_content") or "")
        icon_path = str(state.get("icon_path") or _linux_icon_dest_path())
        if desktop_path and os.path.isfile(desktop_path):
            try:
                if created:
                    os.remove(desktop_path)
                else:
                    tmp = desktop_path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as fh:
                        fh.write(original_content)
                    os.replace(tmp, desktop_path)
            except OSError:
                pass
        if icon_path and os.path.isfile(icon_path):
            try:
                os.remove(icon_path)
            except OSError:
                pass
        _clear_persist_state()
        _linux_run_desktop_db_update(user_apps)
    return True


def _has_persisted_icon() -> bool:
    plat = platform_name()
    if plat == "macos":
        return _bundle_has_custom_icon(_anki_bundle_path())
    if plat == "windows":
        return _windows_has_persisted_icon()
    if plat == "linux":
        return _linux_has_persisted_icon()
    return False


def apply(icon_id=None, *, custom_cfg: dict | None = None, asset_path: str = "") -> bool:
    """Apply the requested runtime icon to Anki on macOS, Windows, or Linux."""
    plat = platform_name()
    if plat == "macos":
        return _apply_macos_icon(icon_id, custom_cfg=custom_cfg, asset_path=asset_path)
    if plat in ("windows", "linux"):
        return _apply_qt_icon(icon_id, custom_cfg=custom_cfg, asset_path=asset_path)
    return False


def _state_signature(icon_id: str, persist: bool, custom_cfg: dict) -> tuple:
    return (
        icon_id,
        bool(persist),
        custom_cfg["shape"],
        custom_cfg["bg_color"],
        custom_cfg["primary_color"],
        custom_cfg["secondary_color"],
        custom_cfg["accent_color"],
        custom_cfg["image_file"],
        custom_cfg["image_fit"],
        custom_cfg["image_bg_color"],
    )


def apply_from_settings(icon_id, persist: bool, custom_cfg: dict | None = None) -> bool:
    """Handle a live change from Settings (skips work when nothing relevant moved)."""
    global _last_settings_state
    plat = platform_name()
    if not plat:
        return False

    chosen = normalize_icon_id(icon_id)
    keep_closed = bool(persist)
    cfg = current_custom_config() if custom_cfg is None else normalize_custom_config(custom_cfg)
    next_state = _state_signature(chosen, keep_closed, cfg)
    if _last_settings_state == next_state:
        return True
    prev_state = _last_settings_state
    _last_settings_state = next_state

    # Render once and reuse the asset path for both runtime and persisted icons.
    asset_path = resolve_icon_asset_path(chosen, custom_cfg=cfg)
    ok = apply(chosen, custom_cfg=cfg, asset_path=asset_path)

    if plat == "macos":
        # Debounce Dock refresh on custom color edits so picking multiple colors
        # in a row only blinks the Dock once after pausing.
        dock_delay = 850 if chosen == CUSTOM_COLORS_ID else 0
        if keep_closed:
            if chosen == DEFAULT_ICON_ID or not asset_path:
                apply_bundle_icon(DEFAULT_ICON_ID, refresh_dock=True, dock_delay_ms=0)
            else:
                apply_bundle_icon(
                    chosen,
                    custom_cfg=cfg,
                    asset_path=asset_path,
                    refresh_dock=True,
                    dock_delay_ms=dock_delay,
                )
        else:
            was_persisting = bool(prev_state[1]) if prev_state is not None else False
            bundle_path = _anki_bundle_path()
            if was_persisting or _bundle_has_custom_icon(bundle_path):
                cleared = apply_bundle_icon(
                    DEFAULT_ICON_ID, bundle_path=bundle_path, refresh_dock=False
                )
                if cleared:
                    _schedule_dock_restart(
                        reassert_icon_id=chosen,
                        reassert_custom_cfg=cfg,
                        delay_ms=0,
                    )
        return ok

    if plat == "windows":
        if keep_closed and chosen != DEFAULT_ICON_ID and asset_path:
            _windows_persist_apply(asset_path)
        elif _windows_has_persisted_icon() or (prev_state is not None and prev_state[1]):
            _windows_persist_clear()
        return ok

    if plat == "linux":
        if keep_closed and chosen != DEFAULT_ICON_ID and asset_path:
            _linux_persist_apply(asset_path)
        elif _linux_has_persisted_icon() or (prev_state is not None and prev_state[1]):
            _linux_persist_clear()
        return ok

    return ok


def refresh() -> bool:
    """Re-apply the saved app icon on startup (macOS, Windows, and Linux)."""
    global _last_settings_state
    plat = platform_name()
    if not plat:
        return False
    chosen = current_icon_id()
    keep_closed = is_persist_enabled()
    cfg = current_custom_config()
    _last_settings_state = _state_signature(chosen, keep_closed, cfg)

    if chosen == DEFAULT_ICON_ID and plat != "macos" and not _qt_custom_icon_applied:
        if _has_persisted_icon():
            if plat == "windows":
                _windows_persist_clear()
            elif plat == "linux":
                _linux_persist_clear()
        return True

    asset_path = resolve_icon_asset_path(chosen, custom_cfg=cfg)
    ok = apply(chosen, custom_cfg=cfg, asset_path=asset_path)
    if keep_closed and chosen != DEFAULT_ICON_ID and asset_path:
        if plat == "macos":
            bundle_path = _anki_bundle_path()
            if bundle_path and not _bundle_has_custom_icon(bundle_path):
                apply_bundle_icon(
                    chosen,
                    custom_cfg=cfg,
                    asset_path=asset_path,
                    bundle_path=bundle_path,
                    refresh_dock=False,
                )
        elif plat == "windows" and not _windows_has_persisted_icon():
            _windows_persist_apply(asset_path)
        elif plat == "linux" and not _linux_has_persisted_icon():
            _linux_persist_apply(asset_path)
    elif not keep_closed and _has_persisted_icon():
        if plat == "windows":
            _windows_persist_clear()
        elif plat == "linux":
            _linux_persist_clear()
    return ok
