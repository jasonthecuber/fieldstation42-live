"""
Tests for _to_step (Features #133): a slot that would end off the channel's steps runs to the next
one, so the shows after it start on the hour and half hour.

Running
-------
    python3 -m pytest test/test_to_step.py
"""

import datetime
import sys
from unittest.mock import MagicMock

sys.modules.setdefault("ffmpeg", MagicMock())
sys.modules.setdefault("moviepy", MagicMock())
sys.modules.setdefault("moviepy.editor", MagicMock())

from fs42.liquid_schedule import LiquidSchedule  # noqa: E402

to_step = LiquidSchedule._to_step


def at(h, m, s=0):
    return datetime.datetime(2026, 12, 2, h, m, s)


def test_on_a_step_stays():
    assert to_step(at(18, 30), 1800, 30) == 1800


def test_from_quarter_past_runs_to_the_hour():
    assert to_step(at(18, 15), 1800, 30) == 2700  # 18:15 to 19:00


def test_hour_show_from_quarter_past_runs_to_half_past():
    assert to_step(at(18, 15), 3600, 30) == 4500  # 18:15 to 19:30


def test_odd_seconds_run_to_the_step():
    assert (at(18, 7, 12) + datetime.timedelta(seconds=to_step(at(18, 7, 12), 1680, 30))) == at(19, 0)


def test_past_midnight():
    assert at(23, 45) + datetime.timedelta(seconds=to_step(at(23, 45), 1800, 30)) == at(23, 45) + datetime.timedelta(minutes=45)


def test_commercial_free_is_left_alone():
    assert to_step(at(18, 7), 1731.5, 0) == 1731.5
    assert to_step(at(18, 7), 1731.5, None) == 1731.5


def test_fifteen_minute_steps():
    assert to_step(at(18, 5), 1800, 15) == 2400  # 18:05 to 18:45
