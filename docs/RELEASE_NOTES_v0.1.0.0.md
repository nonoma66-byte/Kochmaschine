# Release Notes — Kochmaschine `v0.1.0.0` (Pre-Release)

**Erstes öffentliches Pre-Release der Desktop-Küchenwerkstatt (`KochmaschinePY`).**

---

## 🇩🇪 Überblick (Deutsch)

Mit `v0.1.0.0` steht die komplette **Desktop-Anwendung (Phase 0–2)** von **Kochmaschine** als eigenständige Windows-App (Installer & Portable-ZIP) zum Ausprobieren bereit — 100 % dateibasiert, offline-fähig und kompatibel zu Obsidian, CookCLI und DriveSync.

### Neu in `v0.1.0.0`
* **Qt-freier Kern (`cooklang-core`) auf Basis von `cooklang-rs` (`cook2json`):**
  * Parsing und Portionsskalierung (feste Mengen mit `=` bleiben unverändert)
  * Strenger YAML-Frontmatter-Reader/Writer & Syntax-Validator nach Hausstandard (`CONSTITUTION.md` §3)
  * Medienverwaltung (`Rezeptname.jpg` / `Rezeptname.<n>.jpg`), `.menu`-Wochenpläne, `config/aisle.conf`, `.shopping-list` / `.shopping-checked` und `pantry.toml`
* **Rezept-Werkstatt (`desktop/`):**
  * Live-Ordnerbaum für `Rezepte/` mit Suche, Gang-/Tag-Filtern, `+ Rezept`, `+ Ordner`, Umbenennen und **Drag-and-Drop-Verschieben** (inkl. Mitnahme zugehöriger Bilder)
  * Cooklang-Editor mit Theme-adaptivem Syntax-Highlighting, Einfüge-Leiste & Live-Vorschau (Portionsskalierung, Nährwert-Leiste, Syntax-Badge, Titel-/Schrittbilder)
  * Foto-Import (automatische EXIF-Korrektur & Skalierung direkt neben der `.cook`-Datei)
* **Wochenplaner & Wagenkunde:**
  * Visuelles Wochenraster (`.menu`) mit Klick-Auswahl, **Drag & Drop aus dem Rezepte-Baum**, Portions-Spinboxen und *„+ Neue Woche“*
  * Einkaufsliste („Wagenkunde“) aus Wochenplan oder Einzelrezepten, sortiert nach `config/aisle.conf` (inkl. Gang-Editor), mit Pantry-Abgleich und Abhak-Persistenz in `.shopping-checked`
* **Vorratskammer (`pantry.toml`) & Alltagsdruck (Typst):**
  * Bestandsverwaltung nach Lagerorten mit Ablauf- & Mindestbestand-Warnungen sowie **„Was kann ich kochen?“**-Rezept-Abgleich
  * 4 DIN-A4-Typst-Vorlagen im einheitlichen Druckdialog (`Strg+Shift+P`): **Einzelrezept**, **Wagenkunde**, **Pantry-Inventur** und **Gläser-Etiketten (DIN A4)** mit konfigurierbarem Raster, **Startposition für angebrochene Bögen** und **Apotheker-Look**
* **Ökosystem-Baukasten (SchreibmaschinePY v5.0):**
  * Eigenes Kochmaschine-Icon, Splashscreen, 8 eingebaute Themes, Befehlspalette (`Strg+P`), Shortcut-Spickzettel (`Shift+F1`) und unveränderte **Plugin-API v2.1**

### Downloads (Windows x64)
* **`KochmaschinePY_Setup.exe`** — Benutzer-Installer ohne Admin-Rechte (verknüpft optional `.cook` / `.menu` und bietet direkten Typst-Download an)
* **`KochmaschinePY_Portable.zip`** — Entpacken & direkt starten (speichert Einstellungen dank `portable.flag` im Programmordner)

### Hinweise zum Pre-Release
* Für den PDF-Alltagsdruck wird [Typst](https://typst.app/) benötigt (der Installer erkennt fehlendes Typst automatisch und kann es im Benutzerbereich nachinstallieren).
* Die Android-App (`mobile/`, Phase 3) sowie die Plugins für SchreibmaschinePY & TaxoLang-Warenkunde (`plugins/`, Phase 4) folgen in den nächsten Meilensteinen.

---

## 🇬🇧 Overview (English)

`v0.1.0.0` is the first public **pre-release** of **Kochmaschine Desktop (`KochmaschinePY`)** — an offline, file-first Cooklang kitchen workshop built on `cooklang-rs` and PySide6, 100% compatible with Obsidian, CookCLI, and DriveSync.

### Highlights
* **Recipe Workshop:** Live `Rezepte/` tree with search, course/tag filters, `+ Recipe`, `+ Folder`, rename & drag-and-drop moving (keeping `Recipe.jpg` sidecar images in sync), Cooklang syntax highlighting, live preview with serving scaling (respecting fixed `=` quantities), nutrition bar, and EXIF-aware photo import.
* **Meal Planner & Shopping List ("Wagenkunde"):** Visual `.menu` week grid with click & drag-and-drop recipe assignment, aisle-sorted shopping list via `config/aisle.conf`, metric quantity aggregation (`g`/`kg`, `ml`/`l`), pantry cross-checking, and `.shopping-checked` persistence.
* **Pantry (`pantry.toml`) & Everyday Typst Printing:** Storage inventory with expiry/low-stock alerts, *"What can I cook?"* recipe matching, and four DIN A4 Typst templates — including **configurable jar labels** with **start-position offset for partially used sticker sheets** and an **apothecary style**.
* **Windows Packages:** Non-admin user installer (`KochmaschinePY_Setup.exe`) and portable edition (`KochmaschinePY_Portable.zip`), bundling `cook2json.exe` and Plugin API v2.1.
