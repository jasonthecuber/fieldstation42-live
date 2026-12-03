"""The watch log (Features #134): once a minute, a row for each channel someone's watching live, with
the episode on it then. fs42/watch_memory.py reads it when a channel is planned."""

import asyncio
import datetime
import logging
import sqlite3

from fs42.station_manager import StationManager
from fs42.watch_memory import KEEP_DAYS, make_table
from fs42_live import audience

_l = logging.getLogger("FS42LIVE")

EVERY = 60  # seconds


def _on_now(db, station, now):
    """(block start, realpath, title) of what's on `station` at `now`; realpath None if it isn't an episode."""
    stamp = now.strftime("%Y-%m-%d %H:%M:%S")
    row = db.execute("SELECT start_time, content_json, title FROM liquid_blocks"
                     " WHERE station = ? AND start_time <= ? AND end_time > ? ORDER BY start_time DESC LIMIT 1",
                     (station, stamp, stamp)).fetchone()
    if row is None:
        return None, None, None
    start, content, title = row
    realpath = None
    if isinstance(content, int) or (isinstance(content, str) and content.isdigit()):
        found = db.execute("SELECT realpath FROM catalog_entries WHERE id = ?", (int(content),)).fetchone()
        realpath = found[0] if found else None
    return str(start), realpath, title


def log_minute(db_path, channels, now):
    """Write this minute's row for each channel number in `channels`."""
    minute = now.replace(second=0, microsecond=0)
    sm = StationManager()
    with sqlite3.connect(db_path, timeout=30) as db:
        make_table(db)
        for number in sorted(channels):
            station = sm.station_by_channel(number)
            if station is None:
                continue
            name = station["network_name"]
            start, realpath, title = _on_now(db, name, now)
            db.execute("INSERT OR IGNORE INTO watch_log (station, minute, block_start, realpath, title)"
                       " VALUES (?, ?, ?, ?, ?)",
                       (name, minute.strftime("%Y-%m-%d %H:%M:%S"), start, realpath, title))


def prune(db_path, now):
    """Rows older than KEEP_DAYS go."""
    with sqlite3.connect(db_path, timeout=30) as db:
        make_table(db)
        db.execute("DELETE FROM watch_log WHERE minute < ?",
                   ((now - datetime.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d %H:%M:%S"),))


def watched_now():
    """Channel numbers someone's watching live right now."""
    return {e["channel"] for e in audience.now() if e.get("kind") == "live" and e.get("channel") is not None}


async def keep_logged():
    pruned = None
    while True:
        try:
            now = datetime.datetime.now()
            db_path = StationManager().server_conf["db_path"]
            if pruned != now.date():
                await asyncio.to_thread(prune, db_path, now)
                pruned = now.date()
            channels = watched_now()
            if channels:
                await asyncio.to_thread(log_minute, db_path, channels, now)
        except Exception:
            _l.exception("watch log: couldn't write this minute")
        await asyncio.sleep(EVERY)
