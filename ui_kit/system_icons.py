"""Catalog of bundled icons offered by the icon pickers."""

import os


# Retain these assets at their existing paths for feature defaults and saved icons.
_RESERVED_ICONS = frozenset({
    "lucide-calendar-check.svg",
    "lucide-droplet.svg",
    "lucide-flame.svg",
    "lucide-inbox.svg",
    "lucide-moon.svg",
    "moon.svg",
    "onigiri.svg",
    "pomodoro.svg",
    "stats-widget-pace.svg",
    "stats-widget-retention.svg",
    "stats-widget-studied.svg",
    "stats-widget-time.svg",
})

_GROUP_CACHE = {}


def pickable_system_icons(directory):
    """List the selectable SVG filenames in the public icon directory."""
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    return sorted(
        name for name in names
        if name.lower().endswith(".svg")
        and name.lower() not in _RESERVED_ICONS
        and os.path.isfile(os.path.join(directory, name))
    )


def system_icon_group(filepath):
    """Classify a bundled SVG as 'duoicons' (layered/outlined) or 'solid'."""
    try:
        mtime_ns = os.stat(filepath).st_mtime_ns
    except OSError:
        return "solid"
    cached = _GROUP_CACHE.get(filepath)
    if cached is not None and cached[0] == mtime_ns:
        return cached[1]
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as handle:
            content = handle.read()
        group = "duoicons" if "opacity=" in content else "solid"
    except OSError:
        group = "solid"
    _GROUP_CACHE[filepath] = (mtime_ns, group)
    return group


def system_icon_group_map(directory, names=None):
    """Return {filename: 'solid' | 'duoicons'} for pickable icons in directory."""
    if names is None:
        names = pickable_system_icons(directory)
    return {
        name: system_icon_group(os.path.join(directory, name))
        for name in names
    }
