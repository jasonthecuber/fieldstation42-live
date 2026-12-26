"""
Tests for remove_watched (Features #150): a show removed as it's watched, with no episodes left,
has its hours filled in from the nearest hour's shows, not off the air.

Running
-------
    python3 -m pytest test/test_remove_watched.py
"""

import datetime
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.modules.setdefault("ffmpeg", MagicMock())
sys.modules.setdefault("moviepy", MagicMock())
sys.modules.setdefault("moviepy.editor", MagicMock())

from fs42.liquid_schedule import LiquidSchedule  # noqa: E402

SEVEN = datetime.datetime(2026, 12, 28, 7, 0)  # a Monday
TODAY = {"tags": "Today", "sequence": "Today"}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _schedule(have, hours, **conf):
    sched = LiquidSchedule.__new__(LiquidSchedule)
    sched._l = MagicMock()
    sched.conf = {"network_name": "NBC", "clip_shows": {}, "remove_watched": ["Today"],
                  **{d: hours for d in DAYS}, **conf}
    sched.catalog = SimpleNamespace(get_all_by_tag=lambda t: [SimpleNamespace(duration=1500)] if t in have else None)
    return sched


def test_a_show_with_episodes_left_keeps_its_hour():
    sched = _schedule({"Today", "Alf"}, {"7": TODAY, "9": {"tags": ["Alf"], "random_tags": True}})
    assert sched._filled_in(TODAY, "Today", None, SEVEN) == (TODAY, "Today", None)


def test_none_left_plays_the_nearest_hours_shows():
    sched = _schedule({"Alf", "Cheers"}, {"7": TODAY, "8": TODAY,
                                          "9": {"tags": ["Alf", "Gone"], "random_tags": True},
                                          "12": {"tags": ["Cheers"], "random_tags": True}})
    slot, tag, index = sched._filled_in(TODAY, "Today", None, SEVEN)
    assert (tag, index, slot["tags"]) == ("Alf", 0, ["Alf"])
    assert "sequence" not in slot
    assert TODAY == {"tags": "Today", "sequence": "Today"}


def test_an_hour_in_order_is_borrowed_from_last():
    hours = {"7": TODAY, "8": {"tags": "Tonight", "sequence": "Tonight"}, "20": {"tags": "Cheers"}}
    assert _schedule({"Tonight", "Cheers"}, hours)._filled_in(TODAY, "Today", None, SEVEN)[1] == "Cheers"
    slot, tag, _ = _schedule({"Tonight"}, hours)._filled_in(TODAY, "Today", None, SEVEN)
    assert tag == "Tonight" and "sequence" not in slot


def test_signoff_hours_arent_borrowed_and_nothing_to_borrow_leaves_it():
    sched = _schedule({"Flag"}, {"6": {"event": "signoff", "tags": "Flag"}, "7": TODAY})
    assert sched._filled_in(TODAY, "Today", None, SEVEN) == (TODAY, "Today", None)


def test_a_show_emptied_on_purpose_stays_off_the_air():
    sched = _schedule({"Alf"}, {"7": TODAY, "9": {"tags": "Alf"}}, remove_watched=[])
    assert sched._filled_in(TODAY, "Today", None, SEVEN) == (TODAY, "Today", None)


def test_a_list_with_others_left_picks_from_itself():
    slot = {"tags": ["Today", "Alf"], "random_tags": True}
    sched = _schedule({"Alf", "Cheers"}, {"7": slot, "8": {"tags": "Cheers"}})
    assert sched._filled_in(slot, "Today", 0, SEVEN) == (slot, "Today", 0)
