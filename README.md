# Kochmaschine

[![Version](https://img.shields.io/badge/Version-0.1.0.0-blue)](docs/RELEASE_NOTES_v0.1.0.0.md)
[![Lizenz](https://img.shields.io/badge/Lizenz-MIT-green)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-yellow)](pyproject.toml)

> **[English version (README.en.md)](README.en.md)**

**Offenes, dateibasiertes Cooklang-Ökosystem für PC, Android/Tablet und Buchsatz – 100 % kompatibel zu Obsidian, CookCLI und DriveSync.**

> *Geschwisterprojekt zu [SchreibmaschinePY](https://github.com/nonoma66-byte/Schreibmaschine) (Plugin-API v2.1) und [TaxoLang](https://github.com/nonoma66-byte/TaxoLang).*

---

## ✨ Highlights & Funktionen (Stand v0.1.0.0)

### 🍳 Kochmaschine Desktop (`desktop/` — PySide6 + `cooklang-rs`)
* **Rezept-Werkstatt:** Live-Ordnerbaum für deinen `Rezepte/`-Ordner mit Suche (Titel, `@Zutat`, Tag, Gang), Gang-/Tag-Filtern, `+ Rezept`, `+ Ordner`, Umbenennen und **Drag-and-Drop-Verschieben** (inkl. automatischer Mitnahme von `Rezeptname.jpg` & Schrittbildern).
* **Cooklang-Editor & Live-Vorschau:** Theme-adaptives Syntax-Highlighting (YAML-Kopf, `== Sektionen ==`, `@Zutaten`, `#Utensilien`, `~Timer`, `>`-Hinweise, Syntax-Check gegen Hausstandard), Live-Portionsskalierung (feste Mengen `=` bleiben `[fix]` gesperrt), kompakte Nährwert-Leiste pro Portion und Foto-Import (EXIF-korrigiert & skaliert als `Rezeptname.jpg` / `.1.jpg`).
* **Wochenplaner (`.menu`):** Visuelles Wochenraster (Mo–So) mit Klick-Auswahl oder **Drag & Drop aus dem Rezepte-Baum**, individuellen Portionen pro Eintrag und „+ Neue Woche“-Generator.
* **Einkaufsliste („Wagenkunde“):** Generierung aus Wochenplan (`.menu`) oder frei gewählten Einzelrezepten, automatische Mengen-Addition (`g`/`kg`, `ml`/`l`), Sortierung nach `config/aisle.conf` (inkl. Gang-Editor), Pantry-Abgleich (*„Vorräte ausblenden“*) und persistentes Abhaken in `.shopping-checked` / `.shopping-list`.
* **Vorratskammer (`pantry.toml`):** Bestandsübersicht nach Lagerorten (`fridge`, `freezer`, `pantry`, `spices`), Warnungen bei ablaufenden Artikeln (`expire`) und unterschrittenem Mindestbestand (`low`) sowie **„Was kann ich kochen?“**-Rezept-Abgleich nach Deckungsgrad.
* **Alltagsdruck & Gläser-Etiketten (Typst):** Vier millimetergenaue DIN-A4-Vorlagen auf Knopfdruck ([`templates/`](templates/)): Einzelrezept, Einkaufsliste, Pantry-Inventur sowie **Gläser-Etiketten** mit frei konfigurierbarem Raster, **Startposition für angebrochene Bögen** und optionalem **Apotheker-Look**.
* **Themes, Befehlspalette & Plugin-API v2.1:** 8 eingebaute Themes, `Strg+P`-Befehlspalette, `Shift+F1`-Shortcut-Spickzettel und unveränderte Plugin-API v2.1 aus SchreibmaschinePY.

### 🔌 Mitgelieferte Plugins (`desktop/plugins/`)
<!-- AUTO:PLUGINS:START -->
  * **Optik & UI:** `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay)
<!-- AUTO:PLUGINS:END -->

### 🗺️ Geplante Geschwister-Komponenten
* **Android-/Tablet-App (`mobile/`):** Lokale Offline-Küchen-App (Capacitor + `cooklang.wasm` + Android SAF) — *Phase 3*.
* **SchreibmaschinePY-Plugin & TaxoLang-Warenkunde (`plugins/`):** Live-Einbindung von `::: rezept`-Blöcken in Kochbücher sowie botanische Warenkunde-Tooltips & Nährwert-Assistent — *Phase 4*.

---

## Kernprinzipien

1. **Single Source of Truth:** Alle Rezepte (`.cook`), Bilder (`Rezeptname.jpg`), Wochenpläne (`.menu`), Einkaufslisten und Vorräte (`pantry.toml`) liegen als menschenlesbarer UTF-8-Klartext im Ordner `Rezepte/`.
2. **Kein eigener Sync-Code:** Synchronisation erfolgt ausschließlich über externe Werkzeuge wie DriveSync, Git oder Syncthing.
3. **Ein gemeinsamer Parser-Kern (`cooklang-rs`):** Das schlanke, MIT-lizenzierte Rust-CLI `tools/cook2json` (`cooklang` v0.23) bildet die Basis für den Qt-freien Python-Kern `core/cooklang_core/`.
4. **Gemeinsame Plugin-API v2.1:** Plugins wie die TaxoLang-Warenkunde laufen ohne Umbau in Kochmaschine Desktop und SchreibmaschinePY.

---

## 🚀 Installation & Start

### Windows (Pre-Release-Paket)
* **Benutzer-Installer (`KochmaschinePY_Setup.exe`):** Installiert ohne Admin-Rechte nach `%LOCALAPPDATA%\Programs\KochmaschinePY`, verknüpft optional `.cook` / `.menu` und kann **Typst** für den Alltagsdruck direkt mit einrichten.
* **Portable Version (`KochmaschinePY_Portable.zip`):** Entpacken und `KochmaschinePY.exe` starten — dank `portable.flag` bleiben alle Einstellungen im Programmordner.

### Entwicklung & Start aus dem Quellcode
Voraussetzungen: Python 3.11+, [`uv`](https://docs.astral.sh/uv/), optional Rust/Cargo (für `cook2json`) und [Typst](https://typst.app/) (für den PDF-Alltagsdruck).

```powershell
# Abhängigkeiten einrichten
uv sync

# Optional: Rust-Parser cook2json lokal bauen
cargo build --release --manifest-path tools\cook2json\Cargo.toml
Copy-Item tools\cook2json\target\release\cook2json.exe desktop\assets\bin\cook2json.exe -Force

# Kochmaschine Desktop starten (z. B. direkt mit den Beispielrezepten)
uv run python desktop/main.py tests/fixtures/Rezepte

# Tests & Linter ausführen
uv run pytest -v
uv run ruff check core tests desktop/main.py desktop/ui/main_window.py
```

### Windows-Release bauen (Nuitka + Inno Setup + Portable ZIP)
```powershell
cd desktop
.\build.ps1
```
Die fertigen Artefakte landen unter `desktop/dist_installer/` (`KochmaschinePY_Setup.exe` und `KochmaschinePY_Portable.zip`).

---

## Repository-Struktur

```text
Kochmaschine/
├── README.md / README.en.md   # Projekt-Überblick (DE / EN)
├── CONSTITUTION.md            # Unverrückbare Grundprinzipien
├── GEMINI.md                  # Arbeitsregeln & Kontext für KI-gestützte Entwicklung
├── LICENSE                    # MIT-Lizenz
├── core/cooklang_core/        # Gemeinsamer, 100 % Qt-freier Python-Kern
├── desktop/                   # Kochmaschine Desktop (PySide6, Themes, Plugin-API v2.1, Build)
├── templates/                 # 4 Typst-Druckvorlagen (Rezept, Wagenkunde, Pantry, Etiketten A4)
├── tools/cook2json/           # MIT-Rust-CLI auf Basis von cooklang-rs (v0.23)
├── tests/                     # Unit-Tests (Core, UI, echte Typst-PDF-Tests) & Fixtures
├── docs/                      # SPEC, PLAN, TASKS, CODE_REFERENZ & Release Notes
├── mobile/                    # (Phase 3) Android-/Tablet-App (Capacitor + WASM)
└── plugins/                   # (Phase 4) SchreibmaschinePY- & TaxoLang-Warenkunde-Plugins
```

---

## Dokumentation

* [`CONSTITUTION.md`](CONSTITUTION.md) – Unverrückbare Architektur-, Daten- und Cooklang-Syntaxprinzipien
* [`docs/SPEC.md`](docs/SPEC.md) – Fachliche Spezifikation aller Komponenten und Dateiformate
* [`docs/PLAN.md`](docs/PLAN.md) – Technischer Architektur- und Umbauplan
* [`docs/TASKS.md`](docs/TASKS.md) – Roadmap und aktueller Projektstand
* [`docs/CODE_REFERENZ.md`](docs/CODE_REFERENZ.md) – Automatisch generierte AST- & Typst-`@param`-Referenz
* [`docs/RELEASE_NOTES_v0.1.0.0.md`](docs/RELEASE_NOTES_v0.1.0.0.md) – Release-Hinweise für das Pre-Release `v0.1.0.0`

---

## Lizenz

Veröffentlicht unter der [MIT-Lizenz](LICENSE).
