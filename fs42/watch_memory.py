"""fs42_live: what's been watched, so a channel doesn't show an episode again soon at a time someone's
likely to be watching it (Features #134).

fs42_live's watch log (fs42_live/watch_log.py) writes a row for each minute a channel is watched, with
the episode on at the time. From that:

- an episode is *seen* when it was on screen for SEEN_MINUTES or more of one airing, on any channel;
- a channel's *watch hours* are the hours of the day it was watched (WATCH_MINUTES or more) on at least
  WATCH_DAYS different days in the last LEARN_DAYS. A channel with none yet counts every hour.

When the planner picks an episode for a slot in a channel's watch hours, it skips the ones seen, or
already planned into its watch hours, within FRESH_DAYS of the slot while it has others to choose from;
with none left, it takes the one whose nearest showing is furthest from the slot. Outside the watch
hours it does the opposite and uses up the ones that aren't fresh, saving the fresh ones for when
someone's watching.
"""

import datetime
import logging
import sqlite3

SEEN_MINUTES = 10
WATCH_MINUTES = 5
WATCH_DAYS = 2
LEARN_DAYS = 28
FRESH_DAYS = 30
KEEP_DAYS = 120  # the log keeps this long

_l = logging.getLogger("Liquid")

TABLE = """CREATE TABLE IF NOT EXISTS watch_log (
               station TEXT NOT NULL,
               minute TEXT NOT NULL,
               block_start TEXT,
               realpath TEXT,
               title TEXT,
               PRIMARY KEY (station, minute))"""


def make_table(db):
    db.execute(TABLE)


class WatchMemory:
    def __init__(self, hours, shown):
        """hours: the channel's watch hours (0-23), empty for every hour. shown: {realpath: [datetime, ...]},
        when each episode was seen (anywhere) or planned into this channel's watch hours."""
        self.hours = set(hours)
        self.shown = {k: list(v) for k, v in shown.items()}

    @classmethod
    def load(cls, db_path, station, now, blocks=()):
        """The memory for `station`, planning from `now`, with the blocks already planned (not yet on)."""
        try:
            with sqlite3.connect(db_path, timeout=30) as db:
                make_table(db)
                hours = cls._watch_hours(db, station, now)
                shown = cls._seen(db, now)
        except sqlite3.Error as e:
            _l.warning(f"[{station}] Couldn't read the watch log, planning without it: {e}")
            return None
        memory = cls(hours, shown)
        for block in blocks:
            content = getattr(block, "content", None)
            start = getattr(block, "start_time", None)
            if content is not None and not isinstance(content, list) and start is not None and start >= now:
                memory.planned(getattr(content, "realpath", None), start, getattr(block, "end_time", None))
        return memory

    @staticmethod
    def _watch_hours(db, station, now):
        since = (now - datetime.timedelta(days=LEARN_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
        rows = db.execute(
            """SELECT hour, COUNT(*) FROM (
                   SELECT substr(minute, 1, 10) AS day, CAST(substr(minute, 12, 2) AS INTEGER) AS hour
                   FROM watch_log WHERE station = ? AND minute >= ?
                   GROUP BY day, hour HAVING COUNT(*) >= ?)
               GROUP BY hour HAVING COUNT(*) >= ?""",
            (station, since, WATCH_MINUTES, WATCH_DAYS)).fetchall()
        return {h for h, _ in rows}

    @staticmethod
    def _seen(db, now):
        since = (now - datetime.timedelta(days=FRESH_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
        shown = {}
        for realpath, start in db.execute(
                """SELECT realpath, MIN(minute) FROM watch_log
                   WHERE minute >= ? AND realpath IS NOT NULL
                   GROUP BY station, block_start, realpath HAVING COUNT(*) >= ?""",
                (since, SEEN_MINUTES)):
            try:
                shown.setdefault(realpath, []).append(datetime.datetime.fromisoformat(start))
            except ValueError:
                continue
        return shown

    def watching(self, start, end=None):
        """Whether someone's likely watching the channel between these times."""
        if not self.hours:
            return True
        if end is None or end <= start:
            end = start + datetime.timedelta(seconds=1)
        hour = start.replace(minute=0, second=0, microsecond=0)
        while hour < end:
            if hour.hour in self.hours:
                return True
            hour += datetime.timedelta(hours=1)
        return False

    def planned(self, realpath, start, end=None):
        """An episode is planned: in the watch hours, it counts as shown then."""
        if realpath and self.watching(start, end):
            self.shown.setdefault(realpath, []).append(start)

    def _gap(self, candidate, when):
        """How far the candidate's nearest showing is from `when`, in seconds (None for never)."""
        times = self.shown.get(getattr(candidate, "realpath", None) or candidate.path)
        if not times:
            return None
        return min(abs((t - when).total_seconds()) for t in times)

    def prefer(self, matches, when):
        """The matches to pick among for a slot at `when` (the planner still takes the least played)."""
        if len(matches) < 2:
            return matches
        fresh_for = FRESH_DAYS * 86400
        gaps = [(m, self._gap(m, when)) for m in matches]
        fresh = [m for m, g in gaps if g is None or g >= fresh_for]
        stale = [m for m, g in gaps if g is not None and g < fresh_for]
        if not self.watching(when, when + datetime.timedelta(seconds=min(m.duration for m in matches))):
            return stale or matches
        if fresh:
            return fresh
        furthest = max(g for _, g in gaps)
        return [m for m, g in gaps if g >= furthest - 86400]  # within a day of the furthest
