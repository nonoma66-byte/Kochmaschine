# Constitution – Unverrückbare Grundprinzipien (Kochmaschine)

Diese Verfassung definiert die verbindlichen Leitplanken des Projekts **Kochmaschine**. Neue Features, Refactorings, Plugins und KI-generierter Code dürfen diese Prinzipien nicht verletzen.

---

## 1. Single Source of Truth (Dateisystem-First)

* Der Ordner `Rezepte/` ist die alleinige, verbindliche Datenquelle für alle Anwendungen.
* Alle Nutzdaten bleiben zu **100 % menschenlesbarer, langzeitstabiler UTF-8-Klartext** (`.cook`, `.menu`, `.shopping-list`, `.shopping-checked`, `config/aisle.conf`, `pantry.toml`).
* Es wird keine proprietäre Datenbank als Primärspeicher eingeführt (optionale Caches/Indizes müssen jederzeit verlustfrei neu aus dem Dateisystem aufgebaut werden können).
* Es werden **keine parallelen `.md`-Hüllendateien** für Rezepte erzeugt.
* Alle erzeugten und bearbeiteten Dateien bleiben vollständig kompatibel zu **Obsidian** (Cooklang Editor) und **CookCLI**.

## 2. Null eigener Sync-Code

* Keine App dieses Repositories implementiert eigene Cloud-Sync-Logik, OAuth-Flows oder Cloud-APIs (z. B. Google Drive API).
* Die Synchronisation zwischen PC, Tablet und Smartphone erfolgt ausschließlich über externe, bewährte Werkzeuge (z. B. DriveSync, Syncthing oder Git).
* Auf Android erfolgt der Zugriff auf den lokal gespiegelten `Rezepte/`-Ordner sauber über das **Android Storage Access Framework (SAF)** mit dauerhafter Berechtigung (`takePersistableUriPermission`).

## 3. Strikte Cooklang-Syntax-Treue

Alle generierten, gespeicherten und exportierten `.cook`-Dateien halten sich strikt an den verbindlichen Hausstandard:

* **YAML-Frontmatter:** Eingeschlossen durch `---` oben und unten; flache Schlüssel für Nährwerte pro Portion (`calories`, `protein`, `carbohydrate`, `fat` mit Einheit `kcal` bzw. `g`); `servings` als reine Zahl; optional `yield`; `tags` zwingend als **einzeilige Komma-Liste** (z. B. `tags: rezept, hauptgericht`), niemals als eingerückte oder bindestrichlose YAML-Liste.
* **Sektionen:** Ausschließlich echte Cooklang-Sektionen mit Gleichheitszeichen (`== Vorbereitung ==`, `== Zubereitung ==`), niemals Markdown-Überschriften (`###`).
* **Kein Markdown-Styling im Rezepttext:** Kein `**fett**` oder `*kursiv*` innerhalb von `.cook`-Schritten; Hinweise und Tipps nutzen `> Tipp: ...`.
* **Zahlen & Mengen:** Dezimalzahlen immer mit Punkt (`{1.5%EL}`), niemals mit Komma; nicht-skalierbare Mengen (Bratfett, Kochsalz, Einzelgewürze) mit `=` sperren (`@Öl{=1%EL}`); Leitungswasser im Fließtext ohne `@`.
* **Timer:** Nach `%` ausschließlich standardisierte Einheiten `s`, `min` oder `h` (`~Teigruhe{15%min}`).
* **Maximale Kompatibilität:** Keine proprietären `cooklang-rs`-Erweiterungen wie `@-`, `@+`, `@&` oder `|` beim Schreiben/Generieren verwenden; mehrwortige Zutaten und Utensilien erhalten immer `{}` (`@Schwarzer Pfeffer{}`, `#Große Pfanne{}`).
* **Bilder:** Gleichnamige Ablage im selben Ordner (`Rezeptname.jpg` als Titelbild, `Rezeptname.1.jpg` für Schritte).

## 4. Klare Rollentrennung der Werkzeuge

* **Kochmaschine Desktop (`desktop/`):** Küchen-Werkstatt für Rezeptpflege, Wochenplanung, Einkaufsliste („Wagenkunde“), Vorratskammer und unkomplizierten **Alltagsdruck** (Einzelrezept, Einkaufszettel, Bestandsliste, Gläser-Etiketten). Kein Autoren-Ballast.
* **Kochmaschine Mobile (`mobile/`):** Fokussierte Offline-Küchen-App für Android-Handys und Tablets (Lesen, Kochen, Timen, Fotografieren, Teilen, Planen).
* **SchreibmaschinePY + Plugin (`plugins/`):** Buch-Werkstatt für redaktionelles Feindesign, Vorworte, Anekdoten, Kapitelstruktur, Register und fertigen Buchsatz (PDF/ePub) per Live-Verknüpfung (`::: rezept`).

## 5. Ein gemeinsamer Parser-Kern (`cooklang-rs`)

* Parsing, Skalierung, Sektionen, `.menu`-Auswertung, `aisle.conf` und `pantry.toml` dürfen nicht unabhängig voneinander neu erfunden werden.
* PC-App und SchreibmaschinePY-Plugin teilen sich das Python-Modul `core/` (`cooklang-core` auf Basis von `cooklang-rs`).
* Die Android-App nutzt denselben `cooklang-rs`-Kern als WebAssembly (`cooklang.wasm`).

## 6. Gemeinsame Plugin-API v2.1

* Die Desktop-App übernimmt `core/plugins.py` (API v2.1) aus SchreibmaschinePY unverändert.
* Erweiterungen wie das **TaxoLang-Warenkunde-Plugin** müssen ohne Code-Änderung in beiden Desktop-Anwendungen (Kochmaschine und SchreibmaschinePY) lauffähig sein.

## 7. Offline-First & Transparenz

* Alle Kernfunktionen (Kochen, Planen, Drucken, Warenkunde-Nachschlagen) müssen vollständig offline funktionieren.
* Externe Abfragen (z. B. optionale Normdaten-Ergänzung) sind strikt opt-in, laufen asynchron im Hintergrund und speichern Ergebnisse transparent als lokale Textdateien.
