# Value store for the WebUI settings dialog.
#
# Onigiri keeps settings in three different places and the old PyQt dialog read
# them straight out of live Qt widgets at save time. This module makes that
# addressing explicit instead: every field in `schema.py` carries a `bind`
# descriptor, and this file is the only thing that knows how to read/write one.
#
#   {"kind": "config", "key": "maxHide"}                    -> addon config JSON
#   {"kind": "config", "path": ["colors", "light", "--fg"]}  -> nested config JSON
#   {"kind": "col",    "key": "modern_menu_statsTitle"}      -> mw.col.conf
#   {"kind": "col_path", "key": "onigiri_pomodoro_settings", "path": ["size"]}
#                                                               -> nested mw.col.conf
#   {"kind": "profile", "key": "onigiri_language"}           -> mw.pm.profile
#   {"kind": "game",   "key": "nook_name"}                   -> a gamification
#                                                               manager's own
#                                                               state, via
#                                                               games_state
#
# A `config`/`col` bind may also carry `"asset_dir": "user_files/..."`: the
# value on disk is then a path relative to the add-on root while the page only
# ever sees (and the gallery only ever writes) the bare filename. Onigimon's
# scene background and Mochi's messenger image are stored that way and are read
# back by code outside this dialog, so the stored shape cannot change.
#
# Each auto-save patch is applied to the latest settings, then persisted.
# Failed fields are returned to the page; only successful fields trigger hooks.

import copy
import os

from aqt import mw

from ..core import config


class MissingBinding(Exception):
    pass


def _col_get(col, key, default=None):
    """Read via the modern col.get_config, falling back to the deprecated
    col.conf dict. Mirrors onigiri_renderer._col_conf_get — the real UI reads
    collection config this way, so writes must go through the matching
    _col_set below or the WebUI and the real render disagree on the value."""
    try:
        value = col.get_config(key)
        return default if value is None else value
    except Exception:
        try:
            return col.conf.get(key, default)
        except Exception:
            return default


def _col_set(col, key, value):
    """Use the supported setter; use legacy storage only when it is absent."""
    setter = getattr(col, "set_config", None)
    if callable(setter):
        setter(key, value)
        return
    col.conf[key] = value
    if hasattr(col, "setMod"):
        col.setMod()


class Store:
    """Reads bound fields and persists small auto-save patches."""

    def __init__(self):
        self.config = config.get_config()
        self._collection = getattr(mw, "col", None)
        self._profile = getattr(getattr(mw, "pm", None), "name", None)
        self._bindings = {}        # field id -> bind descriptor
        self._defaults = {}        # field id -> default value

    # ─── registration ──────────────────────────────────────────────────────────

    def register(self, field_id, bind, default=None):
        # The default is recorded even for unbound fields (notes, and anything
        # whose value is display-only), so read() still answers with something
        # sensible instead of None.
        self._defaults[field_id] = default
        if bind:
            self._bindings[field_id] = bind

    # ─── reading ───────────────────────────────────────────────────────────────

    def read(self, field_id):
        """Current value from this field's storage location."""
        bind = self._bindings.get(field_id)
        if bind is None:
            return self._defaults.get(field_id)
        return self._read_bound(bind, self._defaults.get(field_id))

    def _read_bound(self, bind, default):
        value = self._read_raw(bind, default)
        asset_dir = bind.get("asset_dir")
        if asset_dir and isinstance(value, str) and value:
            return os.path.basename(value)
        scale = bind.get("scale")
        if scale and isinstance(value, (int, float)) and not isinstance(value, bool):
            return round(value * scale)
        return value

    def _read_raw(self, bind, default):
        kind = bind.get("kind", "config")
        try:
            if kind == "config":
                return self._read_config(bind, default)
            if kind == "game":
                from . import games_state

                return games_state.read(bind["key"], default)
            if kind == "col":
                if mw is None or mw.col is None:
                    return default
                if bind.get("fallback_key"):
                    default = _col_get(mw.col, bind["fallback_key"], default)
                value = _col_get(mw.col, bind["key"], default)
                return default if value is None else value
            if kind == "col_path":
                if mw is None or mw.col is None:
                    return default
                node = _col_get(mw.col, bind["key"], {})
                for part in bind.get("path", []):
                    if not isinstance(node, dict) or part not in node:
                        return default
                    node = node[part]
                return default if node is None else node
            if kind == "profile":
                if mw is None or mw.pm is None:
                    return default
                return mw.pm.profile.get(bind["key"], default)
        except Exception:
            return default
        return default

    def _read_config(self, bind, default):
        if "key" in bind:
            value = self.config.get(bind["key"], default)
            return default if value is None else value
        node = self.config
        for part in bind.get("path", []):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return default if node is None else node

    def _write_bound(self, bind, value):
        kind = bind.get("kind", "config")
        scale = bind.get("scale")
        if scale and isinstance(value, (int, float)) and not isinstance(value, bool):
            value = value / scale
        asset_dir = bind.get("asset_dir")
        if asset_dir and isinstance(value, str):
            name = os.path.basename(value)
            value = f"{asset_dir.rstrip('/')}/{name}" if name else ""
        if kind == "game":
            from . import games_state

            games_state.write(bind["key"], value)
        elif kind == "config":
            self._write_config(bind, value)
        elif kind == "col":
            # A legacy shared icon tint becomes the light tint. Freeze its old
            # dark value before the first light edit so the two stay independent.
            preserve_key = bind.get("preserve_key")
            if preserve_key and _col_get(mw.col, preserve_key) is None:
                _col_set(mw.col, preserve_key, _col_get(mw.col, bind["key"], ""))
            _col_set(mw.col, bind["key"], value)
        elif kind == "col_path":
            node = copy.deepcopy(_col_get(mw.col, bind["key"], {}))
            if not isinstance(node, dict):
                node = {}
            path = list(bind.get("path", []))
            if not path:
                raise MissingBinding("col_path bind needs a path")
            target = node
            for part in path[:-1]:
                child = target.get(part)
                if not isinstance(child, dict):
                    child = {}
                    target[part] = child
                target = child
            target[path[-1]] = value
            _col_set(mw.col, bind["key"], node)
        elif kind == "profile":
            mw.pm.profile[bind["key"]] = value
        else:
            raise MissingBinding(f"unknown bind kind {kind!r}")

    def _write_config(self, bind, value):
        if "key" in bind:
            self.config[bind["key"]] = value
            return
        path = list(bind.get("path", []))
        if not path:
            raise MissingBinding("config bind needs 'key' or 'path'")
        node = self.config
        for part in path[:-1]:
            nxt = node.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                node[part] = nxt
            node = nxt
        node[path[-1]] = value

    def apply_now(self, values):
        """Return (saved field ids, failures), preserving unrelated newer edits."""
        values = values or {}
        try:
            self.reload()
        except RuntimeError as exc:
            return set(), [(field_id, str(exc)) for field_id in values]
        touched, config_fields, failures = set(), set(), []
        for field_id, value in values.items():
            try:
                bind = self._bindings.get(field_id)
                if bind is None:
                    raise MissingBinding("no binding registered")
                self._write_bound(bind, value)
                touched.add(field_id)
                if bind.get("kind", "config") == "config":
                    config_fields.add(field_id)
            except Exception as exc:
                failures.append((field_id, repr(exc)))
        if config_fields:
            try:
                self.write_config()
            except Exception as exc:
                touched.difference_update(config_fields)
                failures.extend((field_id, repr(exc)) for field_id in sorted(config_fields))
                self.config = config.get_config()
        return touched, failures

    def _check_profile(self):
        if (getattr(mw, "col", None) is not self._collection
                or getattr(getattr(mw, "pm", None), "name", None) != self._profile):
            raise RuntimeError("The Anki profile changed; reopen Onigiri settings.")

    def reload(self):
        self._check_profile()
        self.config = config.get_config()

    def write_config(self):
        self._check_profile()
        if config.write_config(self.config) is False:
            raise OSError("Could not save Onigiri settings.")
