# Fachliche Spezifikation (SPEC) – Kochmaschine

**Status:** Entwurf v0.1 | **Geltungsbereich:** `core/`, `desktop/`, `mobile/`, `plugins/`, `templates/`

---

## 1. Zielsetzung & Abgrenzung

**Kochmaschine** schließt die funktionalen Lücken der offiziellen Cooklang-App und verbindet den täglichen Küchen-Workflow mit professionellem Buchsatz und einer strukturierten Warenkunde.

| Komponente | Rolle | Zielgruppe / Einsatzort |
| :--- | :--- | :--- |
| **Kochmaschine Desktop** | Küchen-Werkstatt (Verwaltung, Planung, Editor, Alltagsdruck) | PC / Laptop (Windows/Linux) |
| **Kochmaschine Mobile** | Offline-Kochbegleiter (Kochen, Timer, Fotos, Teilen, Planen) | Android-Tablet & Smartphone |
| **SchreibmaschinePY-Plugin** | Kochbuch-Brücke (`::: rezept`-Live-Einbindung, Buchsatz) | Autoren-PC (SchreibmaschinePY) |
| **TaxoLang-Warenkunde** | Wissensschicht (Botanik, Sensorik, Nährwerte, Etiketten-Daten) | Beide Desktop-Apps (API v2.1) |

---

## 2. Dateiformate & Konventionen (Single Source of Truth)

Alle Dateien liegen im vom Nutzer gewählten Ordner `Rezepte/` (über DriveSync lokal auf PC und Android gespiegelt):

* **Rezepte (`*.cook`):**
  * YAML-Frontmatter mit `title`, `author`, `servings` (Zahl), optional `yield`, `prep time`, `cook time`, `course`, flachen Nährwerten pro Portion (`calories`, `protein`, `carbohydrate`, `fat`) und einzeiligen Komma-`tags`.
  * Sektionen über `== Abschnitt ==`, Hinweise über `>`, Kommentare über `--` / `[- ... -]`.
* **Bilder (`Rezeptname.jpg` / `Rezeptname.1.jpg`):**
  * Liegen im selben Ordner wie die `.cook`-Datei mit exakt identischem Basisnamen (`.jpg`, `.jpeg`, `.png`, `.webp`).
* **Menü & Wochenplan (`*.menu`):**
  * Tages-Sektionen (z. B. `== Montag (2026-12-07) ==`) mit Rezept-Referenzen inklusive Ziel-Portionen (`@./Hauptgerichte/Linsen.cook{4%servings}`).
* **Einkaufsliste („Wagenkunde“):**
  * Kompatibel zu `.shopping-list`, `.shopping-checked` und `config/aisle.conf` (Zuordnung von Zutaten zu Supermarkt-Abteilungen/Gängen).
* **Vorratskammer (`pantry.toml`):**
  * TOML-Struktur mit Lagerorten (`[fridge]`, `[freezer]`, `[pantry]`, `[spices]`) und optionalen Attributen pro Eintrag (`bought`, `expire`, `quantity`, `low`).

---

## 3. Funktionsumfang: Kochmaschine Desktop (`desktop/`)

### 3.1 Navigation & Dateiverwaltung
* Live-Ordnerbaum des `Rezepte/`-Verzeichnisses in der linken Seitenleiste.
* Unterordner direkt anlegen, umbenennen und Rezepte verschieben.
* Suche über Titel, Zutaten (`@`), `course` und `tags` (inkl. Befehlspalette `Strg+P` und ordnerweitem Suchen & Ersetzen).

### 3.2 Rezept-Editor & Live-Vorschau
* Syntax-Highlighting für Cooklang (`@Zutaten`, `#Geschirr`, `~Timer`, `== Sektionen ==`, `>`-Hinweise, YAML-Kopf).
* Live-Vorschau mit Portionsskalierung, kompakter **Nährwert-Leiste** pro Portion und Anzeige der zugehörigen Rezeptbilder.
* Komfortabler Foto-Import: Bild auswählen → automatische Skalierung und Ablage als `Rezeptname.jpg` (bzw. `.1.jpg`) neben der `.cook`-Datei.
* Optionaler Button **„Nährwerte berechnen“** (über das Warenkunde-Plugin aus `nutrition_per_100g` und `servings`).

### 3.3 Wochenplaner (`.menu`), Einkaufsliste („Wagenkunde“) & Pantry
* **Wochenplaner:** Visuelles Wochenraster (Mo–So) zum Zuordnen von Rezepten per Klick/Drag-and-Drop inklusive Portionszahl; liest und schreibt standardkonforme `.menu`-Dateien.
* **Einkaufsliste („Wagenkunde“):** Generierung aus ausgewählten Rezepten oder dem aktiven Wochenplan; automatische Gruppierung nach `config/aisle.conf`, Mengen-Addition und Abgleich gegen `pantry.toml` (vorhandene Vorräte ausblenden/markieren).
* **Vorratskammer (`pantry.toml`):** Tabellarische Ansicht nach Lagerort mit Hervorhebung ablaufender Artikel (`expire`) und unterschrittener Mindestbestände (`low`) sowie Filter „Was kann ich mit meinen Vorräten kochen?“.

### 3.4 Alltagsdruck per Typst (`templates/`)
Vier feste, schlichte Typst-Vorlagen auf Knopfdruck (PDF-Ausgabe & Druck):
1. **Einzelrezept:** Titel, Foto, Nährwert-Leiste, Zutaten-Spalte, Schritte und `>`-Hinweise.
2. **Einkaufsliste („Wagenkunde“):** Kompakte Checkliste mit Abhak-Kästchen, gruppiert nach Supermarkt-Gängen aus `aisle.conf`.
3. **Pantry-Bestandsliste:** Inventurliste gruppiert nach Lagerorten inkl. Mengen und Ablaufdaten.
4. **Gläser-Etiketten (DIN A4):** Konfigurierbares Etiketten-Raster (z. B. 3×8 oder 4×10) mit wählbarer **Startposition** für angebrochene Bögen. Fütterbar aus `pantry.toml` (Gewürze/Vorräte), Vorrats-Rezepten (Abfülldatum + Haltbarkeit) und dem TaxoLang-Warenkunde-Plugin (Apotheker-Look mit botanischem Namen & Familie).

---

## 4. Funktionsumfang: Kochmaschine Mobile (`mobile/`)

Ausbau in drei klar abgegrenzten Stufen:

* **Stufe 1 – Alltagstauglicher Kern:**
  * Einmalige Ordner-Auswahl (`Rezepte/`) über Android SAF.
  * Ordner-Browser inkl. Suche, Tag-Filter und „+ Ordner“.
  * Zweispaltiges Tablet-Kochlayout (links Zutaten + Nährwerte, rechts Zubereitungsschritte).
  * Portionsskalierung, WakeLock (Display bleibt im Kochmodus an) und zuverlässige Hintergrund-Timer über native Benachrichtigungen.
  * Einfacher `.cook`-Texteditor + Kamera-/Galerie-Import direkt als `Rezeptname.jpg`.
  * Brauchbarer Export & Teilen-Dialog als Klartext, Markdown oder Druck-PDF (statt toter URL).
* **Stufe 2 – Wochenplanung & Einkauf:**
  * Visuelle Ansicht & Bearbeitung von `.menu`-Dateien.
  * Einkaufsliste inkl. Abhaken (`.shopping-checked`) und Sortierung nach `config/aisle.conf`.
* **Stufe 3 – Vorratskammer (Pantry) & Warenkunde-Ansicht:**
  * Verwaltung von `pantry.toml` (Lagerorte, Ablaufdaten, Mindestbestand) inkl. Rezept-Abgleich.
  * Optionale Anzeige eines vorab exportierten Warenkunde-JSONs (kein zweiter Parser auf dem Gerät nötig).

---

## 5. Funktionsumfang: SchreibmaschinePY-Plugin (`plugins/`)

* **Globaler Rezept-Pfad:** Einmalige Konfiguration des `Rezepte/`-Ordners in den globalen Plugin-Einstellungen.
* **Projekt-Konfiguration:** Kochbuchspezifische Filter (`tags`, `course`, Ordner) und Layout-Optionen in `projekt.yaml`.
* **Rezepte-Tab (links):** Durchsuchen des `Rezepte/`-Ordners und Einfügen als Live-Referenzblock an der Cursor-Position:

```djot
::: rezept
source: Hauptgerichte/Birihanis Wölkchen mit Goldstücken.cook
servings: 4
show_nutrition: true
:::
```

* **Live-Export-Preprocessor:** Wandelt `::: rezept`-Blöcke beim Export nach Typst-PDF oder ePub über `cooklang-core` in fertiges Djot/Typst um und spiegelt referenzierte `Rezeptname.jpg`-Dateien sauber ins Medienverzeichnis des Buchprojekts.
* **Buch-Automationen:** Generierung kompletter Rezept-Kapitel aus Ordnern/Tags sowie eines automatischen **Zutaten- und Stichwortregisters** als `.dj`-Anhang.

---

## 6. Funktionsumfang: TaxoLang-Warenkunde-Plugin (`plugins/`)

Läuft dank gemeinsamer Plugin-API v2.1 identisch in **Kochmaschine Desktop** und **SchreibmaschinePY**:

* **Datenbasis:** Lokale `.taxo`-Sammlung nach dem TaxoLang-Profil `warenkunde.profile.toml` (Typen `botanical`, `mineral`, `sweetener`, `ferment`, `condiment`, `blend`, `oil`, `vinegar`, `staple`).
* **Automatisches Matching:** Verknüpft `@Zutaten` in Rezepten über `~Name{de}`/`~Synonym{syn}` mit dem passenden `.taxo`-Datensatz.
* **Editor-Assistenz:**
  * Hover-Tooltips mit Charakter, Rauchpunkt, `&Harmoniert`, `&Ersatz`, `&Verwechslung` und Mischungs-Bestandteilen (`&Bestandteil`).
  * Dezente Hinweise im Seitenpanel bei `&Konflikt`-Kombinationen im selben Rezept.
  * Ein-Klick-Übernahme von `> Rezepthinweis:`-Blöcken ins aktive `.cook`-Rezept.
* **Nährwert-Assistent:** Berechnung der YAML-Nährwerte aus `nutrition_per_100g`.
* **Etiketten- & Buch-Anreicherung:** Liefert botanische Namen (*Salvia rosmarinus*), Familien und Pflanzenteile für Typst-Gläser-Etiketten sowie ein automatisch generiertes, bebildertes **Warenkunde-Glossar** (inkl. Bildnachweisen aus `media:`) für Kochbücher in SchreibmaschinePY.
