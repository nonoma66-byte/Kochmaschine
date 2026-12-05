# Technischer Architektur-Plan (PLAN) – Kochmaschine

**Stand:** v0.1 | **Referenz:** `docs/SPEC.md` & `CONSTITUTION.md`

---

## 1. Systemüberblick & Datenfluss

```text
                    Google Drive / Git / Syncthing
                         (externer Sync)
                                │
             ┌──────────────────┴──────────────────┐
             ▼                                     ▼
   PC: lokaler Ordner `Rezepte/`        Android: DriveSync `Rezepte/`
   ├── *.cook, *.jpg, *.menu            └── Zugriff über Android SAF
   ├── pantry.toml, config/aisle.conf
   └── (optional) warenkunde.json
             │                                     │
   ┌─────────┴──────────┐                          ▼
   ▼                    ▼                 Kochmaschine Mobile
Kochmaschine        SchreibmaschinePY     (Capacitor + Vite/TS)
Desktop (PySide6)   + Cooklang-Plugin     └── cooklang.wasm
   │                    │
   └─────────┬──────────┘
             ▼
     `core/` (cooklang-core)
     └── cooklang-rs (PyO3 / CLI)
             │
     `plugins/` (API v2.1)
     └── TaxoLang Warenkunde (`taxo parse` JSON / PyO3)
```

---

## 2. Gemeinsamer Python-Kern (`core/` – `cooklang-core`)

Ein schlankes, UI-unabhängiges Python-Paket, das von `desktop/` und `plugins/` gemeinsam importiert wird.

### Module
* `core/parser.py` – Wrapper um `cooklang-rs` (primär über Python-Bindings/PyO3, mit sauberem Fallback auf die `cookcli`-Binary). Parst `.cook`-Dateien in ein stabiles `Recipe`-Datenmodell (Metadaten, Nährwerte, Sektionen, Schritte, Zutaten, Utensilien, Timer, Hinweise).
* `core/frontmatter.py` – Strenger Reader/Writer für das verbindliche YAML-Format (flache Nährwerte, einzeilige Komma-`tags`, Schutz vor Parser-Fehlern).
* `core/media.py` – Zuordnung und normierte Speicherung von `Rezeptname.jpg` und `Rezeptname.<n>.jpg`.
* `core/menu.py` – Lesen, Schreiben und Skalieren von `.menu`-Wochenplänen.
* `core/shopping.py` – Einkaufslisten-Aggregation, Parsing von `config/aisle.conf`, `.shopping-list` und `.shopping-checked`.
* `core/pantry.py` – Lesen/Schreiben von `pantry.toml` (via `tomllib` / `tomli-w`), Ablaufdatum-Prüfung, Mindestbestand-Warnung und Rezept-Abgleich.

---

## 3. Desktop-App (`desktop/` – Ableger von SchreibmaschinePY v4.4.0.0)

Statt bei Null anzufangen, wird das bewährte PySide6-Gerüst von **SchreibmaschinePY** geklont und gezielt entschlackt.

### Abspeck- & Umbauplan

| Bereich | Übernehmen (1:1 oder minimal angepasst) | Entfernen (Autoren-Ballast) | Neu entwickeln |
| :--- | :--- | :--- | :--- |
| **Kern** | `settings.py`, `themes.py`, `i18n.py`, `plugins.py` (**API v2.1**), Typst-Aufruf & Tool-Autodetect aus `exporter.py` | `djot_parser.py`, `pagination.py`, `spellchecker.py`, `completer.py`, `lexicon.py`, `timeline.py`, `sound.py`, `typography.py` | Anbindung an `core/` (`cooklang-core`) |
| **UI** | `main_window.py` (`QStackedWidget`), `command_palette.py`, `search_dialog.py`, `settings_dialog.py`, `splash.py`, `plugin_dialog.py` | Typenhebel-Overlay, Normseiten, Lektorats-Panel, BibTeX-Dialoge, Lexikon, Zeitschiene, Tabelleneditor | `recipe_tree.py` (Ordner/Tags/+Ordner), `cook_editor.py` + `cook_highlighter.py`, `recipe_preview.py`, `menu_planner_view.py`, `shopping_view.py`, `pantry_view.py`, `print_dialog.py` |
| **Build & Assets** | Themes, Icons, `i18n/`, `build.ps1`, `installer.iss`, `portable.flag` | Buch-/Brief-Vorlagen, CSL-Stile, Hunspell-Wörterbücher, Tipp-Sounds | 4 Typst-Vorlagen unter `templates/` |

---

## 4. Android-/Tablet-App (`mobile/` – Capacitor + WASM)

### Technik-Stack
* **Frontend:** Vite + TypeScript (optional Svelte oder Vue) + responsives CSS (Handy einspaltig, Tablet zweispaltig).
* **Parser:** `cooklang-rs` kompiliert nach **WebAssembly (`cooklang.wasm`)** hinter einem typisierten `src/parser/adapter.ts`.
* **Native Android-Plugins:**
  * **Ordner-Zugriff:** Android Storage Access Framework (SAF) mit `takePersistableUriPermission` für dauerhaften Lese-/Schreibzugriff auf den DriveSync-Ordner `Rezepte/`.
  * **Kamera & Galerie:** `@capacitor/camera` (skaliert und speichert direkt als `Rezeptname.jpg`).
  * **Küchen-Alltag:** `@capacitor-community/keep-awake` (WakeLock) + `@capacitor/local-notifications` (zuverlässige Hintergrund-Timer trotz Akku-Optimierung).
  * **Export & Teilen:** `@capacitor/share` + HTML-zu-PDF / Android Print-Bridge.

### Geplante Verzeichnisstruktur (`mobile/`)
```text
mobile/
├── capacitor.config.ts
├── package.json
├── src/
│   ├── main.ts
│   ├── parser/
│   │   ├── cooklang.wasm
│   │   └── adapter.ts
│   ├── storage/
│   │   └── saf-storage.ts
│   ├── services/
│   │   ├── timer.ts
│   │   └── exporter.ts
│   └── views/
│       ├── BrowserView.ts
│       ├── RecipeView.ts
│       ├── EditorView.ts
│       ├── MenuView.ts        # Stufe 2
│       ├── ShoppingView.ts    # Stufe 2
│       └── PantryView.ts      # Stufe 3
└── android/
```

### Build- & Sideloading-Workflow
1. Lokale UI-Entwicklung im Browser (`npm run dev`) gegen einen lokalen Test-Ordner.
2. Synchronisieren ins Android-Projekt: `npm run build && npx cap sync android`.
3. Signierte Release-APK bauen (`./gradlew assembleRelease` mit eigenem Keystore) und direkt auf Handy/Tablet installieren.

---

## 5. Plugins (`plugins/` – SchreibmaschinePY API v2.1)

### 5.1 SchreibmaschinePY-Kochbuch-Plugin (`plugins/schreibmaschine_cooklang/`)
Nutzt ausschließlich vorhandene Hooks aus `AppContext` (keine Änderungen am Kern von SchreibmaschinePY):

* `load_config()` / `save_config()` – Globaler Pfad zu `Rezepte/`.
* `load_project_config()` / `save_project_config()` – Buch-Filter (`tags`, `course`, Ordner) & Layout in `projekt.yaml`.
* `add_panel_tab("left", widget, "Rezepte")` – Rezepte-Browser zum Einfügen von `::: rezept`-Blöcken.
* `register_export_preprocessor(fn, priority)` – Löst `::: rezept`-Blöcke vor Pandoc/Typst über `cooklang-core` auf und spiegelt referenzierte `Rezeptname.jpg`-Dateien ins Projekt-Medienverzeichnis (`bilder/`), sodass `Exporter._resolve_resource_dir` sie fehlerfrei findet.
* `register_metadata_schema(...)` – Optionale Buch-Defaults im linken Projektpanel.
* `project().add_file(...)` – Erzeugt Rezept-Kapitel und automatische Zutatenregister als `.dj`-Dateien.
* `add_command(...)` & `run_background(...)` – Befehle in `Strg+P` ohne UI-Blockade.

### 5.2 TaxoLang-Warenkunde-Plugin (`plugins/taxolang_warenkunde/`)
Läuft unverändert in **Kochmaschine Desktop** und **SchreibmaschinePY**:

* **Anbindung:** Ruft `taxo parse <warenkunde_dir>` im Hintergrund (`run_background`) auf und cached den JSON-Index lokal (später optional direkter PyO3-Import).
* **Matching-Index:** Mappt alle `~Name{...}`-Einträge (case-insensitiv, normalisiert) auf den zugehörigen `.taxo`-Datensatz.
* **Hooks:**
  * `register_hover_provider(...)` – Zeigt Charakter, Rauchpunkt, `&Harmoniert`, `&Ersatz` und `&Bestandteil` direkt im Editor.
  * `add_completer_words(...)` – Speist Gewürz- und Kräuternamen in die Autovervollständigung ein.
  * `add_panel_tab(...)` / `add_command(...)` – Seitenpanel für `&Konflikt`-Hinweise, `> Rezepthinweis:`-Übernahme, Nährwert-Berechnung und Kochbuch-Glossar-Export.

---

## 6. Typst-Druckvorlagen (`templates/`)

Alle vier Vorlagen erhalten strukturierte Daten als JSON (über `--input` oder temporäre JSON-Datei im Typst-Lauf):

* `templates/rezept.typ` – Schlichtes, zweispaltiges Druckblatt für Einzelrezepte (inkl. Nährwert-Leiste & Foto).
* `templates/wagenkunde.typ` – Einkaufsliste mit Checkboxen, sortiert nach `aisle.conf`.
* `templates/pantry_inventur.typ` – Bestandsliste nach Lagerort mit Ablaufdaten-Markierung.
* `templates/etiketten_a4.typ` – Parametrisierbares DIN-A4-Etikettenraster (Spalten, Zeilen, Ränder, Abstand, `start_index` für angebrochene Bögen, optionales Apotheker-Layout mit botanischem Namen & Familie aus TaxoLang).
