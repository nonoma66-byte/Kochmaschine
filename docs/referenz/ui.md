# Code-Referenz: Benutzeroberfläche (`ui/`)

> **Version:** `v0.2.0` | **Module:** 20 | [← Zurück zum Index](../CODE_REFERENZ.md)

PySide6-Fenster, Editor, Highlighter, Panels und Dialoge.

## Inhaltsverzeichnis

- [`desktop/ui/__init__.py`](#desktopui-init-py) (0 Z.)
- [`desktop/ui/command_palette.py`](#desktopuicommand-palettepy) (144 Z.)
- [`desktop/ui/cook_editor.py`](#desktopuicook-editorpy) (387 Z.) — Cooklang-Editor (`CookEditor`) mit Syntax-Highlighting, Zoom, Debounce & Plugin-Hover-Hooks.
- [`desktop/ui/cook_highlighter.py`](#desktopuicook-highlighterpy) (169 Z.) — Theme-adaptiver `QSyntaxHighlighter` für Cooklang (`.cook`) gemäß CONSTITUTION.md §3.
- [`desktop/ui/fach_import_dialog.py`](#desktopuifach-import-dialogpy) (338 Z.) — Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang (.taxo) & Cooklang (.cook).
- [`desktop/ui/hover_preview.py`](#desktopuihover-previewpy) (597 Z.) — Hover-Vorschau, Element-Erkennung & asynchroner Typst-SVG-Cache (`ui/hover_preview.py`).
- [`desktop/ui/kitchen_calendar_view.py`](#desktopuikitchen-calendar-viewpy) (1090 Z.) — Küchen-Kalender („Küchen-Radar“) & Vorwärts-/Rückwärts-Terminplaner (`ScheduleBatchDialog`).
- [`desktop/ui/main_window.py`](#desktopuimain-windowpy) (1053 Z.)
- [`desktop/ui/menu_planner_view.py`](#desktopuimenu-planner-viewpy) (587 Z.) — Visueller Wochenplaner (`MenuPlannerView`) zum Bearbeiten von `.menu`-Dateien (SPEC §3.3).
- [`desktop/ui/pantry_view.py`](#desktopuipantry-viewpy) (624 Z.) — Vorratskammer-Ansicht (`PantryView`) für `pantry.toml` (SPEC §3.3).
- [`desktop/ui/plugin_dialog.py`](#desktopuiplugin-dialogpy) (185 Z.)
- [`desktop/ui/print_dialog.py`](#desktopuiprint-dialogpy) (767 Z.) — Alltagsdruck- & Etiketten-Dialog (`PrintDialog`) auf Basis von `TypstParamsWidget` & `render_typst`.
- [`desktop/ui/recipe_header_form.py`](#desktopuirecipe-header-formpy) (468 Z.) — Kompaktes Rezept-Kopf-Formular (`RecipeHeaderForm`) nach dem Muster von `TaxoCardEditor`.
- [`desktop/ui/recipe_preview.py`](#desktopuirecipe-previewpy) (714 Z.) — Live-Rezeptvorschau (`RecipePreviewPanel`) mit Skalierung, Nährwert-Leiste, Bildern & Foto-Import.
- [`desktop/ui/recipe_tree.py`](#desktopuirecipe-treepy) (697 Z.) — Live-Ordnerbaum für `Rezepte/` (`RecipeTreePanel`) mit Suche, Filtern & Dateiverwaltung.
- [`desktop/ui/shopping_view.py`](#desktopuishopping-viewpy) (532 Z.) — Einkaufslisten-Ansicht („Wagenkunde“, `ShoppingView`) gemäß SPEC §3.3.
- [`desktop/ui/sigil_dialogs.py`](#desktopuisigil-dialogspy) (601 Z.) — Kontextabhängige In-Place-Sigil-Dialoge (Spec 001 §4 – Kapsel-Prinzip).
- [`desktop/ui/splash.py`](#desktopuisplashpy) (249 Z.)
- [`desktop/ui/taxo_card_editor.py`](#desktopuitaxo-card-editorpy) (978 Z.) — Eigenständiger, profilgesteuerter TaxoLang-Zettel-Editor (`ui/taxo_card_editor.py`).
- [`desktop/ui/typst_params_widget.py`](#desktopuitypst-params-widgetpy) (259 Z.) — Wiederverwendbares Qt-Formular-Widget für Typst-`@param`-Vorlagenfelder (`ui/typst_params_widget.py`).

---

## `desktop/ui/__init__.py`

---

## `desktop/ui/command_palette.py`

### Klassen

#### `class PaletteCommand` *(dataclass)* *(Z. 18)*

- **Felder:** `title: str`, `shortcut: str`, `callback: Callable[[], None]`, `keywords: str`

#### `class CommandPalette(QDialog)` *(Z. 25)*

Mauslose Befehlspalette (Strg+P) zum schnellen Auslösen aller App-Aktionen.

- **`__init__(self, commands: list[PaletteCommand], parent = None)`**
- **`set_commands(self, commands: list[PaletteCommand])`**
- **`keyPressEvent(self, event: QKeyEvent)`**
- **`popup_centered_on(self, parent_widget)`**

---

## `desktop/ui/cook_editor.py`

Cooklang-Editor (`CookEditor`) mit Syntax-Highlighting, Zoom, Debounce & Plugin-Hover-Hooks.

### Klassen

#### `class CookEditor(QPlainTextEdit)` *(Z. 110)*

Fokussierter `.cook`-Quelltext-Editor mit Syntax-Highlighting, Diagnose-Sprung & Sigil-Hooks.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`set_plugin_manager(self, plugin_manager: Any) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`is_dirty(self) -> bool`**
- **`set_clean_text(self, text: str) -> None`**
  > Lädt Text programmatisch ohne den Dirty-Status auszulösen.
- **`mark_saved(self) -> None`**
- **`zoom_in(self) -> None`**
- **`zoom_out(self) -> None`**
- **`reset_zoom(self) -> None`**
- **`insert_snippet(self, prefix: str, placeholder: str, suffix: str = '') -> None`**
  > Fügt ein Cooklang-Konstrukt ein oder umschließt die aktuelle Textauswahl.
- **`insert_section(self) -> None`**
- **`insert_ingredient(self) -> None`**
- **`insert_cookware(self) -> None`**
- **`insert_timer(self) -> None`**
- **`insert_note(self) -> None`**
- **`replace_span_in_block(self, block_number: int, start_col: int, end_col: int, new_text: str) -> bool`**
  > Ersetzt einen Sigil-Bereich in der angegebenen Zeile sauber in-place.
- **`jump_to_line(self, line_number: int, col: int = 1) -> None`**
  > Setzt den Cursor in eine 1-basierte Zeile/Spalte und hebt sie kurz hervor.
- **`mouseDoubleClickEvent(self, event: QMouseEvent) -> None`**
- **`mousePressEvent(self, event: QMouseEvent) -> None`**
- **`mouseMoveEvent(self, event: QMouseEvent) -> None`**
- **`leaveEvent(self, event) -> None`**

### Funktionen

- **`_split_qty_unit(raw_inner: str) -> tuple[str, str, bool]`** *(Z. 27)*
  > Zerlegt den Inhalt von `{...}` in `(quantity, unit, fixed)`.
- **`detect_cooklang_element_at(text: str, col: int) -> tuple[str, dict[str, Any]] | None`** *(Z. 43)*
  > Erkennt `@Zutat`, `#Utensil` oder `~Timer` an einer Zeilenposition (Hover & In-Place-Dialoge).

---

## `desktop/ui/cook_highlighter.py`

Theme-adaptiver `QSyntaxHighlighter` für Cooklang (`.cook`) gemäß CONSTITUTION.md §3.

### Klassen

#### `class CooklangHighlighter(QSyntaxHighlighter)` *(Z. 62)*

Syntax-Highlighting für YAML-Kopf, Sektionen, Zutaten, Utensilien, Timer & Hinweise.

- **`__init__(self, document: QTextDocument, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`highlightBlock(self, text: str) -> None`**

---

## `desktop/ui/fach_import_dialog.py`

Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang (.taxo) & Cooklang (.cook).

Nutzt die einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) und rendert
das Ergebnis über Jinja2-Templates aus `assets/import_templates/` (inkl. Benutzer-Overrides
in `%APPDATA%\SchreibmaschinePY\import_templates\`) direkt zu sauberem Djot.

### Klassen

#### `class FachImportDialog(QDialog)` *(Z. 49)*

Import-Dialog für strukturierte Fachdaten (.taxo / .cook) über JSON + Jinja2 -> Djot.

- **`__init__(self, parent = None, *, initial_dir: Path | None = None)`**
- **`current_format(self) -> str`**
- **`generate_preview(self) -> bool`**
  > Führt Extraktion, Aufbereitung und Jinja2-Rendering aus und füllt die Vorschau.

---

## `desktop/ui/hover_preview.py`

Hover-Vorschau, Element-Erkennung & asynchroner Typst-SVG-Cache (`ui/hover_preview.py`).

Ermöglicht interaktives Papier im `TypewriterEditor` auf Basis von `DocumentAnalyzer`-Spans
und erfüllt damit gemeinsam Spec 005 (Etappe 3.2) und Spec 004 (AP 1):
- Erkennt Djot-Elemente an Cursor-/Mausposition (`raw_block`, `table`, `image`, `image_row`,
  `footnote`, `citation`).
- Rendert Typst-Snippets asynchron über `typst compile --format svg` (SHA-256-Cache,
  `CREATE_NO_WINDOW`, `QSvgRenderer`).
- Zeigt Bild-Thumbnails, Fußnotentexte, BibTeX-Kurzinfos und beliebige Plugin-Hover-Provider
  in einem fokusschonenden, Theme-konformen Popup an.

### Klassen

#### `class TypstSvgPreviewCache(QObject)` *(Z. 282)*

Asynchroner, SHA-256-gecachter SVG-Renderer für Typst-Snippets (`typst compile --format svg`).

- **`__init__(self, *, typst_exe_resolver: Callable[[], str | None] | None = None, templates_dir: Path | None = None, max_entries: int = 64, parent: QObject | None = None)`**
- **`hash_snippet(snippet: str) -> str`**
- **`get_cached(self, snippet: str) -> bytes | None`**
- **`compile_sync(self, snippet: str, *, root_dir: Path | None = None) -> bytes`**
  > Kompiliert ein Typst-Snippet synchron zu SVG-Bytes (nutzbar für Tests & Worker).
- **`request_svg(self, snippet: str, *, root_dir: Path | None = None) -> tuple[str, bytes | None]`**
  > Liefert `(hash_key, cached_svg_or_None)` und startet bei Cache-Miss einen Hintergrund-Build.

#### `class HoverPreviewPopup(QFrame)` *(Z. 398)*

Fokusschonendes, Theme-konformes Hover-Popup für SVGs, Thumbnails & HTML-Tooltips.

- **`__init__(self, parent = None, theme: Theme | None = None)`**
- **`pending_svg_key(self) -> str | None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`show_html(self, html_text: str, global_pos: QPoint, *, title: str = '', hint: str = '') -> None`**
- **`show_image_file(self, img_path: Path, global_pos: QPoint, *, title: str = '', hint: str = '') -> bool`**
- **`show_svg_loading(self, svg_key: str, global_pos: QPoint, *, title: str = '', hint: str = '') -> None`**
- **`render_svg_bytes(self, svg_bytes: bytes) -> QPixmap | None`**
- **`show_svg(self, svg_bytes: bytes, global_pos: QPoint, *, title: str = '', hint: str = '') -> bool`**
- **`update_pending_svg(self, svg_key: str, svg_bytes: bytes) -> bool`**
- **`update_pending_error(self, svg_key: str, error_msg: str) -> None`**

### Funktionen

- **`find_footnote_definition_text(full_text: str, label: str) -> str | None`** *(Z. 65)*
  > Sucht den Definitionstext für eine Fußnote `[^label]: ...` im aktuellen Dokument.
- **`find_footnote_definition_pos(full_text: str, label: str) -> int | None`** *(Z. 80)*
  > Liefert den Zeichen-Offset der Fußnoten-Definition `[^label]:` (für Strg+Klick-Sprung).
- **`detect_element_at(editor, pos: int, *, capsule = None) -> tuple[str, dict[str, Any]] | None`** *(Z. 88)*
  > Erkennt das interaktive Djot-Element an einer Dokument-Position (UTF-16) oder Kapsel.
  >
  > Gibt `(element_type, info_dict)` zurück oder `None`.
- **`resolve_image_file(url: str, base_dirs: list[Path] | None = None) -> Path | None`** *(Z. 262)*
  > Löst einen relativen oder absoluten Bildpfad sicher lokal auf.

---

## `desktop/ui/kitchen_calendar_view.py`

Küchen-Kalender („Küchen-Radar“) & Vorwärts-/Rückwärts-Terminplaner (`ScheduleBatchDialog`).

Entkoppelt gemäß PLAN-Leitplanke 2: Keine Direktimporte anderer Ansichten (`menu_planner_view`,
`shopping_view`, `pantry_view`, `cook_editor`). Kommunikation läuft über Signale & Event-Bus.

### Klassen

#### `class ScheduleBatchDialog(QDialog)` *(Z. 130)*

Direkt-Workflow: Etappen anpassen → `.ics`-Export + `batches.toml` + Gläser-Etikett.

- **`__init__(self, *, recipe: Recipe | None = None, recipes_dir: Path | None = None, theme: Theme | None = None, now: datetime | None = None, parent = None) -> None`**
- **`load_recipe(self, recipe: Recipe) -> None`**
- **`collect_phases(self) -> list[SchedulePhase]`**
- **`current_plan(self) -> SchedulePlan`**
- **`recalculate(self) -> None`**
- **`export_ics(self, output_path: Path) -> Path`**
- **`save_to_batches(self) -> Batch | None`**
- **`build_label_entry(self) -> dict[str, str]`**

#### `class KitchenCalendarView(QWidget)` *(Z. 638)*

Schlankes Küchen-Radar aus `.menu`, `pantry.toml` (`expire`) und `batches.toml`.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`set_recipes_dir(self, folder: Path | None) -> None`**
- **`current_events(self) -> list[CalendarEvent]`**
- **`current_batches(self) -> list[Batch]`**
- **`refresh(self) -> None`**
- **`select_date(self, target_date: date) -> None`**
- **`open_schedule_dialog(self, recipe: Recipe | None = None) -> ScheduleBatchDialog`**
- **`transfer_batch_to_pantry_now(self, batch_id: str, *, location: str = 'pantry', quantity_text: str = '1', unit: str = 'Ansatz') -> bool`**
  > Programmatische & 1-Klick-Übernahme eines Ansatzes in `pantry.toml`.

### Funktionen

- **`build_batch_label_entry(*, title: str, started: date | None, target_date: date | None, notes: str = '') -> dict[str, str]`** *(Z. 92)*
  > Erzeugt einen Etiketten-Datensatz (*„Angesetzt am … / Fertig ab …“*) für `etiketten_a4.typ`.

---

## `desktop/ui/main_window.py`

### Klassen

#### `class MainWindow(QMainWindow)` *(Z. 70)*

Hauptfenster von Kochmaschine Desktop (PySide6 + cooklang-core + Plugin-API v2.1).

- **`__init__(self, *, on_status: Callable[[str, float | None], None] | None = None, settings: AppSettings | None = None, themes: dict[str, Theme] | None = None) -> None`**
- **`register_view_mode(self, mode_id: str, label: str, widget: QWidget, *, on_activate: Callable[[], None] | None = None) -> None`**
- **`remove_view_mode(self, mode_id: str) -> None`**
- **`switch_view_mode(self, mode_id: str) -> None`**
- **`toggle_view_mode(self, mode_id: str) -> None`**
- **`select_theme(self, theme_key: str) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`_register_core_event_bus(self) -> None`**
  > Verdrahtet die entkoppelten Ansichten ausschließlich über den Event-Bus (Leitplanke 2).
- **`open_plugin_manager(self) -> None`**
- **`_compute_assembled_source(self) -> tuple[str, int]`**
  > Liefert `(vollständiger_cook_text, body_zeilen_offset)` für Formular- und Rohtext-Modus.
- **`current_source_text(self) -> str`**
  > Liefert den vollständigen `.cook`-Quelltext (inkl. Frontmatter aus dem Formular).
- **`register_ingredient_dialog_footer(self, builder: Callable[..., QWidget | None]) -> None`**
  > Erweiterungs-Slot (Spec 001 §4): Plugins können Widgets in die `@Zutat`-Dialog-Fußzeile einhängen.
- **`_on_diagnostic_clicked(self, diag: ParseDiagnostic) -> None`**
  > Springt per Klick auf eine Diagnose exakt ins Kopffeld oder die richtige Editor-Zeile.
- **`_on_cleanup_requested(self) -> None`**
  > 1-Klick-Bereinigung automatisch korrigierbarer Timer-/Dezimal-/Tag-Abweichungen.
- **`apply_session_substitutions(self, substitutions: dict[str, str]) -> None`**
  > Aktiviert sitzungsbasierte `&Ersatz`-Tausche für Vorschau & Wagenkunde ohne Dateiänderung.
- **`open_sigil_dialog(self, etype: str, *, existing: dict | None = None) -> None`**
  > Öffnet den In-Place-Sigil-Dialog (Neu-Einfügen oder Bearbeiten per Doppelklick).
- **`move_current_recipe(self) -> None`**
  > Verschiebt das aktuell geöffnete oder im Baum markierte Rezept in einen anderen Ordner.
- **`choose_recipes_dir(self) -> None`**
- **`set_recipes_dir(self, folder: Path) -> None`**
- **`open_file_dialog(self) -> None`**
- **`open_schedule_dialog(self) -> None`**
  > Öffnet den Vorwärts-/Rückwärts-Terminplaner für das aktuelle Rezept oder frei aus dem Katalog.
- **`open_print_dialog(self, initial_mode: str | None = None, *, initial_labels: list[dict[str, str]] | None = None) -> None`**
  > Öffnet den datengetriebenen Typst-Druck- & Etiketten-Dialog.
- **`open_shopping_for_menu(self, menu_path: Path) -> None`**
- **`open_file(self, path: Path) -> None`**
- **`save_current_file(self) -> bool`**
- **`check_current_syntax(self) -> None`**
- **`toggle_menubar(self) -> None`**
- **`get_core_commands(self) -> list[PaletteCommand]`**
- **`open_command_palette(self) -> None`**
- **`closeEvent(self, event) -> None`**

---

## `desktop/ui/menu_planner_view.py`

Visueller Wochenplaner (`MenuPlannerView`) zum Bearbeiten von `.menu`-Dateien (SPEC §3.3).

Entkoppelt gemäß Leitplanke 2 (PLAN.md §7): kennt weder Editor noch Einkaufsliste direkt,
greift ausschließlich auf `cooklang_core` zu und meldet Änderungen über Signale / Event-Bus.

### Klassen

#### `class _RecipePickerDialog(QDialog)` *(Z. 91)*

Kompakter Auswahldialog zum Zuordnen eines Rezepts inkl. Portionszahl zu einem Wochentag.

- **`__init__(self, recipes_dir: Path, day_heading: str, parent = None) -> None`**
- **`selected_result(self) -> tuple[Path, float] | None`**

#### `class _DayCard(QFrame)` *(Z. 168)*

Eine Tageskarte im Wochenraster — unterstützt Klick (`+ Rezept`) und Drag & Drop von `.cook`-Dateien.

- **`__init__(self, day_index: int, day: MenuDay, recipes_dir: Path | None, parent = None) -> None`**
- **`dragEnterEvent(self, event: QDragEnterEvent) -> None`**
- **`dropEvent(self, event: QDropEvent) -> None`**

#### `class MenuPlannerView(QWidget)` *(Z. 288)*

Visuelles Wochenraster (Mo–So) zum Lesen, Bearbeiten & Speichern von `.menu`-Dateien.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`current_menu_path(self) -> Path | None`**
- **`current_plan(self) -> MenuPlan`**
- **`set_recipes_dir(self, folder: Path | str | None) -> None`**
- **`refresh_menu_list(self, select_path: Path | None = None) -> None`**
- **`load_menu_file(self, menu_path: Path) -> None`**
- **`create_new_week_plan(self, *, start_date: date | None = None) -> Path | None`**
  > Erstellt eine neue 7-Tage-`.menu`-Datei ab Montag der aktuellen/nächsten Woche.
- **`save_current_menu(self) -> bool`**
- **`add_recipe_to_day(self, day_index: int, recipe_path: Path, *, servings: float | None = None, auto_save: bool = True) -> None`**
  > Fügt ein Rezept (inkl. Ziel-Portionen) einem Tag hinzu und speichert optional sofort.
- **`remove_entry_from_day(self, day_index: int, entry_index: int, *, auto_save: bool = True) -> None`**

### Funktionen

- **`_read_recipe_meta_fast(cook_path: Path) -> tuple[str, float]`** *(Z. 55)*
  > Liest Titel & Standard-Portionen blitzschnell aus dem Frontmatter.

---

## `desktop/ui/pantry_view.py`

Vorratskammer-Ansicht (`PantryView`) für `pantry.toml` (SPEC §3.3).

Funktionen:
- Tabellarische Bestandsübersicht nach Lagerort (`fridge`, `freezer`, `pantry`, `spices`, …)
- Hervorhebung abgelaufener / bald ablaufender Artikel (`expire`) & unterschrittener Mindestbestände (`low`)
- Hinzufügen, Bearbeiten und Entfernen von Vorräten mit direkter Persistenz in `pantry.toml`
- Tab „Was kann ich kochen?“: Rezept-Abgleich aller `.cook`-Dateien gegen die Vorratskammer

### Klassen

#### `class _PantryItemDialog(QDialog)` *(Z. 79)*

Dialog zum Anlegen oder Bearbeiten eines Vorrats-Eintrags für `pantry.toml`.

- **`__init__(self, existing_locations: list[str], *, item: PantryItem | None = None, parent = None) -> None`**
- **`build_item(self) -> PantryItem`**

#### `class PantryView(QWidget)` *(Z. 191)*

Vorratskammer (`pantry.toml`) mit Bestands-Tabelle, Warnungen & „Was kann ich kochen?“.

- **`__init__(self, parent = None, *, theme: Theme | None = None, warn_days: int = 7) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`pantry(self) -> Pantry`**
- **`set_recipes_dir(self, folder: Path | str | None) -> None`**
- **`refresh(self, *, today: date | None = None) -> None`**
- **`add_or_update_item(self, new_item: PantryItem, *, replace_ref: tuple[str, str] | None = None) -> Path | None`**
  > Speichert einen neuen oder bearbeiteten Artikel direkt in `pantry.toml`.
- **`remove_item(self, location: str, name: str) -> bool`**
  > Entfernt einen Artikel aus `pantry.toml`.
- **`prompt_add_item(self) -> None`**
- **`prompt_edit_selected(self) -> None`**
- **`remove_selected_item(self) -> None`**
- **`compute_cookable_recipes(self, *, min_ratio: float = 0.0) -> list[tuple[Path, PantryMatchResult]]`**
  > Gleicht alle `.cook`-Rezepte im `Rezepte/`-Ordner gegen die Vorratskammer ab.
- **`refresh_cookable_recipes(self) -> None`**

### Funktionen

- **`location_display_name(key: str) -> str`** *(Z. 65)*

---

## `desktop/ui/plugin_dialog.py`

### Klassen

#### `class PluginManagerDialog(QDialog)` *(Z. 23)*

Aktiviert, deaktiviert und pinnt installierte Plugins nach Kategorien.

- **`__init__(self, plugins: list[PluginInfo], parent = None, pinned_ids: list[str] | None = None)`**
- **`disabled_plugin_ids(self) -> list[str]`**
- **`pinned_plugin_ids(self) -> list[str]`**

---

## `desktop/ui/print_dialog.py`

Alltagsdruck- & Etiketten-Dialog (`PrintDialog`) auf Basis von `TypstParamsWidget` & `render_typst`.

Unterstützt alle vier festen Typst-Vorlagen unter `templates/` (SPEC §3.4 & PLAN §6):
1. Einzelrezept (`rezept.typ`)
2. Einkaufsliste / Wagenkunde (`wagenkunde.typ`)
3. Vorratskammer-Bestandsliste (`pantry_inventur.typ`)
4. Gläser-Etiketten DIN A4 (`etiketten_a4.typ`) inkl. konfigurierbarem Raster & Startposition

### Klassen

#### `class PrintDialog(QDialog)` *(Z. 330)*

Einheitlicher Alltagsdruck-Dialog für Rezept, Wagenkunde, Pantry-Inventur & DIN-A4-Etiketten.

- **`__init__(self, *, recipes_dir: Path | None = None, current_recipe_path: Path | None = None, current_menu_path: Path | None = None, settings: AppSettings | None = None, warenkunde_service: Any = None, initial_mode: str = 'rezept', initial_labels: list[dict[str, str]] | None = None, theme: Theme | None = None, parent = None) -> None`**
- **`add_label_row(self, entry: dict[str, str]) -> None`**
- **`load_labels_from_pantry(self, location_filter: str = '') -> None`**
- **`append_label_from_current_recipe(self) -> None`**
- **`collect_label_rows(self) -> list[dict[str, str]]`**
- **`current_mode(self) -> str`**
- **`export_pdf(self, output_pdf: Path) -> TypstResult`**
  > Erzeugt das PDF für die aktuelle Dialog-Auswahl (direkt auch in Tests aufrufbar).

### Funktionen

- **`resolve_templates_dir() -> Path`** *(Z. 74)*
  > Findet das `templates/`-Verzeichnis (sowohl im Monorepo-Dev-Modus als auch unter Nuitka).
- **`_format_step_text_german(step) -> str`** *(Z. 86)*
  > Rendert einen Schritt für den Druck mit deutscher Timer-Darstellung.
- **`build_recipe_print_payload(recipe: Recipe, *, cover_image_name: str = '') -> dict[str, Any]`** *(Z. 103)*
  > Serialisiert ein `Recipe` für `templates/rezept.typ`.
- **`build_shopping_print_payload(items: Iterable[ShoppingItem], *, source_label: str = '', today: date | None = None) -> dict[str, Any]`** *(Z. 148)*
  > Serialisiert aggregierte Einkaufslisten-Posten nach Gängen für `templates/wagenkunde.typ`.
- **`build_pantry_print_payload(pantry: Pantry, *, warn_days: int = 7, today: date | None = None) -> dict[str, Any]`** *(Z. 174)*
  > Serialisiert `pantry.toml` für `templates/pantry_inventur.typ`.
- **`labels_from_pantry(pantry: Pantry, *, location_filter: str = '', warenkunde_service: Any = None) -> list[dict[str, str]]`** *(Z. 210)*
  > Erzeugt Etiketten-Datensätze aus `pantry.toml` (optional angereichert via Warenkunde-Service).
- **`labels_from_recipe(recipe: Recipe, *, bottled_date: date | None = None, count: int = 1) -> list[dict[str, str]]`** *(Z. 256)*
  > Erzeugt Vorrats-Etiketten für ein eingekochtes Rezept (z. B. Pesto, Marmelade).
- **`labels_from_batch(batch: Batch, *, count: int = 1) -> list[dict[str, str]]`** *(Z. 275)*
  > Erzeugt Gläser-Etiketten für einen Langzeit-Ansatz (*„Angesetzt am … · Fertig ab …“*).
- **`build_labels_print_payload(labels: list[dict[str, str]]) -> dict[str, Any]`** *(Z. 292)*
  > Serialisiert Etiketten-Einträge für `templates/etiketten_a4.typ`.
- **`compile_print_template(template_path: Path, output_pdf: Path, *, payload: dict[str, Any], params: dict[str, str] | None = None, extra_assets: list[Path] | None = None, typst_bin: str | Path | None = None) -> TypstResult`** *(Z. 297)*
  > Kompiliert eine Kochmaschine-Typst-Vorlage sicher im temporären `--root` zu PDF.

---

## `desktop/ui/recipe_header_form.py`

Kompaktes Rezept-Kopf-Formular (`RecipeHeaderForm`) nach dem Muster von `TaxoCardEditor`.

Trennt YAML-Metadaten sauber vom Cooklang-Body im Editor, bewahrt unbekannte
YAML-Schlüssel verlustfrei und bietet einen Umschalter `Formular ↔ YAML-Rohtext`
sowie einen Plugin-Slot im Bereich „Nährwerte & Details“ (z. B. Spec 003).

### Klassen

#### `class RecipeHeaderForm(QFrame)` *(Z. 71)*

Kompaktes Formular über dem `CookEditor` für das verbindliche YAML-Frontmatter.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`add_details_widget(self, widget: QWidget) -> None`**
  > Hängt ein Plugin-Widget (z. B. Nährwert-Assistent) in den Details-Bereich ein.
- **`add_nutrition_action(self, label: str, callback: Callable[[], Any], *, tooltip: str = '') -> QPushButton`**
  > Komfort-Helfer für Plugins, um eine Aktion im Nährwert-Slot einzuhängen.
- **`apply_theme(self, theme: Theme) -> None`**
- **`is_raw_mode(self) -> bool`**
- **`set_raw_mode(self, raw: bool, *, emit_signal: bool = True) -> None`**
- **`load_metadata(self, metadata: dict[str, Any]) -> None`**
  > Lädt YAML-Metadaten ins Formular und bewahrt unbekannte Schlüssel verlustfrei.
- **`to_metadata(self) -> dict[str, Any]`**
  > Liefert das vollständige Metadaten-Dict (Formularfelder + erhaltene Extra-Keys).
- **`set_rest_time(self, rest_time: str) -> None`**
  > Setzt `rest time` im Formular (z. B. aus dem `~Timer`-Dialog bei Tagen).
- **`set_nutrition_values(self, *, calories: str = '', protein: str = '', carbohydrate: str = '', fat: str = '') -> None`**
  > Übernimmt berechnete Nährwerte (z. B. vom Warenkunde-Plugin) ins Formular.
- **`highlight_field(self, field_name: str) -> None`**
  > Fokussiert und hebt ein bestimmtes Formularfeld kurz hervor (Klick auf Kopf-Diagnose).

---

## `desktop/ui/recipe_preview.py`

Live-Rezeptvorschau (`RecipePreviewPanel`) mit Skalierung, Nährwert-Leiste, Bildern & Foto-Import.

### Klassen

#### `class RecipePreviewPanel(QWidget)` *(Z. 48)*

Rechte Seitenleiste: gerenderte Rezeptvorschau, Diagnosen, Portionsskalierung, Nährwerte & Foto-Import.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`current_recipe(self) -> Recipe | None`**
- **`diagnostics(self) -> list[ParseDiagnostic]`**
- **`update_from_source(self, source: str, *, recipe_path: Path | None = None, preserve_servings: bool = False) -> None`**
  > Parst den Cooklang-Quelltext über `cooklang-core` und aktualisiert die Live-Vorschau.
- **`set_target_servings(self, servings: float) -> None`**
  > Setzt die Ziel-Portionenzahl programmatisch und skaliert sofort neu.
- **`reset_servings(self) -> None`**
- **`import_photo_from_file(self, source_image: Path, *, step_number: int | None = None) -> Path | None`**
  > Importiert ein Foto normiert als `Rezeptname.jpg` bzw. `Rezeptname.<n>.jpg`.
- **`prompt_import_photo(self, *, as_step_image: bool = False) -> Path | None`**
- **`set_session_substitutions(self, substitutions: dict[str, str]) -> None`**
  > Aktiviert/aktualisiert sitzungsbasierte `&Ersatz`-Tausche ohne Änderung der `.cook`-Datei.

---

## `desktop/ui/recipe_tree.py`

Live-Ordnerbaum für `Rezepte/` (`RecipeTreePanel`) mit Suche, Filtern & Dateiverwaltung.

### Klassen

#### `class _RecipeEntry` *(dataclass)* *(Z. 45)*

- **Felder:** `path: Path`, `title: str`, `course: str`, `tags: list[str]`, `ingredients_blob: str`, `has_cover: bool`

#### `class _DraggableRecipeTree(QTreeWidget)` *(Z. 89)*

QTreeWidget mit sauberem Drag-and-Drop von Rezepten in Unterordner oder den Hauptordner.

- **`__init__(self, get_root_dir, parent = None) -> None`**
- **`mimeData(self, items: list[QTreeWidgetItem]) -> QMimeData`**
  > Hängt lokale `.cook`-Dateipfade als URLs an, damit auch andere Ansichten (z. B. Wochenplaner) Drops annehmen.
- **`resolve_drop_dir(self, target_item: QTreeWidgetItem | None) -> Path | None`**
  > Bestimmt den Zielordner für einen Drop (Ordner, Elternordner eines Rezepts oder Hauptordner).
- **`dropEvent(self, event: QDropEvent) -> None`**

#### `class RecipeTreePanel(QWidget)` *(Z. 145)*

Linke Seitenleiste: Ordnerbaum, Suche, Tag-/Gang-Filter, `+ Rezept`, `+ Ordner`, Umbenennen/Verschieben.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`root_dir(self) -> Path | None`**
- **`set_root_dir(self, folder: Path | str | None) -> None`**
- **`refresh(self) -> None`**
  > Liest den `Rezepte/`-Ordner vollständig frisch aus dem Dateisystem ein.
- **`visible_recipe_paths(self) -> list[Path]`**
  > Liefert alle aktuell im Baum sichtbaren Rezeptpfade (nützlich für Filter & Tests).
- **`select_recipe_path(self, path: Path) -> None`**
  > Markiert ein bestimmtes Rezept im Baum.
- **`selected_recipe_path(self) -> Path | None`**
  > Liefert den Pfad des aktuell markierten Rezepts im Baum (oder None).
- **`prompt_move_selected_recipe(self) -> None`**
  > Öffnet den Verschieben-Dialog für das aktuell im Baum markierte Rezept.
- **`create_folder(self, parent_dir: Path, name: str) -> Path`**
  > Legt einen neuen Unterordner an und aktualisiert den Baum.
- **`create_recipe(self, target_dir: Path, title: str, *, author: str = '') -> Path`**
  > Erstellt ein neues, regelkonformes `.cook`-Rezept gemäß CONSTITUTION.md §3.
- **`rename_recipe(self, old_path: Path, new_stem: str) -> Path`**
  > Benennt ein `.cook`-Rezept samt zugehöriger Bilder (`Rezeptname.jpg` / `.1.jpg`) um.
- **`move_recipe(self, src_path: Path, target_dir: Path) -> Path`**
  > Verschiebt ein `.cook`-Rezept samt Bildern in einen anderen Unterordner.
- **`prompt_new_folder(self) -> None`**
- **`prompt_new_recipe(self) -> None`**

### Funktionen

- **`_index_recipe_file(cook_path: Path) -> _RecipeEntry`** *(Z. 59)*
  > Liest Titel, Gang, Tags & `@`-Zutaten blitzschnell direkt aus dem Klartext (ohne Subprozess).

---

## `desktop/ui/shopping_view.py`

Einkaufslisten-Ansicht („Wagenkunde“, `ShoppingView`) gemäß SPEC §3.3.

Generiert Einkaufslisten aus einem Wochenplan (`.menu`) oder frei ausgewählten Rezepten,
gruppiert nach `config/aisle.conf`, gleicht gegen `pantry.toml` ab und persistiert
Abhak-Status in `.shopping-checked` sowie Klartext-Export in `.shopping-list`.

### Klassen

#### `class _AisleEditorDialog(QDialog)` *(Z. 83)*

Kleiner Klartext-Editor für `config/aisle.conf`.

- **`__init__(self, aisle_path: Path, parent = None) -> None`**

#### `class ShoppingView(QWidget)` *(Z. 119)*

Wagenkunde-Ansicht: Einkaufsliste aus `.menu` oder Rezeptauswahl + `aisle.conf` + Pantry-Abgleich.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`current_items(self) -> list[ShoppingItem]`**
- **`set_recipes_dir(self, folder: Path | str | None) -> None`**
- **`select_menu_file(self, menu_path: Path) -> None`**
  > Wechselt in den Wochenplan-Modus und wählt gezielt eine `.menu`-Datei aus.
- **`refresh(self, *, preferred_menu: Path | None = None) -> None`**
- **`set_session_substitutions(self, substitutions: dict[str, str]) -> None`**
  > Aktiviert sitzungsbasierte `&Ersatz`-Tausche in-memory für die Einkaufsliste (Spec 003 Modus 3).
- **`rebuild_shopping_list(self) -> None`**
  > Berechnet die aggregierte Einkaufsliste neu und aktualisiert den Gang-Baum.
- **`clear_all_checked(self) -> None`**
- **`save_list_file(self) -> Path | None`**
- **`copy_to_clipboard(self) -> None`**
- **`edit_aisle_conf(self) -> None`**

---

## `desktop/ui/sigil_dialogs.py`

Kontextabhängige In-Place-Sigil-Dialoge (Spec 001 §4 – Kapsel-Prinzip).

Erzeugt 100 % CONSTITUTION.md-konforme Cooklang-Syntax für:
- `@Zutat` / Unterrezept (`@./...`) inkl. Plugin-Fußzeilen-Slot (z. B. Spec 003)
- `#Utensil`
- `~Timer` (Sekunden, Minuten, Stunden, Tage → `s`/`min`/`h` oder Fließtext + `rest time`)

### Klassen

#### `class IngredientSigilDialog(QDialog)` *(Z. 161)*

In-Place-Dialog für `@Zutat` und Unterrezepte (`@./...`) inkl. Plugin-Fußzeilen-Slot.

- **`__init__(self, *, initial: dict[str, Any] | None = None, recipes_dir: Path | None = None, theme: Theme | None = None, footer_builders: list[Callable[[IngredientSigilDialog], QWidget | None]] | None = None, parent = None) -> None`**
- **`current_ingredient_name(self) -> str`**
- **`render_sigil(self) -> str`**

#### `class CookwareSigilDialog(QDialog)` *(Z. 432)*

In-Place-Dialog für `#Utensil{}`.

- **`__init__(self, *, initial: dict[str, Any] | None = None, theme: Theme | None = None, parent = None) -> None`**
- **`render_sigil(self) -> str`**

#### `class TimerSigilDialog(QDialog)` *(Z. 490)*

In-Place-Dialog für `~Timer{Dauer%Einheit}` mit deutschem Einheiten-Dropdown.

- **`__init__(self, *, initial: dict[str, Any] | None = None, theme: Theme | None = None, parent = None) -> None`**
- **`render_result(self) -> tuple[str, str]`**
- **`render_sigil(self) -> str`**

### Funktionen

- **`_normalize_qty_for_cooklang(raw: str) -> str`** *(Z. 64)*
  > Konvertiert deutsches Komma (`1,5`) in Cooklang-Punkt (`1.5`).
- **`format_ingredient_sigil(*, name: str, quantity: str = '', unit: str = '', fixed: bool = False, optional: bool = False, note: str = '', is_subrecipe: bool = False) -> str`** *(Z. 70)*
  > Erzeugt ein standardkonformes `@Zutat`- oder `@./Unterrezept`-Sigil (CONSTITUTION §3).
- **`format_cookware_sigil(*, name: str, quantity: str = '') -> str`** *(Z. 125)*
  > Erzeugt ein standardkonformes `#Utensil{}`-Sigil.
- **`format_timer_result(*, name: str, duration: str, unit_key: str, days_as_rest_time: bool = False) -> tuple[str, str]`** *(Z. 132)*
  > Erzeugt `(eingefügter_text, optionales_rest_time)` für den `~Timer`-Dialog.

---

## `desktop/ui/splash.py`

### Klassen

#### `class TypewriterSplash(QSplashScreen)` *(Z. 13)*

Start-Poster (Splash Screen) mit Titel 'Die Kochmaschine', Version, Credits & Status.

- **`__init__(self, theme: Theme | None = None, version: str = '0.1.0.0', theme_key: str = '')`**
- **`_build_fallback_poster(self) -> QPixmap`**
  > Zeichnet ein typografisches Poster im Stil des aktiven Themes.
- **`set_status(self, message: str, progress: float | None = None)`**
  > Aktualisiert Statusmeldung & optionalen Fortschritt (0.0 bis 1.0) sofort sichtbar.
- **`drawContents(self, painter: QPainter)`**
  > Blendet bei eigenem Bild oben Titel + Version ein und unten Status, Credits + Fortschritt.
- **`finish_gracefully(self, window, min_ms: int = 750)`**
  > Zeigt das Fenster an und schließt das Poster nach einer kurzen Mindestzeit.

---

## `desktop/ui/taxo_card_editor.py`

Eigenständiger, profilgesteuerter TaxoLang-Zettel-Editor (`ui/taxo_card_editor.py`).

Wiederverwendbares PySide6-Widget ohne Abhängigkeiten zu SchreibmaschinePY-Interna
(keine Importe aus `core`, `ui.*` oder `plugins`) — direkt einsetzbar in
SchreibmaschinePY, Kochmaschine und einem eigenständigen TaxoLang-Editor.

### Klassen

#### `class TaxoCardReference` *(dataclass)* *(Z. 52)*

Leichtgewichtige Referenz auf einen vorhandenen Zettel (für `parent:` & `@`-Hilfe).

- **Felder:** `card_id: str`, `title: str`, `kind: str`
- **`display_label(self) -> str`**

#### `class TaxoProfileSchema` *(dataclass)* *(Z. 66)*

Geparstes TaxoLang-`.profile.toml`-Schema für die Formular-Generierung.

- **Felder:** `name: str`, `description: str`, `hierarchy_field: str`, `multi_parent_field: str`, `kind_field: str`, `allowed_kinds: list[str]`, `required_fields: list[str]`, `optional_fields: list[str]`, `alias_qualifiers: list[str]`, `recommended_traits: list[str]`
- **`default_notizkasten(cls) -> TaxoProfileSchema`**
- **`from_toml_text(cls, toml_text: str) -> TaxoProfileSchema`**
- **`from_toml_file(cls, path: Path) -> TaxoProfileSchema`**

#### `class TaxoCardDocument` *(dataclass)* *(Z. 154)*

Verlustfreie Repräsentation eines `.taxo`-Zettels (Frontmatter + Fließtext).

- **Felder:** `meta: dict[str, Any]`, `body: str`, `yaml_error: str | None`, `raw_fallback: str`
- **`parse(cls, raw_text: str) -> TaxoCardDocument`**
- **`to_text(self) -> str`**

#### `class _SigilPlainTextEdit(QPlainTextEdit)` *(Z. 233)*

Fließtextfeld mit unaufdringlicher `@`- und `#`-Vervollständigung.

- **`__init__(self, parent: QWidget | None = None) -> None`**
- **`set_completion_sources(self, entities: list[str], traits: list[str]) -> None`**
- **`keyPressEvent(self, event: QKeyEvent) -> None`**

#### `class TaxoCardEditor(QWidget)` *(Z. 331)*

Profilgesteuerter Zettel-Editor mit dynamischem Formular, einklappbaren
Optionalfeldern, `+ Feld`, Sigil-Hilfe und verlustfreiem Rohtext-Umschalter.

- **`__init__(self, profile: TaxoProfileSchema | None = None, parent: QWidget | None = None) -> None`**
- **`set_profile(self, schema: TaxoProfileSchema) -> None`**
- **`set_known_cards(self, cards: list[TaxoCardReference]) -> None`**
- **`load_text(self, raw_text: str, *, card_id: str = '') -> None`**
  > Lädt einen `.taxo`-Quelltext ohne Signal-Schleifen in den Editor.
- **`to_text(self) -> str`**
  > Liefert den aktuellen, konsistenten `.taxo`-Quelltext.
- **`mode(self) -> str`**
- **`is_dirty(self) -> bool`**
- **`mark_clean(self) -> None`**
- **`set_mode(self, mode: str) -> bool`**
  > Wechselt verlustfrei zwischen `'form'` und `'raw'`.
- **`add_custom_field(self, field_name: str, initial_value: str = '') -> bool`**
  > Fügt ein freies YAML-Feld dem Formular hinzu (programmatisch oder via `+ Feld`).
- **`showEvent(self, event) -> None`**
- **`_adjust_splitter_for_meta(self) -> None`**
  > Passt den vertikalen Splitter automatisch an die echte Formularhöhe an:
  > Eingeklappt ohne Scrollbar, aufgeklappt großzügig (und jederzeit frei ziehbar).
- **`_sync_form_to_doc(self) -> None`**
  > Überträgt Formular-Werte verlustfrei zurück in `self._doc`.

---

## `desktop/ui/typst_params_widget.py`

Wiederverwendbares Qt-Formular-Widget für Typst-`@param`-Vorlagenfelder (`ui/typst_params_widget.py`).

Vollständig entkoppelt von Buch- und Projektlogik — direkt wiederverwendbar in
SchreibmaschinePY, Kochmaschine (Etiketten-/Rezeptdruck) und TaxoLang-Editor (Steckbriefe).

API (Spec 004, AP 2):
- `load_template(path_or_source, *, metadata=None, initial_values=None) -> list[TypstParam]`
- `get_values() -> dict[str, str]`
- `set_values(values: dict[str, Any]) -> None`
- `reset_defaults(*, metadata=None) -> None`
- `has_params() -> bool`
- Signal `valuesChanged(dict)`

### Klassen

#### `class TypstParamsWidget(QWidget)` *(Z. 42)*

Generiert aus Typst-`@param`-Kommentaren automatisch ein gruppiertes Qt-Formular.

- **`__init__(self, parent: QWidget | None = None)`**
- **`params(self) -> list[TypstParam]`**
- **`param_widgets(self) -> dict[str, tuple[TypstParam, QWidget]]`**
- **`has_params(self) -> bool`**
- **`clear(self) -> None`**
- **`load_template(self, path_or_source: Path | str, *, metadata: dict[str, str] | None = None, initial_values: dict[str, Any] | None = None) -> list[TypstParam]`**
  > Lädt `@param`-Felder aus einer `.typ`-Datei oder direktem Typst-Quelltext.
- **`read_widget_value(param: TypstParam, widget: QWidget) -> str`**
- **`get_values(self) -> dict[str, str]`**
  > Liefert alle Parameterwerte als Typst-`sys.inputs`-taugliches `dict[str, str]`.
- **`set_values(self, values: dict[str, Any]) -> None`**
  > Setzt Parameterwerte programmatisch ohne mehrfache Signal-Schleifen.
- **`reset_defaults(self, *, metadata: dict[str, str] | None = None) -> None`**
  > Setzt alle geladenen Felder auf ihre Standard-/Metadaten-Werte zurück.
