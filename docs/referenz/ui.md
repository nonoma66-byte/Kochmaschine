# Code-Referenz: Benutzeroberfläche (`ui/`)

> **Version:** `v0.1.0.0` | **Module:** 16 | [← Zurück zum Index](../CODE_REFERENZ.md)

PySide6-Fenster, Editor, Highlighter, Panels und Dialoge.

## Inhaltsverzeichnis

- [`desktop/ui/__init__.py`](#desktopui-init-py) (0 Z.)
- [`desktop/ui/command_palette.py`](#desktopuicommand-palettepy) (144 Z.)
- [`desktop/ui/cook_editor.py`](#desktopuicook-editorpy) (245 Z.) — Cooklang-Editor (`CookEditor`) mit Syntax-Highlighting, Zoom, Debounce & Plugin-Hover-Hooks.
- [`desktop/ui/cook_highlighter.py`](#desktopuicook-highlighterpy) (169 Z.) — Theme-adaptiver `QSyntaxHighlighter` für Cooklang (`.cook`) gemäß CONSTITUTION.md §3.
- [`desktop/ui/fach_import_dialog.py`](#desktopuifach-import-dialogpy) (338 Z.) — Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang (.taxo) & Cooklang (.cook).
- [`desktop/ui/hover_preview.py`](#desktopuihover-previewpy) (597 Z.) — Hover-Vorschau, Element-Erkennung & asynchroner Typst-SVG-Cache (`ui/hover_preview.py`).
- [`desktop/ui/main_window.py`](#desktopuimain-windowpy) (721 Z.)
- [`desktop/ui/menu_planner_view.py`](#desktopuimenu-planner-viewpy) (587 Z.) — Visueller Wochenplaner (`MenuPlannerView`) zum Bearbeiten von `.menu`-Dateien (SPEC §3.3).
- [`desktop/ui/pantry_view.py`](#desktopuipantry-viewpy) (624 Z.) — Vorratskammer-Ansicht (`PantryView`) für `pantry.toml` (SPEC §3.3).
- [`desktop/ui/plugin_dialog.py`](#desktopuiplugin-dialogpy) (185 Z.)
- [`desktop/ui/print_dialog.py`](#desktopuiprint-dialogpy) (702 Z.) — Alltagsdruck- & Etiketten-Dialog (`PrintDialog`) auf Basis von `TypstParamsWidget` & `render_typst`.
- [`desktop/ui/recipe_preview.py`](#desktopuirecipe-previewpy) (515 Z.) — Live-Rezeptvorschau (`RecipePreviewPanel`) mit Skalierung, Nährwert-Leiste, Bildern & Foto-Import.
- [`desktop/ui/recipe_tree.py`](#desktopuirecipe-treepy) (697 Z.) — Live-Ordnerbaum für `Rezepte/` (`RecipeTreePanel`) mit Suche, Filtern & Dateiverwaltung.
- [`desktop/ui/shopping_view.py`](#desktopuishopping-viewpy) (508 Z.) — Einkaufslisten-Ansicht („Wagenkunde“, `ShoppingView`) gemäß SPEC §3.3.
- [`desktop/ui/splash.py`](#desktopuisplashpy) (249 Z.)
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

#### `class CookEditor(QPlainTextEdit)` *(Z. 45)*

Fokussierter `.cook`-Quelltext-Editor mit Syntax-Highlighting und Plugin-Hover-Brücke.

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
- **`mouseMoveEvent(self, event: QMouseEvent) -> None`**
- **`leaveEvent(self, event) -> None`**

### Funktionen

- **`detect_cooklang_element_at(text: str, col: int) -> tuple[str, dict[str, Any]] | None`** *(Z. 26)*
  > Erkennt `@Zutat` an einer Zeilenposition (für Plugin-API v2.1 Hover-Provider, z. B. Warenkunde).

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

## `desktop/ui/main_window.py`

### Klassen

#### `class MainWindow(QMainWindow)` *(Z. 61)*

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
- **`move_current_recipe(self) -> None`**
  > Verschiebt das aktuell geöffnete oder im Baum markierte Rezept in einen anderen Ordner.
- **`choose_recipes_dir(self) -> None`**
- **`set_recipes_dir(self, folder: Path) -> None`**
- **`open_file_dialog(self) -> None`**
- **`open_print_dialog(self, initial_mode: str | None = None) -> None`**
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

#### `class PrintDialog(QDialog)` *(Z. 289)*

Einheitlicher Alltagsdruck-Dialog für Rezept, Wagenkunde, Pantry-Inventur & DIN-A4-Etiketten.

- **`__init__(self, *, recipes_dir: Path | None = None, current_recipe_path: Path | None = None, current_menu_path: Path | None = None, settings: AppSettings | None = None, warenkunde_service: Any = None, initial_mode: str = 'rezept', theme: Theme | None = None, parent = None) -> None`**
- **`add_label_row(self, entry: dict[str, str]) -> None`**
- **`load_labels_from_pantry(self, location_filter: str = '') -> None`**
- **`append_label_from_current_recipe(self) -> None`**
- **`collect_label_rows(self) -> list[dict[str, str]]`**
- **`current_mode(self) -> str`**
- **`export_pdf(self, output_pdf: Path) -> TypstResult`**
  > Erzeugt das PDF für die aktuelle Dialog-Auswahl (direkt auch in Tests aufrufbar).

### Funktionen

- **`resolve_templates_dir() -> Path`** *(Z. 72)*
  > Findet das `templates/`-Verzeichnis (sowohl im Monorepo-Dev-Modus als auch unter Nuitka).
- **`build_recipe_print_payload(recipe: Recipe, *, cover_image_name: str = '') -> dict[str, Any]`** *(Z. 84)*
  > Serialisiert ein `Recipe` für `templates/rezept.typ`.
- **`build_shopping_print_payload(items: Iterable[ShoppingItem], *, source_label: str = '', today: date | None = None) -> dict[str, Any]`** *(Z. 127)*
  > Serialisiert aggregierte Einkaufslisten-Posten nach Gängen für `templates/wagenkunde.typ`.
- **`build_pantry_print_payload(pantry: Pantry, *, warn_days: int = 7, today: date | None = None) -> dict[str, Any]`** *(Z. 153)*
  > Serialisiert `pantry.toml` für `templates/pantry_inventur.typ`.
- **`labels_from_pantry(pantry: Pantry, *, location_filter: str = '', warenkunde_service: Any = None) -> list[dict[str, str]]`** *(Z. 189)*
  > Erzeugt Etiketten-Datensätze aus `pantry.toml` (optional angereichert via Warenkunde-Service).
- **`labels_from_recipe(recipe: Recipe, *, bottled_date: date | None = None, count: int = 1) -> list[dict[str, str]]`** *(Z. 232)*
  > Erzeugt Vorrats-Etiketten für ein eingekochtes Rezept (z. B. Pesto, Marmelade).
- **`build_labels_print_payload(labels: list[dict[str, str]]) -> dict[str, Any]`** *(Z. 251)*
  > Serialisiert Etiketten-Einträge für `templates/etiketten_a4.typ`.
- **`compile_print_template(template_path: Path, output_pdf: Path, *, payload: dict[str, Any], params: dict[str, str] | None = None, extra_assets: list[Path] | None = None, typst_bin: str | Path | None = None) -> TypstResult`** *(Z. 256)*
  > Kompiliert eine Kochmaschine-Typst-Vorlage sicher im temporären `--root` zu PDF.

---

## `desktop/ui/recipe_preview.py`

Live-Rezeptvorschau (`RecipePreviewPanel`) mit Skalierung, Nährwert-Leiste, Bildern & Foto-Import.

### Klassen

#### `class RecipePreviewPanel(QWidget)` *(Z. 42)*

Rechte Seitenleiste: gerenderte Rezeptvorschau, Portionsskalierung, Nährwerte & Foto-Import.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`current_recipe(self) -> Recipe | None`**
- **`update_from_source(self, source: str, *, recipe_path: Path | None = None, preserve_servings: bool = False) -> None`**
  > Parst den Cooklang-Quelltext über `cooklang-core` und aktualisiert die Live-Vorschau.
- **`set_target_servings(self, servings: float) -> None`**
  > Setzt die Ziel-Portionenzahl programmatisch und skaliert sofort neu.
- **`reset_servings(self) -> None`**
- **`import_photo_from_file(self, source_image: Path, *, step_number: int | None = None) -> Path | None`**
  > Importiert ein Foto normiert als `Rezeptname.jpg` bzw. `Rezeptname.<n>.jpg`.
- **`prompt_import_photo(self, *, as_step_image: bool = False) -> Path | None`**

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

#### `class _AisleEditorDialog(QDialog)` *(Z. 82)*

Kleiner Klartext-Editor für `config/aisle.conf`.

- **`__init__(self, aisle_path: Path, parent = None) -> None`**

#### `class ShoppingView(QWidget)` *(Z. 118)*

Wagenkunde-Ansicht: Einkaufsliste aus `.menu` oder Rezeptauswahl + `aisle.conf` + Pantry-Abgleich.

- **`__init__(self, parent = None, *, theme: Theme | None = None) -> None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`current_items(self) -> list[ShoppingItem]`**
- **`set_recipes_dir(self, folder: Path | str | None) -> None`**
- **`select_menu_file(self, menu_path: Path) -> None`**
  > Wechselt in den Wochenplan-Modus und wählt gezielt eine `.menu`-Datei aus.
- **`refresh(self, *, preferred_menu: Path | None = None) -> None`**
- **`rebuild_shopping_list(self) -> None`**
  > Berechnet die aggregierte Einkaufsliste neu und aktualisiert den Gang-Baum.
- **`clear_all_checked(self) -> None`**
- **`save_list_file(self) -> Path | None`**
- **`copy_to_clipboard(self) -> None`**
- **`edit_aisle_conf(self) -> None`**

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
