# Kochmaschine

[![Version](https://img.shields.io/badge/Version-0.2.0-blue)](docs/RELEASE_NOTES_v0.2.0.md)
[![Lizenz](https://img.shields.io/badge/Lizenz-MIT-green)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-yellow)](pyproject.toml)

> **[English version (README.en.md)](README.en.md)**

**Offenes, dateibasiertes Cooklang-Ökosystem für PC, Android/Tablet und Buchsatz – 100 % kompatibel zu Obsidian, CookCLI und DriveSync.**

> *Geschwisterprojekt zu [SchreibmaschinePY](https://github.com/nonoma66-byte/Schreibmaschine) (Plugin-API v2.1) und [TaxoLang](https://github.com/nonoma66-byte/TaxoLang).*

---

## ✨ Highlights & Funktionen (Stand v0.2.0)

### 🆕 Neu in v0.2.0
* **Editor-Komfort, Klartext-Diagnosen & Kopf-Formular (Spec 001):** Strukturierte `cook2json`-Diagnosen mit Klick-Sprung in die richtige Zeile (inkl. Frontmatter-Offset), In-Memory-Timer-Normalisierung & 1-Klick-Bereinigung, neue Felder `rest time` & `source`, visuelles `Formular ↔ YAML-Rohtext`-Kopf-Formular, deutsche Timer-Anzeige (`2 Tage (48 h)`) sowie In-Place-Sigil-Dialoge für `@Zutat`/Unterrezept, `#Utensil` und `~Timer`.
* **Langzeit-Planer, `.ics`-Export & Küchen-Kalender (Spec 002):** Vorwärts-/Rückwärts-Terminrechner (`scheduler.py`), abhängigkeitsfreier RFC-5545-`.ics`-Export (`ics_export.py`), aktive Ansätze in `batches.toml` (strikt getrennt von `pantry.toml`) und „Küchen-Radar“ (`QCalendarWidget`) inkl. Übergabe fertiger Ansätze nach `pantry.toml` und Ansatz-Etiketten (*„Angesetzt am / Fertig ab“*).
* **TaxoLang-Warenkunde-Plugin (Spec 003):** Portables API-v2.1-Plugin (`plugins/taxolang_warenkunde/`) mit `taxolang_engine.py` (PyO3 → CLI → Pure-Python) & `TaxoCardEditor`: Hover-Kurzprofile, `Strg+Klick` auf `@Zutat`, `&Konflikt`-Hinweise, **Ein-Klick-`&Ersatz`-Tausch in 3 Modi**, Nährwert-Assistent, Apotheker-Etiketten (inkl. `.spice.jpg`) und bebildertes Djot-Glossar.
* **Web- & Freitext-Importer (Spec 004):** Qt-freier Konverter (`importer.py`) für Schema.org JSON-LD (inkl. `@graph` & `HowToSection`), Tandoor, Mealie, HTML-Fallback & Freitext mit **Einmal-Annotation**, asynchronem opt-in URL- & Titelbild-Download, Editor-Assistent (`#Utensilien` & `~Timer`) und optionalem geteiltem **GLiNER-Turbo** (Lazy Loading + Auto-Unload, null ML-Abhängigkeit im Basis-Build).

### 🍳 Kochmaschine Desktop (`desktop/` — PySide6 + `cooklang-rs`)
* **Rezept-Werkstatt:** Live-Ordnerbaum für deinen `Rezepte/`-Ordner mit Suche (Titel, `@Zutat`, Tag, Gang), Gang-/Tag-Filtern, `+ Rezept`, `+ Ordner`, Umbenennen und **Drag-and-Drop-Verschieben** (inkl. automatischer Mitnahme von `Rezeptname.jpg` & Schrittbildern).
* **Cooklang-Editor & Live-Vorschau:** Theme-adaptives Syntax-Highlighting (YAML-Kopf, `== Sektionen ==`, `@Zutaten`, `#Utensilien`, `~Timer`, `>`-Hinweise, Syntax-Check gegen Hausstandard), Live-Portionsskalierung (feste Mengen `=` bleiben `[fix]` gesperrt), kompakte Nährwert-Leiste pro Portion und Foto-Import (EXIF-korrigiert & skaliert als `Rezeptname.jpg` / `.1.jpg`).
* **Wochenplaner (`.menu`):** Visuelles Wochenraster (Mo–So) mit Klick-Auswahl oder **Drag & Drop aus dem Rezepte-Baum**, individuellen Portionen pro Eintrag und „+ Neue Woche“-Generator.
* **Einkaufsliste („Wagenkunde“):** Generierung aus Wochenplan (`.menu`) oder frei gewählten Einzelrezepten, automatische Mengen-Addition (`g`/`kg`, `ml`/`l`), Sortierung nach `config/aisle.conf` (inkl. Gang-Editor), Pantry-Abgleich (*„Vorräte ausblenden“*) und persistentes Abhaken in `.shopping-checked` / `.shopping-list`.
* **Vorratskammer (`pantry.toml`):** Bestandsübersicht nach Lagerorten (`fridge`, `freezer`, `pantry`, `spices`), Warnungen bei ablaufenden Artikeln (`expire`) und unterschrittenem Mindestbestand (`low`) sowie **„Was kann ich kochen?“**-Rezept-Abgleich nach Deckungsgrad.
* **Alltagsdruck & Gläser-Etiketten (Typst):** Vier millimetergenaue DIN-A4-Vorlagen auf Knopfdruck ([`templates/`](templates/)): Einzelrezept, Einkaufsliste, Pantry-Inventur sowie **Gläser-Etiketten** mit frei konfigurierbarem Raster, **Startposition für angebrochene Bögen** und optionalem **Apotheker-Look**.
* **Themes, Befehlspalette & Plugin-API v2.1:** 8 eingebaute Themes, `Strg+P`-Befehlspalette, `Shift+F1`-Shortcut-Spickzettel und unveränderte Plugin-API v2.1 aus SchreibmaschinePY.

### 🔌 Mitgelieferte Plugins (`desktop/plugins/` & `plugins/`, API v2.1)
<!-- AUTO:PLUGINS:START -->
  * **Optik & UI:** `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay)
<!-- AUTO:PLUGINS:END -->
* **Werkzeuge (`plugins/`):** `taxolang_warenkunde` (v1.0.0) — Kulinarische Warenkunde (`.taxo`), `&Ersatz`-Tausch, `&Konflikt`-Check, Nährwert-Assistent & Apotheker-Etiketten
* **Quellen & Medien (`plugins/`):** `web_importer` (v1.0.0) — Web-URL (JSON-LD), Tandoor/Mealie-JSON, HTML & Freitext inkl. optionalem geteiltem GLiNER-Turbo

### 🗺️ Geplante Geschwister-Komponenten
* **Android-/Tablet-App (`mobile/`):** Lokale Offline-Küchen-App (Capacitor + `cooklang.wasm` + Android SAF) — *Phase 3*.
* **SchreibmaschinePY-Kochbuch-Plugin (`plugins/schreibmaschine_cooklang/`):** Live-Einbindung von `::: rezept`-Blöcken in Kochbücher sowie automatische Zutatenregister — *Phase 4*.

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
└── plugins/                   # API-v2.1-Plugins (taxolang_warenkunde, web_importer; geplant: schreibmaschine_cooklang)
```

---

## Dokumentation

* [`CONSTITUTION.md`](CONSTITUTION.md) – Unverrückbare Architektur-, Daten- und Cooklang-Syntaxprinzipien
* [`docs/SPEC.md`](docs/SPEC.md) – Fachliche Spezifikation aller Komponenten und Dateiformate
* [`docs/PLAN.md`](docs/PLAN.md) – Technischer Architektur- und Umbauplan
* [`docs/TASKS.md`](docs/TASKS.md) – Roadmap und aktueller Projektstand
* [`docs/CODE_REFERENZ.md`](docs/CODE_REFERENZ.md) – Automatisch generierte AST- & Typst-`@param`-Referenz
* [`docs/RELEASE_NOTES_v0.2.0.md`](docs/RELEASE_NOTES_v0.2.0.md) – Release-Hinweise für `v0.2.0`
* [`docs/RELEASE_NOTES_v0.1.0.0.md`](docs/RELEASE_NOTES_v0.1.0.0.md) – Release-Hinweise für das Pre-Release `v0.1.0.0`

---

## Lizenz

Veröffentlicht unter der [MIT-Lizenz](LICENSE).
