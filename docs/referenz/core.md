# Code-Referenz: Kernlogik (`core/`)

> **Version:** `v0.2.0` | **Module:** 22 | [← Zurück zum Index](../CODE_REFERENZ.md)

UI-entkoppelte Kernmodule für Projekte, Dokumente, Export/Import, Tabellen, Typografie und Plugins.

## Inhaltsverzeichnis

- [`core/cooklang_core/__init__.py`](#corecooklang-core-init-py) (259 Z.) — `cooklang-core` — Gemeinsamer, 100 % Qt-freier Python-Kern für Kochmaschine & SchreibmaschinePY-Plugin.
- [`core/cooklang_core/batches.py`](#corecooklang-corebatchespy) (425 Z.) — Aktive Küchen-Ansätze (`batches.toml`) & Küchen-Radar-Ereignissammler (100 % Qt-frei, Spec 002).
- [`core/cooklang_core/frontmatter.py`](#corecooklang-corefrontmatterpy) (416 Z.) — Strenger YAML-Frontmatter-Reader/-Writer & Syntax-Validator gemäß CONSTITUTION.md §3.
- [`core/cooklang_core/ics_export.py`](#corecooklang-coreics-exportpy) (181 Z.) — Abhängigkeitsfreier RFC-5545-iCalendar-Export (`.ics`) für Termine & Ansätze (Spec 002).
- [`core/cooklang_core/importer.py`](#corecooklang-coreimporterpy) (2184 Z.) — Qt-freier Regel-Konverter für Web- (JSON-LD), JSON- (Tandoor/Mealie) & Freitext-Rezepte (Spec 004).
- [`core/cooklang_core/media.py`](#corecooklang-coremediapy) (124 Z.) — Bildzuordnung, EXIF-korrigierter Import & Umbenennung für `.cook`-Rezepte (100 % Qt-frei).
- [`core/cooklang_core/menu.py`](#corecooklang-coremenupy) (151 Z.) — Parser, Writer und Rezept-Auflösung für `.menu`-Wochenpläne (SPEC §2 & §3.3).
- [`core/cooklang_core/models.py`](#corecooklang-coremodelspy) (333 Z.) — Datenmodelle für `cooklang-core` (100 % Qt-frei, reine Python-Dataclasses).
- [`core/cooklang_core/pantry.py`](#corecooklang-corepantrypy) (214 Z.) — Vorratskammer (`pantry.toml`): Parser, Writer, Ablauf-Check, Mindestbestand & Rezept-Abgleich.
- [`core/cooklang_core/parser.py`](#corecooklang-coreparserpy) (832 Z.) — Cooklang-Parser & Portionsskalierung auf Basis von `cooklang-rs` (`cook2json`).
- [`core/cooklang_core/scheduler.py`](#corecooklang-coreschedulerpy) (536 Z.) — Qt-freier Vorwärts-/Rückwärts-Terminrechner für Kurz- & Langzeitrezepte (Spec 002).
- [`core/cooklang_core/shopping.py`](#corecooklang-coreshoppingpy) (347 Z.) — Einkaufsliste („Wagenkunde“): Aggregation, `config/aisle.conf`, `.shopping-list` & `.shopping-checked`.
- [`desktop/core/__init__.py`](#desktopcore-init-py) (0 Z.)
- [`desktop/core/i18n.py`](#desktopcorei18npy) (93 Z.)
- [`desktop/core/import_pipeline.py`](#desktopcoreimport-pipelinepy) (738 Z.) — Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) für TaxoLang (.taxo) & Cooklang (.cook).
- [`desktop/core/plugins.py`](#desktopcorepluginspy) (1033 Z.)
- [`desktop/core/regex_store.py`](#desktopcoreregex-storepy) (292 Z.) — Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).
- [`desktop/core/settings.py`](#desktopcoresettingspy) (520 Z.)
- [`desktop/core/taxolang_engine.py`](#desktopcoretaxolang-enginepy) (731 Z.) — TaxoLang-Engine (`core/taxolang_engine.py`) für TaxoLang v0.2.0.
- [`desktop/core/themes.py`](#desktopcorethemespy) (468 Z.)
- [`desktop/core/typst_params.py`](#desktopcoretypst-paramspy) (377 Z.) — Deklarativer Typst-Rückkanal-Parser (// @param ...).
- [`desktop/core/typst_runner.py`](#desktopcoretypst-runnerpy) (116 Z.)

---

## `core/cooklang_core/__init__.py`

`cooklang-core` — Gemeinsamer, 100 % Qt-freier Python-Kern für Kochmaschine & SchreibmaschinePY-Plugin.

---

## `core/cooklang_core/batches.py`

Aktive Küchen-Ansätze (`batches.toml`) & Küchen-Radar-Ereignissammler (100 % Qt-frei, Spec 002).

Speichert Ansätze strikt getrennt von `pantry.toml`, damit `pantry.toml` zu 100 % kompatibel
zu CookCLI bleibt. Erst beim expliziten Abschluss-Schritt (`transfer_batch_to_pantry`) wird
ein fertiger Ansatz als regulärer Artikel in `pantry.toml` übernommen.

### Funktionen

- **`parse_batches_toml(text: str) -> list[Batch]`** *(Z. 77)*
  > Parst eine `batches.toml`-Datei in eine Liste von `Batch`-Objekten.
- **`load_batches(path: Path | str) -> list[Batch]`** *(Z. 135)*
  > Lädt `batches.toml` (gibt eine leere Liste zurück, wenn die Datei noch nicht existiert).
- **`dump_batches_toml(batches: Sequence[Batch]) -> str`** *(Z. 143)*
  > Serialisiert aktive/abgeschlossene Ansätze als menschenlesbares TOML.
- **`save_batches(batches: Sequence[Batch], path: Path | str) -> Path`** *(Z. 184)*
  > Speichert `batches.toml` als UTF-8.
- **`create_batch_from_plan(plan: SchedulePlan, *, notes: str = '', batch_id: str = '', existing_ids: Sequence[str] = ()) -> Batch`** *(Z. 192)*
  > Wandelt einen berechneten `SchedulePlan` in ein speicherbares `Batch`-Objekt um.
- **`upsert_batch(batches_path: Path | str, batch: Batch) -> list[Batch]`** *(Z. 227)*
  > Fügt einen Ansatz in `batches.toml` ein oder aktualisiert ihn anhand seiner `id`.
- **`remove_batch(batches_path: Path | str, batch_id: str) -> list[Batch]`** *(Z. 243)*
  > Entfernt einen Ansatz anhand seiner `id` aus `batches.toml`.
- **`transfer_batch_to_pantry(batch: Batch, pantry_path: Path | str, *, location: str = 'pantry', quantity_text: str = '1', unit: str = 'Ansatz', expire: date | None = None, bought: date | None = None, batches_path: Path | str | None = None) -> PantryItem`** *(Z. 251)*
  > Übernimmt einen fertigen Ansatz als regulären Vorrat in `pantry.toml` (CookCLI-kompatibel).
- **`collect_kitchen_events(recipes_dir: Path | str, *, include_menu: bool = True, include_pantry: bool = True, include_batches: bool = True) -> list[CalendarEvent]`** *(Z. 296)*
  > Sammelt alle Küchen-Radar-Termine aus `.menu`, `pantry.toml` (`expire`) und `batches.toml`.

---

## `core/cooklang_core/frontmatter.py`

Strenger YAML-Frontmatter-Reader/-Writer & Syntax-Validator gemäß CONSTITUTION.md §3.

Regeln:
- YAML-Kopf eingeschlossen durch `---` oben und unten.
- `servings` als reine Zahl (int/float).
- Flache Nährwerte pro Portion (`calories`, `protein`, `carbohydrate`, `fat`).
- `tags` zwingend als einzeilige Komma-Liste (niemals eingerückte YAML-Liste).
- Keine Markdown-Überschriften (`###`), kein `**fett**` / `*kursiv*`, keine Dezimalkommas in `{...}`,
  Timer nach `%` nur `s`, `min`, `h`, keine `cooklang-rs`-Sonderzeichen `@-`, `@+`, `@&`, `|`.

### Funktionen

- **`_mask_comments(text: str) -> str`** *(Z. 52)*
  > Ersetzt Cooklang-Kommentare zeilen- und spaltentreu durch Leerzeichen.
- **`_offset_to_line_col(text: str, offset: int) -> tuple[int, int]`** *(Z. 62)*
  > Berechnet 1-basierte Zeile und Spalte für einen Zeichen-Offset.
- **`split_frontmatter_detailed(text: str) -> tuple[dict[str, Any], str, int]`** *(Z. 71)*
  > Trennt YAML-Frontmatter vom Body und liefert zusätzlich den Zeilen-Offset des Bodys.
- **`frontmatter_line_offset(text: str) -> int`** *(Z. 93)*
  > Liefert die Anzahl der Zeilen, die das YAML-Frontmatter vor dem Body einnimmt.
- **`split_frontmatter(text: str) -> tuple[dict[str, Any], str]`** *(Z. 102)*
  > Trennt optionales YAML-Frontmatter sauber vom Cooklang-Body.
- **`parse_tags(raw: Any) -> list[str]`** *(Z. 108)*
  > Normalisiert `tags` (einzeilig kommasepariert oder Liste) in eine bereinigte Liste.
- **`format_tags(tags: Iterable[str] | str | None) -> str`** *(Z. 132)*
  > Formatiert Tags streng als einzeilige, kommaseparierte Zeichenkette.
- **`extract_nutrition(metadata: Mapping[str, Any]) -> Nutrition`** *(Z. 137)*
  > Liest die flachen Nährwert-Schlüssel aus dem Frontmatter.
- **`_format_scalar(value: Any) -> str`** *(Z. 153)*
  > Formatiert einen skalaren oder komplexen YAML-Wert sicher und verlustfrei.
- **`dump_frontmatter(metadata: Mapping[str, Any]) -> str`** *(Z. 206)*
  > Serialisiert Metadaten streng konform zu CONSTITUTION.md §3 als YAML-Frontmatter.
- **`render_cook_document(metadata: Mapping[str, Any], body: str) -> str`** *(Z. 242)*
  > Fügt regelkonformes Frontmatter und Rezept-Body sauber zu einer `.cook`-Datei zusammen.
- **`lint_cook_syntax(text: str) -> list[ParseDiagnostic]`** *(Z. 251)*
  > Prüft einen `.cook`-Quelltext zeilengenau auf Verstöße gegen CONSTITUTION.md §3.
  >
  > Liefert strukturierte `ParseDiagnostic`-Objekte (leer = vollständig konform).
- **`validate_cook_syntax(text: str) -> list[str]`** *(Z. 411)*
  > Prüft einen `.cook`-Quelltext auf Verstöße gegen CONSTITUTION.md §3.
  >
  > Liefert eine Liste deutschsprachiger Warnungen (leer = vollständig konform).

---

## `core/cooklang_core/ics_export.py`

Abhängigkeitsfreier RFC-5545-iCalendar-Export (`.ics`) für Termine & Ansätze (Spec 002).

### Funktionen

- **`escape_ics_text(text: str) -> str`** *(Z. 15)*
  > Escaped Textwerte gemäß RFC 5545 §3.3.11 (`\`, `;`, `,`, Zeilenumbrüche).
- **`fold_ics_line(line: str, *, max_octets: int = 75) -> str`** *(Z. 25)*
  > Faltet eine iCalendar-Zeile exakt auf max. 75 UTF-8-Oktette (RFC 5545 §3.1).
- **`_format_trigger_duration(minutes_before: int) -> str`** *(Z. 47)*
  > Formatiert eine Vorlauf-Erinnerung als negative RFC-5545-Dauer (`-P1D`, `-PT12H`, `-PT15M`).
- **`render_milestones_ics(title: str, milestones: Sequence[Milestone], *, recipe_ref: str = '', dtstamp: datetime | None = None) -> str`** *(Z. 82)*
  > Erzeugt eine vollständige, RFC-5545-konforme `.ics`-Datei mit CRLF & 75-Oktett-Folding.
- **`render_plan_ics(plan: SchedulePlan, *, dtstamp: datetime | None = None) -> str`** *(Z. 150)*
  > Rendert einen `SchedulePlan` als RFC-5545-konformen `.ics`-Text.
- **`render_batch_ics(batch: Batch, *, dtstamp: datetime | None = None) -> str`** *(Z. 160)*
  > Rendert einen aktiven `Batch` als RFC-5545-konformen `.ics`-Text.
- **`export_plan_ics(plan: SchedulePlan, output_path: Path | str, *, dtstamp: datetime | None = None) -> Path`** *(Z. 170)*
  > Schreibt einen `SchedulePlan` als UTF-8-`.ics`-Datei (mit CRLF) auf die Platte.

---

## `core/cooklang_core/importer.py`

Qt-freier Regel-Konverter für Web- (JSON-LD), JSON- (Tandoor/Mealie) & Freitext-Rezepte (Spec 004).

Erzeugt strikt regelkonformes Cooklang gemäß CONSTITUTION.md §3:
- YAML-Frontmatter mit `title`, `author`, `source`, `servings`, `yield`, `prep time`, `cook time`,
  `rest time`, `course`, flachen Nährwerten (`calories`, `protein`, `carbohydrate`, `fat`) und
  einzeiligen Komma-`tags`.
- Sektionen ausschließlich mit `== Abschnitt ==`.
- Dezimalzahlen mit Punkt (`1.5`), feste Mengen mit `=` (`@Öl{=1%EL}`), Leitungswasser ohne `@`,
  Timer-Einheiten nach `%` nur `s`, `min`, `h`, keine `cooklang-rs`-Sonderzeichen (`@-`, `@+`, `@&`, `|`).
- Einmal-Annotation: Jede Zutat aus der Zutatenliste wird maximal beim ersten Treffer mit Menge
  annotiert; nicht zugeordnete Zutaten landen sauber in `== Vorbereitung ==`.
- Null Qt-Abhängigkeiten und null harte ML-Abhängigkeiten (optionaler `EntitySpan`-Boost für GLiNER).

### Klassen

#### `class ParsedIngredientLine` *(dataclass)* *(Z. 34)*

Strukturierte Darstellung einer geparsten Zutatenzeile.

- **Felder:** `raw: str`, `name: str`, `quantity: float | None`, `quantity_text: str`, `unit: str`, `note: str`, `fixed: bool`, `is_tap_water: bool`

#### `class ImportSection` *(dataclass)* *(Z. 48)*

Ein Rezept-Abschnitt vor dem Rendern in Cooklang.

- **Felder:** `name: str`, `steps: list[str]`

#### `class ImportedRecipeData` *(dataclass)* *(Z. 56)*

Format-unabhängiges Zwischenmodell für importierte Rezepte.

- **Felder:** `title: str`, `author: str`, `source: str`, `servings: float | None`, `yield_text: str`, `prep_time: str`, `cook_time: str`, `rest_time: str`, `course: str`, `nutrition: dict[str, str]`, `tags: list[str]`, `ingredients: list[ParsedIngredientLine]`, `sections: list[ImportSection]`, `image_url: str`, `notes: list[str]`, `format_detected: str`

#### `class EntitySpan` *(dataclass)* *(Z. 78)*

Generische NER-Spanne (z. B. aus optionalem GLiNER-Turbo ohne ML-Abhängigkeit in core/).

- **Felder:** `start: int`, `end: int`, `text: str`, `label: str`, `score: float`

#### `class ImportResult` *(dataclass)* *(Z. 89)*

Ergebnis eines Import-Laufs inkl. fertigem Cooklang-Quelltext & Diagnose-Hinweisen.

- **Felder:** `cook_text: str`, `data: ImportedRecipeData`, `matched_ingredients: list[str]`, `unmatched_ingredients: list[str]`, `warnings: list[str]`, `used_entities: bool`

#### `class _JsonLdScriptParser(HTMLParser)` *(Z. 931)*

Sammelt alle `<script type="application/ld+json">`-Blöcke aus HTML.

- **`__init__(self) -> None`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None`**
- **`handle_data(self, data: str) -> None`**
- **`handle_endtag(self, tag: str) -> None`**

#### `class _VisibleTextParser(HTMLParser)` *(Z. 962)*

Extrahiert sichtbaren Text aus HTML (Fallback ohne JSON-LD).

- **`__init__(self) -> None`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None`**
- **`handle_endtag(self, tag: str) -> None`**
- **`handle_data(self, data: str) -> None`**

### Funktionen

- **`_clean_text(text: str) -> str`** *(Z. 524)*
  > Entfernt HTML-Reste, Markdown-Formatierungen & isolierte Tilden sauber.
- **`_sanitize_cooklang_name(name: str) -> str`** *(Z. 548)*
  > Entfernt Zeichen, die in Cooklang-`@Name{}`/`#Name{}` verboten oder fehleranfällig sind.
- **`_parse_numeric_token(raw: str) -> tuple[float | None, str]`** *(Z. 567)*
  > Parst Brüche, Unicode-Brüche, gemischte Zahlen, Bereiche & Dezimalkommas.
- **`normalize_import_unit(raw_unit: str) -> str`** *(Z. 612)*
  > Normalisiert deutsche & englische Kücheneinheiten für importierte Rezepte.
- **`parse_iso8601_duration(raw: str | float | None) -> str`** *(Z. 623)*
  > Wandelt ISO-8601-Dauern (`PT1H30M`, `PT20M`, `P1D`) oder Lesetexte in saubere Strings um.
- **`normalize_nutrition_dict(raw: Mapping[str, Any] | None) -> dict[str, str]`** *(Z. 699)*
  > Extrahiert flache Nährwerte (`calories`, `protein`, `carbohydrate`, `fat`) aus Schema.org/JSON.
- **`is_tap_water_name(name: str) -> bool`** *(Z. 721)*
  > True für reines Leitungswasser (ohne `@`), False für Spezialwasser (Rosen-/Kokos-/Mineralwasser).
- **`_is_fixed_ingredient(name: str, unit: str, note: str, raw: str, qty: float | None) -> bool`** *(Z. 731)*
  > Heuristik für nicht-skalierbare Mengen (`=`): Bratfett, Abschmeck-Salz, Prisen etc.
- **`parse_ingredient_line(line: str) -> ParsedIngredientLine`** *(Z. 753)*
  > Parst eine deutsche oder englische Zutatenzeile in ein sauberes `ParsedIngredientLine`.
- **`format_cooklang_ingredient(item: ParsedIngredientLine) -> str`** *(Z. 866)*
  > Formatiert eine Zutat streng konform zu CONSTITUTION.md §3 (Leitungswasser ohne `@`).
- **`_parse_servings_value(raw: Any) -> tuple[float | None, str]`** *(Z. 896)*
  > Liest reine Portionszahl und optionale `yield`-Angabe aus `recipeYield`.
- **`extract_jsonld_from_html(html_text: str) -> list[dict[str, Any]]`** *(Z. 1032)*
  > Extrahiert alle Schema.org-`Recipe`-Objekte (inkl. `@graph`) aus einem HTML-Dokument.
- **`_extract_schema_instructions(raw: Any) -> list[ImportSection]`** *(Z. 1100)*
  > Parst `recipeInstructions` (Strings, `HowToStep`, `HowToSection`, Mealie-Dicts).
- **`_extract_tandoor_recipe(payload: Mapping[str, Any], *, source_url: str = '') -> ImportedRecipeData`** *(Z. 1186)*
  > Liest Tandoor-JSON-Rezeptexporte (`steps[].ingredients[]`, `working_time`, `waiting_time`).
- **`extract_recipe_from_json(payload: Any, *, source_url: str = '') -> ImportedRecipeData`** *(Z. 1251)*
  > Extrahiert ein `ImportedRecipeData` aus Schema.org, Tandoor- oder Mealie-JSON.
- **`_ingredient_match_variants(name: str) -> list[str]`** *(Z. 1363)*
  > Erzeugt deutsche Beugungs-/Plural-Varianten für ein Zutaten-Matching.
- **`_occupied_mask(text: str) -> list[bool]`** *(Z. 1416)*
  > Markiert Positionen, die bereits innerhalb von Cooklang-Tokens liegen.
- **`_apply_replacements(text: str, replacements: list[tuple[int, int, str]]) -> str`** *(Z. 1436)*
  > Wendet nicht-überlappende Ersetzungen von hinten nach vorne an.
- **`_annotate_step_text(step_text: str, ingredients: Sequence[ParsedIngredientLine], matched_indices: set[int], seen_cookware: set[str], *, entities: Sequence[EntitySpan] | None = None) -> str`** *(Z. 1561)*
  > Annotiert einen Zubereitungsschritt mit Einmal-Zutaten, Utensilien & Timern.
- **`render_imported_recipe(data: ImportedRecipeData, *, entities_by_step: dict[int, list[EntitySpan]] | None = None) -> ImportResult`** *(Z. 1662)*
  > Rendert ein `ImportedRecipeData` in eine regelkonforme `.cook`-Datei (inkl. Einmal-Annotation).
- **`_annotate_inline_plaintext_line(line: str, *, seen_cookware: set[str], entities: Sequence[EntitySpan] | None = None) -> str`** *(Z. 1762)*
  > Heuristik für reinen Fließtext ohne getrennte Zutatenliste (inkl. optionaler NER-Spannen).
- **`_group_entities_by_line(text: str, entities: Sequence[EntitySpan] | None) -> dict[int, list[EntitySpan]]`** *(Z. 1824)*
  > Ordnet globale `EntitySpan`s (auf `text`) einzelnen Zeilen zu.
- **`import_from_plaintext(text: str, *, source_url: str = '', entities: Sequence[EntitySpan] | None = None) -> ImportResult`** *(Z. 1852)*
  > Konvertiert unstrukturierten Rezept-Freitext (E-Mail, Notiz, kopierte Webseite) nach Cooklang.
- **`import_from_json_text(json_text: str, *, source_url: str = '', entities_by_step: dict[int, list[EntitySpan]] | None = None) -> ImportResult`** *(Z. 2019)*
  > Importiert einen lokalen JSON-Export (Schema.org, Tandoor oder Mealie).
- **`import_from_html(html_text: str, *, source_url: str = '', entities_by_step: dict[int, list[EntitySpan]] | None = None, entities: Sequence[EntitySpan] | None = None) -> ImportResult`** *(Z. 2031)*
  > Importiert HTML über JSON-LD (`Recipe`, inkl. `@graph`); fällt sonst auf Freitext zurück.
- **`import_auto(raw_text: str, *, source_url: str = '', filename: str = '', entities: Sequence[EntitySpan] | None = None) -> ImportResult`** *(Z. 2060)*
  > Erkennt JSON, HTML (mit JSON-LD-Fallback) oder Freitext automatisch.
- **`suggest_cookware_and_timers(cook_source: str, *, entities: Sequence[EntitySpan] | None = None) -> tuple[str, list[str]]`** *(Z. 2091)*
  > Ergänzt in bestehendem Cooklang-Quelltext fehlende `#Utensilien{}` und `~{...%s|min|h}`.
  >
  > Frontmatter, Kommentare (`--`, `[- ... -]`), Sektionen (`== ... ==`), Hinweise (`> ...`)
  > sowie bereits annotierte Tokens bleiben unangetastet.

---

## `core/cooklang_core/media.py`

Bildzuordnung, EXIF-korrigierter Import & Umbenennung für `.cook`-Rezepte (100 % Qt-frei).

Konvention (CONSTITUTION.md §3):
- Titelbild: `Rezeptname.<ext>` im selben Ordner wie `Rezeptname.cook`
- Schrittbilder: `Rezeptname.<n>.<ext>` (z. B. `Linseneintopf.1.jpg`, `Linseneintopf.2.jpg`)
- Unterstützte Formate beim Lesen: `.jpg`, `.jpeg`, `.png`, `.webp`
- Normierte Ablage beim Import: `.jpg` (RGB, EXIF-orientiert, max. Kantenlänge konfigurierbar)

### Funktionen

- **`find_recipe_images(cook_path: Path | str) -> RecipeMedia`** *(Z. 23)*
  > Sucht Titelbild (`Rezeptname.<ext>`) und Schrittbilder (`Rezeptname.<n>.<ext>`) neben der `.cook`-Datei.
- **`next_step_image_number(cook_path: Path | str) -> int`** *(Z. 58)*
  > Bestimmt die nächste freie Schrittbild-Nummer (`Rezeptname.<n>.jpg`).
- **`import_recipe_image(source_image: Path | str, cook_path: Path | str, *, step_number: int | None = None, max_size: int = 1600, quality: int = 88) -> Path`** *(Z. 64)*
  > Skaliert ein Foto (inkl. EXIF-Drehung) und speichert es normiert als `Rezeptname[.n].jpg`.
- **`rename_recipe_media(old_cook_path: Path | str, new_cook_path: Path | str) -> list[tuple[Path, Path]]`** *(Z. 103)*
  > Verschiebt/benennt alle zugehörigen Bilder mit, wenn eine `.cook`-Datei verschoben/umbenannt wird.

---

## `core/cooklang_core/menu.py`

Parser, Writer und Rezept-Auflösung für `.menu`-Wochenpläne (SPEC §2 & §3.3).

Standardformat:
    == Montag (2026-12-07) ==

    @./Hauptgerichte/Linseneintopf.cook{4%servings}

### Funktionen

- **`parse_menu_text(text: str, *, base_dir: Path | str | None = None, path: Path | None = None) -> MenuPlan`** *(Z. 38)*
  > Parst den Inhalt einer `.menu`-Datei in ein strukturiertes `MenuPlan`-Modell.
- **`load_menu(path: Path | str, *, base_dir: Path | str | None = None) -> MenuPlan`** *(Z. 84)*
  > Lädt eine `.menu`-Datei von der Platte.
- **`dump_menu(plan: MenuPlan) -> str`** *(Z. 103)*
  > Serialisiert einen `MenuPlan` als standardkonforme `.menu`-Klartextdatei.
- **`save_menu(plan: MenuPlan, path: Path | str) -> Path`** *(Z. 116)*
  > Schreibt einen `MenuPlan` als UTF-8-Datei (`.menu`).
- **`resolve_menu_recipes(plan: MenuPlan, *, recipes_root: Path | str | None = None, binary_path: Path | str | None = None, skip_missing: bool = False) -> list[Recipe]`** *(Z. 125)*
  > Lädt und skaliert alle im Wochenplan referenzierten Rezepte auf ihre geplanten Portionen.

---

## `core/cooklang_core/models.py`

Datenmodelle für `cooklang-core` (100 % Qt-frei, reine Python-Dataclasses).

### Klassen

#### `class ParseDiagnostic` *(dataclass)* *(Z. 12)*

Strukturierte Diagnose aus `cooklang-rs` (`cook2json`), Vorverarbeitung oder Hausregel-Linter.

- **Felder:** `severity: str`, `line: int`, `col: int`, `message: str`, `snippet: str`, `source: str`, `section: str`, `field_name: str`, `fixable: bool`

#### `class Nutrition` *(dataclass)* *(Z. 27)*

Flache Nährwerte pro Portion gemäß Hausstandard (CONSTITUTION §3).

- **Felder:** `calories: str`, `protein: str`, `carbohydrate: str`, `fat: str`
- **`is_empty(self) -> bool`**
- **`to_dict(self) -> dict[str, str]`**

#### `class Ingredient` *(dataclass)* *(Z. 52)*

Eine geparste (und ggf. skalierte) Zutat aus einem Cooklang-Rezept.

- **Felder:** `name: str`, `quantity: float | None`, `quantity_text: str`, `unit: str`, `note: str`, `fixed: bool`

#### `class Cookware` *(dataclass)* *(Z. 64)*

Ein geparstes Küchenutensil (`#Topf{}`).

- **Felder:** `name: str`, `quantity: float | None`, `quantity_text: str`, `note: str`

#### `class Timer` *(dataclass)* *(Z. 74)*

Ein geparster Küchentimer (`~Köcheln{20%min}`).

- **Felder:** `name: str`, `quantity: float | None`, `quantity_text: str`, `unit: str`

#### `class StepToken` *(dataclass)* *(Z. 84)*

Einzelnes Token innerhalb eines Zubereitungsschritts oder Hinweises.

- **Felder:** `type: str`, `value: str`, `name: str`, `quantity: float | None`, `quantity_text: str`, `unit: str`, `note: str`, `fixed: bool`

#### `class Step` *(dataclass)* *(Z. 98)*

Ein Zubereitungsschritt oder ein `>`-Hinweisblock.

- **Felder:** `tokens: list[StepToken]`, `is_note: bool`
- **`plain_text(self) -> str`**
  > Rendert den Schritt als kompakten Klartext.

#### `class Section` *(dataclass)* *(Z. 125)*

Eine Cooklang-Sektion (`== Vorbereitung ==`).

- **Felder:** `name: str`, `steps: list[Step]`

#### `class Recipe` *(dataclass)* *(Z. 133)*

Vollständiges, UI-unabhängiges Rezeptmodell aus `cooklang-rs`.

- **Felder:** `title: str`, `path: Path | None`, `author: str`, `source: str`, `servings: float | None`, `base_servings: float | None`, `yield_text: str`, `prep_time: str`, `cook_time: str`, `rest_time: str`, `course: str`, `tags: list[str]`, `nutrition: Nutrition`, `metadata: dict[str, Any]`, `ingredients: list[Ingredient]`, `cookware: list[Cookware]`, `timers: list[Timer]`, `sections: list[Section]`, `notes: list[str]`, `diagnostics: list[ParseDiagnostic]`, `long_term_hints: list[str]`, `scale_factor: float`

#### `class RecipeMedia` *(dataclass)* *(Z. 161)*

Zugeordnete Bilddateien einer `.cook`-Datei (`Rezeptname.jpg`, `Rezeptname.1.jpg`, …).

- **Felder:** `cover: Path | None`, `step_images: dict[int, Path]`
- **`all_paths(self) -> list[Path]`**

#### `class MenuEntry` *(dataclass)* *(Z. 177)*

Ein geplantes Rezept innerhalb eines Wochenplan-Tages.

- **Felder:** `recipe_ref: str`, `servings: float | None`, `resolved_path: Path | None`

#### `class MenuDay` *(dataclass)* *(Z. 186)*

Eine Tages-Sektion in einer `.menu`-Datei (z. B. `== Montag (2026-12-07) ==`).

- **Felder:** `heading: str`, `date_iso: str`, `entries: list[MenuEntry]`

#### `class MenuPlan` *(dataclass)* *(Z. 195)*

Geparste `.menu`-Wochenplandatei.

- **Felder:** `days: list[MenuDay]`, `path: Path | None`

#### `class ShoppingItem` *(dataclass)* *(Z. 203)*

Aggregierter Eintrag auf der Einkaufsliste („Wagenkunde“).

- **Felder:** `name: str`, `quantity: float | None`, `quantity_text: str`, `unit: str`, `aisle: str`, `checked: bool`, `in_pantry: bool`, `sources: list[str]`

#### `class PantryItem` *(dataclass)* *(Z. 217)*

Ein Eintrag in `pantry.toml` unter einem Lagerort (`fridge`, `freezer`, `pantry`, `spices`, …).

- **Felder:** `name: str`, `location: str`, `quantity: float | None`, `quantity_text: str`, `unit: str`, `bought: date | None`, `expire: date | None`, `low: float | None`, `low_unit: str`, `low_text: str`, `raw_extra: dict[str, Any]`

#### `class Pantry` *(dataclass)* *(Z. 234)*

Vollständiger Bestand einer `pantry.toml`-Datei.

- **Felder:** `locations: dict[str, list[PantryItem]]`, `path: Path | None`
- **`all_items(self) -> list[PantryItem]`**

#### `class PantryMatchResult` *(dataclass)* *(Z. 248)*

Ergebnis des Abgleichs eines Rezepts gegen die Vorratskammer.

- **Felder:** `recipe_title: str`, `available: list[Ingredient]`, `missing: list[Ingredient]`
- **`coverage_ratio(self) -> float`**

#### `class SchedulePhase` *(dataclass)* *(Z. 264)*

Eine editierbare Zeit-Etappe eines Rezepts für den Vorwärts-/Rückwärts-Terminrechner.

- **Felder:** `title: str`, `amount: float`, `unit: str`, `notes: str`, `source: str`

#### `class Milestone` *(dataclass)* *(Z. 275)*

Ein konkret berechneter Termin-Meilenstein (für Kalender, `batches.toml` & `.ics`).

- **Felder:** `title: str`, `at: datetime`, `all_day: bool`, `kind: str`, `notes: str`, `done: bool`, `reminder_minutes_before: int | None`

#### `class SchedulePlan` *(dataclass)* *(Z. 288)*

Vollständiges Ergebnis einer Vorwärts- oder Rückwärts-Terminberechnung.

- **Felder:** `recipe_title: str`, `recipe_ref: str`, `mode: str`, `all_day: bool`, `phases: list[SchedulePhase]`, `start_at: datetime | None`, `finish_at: datetime | None`, `milestones: list[Milestone]`, `shopping_lead_days: int`, `starts_in_past: bool`, `past_warning: str`, `alternative_finish_at: datetime | None`

#### `class Batch` *(dataclass)* *(Z. 306)*

Ein aktiver oder abgeschlossener Küchen-Ansatz in `Rezepte/batches.toml`.

- **Felder:** `id: str`, `recipe: str`, `title: str`, `started: date | None`, `target_date: date | None`, `all_day: bool`, `milestones: list[Milestone]`, `notes: str`, `status: str`

#### `class CalendarEvent` *(dataclass)* *(Z. 321)*

Vereinheitlichter Termin im Küchen-Radar aus `.menu`, `pantry.toml` oder `batches.toml`.

- **Felder:** `event_date: date`, `source: str`, `title: str`, `subtitle: str`, `at: datetime | None`, `all_day: bool`, `kind: str`, `ref_path: Path | None`, `batch_id: str`, `done: bool`

---

## `core/cooklang_core/pantry.py`

Vorratskammer (`pantry.toml`): Parser, Writer, Ablauf-Check, Mindestbestand & Rezept-Abgleich.

### Funktionen

- **`_parse_pantry_qty(raw: Any) -> tuple[float | None, str, str]`** *(Z. 17)*
  > Parst CookCLI-Mengenstrings wie `"500%g"`, `"0.5%l"`, `"1%Tube"` oder reine Zahlen.
- **`parse_pantry_toml(text: str, *, path: Path | None = None) -> Pantry`** *(Z. 64)*
  > Parst den Inhalt einer `pantry.toml`-Datei in ein `Pantry`-Modell.
- **`load_pantry(path: Path | str) -> Pantry`** *(Z. 113)*
  > Lädt eine `pantry.toml`-Datei (gibt eine leere `Pantry` zurück, falls sie fehlt).
- **`dump_pantry_toml(pantry: Pantry) -> str`** *(Z. 121)*
  > Serialisiert eine `Pantry` als CookCLI-kompatibles TOML.
- **`save_pantry(pantry: Pantry, path: Path | str) -> Path`** *(Z. 150)*
  > Speichert die Vorratskammer als UTF-8 `pantry.toml`.
- **`expiring_items(pantry: Pantry, *, within_days: int = 7, today: date | None = None) -> list[PantryItem]`** *(Z. 159)*
  > Liefert alle abgelaufenen sowie innerhalb von `within_days` ablaufenden Vorräte (sortiert).
- **`is_item_low(item: PantryItem) -> bool`** *(Z. 173)*
  > Prüft einheitenbewusst, ob der Bestand eines Artikels den Mindestbestand `low` unterschreitet.
- **`low_stock_items(pantry: Pantry) -> list[PantryItem]`** *(Z. 186)*
  > Liefert alle Vorräte, die ihren konfigurierten Mindestbestand (`low`) erreicht/unterschritten haben.
- **`match_recipe_against_pantry(recipe: Recipe, pantry: Pantry) -> PantryMatchResult`** *(Z. 191)*
  > Gleicht alle eindeutigen Zutaten eines Rezepts gegen die Vorratskammer ab.

---

## `core/cooklang_core/parser.py`

Cooklang-Parser & Portionsskalierung auf Basis von `cooklang-rs` (`cook2json`).

Null Qt-Abhängigkeiten — gemeinsam nutzbar in Desktop, SchreibmaschinePY-Plugin und Tests.

### Klassen

#### `class CooklangParseError(RuntimeError)` *(Z. 166)*

Wird geworfen, wenn `cook2json` fehlt oder eine `.cook`-Datei nicht geparst werden kann.

- **`__init__(self, message: str, *, diagnostics: list[ParseDiagnostic] | None = None) -> None`**

### Funktionen

- **`format_timer_german(quantity: float | None, unit: str, *, quantity_text: str = '') -> str`** *(Z. 174)*
  > Formatiert Timer-Einheiten (`s`/`min`/`h`) auf Deutsch (inkl. `2 Tage (48 h)` ab 48 h).
- **`_format_cook_number(value: float) -> str`** *(Z. 199)*
  > Formatiert eine Zahl mit Punkt für standardkonforme Cooklang-Syntax.
- **`preprocess_cook_source(source: str) -> tuple[str, list[ParseDiagnostic], list[str]]`** *(Z. 206)*
  > Normalisiert Timer-Varianten & Dezimalkommas im Speicher vor `cook2json`.
  >
  > Liefert `(bereinigter_quelltext, warnungen, langzeit_hinweise)`.
- **`cleanup_cook_source(source: str) -> tuple[str, int]`** *(Z. 375)*
  > Bereinigt automatisch korrigierbare Syntax-Abweichungen (1-Klick „In Datei bereinigen“).
  >
  > Liefert `(bereinigter_text, anzahl_korrekturen)`.
- **`normalize_unit(unit: str | None) -> str`** *(Z. 396)*
  > Vereinheitlicht gängige Koch-Einheiten (z. B. `tbsp` → `EL`, `gramm` → `g`).
- **`parse_quantity(value: Any) -> float | None`** *(Z. 404)*
  > Parst Zahlen, Dezimal-Strings (`1.5`/`1,5`) und Brüche (`1/2`, `1 1/2`) zu float.
- **`format_quantity(value: float | None, *, decimal_comma: bool = True) -> str`** *(Z. 426)*
  > Formatiert Mengen sauber ohne Floating-Point-Artefakte.
- **`resolve_cook2json_binary(explicit_path: Path | str | None = None) -> Path | None`** *(Z. 436)*
  > Sucht das `cook2json`-Binary (Umgebung, Nuitka/Frozen, Benutzerordner, Dev-Assets, Cargo, PATH).
- **`_merge_diagnostics(parser_diags: list[ParseDiagnostic], norm_diags: list[ParseDiagnostic], lint_diags: list[ParseDiagnostic]) -> list[ParseDiagnostic]`** *(Z. 627)*
  > Führt Parser-, Normalizer- und Linter-Diagnosen dublettenfrei zusammen.
- **`parse_recipe_text(source: str, *, path: Path | None = None, target_servings: float | None = None, scale_factor: float | None = None, normalize_units: bool = True, binary_path: Path | str | None = None) -> Recipe`** *(Z. 646)*
  > Parst einen `.cook`-Quelltext über `cooklang-rs` (`cook2json`) in ein `Recipe`-Modell.
- **`parse_recipe_file(path: Path | str, *, target_servings: float | None = None, scale_factor: float | None = None, normalize_units: bool = True, binary_path: Path | str | None = None) -> Recipe`** *(Z. 771)*
  > Liest und parst eine `.cook`-Datei von der Festplatte.
- **`scale_recipe(recipe: Recipe, *, target_servings: float | None = None, scale_factor: float | None = None) -> Recipe`** *(Z. 794)*
  > Skaliert ein `Recipe` auf Wunschportionen oder Faktor — feste Mengen (`=`) bleiben unverändert!

---

## `core/cooklang_core/scheduler.py`

Qt-freier Vorwärts-/Rückwärts-Terminrechner für Kurz- & Langzeitrezepte (Spec 002).

### Funktionen

- **`normalize_schedule_unit(raw_unit: str) -> str`** *(Z. 109)*
  > Normalisiert deutsche/englische Zeiteinheiten auf `s|min|h|d|w|mo|y`.
- **`format_phase_duration_german(amount: float, unit: str) -> str`** *(Z. 115)*
  > Formatiert eine Etappendauer benutzerfreundlich auf Deutsch (z. B. `8 Wochen`, `45 Minuten`).
- **`parse_duration_text(text: str) -> tuple[float, str] | None`** *(Z. 149)*
  > Parst eine Zeitangabe wie `8 Wochen`, `1 Std. 30 Min.`, `45 min`, `6-8 Wochen` oder `über Nacht`.
- **`_add_calendar_months(dt: datetime, months: int) -> datetime`** *(Z. 194)*
  > Verschiebt ein `datetime` um ganzzahlige Kalendermonate (mit Monatsende-Klemmung).
- **`shift_datetime(dt: datetime, amount: float, unit: str, *, direction: int = 1) -> datetime`** *(Z. 203)*
  > Verschiebt `dt` exakt vorwärts (`direction=+1`) oder rückwärts (`direction=-1`).
- **`is_long_term_schedule(phases: Sequence[SchedulePhase]) -> bool`** *(Z. 236)*
  > Prüft, ob ein Ablauf ganztägig (Mehrtages-/Langzeitprojekt) geplant werden sollte.
- **`extract_metadata_phases(recipe: Recipe) -> list[SchedulePhase]`** *(Z. 247)*
  > Basis-Fallback: Erzeugt Etappen aus `prep time`, `cook time` und `rest time`.
- **`extract_recipe_phases(recipe: Recipe) -> list[SchedulePhase]`** *(Z. 276)*
  > Extrahiert Zeit-Etappen aus Rezept-Sektionen (Timer + Langzeit-Text) mit Metadaten-Fallback.
- **`build_schedule_plan(recipe_or_title: Recipe | str, *, phases: Sequence[SchedulePhase] | None = None, mode: str = 'forward', anchor: datetime | date | None = None, shopping_lead_days: int = 3, all_day: bool | None = None, now: datetime | None = None, recipe_ref: str = '', reminder_minutes_before: int | None = None) -> SchedulePlan`** *(Z. 371)*
  > Berechnet einen Vorwärts- oder Rückwärts-Terminplan inkl. Meilensteinen & Warnungen.

---

## `core/cooklang_core/shopping.py`

Einkaufsliste („Wagenkunde“): Aggregation, `config/aisle.conf`, `.shopping-list` & `.shopping-checked`.

### Klassen

#### `class AisleConfig` *(dataclass)* *(Z. 34)*

Abgebildete Supermarkt-Gänge aus `config/aisle.conf` (CookCLI-kompatibel).

- **Felder:** `aisle_order: list[str]`, `item_to_aisle: dict[str, str]`, `canonical_names: dict[str, str]`
- **`lookup(self, ingredient_name: str) -> tuple[str, str]`**
  > Liefert `(aisle, canonical_display_name)` für eine Zutat.
- **`aisle_rank(self, aisle: str) -> int`**

### Funktionen

- **`normalize_ingredient_key(name: str) -> str`** *(Z. 21)*
  > Normalisiert Zutatennamen fehlertolerant für Gruppierung, `aisle.conf` und Pantry-Abgleich.
- **`parse_aisle_conf_text(text: str) -> AisleConfig`** *(Z. 75)*
  > Parst `config/aisle.conf` (Abschnitte `[Gang]` mit Synonymzeilen `Name|Synonym`).
- **`load_aisle_conf(path: Path | str) -> AisleConfig`** *(Z. 111)*
  > Lädt eine `aisle.conf`-Datei (gibt leere Config zurück, falls sie nicht existiert).
- **`aggregate_shopping_list(recipes: Iterable[Recipe], *, aisle_config: AisleConfig | None = None, pantry: Pantry | None = None, checked: Iterable[str] | None = None, exclude_pantry: bool = False) -> list[ShoppingItem]`** *(Z. 177)*
  > Aggregiert Zutaten aus einem oder mehreren Rezepten nach `aisle.conf` und gleicht gegen Pantry ab.
- **`load_shopping_checked(path: Path | str) -> set[str]`** *(Z. 255)*
  > Liest abgehakte Einträge aus `.shopping-checked` (eine Zutat pro Zeile, normalisiert).
- **`save_shopping_checked(path: Path | str, checked_names: Iterable[str]) -> Path`** *(Z. 268)*
  > Speichert abgehakte Einträge sortiert und dublettenfrei in `.shopping-checked`.
- **`dump_shopping_list(items: Iterable[ShoppingItem]) -> str`** *(Z. 278)*
  > Formatiert eine Einkaufsliste nach Supermarkt-Gängen als menschenlesbaren UTF-8-Klartext.
- **`save_shopping_list(path: Path | str, items: Iterable[ShoppingItem]) -> Path`** *(Z. 296)*
  > Schreibt die Einkaufsliste als `.shopping-list`.
- **`load_shopping_list(path: Path | str) -> list[ShoppingItem]`** *(Z. 304)*
  > Liest eine gespeicherte `.shopping-list`-Datei wieder ein.

---

## `desktop/core/__init__.py`

---

## `desktop/core/i18n.py`

### Klassen

#### `class I18nManager` *(Z. 11)*

Schlanke JSON-Übersetzungsverwaltung mit automatischem Fallback auf Deutsch.

- **`__init__(self, i18n_dir: Path | None = None, language: str = 'de')`**
- **`reload(self) -> None`**
- **`available_languages(self) -> list[tuple[str, str]]`**
  > Gibt [(code, anzeigename), ...] zurück.
- **`set_language(self, language: str) -> None`**
- **`tr(self, key: str, **kwargs) -> str`**

### Funktionen

- **`init_i18n(language: str = 'de') -> I18nManager`** *(Z. 78)*
- **`set_language(language: str) -> None`** *(Z. 84)*
- **`available_languages() -> list[tuple[str, str]]`** *(Z. 88)*
- **`tr(key: str, **kwargs) -> str`** *(Z. 92)*

---

## `desktop/core/import_pipeline.py`

Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) für TaxoLang (.taxo) & Cooklang (.cook).

Architektur (Spec 005, Phase 4):
1. Extraktion: Externe MIT-Binaries (`taxolang.exe` / `taxo.exe`, `cook2json.exe`)
   werden per `subprocess.run(..., creationflags=CREATE_NO_WINDOW)` aufgerufen und
   liefern strukturiertes JSON auf `stdout`.
2. Aufbereitung (Python):
   - TaxoLang: Aufbereitung von `meta`, `sections`, `aliases`, `attributes`, `relations`.
   - Cooklang: Portionsskalierung, Einheiten-Vereinheitlichung sowie optionaler Abgleich
     gegen einen Warenkunde-JSON-Index (inkl. normalisiertem Alias-/Synonym-Matching).
3. Rendering (Jinja2):
   - Rendert das aufbereitete JSON über Templates aus `assets/import_templates/<format>/`
     mit Vorrang für Benutzer-Vorlagen aus `get_user_data_dir() / "import_templates/<format>/"`.

### Klassen

#### `class ImportPipelineError(RuntimeError)` *(Z. 46)*

Fehler bei der JSON-Extraktion, Aufbereitung oder dem Template-Rendering.


#### `class TemplateEntry` *(dataclass)* *(Z. 51)*

- **Felder:** `name: str`, `path: Path`, `is_user_override: bool`

#### `class WarenkundeIndex` *(Z. 547)*

Schneller Synonym-/Alias-Index aus TaxoLang-Warenkunde-JSON-Daten.

- **`__init__(self, entries: list[dict[str, Any]] | None = None)`**
- **`add_entry(self, entry: dict[str, Any]) -> None`**
- **`from_json_file(cls, json_path: Path) -> 'WarenkundeIndex'`**
- **`match(self, ingredient_name: str) -> dict[str, Any] | None`**

### Funktionen

- **`get_user_bin_dir() -> Path`** *(Z. 57)*
- **`get_user_import_templates_dir() -> Path`** *(Z. 61)*
- **`resolve_import_binary(tool_key: str) -> Path | None`** *(Z. 68)*
  > Sucht das passende MIT-CLI-Binary für `'taxolang'` oder `'cooklang'`.
- **`extract_taxolang_json(taxo_path: Path, *, profile_path: Path | None = None, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 143)*
  > Parst eine `.taxo`-Datei über `taxolang.exe` / `taxo.exe` und liefert das JSON-Dict.
- **`extract_cooklang_json(cook_path: Path, *, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 170)*
  > Parst eine `.cook`-Datei über `cook2json.exe` und liefert das JSON-Dict.
- **`prepare_taxolang_context(data: dict[str, Any], *, source_name: str = '') -> dict[str, Any]`** *(Z. 222)*
  > Bereitet rohes TaxoLang-JSON komfortabel für Djot-Jinja2-Templates auf.
- **`normalize_unit(unit: str | None) -> str`** *(Z. 369)*
  > Vereinheitlicht gängige Koch-Einheiten (z. B. `tbsp` → `EL`, `gramm` → `g`).
- **`parse_quantity(value: Any) -> float | None`** *(Z. 377)*
  > Parst Zahlen, Dezimal-Strings (`1,5` / `1.5`) und Brüche (`1/2`, `1 1/2`) zu float.
- **`format_quantity(value: float | None, *, decimal_comma: bool = True) -> str`** *(Z. 399)*
  > Formatiert skalierte Mengen sauber ohne Floating-Point-Artefakte.
- **`extract_base_servings(metadata: dict[str, Any]) -> float | None`** *(Z. 410)*
  > Liest die Ausgangs-Portionenzahl aus Cooklang-Metadaten (`servings` / `portionen`).
- **`scale_cooklang_recipe(data: dict[str, Any], *, target_servings: float | None = None, scale_factor: float | None = None, normalize_units: bool = True, source_name: str = '') -> dict[str, Any]`** *(Z. 451)*
  > Skaliert ein Cooklang-JSON-Rezept auf Wunschportionen und vereinheitlicht Einheiten.
- **`normalize_term(term: str) -> str`** *(Z. 530)*
  > Normalisiert einen Zutatennamen für fehlertolerantes Alias-/Synonym-Matching.
- **`enrich_cooklang_with_warenkunde(recipe: dict[str, Any], index: WarenkundeIndex | None) -> dict[str, Any]`** *(Z. 639)*
  > Gleicht alle Zutaten gegen den Warenkunde-Index ab und hängt Treffer an.
- **`list_import_templates(fmt: str, *, builtin_dir: Path | None = None, user_dir: Path | None = None) -> list[TemplateEntry]`** *(Z. 671)*
  > Listet alle Jinja2-Templates für `'taxolang'` oder `'cooklang'` (User-Overrides gewinnen).
- **`escape_djot_inline(value: Any) -> str`** *(Z. 696)*
  > Escapet Djot-Steuerzeichen (z. B. '*' bei Rote-Liste-Status '*') in rohen Datenwerten.
- **`render_import_template(fmt: str, template_name: str, context: dict[str, Any], *, builtin_dir: Path | None = None, user_dir: Path | None = None) -> str`** *(Z. 702)*
  > Rendert den aufbereiteten JSON-Kontext per Jinja2 zu sauberem Djot.

---

## `desktop/core/plugins.py`

### Klassen

#### `class _BackgroundWorker(QThread)` *(Z. 70)*

Zentraler Hintergrund-Thread für Plugin-Aufgaben (Netzwerk, CLI-Tools, KI).

- **`__init__(self, fn: Callable[[], Any], parent = None) -> None`**
- **`run(self) -> None`**

#### `class PluginCommand` *(dataclass)* *(Z. 89)*

- **Felder:** `plugin_id: str`, `title: str`, `callback: Callable[[], Any]`, `shortcut: str`, `keywords: str`, `menu_label: str | None`, `category: str`

#### `class PluginInfo` *(dataclass)* *(Z. 100)*

- **Felder:** `plugin_id: str`, `name: str`, `version: str`, `description: str`, `category: str`, `admin_only: bool`, `modes: list[str]`, `path: Path | None`, `error: str | None`, `enabled: bool`, `hidden_reason: str`

#### `class AppContext` *(Z. 114)*

Offizielle Schnittstelle (API v2.1), die jedes Plugin in register(ctx) erhält.

- **`__init__(self, manager: PluginManager, plugin_id: str, category: str = 'Sonstiges')`**
- **`window(self)`**
- **`editor(self)`**
- **`analyzer(self)`**
  > Liefert den DocumentAnalyzer des Editors (oder None).
- **`project(self)`**
- **`current_doc(self)`**
- **`theme(self)`**
  > Liefert das aktuell aktive Theme-Objekt.
- **`is_admin(self) -> bool`**
  > True zuhause (unverwaltet) oder im Büro mit --admin; False im gesperrten Büro-Normalbetrieb.
- **`app_mode(self) -> str`**
  > Aktiver Anwendungsmodus: 'publication' oder 'office'.
- **`data_dir(self) -> Path`**
  > Beschreibbarer Datenordner für größere Plugin-Daten (z. B. Modelle, Caches).
- **`bib_path(self) -> Path | None`**
- **`lexicon(self)`**
- **`timeline(self)`**
  > Liefert die ProjectTimeline (zeitschiene.yaml) des aktuellen Projekts, falls offen.
- **`regex_store(self)`**
  > Liefert den gemeinsamen Regex-Verlauf & Favoriten-Speicher (regex_patterns.json).
- **`add_command(self, title: str, callback: Callable[[], Any], shortcut: str = '', keywords: str = '', menu_label: str | None = None, category: str | None = None) -> None`**
  > Registriert einen Befehl für Plugins-Menü, Befehlspalette (Strg+P) und optional Shortcut.
- **`get_all_commands(self) -> list[dict[str, str]]`**
  > Liefert alle Kern- und Plugin-Befehle inkl. Shortcuts (z. B. für Shortcut-Spickzettel).
- **`add_context_menu_hook(self, hook_fn: Callable[[Any, Any], None]) -> None`**
  > Hängt eine Funktion hook_fn(menu, editor) ins Rechtsklick-Menü des Editors ein.
- **`on(self, event_name: str, callback: Callable[..., Any]) -> None`**
  > Abonniert App-Events: on_project_opened, on_document_opened, on_document_saved,
  > on_text_changed_debounced, on_export_options, on_after_export, on_theme_changed.
- **`emit(self, event_name: str, *args: Any, **kwargs: Any) -> None`**
  > Sendet ein Event über den Plugin-Event-Bus (auch für eigene Plugin-Events).
- **`register_service(self, name: str, service: Any) -> None`**
  > Registriert einen benannten Service für andere Plugins (z. B. 'warenkunde').
- **`get_service(self, name: str, default: Any = None) -> Any`**
  > Liefert einen von einem anderen Plugin registrierten Service oder default.
- **`on_unload(self, callback: Callable[[], Any]) -> None`**
  > Registriert eine Aufräumfunktion (wird beim Deaktivieren/Neuladen und Beenden aufgerufen).
- **`register_theme(self, theme) -> None`**
  > Registriert ein zusätzliches Theme-Objekt und aktualisiert die Theme-Auswahl.
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None`**
  > Registriert eine eigene 60-FPS-Zeichenroutine für theme.typebar_style (z. B. 'daisywheel').
- **`register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None`**
  > Registriert einen Bearbeitungs-Handler für Djot-Elemente ('image', 'citation', 'footnote', ...).
- **`register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None`**
  > Registriert einen Hover-Tooltip-Provider (liefert HTML/Text) für ein Djot-Element (z. B. 'citation', 'div:rezept').
- **`register_capsule_provider(self, div_class: str, *, label_fn: Callable[[str, Any], tuple[str, str]] | None = None, icon: str = '◆') -> None`**
  > Registriert eine ::: <div_class>-Klasse für automatisches Kapsel-Folding im Editor (z. B. 'einblendung', 'rezept').
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None`**
  > Wandelt Plugin-Blöcke (z. B. ::: rezept) vor Pandoc in Djot oder Raw-Typst um.
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None`**
  > Bereinigt oder transformiert Djot-Text direkt nach Import oder bereinigtem Einfügen.
- **`register_metadata_schema(self, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
  > Registriert ein Zusatz-Metadaten-Schema für den YAML-Kopf im linken Projektpanel.
- **`add_bib_entry(self, entry_type: str, key: str, fields: dict[str, str], bib_path: Path | None = None) -> tuple[bool, str]`**
  > Schreibt einen BibTeX-Eintrag dublettensicher in literatur.bib.
- **`register_view_mode(self, mode_id: str, label: str, widget, shortcut: str = '', on_activate: Callable[[], Any] | None = None) -> None`**
  > Registriert eine alternative Hauptansicht im mittleren QStackedWidget (z. B. Papier-Vorschau).
- **`switch_view_mode(self, mode_id: str = 'editor') -> None`**
  > Wechselt die mittlere Hauptansicht (z. B. zurück auf 'editor' oder auf ein Plugin-View).
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
  > Fügt einen eigenen Tab links ('left') oder rechts ('right') ein (wird beim Neuladen abgeräumt).
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str = '')`**
  > Hängt einen Button an ein Seitenpanel ('notes', 'tools', 'view', 'project') und räumt ihn sauber ab.
- **`add_status_widget(self, widget) -> None`**
  > Fügt ein dauerhaftes Widget in die Statusleiste ein (wird beim Neuladen abgeräumt).
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> _BackgroundWorker`**
  > Führt fn() in einem sicheren QThread aus und liefert das Ergebnis an den UI-Thread zurück.
- **`render_typst(self, template: str | Path, output_pdf: str | Path, *, inputs: dict[str, Any] | None = None, data: dict[str, Any] | None = None, root_dir: str | Path | None = None, font_paths: list[Path] | None = None, cwd: str | Path | None = None)`**
  > Kompiliert eine Typst-Vorlage (optional mit JSON-Daten) über den konfigurierten Typst-Pfad.
- **`get_text(self) -> str`**
- **`get_selection(self) -> str`**
- **`insert_text(self, text: str) -> None`**
- **`replace_selection(self, text: str) -> None`**
- **`set_highlights(self, ranges: list[tuple[int, int]], color: str = '#F3E5AB') -> None`**
  > Hebt Textbereiche [(start, length), ...] farbig im Editor hervor.
- **`clear_highlights(self) -> None`**
- **`add_completer_words(self, words: list[str] | set[str]) -> None`**
  > Fügt dem Ghostwriter-Completer zusätzliche Vorschlagswörter hinzu.
- **`show_status(self, message: str, timeout_ms: int = 3500) -> None`**
- **`load_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]`**
  > Lädt globale Plugin-Einstellungen aus <user_data_dir>/plugin_configs/.
- **`save_config(self, data: dict[str, Any]) -> None`**
  > Speichert globale Plugin-Einstellungen als JSON im Benutzerordner.
- **`load_project_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]`**
  > Lädt projektbezogene Plugin-Daten unter plugins.<plugin_id> aus projekt.yaml.
- **`save_project_config(self, data: dict[str, Any]) -> bool`**
  > Speichert projektbezogene Plugin-Daten unter plugins.<plugin_id> in projekt.yaml.

#### `class PluginManager` *(Z. 575)*

Lädt .py- und .pyc-Plugins (API v2.1), verwaltet Kategorien, Pinning, Hooks & Rechte.

- **`__init__(self, window, is_admin: bool = True, app_mode: str = 'publication')`**
- **`run_unload_hooks(self) -> None`**
  > Führt alle registrierten on_unload-Callbacks sicher aus.
- **`clear_loaded(self) -> None`**
  > Entfernt alle geladenen Plugin-Befehle, Shortcuts, Events, Views, Tabs, Buttons & Hooks.
- **`register_command(self, cmd: PluginCommand) -> None`**
- **`register_event(self, event_name: str, callback: Callable[..., Any]) -> None`**
- **`register_unload_hook(self, callback: Callable[[], Any]) -> None`**
- **`register_theme(self, theme) -> None`**
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None`**
- **`register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None`**
- **`register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None`**
- **`register_capsule_provider(self, div_class: str, *, label_fn: Callable[[str, Any], tuple[str, str]] | None = None, icon: str = '◆') -> None`**
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None`**
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None`**
- **`run_export_preprocessors(self, djot_text: str, options: Any) -> str`**
  > Führt alle registrierten Export-Preprocessoren nach Priorität aus.
- **`run_import_postprocessors(self, djot_text: str, source_kind: str = 'import') -> str`**
  > Führt alle registrierten Import-Postprocessoren nach Priorität aus.
- **`register_metadata_schema(self, plugin_id: str, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
- **`register_view_mode(self, plugin_id: str, mode_id: str, label: str, widget, shortcut: str = '', on_activate: Callable[[], Any] | None = None, category: str = 'Werkzeuge') -> None`**
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str = '') -> QPushButton | None`**
- **`add_status_widget(self, widget) -> None`**
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> _BackgroundWorker`**
- **`emit(self, event_name: str, *args, **kwargs) -> None`**
- **`register_service(self, name: str, service: Any) -> None`**
- **`get_service(self, name: str, default: Any = None) -> Any`**
- **`load_all(self, disabled_ids: set[str] | list[str] | None = None) -> None`**
  > Scannt alle Plugin-Ordner und lädt alle nicht deaktivierten .py- und .pyc-Plugins.
- **`populate_menu(self, menu, on_manage: Callable[[], Any] | None = None, pinned_ids: list[str] | None = None) -> None`**
  > Füllt das Top-Level-Menü 'Plugins' mit Schnellzugriff (Pinning) und Kategorie-Untermenüs.

### Funktionen

- **`get_plugin_dirs() -> list[Path]`** *(Z. 48)*
  > Liefert alle Plugin-Suchordner (Monorepo-`plugins/`, App-`plugins/` & Benutzerordner).

---

## `desktop/core/regex_store.py`

Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).

Schlankes Standardbibliothek-Modul für persistente Such-/Ersetzungsmuster
(inkl. $1/$2-Gruppen), direkt wiederverwendbar in SchreibmaschinePY,
Kochmaschine, TaxoLang-Editor und Screenmaschine.

Standard-Ablage:
    get_user_data_dir() / "regex_patterns.json" (automatisch Portable-sicher)

### Klassen

#### `class RegexHistoryEntry` *(dataclass)* *(Z. 55)*

Ein automatisch gemerkter Such-/Ersetzungs-Eintrag im Verlauf.

- **Felder:** `find: str`, `replace: str`, `regex: bool`, `case_sensitive: bool`
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexHistoryEntry | None`**

#### `class RegexFavorite` *(dataclass)* *(Z. 87)*

Ein benannter, dauerhaft gespeicherter Such-/Ersetzungs-Favorit.

- **Felder:** `name: str`, `find: str`, `replace: str`, `description: str`, `regex: bool`, `case_sensitive: bool`
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexFavorite | None`**

#### `class RegexPatternStore` *(Z. 125)*

Verwaltet Suchverlauf (max. 20) und benannte Regex-Favoriten als JSON.

- **`__init__(self, path: Path | str | None = None, *, max_history: int = DEFAULT_MAX_HISTORY) -> None`**
- **`load(self) -> RegexPatternStore`**
  > Lädt Verlauf und Favoriten fehlertolerant von der Platte.
- **`save(self) -> Path`**
  > Schreibt den aktuellen Stand als menschenlesbares UTF-8-JSON.
- **`list_history(self) -> list[RegexHistoryEntry]`**
- **`add_history(self, find: str, replace: str = '', *, regex: bool = False, case_sensitive: bool = False) -> RegexHistoryEntry | None`**
  > Merkt ein Muster ganz oben im Verlauf (dublettenfrei, max. `max_history`).
- **`clear_history(self) -> None`**
- **`list_favorites(self) -> list[RegexFavorite]`**
- **`get_favorite(self, name: str) -> RegexFavorite | None`**
- **`upsert_favorite(self, name: str, find: str, replace: str = '', *, description: str = '', regex: bool = True, case_sensitive: bool = False) -> RegexFavorite`**
  > Legt einen benannten Favoriten an oder aktualisiert einen bestehenden (Name case-insensitive).
- **`delete_favorite(self, name: str) -> bool`**
  > Löscht einen benannten Favoriten und gibt True zurück, falls er existierte.

### Funktionen

- **`translate_dollar_replacement(replacement: str) -> str`** *(Z. 28)*
  > Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \1.
- **`default_regex_store_path() -> Path`** *(Z. 40)*
  > Liefert den Portable-sicheren Standardpfad für regex_patterns.json.

---

## `desktop/core/settings.py`

### Klassen

#### `class AppSettings` *(dataclass)* *(Z. 336)*

Globale Programmeinstellungen (gespeichert in settings.json).

- **Felder:** `ui_language: str`, `default_project_language: str`, `theme: str`, `show_menubar: bool`, `recipes_dir: str`, `tool_paths: dict[str, str]`, `language_dicts: dict[str, str]`, `normseite: dict[str, int]`, `export_defaults: dict[str, Any]`, `recent_glyphs: list[str]`, `recent_files: list[str]`, `recent_projects: list[str]`, `disabled_plugins: list[str]`, `pinned_plugins: list[str]`
- **`add_recent_file(self, path: Path | str, limit: int = 5) -> None`**
  > Merkt eine zuletzt geöffnete Datei (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_file(self, path: Path | str) -> None`**
- **`clear_recent_files(self) -> None`**
- **`add_recent_project(self, path: Path | str, limit: int = 5) -> None`**
  > Merkt einen zuletzt geöffneten Projektordner (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_project(self, path: Path | str) -> None`**
- **`clear_recent_projects(self) -> None`**
- **`auto_detect_missing_tools(self, verify_existing: bool = True) -> bool`**
  > Füllt leere oder defekte Programmpfade automatisch mit funktionierenden Binaries.
  > Bei verify_existing=False (Programmstart) werden bestehende Dateipfade ohne Subprozess akzeptiert.
- **`available_tools(self) -> dict[str, bool]`**
  > Liefert den Verfügbarkeitsstatus aller Export-/Import-Werkzeuge.
- **`to_dict(self) -> dict[str, Any]`**
- **`load(cls, path: Path | None = None) -> AppSettings`**
- **`save(self, path: Path | None = None) -> None`**

### Funktionen

- **`normalize_export_defaults(raw: dict[str, Any] | None, *, partial: bool = False) -> dict[str, Any]`** *(Z. 47)*
  > Normalisiert und validiert ein Export-Defaults-Dictionary defensiv gegen fehlende
  > oder ungültige Werte.
  > - partial=False: liefert immer alle Schlüssel mit sicheren Fallbacks (für settings.json).
  > - partial=True: liefert nur explizit gesetzte, gültige Überschreibungen (für projekt.yaml).
- **`get_app_base_dir() -> Path`** *(Z. 130)*
  > Liefert das Programmverzeichnis – sowohl im Dev-Modus als auch unter Nuitka (--standalone).
- **`get_user_data_dir() -> Path`** *(Z. 137)*
  > Liefert den beschreibbaren Benutzer-Datenordner (%APPDATA%\<APP_NAME>).
  > Liegt eine Datei 'portable.flag' im Programmordner, wird portabel dort gespeichert.
- **`get_default_documents_dir() -> Path`** *(Z. 152)*
  > Liefert den echten Dokumente-Ordner des Benutzers (auch bei verschobenen
  > Windows-Bibliotheken wie D:\Users\...\Dokumente oder OneDrive).
  > Fällt defensiv auf ~/Documents bzw. das Home-Verzeichnis zurück.
- **`_is_working_executable(exe_path: str) -> bool`** *(Z. 206)*
  > Prüft einmalig (gecacht), ob eine ausführbare Datei wirklich startet (--version -> Exit 0).
- **`_iter_tool_candidates(tool_key: str) -> list[str]`** *(Z. 229)*
  > Sammelt alle möglichen Fundorte (kompletter PATH + typische Windows-Installationsordner).
- **`detect_tool_path(tool_key: str) -> str`** *(Z. 274)*
  > Sucht externe Programme (Pandoc, Typst, LaTeX) und überspringt defekte Shims.
- **`is_tool_available(path_str: str) -> bool`** *(Z. 282)*
  > Prüft, ob ein konfigurierter Programmpfad existiert und tatsächlich ausführbar ist.
- **`get_dict_dirs() -> list[Path]`** *(Z. 296)*
  > Liefert alle Suchordner für Hunspell-Wörterbücher (.dic/.aff):
  > zuerst das Benutzerverzeichnis (%APPDATA%\KochmaschinePY\dicts),
  > danach assets/dicts im Programmverzeichnis (Nuitka- & Portable-sicher).
- **`list_installed_dicts(dicts_dir: Path | None = None) -> list[str]`** *(Z. 313)*
  > Listet alle vorhandenen Hunspell-Wörterbücher (.dic + .aff) aus Benutzer- und App-Ordner auf.
- **`_norm_path_key(path_str: str) -> str`** *(Z. 326)*
  > Normalisiert einen Pfad für dublettenfreie Vergleiche (unter Windows case-insensitive).

---

## `desktop/core/taxolang_engine.py`

TaxoLang-Engine (`core/taxolang_engine.py`) für TaxoLang v0.2.0.

Kapselt das optionale native Rust/PyO3-Modul `taxolang` (bevorzugt, kein
Subprozess-Overhead) mit vollständigem, transparentem Fallback auf das
MIT-CLI-Binary `taxolang.exe` / `taxo.exe` (Verfassung Artikel 3).

Alle Funktionen liefern unabhängig vom Backend identische Python-Datenstrukturen
(`dict`, `list`, `str`) und werfen bei Problemen `TaxoLangError`.

### Klassen

#### `class TaxoLangError(RuntimeError)` *(Z. 61)*

Fehler bei TaxoLang-Parsing, Stammbaum-Erzeugung, Profil-Auflösung oder Check.


#### `class TaxoBackendInfo` *(dataclass)* *(Z. 66)*

- **Felder:** `mode: str`, `version: str`, `detail: str`, `binary_path: Path | None`, `is_v02_capable: bool`

### Funktionen

- **`is_native_available() -> bool`** *(Z. 74)*
  > Gibt `True` zurück, wenn das native PyO3-Modul `taxolang` geladen ist.
- **`resolve_taxolang_binary() -> Path | None`** *(Z. 91)*
  > Sucht das MIT-CLI-Binary `taxolang.exe` / `taxo.exe` Nuitka-sicher.
- **`get_backend_info(*, force_cli: bool = False, binary_path: Path | None = None) -> TaxoBackendInfo`** *(Z. 138)*
  > Ermittelt das aktive TaxoLang-Backend (natives PyO3-Modul bevorzugt, sonst CLI).
- **`parse_taxo_text_pure_python(raw_text: str, *, path: Path | None = None) -> dict[str, Any]`** *(Z. 242)*
  > 3. Fallback-Stufe (100 % Pure-Python): Parst `.taxo` ins identische v0.2.0-JSON-Schema.
- **`builtin_profiles(*, force_cli: bool = False, binary_path: Path | None = None) -> list[dict[str, str]]`** *(Z. 389)*
  > Liefert alle eingebetteten TaxoLang-Standardprofile (`key`, `description`).
- **`get_builtin_profile(name: str, *, force_cli: bool = False, binary_path: Path | None = None) -> str`** *(Z. 429)*
  > Liefert den TOML-Quelltext eines eingebetteten Standardprofils (`biologie`, `warenkunde`, …).
- **`resolve_profile_spec(profile_spec: str | Path | None, *, force_cli: bool = False, binary_path: Path | None = None) -> Iterator[Path | None]`** *(Z. 455)*
  > Löst eine Profilangabe in einen konkreten `.profile.toml`-Pfad (oder `None` für Auto-Kaskade) auf.
  >
  > Unterstützt:
  > - `None` / `""` / `"auto"` → `None` (TaxoLang-5-Stufen-Kaskade)
  > - `"builtin:<name>"` → schreibt das eingebettete Profil temporär als `.profile.toml` aus
  > - Pfad (`Path` oder Dateipfad-String) → prüft Existenz und liefert aufgelösten Pfad
- **`parse_file(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None, allow_python_fallback: bool = True) -> dict[str, Any]`** *(Z. 501)*
  > Parst eine einzelne `.taxo`-, `.taxo.list`- oder `.taxo.inv`-Datei (3-Stufen-Fallback).
- **`parse_directory(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None, allow_python_fallback: bool = True) -> dict[str, Any]`** *(Z. 543)*
  > Parst einen Sammlungsordner rekursiv und liefert `{"profile": ..., "documents": [...]}`.
- **`build_tree(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 587)*
  > Liefert den redundanzfreien Stammbaum-Graph (`roots`, `nodes`, `cycles`) eines Ordners.
- **`render_tree_mermaid(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> str`** *(Z. 620)*
  > Rendert den Stammbaum eines Ordners als Mermaid-Flussdiagramm (`flowchart TD`).
- **`check_directory(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 701)*
  > Validiert einen Sammlungsordner inkl. `.taxo.list` und `.taxo.inv`.

---

## `desktop/core/themes.py`

### Klassen

#### `class Theme` *(dataclass)* *(Z. 69)*

- **Felder:** `key: str`, `name: str`, `desk_bg: str`, `paper_bg: str`, `paper_border: str`, `text_fg: str`, `dim_fg: str`, `marker_fg: str`, `heading_fg: str`, `footnote_fg: str`, `comment_fg: str`, `highlight_bg: str`, `sup_sub_fg: str`, `container_fg: str`, `code_fg: str`, `code_bg: str`, `selection_bg: str`, `toolbar_bg: str`, `toolbar_border: str`, `toolbar_fg: str`, `button_hover: str`, `button_checked: str`, `insert_fg: str`, `delete_fg: str`, `spellcheck_fg: str`, `nbsp_bg: str`, `thinspace_bg: str`, `ruler_tint: str`, `ribbon_accent: str`, `typebar_style: str`, `typebar_color: str`, `font_family: str`, `chassis_image: str`, `typebar_image: str`, `paper_texture: str`, `desk_texture: str`, `splash_image: str`, `sound_key: str`, `sound_bell: str`

### Funktionen

- **`get_app_root() -> Path`** *(Z. 11)*
  > Nuitka- (--standalone) und dev-sicherer Projekt-/Programmordner.
- **`get_builtin_themes_dir() -> Path`** *(Z. 18)*
- **`get_user_themes_dir() -> Path`** *(Z. 22)*
  > Schreibbares Benutzerverzeichnis für eigene Themes (%APPDATA%\<APP_NAME>\themes bzw. portable).
- **`resolve_theme_asset(ref: str, subdirs: tuple[str, ...] = ('',)) -> Path | None`** *(Z. 38)*
  > Löst einen Dateinamen oder relativen Pfad aus einem Theme Nuitka-sicher auf.
  > Suchreihenfolge: absoluter Pfad -> Benutzer-Themes -> Projekt/assets/<subdir> -> Projektordner.
- **`_theme_from_dict(key: str, data: dict) -> Theme`** *(Z. 388)*
  > Erstellt ein Theme mit sicheren Fallbacks für fehlende oder leere Standardfelder.
- **`load_all_themes(themes_dir: Path | None = None) -> dict[str, Theme]`** *(Z. 416)*
  > Lädt Themes in der Reihenfolge:
  > 1. Eingebaute Themes
  > 2. Mitgelieferte .json-Themes aus assets/themes/
  > 3. Benutzer-Themes aus %APPDATA%\KochmaschinePY\themes\ (dürfen überschreiben)
- **`sanitize_theme_key(name: str) -> str`** *(Z. 440)*
  > Erzeugt aus einem Theme-Namen einen sicheren Dateinamen (ohne .json).
- **`save_user_theme(theme: Theme) -> Path`** *(Z. 446)*
  > Speichert ein Theme als .json im schreibbaren Benutzer-Theme-Ordner.
- **`is_user_theme(key: str) -> bool`** *(Z. 458)*
- **`delete_user_theme(key: str) -> bool`** *(Z. 462)*
  > Löscht eine Benutzer-Theme-Datei (eingebaute Themes bleiben erhalten).

---

## `desktop/core/typst_params.py`

Deklarativer Typst-Rückkanal-Parser (// @param ...).

Reines Standardbibliothek-Modul ohne GUI- oder App-Abhängigkeiten — direkt
wiederverwendbar in SchreibmaschinePY, Kochmaschine, TaxoLang-Editor und Screenmaschine.

Unterstützte Header-Syntax in .typ-Vorlagen:
    // @param <key> | <type[(args)]> | <label> [| default=<val>] [| meta=<meta_key>] [| group=<name>] [| hint=<text>]

Unterstützte Typen:
    - str
    - bool
    - int  oder int(min..max)
    - float oder float(min..max)
    - choice(a,b,c)

### Klassen

#### `class TypstParam` *(dataclass)* *(Z. 40)*

Ein aus einer .typ-Vorlage deklarativ gelesener sys.inputs-Parameter.

- **Felder:** `key: str`, `param_type: str`, `label: str`, `default: str`, `choices: tuple[str, ...]`, `min_value: float | None`, `max_value: float | None`, `meta: str`, `group: str`, `hint: str`
- **`default_as_bool(self) -> bool`**
- **`default_as_int(self, fallback: int = 0) -> int`**
- **`default_as_float(self, fallback: float = 0.0) -> float`**
- **`resolve_initial_value(self, metadata: Mapping[str, Any] | None = None) -> str`**
  > Bestimmt den Startwert für die UI: prüft zuerst eine optionale Metadaten-Zuordnung
  > (auch kommagetrennte Fallback-Schlüssel wie 'titel,title') und fällt auf `default` zurück.
- **`format_typst_input(self, value: Any) -> str`**
  > Konvertiert einen UI-/Python-Wert in das erwartete Typst-sys.inputs-Stringformat.

### Funktionen

- **`parse_typst_params_from_text(text: str, *, source: str = '<string>') -> list[TypstParam]`** *(Z. 243)*
  > Parst alle gültigen `// @param ...`-Deklarationen aus einem Typst-Quelltext.
  > Fehlerhafte Zeilen werden protokolliert und sicher übersprungen.
- **`parse_typst_params(template_path: Path | str) -> list[TypstParam]`** *(Z. 324)*
  > Liest und parst alle `// @param`-Deklarationen einer `.typ`-Vorlagendatei fehlertolerant.
- **`group_typst_params(params: Iterable[TypstParam], default_group: str = 'Allgemein') -> list[tuple[str, list[TypstParam]]]`** *(Z. 337)*
  > Gruppiert Parameter stabil in ihrer Deklarationsreihenfolge nach `group`.

---

## `desktop/core/typst_runner.py`

### Klassen

#### `class TypstError(RuntimeError)` *(Z. 15)*

Wird geworfen, wenn Typst nicht gefunden wird oder die Kompilierung fehlschlägt.


#### `class TypstResult` *(dataclass)* *(Z. 20)*

- **Felder:** `output_pdf: Path`, `warnings: str`

### Funktionen

- **`render_typst(template: Path, output_pdf: Path, *, inputs: dict[str, Any] | None = None, data: dict[str, Any] | None = None, typst_bin: str | Path | None = None, root_dir: Path | None = None, font_paths: list[Path] | None = None, cwd: Path | None = None) -> TypstResult`** *(Z. 25)*
  > Kompiliert eine Typst-Vorlage in ein PDF.
  >
  > Unterstützt sowohl klassische Key-Value-Inputs (`inputs`) als auch
  > strukturierte JSON-Daten (`data`), die Typst über `json(sys.inputs.data)`
  > einlesen kann – sicher innerhalb von `--root`.
