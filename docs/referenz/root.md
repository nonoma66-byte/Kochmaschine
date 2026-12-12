# Code-Referenz: Einstieg & Werkzeuge (`root` / `tools/`)

> **Version:** `v0.1.0.0` | **Module:** 2 | [← Zurück zum Index](../CODE_REFERENZ.md)

Startskripte im Projektstamm sowie Entwickler-Werkzeuge unter `tools/`.

## Inhaltsverzeichnis

- [`desktop/main.py`](#desktopmainpy) (150 Z.)
- [`desktop/tools/generate_docs.py`](#desktoptoolsgenerate-docspy) (897 Z.) — AST- & Typst-Dokumentationsgenerator für SchreibmaschinePY.

---

## `desktop/main.py`

### Funktionen

- **`_setup_error_logging() -> logging.Logger | None`** *(Z. 26)*
  > Richtet ein rotierendes error.log im Benutzerverzeichnis ein (Portable- & Nuitka-sicher).
- **`_extract_startup_target(args: list[str]) -> Path | None`** *(Z. 91)*
  > Liest eine per Doppelklick oder CLI übergebene `.cook`/`.menu`-Datei oder einen Rezepte-Ordner aus.
- **`main() -> None`** *(Z. 102)*

---

## `desktop/tools/generate_docs.py`

AST- & Typst-Dokumentationsgenerator für SchreibmaschinePY.

Erzeugt eine nach Projektbereichen getrennte Code- und Vorlagen-Referenz
(reine Python-Standardbibliothek, 100 % offline, deterministisch ohne Zeitstempel):
  - docs/CODE_REFERENZ.md        (kompakter Übersichts-Index)
  - docs/referenz/root.md        (Einstiegspunkte & Werkzeuge im Root / tools/)
  - docs/referenz/core.md        (Kernmodule unter core/)
  - docs/referenz/ui.md          (PySide6-Oberfläche unter ui/)
  - docs/referenz/plugins.md     (Plugins unter plugins/ inkl. PLUGIN_META-Tabelle)
  - docs/referenz/assets.md      (Typst-Vorlagen unter assets/templates/ & Asset-Inventar)

Optionale README-Synchronisation (--sync-readme):
  - Aktualisiert Versions-Badges & Überschriften in README.md / README.en.md aus snap_config.ini
  - Aktualisiert markierte Blöcke (<!-- AUTO:PLUGINS:START --> ... <!-- AUTO:PLUGINS:END -->
    sowie <!-- AUTO:RECENT:START --> ... <!-- AUTO:RECENT:END --> in README.md aus 02_CHANGELOG.md)

Aufruf:
  uv run python tools/generate_docs.py
  uv run python tools/generate_docs.py --sync-readme
  uv run python tools/generate_docs.py --check

### Klassen

#### `class PyFuncInfo` *(dataclass)* *(Z. 145)*

- **Felder:** `name: str`, `signature: str`, `doc: str`, `lineno: int`, `is_private: bool`

#### `class PyClassInfo` *(dataclass)* *(Z. 154)*

- **Felder:** `name: str`, `bases: list[str]`, `doc: str`, `lineno: int`, `is_dataclass: bool`, `fields: list[tuple[str, str]]`, `methods: list[PyFuncInfo]`

#### `class PyModuleInfo` *(dataclass)* *(Z. 165)*

- **Felder:** `rel_path: str`, `doc: str`, `classes: list[PyClassInfo]`, `functions: list[PyFuncInfo]`, `plugin_meta: dict[str, Any] | None`, `line_count: int`

#### `class TypstFuncInfo` *(dataclass)* *(Z. 401)*

- **Felder:** `name: str`, `params: str`, `comment: str`, `lineno: int`

#### `class TypstTemplateInfo` *(dataclass)* *(Z. 409)*

- **Felder:** `rel_path: str`, `header_doc: str`, `imports: list[str]`, `params: list[Any]`, `sys_inputs: list[tuple[str, str]]`, `functions: list[TypstFuncInfo]`, `line_count: int`

### Funktionen

- **`read_project_version() -> tuple[str, str]`** *(Z. 53)*
  > Liest Projektname und Version aus snap_config.ini (Single Source of Truth).
- **`parse_python_module(path: Path) -> PyModuleInfo`** *(Z. 174)*
  > Analysiert eine Python-Datei rein statisch per ast.parse (ohne Import-Seiteneffekte).
- **`render_python_section(title: str, subtitle: str, modules: list[PyModuleInfo], version: str, *, include_plugin_table: bool = False) -> str`** *(Z. 255)*
- **`_extract_typst_sys_inputs(src: str) -> list[tuple[str, str]]`** *(Z. 353)*
  > Extrahiert alle sys.inputs.at("key", default: ...) mit balancierten Klammern.
- **`_extract_typst_fn_params(lines: list[str], start_idx: int) -> str`** *(Z. 419)*
  > Sammelt (auch mehrzeilige) Funktionsparameter bis zur schließenden Klammer.
- **`parse_typst_template(path: Path) -> TypstTemplateInfo`** *(Z. 444)*
  > Analysiert eine .typ-Vorlage statisch (Kopfkommentar, Imports, @param, sys.inputs, #let-Funktionen).
- **`render_assets_section(templates: list[TypstTemplateInfo], version: str) -> str`** *(Z. 521)*
- **`render_index(name: str, version: str, counts: dict[str, int]) -> str`** *(Z. 610)*
- **`_extract_latest_changelog_bullets(max_items: int = 6) -> tuple[str, list[str]]`** *(Z. 648)*
  > Liest den obersten Release-Block aus 02_CHANGELOG.md.
- **`sync_readme_file(path: Path, version: str, plugin_modules: list[PyModuleInfo], *, lang: str, check_only: bool = False) -> tuple[bool, list[str]]`** *(Z. 701)*
  > Synchronisiert Version & optionale AUTO-Marker in README.md / README.en.md.
- **`_write_or_check(path: Path, content: str, check_only: bool) -> bool`** *(Z. 762)*
  > Schreibt Datei bei Bedarf und meldet True, falls der Inhalt abweicht/geändert wurde.
- **`collect_and_generate(*, sync_readme: bool = False, check_only: bool = False) -> int`** *(Z. 773)*
- **`main(argv: list[str] | None = None) -> int`** *(Z. 878)*
