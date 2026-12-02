import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = os.environ.get("PULSEPATH_DB", str(Path(__file__).resolve().parent.parent / "pulsepath.db"))

EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS community_events (id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
  skill TEXT NOT NULL DEFAULT 'all', weekday INTEGER, event_date TEXT, start TEXT, "end" TEXT, indoor INTEGER,
  venue_name TEXT, address TEXT, lat REAL, lon REAL, intensity TEXT NOT NULL DEFAULT 'moderate', description TEXT,
  host TEXT, attendees INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'user', url TEXT,
  external_id TEXT UNIQUE, fetched_at TEXT);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (id INTEGER PRIMARY KEY CHECK (id = 1), survey TEXT NOT NULL, plan TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schedule_events (id INTEGER PRIMARY KEY, date TEXT, weekday INTEGER, title TEXT NOT NULL,
  start TEXT NOT NULL, "end" TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'commitment', event_id INTEGER);
CREATE TABLE IF NOT EXISTS habits (date TEXT NOT NULL, key TEXT NOT NULL, done INTEGER NOT NULL, PRIMARY KEY (date, key));
CREATE TABLE IF NOT EXISTS weights (date TEXT PRIMARY KEY, weight REAL NOT NULL);
CREATE TABLE IF NOT EXISTS overrides (date TEXT NOT NULL, slot TEXT NOT NULL, mode TEXT NOT NULL, PRIMARY KEY (date, slot));
CREATE TABLE IF NOT EXISTS venues (id INTEGER PRIMARY KEY, name TEXT, kind TEXT, lat REAL, lon REAL, source TEXT, sport TEXT, distance_km REAL);
CREATE TABLE IF NOT EXISTS rsvps (event_id INTEGER PRIMARY KEY, date TEXT NOT NULL, schedule_id INTEGER);
CREATE TABLE IF NOT EXISTS geocache (q TEXT PRIMARY KEY, lat REAL, lon REAL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS workouts (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, type TEXT NOT NULL,
  duration_min INTEGER NOT NULL, description TEXT, source TEXT NOT NULL, rating INTEGER);
CREATE TABLE IF NOT EXISTS workout_log (id INTEGER PRIMARY KEY, date TEXT NOT NULL, workout_id INTEGER, name TEXT NOT NULL,
  duration_min INTEGER NOT NULL, rating INTEGER, notes TEXT);
CREATE TABLE IF NOT EXISTS goals (id INTEGER PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL, unit TEXT,
  start_value REAL, target_value REAL, current_value REAL, lower_is_better INTEGER NOT NULL DEFAULT 0,
  target_date TEXT NOT NULL, created TEXT NOT NULL);
""" + EVENTS_TABLE


@contextmanager
def tx():
    """Connection that commits on success, rolls back on error, and always closes."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def _migrate_events(con) -> None:
    """v1 stored made-up sample events (seeded=1). Drop them (and anything pointing at them); keep user posts."""
    cols = {r["name"] for r in con.execute("PRAGMA table_info(community_events)")}
    if not cols or "source" in cols:
        return
    fake = [r["id"] for r in con.execute("SELECT id FROM community_events WHERE seeded = 1")]
    for eid in fake:
        con.execute("DELETE FROM schedule_events WHERE event_id = ?", (eid,))
        con.execute("DELETE FROM rsvps WHERE event_id = ?", (eid,))
    con.execute("ALTER TABLE community_events RENAME TO community_events_v1")
    con.executescript(EVENTS_TABLE)
    con.execute("""INSERT INTO community_events (id, title, category, skill, weekday, start, "end", indoor, venue_name,
                   intensity, description, host, attendees, source)
                   SELECT id, title, category, skill, weekday, start, "end", indoor, venue_name, intensity, description,
                   host, attendees, 'user' FROM community_events_v1 WHERE seeded = 0""")
    con.execute("DROP TABLE community_events_v1")
    con.execute("DELETE FROM venues WHERE source = 'sample'")


def init() -> None:
    with tx() as con:
        con.executescript(SCHEMA.replace(EVENTS_TABLE, ""))
        _migrate_events(con)
        con.executescript(EVENTS_TABLE)
