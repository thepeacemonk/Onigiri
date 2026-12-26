"""Build a distributable without personal saves or the attached snapshots.

Usage: python3 tools/build_addon.py /absolute/path/Onigiri.ankiaddon
"""
from pathlib import Path
import argparse
import json
import time
import zipfile


ROOT = Path(__file__).resolve().parents[1]
RELEASE_DIRS = {
    "api", "bento_widgets", "core", "decks", "dialogs", "gamification",
    "integrations", "rendering", "settings_web", "study_tools", "system_files",
    "kome_stats", "kome_theme", "ui_kit", "version_manager", "web",
}
RELEASE_FILES = {"__init__.py", "sidebar_api.py", "LICENSE.txt", "README.md"}
EXCLUDED_PREFIXES = ("integrations/apps_script/",)


def build_addon(destination, root=ROOT):
    root = Path(root).resolve()
    destination = Path(destination).resolve()
    if destination == root or root in destination.parents:
        raise ValueError("Write the release outside the installed add-on directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        # Anki uses mod when comparing a local install with the AnkiWeb copy.
        # An unstamped build prompts to reinstall the older public release.
        manifest.setdefault("mod", int(time.time()))
        if manifest.get("version"):
            manifest.setdefault("human_version", manifest["version"])
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
            for source in sorted(root.rglob("*")):
                if not source.is_file() or source.is_symlink():
                    continue
                relative = source.relative_to(root)
                if relative.parts[0] not in RELEASE_DIRS and relative.as_posix() not in RELEASE_FILES:
                    continue
                rel_posix = relative.as_posix()
                if any(rel_posix.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
                    continue
                if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
                    continue
                if source.suffix.lower() in {".pyc", ".bak", ".log", ".corrupt", ".ankiaddon", ".psd"} or ".tmp" in source.name:
                    continue
                archive.write(source, rel_posix)
            # Distribute release metadata and an empty user-files template.
            archive.writestr("config.json", json.dumps({}))
            archive.writestr("user_files/README.txt",
                             "Onigiri stores your personal settings and imported files here.\n"
                             "Anki preserves this folder when updating the same add-on.\n")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(build_addon(args.destination))
