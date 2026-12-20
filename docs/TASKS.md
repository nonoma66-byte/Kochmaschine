# Roadmap & Arbeitspakete (TASKS) – Kochmaschine

Diese Checkliste strukturiert die Umsetzung in kleine, testbare Meilensteine.

---

## Phase 0 – Repository-Setup & Basis

- [x] Öffentliches GitHub-Repository anlegen und Starter-Dokumentation einchecken (`README.md`, `CONSTITUTION.md`, `GEMINI.md`, `docs/SPEC.md`, `docs/PLAN.md`, `docs/TASKS.md`, `LICENSE`)
- [x] `.gitignore` für Python, Node/Vite, Capacitor/Android, Rust/WASM und Typst-Temporärdateien anlegen
- [x] Kleinen Test-Rezepte-Ordner (`tests/fixtures/Rezepte/`) mit Beispiel-`.cook`, `.menu`, `aisle.conf`, `pantry.toml` und Testbild anlegen

---

## Phase 1 – Gemeinsamer Python-Kern (`core/cooklang_core/` – `cooklang-core`)

- [x] Anbindung an `cooklang-rs` evaluieren und festlegen (`tools/cook2json` Rust-CLI auf Basis von `cooklang` v0.23)
- [x] `core/cooklang_core/parser.py` & `models.py`: `Recipe`-Datenmodell (Metadaten, flache Nährwerte, Sektionen, Schritte, Zutaten inkl. `fixed`, Utensilien, Timer, Hinweise) + Portionsskalierung
- [x] `core/cooklang_core/frontmatter.py`: Regelkonformer YAML-Reader/Writer (einzeilige Komma-`tags`, flache Nährwerte) & Syntax-Validator
- [x] `core/cooklang_core/media.py`: Automatische Zuordnung, Skalierung & Umbenennung von `Rezeptname.jpg` / `Rezeptname.<n>.jpg`
- [x] `core/cooklang_core/menu.py`: Parser, Writer & Rezept-Auflösung für `.menu`-Wochenpläne
- [x] `core/cooklang_core/shopping.py`: Aggregation + `config/aisle.conf` + `.shopping-list` / `.shopping-checked`
- [x] `core/cooklang_core/pantry.py`: Parser & Writer für `pantry.toml` inkl. Ablaufdatum-Check, Mindestbestand (`low`) und Rezept-Abgleich
- [x] Unit-Tests (`pytest`) für alle Module in `core/cooklang_core/` gegen die Test-Fixtures (inkl. Null-Qt-Guard-Test)

---

## Phase 2 – Kochmaschine Desktop (`desktop/` – PC-App)

### Stufe 1: Grundgerüst & Rezept-Werkstatt
- [x] SchreibmaschinePY v5.0.0.0-Baukasten (`transfer.md`) als schlanke Ausgangsbasis nach `desktop/` übernehmen und Autoren-Module entfernen (Plugin-API v2.1 unverändert behalten)
- [x] Linken Ordner-Browser (`recipe_tree.py`) für `Rezepte/` inkl. „+ Ordner“, „+ Rezept“, Umbenennen/Verschieben, Tag-/Course-Filter und Suche umsetzen
- [x] `.cook`-Editor (`cook_editor.py`) mit Syntax-Highlighting (`cook_highlighter.py`) und Live-Vorschau (`recipe_preview.py`: Nährwerte, Skalierung, Bilder) bauen
- [x] Foto-Import-Dialog (automatische Skalierung & Ablage als `Rezeptname.jpg` / `Rezeptname.<n>.jpg`) integrieren

### Stufe 2: Wochenplan & Einkaufsliste („Wagenkunde“)
- [x] Visuelle Wochenplan-Ansicht (`menu_planner_view.py`) zum Bearbeiten von `.menu`-Dateien (inkl. Klick-Auswahl, Drag & Drop aus dem Rezepte-Baum, Portions-Spinboxen & Neue-Woche-Generator)
- [x] Einkaufslisten-Ansicht (`shopping_view.py`) mit Generierung aus Rezepten/Wochenplan, Sortierung nach `aisle.conf`, Pantry-Abgleich, Abhak-Funktion (`.shopping-checked`) & `.shopping-list`-Export

### Stufe 3: Pantry & Typst-Alltagsdruck
- [x] Vorratskammer-Ansicht (`pantry_view.py`) für `pantry.toml` inkl. Ablauf-Warnungen, Mindestbestand-Check und „Was kann ich kochen?“-Filter
- [x] Typst-Vorlagen unter `templates/` erstellen: `rezept.typ`, `wagenkunde.typ`, `pantry_inventur.typ`, `etiketten_a4.typ` (inkl. Startposition für angebrochene Bögen & Apotheker-Look)
- [x] Druck- & Etiketten-Dialog (`print_dialog.py`) anbinden (mit `TypstParamsWidget` & `render_typst`)
- [x] Windows-Build-Skript (`desktop/build.ps1` / `installer.iss` / Portable-Modus) für Kochmaschine Desktop anpassen

### Stufe 4 (Spec 001): Editor-Komfort, Klartext-Diagnosen & Rezept-Kopf-Formular
*Referenz: [docs/specs/001-editor-komfort-diagnosen/spec.md](specs/001-editor-komfort-diagnosen/spec.md)*

- [x] `tools/cook2json/src/main.rs`: `errors` & `warnings` aus `cooklang-rs`-`SourceReport` als strukturiertes `diagnostics`-Array (`severity`, `line`, `col`, `message`, `snippet`) ausgeben – auch bei Parse-Fehlern als valides JSON – und `cook2json.exe` neu bauen
- [x] `core/cooklang_core/models.py` & `parser.py`: `ParseDiagnostic`-Dataclass am `Recipe`-Objekt, In-Memory-Timer-Vorverarbeitung (`sek`/`Minuten`/`Std`/`d` → `s`/`min`/`h`, Komma → Punkt) inkl. gelber Warnungen & 1-Klick-Bereinigungsfunktion
- [x] `core/cooklang_core/frontmatter.py`: `rest time` & `source` ergänzen, zeilengenaue Hausregel-Diagnosen (Komma in Mengen, `**Fett**`/`*Kursiv*`, `###`, mehrzeilige `tags:`, `@-`/`@+`/`@&`/`|`, isolierte `~`) und 100 % verlustfreien Roundtrip inkl. unbekannter YAML-Schlüssel per `pytest` absichern
- [x] `desktop/ui/recipe_header_form.py` & `main_window.py`: Rezept-Kopf-Formular über dem `cook_editor` (Standardfelder + einklappbare „Nährwerte & Details“ mit Plugin-Slot + Umschalter `Formular ↔ YAML-Rohtext`)
- [x] `desktop/ui/recipe_preview.py` & `templates/rezept.typ`: Ausklappbares Diagnose-Banner mit Klick-Sprung in die richtige Zeile (inkl. Frontmatter-Zeilenoffset im Formular-Modus), deutsche Timer-Anzeige (inkl. `2 Tage (48 h)` ab 48 h) und `rest time`-Darstellung
- [x] `desktop/ui/cook_editor.py` & `sigil_dialogs.py`: `detect_cooklang_element_at` auf `#Utensil` & `~Timer` erweitern; In-Place-Dialoge bei Doppelklick/Toolbar für `@Zutat`/Unterrezept (`@./...` + „Grundrezept anlegen“ + `(optional)` + Plugin-Fußzeilen-Slot), `#Utensil` und `~Timer`

### Stufe 5 (Spec 002): Vorwärts-/Rückwärts-Planer, `.ics`-Export & Küchen-Kalender
*Referenz: [docs/specs/002-langzeit-planung-kalender/spec.md](specs/002-langzeit-planung-kalender/spec.md)*

- [x] `core/cooklang_core/scheduler.py`: Qt-freier Vorwärts-/Rückwärts-Terminrechner (Fallback aus `prep time`/`cook time`/`rest time` + Extraktion von Timern & Langzeit-Etappen in Tagen/Wochen/Monaten/Jahren, Vergangenheits-Warnung, Einkaufs-Vorlaufzeit) + `pytest`-Tests
- [x] `core/cooklang_core/ics_export.py`: Abhängigkeitsfreier RFC-5545-`.ics`-Generator (`VEVENT` + `VALARM`, `VALUE=DATE` vs. Uhrzeit-Events, `UID`, `DTSTAMP`, 75-Oktett-Folding) + `pytest`-Tests
- [x] `core/cooklang_core/batches.py`: Qt-freier Reader/Writer für aktive Ansätze in `batches.toml` (strikt getrennt von `pantry.toml`) inkl. Übergabe fertiger Ansätze nach `pantry.toml` + `pytest`-Tests
- [x] `desktop/ui/kitchen_calendar_view.py`: „Küchen-Radar“ (`QCalendarWidget`) aus `.menu`, `pantry.toml` (`expire`) und `batches.toml` sowie Dialog „Ansatz starten“ (Etappen anpassen → `.ics`-Export + `batches.toml`-Eintrag + Typst-Etikett *„Angesetzt am / Fertig ab“*)

---

## Phase 3 – Kochmaschine Mobile (`mobile/` – Android/Tablet)

### Stufe 1: Alltagstauglicher Kern
- [ ] Vite + TypeScript + Capacitor-Projekt in `mobile/` initialisieren
- [ ] `cooklang-rs` als WebAssembly (`cooklang.wasm`) einbinden und `src/parser/adapter.ts` testen
- [ ] Android SAF-Storage-Layer (`saf-storage.ts`) mit `takePersistableUriPermission` für `Rezepte/` umsetzen
- [ ] `BrowserView` (Ordnerbaum, Suche, Tags, „+ Ordner“) und zweispaltige `RecipeView` (Zutaten + Nährwerte links, Schritte rechts) bauen
- [ ] `WakeLock` (`@capacitor-community/keep-awake`) und Hintergrund-Timer (`@capacitor/local-notifications`) integrieren
- [ ] Einfachen `EditorView` + Foto-Import (`@capacitor/camera` → `Rezeptname.jpg`) umsetzen
- [ ] Export & Teilen (`@capacitor/share` als Klartext, Markdown und Druck-PDF) umsetzen
- [ ] Signierte Release-APK bauen und auf Android-Tablet/Handy im Küchen-Alltag testen

### Stufe 2 & 3: Planung, Einkauf & Pantry
- [ ] `MenuView` (`.menu`-Wochenplan) und `ShoppingView` (Einkaufsliste + `aisle.conf`) umsetzen
- [ ] `PantryView` (`pantry.toml`) und optionale Offline-Anzeige von `warenkunde.json` ergänzen

---

## Phase 4 – Plugins (`plugins/` – API v2.1)

### SchreibmaschinePY-Kochbuch-Plugin
- [ ] Plugin-Grundgerüst (`plugins/schreibmaschine_cooklang/`) mit `register(ctx)` anlegen
- [ ] Globalen `Rezepte/`-Pfad (`load_config`) und Projekt-Filter (`load_project_config`) einbauen
- [ ] Linken Tab „Rezepte“ (`add_panel_tab`) zum Einfügen von `::: rezept`-Blöcken umsetzen
- [ ] Export-Preprocessor (`register_export_preprocessor`) für Typst-PDF und ePub inkl. Bild-Spiegelung nach `bilder/` bauen
- [ ] Generierung ganzer Rezept-Kapitel und automatischer Zutatenregister (`project().add_file`) umsetzen

### TaxoLang-Warenkunde-Plugin (Spec 003)
*Referenz: [docs/specs/003-taxolang-warenkunde-ersatz/spec.md](specs/003-taxolang-warenkunde-ersatz/spec.md)*

- [ ] `warenkunde.profile.toml` und Beispiel-`.taxo`-Dateien im TaxoLang-Repo finalisieren
- [x] `core/taxolang_engine.py` (3-Stufen-Fallback: PyO3 → CLI → Pure-Python) und `ui/taxo_card_editor.py` aus `SchreibmaschinePY v5.6.0.0` nach `desktop/` übernehmen
- [x] Plugin `plugins/taxolang_warenkunde/` (API v2.1, portabel für Kochmaschine & SchreibmaschinePY) mit asynchronem `~Name`/`~Synonym`-Matching-Index (`run_background`) umsetzen
- [x] Kollisionsfreie Editor- & Vorschau-Interaktion: Hover-Tooltips (`register_hover_provider`), `Strg+Klick` auf `@Zutat` → `TaxoCardEditor` (inkl. vorbefüllter Neuanlage), Vorschau-Klick, `&Konflikt`-Seitenpanel sowie Fußzeilen-Slot im `@Zutat`-Dialog (Spec 001) inkl. `> Rezepthinweis:`-Übernahme
- [x] Ein-Klick-`&Ersatz`-Tausch in 3 Modi (Im Rezept ersetzen / Als Variante speichern / Sitzungsbasiert für Vorschau & Einkaufsliste)
- [x] Nährwert-Assistent im Rezept-Kopf-Formular (Spec 001) aus `nutrition_per_100g` inkl. Einheiten-Umrechnung und transparenter Liste nicht berechenbarer Zutaten
- [x] Datenbrücke zu `templates/etiketten_a4.typ` (botanischer Name, Familie, `#Pflanzenteil` & optional `.spice.jpg`-Unterstützung in der Typst-Vorlage) sowie bebildertes Kochbuch-Glossar für SchreibmaschinePY

### Web- & Freitext-Importer (Spec 004)
*Referenz: [docs/specs/004-web-freitext-importer/spec.md](specs/004-web-freitext-importer/spec.md)*

- [x] `core/cooklang_core/importer.py`: Qt-freier JSON-LD-/JSON-/Freitext-Konverter (Schema.org `Recipe` inkl. `@graph` & `HowToSection`, Tandoor/Mealie, deutscher Bruch-/Komma-/Einheiten-Normalisierer, Einmal-Annotation gegen doppelte Mengen) + `pytest`-Tests
- [x] Plugin `plugins/web_importer/` (API v2.1): Asynchroner URL-Import (`run_background`), Zwischenablage-/HTML-/Freitext-Fallback, Datei-Import, opt-in Titelbild-Download (`media.py`) und interaktiver Vorschau-Dialog mit Live-Diagnose aus Spec 001
- [x] Optionaler GLiNER-Turbo mit gemeinsamer Modell-Suchkette (`%LOCALAPPDATA%\Maschine\models\gliner\` → SchreibmaschinePY-/HuggingFace-Fallback), striktem Lazy Loading/Auto-Unload, Zero-Shot-Labels (`Zutat`, `Menge`, `Einheit`, `Küchengerät`, `Zeitangabe`, `Temperatur`) und nahtlosem Regel-Fallback ohne ML-Abhängigkeit im Nuitka-Basis-Build
