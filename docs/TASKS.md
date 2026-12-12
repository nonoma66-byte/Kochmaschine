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

### TaxoLang-Warenkunde-Plugin
- [ ] `warenkunde.profile.toml` und Beispiel-`.taxo`-Dateien im TaxoLang-Repo finalisieren
- [ ] Plugin (`plugins/taxolang_warenkunde/`) mit `taxo parse`-JSON-Loader (`run_background`) und `~`-Matching-Index bauen
- [ ] Hover-Tooltips (`register_hover_provider`), `&Konflikt`-Hinweise und Ein-Klick-Übernahme von `> Rezepthinweis:` umsetzen
- [ ] Automatische Nährwert-Berechnung aus `nutrition_per_100g` für den `.cook`-YAML-Kopf anbinden
- [ ] Datenbrücke zu `templates/etiketten_a4.typ` (Apotheker-Etiketten) und zum Kochbuch-Glossar in SchreibmaschinePY herstellen
