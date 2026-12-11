"""Sturmwarnung Bodensee fuer den Skipper Simulator (29.10.2026).

Holt den WarnWetter-Feed des Deutschen Wetterdienstes (gemeinde_warnings_v2.json, Feld ``binnenSee``) und schreibt
``ausgabe-sturm/sturmwarn-bodensee.json``::

    { "zeit": "2026-10-29T12:00:00Z", "quelle": "Deutscher Wetterdienst (WarnWetter)",
      "bereiche": { "west": 0, "mitte": 1, "ost": 2 } }

Stufen wie die echten Leuchten: 0 aus, 1 Starkwindwarnung (40 Blitze/min), 2 Sturmwarnung (90 Blitze/min).
Warnzellen des DWD (cap_warncellids): Bodensee-West 208439000, Bodensee-Mitte 208438000, Bodensee-Ost 208440000.
Zuordnung wie BinnenSkipper (stormlight.php, classify): Stufe >= 3 oder „Sturm/Orkan“ im Text = Sturm; sonst Eintrag vorhanden = Starkwind.
Spielwetter, kein Warndienst. Nur Standardbibliothek. Aufruf: python wetter/sturmwarn_bodensee.py
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
import time
import urllib.request

FEED = "https://s3.eu-central-1.amazonaws.com/app-prod-static.warnwetter.de/v16/gemeinde_warnings_v2.json"
ZELLEN = {"west": "208439000", "mitte": "208438000", "ost": "208440000"}
AUS = os.environ.get("STURM_OUT_DIR") or "ausgabe-sturm"


def holen() -> dict:
    # Test ohne Netz: STURM_FEED_DATEI=<Pfad> liest die Datei statt des DWD-Feeds (nur zum lokalen Pruefen)
    if os.environ.get("STURM_FEED_DATEI"):
        with open(os.environ["STURM_FEED_DATEI"], "rb") as f:
            return json.loads(f.read().decode("utf-8"))
    anfrage = urllib.request.Request(FEED, headers={"User-Agent": "SkipperSimulator-Wetter/1.0"})
    with urllib.request.urlopen(anfrage, timeout=30) as antwort:
        roh = antwort.read()
    if roh[:2] == b"\x1f\x8b":
        roh = gzip.decompress(roh)
    return json.loads(roh.decode("utf-8"))


def schwerste(eintrag) -> dict | None:
    if isinstance(eintrag, list):
        kandidaten = [e for e in eintrag if isinstance(e, dict)]
    elif isinstance(eintrag, dict) and isinstance(eintrag.get("warnings"), list):
        kandidaten = [e for e in eintrag["warnings"] if isinstance(e, dict)]
    elif isinstance(eintrag, dict):
        kandidaten = [eintrag]
    else:
        return None
    return max(kandidaten, key=lambda e: int(e.get("level") or -1), default=None)


def stufe(eintrag) -> int:
    if eintrag is None:
        return 0
    o = schwerste(eintrag)
    if o is None:
        return 1  # Eintrag da, aber unlesbar: lieber warnen
    level = o.get("level")
    text = " ".join(str(o.get(k) or "") for k in ("event", "headline", "description")).lower()
    if (isinstance(level, (int, float)) and level >= 3) or "sturm" in text or "orkan" in text:
        return 2
    return 1


def feed_pruefen(feed, jetzt: float | None = None) -> str | None:
    """Gibt None zurueck, wenn der Feed plausibel ist, sonst den Grund (T-210/A3-01).
    Ein leerer/kaputter/veralteter Feed darf NIE als frische Entwarnung gestempelt werden."""
    if not isinstance(feed, dict):
        return "Feed ist kein JSON-Objekt"
    if not isinstance(feed.get("binnenSee"), dict):
        return "Feld binnenSee fehlt oder ist kein Objekt"
    # Im echten DWD-Feed ist warnings eine LISTE (11.12.2026: 54 Eintraege); ein Objekt wird weiter angenommen,
    # falls der DWD das Format wechselt. LEER ist gueltig: an ruhigen Tagen gibt es deutschlandweit keine Warnung.
    # Unplausibel ist nur: Feld fehlt oder falscher Typ (Text, Zahl, null …) (T-386).
    if "warnings" not in feed or not isinstance(feed["warnings"], (list, dict)):
        return "Feld warnings fehlt oder ist weder Liste noch Objekt"
    t = feed.get("time")
    if isinstance(t, bool) or not isinstance(t, (int, float)):
        return "Feld time fehlt oder ist keine Zahl"
    alter = ((jetzt if jetzt is not None else time.time()) * 1000 - t) / 60000.0  # Minuten
    if alter > 180:
        return f"Feed ist {alter:.0f} Minuten alt (mehr als 180)"
    if alter < -15:
        return "Zeit des Feeds liegt in der Zukunft"
    return None


def main() -> int:
    try:
        feed = holen()
    except Exception as fehler:  # noqa: BLE001 — jeder Fehler: alte Datei bleibt, Lauf rot
        print(f"::error::WarnWetter-Feed nicht lesbar: {fehler}", file=sys.stderr)
        return 1
    grund = feed_pruefen(feed)
    if grund:  # alte Datei bleibt unveraendert liegen (die App wirft sie nach 30 Minuten selbst weg), Lauf rot, kein Upload
        print(f"::error::WarnWetter-Feed unplausibel, nichts geschrieben: {grund}", file=sys.stderr)
        return 1
    see = feed["binnenSee"]
    bereiche = {}
    for name, zelle in ZELLEN.items():
        eintrag = see.get(zelle)
        if eintrag is None:  # Rückfall: Zelle über den Text finden
            muster = re.compile(r"bodensee\s*-?\s*" + {"west": "west", "mitte": "mitte", "ost": "ost"}[name], re.I)
            eintrag = next((v for v in see.values() if muster.search(json.dumps(v, ensure_ascii=False))), None)
        bereiche[name] = stufe(eintrag)
    os.makedirs(AUS, exist_ok=True)
    aus = {"zeit": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "quelle": "Deutscher Wetterdienst (WarnWetter)", "bereiche": bereiche}
    ziel = os.path.join(AUS, "sturmwarn-bodensee.json")
    with open(ziel + ".neu", "w", encoding="utf-8") as f:   # erst daneben schreiben, dann umbenennen
        json.dump(aus, f, ensure_ascii=False)
    os.replace(ziel + ".neu", ziel)
    print(json.dumps(aus, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
