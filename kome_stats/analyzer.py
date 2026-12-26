"""
Studylytics — SQL data extraction from Anki's SQLite database.

All time parameters are epoch milliseconds (matching revlog.id).

Day boundaries honour Anki's "next day starts at" rollover hour
(default 4 AM local time).  Every query that groups by calendar day
uses the same SQL expression the official Review Heatmap add-on does:

    CAST(STRFTIME('%s', id/1000 - {offset_s}, 'unixepoch',
                  'localtime', 'start of day') AS int) AS day

where {offset_s} = rollover_hour * 3600.  This guarantees our per-day
counts match the user's Anki experience exactly.
"""

import time
import math
import datetime


# ---------------------------------------------------------------------------
# Rollover / day-boundary helpers
# ---------------------------------------------------------------------------

def get_rollover_offset(col) -> int:
    """Return the rollover offset in seconds.

    Anki v2 scheduler stores 'rollover' in collection conf (default 4).
    Older scheduler derives it from the collection creation timestamp.
    """
    try:
        rollover = col.conf.get("rollover", 4)
    except Exception:
        try:
            crt = col.crt
            start_date = datetime.datetime.fromtimestamp(crt)
            rollover = start_date.hour
        except Exception:
            rollover = 4
    return int(rollover) * 3600


_DAY_SQL = (
    "CAST(STRFTIME('%s', id/1000 - {offset}, 'unixepoch', "
    "'localtime', 'start of day') AS int)"
)


def _day_expr(offset_s: int) -> str:
    """Return the SQL expression that maps a revlog.id to a day integer
    (Unix epoch seconds at start-of-day, local time, rollover-adjusted)."""
    return _DAY_SQL.format(offset=offset_s)


# ---------------------------------------------------------------------------
# Time-range helpers
# ---------------------------------------------------------------------------

def get_time_range(
    period: str,
    custom_start_ms: int = 0,
    custom_end_ms: int = 0,
) -> tuple[int, int]:
    """Convert a period string to (start_ms, end_ms) epoch milliseconds."""
    now_ms = int(time.time() * 1000)
    if period == "custom" and custom_start_ms and custom_end_ms:
        return (custom_start_ms, custom_end_ms)
    if period == "all":
        return (0, now_ms)
    days_map = {
        "1d": 1,
        "today": 1,
        "7d": 7,
        "30d": 30,
        "90d": 90,
        "12m": 365,
    }
    days = days_map.get(period, 30)
    start_ms = now_ms - days * 86_400_000
    return (start_ms, now_ms)


# ---------------------------------------------------------------------------
# Raw review data
# ---------------------------------------------------------------------------

def get_reviews(db, start_ms: int, end_ms: int) -> list[tuple]:
    """All revlog rows in the time range.

    Returns list of (id, cid, ease, ivl, lastIvl, factor, time, type).
    """
    return db.all(
        "SELECT id, cid, ease, ivl, lastIvl, factor, time, type "
        "FROM revlog WHERE id BETWEEN ? AND ? ORDER BY id",
        start_ms,
        end_ms,
    )


def get_all_review_days(db, start_ms: int, end_ms: int, offset_s: int = 0) -> list[int]:
    """Sorted list of distinct study day-numbers in time range.

    Uses rollover-adjusted local day boundaries so days match Anki's
    own "day starts at" setting.
    """
    day = _day_expr(offset_s)
    rows = db.all(
        f"SELECT DISTINCT {day} AS day FROM revlog "
        "WHERE id BETWEEN ? AND ? ORDER BY day",
        start_ms,
        end_ms,
    )
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# Aggregated queries
# ---------------------------------------------------------------------------

def get_daily_review_stats(db, start_ms: int, end_ms: int, offset_s: int = 0) -> list[tuple]:
    """(day_number, review_count, total_time_ms) grouped by day."""
    day = _day_expr(offset_s)
    return db.all(
        f"SELECT {day} AS day, COUNT(*) AS cnt, SUM(time) AS total_time "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY day ORDER BY day",
        start_ms,
        end_ms,
    )


def get_reviews_by_hour(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(hour, count, correct_count, total_time_ms) grouped by local hour of day."""
    return db.all(
        "SELECT CAST(strftime('%H', id/1000, 'unixepoch', 'localtime') AS int) AS hour, "
        "COUNT(*) AS cnt, "
        "SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(time) AS total_time "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY hour ORDER BY hour",
        start_ms,
        end_ms,
    )


def get_heatmap_data(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(day_of_week, hour, count) for the 7×24 heatmap.

    SQLite strftime %w: 0 = Sunday.
    """
    return db.all(
        "SELECT CAST(strftime('%w', id/1000, 'unixepoch', 'localtime') AS int) AS dow, "
        "CAST(strftime('%H', id/1000, 'unixepoch', 'localtime') AS int) AS hour, "
        "COUNT(*) AS cnt "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY dow, hour",
        start_ms,
        end_ms,
    )


def get_review_summary(db, start_ms: int, end_ms: int) -> dict:
    """Single-pass aggregate over revlog replacing full raw-row fetches."""
    row = db.first(
        "SELECT "
        "COUNT(*) AS total, "
        "COALESCE(SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END), 0) AS correct, "
        "COALESCE(SUM(CASE WHEN time > 60000 THEN 60000 ELSE time END), 0) AS capped_time, "
        "COALESCE(SUM(CASE WHEN type = 1 AND lastIvl >= 21 THEN 1 ELSE 0 END), 0) AS mature_total, "
        "COALESCE(SUM(CASE WHEN type = 1 AND lastIvl >= 21 AND ease >= 2 THEN 1 ELSE 0 END), 0) AS mature_correct, "
        "COALESCE(SUM(CASE WHEN type = 0 THEN 1 ELSE 0 END), 0) AS learn_count, "
        "COALESCE(SUM(CASE WHEN type = 1 AND lastIvl = 0 THEN 1 ELSE 0 END), 0) AS graduated_count, "
        "COALESCE(SUM(CASE WHEN type = 0 THEN (CASE WHEN time > 60000 THEN 60000 ELSE time END) ELSE 0 END), 0) AS learn_time, "
        "COUNT(DISTINCT id / 86400000) AS utc_days "
        "FROM revlog WHERE id BETWEEN ? AND ?",
        start_ms,
        end_ms,
    )
    if not row or not row[0]:
        return {
            "total": 0,
            "correct": 0,
            "capped_time": 0,
            "mature_total": 0,
            "mature_correct": 0,
            "learn_count": 0,
            "graduated_count": 0,
            "learn_time": 0,
            "utc_days": 0,
        }
    return {
        "total": int(row[0] or 0),
        "correct": int(row[1] or 0),
        "capped_time": int(row[2] or 0),
        "mature_total": int(row[3] or 0),
        "mature_correct": int(row[4] or 0),
        "learn_count": int(row[5] or 0),
        "graduated_count": int(row[6] or 0),
        "learn_time": int(row[7] or 0),
        "utc_days": int(row[8] or 0),
    }


def get_daily_rollup(db, start_ms: int, end_ms: int, offset_s: int = 0) -> list[tuple]:
    """(day_number, review_count, correct_count, total_time_ms, new_count) grouped by day.

    Single query feeding daily_stats, all_review_days, weekly_metrics, and
    learning_velocity without scanning revlog three times.
    """
    day = _day_expr(offset_s)
    return db.all(
        f"SELECT {day} AS day, COUNT(*) AS cnt, "
        "SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(time) AS total_time, "
        "SUM(CASE WHEN type = 0 THEN 1 ELSE 0 END) AS new_cnt "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY day ORDER BY day",
        start_ms,
        end_ms,
    )


def get_dow_hour_rollup(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(dow, hour, count, correct, total_time_ms) — max 168 rows for both hourly & heatmap."""
    return db.all(
        "SELECT CAST(strftime('%w', id/1000, 'unixepoch', 'localtime') AS int) AS dow, "
        "CAST(strftime('%H', id/1000, 'unixepoch', 'localtime') AS int) AS hour, "
        "COUNT(*) AS cnt, "
        "SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(time) AS total_time "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY dow, hour",
        start_ms,
        end_ms,
    )


def get_session_durations(db, start_ms: int, end_ms: int) -> list[float]:
    """Session durations in minutes (30-min gap = new session) computed in SQLite."""
    try:
        rows = db.all(
            "WITH ordered AS ("
            "  SELECT id, "
            "    CASE WHEN id - LAG(id) OVER (ORDER BY id) > 1800000 THEN 1 ELSE 0 END AS is_new "
            "  FROM revlog WHERE id BETWEEN ? AND ?"
            "), grouped AS ("
            "  SELECT id, "
            "    SUM(is_new) OVER (ORDER BY id ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS grp "
            "  FROM ordered"
            ") "
            "SELECT (MAX(id) - MIN(id)) / 60000.0 FROM grouped GROUP BY grp",
            start_ms,
            end_ms,
        )
        return [float(r[0] or 0.0) for r in rows]
    except Exception:
        # Fallback for SQLite builds without window functions
        ids = db.list(
            "SELECT id FROM revlog WHERE id BETWEEN ? AND ? ORDER BY id",
            start_ms,
            end_ms,
        )
        if not ids:
            return []
        sessions = []
        session_start = ids[0]
        session_end = ids[0]
        for ts in ids[1:]:
            if ts - session_end > 1_800_000:
                sessions.append((session_end - session_start) / 60000.0)
                session_start = ts
            session_end = ts
        sessions.append((session_end - session_start) / 60000.0)
        return sessions


def get_deck_performance_and_lapses(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(deck_id, total_reviews, correct, total_time_ms, lapses) in one join pass."""
    return db.all(
        "SELECT c.did, COUNT(*) AS total, "
        "SUM(CASE WHEN r.ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(r.time) AS total_time, "
        "SUM(CASE WHEN r.ease = 1 AND r.type = 1 THEN 1 ELSE 0 END) AS lapses "
        "FROM revlog r JOIN cards c ON r.cid = c.id "
        "WHERE r.id BETWEEN ? AND ? "
        "GROUP BY c.did ORDER BY total DESC",
        start_ms,
        end_ms,
    )


def get_retention_by_interval(db, start_ms: int, end_ms: int) -> list[tuple]:
    """Per-interval-bucket retention for mature reviews in a single scan.

    Returns (bucket_label, total, correct) for predefined interval ranges.
    """
    labels = ("1d", "3d", "7d", "14d", "30d", "60d", "90d", "180d", "365d")
    rows = db.all(
        "SELECT "
        "CASE "
        "  WHEN lastIvl <= 1 THEN 0 "
        "  WHEN lastIvl <= 3 THEN 1 "
        "  WHEN lastIvl <= 7 THEN 2 "
        "  WHEN lastIvl <= 14 THEN 3 "
        "  WHEN lastIvl <= 30 THEN 4 "
        "  WHEN lastIvl <= 60 THEN 5 "
        "  WHEN lastIvl <= 90 THEN 6 "
        "  WHEN lastIvl <= 180 THEN 7 "
        "  ELSE 8 "
        "END AS bucket, "
        "COUNT(*) AS total, "
        "SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END) AS correct "
        "FROM revlog WHERE id BETWEEN ? AND ? AND type = 1 "
        "AND lastIvl >= 0 AND lastIvl <= 365 "
        "GROUP BY bucket ORDER BY bucket",
        start_ms,
        end_ms,
    )
    results = []
    for bucket, total, correct in rows:
        if total and 0 <= bucket < len(labels):
            results.append((labels[bucket], total, correct or 0))
    return results


def get_review_timestamps(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(review_epoch_ms, answer_time_ms) for session detection."""
    return db.all(
        "SELECT id, time FROM revlog WHERE id BETWEEN ? AND ? ORDER BY id",
        start_ms,
        end_ms,
    )


def get_lapses_by_deck(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(deck_id, lapse_count) for reviews where ease=1 and type=1."""
    return db.all(
        "SELECT c.did, COUNT(*) AS lapses "
        "FROM revlog r JOIN cards c ON r.cid = c.id "
        "WHERE r.id BETWEEN ? AND ? AND r.ease = 1 AND r.type = 1 "
        "GROUP BY c.did ORDER BY lapses DESC",
        start_ms,
        end_ms,
    )


def get_learning_velocity(db, start_ms: int, end_ms: int, offset_s: int = 0) -> list[tuple]:
    """(week_number, new_card_count) — new cards introduced per week.

    type=0 in revlog means a learning step (first introduction).
    """
    day = _day_expr(offset_s)
    return db.all(
        f"SELECT ({day} / 86400 / 7) AS week, COUNT(*) AS cnt "
        "FROM revlog WHERE id BETWEEN ? AND ? AND type = 0 "
        "GROUP BY week ORDER BY week",
        start_ms,
        end_ms,
    )


def get_topic_performance(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(deck_id, total_reviews, correct, total_time_ms) per deck."""
    return db.all(
        "SELECT c.did, COUNT(*) AS total, "
        "SUM(CASE WHEN r.ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(r.time) AS total_time "
        "FROM revlog r JOIN cards c ON r.cid = c.id "
        "WHERE r.id BETWEEN ? AND ? "
        "GROUP BY c.did ORDER BY total DESC",
        start_ms,
        end_ms,
    )


def get_tag_performance(db, start_ms: int, end_ms: int) -> list[tuple]:
    """(tags_string, total, correct, capped_time_ms) pre-aggregated per distinct tag set.

    Aggregating in SQL avoids duplicating full note tag strings per review in
    Python RAM (often 100x+ fewer rows on large collections).
    """
    return db.all(
        "SELECT n.tags, COUNT(*) AS total, "
        "SUM(CASE WHEN r.ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(CASE WHEN r.time > 60000 THEN 60000 ELSE r.time END) AS capped_time "
        "FROM revlog r "
        "JOIN cards c ON r.cid = c.id "
        "JOIN notes n ON c.nid = n.id "
        "WHERE r.id BETWEEN ? AND ? AND n.tags != '' AND n.tags != ' ' "
        "GROUP BY n.tags",
        start_ms,
        end_ms,
    )


def get_weekly_metrics(db, start_ms: int, end_ms: int, offset_s: int = 0) -> list[tuple]:
    """(week_number, total, correct, total_time_ms, active_days) per week."""
    day = _day_expr(offset_s)
    return db.all(
        f"SELECT ({day} / 86400 / 7) AS week, "
        "COUNT(*) AS total, "
        "SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END) AS correct, "
        "SUM(time) AS total_time, "
        f"COUNT(DISTINCT {day}) AS active_days "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY week ORDER BY week",
        start_ms,
        end_ms,
    )


# ---------------------------------------------------------------------------
# Card / deck helpers
# ---------------------------------------------------------------------------

def get_card_counts(db) -> dict:
    """Card counts by queue type."""
    rows = db.all("SELECT type, COUNT(*) FROM cards GROUP BY type")
    mapping = {0: "new", 1: "learning", 2: "review", 3: "relearning"}
    result = {"new": 0, "learning": 0, "review": 0, "relearning": 0}
    for t, cnt in rows:
        key = mapping.get(t, "new")
        result[key] = cnt
    return result


def get_mature_card_stats(db) -> dict:
    """Stats for mature cards (type=2 AND ivl >= 21)."""
    row = db.first(
        "SELECT COUNT(*), AVG(ivl), MAX(ivl) "
        "FROM cards WHERE type = 2 AND ivl >= 21"
    )
    if row and row[0]:
        return {
            "totalMature": row[0],
            "avgInterval": round(row[1], 1),
            "longestInterval": row[2],
        }
    return {"totalMature": 0, "avgInterval": 0, "longestInterval": 0}


def get_deck_names(col) -> dict:
    """Return {deck_id: full_deck_name} mapping."""
    result = {}
    for entry in col.decks.all_names_and_ids():
        result[entry.id] = entry.name
    return result


def get_contribution_heatmap(db, start_ms: int, end_ms: int, offset_s: int = 0) -> list[tuple]:
    """(day_epoch_seconds, review_count) for contribution heatmap.

    day values are Unix epoch seconds at local start-of-day, rollover-adjusted.
    """
    day = _day_expr(offset_s)
    return db.all(
        f"SELECT {day} AS day, COUNT(*) AS cnt "
        "FROM revlog WHERE id BETWEEN ? AND ? GROUP BY day ORDER BY day",
        start_ms,
        end_ms,
    )


def get_total_review_count(db, start_ms: int, end_ms: int) -> int:
    """Total number of reviews in the time range."""
    row = db.first(
        "SELECT COUNT(*) FROM revlog WHERE id BETWEEN ? AND ?",
        start_ms,
        end_ms,
    )
    return row[0] if row else 0


def get_mature_retention(db, start_ms: int, end_ms: int) -> tuple[int, int]:
    """(correct, total) for mature review cards in the time range."""
    row = db.first(
        "SELECT COUNT(*), SUM(CASE WHEN ease >= 2 THEN 1 ELSE 0 END) "
        "FROM revlog WHERE id BETWEEN ? AND ? AND type = 1 AND lastIvl >= 21",
        start_ms,
        end_ms,
    )
    if row and row[0]:
        return (row[1], row[0])
    return (0, 0)
