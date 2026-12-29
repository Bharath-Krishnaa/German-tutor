import json
import sqlite3
from contextlib import closing
from pathlib import Path

DB = Path(__file__).parent / "tutor.db"

TABLES = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, mode TEXT, role TEXT, text TEXT, extras TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS mistakes (
    id INTEGER PRIMARY KEY, wrong TEXT, correct TEXT, rule TEXT, category TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS words (
    word TEXT PRIMARY KEY, meaning TEXT, example TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY, kind TEXT, content TEXT, answers TEXT, results TEXT, score REAL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT);
"""


def query(sql, params=()):
    with closing(sqlite3.connect(DB)) as db, db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, params).fetchall()]


def insert(table, **values):
    names = ", ".join(values)
    marks = ", ".join("?" * len(values))
    with closing(sqlite3.connect(DB)) as db, db:
        return db.execute(f"INSERT OR REPLACE INTO {table} ({names}) VALUES ({marks})",
                          list(values.values())).lastrowid


def setup():
    with closing(sqlite3.connect(DB)) as db, db:
        db.executescript(TABLES)


def get_setting(name, default):
    rows = query("SELECT value FROM settings WHERE name = ?", (name,))
    return rows[0]["value"] if rows else default


def get_exercise(exercise_id):
    rows = query("SELECT * FROM exercises WHERE id = ?", (exercise_id,))
    if not rows:
        return None
    row = rows[0]
    for name in ("content", "answers", "results"):
        row[name] = json.loads(row[name]) if row[name] else None
    return row
