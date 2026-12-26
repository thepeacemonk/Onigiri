import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import uuid
import zipfile
from collections import OrderedDict
from dataclasses import dataclass

from aqt import mw

from . import config
from . import safe_storage


SYNC_MANIFEST = "_onigiri_sync_manifest.json"
SYNC_FORMAT_VERSION = 3
SYNC_FILE_PREFIX = "_onigiri_sync_"
DEVICE_FILE_PREFIX = SYNC_FILE_PREFIX + "device_"

SYNC_CATEGORY_FLAGS = {
    "theme": "ankiweb_sync_theme",
    "profile": "ankiweb_sync_profile",
    "games": "ankiweb_sync_games",
    "study_tools": "ankiweb_sync_study_tools",
    "assets": "ankiweb_sync_assets",
    "layout": "ankiweb_sync_layout",
}

GAME_CONFIG_KEYS = {
    "achievements", "daily_special", "focusDango", "gamification",
    "hexagon_land", "hexagon_world", "mochi_messages", "onigimon",
    "restaurant_level",
}
PROFILE_CONFIG_KEYS = {
    "lastBirthdayShown", "onigiriProfile", "showCongratsProfileBar",
    "showHeatmapOnProfile", "showOverviewProfileBar", "userBirthday", "userName",
}
STUDY_TOOL_CONFIG_KEYS = {
    "hashi_notes", "onigiri_pomodoro_show_in_reviewer_header", "prep_station",
    "study_tools_visibility",
}
LAYOUT_CONFIG_KEYS = {
    "externalWidgetIdentity", "externalWidgetLayout", "onigiriDecklineAutoEmbed",
    "onigiriWidgetLayout", "sidebarButtonLayout", "sidebarCollapsed",
    "sidebarPosition", "unifiedGridRows",
}
LOCAL_CONFIG_KEYS = {
    "settings_complexity", "settings_sidebar_collapsed", "window_settings",
}
LAYOUT_TOKENS = (
    "_collapsed", "_font_size", "_gap", "_grid", "_height", "_layout", "_margin",
    "_position", "_scale", "_spacing", "_span", "_width",
)
NESTED_LAYOUT_KEYS = {
    "column", "column_count", "columns", "font_size", "font_scale", "gap",
    "height", "margin", "offset", "orientation", "padding", "position", "row",
    "row_span", "rows", "scale", "size", "spacing", "width",
}

ASSET_DIRS = {
    "custom_deck_icons", "fonts", "icons", "main_bg", "profile", "profile_bg",
    "mochi_messenger", "onigimon_backgrounds", "reviewer_bar_bg", "reviewer_bg",
    "sidebar_bg", "sprites", "toolbar_bg", "user_themes", "prep_station_bg",
    "prep_station_thumbnails",
}
GAME_FILE_PREFIXES = (
    "gamification_", "hexagon_land_", "mochi_history_", "onigimon_",
)
STUDY_TOOL_DIRS = {"hashi_notes", "pomodoro", "pomodoro_sounds", "prep_station"}
COLLECTION_MIRRORS = {"pomodoro/settings.json", "pomodoro/sessions.json", "prep_station/plans.json"}


def _deep_merge(target, source):
    for key, value in (source or {}).items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = copy.deepcopy(value)


def _is_layout_key(key):
    lowered = str(key or "").lower()
    return key in LAYOUT_CONFIG_KEYS or any(token in lowered for token in LAYOUT_TOKENS)


def _addon_config_category(key):
    if key in LOCAL_CONFIG_KEYS or str(key).startswith("ankiweb_sync_"):
        return None
    if key in GAME_CONFIG_KEYS:
        return "games"
    if key in PROFILE_CONFIG_KEYS:
        return "profile"
    if key in STUDY_TOOL_CONFIG_KEYS or str(key).startswith("onigiri_pomodoro_"):
        return "study_tools"
    if _is_layout_key(key):
        return "layout"
    return "theme"


def _nested_layout_key(key):
    lowered = str(key or "").lower()
    return lowered in NESTED_LAYOUT_KEYS or any(token in lowered for token in LAYOUT_TOKENS)


def _split_nested_layout(value):
    """Return (portable, layout) copies of a nested config value."""
    if not isinstance(value, dict):
        return copy.deepcopy(value), None
    portable = {}
    layout = {}
    for key, child in value.items():
        if _nested_layout_key(key):
            layout[key] = copy.deepcopy(child)
            continue
        portable_child, layout_child = _split_nested_layout(child)
        portable[key] = portable_child
        if layout_child:
            layout[key] = layout_child
    return portable, (layout or None)


def _is_onigiri_collection_key(key):
    text = str(key or "")
    return text.startswith(("modern_menu_", "onigiri_")) or text in {
        "heatmapDefaultView", "heatmapShowMonths", "heatmapShowStreak",
        "heatmapShowWeekHeader", "heatmapShowWeekdays", "heatmapWeekStart",
        "heatmapParticlesAnimation",
    }


def _collection_config_category(key):
    text = str(key or "")
    if text.startswith(("modern_menu_profile_", "onigiri_profile_")) or text in {
        "modern_menu_hide_profile_bar", "modern_menu_userName",
    }:
        return "profile"
    if text.startswith(("onigiri_prep_station_", "onigiri_hashi_", "onigiri_pomodoro_")):
        return "study_tools"
    if _is_layout_key(text):
        return "layout"
    return "theme"


def _file_category(relative_path):
    path = str(relative_path or "").replace("\\", "/").lstrip("/")
    if not path or path == SYNC_MANIFEST:
        return None
    parts = path.split("/")
    name = parts[-1]
    top = parts[0]
    if (
        name.startswith("settings_")
        or name in {"sync_state.json", ".DS_Store"}
        or name.endswith((".bak", ".corrupt", ".log"))
        or ".tmp" in name
        or top == "_qss_icon_cache"
    ):
        return None
    if top in ASSET_DIRS:
        return "assets"
    if top in STUDY_TOOL_DIRS:
        return "study_tools"
    if any(name.startswith(prefix) for prefix in GAME_FILE_PREFIXES):
        return "games"
    return None


@dataclass(frozen=True)
class CloudArchive:
    path: str
    manifest: dict
    versions: dict


class SyncManager:
    """Category-aware Onigiri data sync through Anki's media bridge."""

    def __init__(self):
        self._user_files_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "user_files")
        self._state_file = os.path.join(self._user_files_dir, "sync_state.json")
        self._device_id = None
        self._migrate_legacy_state_file()

    def _migrate_legacy_state_file(self):
        legacy = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".onigiri_sync_state.json")
        if os.path.exists(legacy) and not os.path.exists(self._state_file):
            try:
                os.makedirs(self._user_files_dir, exist_ok=True)
                shutil.copy2(legacy, self._state_file)
            except OSError as exc:
                print(f"Onigiri Sync: could not migrate sync state: {exc}")

    def _load_state(self):
        state = safe_storage.read_json(self._state_file, default={})
        return state if isinstance(state, dict) else {}

    def _profile_state(self, state):
        return state.setdefault("profiles", {}).setdefault(mw.pm.name, {})

    def _identity(self):
        if self._device_id is None:
            state = self._load_state()
            saved = state.get("device")
            try:
                self._device_id = uuid.UUID(saved).hex
            except (AttributeError, ValueError, TypeError):
                state["device"] = uuid.uuid4().hex
                if not safe_storage.atomic_write_json(self._state_file, state):
                    raise OSError("Could not save the Onigiri sync device identifier")
                self._device_id = state["device"]
        return self._device_id

    _FILE_HASH_CACHE: "OrderedDict[str, tuple]" = OrderedDict()
    _FILE_HASH_CACHE_MAX = 2048
    _PRECOMPRESSED_EXTS = frozenset({
        ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif",
        ".mp3", ".mp4", ".m4a", ".ogg", ".opus", ".wav", ".flac", ".webm",
        ".woff", ".woff2", ".zip", ".gz", ".bz2", ".xz",
    })

    @classmethod
    def _file_hash(cls, path):
        try:
            st = os.stat(path)
            sig = (st.st_mtime_ns, st.st_size)
        except OSError:
            sig = None
        if sig is not None:
            cached = cls._FILE_HASH_CACHE.get(path)
            if cached is not None and cached[0] == sig:
                cls._FILE_HASH_CACHE.move_to_end(path)
                return cached[1]
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        result = digest.hexdigest()
        if sig is not None:
            cls._FILE_HASH_CACHE[path] = (sig, result)
            cls._FILE_HASH_CACHE.move_to_end(path)
            while len(cls._FILE_HASH_CACHE) > cls._FILE_HASH_CACHE_MAX:
                cls._FILE_HASH_CACHE.popitem(last=False)
        return result

    def _save_state(self, versions, signature):
        state = self._load_state()
        self._profile_state(state).update(versions=versions, signature=signature)
        if not safe_storage.atomic_write_json(self._state_file, state):
            raise OSError("Could not save the Onigiri sync state")

    def is_enabled(self):
        return bool(config.get_config_readonly().get("ankiweb_sync_enabled", False))

    def categories(self, conf=None):
        conf = conf if isinstance(conf, dict) else config.get_config_readonly()
        return {
            category: bool(conf.get(flag, category != "layout"))
            for category, flag in SYNC_CATEGORY_FLAGS.items()
        }

    def get_sync_file_path(self):
        if not mw.col:
            return None
        return os.path.join(mw.col.media.dir(), f"{DEVICE_FILE_PREFIX}{self._identity()}.zip")

    def _files_for_profile(self, enabled):
        profile = mw.pm.name
        for root, _, files in os.walk(self._user_files_dir):
            for filename in files:
                source = os.path.join(root, filename)
                relative = os.path.relpath(source, self._user_files_dir).replace(os.sep, "/")
                # Anki already transfers the live collection keys. The local
                # recovery copies must not compete with them on another device.
                if relative in COLLECTION_MIRRORS or (relative.startswith("hashi_notes/") and filename.endswith(".json")):
                    continue
                if enabled.get(_file_category(relative)) and self._map_file(relative, profile):
                    yield relative, source

    @staticmethod
    def _map_file(relative, source_profile):
        for prefix in GAME_FILE_PREFIXES:
            if relative.startswith(prefix) and "/" not in relative:
                if relative != f"{prefix}{source_profile}.json":
                    return None
                return f"{prefix}{mw.pm.name}.json"
        return relative

    def _settings_manifest(self, conf, enabled):
        addon_groups = {category: {} for category in SYNC_CATEGORY_FLAGS}
        for key, value in conf.items():
            category = _addon_config_category(key)
            if not category:
                continue
            if category == "layout":
                if enabled.get("layout"):
                    addon_groups["layout"][key] = copy.deepcopy(value)
                continue
            portable, layout = _split_nested_layout(value)
            if enabled.get(category):
                addon_groups[category][key] = portable
            if enabled.get("layout") and layout is not None:
                addon_groups["layout"][key] = layout

        collection_groups = {category: {} for category in SYNC_CATEGORY_FLAGS}
        collection_conf = safe_storage.collection_config_snapshot(mw.col)
        for key, value in collection_conf.items():
            if not _is_onigiri_collection_key(key):
                continue
            category = _collection_config_category(key)
            if enabled.get(category):
                collection_groups[category][key] = copy.deepcopy(value)

        return {
            "format": SYNC_FORMAT_VERSION,
            "created_at": time.time(),
            "profile": str(getattr(mw.pm, "name", "") or ""),
            "categories": enabled,
            "addon_config": {key: value for key, value in addon_groups.items() if value},
            "collection_config": {key: value for key, value in collection_groups.items() if value},
        }

    def _content_signature(self, conf=None, enabled=None, manifest=None):
        conf = conf if isinstance(conf, dict) else config.get_config_readonly()
        enabled = enabled if isinstance(enabled, dict) else self.categories(conf)
        manifest = manifest or self._settings_manifest(conf, enabled)
        stable_manifest = {
            "categories": enabled,
            "addon_config": manifest.get("addon_config", {}),
        }
        digest = hashlib.sha256(
            json.dumps(
                stable_manifest, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), default=str,
            ).encode("utf-8")
        )
        for relative, source in sorted(self._files_for_profile(enabled)):
            digest.update(relative.encode("utf-8"))
            digest.update(self._file_hash(source).encode("ascii"))
        return digest.hexdigest()

    @staticmethod
    def _include_versions(target, versions):
        for device, sequence in versions.items():
            target[device] = max(target.get(device, 0), sequence)

    def _read_archive(self, path):
        with zipfile.ZipFile(path) as archive:
            manifest = self._read_manifest(archive)
            if manifest is None:
                if SYNC_MANIFEST in archive.namelist():
                    raise ValueError("Invalid Onigiri sync manifest")
                source_profile = os.path.basename(path)[len(SYNC_FILE_PREFIX):-4]
                manifest = self._legacy_manifest(archive, source_profile)
            if manifest.get("format") == SYNC_FORMAT_VERSION:
                versions = manifest.get("versions")
                device = manifest.get("device")
                if (
                    not isinstance(versions, dict)
                    or not isinstance(device, str)
                    or device not in versions
                    or not all(type(value) is int and value > 0 for value in versions.values())
                    or os.path.basename(path) != f"{DEVICE_FILE_PREFIX}{device}.zip"
                ):
                    raise ValueError("Invalid Onigiri sync version")
            elif manifest.get("format", 1) in (1, 2):
                versions = {"legacy_" + self._file_hash(path): 1}
                manifest.setdefault("profile", os.path.basename(path)[len(SYNC_FILE_PREFIX):-4])
                manifest.setdefault("created_at", os.path.getmtime(path))
            else:
                raise ValueError("Unsupported Onigiri sync archive format")
        return CloudArchive(path, manifest, versions)

    def cloud_archive(self):
        """Pick a remote snapshot that has not already been applied or resolved."""
        own_path = self.get_sync_file_path()
        if own_path is None:
            return None
        known = self._profile_state(self._load_state()).get("versions", {})
        candidates = []
        for filename in os.listdir(os.path.dirname(own_path)):
            if not filename.startswith(SYNC_FILE_PREFIX) or not filename.endswith(".zip"):
                continue
            path = os.path.join(os.path.dirname(own_path), filename)
            if path == own_path:
                continue
            try:
                candidate = self._read_archive(path)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                print(f"Onigiri Sync: ignoring unreadable snapshot {filename}: {exc}")
                continue
            if any(sequence > known.get(device, 0) for device, sequence in candidate.versions.items()):
                candidates.append(candidate)
        if candidates:
            # A descendant already includes the decisions made for its
            # ancestors. Use time only to order independent copies for review.
            def rank(candidate):
                created = candidate.manifest.get("created_at", 0)
                return sum(candidate.versions.values()), created if isinstance(created, (int, float)) else 0, candidate.path

            return max(candidates, key=rank)
        return None

    def needs_resolution(self, cloud):
        profile = self._profile_state(self._load_state())
        baseline = profile.get("signature")
        if not baseline or self._content_signature() != baseline:
            return True
        # A newer descendant can be downloaded automatically. Concurrent
        # snapshots can each contain edits the other has never received.
        return any(
            sequence > cloud.versions.get(device, 0)
            for device, sequence in profile.get("versions", {}).items()
        )

    def media_has_synced(self):
        return bool(mw.col and self._profile_state(self._load_state()).get("media_ready"))

    def mark_media_synced(self):
        state = self._load_state()
        profile = self._profile_state(state)
        if not profile.get("media_ready"):
            profile["media_ready"] = True
            safe_storage.atomic_write_json(self._state_file, state)

    def pack_user_files(self, force=False, resolved=None):
        """Publish this device's selected data without overwriting a peer's archive."""
        if not mw.col or not safe_storage.flush_pending():
            return False
        if not force and self.cloud_archive() is not None:
            return False
        temp_zip = None
        conf = config.get_config_readonly()
        enabled = self.categories(conf)
        try:
            sync_path = self.get_sync_file_path()
            manifest = self._settings_manifest(conf, enabled)
            local_signature = self._content_signature(conf, enabled, manifest)
            profile = self._profile_state(self._load_state())
            device = self._identity()
            versions = dict(profile.get("versions", {}))
            if (not force and profile.get("signature") == local_signature
                    and (os.path.isfile(sync_path) or device not in versions)):
                return True

            if os.path.isfile(sync_path):
                try:
                    self._include_versions(versions, self._read_archive(sync_path).versions)
                except (OSError, ValueError, zipfile.BadZipFile):
                    pass  # The selected local data can repair our own snapshot.
            if resolved is not None:
                if self._read_archive(resolved.path).versions != resolved.versions:
                    return False
                self._include_versions(versions, resolved.versions)
            versions[device] = versions.get(device, 0) + 1
            manifest.update(device=device, versions=versions)

            temp_zip = sync_path + ".tmp"
            with zipfile.ZipFile(temp_zip, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(SYNC_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
                for relative, source in self._files_for_profile(enabled):
                    ext = os.path.splitext(source)[1].lower()
                    compress_type = zipfile.ZIP_STORED if ext in self._PRECOMPRESSED_EXTS else zipfile.ZIP_DEFLATED
                    archive.write(source, relative, compress_type=compress_type)
            os.replace(temp_zip, sync_path)
            self._save_state(versions, local_signature)
            return True
        except Exception as exc:
            print(f"Onigiri Sync: Failed to pack files: {exc}")
            try:
                if temp_zip and os.path.exists(temp_zip):
                    os.remove(temp_zip)
            except OSError:
                pass
            return False

    def _read_manifest(self, archive):
        try:
            payload = json.loads(archive.read(SYNC_MANIFEST).decode("utf-8"))
            return payload if isinstance(payload, dict) else None
        except Exception:
            return None

    def _legacy_manifest(self, archive, profile_name=""):
        """Convert a pre-v2 full-folder archive into selective config groups."""
        settings_names = [
            name for name in archive.namelist()
            if os.path.basename(name).startswith("settings_") and name.endswith(".json")
            and not name.endswith((".bak", ".corrupt"))
        ]
        if not settings_names:
            return {"addon_config": {}, "collection_config": {}}
        preferred = f"settings_{profile_name}.json"
        settings_name = next(
            (name for name in settings_names if os.path.basename(name) == preferred),
            settings_names[0] if len(settings_names) == 1 else None,
        )
        if settings_name is None:
            return {"addon_config": {}, "collection_config": {}}
        try:
            legacy_conf = json.loads(archive.read(settings_name).decode("utf-8"))
        except Exception:
            legacy_conf = {}
        groups = {category: {} for category in SYNC_CATEGORY_FLAGS}
        for key, value in (legacy_conf.items() if isinstance(legacy_conf, dict) else ()):
            category = _addon_config_category(key)
            if not category:
                continue
            if category == "layout":
                groups["layout"][key] = value
                continue
            portable, layout = _split_nested_layout(value)
            if portable is not None:
                groups[category][key] = portable
            if layout is not None:
                groups["layout"][key] = layout
        source_profile = os.path.basename(settings_name)[len("settings_"):-len(".json")]
        return {"addon_config": groups, "collection_config": {}, "profile": source_profile}

    def _apply_manifest(self, manifest, enabled):
        local_conf = config.get_config()
        groups = manifest.get("addon_config") or {}
        original_conf = copy.deepcopy(local_conf)
        for category in SYNC_CATEGORY_FLAGS:
            patch = groups.get(category)
            if not enabled.get(category) or not isinstance(patch, dict):
                continue
            for key, value in patch.items():
                key_category = _addon_config_category(key)
                if key_category is None:
                    continue
                if category == "layout" and key_category != "layout":
                    if isinstance(value, dict) and isinstance(local_conf.get(key), dict):
                        _deep_merge(local_conf[key], value)
                elif category == key_category:
                    local_conf[key] = copy.deepcopy(value)
                    if category != "layout" and isinstance(value, dict):
                        _, local_layout = _split_nested_layout(original_conf.get(key))
                        _deep_merge(local_conf[key], local_layout)
        if local_conf != original_conf and not config.write_config(local_conf):
            raise OSError("Could not save the synchronized Onigiri settings")

        if manifest.get("format") == SYNC_FORMAT_VERSION:
            return
        # Legacy media snapshots can recover missing data. Anki's own sync
        # already handled the live collection and may have a newer value.
        local_collection = safe_storage.collection_config_snapshot(mw.col)
        for category, patch in (manifest.get("collection_config") or {}).items():
            if not enabled.get(category) or not isinstance(patch, dict):
                continue
            for key, value in patch.items():
                if _is_onigiri_collection_key(key) and key not in local_collection:
                    config.set_collection_config(key, value)

    def _extract_selected_files(self, archive, enabled, source_profile, apply_settings):
        root = os.path.realpath(self._user_files_dir)
        os.makedirs(root, exist_ok=True)
        # Verify all selected files can be read before replacing any local file.
        with tempfile.TemporaryDirectory(dir=root, prefix=".sync-") as staging:
            replacements = {}
            for info in archive.infolist():
                if info.is_dir():
                    continue
                relative = info.filename.replace("\\", "/")
                if not enabled.get(_file_category(relative)):
                    continue
                mapped = self._map_file(relative, source_profile)
                if mapped is None:
                    continue
                target = os.path.realpath(os.path.join(root, *mapped.split("/")))
                if (any(part in {"", ".", ".."} for part in mapped.split("/"))
                        or not target.startswith(root + os.sep) or target in replacements):
                    raise ValueError("Invalid Onigiri sync file path")
                temp_target = os.path.join(staging, str(len(replacements)))
                with archive.open(info, "r") as source, open(temp_target, "wb") as destination:
                    shutil.copyfileobj(source, destination)
                replacements[target] = temp_target
            applied = []
            try:
                for target, temp_target in replacements.items():
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    backup = None
                    if os.path.exists(target):
                        backup = temp_target + ".bak"
                        shutil.copy2(target, backup)
                    os.replace(temp_target, target)
                    applied.append((target, backup))
                apply_settings()
            except Exception:
                for target, backup in reversed(applied):
                    if backup is None:
                        os.remove(target)
                    else:
                        os.replace(backup, target)
                raise

    def unpack_user_files(self, cloud=None):
        """Merge enabled cloud categories while preserving local-only layout."""
        if not mw.col:
            return False
        cloud = cloud or self.cloud_archive()
        if cloud is None:
            return False
        enabled = self.categories(config.get_config_readonly())
        try:
            if not safe_storage.flush_pending():
                return False
            if self._read_archive(cloud.path).versions != cloud.versions:
                return False
            safe_storage.backup_before_upgrade()
            with zipfile.ZipFile(cloud.path, "r") as archive:
                self._extract_selected_files(
                    archive, enabled, cloud.manifest.get("profile", ""),
                    lambda: self._apply_manifest(cloud.manifest, enabled),
                )
            self._invalidate_loaded_state()
            versions = dict(self._profile_state(self._load_state()).get("versions", {}))
            self._include_versions(versions, cloud.versions)
            self._save_state(versions, self._content_signature())
            return True
        except Exception as exc:
            print(f"Onigiri Sync: Failed to unpack files: {exc}")
            return False

    @staticmethod
    def _invalidate_loaded_state():
        """Prevent a pre-sync in-memory game from saving over imported data."""
        config.invalidate_config_cache()
        addon = __package__.rsplit(".", 1)[0]
        module = sys.modules.get(addon + ".gamification.gamification")
        game = getattr(module, "_gamification_data", None)
        if game is not None:
            game.reload()
        for name, attribute in (("onigimon", "_state"), ("hexagon_land", "_state_cache")):
            module = sys.modules.get(addon + ".gamification." + name)
            manager = getattr(module, "manager", None)
            if manager is not None:
                setattr(manager, attribute, None)
        module = sys.modules.get(addon + ".gamification.mochi_messages")
        if module is not None:
            module._HISTORY_CACHE = None
        module = sys.modules.get(addon + ".gamification.nook_level")
        manager = getattr(module, "manager", None)
        if manager is not None:
            manager.invalidate_daily_cache()

    def get_local_mtime(self):
        """Latest selected source timestamp, excluding local sync bookkeeping."""
        enabled = self.categories(config.get_config_readonly())
        latest = 0
        for _, source in self._files_for_profile(enabled):
            try:
                latest = max(latest, os.path.getmtime(source))
            except OSError:
                pass
        settings_categories = (
            "theme", "profile", "games", "study_tools", "layout",
        )
        if any(enabled.get(category) for category in settings_categories):
            try:
                latest = max(latest, os.path.getmtime(config._get_settings_path()))
            except OSError:
                pass
        return latest

    def get_cloud_mtime(self, cloud=None):
        cloud = cloud or self.cloud_archive()
        if cloud is None:
            return 0
        created = cloud.manifest.get("created_at")
        if isinstance(created, (int, float)) and 0 < created <= time.time() + 86400:
            return created
        try:
            return os.path.getmtime(cloud.path)
        except OSError:
            return 0


onigiri_sync = SyncManager()
