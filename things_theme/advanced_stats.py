"""Native Kome surface for the optional advanced analytics data.

The data calculations live in :mod:`things_stats`; this module is the narrow
bridge that serializes them into the deck-browser WebView. Keeping the bridge
here makes the ownership explicit: Kome supplies the shell and assets, and
the attachment supplies collection analysis only.
"""

from __future__ import annotations

from collections import OrderedDict
import json
import time
from typing import Any, Dict

from aqt import mw


PERIODS = ("today", "7d", "30d", "90d", "12m", "all")
DEFAULT_PERIOD = "30d"
_DASHBOARD_CACHE: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()
_DASHBOARD_CACHE_MAX = 6
_PUSH_GENERATION = 0


def _safe_period(period: str) -> str:
    return period if period in PERIODS else DEFAULT_PERIOD


def _cache_key(col: Any, safe_period: str) -> tuple:
    try:
        max_rev_id = int(col.db.scalar("SELECT coalesce(max(id), 0) FROM revlog") or 0)
    except Exception:
        max_rev_id = 0
    try:
        day_cutoff = int(col.sched.day_cutoff)
    except Exception:
        day_cutoff = int(time.time() // 3600)
    profile = str(getattr(getattr(mw, "pm", None), "name", "") or "")
    return (profile, id(col), safe_period, max_rev_id, day_cutoff)


def _store_cache(key: tuple, data: Dict[str, Any]) -> None:
    _DASHBOARD_CACHE[key] = data
    _DASHBOARD_CACHE.move_to_end(key)
    while len(_DASHBOARD_CACHE) > _DASHBOARD_CACHE_MAX:
        _DASHBOARD_CACHE.popitem(last=False)


def dashboard_data(period: str = DEFAULT_PERIOD) -> Dict[str, Any]:
    """Build one validated dashboard payload from the current collection."""
    from ..things_stats import build_dashboard_data

    if mw is None or getattr(mw, "col", None) is None:
        return {}
    safe_period = _safe_period(period)
    col = mw.col
    cache_key = _cache_key(col, safe_period)
    cached = _DASHBOARD_CACHE.get(cache_key)
    if cached is not None:
        _DASHBOARD_CACHE.move_to_end(cache_key)
        return cached
    data = build_dashboard_data(col, safe_period, compact=True)
    _store_cache(cache_key, data)
    return data


def _json_for_script(value: Any) -> str:
    """Serialize data without allowing a value to close the script element."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace(
        "</", "<\\/"
    )


def build_html(period: str = DEFAULT_PERIOD) -> str:
    """Return a dormant mount point; data is fetched only after user reveal."""
    safe_period = _safe_period(period)
    return (
        "<script>window.__baAdvancedStatsData=null;"
        "window.__baAdvancedStatsPeriod="
        + json.dumps(safe_period)
        + ";</script>"
        + '<section class="ba-advanced-stats is-collapsed" '
        'data-ba-advanced-stats aria-label="Kome insights"></section>'
    )


def _deliver_data(data: Dict[str, Any], safe_period: str) -> None:
    web = getattr(mw, "web", None)
    if web is None:
        return
    web.eval(
        "window.__baSetAdvancedStats&&window.__baSetAdvancedStats("
        + _json_for_script(data)
        + ","
        + json.dumps(safe_period)
        + ");"
    )


def _deliver_error(exc: Exception) -> None:
    web = getattr(mw, "web", None)
    if web is None:
        return
    web.eval(
        "window.__baAdvancedStatsError&&window.__baAdvancedStatsError("
        + json.dumps(str(exc))
        + ");"
    )


def push_period(period: str = DEFAULT_PERIOD) -> None:
    """Recompute a selected period off the main thread and hand it to the dashboard."""
    global _PUSH_GENERATION
    safe_period = _safe_period(period)
    web = getattr(mw, "web", None)
    col = getattr(mw, "col", None) if mw is not None else None
    if web is None or col is None:
        return

    _PUSH_GENERATION += 1
    gen = _PUSH_GENERATION

    cache_key = _cache_key(col, safe_period)
    cached = _DASHBOARD_CACHE.get(cache_key)
    if cached is not None:
        _DASHBOARD_CACHE.move_to_end(cache_key)
        _deliver_data(cached, safe_period)
        return

    try:
        from aqt.operations import QueryOp
        from ..things_stats import build_dashboard_data

        def _compute(bg_col: Any) -> Dict[str, Any]:
            return build_dashboard_data(bg_col, safe_period, compact=True)

        def _on_success(data: Dict[str, Any]) -> None:
            _store_cache(cache_key, data)
            if gen != _PUSH_GENERATION:
                return
            _deliver_data(data, safe_period)

        def _on_failure(exc: Exception) -> None:
            if gen != _PUSH_GENERATION:
                return
            _deliver_error(exc)

        QueryOp(
            parent=mw,
            op=_compute,
            success=_on_success,
            failure=_on_failure,
        ).run_in_background()
    except Exception:
        # Fallback to synchronous compute if QueryOp is unavailable (e.g. unit tests)
        try:
            data = dashboard_data(safe_period)
            if gen == _PUSH_GENERATION:
                _deliver_data(data, safe_period)
        except Exception as exc:  # noqa: BLE001 - surface a local inline error
            if gen == _PUSH_GENERATION:
                _deliver_error(exc)
