"""Health metrics written by demo_app/simulator.py into SQLite."""
import os
import sqlite3
import time

from .config import config

SCHEMA = "CREATE TABLE IF NOT EXISTS events (ts REAL, user TEXT, variant TEXT, outcome TEXT)"


def connect():
    conn = sqlite3.connect(config.metrics_db)
    conn.execute(SCHEMA)
    return conn


def record(conn, user, variant, outcome):
    conn.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (time.time(), user, variant, outcome))


def stats_since(since_ts):
    """Per-variant sample count, error rate and conversion rate since a time."""
    if not os.path.exists(config.metrics_db):
        return {}
    conn = connect()
    rows = conn.execute(
        "SELECT variant, COUNT(*), SUM(outcome='error'), SUM(outcome='converted') "
        "FROM events WHERE ts >= ? GROUP BY variant", (since_ts,)
    ).fetchall()
    conn.close()
    return {
        v: {"samples": n, "error_rate": (e or 0) / n, "conversion_rate": (c or 0) / n}
        for v, n, e, c in rows
    }


def clear():
    """Delete all recorded events (rows only, so a running simulator keeps working)."""
    conn = connect()
    n = conn.execute("DELETE FROM events").rowcount
    conn.commit()
    conn.close()
    return n
