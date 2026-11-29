"""Unit tests for lib/herdr_tabs.py (pure logic; no Herdr needed).

Run: python3 -m unittest discover -s tests
"""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import herdr_tabs as ht  # noqa: E402


class ChooseSplitTarget(unittest.TestCase):
    def test_documented_small_layouts(self):
        self.assertEqual(ht.choose_split_target(["p0"]), ("p0", "right"))              # 50|50
        self.assertEqual(ht.choose_split_target(["p0", "p1"]), ("p1", "down"))         # 50 | 25/25
        self.assertEqual(ht.choose_split_target(["p0", "p1", "p2"]), ("p0", "down"))   # 2x2

    def test_always_splits_a_largest_pane(self):
        # Simulate areas: splitting halves the target; the new pane gets the other half.
        for total in range(1, 40):
            panes, area = ["p0"], {"p0": 1.0}
            for i in range(1, total):
                target, _ = ht.choose_split_target(panes)
                self.assertEqual(area[target], max(area.values()), f"n={len(panes)} split a non-largest pane")
                area[target] /= 2
                panes.append(f"p{i}")
                area[f"p{i}"] = area[target]

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            ht.choose_split_target([])


class TabPanes(unittest.TestCase):
    def test_creation_order_not_listing_or_address_order(self):
        # herdr-app ls lists spatially; hc addresses are opaque (t19 -> t1b).
        tab = {"terminals": [
            {"terminal": "t1b", "pane": "pc"},
            {"terminal": "t19", "pane": "pa"},
            {"terminal": "t1a", "pane": "pb"},
            {"terminal": "t1c"},  # hidden sub-agent: no pane
        ]}
        created = {"t19": 100, "t1a": 200, "t1b": 300}
        self.assertEqual(ht.tab_panes(tab, created), ["pa", "pb", "pc"])

    def test_unknown_creation_time_sorts_last(self):
        tab = {"terminals": [{"terminal": "tx", "pane": "px"}, {"terminal": "t1", "pane": "p1"}]}
        with mock.patch.object(ht, "terminal_created_ms", side_effect=lambda a: 5 if a == "t1" else 1 << 62):
            self.assertEqual(ht.tab_panes(tab), ["p1", "px"])

    def test_none(self):
        self.assertEqual(ht.tab_panes(None), [])


class Detection(unittest.TestCase):
    def test_socket_means_inside(self):
        with mock.patch.dict(os.environ, {"HC_TERMINAL_SOCKET": "/x.sock"}, clear=True):
            self.assertEqual(ht.env_inside_herdr(), "HC_TERMINAL_SOCKET")

    def test_legacy_herdr_env(self):
        with mock.patch.dict(os.environ, {"HERDR_ENV": "1"}, clear=True):
            self.assertEqual(ht.env_inside_herdr(), "HERDR_ENV")

    def test_outside(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(ht.env_inside_herdr(), "")
            info = ht.detect(probe_window=False)
            self.assertFalse(info["inside_herdr"])
            self.assertFalse(info["visible_tabs"])


if __name__ == "__main__":
    unittest.main()
