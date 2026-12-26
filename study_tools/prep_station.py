"""
Prep Station — Study Planner for Onigiri

Storage model (mirrors Hashi Notes):
  1. mw.col.conf[PREP_STATION_CONF_KEY] — source of truth. Lives inside
     collection.anki2, so it syncs via AnkiWeb collection sync (unlike
     config.json, which is local-only to this profile/computer).
  2. user_files/prep_station/plans.json — local mirror. Rides the existing
     Onigiri media-zip sync (sync.py), so plans are also safe on disk.
"""

from __future__ import annotations

import html
import json
import math
import os
import time
import uuid
from datetime import date, datetime, timedelta

from aqt import gui_hooks, mw
from aqt.qt import (
    QColor, QDialog, QFileDialog, QVBoxLayout,
)
from aqt.webview import AnkiWebView
from PyQt6.QtCore import QLocale

from ..core import config
from ..core import safe_storage
from ..rendering.theme_palette import utility_chrome_palette
from ..ui_kit.system_icons import pickable_system_icons, system_icon_group_map
from .prep_station_math import (
    DEFAULT_DESIRED_RETENTION,
    DEFAULT_FSRS_PARAMETERS,
    FsrsSettings,
    ProjectionCard,
    calculate_plan_projection,
    evenly_spaced_arrival_days,
)
from ..core.translations import tr, current_locale

_dialog: "PrepStationDialog | None" = None

PREP_STATION_CONF_KEY = "onigiri_prep_station_plans"
PREP_STATION_SUSPENDED_KEY = "onigiri_prep_station_include_suspended"
PREP_STATION_CHART_NUMBERS_KEY = "onigiri_prep_station_chart_numbers"
PREP_STATION_WEEK_START_KEY = "onigiri_prep_station_week_start"
PREP_THUMBNAIL_DIR = "prep_station_thumbnails"

# revlog.type / RevlogEntry.ReviewKind values used for actual card answers.
# Manual and rescheduled entries (4/5) are deliberately excluded: they change
# scheduling history, but the learner did not answer a card.
REVIEW_KINDS = (
    ("learning", 0),
    ("review", 1),
    ("relearning", 2),
    ("filtered", 3),
)

MOTIVATIONAL_PHRASES = [
    "Small steps every day add up to big results.",
    "Discipline beats motivation when motivation runs out.",
    "Your future self is built by what you study today.",
    "Progress, not perfection.",
    "One more card. One more rep. One step closer.",
    "Consistency compounds — keep showing up.",
    "You don't have to be perfect, just consistent.",
    "Hard things become easy with repetition.",
    "Review today so exam day feels easy.",
    "The pace you keep today shapes the score you get tomorrow.",
    "A little bit, every day, beats a lot, some days.",
    "You're not behind. You're exactly where today's effort puts you.",
]


# ─── Persistence (mw.col.conf — syncs via AnkiWeb) ───────────────────────────

def _get_plans() -> list:
    if not mw or not mw.col:
        return []
    try:
        return list(mw.col.conf.get(PREP_STATION_CONF_KEY, []))
    except Exception:
        return []


def _save_plans(plans: list) -> None:
    if not mw or not mw.col:
        return
    try:
        from ..core import config as _onigiri_config
        _onigiri_config.set_collection_config(PREP_STATION_CONF_KEY, plans)
    except Exception as e:
        print(f"Prep Station: save error: {e}")
    _invalidate_plan_pace_cache()
    _write_json_mirror(plans)


# ─── Persistence: user_files JSON mirror ──────────────────────────────────────

def _mirror_dir():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "user_files", "prep_station")
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass
    return path


def _write_json_mirror(plans: list) -> None:
    try:
        path = os.path.join(_mirror_dir(), "plans.json")
        safe_storage.atomic_write_json(path, plans)
    except Exception as e:
        print(f"Prep Station: mirror write error: {e}")


# ─── Anki data helpers ────────────────────────────────────────────────────────

def _get_deck_names() -> list:
    if not mw or not mw.col:
        return []
    try:
        return sorted([d.name for d in mw.col.decks.all_names_and_ids()])
    except Exception:
        return []


def _get_deck_options() -> list[dict]:
    """Return the deck rows used by the WebUI picker.

    Keep the same icon resolution as the real deck browser, including per-deck
    custom icons and the configured folder/deck/subdeck defaults.  The full
    path remains available for search/tooltips while the visible label is the
    leaf name, which keeps deeply nested collections readable.
    """
    if not mw or not mw.col:
        return []
    try:
        from .prep_station_ui import deck_icon_value

        decks = sorted(mw.col.decks.all_names_and_ids(), key=lambda item: item.name.casefold())
        custom_icons = mw.col.conf.get("onigiri_custom_deck_icons", {}) or {}
        parent_names = set()
        for deck in decks:
            parts = str(deck.name).split("::")
            for idx in range(1, len(parts)):
                parent_names.add("::".join(parts[:idx]))
        options = []
        for deck in decks:
            name = str(deck.name)
            has_children = name in parent_names
            icon_value = str(deck_icon_value(name, has_children) or "deck.svg")
            if icon_value in {"deck.svg", "folder.svg", "subdeck.svg", "filtered-deck.svg"}:
                icon_value = "system-unavailable:" + icon_value
            custom = custom_icons.get(str(deck.id), {}) if isinstance(custom_icons, dict) else {}
            # Mirror the deck browser's linked/separate light-dark tint.  A
            # legacy entry may only have ``color``; in that case it remains the
            # fallback for both modes.
            icon_color = str(
                (custom.get("colorDark") if _is_dark_mode() else custom.get("color"))
                or custom.get("color")
                or _accent_color()
            )
            options.append({
                "name": name,
                "label": name.rsplit("::", 1)[-1],
                "depth": name.count("::"),
                "icon": icon_value,
                "iconColor": icon_color,
            })
        return options
    except Exception as exc:
        print(f"Prep Station: deck picker error: {exc}")
        return [{"name": name, "label": name.rsplit("::", 1)[-1], "depth": name.count("::"), "icon": "system-unavailable:deck.svg", "iconColor": _accent_color()} for name in _get_deck_names()]


def _get_deck_card_counts(deck_names: list) -> dict:
    if not mw or not mw.col or not deck_names:
        return {}
    result = {
        name: {"new": 0, "due": 0, "susp": 0, "young": 0, "mature": 0, "total": 0}
        for name in deck_names
    }
    try:
        all_decks = mw.col.decks.all_names_and_ids()
        did_to_targets = {}
        all_dids = set()
        for name in deck_names:
            prefix = name + "::"
            for d in all_decks:
                if d.name == name or d.name.startswith(prefix):
                    did_to_targets.setdefault(d.id, []).append(name)
                    all_dids.add(d.id)
        if not all_dids:
            return result
        dids_str = ",".join(str(d) for d in all_dids)
        rows = mw.col.db.all(
            "SELECT did, queue, type, CASE WHEN ivl >= 21 THEN 1 ELSE 0 END, count(*) "
            f"FROM cards WHERE did IN ({dids_str}) GROUP BY did, queue, type, ivl >= 21"
        )
        for did, queue, card_type, is_mature, cnt in rows:
            for target_name in did_to_targets.get(did, ()):
                bucket = result[target_name]
                bucket["total"] += cnt
                if queue == 0:
                    bucket["new"] += cnt
                elif queue in (1, 2, 3):
                    bucket["due"] += cnt
                elif queue == -1:
                    bucket["susp"] += cnt
                if card_type != 0:
                    if is_mature:
                        bucket["mature"] += cnt
                    else:
                        bucket["young"] += cnt
    except Exception as e:
        print(f"Prep Station: deck count error: {e}")
    return result


def _selected_deck_ids(deck_names: list) -> list[int]:
    """Resolve a selection to unique deck IDs, including descendants."""

    if not mw or not mw.col or not deck_names:
        return []
    wanted = {str(name) for name in deck_names}
    try:
        return sorted({
            int(deck.id)
            for deck in mw.col.decks.all_names_and_ids()
            if deck.name in wanted
            or any(deck.name.startswith(name + "::") for name in wanted)
        })
    except Exception:
        return []


def _fsrs_settings_for_deck(deck_id: int) -> FsrsSettings:
    """Read the effective FSRS preset used by a deck.

    Modern Anki can override desired retention on an individual deck, while
    parameters and learning steps continue to come from its preset.
    """

    retention = DEFAULT_DESIRED_RETENTION
    params = DEFAULT_FSRS_PARAMETERS
    learning_steps = (1.0, 10.0)
    maximum_interval = 36500
    try:
        deck = mw.col.decks.get(deck_id) or {}
        conf = mw.col.decks.config_dict_for_deck_id(deck_id) or {}
        retention = float(
            deck.get("desiredRetention")
            or deck.get("desired_retention")
            or conf.get("desiredRetention")
            or conf.get("desired_retention")
            or DEFAULT_DESIRED_RETENTION
        )
        raw_params = (
            conf.get("fsrsParams6")
            or conf.get("fsrs_params_6")
            or conf.get("fsrsWeights")
            or conf.get("fsrs_weights")
            or ()
        )
        if len(raw_params) == 21:
            params = tuple(float(value) for value in raw_params)
        raw_steps = (conf.get("new") or {}).get("delays")
        if isinstance(raw_steps, (list, tuple)):
            learning_steps = tuple(float(value) for value in raw_steps)
        maximum_interval = int((conf.get("rev") or {}).get("maxIvl", 36500))
    except Exception as exc:
        print(f"Prep Station: FSRS settings error for deck {deck_id}: {exc}")
    return FsrsSettings(
        desired_retention=retention,
        parameters=tuple(params),
        learning_steps=tuple(learning_steps),
        maximum_interval=maximum_interval,
    )


def _card_due_day(queue: int, due: int, original_due: int, sched_today: int) -> int:
    effective_due = int(original_due or due or 0)
    if queue in (1, 3) and effective_due > 100_000_000:
        return max(0, int((effective_due - time.time()) // 86400))
    if queue in (2, 3) or original_due:
        return max(0, effective_due - sched_today)
    return 0


def _plan_projection_cards(deck_names: list) -> tuple[list, dict, list[int]]:
    """Load lightweight card snapshots for the selected plan decks."""

    dids = _selected_deck_ids(deck_names)
    if not dids:
        return [], {}, []
    settings_by_did = {did: _fsrs_settings_for_deck(did) for did in dids}
    include_suspended = _include_suspended()
    dids_sql = ",".join(str(did) for did in dids)
    rows = mw.col.db.all(
        "SELECT did, type, queue, due, ivl, left, odue, data "
        f"FROM cards WHERE did IN ({dids_sql})"
    )
    try:
        sched_today = int(mw.col.sched.today)
    except Exception:
        sched_today = 0
    now = time.time()
    cards = []
    for did, card_type, queue, due, interval, left, original_due, raw_data in rows:
        did = int(did)
        if int(queue) == -1 and not include_suspended:
            continue
        try:
            data = json.loads(raw_data or "{}")
        except (TypeError, ValueError):
            data = {}
        last_review = data.get("lrt")
        last_review_day = None
        if last_review:
            last_review_day = int((float(last_review) - now) // 86400)
        cards.append(ProjectionCard(
            interval=max(0, int(interval or 0)),
            due_day=_card_due_day(
                int(queue), int(due), int(original_due), sched_today
            ),
            stability=float(data["s"]) if data.get("s") is not None else None,
            difficulty=float(data["d"]) if data.get("d") is not None else None,
            last_review_day=last_review_day,
            is_new=int(card_type) == 0,
            learning_steps_remaining=(
                max(1, int(left or 0) % 1000) if int(card_type) in (1, 3) else 0
            ),
            settings=settings_by_did.get(did, FsrsSettings()),
        ))
    return cards, settings_by_did, dids


def _future_projection_cards(
    count: int,
    days_left: int,
    settings_by_did: dict,
    dids: list[int],
) -> list[ProjectionCard]:
    arrivals = evenly_spaced_arrival_days(count, max(1, days_left))
    if not arrivals:
        return []
    weighted_settings = []
    for did in dids:
        weighted_settings.append(settings_by_did.get(did, FsrsSettings()))
    if not weighted_settings:
        weighted_settings = [FsrsSettings()]
    return [
        ProjectionCard(
            due_day=arrival,
            is_new=True,
            settings=weighted_settings[index % len(weighted_settings)],
        )
        for index, arrival in enumerate(arrivals)
    ]


def _include_suspended() -> bool:
    if not mw or not mw.col:
        return False
    try:
        return bool(mw.col.conf.get(PREP_STATION_SUSPENDED_KEY, False))
    except Exception:
        return False


def _week_starts_on() -> str:
    """The Prep Station chart always shows the current week, not a rolling
    seven-day window.  Keep this preference in collection config so it follows
    the user between profiles/devices just like their plans do."""
    try:
        value = mw.col.conf.get(PREP_STATION_WEEK_START_KEY, "monday")
    except Exception:
        value = "monday"
    return value if value in ("monday", "sunday") else "monday"


def _week_days():
    today = date.today()
    # date.weekday(): Monday = 0 … Sunday = 6.
    offset = today.weekday() if _week_starts_on() == "monday" else (today.weekday() + 1) % 7
    first = today - timedelta(days=offset)
    return [first + timedelta(days=i) for i in range(7)]


def _weekday_label(day: date) -> str:
    # QLocale uses Monday=1 … Sunday=7.
    return current_locale().dayName(day.isoweekday(), QLocale.FormatType.ShortFormat)


PREP_STATION_WIDGET_FONT_KEY = "onigiri_prep_station_widget_font_scale"


def _widget_font_scale() -> float:
    """Font-size multiplier for the deck-browser Study Plans widget (stored as
    a percentage, clamped 60–160)."""
    if not mw or not mw.col:
        return 1.0
    try:
        percent = int(mw.col.conf.get(PREP_STATION_WIDGET_FONT_KEY, 100) or 100)
    except Exception:
        percent = 100
    percent = max(60, min(160, percent))
    return percent / 100.0


def _resolve_chart_number_mode() -> str:
    if not mw or not mw.col:
        return "hide"
    try:
        mode = mw.col.conf.get(PREP_STATION_CHART_NUMBERS_KEY, "hide")
    except Exception:
        mode = "hide"
    return mode if mode in ("show", "hover", "hide") else "hide"


def _enrich_plan(plan: dict) -> dict:
    p = dict(plan)
    exam_str = plan.get("exam_date", "")
    decks = plan.get("decks", [])
    if not exam_str:
        p["_pace"] = None
        return p
    try:
        exam_date = date.fromisoformat(exam_str)
        today = date.today()
        days_left = (exam_date - today).days
        counts = _get_deck_card_counts(decks)
        cards, settings_by_did, dids = _plan_projection_cards(decks)
        future_new_cards = max(0, int(plan.get("future_new_cards", 0) or 0))
        target_percent = max(
            1, min(100, int(plan.get("target_mature_percent", 80) or 80))
        )
        future_cards = _future_projection_cards(
            future_new_cards, max(1, days_left), settings_by_did, dids
        )
        projection = calculate_plan_projection(
            cards,
            future_cards,
            max(1, days_left),
            target_percent,
        )
        total_new = sum(1 for card in cards if card.is_new)
        total_due = sum(
            1 for card in cards if not card.is_new and card.due_day == 0
        )
        total_susp = sum(v.get("susp", 0) for v in counts.values())
        include_susp = _include_suspended()
        total_pending = int(projection["mature_gap"])
        retention_values = [
            card.settings.desired_retention for card in cards + future_cards
        ]
        if not retention_values:
            retention_values = [
                settings.desired_retention
                for settings in settings_by_did.values()
            ]
        average_retention = (
            sum(retention_values) / len(retention_values)
            if retention_values else DEFAULT_DESIRED_RETENTION
        )

        if days_left < 0:
            status = "expired"
            req = None
        elif not decks:
            status = "not_ready"
            req = None
        elif not projection["feasible"]:
            status = "unreachable"
            req = None
        elif projection["workload_reviews"] <= 0:
            status = "done"
            req = 0.0
        else:
            req = float(math.ceil(float(projection["required_per_day"])))
            status = "active"

        p["_pace"] = {
            "status": status,
            "days_left": days_left,
            "total_pending": total_pending,
            "total_new": total_new,
            "total_due": total_due,
            "total_susp": total_susp,
            "include_suspended": include_susp,
            "required_per_day": req,
            "deck_counts": counts,
            "future_new_cards": future_new_cards,
            "target_mature_percent": target_percent,
            "current_mature": projection["current_mature"],
            "current_mature_percent": round(
                float(projection["current_mature_percent"]), 1
            ),
            "target_mature": projection["target_mature"],
            "projected_mature": projection["projected_mature"],
            "expected_mature_from_scheduled": projection[
                "expected_mature_from_scheduled"
            ],
            "cards_to_introduce": projection["cards_to_introduce"],
            "projected_total": projection["projected_total"],
            "achievable_mature": projection["achievable_mature"],
            "achievable_percent": round(
                float(projection["achievable_percent"]), 1
            ),
            "workload_reviews": round(float(projection["workload_reviews"]), 1),
            "study_days": max(1, days_left),
            "desired_retention": round(average_retention * 100.0, 1),
            "desired_retention_min": round(
                min(retention_values, default=average_retention) * 100.0, 1
            ),
            "desired_retention_max": round(
                max(retention_values, default=average_retention) * 100.0, 1
            ),
            "fsrs_enabled": bool(mw.col.conf.get("fsrs", False)),
        }
    except Exception as e:
        print(f"Prep Station: pace error: {e}")
        p["_pace"] = None
    return p


_PLAN_PACE_CACHE: dict = {}
_PLAN_PACE_CACHE_MAX = 16
_PLAN_PACE_CACHE_SECONDS = 300


def _invalidate_plan_pace_cache(*_args) -> None:
    _PLAN_PACE_CACHE.clear()


def _on_plan_collection_change(changes, _initiator) -> None:
    # Selecting a deck changes the collection timestamp and config but leaves
    # the forecast inputs alone. Forecast-specific config is part of the key.
    if changes.card or changes.deck or changes.deck_config:
        _invalidate_plan_pace_cache()


gui_hooks.operation_did_execute.append(_on_plan_collection_change)
gui_hooks.reviewer_did_answer_card.append(_invalidate_plan_pace_cache)
gui_hooks.sync_did_finish.append(_invalidate_plan_pace_cache)
gui_hooks.profile_will_close.append(_invalidate_plan_pace_cache)


def _cached_enriched_plan(plan: dict, today_iso: str) -> dict:
    col = getattr(mw, "col", None)
    if col is None or not plan.get("exam_date"):
        return _enrich_plan(plan)
    try:
        key = (
            id(col), today_iso, col.sched.today,
            plan.get("id"), plan["exam_date"], tuple(plan.get("decks") or ()),
            plan.get("target_mature_percent"), plan.get("future_new_cards"),
            _include_suspended(), bool(col.conf.get("fsrs", False)),
        )
        cached = _PLAN_PACE_CACHE.get(key)
    except Exception:
        return _enrich_plan(plan)

    now = time.monotonic()
    # Learning due dates and FSRS review ages can change with the wall clock.
    if cached is not None and now - cached[0] < _PLAN_PACE_CACHE_SECONDS:
        return {**plan, "_pace": cached[1]}

    enriched = _enrich_plan(plan)
    pace = enriched.get("_pace")
    if pace is not None:
        if len(_PLAN_PACE_CACHE) >= _PLAN_PACE_CACHE_MAX and key not in _PLAN_PACE_CACHE:
            _PLAN_PACE_CACHE.pop(next(iter(_PLAN_PACE_CACHE)))
        _PLAN_PACE_CACHE[key] = (now, pace)
    return enriched


def _attach_week_progress(plan: dict) -> dict:
    """Attach presentation-ready current-week pace data to an enriched plan.

    `revlog` records review events (rather than a mutable historical target),
    so the honest and least judgmental comparison is cards reviewed this week
    against the plan's own daily target accumulated up to today.
    """
    week_data = _weekly_review_data(plan.get("decks", []))
    counts, labels = week_data["counts"], week_data["labels"]
    pace = plan.get("_pace") or {}
    days = _week_days()
    today = date.today()
    elapsed = min(7, max(1, (today - days[0]).days + 1)) if days else 1
    reviewed = sum(counts[:elapsed])
    target = pace.get("required_per_day")
    expected = round(float(target or 0) * elapsed)
    status = pace.get("status", "")
    ratio = (reviewed / expected) if expected else 1.0
    if not plan.get("decks"):
        pulse = "not_ready"
    elif status == "done":
        pulse = "caught_up"
    elif status == "expired":
        pulse = "past"
    elif status == "unreachable":
        pulse = "needs_more_time"
    elif target is None:
        pulse = "not_ready"
    elif ratio >= 1.1:
        pulse = "ahead"
    elif ratio >= 0.65:
        pulse = "steady"
    elif reviewed > 0:
        pulse = "reset"
    else:
        pulse = "starting"
    plan["_week"] = {
        "counts": counts,
        "labels": labels,
        "series": week_data["series"],
        "reviewed": reviewed,
        "today_reviewed": counts[elapsed - 1] if counts else 0,
        "elapsed": elapsed,
        "target": expected,
        "ratio": min(1.0, ratio),
        "pulse": pulse,
    }
    return plan


def _weekly_review_data(deck_names: list | None = None) -> dict:
    """Current-week answered cards, split by Anki review kind.

    When ``deck_names`` is provided, selected decks and their descendants are
    included.  A grouped query per day keeps the page payload small while
    preserving every segment needed by the stacked chart and its tooltip.
    """
    labels = [_weekday_label(day) for day in _week_days()]
    empty_series = {name: [0] * 7 for name, _ in REVIEW_KINDS}
    if not mw or not mw.col:
        return {"counts": [0] * 7, "labels": labels, "series": empty_series}

    dids = []
    if deck_names is not None:
        try:
            all_decks = mw.col.decks.all_names_and_ids()
            wanted = set(deck_names)
            dids = [
                d.id for d in all_decks
                if d.name in wanted or any(d.name.startswith(n + "::") for n in wanted)
            ]
        except Exception:
            dids = []

    days = _week_days()
    series = {name: [0] * 7 for name, _ in REVIEW_KINDS}
    values = {kind: name for name, kind in REVIEW_KINDS}
    if days and (deck_names is None or dids):
        starts = [int(datetime(day.year, day.month, day.day).timestamp() * 1000) for day in days]
        week_start_ms = starts[0]
        week_end_ms = starts[-1] + 86400000
        try:
            deck_clause = ""
            if deck_names is not None:
                dids_str = ",".join(str(d) for d in dids)
                deck_clause = f" AND cid IN (SELECT id FROM cards WHERE did IN ({dids_str}))"
            case_parts = " ".join(
                f"WHEN id < {starts[i + 1]} THEN {i}" for i in range(6)
            )
            rows = mw.col.db.all(
                f"SELECT CASE {case_parts} ELSE 6 END AS day_idx, type, count(*) "
                "FROM revlog "
                "WHERE id >= ? AND id < ? AND type IN (0, 1, 2, 3)"
                + deck_clause + " GROUP BY day_idx, type",
                week_start_ms, week_end_ms,
            )
            for day_idx, kind, count in rows:
                idx = int(day_idx)
                name = values.get(int(kind))
                if name and 0 <= idx < 7:
                    series[name][idx] = int(count or 0)
        except Exception:
            pass

    counts = [sum(series[name][i] for name, _ in REVIEW_KINDS) for i in range(7)]
    return {"counts": counts, "labels": labels, "series": series}


def _weekly_review_counts():
    data = _weekly_review_data()
    return data["counts"], data["labels"]


def _weekly_review_counts_for_decks(deck_names: list):
    data = _weekly_review_data(deck_names)
    return data["counts"], data["labels"]


def _motivational_phrase() -> str:
    day_idx = date.today().timetuple().tm_yday
    return tr(f"prep_station_quote_{day_idx % len(MOTIVATIONAL_PHRASES)}", MOTIVATIONAL_PHRASES[day_idx % len(MOTIVATIONAL_PHRASES)])


# ─── Action handlers ──────────────────────────────────────────────────────────

def _handle_save_plan(payload: dict) -> None:
    plans = _get_plans()
    pid = payload.get("id")
    if pid:
        found = False
        for i, p in enumerate(plans):
            if p.get("id") == pid:
                payload["created_at"] = p.get("created_at", date.today().isoformat())
                plans[i] = payload
                found = True
                break
        if not found:
            payload["created_at"] = date.today().isoformat()
            plans.append(payload)
    else:
        payload["id"] = str(uuid.uuid4())
        payload["created_at"] = date.today().isoformat()
        plans.append(payload)
    _save_plans(plans)


def _remove_thumbnail_if_unused(filename: str, plans: List[Dict[str, Any]]) -> None:
    base = os.path.basename(str(filename or ""))
    if not base:
        return
    if any(os.path.basename(str(p.get("thumbnail") or "")) == base for p in plans):
        return
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "user_files", PREP_THUMBNAIL_DIR, base)
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def _handle_delete_plan(plan_id: str) -> None:
    all_plans = _get_plans()
    removed = [p for p in all_plans if p.get("id") == plan_id]
    remaining = [p for p in all_plans if p.get("id") != plan_id]
    _save_plans(remaining)
    for plan in removed:
        _remove_thumbnail_if_unused(plan.get("thumbnail", ""), remaining)


# ─── Theming helpers ──────────────────────────────────────────────────────────

def _is_dark_mode() -> bool:
    try:
        from ..core.config import effective_night_mode
        return effective_night_mode(config.get_config_readonly())
    except Exception:
        return False


def _accent_color() -> str:
    conf = config.get_config_readonly()
    mode = "dark" if _is_dark_mode() else "light"
    try:
        default = config.DEFAULTS["colors"][mode]["--accent-color"]
    except Exception:
        default = config.DEFAULT_ACCENT_COLOR
    return conf.get("colors", {}).get(mode, {}).get("--accent-color", default)


# ─── Dialog ───────────────────────────────────────────────────────────────────

def _resolve_plan_color(plan: dict) -> str:
    """Return the active theme colour without importing the old Qt planner."""
    legacy = str(plan.get("color") or "")
    if plan.get("color_dynamic"):
        return str(plan.get("color_dark" if _is_dark_mode() else "color_light") or legacy or "#60A5FA")
    return str(plan.get("color_light") or legacy or "#60A5FA")


def _readable_on(color: str) -> str:
    value = QColor(color)
    luminance = 0.299 * value.red() + 0.587 * value.green() + 0.114 * value.blue()
    return "#ffffff" if luminance < 150 else "#1a1a1a"


def _read_web_asset(name: str) -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "web", name), encoding="utf-8") as handle:
            return handle.read()
    except Exception as exc:
        print(f"Prep Station: could not read {name}: {exc}")
        return ""


def _addon_uri(relative: str) -> str:
    package = mw.addonManager.addonFromModule(__name__)
    return f"/_addons/{package}/{relative.lstrip('/')}"


def _thumbnail_url(filename: str) -> str:
    filename = os.path.basename(str(filename or ""))
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "user_files", PREP_THUMBNAIL_DIR, filename)
    return _addon_uri(f"user_files/{PREP_THUMBNAIL_DIR}/{filename}") if filename and os.path.isfile(path) else ""


def _emoji_sprite_map() -> dict:
    try:
        from ..ui_kit.emoji_sprites import EMOJI_SPRITES
        return {item["value"]: item["asset"] for item in EMOJI_SPRITES}
    except Exception:
        return {}


def _web_icon_catalog() -> tuple[list, list, dict]:
    """Return picker inventories plus exact URLs for user supplied assets.

    The deck browser accepts both its own custom-deck folder and the Settings
    icon library.  Keeping the source URL with each basename lets Prep Station
    draw the same icon without guessing which directory a user chose it from.
    """
    root = os.path.dirname(os.path.dirname(__file__))
    system_icons = []
    user_icons = []
    icon_paths = {}
    for index, (rel, extensions) in enumerate((
        (("system_files", "system_icons", "available_for_users"), {".svg"}),
        (("user_files", "custom_deck_icons"), {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif"}),
        (("user_files", "icons"), {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif"}),
    )):
        folder = os.path.join(root, *rel)
        try:
            names = sorted(
                name for name in os.listdir(folder)
                if os.path.splitext(name)[1].lower() in extensions and os.path.isfile(os.path.join(folder, name))
            )
        except Exception:
            names = []
        if index == 0:
            system_icons = pickable_system_icons(folder)
            # Older plans can reference a bundled icon by its bare filename.
            for name in set(names).difference(system_icons):
                icon_paths[name] = _addon_uri("/".join((*rel, name)))
            continue
        for name in names:
            # The deck browser checks custom_deck_icons first, so keep its
            # image in a same-name collision.
            if name not in user_icons:
                user_icons.append(name)
                icon_paths.setdefault(name, _addon_uri("/".join((*rel, name))))
    return system_icons, user_icons, icon_paths


def _web_strings() -> dict:
    keys = (
        "prep_station_title", "prep_new_plan", "prep_edit", "prep_delete", "cancel",
        "prep_save_changes", "prep_create_plan", "prep_plan_name_placeholder", "prep_exam_date_label",
        "prep_study_decks_label", "prep_notes_label", "prep_notes_placeholder", "prep_choose_photo",
        "prep_remove_photo", "prep_daily_target", "prep_cards_remaining", "prep_reviewed_this_week",
        "prep_this_week", "prep_deck_breakdown", "prep_no_decks", "prep_all_caught_up",
        "prep_days_left_badge", "prep_today_badge", "prep_exam_has_passed", "prep_search_decks_placeholder",
        "search_icons_placeholder", "cards", "close", "icon_picker",
        "choose_icon", "icon_label", "no_matching_icons",
        "prep_choose_icon_or_emoji", "prep_target_today", "prep_today_progress",
        "prep_empty_title", "prep_empty_desc", "prep_study_plans_eyebrow",
        "prep_empty_exam_step", "prep_empty_decks_step", "prep_empty_goal_step",
        "prep_apply_color", "prep_delete_plan_title", "prep_delete_plan_desc",
        "prep_name_label", "prep_icon_label", "prep_no_decks_available",
        "prep_appearance_label", "prep_light_card", "prep_dark_card",
        "prep_target_mature_label", "prep_target_mature_help",
        "prep_future_cards_label", "prep_future_cards_help",
        "prep_reviews_per_day_unit", "prep_maturity_progress",
        "prep_mature_now", "prep_mature_target", "prep_fsrs_retention",
        "prep_exam_deck_size", "prep_needs_more_time",
        "prep_unreachable_projection",
        "prep_projection_title", "prep_projection_subtitle",
        "prep_current_mature_legend", "prep_scheduled_gain_legend",
        "prep_introduced_gain_legend", "prep_remaining_legend",
        "prep_expected_reviews", "prep_study_days", "prep_daily_result",
        "prep_projection_inputs", "prep_target_marker",
    )
    return {key: tr(key) for key in keys}


def _web_palette() -> dict:
    """Use Settings' neutral chrome with the active theme's accent."""
    dark = _is_dark_mode()
    mode = "dark" if dark else "light"
    conf = config.get_config_readonly()
    colors = conf.get("colors", {}).get(mode, {})
    return utility_chrome_palette(colors, dark)


def _web_context() -> dict:
    system_icons, custom_icons, icon_paths = _web_icon_catalog()
    root = os.path.dirname(os.path.dirname(__file__))
    system_icon_groups = system_icon_group_map(
        os.path.join(root, "system_files", "system_icons", "available_for_users"),
        system_icons,
    )
    plans = []
    today_iso = date.today().isoformat()
    for raw in _get_plans():
        plan = _attach_week_progress(_cached_enriched_plan(raw, today_iso))
        plan["displayColor"] = _resolve_plan_color(plan)
        plan["thumbnailUrl"] = _thumbnail_url(plan.get("thumbnail", ""))
        plans.append(plan)
    week_data = _weekly_review_data()
    palette = _web_palette()
    week_days = _week_days()
    elapsed = min(7, max(1, (date.today() - week_days[0]).days + 1)) if week_days else 1
    return {
        "dark": _is_dark_mode(),
        "accent": palette["accent"],
        "palette": palette,
        "addonBase": _addon_uri(""),
        "plans": plans,
        "deckNames": _get_deck_names(),
        "deckOptions": _get_deck_options(),
        "week": {
            "counts": week_data["counts"],
            "labels": week_data["labels"],
            "series": week_data["series"],
            "elapsed": elapsed,
            "startsOn": _week_starts_on(),
        },
        "strings": _web_strings(),
        "emojiSprites": _emoji_sprite_map(),
        "systemIcons": system_icons,
        "systemIconGroups": system_icon_groups,
        "customIcons": custom_icons,
        "iconPaths": icon_paths,
        "quote": _motivational_phrase(),
    }


def _safe_json(value) -> str:
    return json.dumps(value).replace("</", "<\\/")


def _render_web() -> str:
    template = _read_web_asset("prep_station.html")
    if not template:
        return "<html><body>Prep Station assets missing.</body></html>"
    try:
        from ..ui_kit.fonts import poppins_font_face_css
        font_css = poppins_font_face_css(mw.addonManager.addonFromModule(__name__))
    except Exception:
        font_css = ""
    return template.replace("/*__PREP_FONT_FACE__*/", font_css).replace("/*__PREP_CONTEXT__*/null", _safe_json(_web_context()))


class PrepStationDialog(QDialog):
    """A conventional dialog shell around the fully web-based Prep Station."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent or mw)
        self.setWindowTitle(tr("prep_station_title", "Prep Station"))
        self.setMinimumSize(720, 540)
        self.resize(1060, 720)
        self._cleaned_up = False
        self._staged_thumbnails: set[str] = set()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self)
        try:
            self.web.page().setBackgroundColor(QColor(_web_palette()["bg"]))
        except Exception:
            pass
        layout.addWidget(self.web)
        self.web.set_bridge_command(self._on_bridge, self)
        self.finished.connect(self._cleanup)
        self._reload()

    def _reload(self) -> None:
        from ..core.translations import web_direction_script
        self.web.stdHtml(_render_web(), head=web_direction_script())

    def _copy_thumbnail(self) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self, tr("prep_choose_photo", "Choose Photo…"), "", "Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp)"
        )
        if not source:
            return
        extension = os.path.splitext(source)[1].lower() or ".png"
        filename = f"{uuid.uuid4().hex}{extension}"
        folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), "user_files", PREP_THUMBNAIL_DIR)
        try:
            os.makedirs(folder, exist_ok=True)
            import shutil
            shutil.copyfile(source, os.path.join(folder, filename))
            self._staged_thumbnails.add(filename)
            self.web.eval("window.prepReceivePhoto && window.prepReceivePhoto(%s);" % _safe_json({"name": filename, "url": _thumbnail_url(filename)}))
        except Exception as exc:
            print(f"Prep Station: thumbnail copy error: {exc}")

    def _save_from_web(self, payload: dict) -> None:
        existing = next((p for p in _get_plans() if p.get("id") == payload.get("id")), {})
        name = str(payload.get("name") or "").strip()
        if not name:
            self.web.eval("window.prepSaveError && window.prepSaveError('name');")
            return
        try:
            exam_date = date.fromisoformat(str(payload.get("exam_date") or ""))
        except ValueError:
            self.web.eval("window.prepSaveError && window.prepSaveError('date');")
            return
        valid_decks = set(_get_deck_names())
        allowed_colors = ("color_light", "color_dark")
        plan = {
            "id": str(payload.get("id") or ""), "name": name,
            "icon": str(payload.get("icon") or "emoji:📚"),
            "exam_date": exam_date.isoformat(),
            "decks": [str(d) for d in payload.get("decks", []) if str(d) in valid_decks],
            "future_new_cards": max(
                0, min(100000, int(payload.get("future_new_cards", 0) or 0))
            ),
            "target_mature_percent": max(
                1, min(100, int(payload.get("target_mature_percent", 80) or 80))
            ),
            "notes": str(payload.get("notes") or "").strip(),
            "thumbnail": os.path.basename(str(payload.get("thumbnail") or "")),
            "thumbnail_opacity": max(
                0,
                min(
                    100,
                    int(
                        100
                        if payload.get("thumbnail_opacity", 100) is None
                        else payload.get("thumbnail_opacity", 100)
                    ),
                ),
            ),
            "thumbnail_blur": max(0, min(100, int(payload.get("thumbnail_blur", 0) or 0))),
            "color_only": bool(payload.get("color_only", False)),
            "color_dynamic": bool(payload.get("color_dynamic", False)),
        }
        icon_color = str(payload.get("icon_color") or existing.get("icon_color") or _accent_color())
        plan["icon_color"] = icon_color if icon_color.startswith("#") and len(icon_color) in (4, 7) else _accent_color()
        for key in allowed_colors:
            color = str(payload.get(key) or existing.get(key) or "")
            plan[key] = color if color.startswith("#") and len(color) in (4, 7) else ("#1E3A8A" if key == "color_dark" else "#60A5FA")
        _handle_save_plan(plan)
        self._staged_thumbnails.discard(plan["thumbnail"])
        old_thumbnail = str(existing.get("thumbnail") or "")
        if old_thumbnail and old_thumbnail != plan["thumbnail"]:
            old_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "user_files", PREP_THUMBNAIL_DIR, os.path.basename(old_thumbnail))
            try:
                os.remove(old_path)
            except OSError:
                pass
        self._reload()

    def _on_bridge(self, cmd: str) -> None:
        try:
            if cmd == "prep:choose_photo":
                self._copy_thumbnail()
            elif cmd.startswith("prep:save:"):
                self._save_from_web(json.loads(cmd.split(":", 2)[2]))
            elif cmd.startswith("prep:delete:"):
                _handle_delete_plan(cmd.split(":", 2)[2])
                self._reload()
        except Exception as exc:
            print(f"Prep Station: bridge error ({cmd[:40]}): {exc}")

    def _cleanup(self, *_args) -> None:
        global _dialog
        if self._cleaned_up:
            return
        self._cleaned_up = True
        if self._staged_thumbnails:
            try:
                plans = _get_plans()
                for thumb in list(self._staged_thumbnails):
                    _remove_thumbnail_if_unused(thumb, plans)
            except Exception:
                pass
            self._staged_thumbnails.clear()
        if _dialog is self:
            _dialog = None
        try:
            if mw and getattr(mw, "deckBrowser", None):
                mw.deckBrowser.refresh()
        except Exception:
            pass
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

    def closeEvent(self, event) -> None:
        self._cleanup()
        super().closeEvent(event)


def open_prep_station(parent=None) -> None:
    from ..core.study_tool_visibility import tool_visible

    if not tool_visible("prep_station"):
        return None
    global _dialog
    try:
        if _dialog is not None:
            _dialog.close()
    except Exception:
        pass
    _dialog = PrepStationDialog(parent or mw)
    _dialog.show()
    _dialog.raise_()
    _dialog.activateWindow()


# ─── Main menu widget (deck browser, HTML) ───────────────────────────────────

def _prep_card_icon_html(addon_path: str, addon_package: str, icon_value: str, icon_color: str) -> str:
    """Renders a plan's icon exactly as the Qt dialog does (render_icon_pixmap
    in prep_station_ui.py): emoji sprite image, tinted system/custom SVG, or
    a plain text glyph as last resort. Keeps the widget's mini card visually
    identical to ExamCard/PlanDetailBanner instead of falling back to blank."""
    from ..ui_kit.emoji_sprites import path_for_emoji
    from ..ui_kit.common import system_icon_path

    icon_value = str(icon_value or "")
    if not icon_value:
        return "<span></span>"

    def _rel_url(path: str) -> str:
        rel = os.path.relpath(path, addon_path).replace(os.sep, "/")
        return f"/_addons/{addon_package}/{rel}"

    if icon_value.startswith("emoji:"):
        glyph = icon_value[len("emoji:"):]
        sprite_path = path_for_emoji(addon_path, glyph)
        if sprite_path:
            return f'<img class="prep-card-icon" src="{_rel_url(sprite_path)}">'
        return f'<span class="prep-card-icon">{html.escape(glyph)}</span>'

    path = ""
    if icon_value.startswith("system:"):
        path = system_icon_path(icon_value[len("system:"):])
    else:
        for folder in ("custom_deck_icons", "icons"):
            candidate = os.path.join(addon_path, "user_files", folder, icon_value)
            if os.path.exists(candidate):
                path = candidate
                break
        if not path:
            path = system_icon_path(icon_value)
    if path and os.path.exists(path):
        url = _rel_url(path)
        if path.lower().endswith(".svg"):
            safe_color = icon_color if str(icon_color).startswith("#") else "#ffffff"
            return (
                '<span class="prep-card-icon prep-card-icon-mono" '
                f'style="display:inline-block;width:13px;height:13px;background:{safe_color};'
                f'-webkit-mask:url(&quot;{url}&quot;) center/contain no-repeat;'
                f'mask:url(&quot;{url}&quot;) center/contain no-repeat"></span>'
            )
        return f'<img class="prep-card-icon" src="{url}">'
    return "<span></span>"


def render_widget_html(slot_count: int = 4) -> str:
    slot_count = max(1, min(4, slot_count))
    plans = _get_plans()
    today = date.today()
    addon_path = os.path.dirname(os.path.dirname(__file__))
    addon_package = mw.addonManager.addonFromModule(__name__)

    active_plans = []
    for p in plans:
        exam_str = p.get("exam_date", "")
        if not exam_str:
            continue
        try:
            days_left = (date.fromisoformat(exam_str) - today).days
            if days_left >= 0:
                active_plans.append((days_left, p))
        except Exception:
            pass
    active_plans.sort(key=lambda item: item[0])

    widget_title = html.escape(tr("prep_widget_title"))
    font_style = f' style="--prep-fs: {_widget_font_scale():.3f};"'

    if not active_plans:
        return f"""
<div class="prep-station-widget"{font_style} onclick="pycmd('openPrepStation')">
  <div class="onigiri-widget-head">
    <h3>{widget_title}</h3>
  </div>
  <div class="prep-widget-empty">{html.escape(tr("prep_no_active_plans"))}</div>
</div>"""

    cards_html = ""
    today_iso = today.isoformat()
    for days_left, p in active_plans[:slot_count]:
        name = html.escape(p.get("name", tr("prep_default_exam_name")))
        color = _resolve_plan_color(p)
        enriched = _cached_enriched_plan(p, today_iso)
        pace = enriched.get("_pace") or {}
        req = pace.get("required_per_day")
        status = pace.get("status", "")

        if not p.get("decks"):
            big, small = "—", tr("prep_set_date_and_decks")
        elif status == "expired":
            big, small = "—", tr("prep_exam_has_passed")
        elif status == "unreachable":
            big, small = "—", tr("prep_needs_more_time", "needs more time")
        elif req is None:
            big, small = "—", tr("prep_set_date_and_decks")
        elif status == "done":
            big, small = "✓", tr("prep_all_caught_up")
        else:
            big, small = f"{req:.0f}", tr("prep_reviews_per_day_unit", "reviews / day")

        if days_left == 0:
            badge_text = tr("prep_today_badge")
        elif days_left > 0:
            badge_text = tr("prep_days_left_badge").format(days_left)
        else:
            badge_text = tr("prep_past_badge")

        fg_on_band = _readable_on(color)
        icon_color = str(p.get("icon_color") or fg_on_band)
        icon_html = _prep_card_icon_html(addon_path, addon_package, p.get("icon", "emoji:📚"), icon_color)

        photo_html = ""
        photo_url = _thumbnail_url(p.get("thumbnail", "")) if not p.get("color_only", False) else ""
        if photo_url:
            def bounded_photo_value(key, default, maximum):
                try:
                    value = p.get(key, default)
                    return max(0, min(maximum, int(default if value is None else value)))
                except (TypeError, ValueError):
                    return default

            opacity = bounded_photo_value("thumbnail_opacity", 100, 100) / 100
            blur = bounded_photo_value("thumbnail_blur", 0, 100)
            photo_style = f'background-image:url("{photo_url}");opacity:{opacity:g};filter:blur({blur}px)'
            photo_html = f'<span class="prep-card-photo" aria-hidden="true" style="{html.escape(photo_style, quote=True)}"></span>'

        mature_now = int(pace.get("current_mature") or 0)
        mature_target = int(pace.get("target_mature") or 0)
        percentage = min(
            100,
            max(0, round(mature_now / mature_target * 100)) if mature_target else 0,
        )
        progress_html = f"""
    <div class="prep-card-progress" title="{html.escape(tr('prep_maturity_progress', 'Maturity progress'))}">
      <span class="prep-card-progress-track"><i class="prep-card-progress-fill" style="width:{percentage}%;background:{color}"></i></span>
      <span class="prep-card-progress-label">{mature_now}/{mature_target}</span>
    </div>"""

        cards_html += f"""
<div class="prep-plan-card" onclick="event.stopPropagation(); pycmd('openPrepStation')">
  <div class="prep-card-band" style="background-color:{color}">
    {photo_html}
    <div class="prep-card-band-top">
      <span class="prep-card-badge">{html.escape(badge_text)}</span>
    </div>
    <div class="prep-card-name-row">
      {icon_html}
      <span class="prep-card-name">{name}</span>
    </div>
  </div>
  <div class="prep-card-body">
    <div class="prep-card-pace">
      <span class="prep-card-pace-num" style="color:{color}">{big}</span>
      <span class="prep-card-pace-unit">{html.escape(small)}</span>
    </div>{progress_html}
  </div>
</div>"""

    return f"""
<div class="prep-station-widget"{font_style} onclick="pycmd('openPrepStation')">
  <div class="onigiri-widget-head">
    <h3>{widget_title}</h3>
  </div>
  <div class="prep-plan-cards" style="grid-template-columns: repeat({slot_count}, 1fr);">
    {cards_html}
  </div>
</div>"""
