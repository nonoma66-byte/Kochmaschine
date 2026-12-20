# Release Notes — Kochmaschine `v0.2.0`

**Datum:** 2026-12-20

**Umfangreiches Feature-Release der Desktop-Küchenwerkstatt (`KochmaschinePY`): Editor-Komfort & Klartext-Diagnosen, Langzeit-Planung & Küchen-Kalender, TaxoLang-Warenkunde-Plugin sowie Web- & Freitext-Importer.**

---

## 🇩🇪 Überblick (Deutsch)

### Neu in `v0.2.0`

#### Editor-Komfort, Klartext-Diagnosen & Rezept-Kopf-Formular (Spec 001)
* **Strukturierte Diagnosen aus `tools/cook2json` (`cooklang-rs`):** Fehler und Warnungen erscheinen ausklappbar mit Zeilennummer, Spalte und Klartext in der Live-Vorschau; ein Klick springt direkt in die betroffene Zeile (inkl. korrektem Frontmatter-Zeilenoffset im Formular-Modus).
* **Timer-Normalisierung & 1-Klick-Bereinigung:** Deutsche/englische Timer-Varianten (`sek`, `Minuten`, `Std`, `d`/`Tage`) und Dezimalkommas (`1,5`) werden im Speicher normalisiert und auf Wunsch per **„In Datei bereinigen“** korrigiert; Langzeiteinheiten (`Wochen`/`Monate`/`Jahre`) werden als Planungs-Hinweise erkannt.
* **Rezept-Kopf-Formular (`Formular ↔ YAML-Rohtext`):** Neue Felder `rest time` und `source`, immer sichtbare Kernfelder (`title`, `servings`, `course`, Zeiten, einzeilige `tags`), einklappbare *„Nährwerte & Details“* mit Plugin-Slot und 100 % verlustfreiem YAML-Roundtrip.
* **In-Place-Sigil-Dialoge:** Doppelklick oder Toolbar öffnet Dialoge für `@Zutat`/Unterrezept (`@./...` inkl. *„Grundrezept anlegen“*, `(optional)` & Plugin-Fußzeile), `#Utensil` und `~Timer`.
* **Deutsche Timer-Anzeige & `rest time`:** In Live-Vorschau und `templates/rezept.typ` (inkl. `2 Tage (48 h)` ab 48 h).

#### Langzeit-Planer, `.ics`-Export & Küchen-Kalender (Spec 002)
* **Vorwärts-/Rückwärts-Terminrechner (`core/cooklang_core/scheduler.py`):** Plant Kurz- und Langzeit-Projekte aus `prep time`/`cook time`/`rest time`, Timern und erkannten Langzeit-Etappen inkl. Einkaufs-Vorlaufzeit und Vergangenheits-Warnung.
* **RFC-5545-`.ics`-Export (`core/cooklang_core/ics_export.py`):** Abhängigkeitsfreier Generator für `VEVENT` + `VALARM` (Ganztages- und Uhrzeit-Termine).
* **Aktive Ansätze (`batches.toml`) & „Küchen-Radar“:** Strikt getrennt von `pantry.toml` für 100 % CookCLI-Kompatibilität; neuer Küchen-Kalender kombiniert `.menu`, `pantry.toml`-Ablaufdaten und `batches.toml` inkl. **Übergabe fertiger Ansätze nach `pantry.toml`** sowie Typst-Etikett *„Angesetzt am / Fertig ab“*.

#### TaxoLang-Warenkunde-Plugin (`plugins/taxolang_warenkunde/`, Spec 003)
* **Portables API-v2.1-Plugin** (lauffähig in Kochmaschine Desktop & SchreibmaschinePY) auf Basis von `taxolang_engine.py` (3-Stufen-Fallback: PyO3 → CLI → Pure-Python) und `TaxoCardEditor`.
* **Kollisionsfreie Interaktion:** Asynchroner `~Name`/`~Synonym`-Index, Hover-Kurzprofile, `Strg+Klick` auf `@Zutat` → Zettel öffnen/vorbefüllt anlegen, Vorschau-Klick, dezente `&Konflikt`-Hinweise im Seitenpanel sowie `> Rezepthinweis:`-Übernahme.
* **Ein-Klick-`&Ersatz`-Tausch in 3 Modi:** *Im Rezept ersetzen*, *Als Variante speichern* oder *Nur für heute / Einkaufsliste* (sitzungsbasiert).
* **Nährwert-Assistent, Apotheker-Etiketten & Glossar:** Berechnet YAML-Nährwerte aus `nutrition_per_100g` (inkl. transparenter Ausweisung nicht umrechenbarer Zutaten), reichert `templates/etiketten_a4.typ` mit botanischem Namen, Familie, `#Pflanzenteil` & `.spice.jpg` an und exportiert ein bebildertes Djot-Warenkunde-Glossar.

#### Web- & Freitext-Importer (`plugins/web_importer/`, Spec 004)
* **Qt-freier Regel-Konverter (`core/cooklang_core/importer.py`):** Extrahiert Schema.org JSON-LD (inkl. `@graph` & `HowToSection`), Tandoor- & Mealie-JSON, HTML-Fallback und unstrukturierten Freitext mit deutscher Bruch-/Komma-/Einheiten-Normalisierung, Leitungswasser-Regel und **Einmal-Annotation** (keine doppelten Mengen auf der Einkaufsliste).
* **Offline- & Web-Workflow:** Zwischenablage-/Freitext-/HTML- und Datei-Import (100 % offline), asynchroner opt-in URL-Abruf (`ctx.run_background`, HTTP-403-Fallback-Hinweis), opt-in Titelbild-Download (`Rezeptname.jpg`) und Vorschau-Dialog mit Live-Diagnose & 1-Klick-Bereinigung.
* **Editor-Assistent & optionaler geteilter GLiNER-Turbo:** Vorschläge für fehlende `#Utensilien` & `~Timer`; gemeinsame Modell-Suchkette (`%LOCALAPPDATA%\Maschine\models\gliner\` → SchreibmaschinePY / HuggingFace-Cache) mit striktem Lazy Loading, Auto-Unload und nahtlosem Regel-Fallback ohne ML-Abhängigkeit im Basis-Build.

### Downloads (Windows x64)
* **`KochmaschinePY_Setup.exe`** — Benutzer-Installer ohne Admin-Rechte (verknüpft optional `.cook` / `.menu` und bietet direkten Typst-Download an)
* **`KochmaschinePY_Portable.zip`** — Entpacken & direkt starten (speichert Einstellungen dank `portable.flag` im Programmordner)

### Hinweise
* **Typst:** Für den PDF-Alltagsdruck wird [Typst](https://typst.app/) benötigt (der Installer kann es im Benutzerbereich nachinstallieren).
* **Windows SmartScreen:** Da das Setup nicht kommerziell signiert ist, kann SmartScreen beim ersten Start eine Warnung anzeigen (*„Weitere Informationen“ → „Trotzdem ausführen“*).
* **Plugins:** `taxolang_warenkunde` und `web_importer` sind direkt im Windows-Build unter `plugins/` enthalten.

---

## 🇬🇧 Overview (English)

**Release date:** 2026-12-20

`v0.2.0` is a major feature release for **Kochmaschine Desktop (`KochmaschinePY`)**, bringing four complete specifications to the offline, file-first Cooklang kitchen workshop.

### What's New in `v0.2.0`
* **Editor Comfort, Clear Diagnostics & Recipe Header Form (Spec 001):** Structured diagnostics from `tools/cook2json` (`cooklang-rs`) with click-to-line navigation (frontmatter offset aware), in-memory timer normalization (`sek`/`Minuten`/`Std`/`d`) & one-click cleanup, `rest time` & `source` frontmatter fields, visual `Form ↔ Raw YAML` header editor (100% lossless roundtrip), German timer formatting (`2 Tage (48 h)`), and in-place sigil dialogs for `@ingredient`/sub-recipes, `#cookware`, and `~timer`.
* **Long-Term Scheduling, `.ics` Export & Kitchen Calendar (Spec 002):** Forward/backward timeline planner (`scheduler.py`), dependency-free RFC-5545 `.ics` export (`ics_export.py`), active ferment/infusion tracking in `batches.toml` (kept strictly separate from `pantry.toml`), and a visual Kitchen Calendar (*"Küchen-Radar"*) with transfer-to-pantry support and batch labels.
* **TaxoLang Ingredient Knowledge Plugin (Spec 003):** Portable API v2.1 plugin (`plugins/taxolang_warenkunde/`) powered by `taxolang_engine.py` (PyO3 → CLI → Pure-Python fallback) and `TaxoCardEditor`: async `~Name`/`~Synonym` index, hover cards, `Ctrl+Click` to edit/create cards, `&Konflikt` alerts, 3-mode `&Ersatz` substitution (*replace in recipe / save as variant / session-only*), nutrition assistant, apothecary A4 labels (incl. `.spice.jpg`), and illustrated Djot glossary export.
* **Web & Plain-Text Importer (Spec 004):** Qt-free converter (`importer.py`) for Schema.org JSON-LD (incl. `@graph` & `HowToSection`), Tandoor/Mealie JSON, HTML fallback, and plain text with German fraction/comma/unit normalization, tap-water rule, and **single-pass annotation** to avoid duplicate shopping-list quantities; API v2.1 plugin (`plugins/web_importer/`) with offline clipboard/file import, opt-in async URL & cover image download, `#cookware`/`~timer` suggestion assistant, and optional shared GLiNER discovery (lazy loading + auto-unload, zero ML dependencies in the base build).

### Downloads (Windows x64)
* **`KochmaschinePY_Setup.exe`** — Non-admin user installer (optional `.cook` / `.menu` associations and Typst download).
* **`KochmaschinePY_Portable.zip`** — Extract and run (`portable.flag` keeps settings inside the app folder).
* Both bundles ship with `cook2json.exe`, `plugins/taxolang_warenkunde/`, and `plugins/web_importer/`.
