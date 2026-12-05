# Kochmaschine

**Offenes, dateibasiertes Cooklang-Ökosystem für PC, Android/Tablet und Buchsatz – 100 % kompatibel zu Obsidian, CookCLI und DriveSync.**

> *Arbeitstitel: Kochmaschine – das Geschwisterprojekt zu [SchreibmaschinePY](https://github.com/nonoma66-byte/Schreibmaschine) und [TaxoLang](https://github.com/nonoma66-byte/TaxoLang).*

---

## Die Idee

Die offizielle Cooklang-App deckt beim Kochen viele Grundlagen ab, lässt aber im Alltag wichtige Bausteine vermissen: Nährwert-Anzeige, Ordner-Verwaltung, Foto-Import, brauchbarer Export/Teilen-Dialog, Wochenplanung (`.menu`), Vorratskammer (`pantry.toml`) sowie Alltagsdruck.

**Kochmaschine** bündelt alle Komponenten unter einem gemeinsamen Dach – ohne proprietäre Datenbank und ohne eigenen Cloud-Sync:

* **PC-App (`desktop/`):** Die **Küchen-Werkstatt** auf Basis von Python/PySide6 (abgespeckter Ableger von SchreibmaschinePY). Zum Erstellen und Pflegen von `.cook`-Rezepten, Wochenplänen, Einkaufslisten („Wagenkunde“), Vorratskammer sowie für den Alltagsdruck per Typst (inklusive DIN-A4-Etikettenbögen für Gewürz- und Vorratsgläser).
* **Android-/Tablet-App (`mobile/`):** Lokale Offline-App zum Sideloading (`.apk`) auf Basis von Capacitor + WebAssembly (`cooklang-rs`). Zweispaltiges Tablet-Kochlayout, WakeLock, zuverlässige Hintergrund-Timer, Kamera-Import und sauberer Text-/Markdown-/PDF-Export.
* **SchreibmaschinePY-Plugin (`plugins/`):** Bindet `.cook`-Rezepte über `::: rezept`-Blöcke live in die **Buch-Werkstatt** SchreibmaschinePY (Plugin-API v2.1) ein – für professionell gesetzte Kochbücher (Typst-PDF & ePub) ohne doppelte Textpflege.
* **TaxoLang-Warenkunde (`plugins/`):** Verknüpft Rezepte, Etiketten und Kochbücher mit einer eigenen `.taxo`-Warenkunde (Profil `warenkunde`) – für botanische Namen im Apotheker-Stil, Rauchpunkte, Gewürz-Harmonien/-Konflikte und Nährwert-Berechnung.

---

## Kernprinzipien

1. **Single Source of Truth:** Alle Rezepte (`.cook`), Bilder (`Rezeptname.jpg`), Wochenpläne (`.menu`), Einkaufslisten und Vorräte (`pantry.toml`) liegen als menschenlesbarer Klartext im Ordner `Rezepte/`.
2. **Kein eigener Sync-Code:** Synchronisation erfolgt ausschließlich über externe Werkzeuge wie DriveSync, Git oder Syncthing.
3. **Ein gemeinsamer Parser-Kern:** `cooklang-rs` sorgt am PC (Python/PyO3 bzw. CLI) und auf Android (WebAssembly) für identische Skalierung und Parsing-Logik.
4. **Gemeinsame Plugin-API v2.1:** Plugins wie die TaxoLang-Warenkunde laufen ohne Umbau sowohl in Kochmaschine-Desktop als auch in SchreibmaschinePY.

---

## Repository-Struktur

```text
Kochmaschine/
├── README.md                  # Projekt-Überblick & Vision
├── CONSTITUTION.md            # Unverrückbare Grundprinzipien
├── GEMINI.md                  # Arbeitsregeln & Kontext für KI-gestützte Entwicklung
├── LICENSE                    # MIT-Lizenz
├── docs/
│   ├── SPEC.md                # Fachliche Spezifikation (Features, Formate, Ansichten)
│   ├── PLAN.md                # Technischer Architektur-Plan (PC, Android, Plugins, Typst)
│   └── TASKS.md               # Konkrete Arbeitspakete nach Phasen & Stufen
├── core/                      # Gemeinsamer Python-Kern (cooklang-core)
├── desktop/                   # Cooklang-PC-App (PySide6, SchreibmaschinePY-Ableger)
├── mobile/                    # Android-/Tablet-App (Capacitor + WASM)
├── plugins/                   # SchreibmaschinePY-Plugin (::: rezept) & Warenkunde-Plugin
└── templates/                 # Feste Typst-Druckvorlagen (Rezept, Einkauf, Pantry, Etiketten)
```

---

## Dokumentation

* [`CONSTITUTION.md`](CONSTITUTION.md) – Unverrückbare Architektur- und Datenprinzipien
* [`GEMINI.md`](GEMINI.md) – Leitplanken für KI-gestützte Entwicklung (Spec-Driven Development)
* [`docs/SPEC.md`](docs/SPEC.md) – Fachliche Spezifikation aller Komponenten und Dateiformate
* [`docs/PLAN.md`](docs/PLAN.md) – Technischer Architektur- und Umbauplan
* [`docs/TASKS.md`](docs/TASKS.md) – Roadmap und abhakbare Arbeitspakete

---

## Lizenz

Veröffentlicht unter der MIT-Lizenz.
