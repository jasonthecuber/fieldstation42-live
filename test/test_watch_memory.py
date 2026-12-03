"""
Tests for the watch log and watch memory (Features #134): episodes seen lately, or planned into the
hours a channel is watched, aren't picked again for those hours while others are fresh.

Running
-------
    python3 -m pytest test/test_watch_memory.py
"""

import datetime
import sqlite3
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.modules.setdefault("ffmpeg", MagicMock())
sys.modules.setdefault("moviepy", MagicMock())
sys.modules.setdefault("moviepy.editor", MagicMock())

from fs42.watch_memory import WatchMemory, make_table  # noqa: E402

NOW = datetime.datetime(2026, 12, 2, 19, 0)


def at(days=0, h=20, m=0):
    return (NOW + datetime.timedelta(days=days)).replace(hour=h, minute=m)


def ep(name, count=0, duration=1500):
    return SimpleNamespace(path=f"/media/{name}.mp4", realpath=f"/media/{name}.mp4", count=count, duration=duration)


def names(matches):
    return sorted(m.path.split("/")[-1][:-4] for m in matches)


def db_with(rows, tmp_path):
    path = str(tmp_path / "fluid.db")
    with sqlite3.connect(path) as db:
        make_table(db)
        db.executemany("INSERT INTO watch_log VALUES (?, ?, ?, ?, ?)", rows)
    return path


def watched(station, start, minutes, realpath=None):
    """Rows for `minutes` minutes of `station` watched from `start`, one airing of `realpath`."""
    return [(station, (start + datetime.timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"),
             start.strftime("%Y-%m-%d %H:%M:%S"), realpath, "x") for i in range(minutes)]


# --- preferring fresh episodes ---------------------------------------------------------------------

def test_seen_lately_is_skipped():
    memory = WatchMemory(set(), {"/media/a.mp4": [at(-3)]})
    assert names(memory.prefer([ep("a"), ep("b"), ep("c")], at())) == ["b", "c"]


def test_seen_long_ago_is_fresh_again():
    memory = WatchMemory(set(), {"/media/a.mp4": [at(-40)]})
    assert names(memory.prefer([ep("a"), ep("b")], at())) == ["a", "b"]


def test_none_fresh_takes_the_one_seen_longest_ago():
    memory = WatchMemory(set(), {"/media/a.mp4": [at(-2)], "/media/b.mp4": [at(-9)], "/media/c.mp4": [at(-5)]})
    assert names(memory.prefer([ep("a"), ep("b"), ep("c")], at())) == ["b"]


def test_planned_soon_counts_as_shown():
    memory = WatchMemory(set(), {})
    memory.planned("/media/a.mp4", at(2), at(2, 20, 30))
    assert names(memory.prefer([ep("a"), ep("b")], at())) == ["b"]


def test_one_match_is_kept():
    memory = WatchMemory(set(), {"/media/a.mp4": [at(-1)]})
    assert names(memory.prefer([ep("a")], at())) == ["a"]


# --- watch hours -----------------------------------------------------------------------------------

def test_outside_watch_hours_uses_up_the_stale_ones():
    memory = WatchMemory({20, 21}, {"/media/a.mp4": [at(-3)]})
    assert names(memory.prefer([ep("a"), ep("b")], at(0, 3))) == ["a"]
    assert names(memory.prefer([ep("a"), ep("b")], at(0, 20))) == ["b"]


def test_outside_watch_hours_with_nothing_stale_takes_any():
    memory = WatchMemory({20}, {})
    assert names(memory.prefer([ep("a"), ep("b")], at(0, 3))) == ["a", "b"]


def test_a_show_running_into_a_watch_hour_counts_as_watched():
    memory = WatchMemory({20}, {})
    assert memory.watching(at(0, 19, 30), at(0, 20, 30))
    assert not memory.watching(at(0, 18, 30), at(0, 19, 0))


def test_planned_outside_watch_hours_doesnt_count():
    memory = WatchMemory({20}, {})
    memory.planned("/media/a.mp4", at(1, 3), at(1, 3, 30))
    assert names(memory.prefer([ep("a"), ep("b")], at())) == ["a", "b"]


def test_no_watch_hours_yet_means_every_hour():
    assert WatchMemory(set(), {}).watching(at(0, 4))


# --- reading the log -------------------------------------------------------------------------------

def test_load_reads_seen_and_watch_hours(tmp_path):
    rows = (watched("Cartoons", at(-1, 20), 25, "/media/a.mp4")
            + watched("Cartoons", at(-2, 20), 6, "/media/b.mp4")   # too short to count as seen
            + watched("SciFi", at(-3, 21), 12, "/media/c.mp4"))    # seen on another channel counts
    memory = WatchMemory.load(db_with(rows, tmp_path), "Cartoons", NOW)
    assert memory.hours == {20}  # two days with 5+ minutes; SciFi's hours are its own
    assert sorted(memory.shown) == ["/media/a.mp4", "/media/c.mp4"]


def test_one_day_isnt_a_habit(tmp_path):
    memory = WatchMemory.load(db_with(watched("Cartoons", at(-1, 20), 30, "/media/a.mp4"), tmp_path), "Cartoons", NOW)
    assert memory.hours == set()


def test_load_counts_planned_blocks_not_yet_on(tmp_path):
    blocks = [SimpleNamespace(content=ep("a"), start_time=at(1), end_time=at(1, 20, 30)),
              SimpleNamespace(content=ep("b"), start_time=at(-1), end_time=at(-1, 20, 30)),  # already aired
              SimpleNamespace(content=[ep("c")], start_time=at(1), end_time=at(1, 21))]       # a clip block
    memory = WatchMemory.load(db_with([], tmp_path), "Cartoons", NOW, blocks)
    assert sorted(memory.shown) == ["/media/a.mp4"]


def test_a_broken_log_plans_without_it(tmp_path):
    assert WatchMemory.load(str(tmp_path / "missing" / "fluid.db"), "Cartoons", NOW) is None


# --- the sampler -----------------------------------------------------------------------------------

def test_log_minute_writes_whats_on(tmp_path):
    from fs42_live import watch_log
    path = str(tmp_path / "fluid.db")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE liquid_blocks (station TEXT, start_time TEXT, end_time TEXT, title TEXT, content_json TEXT)")
        db.execute("CREATE TABLE catalog_entries (id INTEGER, realpath TEXT)")
        db.execute("INSERT INTO liquid_blocks VALUES ('Cartoons', '2026-12-02 19:00:00', '2026-12-02 19:30:00', 'Jetsons', '7')")
        db.execute("INSERT INTO catalog_entries VALUES (7, '/media/jetsons.mp4')")
    sm = MagicMock()
    sm.station_by_channel.side_effect = lambda n: {"network_name": "Cartoons"} if n == 3 else None
    with patch.object(watch_log, "StationManager", return_value=sm):
        watch_log.log_minute(path, {3, 9}, at(0, 19, 12))
        watch_log.log_minute(path, {3}, at(0, 19, 12).replace(second=40))  # same minute: one row
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT * FROM watch_log").fetchall()
    assert rows == [("Cartoons", "2026-12-02 19:12:00", "2026-12-02 19:00:00", "/media/jetsons.mp4", "Jetsons")]


def test_prune_drops_old_rows(tmp_path):
    from fs42_live import watch_log
    path = db_with(watched("Cartoons", at(-200), 2) + watched("Cartoons", at(-1), 2), tmp_path)
    watch_log.prune(path, NOW)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM watch_log").fetchone()[0] == 2
