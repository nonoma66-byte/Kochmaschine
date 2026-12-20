# Spec 002: Vorwärts-/Rückwärts-Planer, `.ics`-Export & Küchen-Kalender

**Status:** Umgesetzt | **Betrifft:** `core/cooklang_core/`, `desktop/`, `templates/etiketten_a4.typ`

---

## Ziel

Langzeit-Projekte (Pökeln, Fermentieren, Liköre, Sauerteig, Braten) zeitlich planbar machen – sowohl vorwärts ab Startdatum als auch rückwärts ab Zieldatum (z. B. *„Schlehenlikör fertig am 24.12.“*) – komplett offline und ohne Cloud-Zwang.

---

## Umfang & Anforderungen

### 1. Qt-freier Terminrechner (`core/cooklang_core/scheduler.py`)

* Berechnet Meilensteine aus einem `Recipe`-Objekt in zwei Modi:
  * **Vorwärts („Ich starte am …“):** Startdatum/-uhrzeit → Zwischenschritte & Fertig-Datum.
  * **Rückwärts („Fertig am …“):** Zieldatum/-uhrzeit → errechnetes Startdatum + alle Zwischenetappen.
* **Erkennung der Phasen:**
  * Basis-Fallback: Summe aus `prep time`, `cook time` und `rest time` (aus [Spec 001](../001-editor-komfort-diagnosen/spec.md)).
  * Mehrstufig: Extrahiert Zeit-Etappen aus den Rezept-Sektionen (sowohl Standard-Timer in `s`/`min`/`h` als auch erkannte Langzeit-Angaben im Text in Tagen/Wochen/Monaten/Jahren), die im Dialog vor dem Export manuell angepasst, umbenannt oder ergänzt werden können.
* **Vergangenheits-Warnung:** Liegt das berechnete Startdatum bei Rückwärts-Planung in der Vergangenheit, wird ein klarer Hinweis inkl. alternativem Fertig-Datum bei Start *„heute“* angezeigt.
* **Optionale Einkaufs-Vorlaufzeit:** Konfigurierbare Erinnerung X Tage vor Start (Standard: 3 Tage) für die Zutatenbeschaffung.

### 2. Universeller `.ics`-Export (`core/cooklang_core/ics_export.py`)

* Erzeugt standardkonforme iCalendar-Dateien (`.ics`, RFC 5545) in reinem Python ohne externe Abhängigkeiten.
* Jeder Meilenstein wird als `VEVENT` mit `UID`, `DTSTAMP`, CRLF-Zeilenenden, 75-Oktett-Folding und `VALARM`-Erinnerung (z. B. am Vorabend oder X Stunden vorher) exportiert.
* Unterscheidet sauber zwischen **Ganztages-Terminen** (`VALUE=DATE` bei mehrtägigen/mehrwöchigen Ansätzen) und **Uhrzeit-Terminen** (bei Stunden-/Minuten-Abläufen wie Sauerteig oder Braten).
* Direkt importierbar in Google Kalender, Apple Kalender, Thunderbird und Outlook.

### 3. Aktive Ansätze (`batches.toml`) & Küchen-Kalender-Widget (`desktop/`)

* **Klartext-Speicher `batches.toml`:** Aktive Ansätze werden als eigene, menschenlesbare TOML-Datei `batches.toml` im Ordner `Rezepte/` gespeichert (`id`, `recipe`, `title`, `started`, `target_date`, `milestones`, `notes`, `status`). So bleibt `pantry.toml` zu 100 % kompatibel zu CookCLI.
* **Optionaler Abschluss-Schritt:** Ist ein Ansatz fertig, bietet die Ansicht einen 1-Klick-Button *„Als Vorrat in `pantry.toml` übernehmen“*.
* **Küchen-Kalender (`QCalendarWidget`):** Schlankes „Küchen-Radar“ vereint drei Klartext-Quellen aus `Rezepte/`:
  1. Geplante Gerichte aus `.menu`-Wochenplänen
  2. Ablaufdaten (`expire`) aus `pantry.toml`
  3. Meilensteine & Fertig-Daten aus aktiven Ansätzen in `batches.toml`
* **Direkt-Workflow „Ansatz starten“:** Bietet im selben Dialog an:
  1. `.ics`-Datei exportieren,
  2. Ansatz in `batches.toml` eintragen,
  3. Typst-Gläser-Etikett (`templates/etiketten_a4.typ`) mit *„Angesetzt am … / Fertig ab …“* drucken.

---

## Akzeptanzkriterien

- [x] Rückwärts-Planung für *„Schlehenlikör (8 Wochen + 4 Wochen) fertig am 24.12.“* liefert exakt Startdatum, Abfüll-Meilenstein und Einkaufs-Erinnerung.
- [x] Rückwärts-Planung funktioniert identisch für Stunden/Minuten (z. B. Sauerteigbrot / Braten um 13:00 Uhr).
- [x] Exportierte `.ics`-Datei ist RFC-5545-konform und lässt sich fehlerfrei in Standard-Kalender-Apps öffnen.
- [x] `batches.toml`-Lese-/Schreib-Layer beeinflusst `pantry.toml` nicht.
- [x] `core/cooklang_core/scheduler.py`, `core/cooklang_core/ics_export.py` und `core/cooklang_core/batches.py` sind 100 % Qt-frei und mit `pytest` getestet.
