# stele

Code und Vorlagen für die Stele von [eMemento](https://ememen.to/): einen kurzen digitalen Gedenkstein für jedermann.
Eine Stele zeigt Name, Lebensdaten, Orte und eine Zeile, und sie hat eine Adresse, die sich nie ändert.
Die ausführlichen Gedenkseiten entstehen im Repository [vita](https://github.com/eMemento/vita).

Das Layout ist mit 100 Beispiel-Stelen bekannter Persönlichkeiten der letzten 1000 Jahre aufgebaut
(siehe [Beispiele](#beispiele)).

## Aufbau

```
daten/
  stelen/<kennung>.json   das Register: ein Eintrag je Stele, die Quelle aller Seiten
  kennungen.txt           jede je vergebene Kennung; wird nur ergänzt, nie gekürzt
  auswahl.csv             die Beispiel-Personen mit Zeile, Sortierung und abweichenden Namen
  orte.csv                ersetzt zu genaue Wikidata-Orte (Haus, Klinik, Stadtteil) durch die Ortschaft
  bilder/<kennung>.jpg    Bild der Person aus Wikimedia Commons, sofern vorhanden
  bildnachweise.csv       korrigiert Urheberangaben, wo Commons keine brauchbaren liefert
werkzeuge/
  wikidata_abruf.py       holt Namen, Lebensdaten, Orte und Normdaten aus Wikidata ins Register
  bilder_abruf.py         holt die Bilder samt Urheber und Lizenz aus Wikimedia Commons
  bauen.py                erzeugt docs/ aus dem Register
docs/                     die erzeugte Website (nicht von Hand bearbeiten)
  <kennung>/index.html    die Stele
  <kennung>/stele.json    ihr Registereintrag, maschinenlesbar
  <kennung>/bild.jpg      das Bild der Person, sofern vorhanden
  index.html              Übersicht nach Jahrhunderten
  a-z/index.html          Register von A bis Z
  stelen.json             alle Stelen in einer Datei
  sitemap.xml             alle Adressen
  assets/                 Stylesheet, Schriften, Logo
```

Die Werkzeuge brauchen Python 3 ohne weitere Pakete, `bilder_abruf.py` zusätzlich ImageMagick 7:

```bash
python3 werkzeuge/wikidata_abruf.py   # Register aus Wikidata auffrischen (braucht Netz, etwa 3 Minuten)
python3 werkzeuge/bilder_abruf.py     # Bilder aus Wikimedia Commons holen (braucht Netz, etwa 2 Minuten)
python3 werkzeuge/bauen.py            # docs/ neu erzeugen (ohne Netz)
python3 -m http.server --directory docs   # dann http://localhost:8000/ öffnen
```

## Dauerhafte Auffindbarkeit

- **Adresse:** Jede Stele liegt unter `https://ememen.to/stele/<kennung>/`. Die Adresse steht im Nachweis
  der Stele (zugeklappt, mit Zitiervorschlag), in `stele.json`, in `stelen.json` und in der Sitemap.
- **Kennung:** 10 Zeichen aus Kleinbuchstaben und Ziffern im Crockford-Base32-Alphabet (ohne `i l o u`), mindestens
  eine Ziffer, zufällig vergeben (Python-Modul `secrets`). Das ergibt gut 10¹⁵ mögliche Kennungen; sie sind nicht
  fortlaufend und nicht erratbar. `bauen.py` bricht ab, wenn eine Kennung nicht diesem Schema entspricht.
  Die Gedenkseiten in `vita` verwenden dasselbe Schema.
- **Nie ändern, nie neu vergeben:** Eine Kennung bleibt für immer bei ihrer Stele. `daten/kennungen.txt` sammelt
  jede je vergebene Kennung; `wikidata_abruf.py` prüft neue Kennungen dagegen und erkennt bestehende Stelen an ihrer
  Wikidata-Kennung, damit ein erneuter Abruf keine neuen Adressen erzeugt.
- **Nicht löschen, sondern zurückziehen:** Soll eine Stele verschwinden, bekommt ihr Eintrag `"status": "zurueckgezogen"`.
  Unter ihrer Adresse steht dann ein Hinweis, dass sie zurückgezogen ist; die Kennung bleibt reserviert.
- **Normdaten:** Jede Beispiel-Stele verweist auf Wikidata und, soweit vorhanden, auf GND und VIAF. Diese Verweise
  stehen auch als strukturierte Daten (schema.org, JSON-LD) in der Seite.
- **Sprache ohne eigene Adresse:** Deutsch ist voreingestellt; `#en` am Ende der Adresse zeigt Englisch. So hat jede
  Stele genau eine Adresse, unabhängig von der Sprache. Die Umschaltung kommt ohne JavaScript aus.
- **Relative Pfade:** Die Seiten funktionieren lokal und unter `/stele/` ohne Anpassung.

## Beispiele

Die 100 Beispiel-Stelen zeigen bekannte Persönlichkeiten aus dem 11. bis 20. Jahrhundert, möglichst ausgewogen
nach Jahrhunderten, Weltregionen, Fachgebieten und Geschlecht.

- Alle sind seit mindestens 30 Jahren verstorben.
- Nicht aufgenommen sind Gewaltherrscher und Kriegsherren, Religionsstifter und Opfer des Holocaust.
- Namen, Lebensdaten, Orte und Normdaten stammen aus [Wikidata](https://www.wikidata.org/) (CC0). Daten nach dem
  julianischen Kalender bleiben so stehen und sind als solche gekennzeichnet; die strukturierten Daten enthalten das
  umgerechnete gregorianische Datum.
- Die Zeile unter dem Namen („Komponist“, „Political theorist“) ist von eMemento formuliert, nicht aus Wikidata.
- Grabstätten sind bewusst nicht aufgenommen, weil die Angaben in Wikidata dafür zu unzuverlässig sind. Das Layout
  kann einen „Ort des Gedenkens“ zeigen (Feld `gedenkort`).
- **Bilder:** Wo Wikidata ein Bild der Person nennt (Eigenschaft P18), zeigt die Stele es anstelle des Siegels;
  sonst bleibt das Siegel. Aufgenommen werden nur Bilder, die gemeinfrei sind oder unter CC0, CC BY oder CC BY-SA
  stehen. Urheber, Lizenz und ein Link auf die Commons-Seite stehen im Nachweis jeder Stele und in ihrer
  `stele.json`. Die Bilder werden als Kopie mitgeliefert (330 Pixel breit, sRGB, ohne Metadaten), weil die Seiten
  nichts von fremden Servern laden. Derzeit haben 99 von 100 Stelen ein Bild; bei Sejong dem Großen verweist
  Wikidata nur auf einen Geldschein.
- Keine Zitate.

## Keine persönlichen Inhalte

Hier liegen nur Code, Vorlagen und Gestaltung der Stele. **Nicht hierher gehören** Namen, Lebensdaten,
Lebensgeschichten, Fotos oder Kondolenzen von Verstorbenen und Angehörigen, auch nicht als Beispiel oder Testdaten.

Das Repository ist öffentlich und steht unter CC0. Was einmal hier liegt, bleibt in der Git-Historie und in Forks
und lässt sich nicht zuverlässig wieder löschen. Die Inhalte der Stelen brauchen deshalb eine geschützte
Datenhaltung außerhalb dieses Repositorys.

**Einzige Ausnahme** sind die Beispiele oben: bekannte historische Persönlichkeiten mit Angaben, die in Wikidata
bereits gemeinfrei veröffentlicht sind. Weitere Beispiele nur nach denselben Regeln, sonst erfundene Platzhalter
wie „Maria Muster, 1942 – 2024“.

## Offen

- GitHub Pages ist noch aus. Eingeschaltet erscheinen die Seiten unter `https://ememen.to/stele/`.
- Alle Seiten tragen `noindex`, solange es nur Beispiele gibt.
- Groß geschriebene Adressen (für kompakte QR-Codes) funktionieren auf GitHub Pages nicht von selbst, weil Pfade
  dort Groß- und Kleinschreibung unterscheiden.
- Ob der Name „Stele“ als Marke oder von anderen Gedenkdiensten genutzt wird, ist nicht geprüft.

## Lizenz

Code, Vorlagen und Register stehen unter [CC0 1.0 Universell](LICENSE), soweit bei einzelnen Dateien nichts anderes
angegeben ist. Die Angaben aus Wikidata stehen ebenfalls unter CC0.

Ausgenommen sind:

- Name und Logo von eMemento (`docs/assets/logo/`, `docs/assets/favicon.svg`).
- Die Bilder der Personen (`daten/bilder/`, `docs/<kennung>/bild.jpg`). Sie stehen unter der Lizenz, die im Feld
  `bild` des jeweiligen Registereintrags und im Nachweis der Stele angegeben ist; gemeinfreie Bilder sind frei
  verwendbar, Bilder unter CC BY oder CC BY-SA nur mit Nennung von Urheber und Lizenz.
- Die Schriften Jost und Cormorant Garamond (`docs/assets/fonts/`) unter der SIL Open Font License 1.1; die
  Lizenztexte liegen daneben.
