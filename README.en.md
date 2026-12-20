# Kochmaschine

[![Version](https://img.shields.io/badge/Version-0.2.0-blue)](docs/RELEASE_NOTES_v0.2.0.md)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-yellow)](pyproject.toml)

> **[Deutsche Version (README.md)](README.md)**

**Open, file-first Cooklang ecosystem for desktop, Android/tablet, and book typesetting — 100% compatible with Obsidian, CookCLI, and DriveSync.**

> *Sister project to [SchreibmaschinePY](https://github.com/nonoma66-byte/Schreibmaschine) (Plugin API v2.1) and [TaxoLang](https://github.com/nonoma66-byte/TaxoLang).*

---

## ✨ Highlights & Features (v0.2.0)

### 🆕 New in v0.2.0
* **Editor Comfort, Clear Diagnostics & Header Form (Spec 001):** Structured `cook2json` diagnostics with click-to-line jump (frontmatter-offset aware), in-memory timer normalization & one-click cleanup, `rest time` & `source` fields, visual `Form ↔ Raw YAML` header editor, German timer display (`2 Tage (48 h)`), and in-place sigil dialogs for `@ingredient`/sub-recipes, `#cookware`, and `~timer`.
* **Long-Term Scheduler, `.ics` Export & Kitchen Calendar (Spec 002):** Forward/backward schedule planner (`scheduler.py`), dependency-free RFC-5545 `.ics` export (`ics_export.py`), active batches in `batches.toml` (kept separate from `pantry.toml`), and visual Kitchen Calendar (*"Küchen-Radar"*) with transfer-to-pantry support and batch labels.
* **TaxoLang Knowledge Plugin (Spec 003):** Portable API v2.1 plugin (`plugins/taxolang_warenkunde/`) built on `taxolang_engine.py` (PyO3 → CLI → Pure-Python) & `TaxoCardEditor`: hover cards, `Ctrl+Click` on `@ingredient`, `&Konflikt` alerts, **3-mode `&Ersatz` substitution**, nutrition assistant, apothecary A4 labels (incl. `.spice.jpg`), and illustrated Djot glossary export.
* **Web & Plain-Text Importer (Spec 004):** Qt-free converter (`importer.py`) for Schema.org JSON-LD (incl. `@graph` & `HowToSection`), Tandoor, Mealie, HTML fallback & plain text with **single-pass annotation**, async opt-in URL & cover image download, `#cookware`/`~timer` suggestion assistant, and optional shared **GLiNER** turbo (lazy loading + auto-unload, zero ML dependencies in the base build).

### 🍳 Kochmaschine Desktop (`desktop/` — PySide6 + `cooklang-rs`)
* **Recipe Workshop:** Live folder tree for your `Rezepte/` directory with instant search (title, `@ingredient`, tag, course), course/tag filters, `+ Recipe`, `+ Folder`, rename, and **drag-and-drop moving** (automatically keeping sidecar photos `Recipe.jpg` & `Recipe.1.jpg` in sync).
* **Cooklang Editor & Live Preview:** Theme-adaptive syntax highlighting (YAML frontmatter, `== Sections ==`, `@ingredients`, `#cookware`, `~timers`, `>` notes, syntax validation), live serving scaling (fixed `=` quantities stay locked), compact per-serving nutrition bar, and one-click photo import (EXIF-corrected & resized as `Recipe.jpg` / `.1.jpg`).
* **Weekly Meal Planner (`.menu`):** Visual Mon–Sun grid with click picker or **drag-and-drop from the recipe tree**, per-entry serving counts, and a one-click "+ New Week" generator.
* **Shopping List ("Wagenkunde"):** Generated from any `.menu` plan or custom recipe selection, automatic unit/metric aggregation (`g`/`kg`, `ml`/`l`), aisle sorting via `config/aisle.conf` (with built-in editor), pantry cross-check (*"Hide items in pantry"*), and persistent checkmarks in `.shopping-checked` / `.shopping-list`.
* **Pantry (`pantry.toml`):** Tabular inventory grouped by storage location (`fridge`, `freezer`, `pantry`, `spices`), expiry & low-stock alerts, full CRUD, and a **"What can I cook?"** matcher ranked by ingredient coverage.
* **Everyday Printing & Jar Labels (Typst):** Four millimeter-accurate DIN A4 templates ([`templates/`](templates/)): single recipe sheet, aisle-grouped shopping list, pantry inventory, and **configurable A4 jar labels** with **start-position offset for partially used sticker sheets** and an optional **apothecary style**.
* **Themes, Command Palette & Plugin API v2.1:** 8 built-in themes, `Ctrl+P` command palette, `Shift+F1` shortcut overlay, and the unchanged Plugin API v2.1 from SchreibmaschinePY.

### 🔌 Bundled Plugins (`desktop/plugins/` & `plugins/`, API v2.1)
<!-- AUTO:PLUGINS:START -->
  * **Optik & UI:** `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay)
<!-- AUTO:PLUGINS:END -->
* **Tools (`plugins/`):** `taxolang_warenkunde` (v1.0.0) — Ingredient knowledge (`.taxo`), `&Ersatz` swap, `&Konflikt` alerts, nutrition assistant & apothecary labels
* **Sources & Media (`plugins/`):** `web_importer` (v1.0.0) — Web URL (JSON-LD), Tandoor/Mealie JSON, HTML & plain text with optional shared GLiNER turbo

### 🗺️ Upcoming Ecosystem Components
* **Android / Tablet App (`mobile/`):** Offline kitchen companion (Capacitor + `cooklang.wasm` + Android SAF) — *Phase 3*.
* **SchreibmaschinePY Cookbook Plugin (`plugins/schreibmaschine_cooklang/`):** Live `::: rezept` embedding for cookbook publishing and automated ingredient indexes — *Phase 4*.

---

## Core Principles

1. **Single Source of Truth:** All recipes (`.cook`), photos (`Recipe.jpg`), meal plans (`.menu`), shopping lists, and pantry inventories (`pantry.toml`) stay 100% human-readable UTF-8 plain text inside your `Rezepte/` folder.
2. **Zero Built-in Sync Code:** Sync via proven external tools such as DriveSync, Syncthing, or Git.
3. **Shared `cooklang-rs` Parser Core:** The lightweight MIT-licensed Rust CLI `tools/cook2json` (`cooklang` v0.23) powers the Qt-free Python package `core/cooklang_core/`.
4. **Shared Plugin API v2.1:** Extensions like the TaxoLang knowledge plugin run unmodified in both Kochmaschine Desktop and SchreibmaschinePY.

---

## 🚀 Installation & Development

### Windows (Pre-Release Packages)
* **User Installer (`KochmaschinePY_Setup.exe`):** Installs without administrator rights to `%LOCALAPPDATA%\Programs\KochmaschinePY`, optionally associates `.cook` / `.menu` files, and can download **Typst** for everyday PDF printing.
* **Portable Edition (`KochmaschinePY_Portable.zip`):** Extract anywhere and run `KochmaschinePY.exe` — `portable.flag` keeps all settings local to the app folder.

### Run from Source
Requirements: Python 3.11+, [`uv`](https://docs.astral.sh/uv/), optional Rust/Cargo (to build `cook2json`), and [Typst](https://typst.app/) (for PDF printing).

```powershell
uv sync
cargo build --release --manifest-path tools\cook2json\Cargo.toml
Copy-Item tools\cook2json\target\release\cook2json.exe desktop\assets\bin\cook2json.exe -Force

# Launch Kochmaschine Desktop with bundled fixture recipes
uv run python desktop/main.py tests/fixtures/Rezepte

# Run test suite
uv run pytest -v
```

### Build Windows Pre-Release (Nuitka + Inno Setup + Portable ZIP)
```powershell
cd desktop
.\build.ps1
```

---

## License

Released under the [MIT License](LICENSE).
