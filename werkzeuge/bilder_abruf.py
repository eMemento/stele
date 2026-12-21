#!/usr/bin/env python3
"""Holt zu jeder Stele das Bild der Person aus Wikimedia Commons, sofern vorhanden.

Welches Bild zu einer Person gehört, sagt Wikidata (Eigenschaft P18 „Bild“).
Aufgenommen werden nur Bilder, die gemeinfrei sind oder unter CC0, CC BY oder
CC BY-SA stehen. Urheber (falls nötig korrigiert in daten/bildnachweise.csv), Lizenz und Quelle kommen in den Registereintrag
(Feld „bild“) und stehen auf der Stele. Die Bilddatei selbst liegt unter
daten/bilder/<kennung>.<endung>; bauen.py kopiert sie in die Website, weil die
Seiten nichts von fremden Servern laden.

Geladen wird ein verkleinertes Vorschaubild von Commons (330 Pixel breit). Es wird
mit ImageMagick einheitlich nach sRGB umgerechnet und ohne eingebettete Metadaten
als JPEG gespeichert; manche Vorschaubilder tragen sonst Farbprofile von 400 KB.

Aufruf (aus dem Repository):  python3 werkzeuge/bilder_abruf.py
Braucht Python 3, ImageMagick 7 („magick“) und Netz zu www.wikidata.org,
commons.wikimedia.org und upload.wikimedia.org.
"""
import csv
import datetime
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from wikidata_abruf import KOPF, STELEN, WURZEL, abfrage, zeichenkette  # noqa: E402

BILDER = WURZEL / "daten" / "bilder"
NACHWEISE = WURZEL / "daten" / "bildnachweise.csv"
COMMONS = "https://commons.wikimedia.org/w/api.php"
BREITE = 330
SRGB = pathlib.Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc")  # macOS; sonst nur umwandeln
STEIN = "#EEECE8"  # Hintergrund für transparente Bilder
ERLAUBT = re.compile(r"^(Public domain|PD\b|CC0|CC BY(-SA)? \d)", re.IGNORECASE)


def commons(**werte):
    werte.update(format="json", formatversion="2")
    url = COMMONS + "?" + urllib.parse.urlencode(werte)
    for versuch in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=30) as antwort:
                return json.load(antwort)
        except Exception as fehler:
            if versuch == 4:
                raise
            print(f"  erneuter Versuch nach Fehler: {fehler}", file=sys.stderr)
            time.sleep(2 * (versuch + 1))


def laden(url):
    for versuch in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=60) as antwort:
                return antwort.read(), antwort.headers.get_content_type()
        except Exception as fehler:
            if versuch == 4:
                raise
            print(f"  erneuter Versuch nach Fehler: {fehler}", file=sys.stderr)
            time.sleep(3 * (versuch + 1))


def klartext(wert):
    """HTML aus den Commons-Metadaten in einfachen Text verwandeln."""
    text = re.sub(r"<[^>]+>", " ", wert or "")
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    text = re.sub(r"\s+([.,;:)])", r"\1", text)
    if text.endswith(")") and "(" not in text:
        text = text[:-1].rstrip()
    return text


def urheber(meta):
    """Urheber laut Commons; ersatzweise die Quellenangabe (Attribution, Credit)."""
    for feld in ("Artist", "Attribution", "Credit"):
        text = klartext(meta.get(feld, {}).get("value"))
        treffer = re.match(r"No machine-readable author provided\. (.+?) assumed", text)
        if treffer:
            text = treffer.group(1).replace("~commonswiki", "")
        if text and "http" not in text:
            return text[:200]
    return None


def normalisieren(daten, ziel):
    """Bild nach sRGB umrechnen, Transparenz auf Steinfarbe legen, Metadaten entfernen, als JPEG speichern."""
    with tempfile.TemporaryDirectory() as ordner:
        roh = pathlib.Path(ordner) / "roh"
        roh.write_bytes(daten)
        befehl = ["magick", f"{roh}[0]"]
        if SRGB.exists():
            befehl += ["-profile", str(SRGB)]
        befehl += ["-colorspace", "sRGB", "-background", STEIN, "-alpha", "remove", "-alpha", "off",
                   "-strip", "-interlace", "JPEG", "-sampling-factor", "4:2:0", "-quality", "85", str(ziel)]
        subprocess.run(befehl, check=True)


def main():
    if not shutil.which("magick"):
        sys.exit("ImageMagick 7 („magick“) wird gebraucht.")
    BILDER.mkdir(parents=True, exist_ok=True)
    dateien = sorted(STELEN.glob("*.json"))
    stelen = {p: json.loads(p.read_text(encoding="utf-8")) for p in dateien}

    # 1. Bild laut Wikidata
    qids = sorted({s["kennungen"]["wikidata"] for s in stelen.values()})
    bild_von = {}
    for i in range(0, len(qids), 50):
        antwort = abfrage(action="wbgetentities", ids="|".join(qids[i:i + 50]), props="claims")
        for qid, e in antwort["entities"].items():
            bild_von[qid] = zeichenkette(e, "P18")
        time.sleep(0.2)

    # 2. Angaben zu den Bildern aus Commons
    titel = sorted({f"File:{d}" for d in bild_von.values() if d})
    angaben = {}
    for i in range(0, len(titel), 50):
        antwort = commons(action="query", titles="|".join(titel[i:i + 50]), prop="imageinfo",
                          iiprop="url|extmetadata|mime", iiurlwidth=BREITE)
        normal = {n["to"]: n["from"] for n in antwort["query"].get("normalized", [])}
        for seite in antwort["query"]["pages"]:
            if "imageinfo" in seite:
                angaben[normal.get(seite["title"], seite["title"])] = seite["imageinfo"][0]
        time.sleep(0.2)

    # 3. Laden und eintragen
    korrektur = {z["commons"]: z["urheber"] for z in csv.DictReader(NACHWEISE.open(encoding="utf-8"))}
    heute = datetime.date.today().isoformat()
    mit, ohne, abgelehnt = 0, 0, []
    for pfad, s in stelen.items():
        kennung = s["id"]
        datei = bild_von.get(s["kennungen"]["wikidata"])
        info = angaben.get(f"File:{datei}") if datei else None
        meta = (info or {}).get("extmetadata", {})
        lizenz = klartext(meta.get("LicenseShortName", {}).get("value"))
        if info and not ERLAUBT.match(lizenz):
            abgelehnt.append(f"{s['name']['en']}: {lizenz or 'ohne Lizenzangabe'}")
            info = None
        for alt in BILDER.glob(f"{kennung}.*"):
            alt.unlink()
        if not info:
            s.pop("bild", None)
            ohne += 1
        else:
            daten, typ = laden(info.get("thumburl") or info["url"])
            if not typ.startswith("image/"):
                sys.exit(f"Unerwarteter Inhalt {typ} bei {s['name']['en']}")
            normalisieren(daten, BILDER / f"{kennung}.jpg")
            gemeinfrei = bool(re.match(r"^(Public domain|PD\b|CC0)", lizenz, re.IGNORECASE))
            s["bild"] = {
                "datei": "bild.jpg",
                "commons": datei,
                "seite": info["descriptionurl"],
                "urheber": korrektur.get(datei) or urheber(meta),
                "lizenz": lizenz,
                "lizenz_url": re.sub(r"^http://", "https://", meta.get("LicenseUrl", {}).get("value") or "") or None,
                "gemeinfrei": gemeinfrei,
                "abgerufen": heute,
            }
            mit += 1
            time.sleep(0.5)
        pfad.write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"{mit} Stelen mit Bild, {ohne} ohne.")
    for zeile in abgelehnt:
        print("  nicht aufgenommen wegen Lizenz:", zeile)


if __name__ == "__main__":
    main()
