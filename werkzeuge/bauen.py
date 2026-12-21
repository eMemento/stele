#!/usr/bin/env python3
"""Erzeugt die Website der Stelen aus dem Register daten/stelen/*.json nach docs/.

docs/<kennung>/index.html   die Stele, dauerhaft unter https://ememen.to/stele/<kennung>/
docs/<kennung>/stele.json   der Registereintrag dieser Stele, maschinenlesbar
docs/index.html             Übersicht nach Jahrhunderten
docs/a-z/index.html         Register von A bis Z
docs/stelen.json            alle Stelen in einer Datei
docs/sitemap.xml            alle Adressen für Suchmaschinen

Braucht kein Netz und nur die Python-Standardbibliothek.
Aufruf (aus dem Repository):  python3 werkzeuge/bauen.py
"""
import datetime
import html
import json
import pathlib
import shutil
import sys
import unicodedata
from collections import defaultdict

WURZEL = pathlib.Path(__file__).resolve().parent.parent
STELEN = WURZEL / "daten" / "stelen"
BILDER = WURZEL / "daten" / "bilder"
ZIEL = WURZEL / "docs"
BASIS = "https://ememen.to/stele/"
HAUPTSEITE = "https://ememen.to/"

MONATE = {
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}
CSP = "default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'"


def e(text):
    return html.escape(str(text), quote=True)


def zweisprachig(de, en, element="span"):
    """Text in beiden Sprachen; sichtbar ist jeweils eine (siehe stele.css)."""
    if de == en:
        return e(de)
    return f'<{element} class="de">{de}</{element}><{element} class="en" lang="en">{en}</{element}>'


# ---------------------------------------------------------------- Daten und Zeit

def teile(zeit):
    """'+1685-03-21T00:00:00Z' -> (1685, 3, 21)"""
    vorzeichen = -1 if zeit.startswith("-") else 1
    jahr, monat, tag = zeit[1:11].split("-")
    return vorzeichen * int(jahr), int(monat), int(tag)


def julianisch_zu_gregorianisch(jahr, monat, tag):
    a = (14 - monat) // 12
    y = jahr + 4800 - a
    m = monat + 12 * a - 3
    jdn = tag + (153 * m + 2) // 5 + 365 * y + y // 4 - 32083
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e_ = c - 1461 * d // 4
    m = (5 * e_ + 2) // 153
    return 100 * b + d - 4800 + m // 10, m + 3 - 12 * (m // 10), e_ - (153 * m + 2) // 5 + 1


def iso(ereignis):
    """ISO-8601-Datum im gregorianischen Kalender, so genau wie bekannt; sonst None."""
    if not ereignis or "zeit" not in ereignis:
        return None
    jahr, monat, tag = teile(ereignis["zeit"])
    genau = ereignis["genauigkeit"]
    if genau >= 11 and ereignis["kalender"] == "julianisch":
        jahr, monat, tag = julianisch_zu_gregorianisch(jahr, monat, tag)
    if genau >= 11:
        return f"{jahr:04d}-{monat:02d}-{tag:02d}"
    if genau == 10:
        return f"{jahr:04d}-{monat:02d}"
    if genau == 9:
        return f"{jahr:04d}"
    return None


def jahr_text(ereignis, sprache):
    if not ereignis or "zeit" not in ereignis:
        return "?"
    jahr = teile(ereignis["zeit"])[0]
    if ereignis["genauigkeit"] < 9:
        jahr = f"{jahr // 10 * 10}er" if sprache == "de" else f"{jahr // 10 * 10}s"
    if ereignis.get("um"):
        return ("um " if sprache == "de" else "c. ") + str(jahr)
    return str(jahr)


def jahre(stele, sprache):
    return f"{jahr_text(stele['geboren'], sprache)} – {jahr_text(stele['gestorben'], sprache)}"


def datum_text(ereignis, sprache):
    """Datum als Text samt Hinweis auf den julianischen Kalender (HTML)."""
    if not ereignis or ereignis.get("unbekannt") or "zeit" not in ereignis:
        return "unbekannt" if sprache == "de" else "unknown"
    jahr, monat, tag = teile(ereignis["zeit"])
    genau = ereignis["genauigkeit"]
    if genau >= 11:
        text = f"{tag}. {MONATE['de'][monat - 1]} {jahr}" if sprache == "de" else f"{tag} {MONATE['en'][monat - 1]} {jahr}"
    elif genau == 10:
        text = f"{MONATE[sprache][monat - 1]} {jahr}"
    else:
        text = jahr_text(ereignis, sprache)
        return f'<time datetime="{iso(ereignis)}">{e(text)}</time>' if iso(ereignis) else e(text)
    if ereignis.get("um"):
        text = ("um " if sprache == "de" else "c. ") + text
    ausgabe = f'<time datetime="{iso(ereignis)}">{e(text)}</time>'
    if ereignis["kalender"] == "julianisch":
        if genau >= 11:
            g = julianisch_zu_gregorianisch(jahr, monat, tag)
            gregor = f"{g[2]}. {MONATE['de'][g[1] - 1]} {g[0]}" if sprache == "de" else f"{g[2]} {MONATE['en'][g[1] - 1]} {g[0]}"
            titel = f"nach julianischem Kalender; gregorianisch {gregor}" if sprache == "de" else f"Julian calendar (Old Style); Gregorian {gregor}"
        else:
            titel = "nach julianischem Kalender" if sprache == "de" else "Julian calendar (Old Style)"
        kurz = "jul." if sprache == "de" else "O.S."
        ausgabe += f' <abbr title="{e(titel)}">{kurz}</abbr>'
    return ausgabe


def ereignis_text(ereignis, sprache):
    teile_ = [datum_text(ereignis, sprache)]
    ort = (ereignis or {}).get("ort")
    if ort:
        teile_.append(e(ort[sprache]))
    return ", ".join(teile_)


def jahrhundert(stele):
    jahr = teile(stele["geboren"]["zeit"])[0] if stele.get("geboren") and "zeit" in stele["geboren"] else stele["geburtsjahr_auswahl"]
    return (jahr - 1) // 100 + 1, jahr


def sortierschluessel(text):
    ohne = "".join(z for z in unicodedata.normalize("NFKD", text) if not unicodedata.combining(z))
    return ohne.casefold()


# ---------------------------------------------------------------- Seitenrahmen

def seite(titel, beschreibung, kanonisch, tiefe, inhalt, kopfzusatz=""):
    zurueck = "../" * tiefe
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="{CSP}">
  <title>{e(titel)}</title>
  <meta name="description" content="{e(beschreibung)}">
  <meta name="robots" content="noindex">
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" content="#FBFAF8" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#1C2430" media="(prefers-color-scheme: dark)">
  <link rel="canonical" href="{kanonisch}">
  <link rel="icon" href="{zurueck}assets/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="{zurueck}assets/stele.css">{kopfzusatz}
</head>
<body>
<span class="anker" id="de"></span><span class="anker" id="en"></span>
<nav class="sprachen" aria-label="Sprache · Language">
  <a href="#de" lang="de" hreflang="de" aria-label="Deutsch">DE</a>
  <a href="#en" lang="en" hreflang="en" aria-label="English">EN</a>
</nav>
<header class="kopf">
  <a href="{HAUPTSEITE}" aria-label="eMemento">
    <picture>
      <source srcset="{zurueck}assets/logo/eMemento-Logo-quer-negativ.svg" media="(prefers-color-scheme: dark)">
      <img class="logo-quer" src="{zurueck}assets/logo/eMemento-Logo-quer.svg" alt="" width="275" height="68">
    </picture>
  </a>
</header>
<main>
{inhalt}
</main>
<footer>
  <span class="de">© 2026 eMemento · <a href="{HAUPTSEITE}ueber/">Über eMemento</a> · <a href="{HAUPTSEITE}impressum/">Impressum</a> · <a href="{HAUPTSEITE}datenschutz/">Datenschutz</a></span><span class="en" lang="en">© 2026 eMemento · <a href="{HAUPTSEITE}en/about/">About</a> · <a href="{HAUPTSEITE}en/legal-notice/">Legal notice</a> · <a href="{HAUPTSEITE}en/privacy/">Privacy</a></span>
</footer>
</body>
</html>
"""


def reiter(aktiv, tiefe):
    zurueck = "../" * tiefe
    punkte = [("jahrhunderte", f"{zurueck}", "Nach Jahrhunderten", "By century"),
              ("a-z", f"{zurueck}a-z/", "Von A bis Z", "A to Z")]
    def liste(sprache, anhang):
        eintraege = []
        for schluessel, ziel, de, en in punkte:
            text = de if sprache == "de" else en
            ziel_ = ziel + anhang
            aktuell = ' aria-current="page"' if schluessel == aktiv else ""
            eintraege.append(f'<li><a href="{ziel_}"{aktuell}>{text}</a></li>')
        return f'<ul class="reiter">{"".join(eintraege)}</ul>'
    return (f'<nav class="navigation" aria-label="Stelen">'
            f'<div class="de">{liste("de", "")}</div><div class="en" lang="en">{liste("en", "#en")}</div></nav>')


def einleitung(tiefe, aktiv, anzahl):
    return f"""<div class="einleitung">
  <h1>{zweisprachig("Stelen", "Stelae")}</h1>
  <div class="de">
    <p>Eine Stele ist ein kurzer digitaler Gedenkstein: Name, Lebensdaten, Orte und eine Zeile. Jede Stele hat eine dauerhafte Adresse, die sich nie ändert.</p>
    <p>Die {anzahl} Stelen hier sind Beispiele: bekannte Persönlichkeiten der letzten 1000 Jahre, mit Angaben aus Wikidata und Bildern aus Wikimedia Commons.</p>
  </div>
  <div class="en" lang="en">
    <p>A stele is a short digital memorial stone: a name, dates, places and a single line. Every stele has a permanent address that never changes.</p>
    <p>The {anzahl} stelae here are examples: well-known people from the last 1,000 years, with details from Wikidata and images from Wikimedia Commons.</p>
  </div>
  {reiter(aktiv, tiefe)}
</div>"""


# ---------------------------------------------------------------- Seiten

def stele_seite(s):
    kennung = s["id"]
    adresse = f"{BASIS}{kennung}/"
    name_de, name_en = s["name"]["de"], s["name"]["en"]
    if s.get("status") == "zurueckgezogen":
        inhalt = f"""<article class="stele">
  <img class="stele-zeichen" src="../assets/logo/eMemento-Signet.svg" alt="" width="252" height="252">
  <h1>{zweisprachig("Stele zurückgezogen", "Stele withdrawn")}</h1>
  <p class="stele-zeile">{zweisprachig("Diese Stele wurde zurückgezogen. Ihre Adresse bleibt reserviert und wird nie neu vergeben.", "This stele has been withdrawn. Its address remains reserved and will never be reissued.")}</p>
  <p class="stele-adresse">ememen.to/stele/{kennung}</p>
</article>
<div class="seitenende">{reiter(None, 1)}</div>"""
        return seite("Stele zurückgezogen – eMemento", "Diese Stele wurde zurückgezogen.", adresse, 1, inhalt)

    kennungen = s["kennungen"]
    bild = s.get("bild")

    def bildnachweis(sprache):
        de = sprache == "de"
        urheber = e(bild["urheber"]) if bild.get("urheber") else ("Urheber unbekannt" if de else "Author unknown")
        if bild["lizenz"].lower().startswith(("public domain", "pd")):
            lizenz = "gemeinfrei" if de else "public domain"
        elif bild.get("lizenz_url"):
            lizenz = f'<a href="{e(bild["lizenz_url"])}">{e(bild["lizenz"])}</a>'
        else:
            lizenz = e(bild["lizenz"])
        quelle = "Bild aus" if de else "Image from"
        return f'{quelle} <a href="{e(bild["seite"])}">Wikimedia Commons</a>: {urheber}, {lizenz}'

    normdaten = [f'<a href="https://www.wikidata.org/wiki/{e(kennungen["wikidata"])}">Wikidata {e(kennungen["wikidata"])}</a>']
    if kennungen.get("gnd"):
        normdaten.append(f'<a href="https://d-nb.info/gnd/{e(kennungen["gnd"])}">GND {e(kennungen["gnd"])}</a>')
    if kennungen.get("viaf"):
        normdaten.append(f'<a href="https://viaf.org/viaf/{e(kennungen["viaf"])}">VIAF {e(kennungen["viaf"])}</a>')
    quelle = s["quelle"]
    abgerufen = datetime.date.fromisoformat(quelle["abgerufen"])
    revision = f'https://www.wikidata.org/w/index.php?oldid={quelle["revision"]}'
    angelegt = datetime.date.fromisoformat(s["angelegt"])

    def nachweis(sprache):
        de = sprache == "de"
        name = name_de if de else name_en
        jahre_ = jahre(s, sprache)
        zeilen = [
            *([("Art" if de else "Type", "Beispiel einer Stele" if de else "Example stele")] if s.get("art") == "beispiel" else []),
            ("Dauerhafte Adresse" if de else "Permanent address", f'<a href="{adresse}">{adresse}</a>'),
            ("Kennung" if de else "Identifier", f"{kennung}"),
            ("Normdaten" if de else "Authority records", " · ".join(normdaten)),
            ("Zitieren" if de else "Cite as", f"{e(name)} ({jahre_}). eMemento, Stele {kennung}. {adresse}"),
            ("Quelle" if de else "Source",
             (f'Angaben aus Wikidata (CC0), <a href="{revision}">Stand {abgerufen.day}. {MONATE["de"][abgerufen.month - 1]} {abgerufen.year}</a>' if de
              else f'Details from Wikidata (CC0), <a href="{revision}">as of {abgerufen.day} {MONATE["en"][abgerufen.month - 1]} {abgerufen.year}</a>')),
            *([("Bild" if de else "Image", bildnachweis(sprache))] if bild else []),
            ("Daten" if de else "Data", '<a href="stele.json">stele.json</a>'),
            ("Angelegt" if de else "Created",
             f"{angelegt.day}. {MONATE['de'][angelegt.month - 1]} {angelegt.year}" if de else f"{angelegt.day} {MONATE['en'][angelegt.month - 1]} {angelegt.year}"),
        ]
        reihen = "\n      ".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in zeilen)
        return f"""<details class="nachweis">
    <summary>{"Nachweis" if de else "Record"}</summary>
    <dl>
      {reihen}
    </dl>
  </details>"""

    def daten(sprache):
        de = sprache == "de"
        reihen = []
        if s.get("geboren"):
            reihen.append(("Geboren" if de else "Born", ereignis_text(s["geboren"], sprache)))
        if s.get("gestorben"):
            reihen.append(("Gestorben" if de else "Died", ereignis_text(s["gestorben"], sprache)))
        if s.get("gedenkort"):
            reihen.append(("Ort des Gedenkens" if de else "Place of remembrance", e(s["gedenkort"][sprache])))
        return "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in reihen)

    jahre_de, jahre_en = jahre(s, "de"), jahre(s, "en")
    if bild:
        kopfbild = (f'<div class="stele-bild"><img class="de" src="{bild["datei"]}" alt="Darstellung von {e(name_de)}" width="330" height="440">'
                    f'<img class="en" lang="en" src="{bild["datei"]}" alt="Depiction of {e(name_en)}" width="330" height="440"></div>')
    else:
        kopfbild = '<img class="stele-zeichen" src="../assets/logo/eMemento-Signet.svg" alt="" width="252" height="252">'
    inhalt = f"""<article class="stele" aria-labelledby="name">
  {kopfbild}
  <h1 id="name">{zweisprachig(e(name_de), e(name_en))}</h1>
  <p class="stele-jahre">{zweisprachig(jahre_de, jahre_en)}</p>
  <p class="stele-zeile">{zweisprachig(e(s["zeile"]["de"]), e(s["zeile"]["en"]))}</p>
  <div class="de"><dl class="stele-daten">{daten("de")}</dl></div><div class="en" lang="en"><dl class="stele-daten">{daten("en")}</dl></div>
</article>
<div class="de">
  {nachweis("de")}
</div>
<div class="en" lang="en">
  {nachweis("en")}
</div>
<div class="seitenende">{reiter(None, 1)}</div>"""

    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "@id": adresse + "#person",
        "name": name_en,
        "alternateName": [name_de] if name_de != name_en else None,
        "description": s["zeile"]["en"],
        "birthDate": iso(s.get("geboren")),
        "deathDate": iso(s.get("gestorben")),
        "birthPlace": {"@type": "Place", "name": s["geboren"]["ort"]["en"]} if (s.get("geboren") or {}).get("ort") else None,
        "deathPlace": {"@type": "Place", "name": s["gestorben"]["ort"]["en"]} if (s.get("gestorben") or {}).get("ort") else None,
        "url": adresse,
        "image": adresse + bild["datei"] if bild else None,
        "identifier": kennung,
        "sameAs": [f"https://www.wikidata.org/wiki/{kennungen['wikidata']}"]
                  + ([f"https://d-nb.info/gnd/{kennungen['gnd']}"] if kennungen.get("gnd") else [])
                  + ([f"https://viaf.org/viaf/{kennungen['viaf']}"] if kennungen.get("viaf") else []),
    }
    person = {k: v for k, v in person.items() if v is not None}
    ld = json.dumps(person, ensure_ascii=False, indent=2).replace("</", "<\\/")
    zusatz = f'\n  <link rel="alternate" type="application/json" href="stele.json">\n  <script type="application/ld+json">\n{ld}\n  </script>'
    titel = f"{name_de} ({jahre_de}) – Stele – eMemento"
    beschreibung = f"{name_de} ({jahre_de}), {s['zeile']['de']}. Stele auf eMemento."
    return seite(titel, beschreibung, adresse, 1, inhalt, zusatz)


def uebersicht(stelen):
    gruppen = defaultdict(list)
    for s in stelen:
        jh, jahr = jahrhundert(s)
        gruppen[jh].append((jahr, s))

    def raster(sprache):
        anhang = "#en" if sprache == "en" else ""
        teile_ = []
        for jh in sorted(gruppen):
            titel = f"{jh}. Jahrhundert" if sprache == "de" else f"{jh}th century"
            kacheln = "\n".join(
                f'    <li><a href="{s["id"]}/{anhang}"><span class="feld-name">{e(s["name"][sprache])}</span>'
                f'<span class="feld-jahre">{jahre(s, sprache)}</span></a></li>'
                for _, s in sorted(gruppen[jh], key=lambda x: x[0]))
            teile_.append(f'  <h2 class="abschnitt">{titel}</h2>\n  <ul class="feld">\n{kacheln}\n  </ul>')
        return "\n".join(teile_)

    inhalt = f"""{einleitung(0, "jahrhunderte", len(stelen))}
<div class="de">
{raster("de")}
</div>
<div class="en" lang="en">
{raster("en")}
</div>"""
    return seite("Stelen – eMemento", "Stelen auf eMemento: kurze digitale Gedenksteine mit dauerhafter Adresse.", BASIS, 0, inhalt)


def register(stelen):
    def liste(sprache):
        anhang = "#en" if sprache == "en" else ""
        buchstaben = defaultdict(list)
        for s in stelen:
            schluessel = sortierschluessel(s["sortiert"][sprache])
            buchstaben[schluessel[0].upper()].append((schluessel, s))
        abschnitte = []
        for b in sorted(buchstaben):
            eintraege = "\n".join(
                f'      <li><a href="../{s["id"]}/{anhang}">{e(s["sortiert"][sprache])}</a><span>{jahre(s, sprache)}</span></li>'
                for _, s in sorted(buchstaben[b], key=lambda x: x[0]))
            abschnitte.append(f'    <section>\n      <h2>{b}</h2>\n      <ul>\n{eintraege}\n      </ul>\n    </section>')
        return '<div class="register">\n' + "\n".join(abschnitte) + "\n  </div>"

    inhalt = f"""{einleitung(1, "a-z", len(stelen))}
<div class="de">
  {liste("de")}
</div>
<div class="en" lang="en">
  {liste("en")}
</div>"""
    return seite("Stelen von A bis Z – eMemento", "Alle Stelen auf eMemento von A bis Z.", BASIS + "a-z/", 1, inhalt)


def gueltig(kennung):
    """10 Zeichen aus dem Crockford-Base32-Alphabet in Kleinbuchstaben, mindestens eine Ziffer."""
    return (len(kennung) == 10 and all(z in "0123456789abcdefghjkmnpqrstvwxyz" for z in kennung)
            and any(z.isdigit() for z in kennung))


def main():
    stelen = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(STELEN.glob("*.json"))]
    kennungen = [s["id"] for s in stelen]
    if len(set(kennungen)) != len(kennungen):
        sys.exit("Doppelte Kennung im Register.")
    falsch = [k for k in kennungen if not gueltig(k)]
    if falsch:
        sys.exit("Kennung entspricht nicht dem Schema: " + ", ".join(falsch))
    vergeben = set((WURZEL / "daten" / "kennungen.txt").read_text().split())
    if not set(kennungen) <= vergeben:
        sys.exit("Kennung im Register, die nicht in daten/kennungen.txt steht.")

    ZIEL.mkdir(exist_ok=True)
    for s in stelen:
        ordner = ZIEL / s["id"]
        ordner.mkdir(exist_ok=True)
        for alt in ordner.glob("bild.*"):
            alt.unlink()
        if s.get("bild") and s.get("status", "aktiv") == "aktiv":
            shutil.copyfile(BILDER / f"{s['id']}.jpg", ordner / s["bild"]["datei"])
        (ordner / "index.html").write_text(stele_seite(s), encoding="utf-8")
        eintrag = {"adresse": f"{BASIS}{s['id']}/", **s}
        (ordner / "stele.json").write_text(json.dumps(eintrag, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    aktiv = [s for s in stelen if s.get("status", "aktiv") == "aktiv"]
    (ZIEL / "index.html").write_text(uebersicht(aktiv), encoding="utf-8")
    (ZIEL / "a-z").mkdir(exist_ok=True)
    (ZIEL / "a-z" / "index.html").write_text(register(aktiv), encoding="utf-8")

    gesamt = {
        "beschreibung": "Register der Stelen von eMemento. Jede Kennung ist dauerhaft und wird nie neu vergeben.",
        "lizenz": "CC0-1.0",
        "erzeugt": datetime.date.today().isoformat(),
        "stelen": [{"id": s["id"], "adresse": f"{BASIS}{s['id']}/", "status": s.get("status", "aktiv"),
                    "name": s["name"], "jahre": jahre(s, "de"), "kennungen": s["kennungen"]} for s in stelen],
    }
    (ZIEL / "stelen.json").write_text(json.dumps(gesamt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    adressen = [BASIS, BASIS + "a-z/"] + [f"{BASIS}{s['id']}/" for s in stelen]
    (ZIEL / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{a}</loc></url>\n" for a in adressen) + "</urlset>\n", encoding="utf-8")

    unbekannt = [p.name for p in ZIEL.iterdir() if p.is_dir() and p.name not in set(kennungen) | {"assets", "a-z"}]
    if unbekannt:
        print("Achtung, Ordner ohne Registereintrag:", ", ".join(unbekannt), file=sys.stderr)
    print(f"{len(stelen)} Stelen gebaut, davon {len(aktiv)} aktiv.")


if __name__ == "__main__":
    main()
