"""Kleintest fuer feed_pruefen (T-210/A3-01, T-386).

Laeuft ohne Netz und ohne Zusatzpakete:
    python3 -m unittest discover -s tests -v

Die Datei tests/daten/dwd-feed-gekuerzt-2026-12-11.json ist eine ECHTE Kopie des DWD-WarnWetter-Feeds
vom 11.12.2026, nur gekuerzt (3 von 56 Warnungen, Flaechen auf wenige Punkte). Lehre aus T-386:
Pruefregeln immer gegen eine echte Feed-Kopie testen, nicht nur gegen ausgedachte Beispiele.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "wetter"))

from sturmwarn_bodensee import feed_pruefen  # noqa: E402

ECHT = os.path.join(HIER, "daten", "dwd-feed-gekuerzt-2026-12-11.json")


def echter_feed() -> dict:
    with open(ECHT, encoding="utf-8") as f:
        return json.load(f)


class FeedPruefen(unittest.TestCase):
    def setUp(self) -> None:
        self.feed = echter_feed()
        self.jetzt = self.feed["time"] / 1000 + 60  # eine Minute nach Erstellung des Feeds

    def test_echter_feed_mit_warnungsliste_ist_plausibel(self) -> None:
        self.assertIsInstance(self.feed["warnings"], list)
        self.assertIsNone(feed_pruefen(self.feed, self.jetzt))

    def test_warnungen_als_objekt_weiter_erlaubt(self) -> None:
        feed = copy.deepcopy(self.feed)
        feed["warnings"] = {"x": feed["warnings"]}
        self.assertIsNone(feed_pruefen(feed, self.jetzt))

    def test_leere_warnungen_sind_gueltig(self) -> None:
        # Ruhiger Tag: deutschlandweit keine Warnung. Darf KEINE Fehlermail ausloesen.
        for wert in ([], {}):
            feed = copy.deepcopy(self.feed)
            feed["warnings"] = wert
            feed["binnenSee"] = {}
            self.assertIsNone(feed_pruefen(feed, self.jetzt), f"warnings={wert!r} muss gueltig sein")

    def test_andere_typen_sind_unplausibel(self) -> None:
        for wert in ("text", 5, None, True):
            feed = copy.deepcopy(self.feed)
            feed["warnings"] = wert
            self.assertIsNotNone(feed_pruefen(feed, self.jetzt), f"warnings={wert!r} haette abgelehnt werden muessen")
        feed = copy.deepcopy(self.feed)
        del feed["warnings"]
        self.assertIsNotNone(feed_pruefen(feed, self.jetzt))

    def test_binnensee_muss_objekt_sein(self) -> None:
        feed = copy.deepcopy(self.feed)
        feed["binnenSee"] = []
        self.assertIsNotNone(feed_pruefen(feed, self.jetzt))

    def test_alter_feed_und_zukunft_sind_unplausibel(self) -> None:
        self.assertIsNotNone(feed_pruefen(self.feed, self.feed["time"] / 1000 + 181 * 60))
        self.assertIsNotNone(feed_pruefen(self.feed, self.feed["time"] / 1000 - 16 * 60))

    def test_kein_objekt(self) -> None:
        self.assertIsNotNone(feed_pruefen([], self.jetzt))


if __name__ == "__main__":
    unittest.main()
