# GEMINI.md – Entwicklungsleitfaden & Projektkontext

Diese Datei richtet sich an KI-Assistenten (Gemini, Coding-Agents) und Entwickler, die an **Kochmaschine** arbeiten.

---

## 1. Pflichtlektüre vor jeder Änderung

Vor der Umsetzung neuer Aufgaben sind folgende Dokumente zu berücksichtigen:

1. `CONSTITUTION.md` – Unverrückbare Grundprinzipien (insbesondere Dateisystem-First, kein Sync-Code, Syntax-Treue).
2. `docs/SPEC.md` – Fachliche Anforderungen, Dateiformate und UI-Ansichten.
3. `docs/PLAN.md` – Technischer Architektur-Plan, Schnittstellen und Umbauplan.
4. `docs/TASKS.md` – Aktueller Projektstand und offene Arbeitspakete.

---

## 2. Ökosystem & Geschwister-Repositories

Kochmaschine ist Teil eines zusammengehörigen Open-Source-Ökosystems:

* **SchreibmaschinePY (`nonoma66-byte/Schreibmaschine`, v4.4.0.0+):**
  * Basis-Codegerüst für `desktop/` (PySide6, Themes, i18n, Typst-Export, Plugin-API v2.1, Nuitka/InnoSetup-Build).
  * Ziel-Host für das Kochbuch-Plugin (`plugins/schreibmaschine_cooklang/`).
* **TaxoLang (`nonoma66-byte/TaxoLang`, Spec v0.1.1):**
  * Menschenlesbares Klartext-Format (`.taxo`) mit deklarativen Profilen (`.profile.toml`) und CLI-JSON-Export (`taxo parse <pfad>`).
  * Liefert über das Profil `warenkunde.profile.toml` die Wissensschicht für Gewürze, Kräuter, Öle, Salze, Mischungen, Nährwerte pro 100 g/ml, Rauchpunkte und Kombinatorik (`&Harmoniert`, `&Ersatz`, `&Konflikt`, `&Verwechslung`, `&Bestandteil`).

---

## 3. Verbindliche Cooklang-Syntaxregeln

Wenn Beispielrezepte, Parser-Tests, Templates oder Editor-Hilfen erstellt werden, gelten zwingend folgende Regeln:

* YAML-Kopf mit `---` oben/unten: `title`, `author`, `servings` (reine Zahl), optional `yield`, `prep time`, `cook time`, `course`, flache Nährwerte pro Portion (`calories`, `protein`, `carbohydrate`, `fat` mit Einheit), `tags` einzeilig kommasepariert.
* Sektionen ausschließlich mit `== Abschnitt ==` (niemals `###`).
* Kein Markdown-Fett/Kursiv im Rezepttext; Hinweise mit `> Hinweis: ...`.
* Dezimalzahlen mit Punkt (`1.5`), feste Mengen mit `=` (`@Öl{=1%EL}`), Leitungswasser ohne `@`, Timer-Einheiten nach `%` nur `s`, `min`, `h`.
* Mehrwortige Zutaten/Utensilien immer mit `{}` (`@Schwarzer Pfeffer{}`, `#Große Pfanne{}`).
* Keine `cooklang-rs`-Sonderzeichen (`@-`, `@+`, `@&`, `|`) in generierten `.cook`-Dateien.

---

## 4. Technische Konventionen

### Python (`core/`, `desktop/`, `plugins/`)
* Python 3.11+, Typ-Annotationen (`from __future__ import annotations`, `Path`, `dataclass`).
* UI mit **PySide6**, angelehnt an die Struktur und Theme-Fähigkeit von SchreibmaschinePY.
* Plugins nutzen ausschließlich die offizielle `AppContext`-Schnittstelle (API v2.1) aus `core/plugins.py` (z. B. `load_config`, `load_project_config`, `add_panel_tab`, `register_export_preprocessor`, `register_hover_provider`, `add_command`, `run_background`).
* Keine harten Pfade; immer `pathlib.Path` und relative Auflösungen zum konfigurierten `Rezepte/`-Ordner.

### TypeScript / Android (`mobile/`)
* **Vite + TypeScript** + **Capacitor** (Sideloading als `.apk`).
* Dateisystem-Zugriff auf Android strikt über **Storage Access Framework (SAF)** mit `takePersistableUriPermission` – kein direkter Zugriff auf `/storage/emulated/0/...`.
* Parsing über `cooklang.wasm` (abstrahiert hinter `src/parser/adapter.ts`).

### Typst (`templates/`)
* Druckvorlagen sind schlicht, funktional und millimetergenau (DIN A4).
* Etikettenvorlagen müssen konfigurierbare Raster (Spalten, Zeilen, Ränder, Abstände) und eine **Startposition** für angebrochene Etikettenbögen unterstützen.

---

## 5. Arbeitsweise & Sprache

* **Sprache:** Dokumentation, UI-Texte (Standard-Locale `de`) und fachliche Kommentare auf Deutsch; Code-Bezeichner (Klassen, Funktionen, Variablen, Schlüssel in Dateiformaten) auf Englisch.
* **Spec-Driven Development:** Vor größeren Architektur-Änderungen zuerst `docs/SPEC.md` oder `docs/PLAN.md` abstimmen und aktualisieren.
* **Kleine, testbare Schritte:** Insbesondere `core/` (`cooklang-core`) und Parser-Adapter immer mit Unit-Tests absichern.
