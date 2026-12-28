"""
Tests for a commercial-free channel's filler after a show (break_strategy "end"): its clips have to fit
before the next show starts, and they take turns (Features #155).

Running
-------
    python3 -m unittest test.test_free_fill_fits -v
"""

import collections
import datetime
import logging
import random
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.modules.setdefault("ffmpeg", MagicMock())
sys.modules.setdefault("moviepy", MagicMock())
sys.modules.setdefault("moviepy.editor", MagicMock())

from fs42.catalog import ShowCatalog  # noqa: E402

START = datetime.datetime(2026, 12, 28, 12, 0)


def _clip(path, duration):
    return SimpleNamespace(path=path, realpath=path, duration=duration, title=path, content_type="bump",
                           media_type="video", hints=[], tag="bump", count=0)


def _catalog(lengths, post=()):
    catalog = ShowCatalog.__new__(ShowCatalog)
    catalog.config = {"network_name": "PBS", "commercial_free": True, "schedule_increment": 30,
                      "break_strategy": "end", "break_duration": 120, "bump_dir": "bump"}
    catalog.clip_index = {"bump": [_clip(f"clip{i}", d) for i, d in enumerate(lengths)]}
    if post:
        catalog.clip_index["bump-post"] = [_clip(f"post{i}", d) for i, d in enumerate(post)]
    catalog._l = logging.getLogger("test")
    catalog.min_gap = 3
    return catalog


def _played(blocks):
    out = []
    for b in blocks:
        out += [c for c in (b.start_bump, *b.comms, b.end_bump) if c]
    return out


class TestFreeFillFits(unittest.TestCase):
    def setUp(self):
        random.seed(155)

    def test_never_runs_into_the_next_show(self):
        catalog = _catalog([38, 50, 66, 78, 93, 110, 130, 175, 249], post=[10])
        for gap in range(5, 900, 7):
            blocks = catalog.make_reel_fill(START, gap)
            self.assertLessEqual(sum(b.duration for b in blocks), gap, gap)

    def test_all_the_time_is_filled_down_to_less_than_the_shortest_clip(self):
        catalog = _catalog([38, 50, 66, 78, 93, 110, 130, 175, 249], post=[10])
        for gap in range(60, 900, 7):
            blocks = catalog.make_reel_fill(START, gap)
            self.assertGreaterEqual(sum(b.duration for b in blocks), gap - 38, gap)

    def test_clips_take_turns(self):
        catalog = _catalog([40] * 10)
        seen = collections.Counter(c.path for _ in range(10) for c in _played(catalog.make_reel_fill(START, 85)))
        self.assertEqual(len(seen), 10)
        self.assertEqual(set(seen.values()), {2})


if __name__ == "__main__":
    unittest.main()
