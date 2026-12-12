"""Compact Overview actions, preserving Anki commands and keyboard attributes."""
import base64
import html
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ICONS = dict(study="play", options="settings-2", custom="book-open",
                     description="file-text", reveal="eye", rebuild="rotate-cw", empty="trash-2")


@lru_cache(maxsize=128)
def _file_uri(path, modified, size):
    mime = "image/png" if path.suffix.lower() == ".png" else "image/svg+xml"
    return "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def icon_uri(value, key):
    default = "lucide-overview-" + DEFAULT_ICONS[key] + ".svg"
    value = str(value or "system:" + default)
    name = Path(value.removeprefix("system:")).name
    folders = ([ROOT / "system_files/system_icons" / f for f in
                ("available_for_users", "unavailable_for_users")] if value.startswith("system:")
               else [ROOT / "user_files" / f for f in ("icons", "custom_deck_icons")])
    for path in [folder / name for folder in folders] + [ROOT / "system_files/system_icons/available_for_users" / default]:
        try:
            if path.suffix.lower() not in (".svg", ".png"):
                continue
            stat = path.stat()
            return _file_uri(path, stat.st_mtime_ns, stat.st_size)
        except OSError:
            continue
    return ""


def icon_html(conf, key):
    value = str(conf.get("onigiri_overview_icon_" + key) or "")
    color = str(conf.get("onigiri_overview_icon_color_" + key) or "")
    # Tint is intentionally optional: inherit the button's accessible text colour.
    tint = color if re.fullmatch(r"#[0-9a-fA-F]{3,8}", color) else "currentColor"
    if value.startswith("emoji:"):
        return '<span class="onigiri-segment-icon is-emoji" aria-hidden="true">' + html.escape(value[6:]) + '</span>'
    uri = icon_uri(value, key)
    return f'<span class="onigiri-segment-icon" aria-hidden="true" style="background-color:{tint};--segment-icon:url({uri})"></span>'


def compact_actions(markup, conf, *, force=False):
    if not (force or conf.get("onigiri_overview_compact_actions", False)):
        return markup
    buttons = []
    def collect(match):
        tag, attrs, label = match.groups()
        key = ("study" if 'id="study"' in attrs else
               "reveal" if 'id="onigiri-reveal-btn"' in attrs else
               "options" if "opts" in attrs else "custom" if "studymore" in attrs else
               "description" if "description" in attrs else "rebuild" if "refresh" in attrs else "empty")
        title = html.escape(html.unescape(re.sub(r"<[^>]*>", "", label)), quote=True)
        # Existing classes, ids, commands and shortcuts remain intact.
        attrs = re.sub(r'class="([^"]*)"', r'class="\1 onigiri-segment"', attrs)
        if key == "reveal":
            attrs += ' aria-expanded="false"'
        buttons.append('<' + tag + attrs + ' title="' + title + '" aria-label="' + title + '">' + icon_html(conf, key) + '</' + tag + '>')
        return ""
    # The table contains only Onigiri's primary action and the action stack.
    markup = re.sub(r'<(button|a)(\s[^>]*(?:class="[^"]*(?:add-button-dashed|overview-button)[^"]*")[^>]*)>(.*?)</\1>', collect, markup, flags=re.S)
    start = markup.find('<div class="overview-actions-stack')
    if start < 0:
        return markup
    # Stack is the last child of .overview-container; discard its empty wrappers.
    end = markup.rfind('</div>')
    return markup[:start] + '<nav class="onigiri-overview-segments" aria-label="' + html.escape(str(conf.get("_overview_actions_label", "Overview")), quote=True) + '">' + ''.join(buttons) + '</nav>' + markup[end:]
