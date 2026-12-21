#!/usr/bin/env python3
"""Holt die Angaben zu den Personen aus daten/auswahl.csv von Wikidata.

Namen, Lebensdaten und Orte kommen aus Wikidata; die Zeile unter dem Namen, die
Sortierung und einzelne abweichende Namen stehen in daten/auswahl.csv. Orte, die
Wikidata genauer als auf Ortschaftsebene angibt (Haus, Klinik, Stadtteil), ersetzt
daten/orte.csv durch die Ortschaft; die Wikidata-Kennung des genauen Orts bleibt erhalten. Schreibt je Stele eine Datei daten/stelen/<kennung>.json. Eine Stele, die es schon
gibt (erkennbar an der Wikidata-Kennung), behält ihre Kennung; nur ihre Angaben
werden aufgefrischt. Neue Stelen bekommen eine neue Kennung, die zusätzlich in
daten/kennungen.txt eingetragen wird. Diese Liste wird nur ergänzt, nie gekürzt:
Eine einmal vergebene Kennung wird nie wieder vergeben.

Aufruf (aus dem Repository):  python3 werkzeuge/wikidata_abruf.py
Nur Python-Standardbibliothek; braucht Netz zu www.wikidata.org.
"""
import csv
import datetime
import json
import pathlib
import secrets
import sys
import time
import urllib.parse
import urllib.request

WURZEL = pathlib.Path(__file__).resolve().parent.parent
AUSWAHL = WURZEL / "daten" / "auswahl.csv"
ORTE = WURZEL / "daten" / "orte.csv"
STELEN = WURZEL / "daten" / "stelen"
KENNUNGEN = WURZEL / "daten" / "kennungen.txt"

API = "https://www.wikidata.org/w/api.php"
KOPF = {"User-Agent": "eMemento-stele/0.1 (https://github.com/eMemento/stele)"}

# Crockford-Base32 in Kleinbuchstaben, ohne i, l, o, u
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
LAENGE = 10  # Zeichen je Kennung
GREGORIANISCH = "http://www.wikidata.org/entity/Q1985727"
JULIANISCH = "http://www.wikidata.org/entity/Q1985786"
CIRCA = "Q5727902"  # Qualifikator P1480 „Umstände der Quellenlage“: circa


def abfrage(**werte):
    werte.update(format="json", formatversion="2")
    url = API + "?" + urllib.parse.urlencode(werte)
    for versuch in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=30) as antwort:
                return json.load(antwort)
        except Exception as fehler:  # Netzfehler, 429, 5xx: kurz warten und erneut
            if versuch == 4:
                raise
            print(f"  erneuter Versuch nach Fehler: {fehler}", file=sys.stderr)
            time.sleep(2 * (versuch + 1))


def beste_aussage(aussagen):
    """Bevorzugte Aussage, sonst die erste normale; verworfene nie."""
    gueltig = [a for a in aussagen if a.get("rank") != "deprecated"]
    bevorzugt = [a for a in gueltig if a.get("rank") == "preferred"]
    return (bevorzugt or gueltig or [None])[0]


def zeitangabe(entitaet, eigenschaft):
    aussage = beste_aussage(entitaet.get("claims", {}).get(eigenschaft, []))
    if aussage is None:
        return None
    snak = aussage["mainsnak"]
    if snak.get("snaktype") != "value":
        return {"unbekannt": True}
    wert = snak["datavalue"]["value"]
    umstaende = [q["datavalue"]["value"]["id"] for q in aussage.get("qualifiers", {}).get("P1480", [])
                 if q.get("snaktype") == "value"]
    kalender = {GREGORIANISCH: "gregorianisch", JULIANISCH: "julianisch"}.get(wert["calendarmodel"], wert["calendarmodel"])
    return {"zeit": wert["time"], "genauigkeit": wert["precision"], "kalender": kalender, "um": CIRCA in umstaende}


def objekt(entitaet, eigenschaft):
    aussage = beste_aussage(entitaet.get("claims", {}).get(eigenschaft, []))
    if aussage is None or aussage["mainsnak"].get("snaktype") != "value":
        return None
    return aussage["mainsnak"]["datavalue"]["value"]["id"]


def zeichenkette(entitaet, eigenschaft):
    aussage = beste_aussage(entitaet.get("claims", {}).get(eigenschaft, []))
    if aussage is None or aussage["mainsnak"].get("snaktype") != "value":
        return None
    return aussage["mainsnak"]["datavalue"]["value"]


def bezeichnung(entitaet, sprache):
    """Name in der Sprache; sonst der sprachübergreifende Name (mul), sonst die andere Sprache."""
    namen = entitaet.get("labels", {})
    for code in (sprache, "mul", "en" if sprache == "de" else "de"):
        if code in namen:
            return namen[code]["value"]
    return None


def neue_kennung(vergeben):
    while True:
        kennung = "".join(secrets.choice(ALPHABET) for _ in range(LAENGE))
        if any(z.isdigit() for z in kennung) and kennung not in vergeben:
            return kennung


def main():
    STELEN.mkdir(parents=True, exist_ok=True)
    vergeben = set(KENNUNGEN.read_text().split()) if KENNUNGEN.exists() else set()
    bestand = {}
    for datei in STELEN.glob("*.json"):
        eintrag = json.loads(datei.read_text())
        bestand[eintrag["kennungen"]["wikidata"]] = eintrag
        vergeben.add(eintrag["id"])

    auswahl = list(csv.DictReader(AUSWAHL.open(encoding="utf-8")))
    heute = datetime.date.today().isoformat()
    personen = []
    for zeile_csv in auswahl:
        titel = zeile_csv["wikipedia_en"]
        antwort = abfrage(action="wbgetentities", sites="enwiki", titles=titel, redirects="yes",
                          props="info|claims|labels", languages="de|en|mul")
        entitaeten = [e for e in antwort.get("entities", {}).values() if "missing" not in e]
        if len(entitaeten) != 1:
            sys.exit(f"Nicht eindeutig gefunden: {titel}")
        entitaet = entitaeten[0]
        if "Q5" not in [a["mainsnak"]["datavalue"]["value"]["id"] for a in entitaet["claims"].get("P31", [])
                        if a["mainsnak"].get("snaktype") == "value"]:
            sys.exit(f"Kein Mensch laut Wikidata: {titel} ({entitaet['id']})")
        personen.append((zeile_csv, entitaet))
        time.sleep(0.2)

    # Bezeichnungen der Orte in einem Rutsch holen
    orte = {objekt(e, p) for _, e in personen for p in ("P19", "P20")} - {None}
    bezeichnungen = {}
    orte = sorted(orte)
    for i in range(0, len(orte), 50):
        antwort = abfrage(action="wbgetentities", ids="|".join(orte[i:i + 50]), props="labels", languages="de|en|mul")
        for qid, e in antwort["entities"].items():
            bezeichnungen[qid] = {"de": bezeichnung(e, "de"), "en": bezeichnung(e, "en"), "wikidata": qid}
        time.sleep(0.2)
    for ersatz in csv.DictReader(ORTE.open(encoding="utf-8")):
        if ersatz["wikidata"] in bezeichnungen:
            bezeichnungen[ersatz["wikidata"]].update(de=ersatz["de"], en=ersatz["en"], ortschaft=True)

    neu = 0
    for zeile_csv, e in personen:
        qid = e["id"]
        alt = bestand.get(qid)
        if alt:
            kennung, angelegt, status = alt["id"], alt["angelegt"], alt.get("status", "aktiv")
        else:
            kennung, angelegt, status = neue_kennung(vergeben), heute, "aktiv"
            vergeben.add(kennung)
            neu += 1

        def lebensereignis(zeit_eigenschaft, ort_eigenschaft):
            zeit = zeitangabe(e, zeit_eigenschaft)
            ort = objekt(e, ort_eigenschaft)
            if zeit is None and ort is None:
                return None
            return {**(zeit or {}), "ort": bezeichnungen.get(ort)}

        eintrag = {
            "id": kennung,
            "status": status,
            "angelegt": angelegt,
            "art": "beispiel",
            "name": {"de": zeile_csv["name_de"] or bezeichnung(e, "de"), "en": zeile_csv["name_en"] or bezeichnung(e, "en")},
            "sortiert": {"de": zeile_csv["sortiert_de"], "en": zeile_csv["sortiert_en"]},
            "geburtsjahr_auswahl": int(zeile_csv["geburtsjahr"]),
            "zeile": {"de": zeile_csv["zeile_de"], "en": zeile_csv["zeile_en"]},
            "geboren": lebensereignis("P569", "P19"),
            "gestorben": lebensereignis("P570", "P20"),
            "kennungen": {"wikidata": qid, "gnd": zeichenkette(e, "P227"), "viaf": zeichenkette(e, "P214")},
            "quelle": {"name": "Wikidata", "lizenz": "CC0-1.0", "revision": e.get("lastrevid"), "abgerufen": heute},
        }
        for feld in ("bild", "gedenkort"):  # gepflegt von bilder_abruf.py bzw. von Hand
            if alt and feld in alt:
                eintrag[feld] = alt[feld]
        (STELEN / f"{kennung}.json").write_text(json.dumps(eintrag, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    KENNUNGEN.write_text("".join(f"{k}\n" for k in sorted(vergeben)))
    print(f"{len(personen)} Stelen geschrieben, davon {neu} neu; {len(vergeben)} Kennungen vergeben.")


if __name__ == "__main__":
    main()
