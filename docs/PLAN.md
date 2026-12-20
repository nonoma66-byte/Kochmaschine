# Technischer Architektur-Plan (PLAN) – Kochmaschine

**Stand:** v0.3 | **Referenz:** `docs/SPEC.md`, `CONSTITUTION.md` & `docs/specs/001..004`

### Vertiefende Feature-Specs (`docs/specs/`)
* [Spec 001](specs/001-editor-komfort-diagnosen/spec.md) – Editor-Komfort, Klartext-Diagnosen (`cook2json`), Timer-Normalisierung, `rest time`, Kopf-Formular & In-Place-Sigil-Dialoge
* [Spec 002](specs/002-langzeit-planung-kalender/spec.md) – Vorwärts-/Rückwärts-Planer, RFC-5545-`.ics`-Export, `batches.toml` & Küchen-Kalender
* [Spec 003](specs/003-taxolang-warenkunde-ersatz/spec.md) – TaxoLang-Warenkunde-Plugin (Übernahme aus SchreibmaschinePY v5.6.0.0), `&Ersatz`-Tausch, Nährwert-Assistent & Apotheker-Etiketten
* [Spec 004](specs/004-web-freitext-importer/spec.md) – Web- & Freitext-Importer (JSON-LD + Zwischenablage + optionales geteiltes GLiNER)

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
   ├── pantry.toml, batches.toml
   ├── config/aisle.conf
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

## 2. Gemeinsamer Python-Kern (`core/cooklang_core/` – `cooklang-core`)

Ein schlankes, UI-unabhängiges Python-Paket (`import cooklang_core`), das von `desktop/` und `plugins/` kollisionsfrei neben `desktop/core/` bzw. `Schreibmaschine/core/` gemeinsam importiert wird.

### Parser-Entscheidung (`cooklang-rs` über `tools/cook2json`)
Als gemeinsamer `cooklang-rs`-Kern kommt das schlanke, MIT-lizenzierte Rust-CLI `tools/cook2json` (Basis: `cooklang` Crate v0.23 + `serde_json`, identisch zum Ökosystem-Baukasten in SchreibmaschinePY) zum Einsatz – mit optionalem `cookcli`-Fallback. Vorteile: Null PyO3-ABI-Bindung an einzelne Python-Minor-Versionen (z. B. 3.11–3.14), einfache Nuitka-Bündelung über `assets/bin/cook2json.exe` und 100 % dieselbe Parser-Semantik (`fixed`-Mengen `=`, Sektionen, `>`-Hinweise, Timer, Utensilien). Gemäß Spec 001 serialisiert `cook2json` zusätzlich alle `errors` und `warnings` aus dem `SourceReport` als strukturiertes `diagnostics`-Array (`severity`, `line`, `col`, `message`, `snippet`) – auch im Fehlerfall als valides JSON.

### Module
* `core/cooklang_core/models.py` – Stabile Python-Dataclasses (`Recipe`, `ParseDiagnostic`, `Nutrition`, `Ingredient`, `Cookware`, `Timer`, `Section`, `Step`, `MenuPlan`, `ShoppingItem`, `Pantry`, `PantryItem`, `Batch`, `Milestone`).
* `core/cooklang_core/parser.py` – Wrapper um `cook2json` (`cooklang-rs`), In-Memory-Timer-Vorverarbeitung (`sek`/`Minuten`/`Std`/`d` → `s`/`min`/`h` inkl. 1-Klick-Bereinigung), `ParseDiagnostic`-Zusammenführung und Portionsskalierung (respektiert `fixed`-Mengen `=`, Einheiten-Normalisierung).
* `core/cooklang_core/frontmatter.py` – Strenger Reader/Writer für das verbindliche YAML-Format (flache Nährwerte, `rest time`, `source`, einzeilige Komma-`tags`, Round-Trip-Erhalt unbekannter YAML-Schlüssel) & zeilengenauer Hausregel-Linter gemäß `CONSTITUTION.md` §3.
* `core/cooklang_core/media.py` – Zuordnung, EXIF-korrigierte Skalierung (via `Pillow`, ohne Qt) und Umbenennung von `Rezeptname.jpg` und `Rezeptname.<n>.jpg`.
* `core/cooklang_core/menu.py` – Lesen, Schreiben und Skalieren von `.menu`-Wochenplänen.
* `core/cooklang_core/shopping.py` – Einkaufslisten-Aggregation (inkl. `g`/`kg`- & `ml`/`l`-Umrechnung), Parsing von `config/aisle.conf`, `.shopping-list` und `.shopping-checked`.
* `core/cooklang_core/pantry.py` – Lesen/Schreiben von `pantry.toml` (via `tomllib` / `tomli-w`), Ablaufdatum-Prüfung, Mindestbestand-Warnung (`low`) und Rezept-Abgleich.
* `core/cooklang_core/scheduler.py` *(Spec 002)* – Vorwärts-/Rückwärts-Terminrechner für Kurz- und Langzeit-Projekte (aus `prep time`/`cook time`/`rest time`, Timern und erkannten Langzeit-Etappen inkl. Einkaufs-Vorlaufzeit & Vergangenheits-Warnung).
* `core/cooklang_core/ics_export.py` *(Spec 002)* – Abhängigkeitsfreier RFC-5545-iCalendar-Generator (`VEVENT` + `VALARM`, Ganztages- vs. Uhrzeit-Events, 75-Oktett-Folding).
* `core/cooklang_core/batches.py` *(Spec 002)* – Lesen/Schreiben aktiver Ansätze in `batches.toml` (strikt getrennt von `pantry.toml` für 100 % CookCLI-Kompatibilität) + Übergabe fertiger Ansätze in `pantry.toml`.
* `core/cooklang_core/importer.py` *(Spec 004)* – Regelbasierter JSON-LD-/JSON-/Freitext-Konverter nach Cooklang (inkl. `@graph`, `HowToSection`, deutschem Mengen-/Bruch-Normalisierer und Einmal-Annotation gegen doppelte Einkaufslisten-Mengen).

---

## 3. Desktop-App (`desktop/` – Ableger von SchreibmaschinePY v4.4.0.0)

Statt bei Null anzufangen, wird das bewährte PySide6-Gerüst von **SchreibmaschinePY** nach dem Rosinenpick-Prinzip übernommen und gezielt entschlackt.

### Abspeck- & Umbauplan

| Bereich | Übernehmen (1:1 oder minimal angepasst) | Entfernen (Autoren-Ballast) | Neu entwickeln |
| :--- | :--- | :--- | :--- |
| **Kern** | `settings.py`, `themes.py`, `i18n.py`, `plugins.py` (**API v2.1**), Typst-Aufruf & Tool-Autodetect aus `exporter.py`, `taxolang_engine.py` *(aus SchreibmaschinePY v5.6.0.0, Spec 003)* | `djot_parser.py`, `pagination.py`, `spellchecker.py`, `completer.py`, `lexicon.py`, `timeline.py`, `sound.py`, `typography.py` | Anbindung an `core/cooklang_core/` & universeller Typst-Runner |
| **UI** | `main_window.py` (`QStackedWidget`), `command_palette.py`, `search_dialog.py`, `settings_dialog.py`, `splash.py`, `plugin_dialog.py`, `taxo_card_editor.py` *(aus SchreibmaschinePY v5.6.0.0, Spec 003)* | Typenhebel-Overlay, Normseiten, Lektorats-Panel, BibTeX-Dialoge, Lexikon, Zeitschiene, Tabelleneditor | `recipe_tree.py`, `cook_editor.py` + `cook_highlighter.py`, `recipe_header_form.py` & `sigil_dialogs.py` *(Spec 001)*, `recipe_preview.py`, `menu_planner_view.py`, `shopping_view.py`, `pantry_view.py`, `kitchen_calendar_view.py` *(Spec 002)*, `print_dialog.py` |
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

### 5.2 TaxoLang-Warenkunde-Plugin (`plugins/taxolang_warenkunde/` – Spec 003)
Läuft unverändert in **Kochmaschine Desktop** und **SchreibmaschinePY** auf Basis der gemeinsamen Bausteine `taxolang_engine.py` (3-Stufen-Fallback: PyO3 `taxolang 0.2.0` → `taxo`/`taxolang` CLI → Pure-Python) und `taxo_card_editor.py` (`TaxoCardEditor`, `TaxoProfileSchema`) aus SchreibmaschinePY v5.6.0.0:

* **Matching-Index:** Indiziert lokale `.taxo`-Dateien (`warenkunde.profile.toml`) asynchron über `ctx.run_background` und mappt alle `~Name{de}`/`~Synonym{syn}`-Einträge (case-insensitiv, normalisiert) auf `@Zutaten`.
* **Kollisionsfreie Interaktion:**
  * `register_hover_provider(...)` – Zeigt Kurzprofil (botanischer Name, `#Aroma`, `#Rauchpunkt`, `&Harmoniert`, `&Ersatz`, `&Konflikt`, `&Bestandteil`) im Editor.
  * `Strg+Klick` auf `@Zutat` (und Einfachklick in der Live-Vorschau) – Öffnet den `.taxo`-Zettel im `TaxoCardEditor` oder bietet vorbefüllte Neuanlage an (kollisionsfrei zum Doppelklick für den Syntax-Dialog aus Spec 001).
  * Erweiterungs-Slot im `@Zutat`-Dialog – Buttons für Warenkunde öffnen/anlegen, `> Rezepthinweis:` übernehmen und **Ein-Klick-`&Ersatz`-Tausch** (3 Modi: im Rezept ersetzen, als Variante speichern, sitzungsbasiert für Vorschau/Einkaufsliste).
* **Weitere Hooks:** Seitenpanel für `&Konflikt`-Hinweise, Nährwert-Assistent im Rezept-Kopf-Formular (mit transparenter Ausweisung nicht umrechenbarer Einheiten), Datenbrücke zu `templates/etiketten_a4.typ` (inkl. optional `.spice.jpg`) sowie Kochbuch-Glossar-Export für SchreibmaschinePY.

### 5.3 Web- & Freitext-Importer (`plugins/web_importer/` – Spec 004)
Baut auf `core/cooklang_core/importer.py` und dem Diagnose-Check aus Spec 001 auf (API v2.1):

* **Eingabequellen:** Asynchroner URL-Abruf (`ctx.run_background`, opt-in), lokaler Datei-Import (`.json`/`.html`/`.txt`) sowie Zwischenablage-/HTML-/Freitext-Einfügen als Offline- und Bot-Schutz-Fallback.
* **Vorschau & Medien:** Interaktiver Vorschau-Dialog mit Live-Diagnose vor dem Speichern; optionaler Titelbild-Download über `core/cooklang_core/media.py`.
* **Optionaler GLiNER-Turbo:** Gemeinsame Modell-Suchkette (`%LOCALAPPDATA%\Maschine\models\gliner\` / `~/.local/share/maschine/models/gliner/` → lesender Fallback auf SchreibmaschinePY/HuggingFace-Cache) mit striktem Lazy Loading und automatischem Entladen. Das Nuitka-Basis-Setup bleibt frei von schweren ML-Runtimes; ohne GLiNER arbeitet das Plugin nahtlos im Regel-Modus.

---

## 6. Universeller Typst-Runner & Druckvorlagen (`templates/`)

Statt separater Python-Exportklassen pro Druckformat gibt es in `desktop/` genau **einen datengetriebenen Typst-Runner**: Python serialisiert die jeweiligen Daten als JSON (über `--input` oder temporäre JSON-Datei) und übergibt sie an eine beliebige `.typ`-Vorlage. Auch Plugins können eigene `.typ`-Vorlagen registrieren.

* `templates/rezept.typ` – Schlichtes, zweispaltiges Druckblatt für Einzelrezepte (inkl. Nährwert-Leiste, `rest time`, deutscher Timer-Anzeige & Foto).
* `templates/wagenkunde.typ` – Einkaufsliste mit Checkboxen, sortiert nach `aisle.conf`.
* `templates/pantry_inventur.typ` – Bestandsliste nach Lagerort mit Ablaufdaten-Markierung.
* `templates/etiketten_a4.typ` – Parametrisierbares DIN-A4-Etikettenraster (Spalten, Zeilen, Ränder, Abstand, `start_index` für angebrochene Bögen, Ansatz-Daten *„Angesetzt am / Fertig ab“* aus Spec 002 sowie optionales Apotheker-Layout mit botanischem Namen, Familie & `.spice.jpg` aus TaxoLang).

---

## 7. Modularitäts-Leitplanken & Wiederverwendbarkeit

Um einfache Adaption für Folgeprojekte (z. B. eine spätere **TaxoLang-Desktop-App**) zu ermöglichen, ohne in die „Framework-Falle“ zu geraten, gelten fünf pragmatische Leitplanken:

1. **Strenge Grenze zwischen `core/` und `desktop/` (Null Qt im Kern):** Keine Datei in `core/` darf `PySide6` importieren. Der Kern arbeitet ausschließlich mit `pathlib.Path`, Python-Dataclasses und Textdateien. Dadurch bleibt er voll testbar (`pytest`), direkt im SchreibmaschinePY-Plugin nutzbar und bei neuen Apps einfach austauschbar.
2. **Entkoppelte Ansichten über Events statt Direkt-Verdrahtung:** Die vier Hauptansichten in `desktop/` (Rezept-Editor, Wochenplaner, Wagenkunde, Pantry) kennen sich untereinander nicht direkt. Sie greifen auf `core/` zu und kommunizieren Änderungen ausschließlich über den Event-Bus der Plugin-API v2.1 (`ctx.on(...)`, z. B. `on_recipe_saved`, `on_menu_changed`, `on_pantry_changed`). Einzelne Ansichten lassen sich dadurch sauber zu-, abschalten oder in anderen Projekten weglassen.
3. **Datengetriebener Typst-Druck statt harter Export-Klassen:** Neue Druck- und Etikettenformate (z. B. andere Avery-Bögen oder künftige Herbar-Etiketten) sind reine `.typ`-Vorlagen ohne Änderungen am Python-Code.
4. **Plugin-Brücke (API v2.1) als Auslagerungs-Ventil:** Alles jenseits des täglichen Basis-Kerns (TaxoLang-Warenkunde, Nährwert-Rechner, Saisonkalender, Web-Importer, Spezial-Ansichten über `register_view_mode`) wird konsequent als Plugin über `AppContext` angedockt.
5. **Dreier-Regel statt vorzeitigem Universal-Framework:** Die aus SchreibmaschinePY übernommenen Infrastruktur-Module (`settings.py`, `themes.py`, `i18n.py`, `plugins.py`, `command_palette.py`, `splash.py`, Typst-Runner) bleiben zunächst pragmatisch im `desktop/`-Ordner. Erst bei der nächsten Desktop-App (z. B. TaxoLang) werden die tatsächlich unverändert gebliebenen Bausteine gezielt als kleines, gemeinsames Python-Paket (Werkzeugkiste statt starrem Korsett, z. B. `maschine-kit`) ausgekoppelt.
