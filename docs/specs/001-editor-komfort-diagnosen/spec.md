# Spec 001: Editor-Komfort, Klartext-Diagnosen & Rezept-Kopf-Formular

**Status:** Umgesetzt | **Betrifft:** `tools/cook2json/`, `core/cooklang_core/`, `desktop/`, `templates/rezept.typ`

---

## Ziel

Rezept-Bearbeitung in **Kochmaschine Desktop** fehlertolerant, einsteigerfreundlich und frei von Syntax-Raten machen – bei 100 % Standardtreue der gespeicherten `.cook`-Dateien (kompatibel zu Obsidian, CookCLI und Kochmaschine Mobile gemäß `CONSTITUTION.md` §3).

---

## Umfang & Anforderungen

### 1. Klartext-Diagnosen aus `tools/cook2json`

* `tools/cook2json` gibt nicht mehr nur bei Fehlern `exit(1)` mit pauschaler Fehlermeldung aus, sondern serialisiert alle `errors` und `warnings` aus dem `cooklang-rs`-`SourceReport` in ein strukturiertes `diagnostics`-Array im JSON:

```json
{
  "recipe": { "...": "..." },
  "diagnostics": [
    {
      "severity": "error",
      "line": 21,
      "col": 14,
      "message": "Klartext-Meldung",
      "snippet": "Betroffener Textausschnitt"
    }
  ]
}
```

* Auch bei Parse-Fehlern liefert `cook2json` valides JSON auf `stdout` (mit `diagnostics` und ggf. `recipe: null` bzw. abwärtskompatibler Struktur), sodass die Live-Diagnose im Editor beim Tippen fehlerhafte Zeilen markieren kann.
* `core/cooklang_core/` führt diese Liste als Qt-freie `ParseDiagnostic`-Dataclass am `Recipe`-Objekt (bzw. Parser-Ergebnis) mit.
* `desktop/`: Das Fehlerbanner der Vorschau listet Fehler und Warnungen ausklappbar mit Zeilennummer und Klartext. Ein Klick auf einen Eintrag setzt den Cursor im `cook_editor` direkt in die betroffene Zeile und hebt sie kurz hervor.
* **Zeilen-Offset im Formular-Modus:** Wenn das YAML-Frontmatter im Formular-Modus ausgeblendet ist, unterscheidet die Diagnose-Zuordnung sauber zwischen **Kopf-Diagnosen** (heben das betroffene Formularfeld hervor) und **Body-Diagnosen** (korrigieren die Zeilennummer um den Frontmatter-Zeilenoffset für den `cook_editor`).

### 2. Timer-Normalisierung, `rest time` & Hausregel-Linter (`core/cooklang_core/`)

* **In-Memory-Vorverarbeitung vor `cook2json`:**
  * Normalisiert in `~...{...}` deutsche/englische Varianten (`sek`/`Sekunden` → `s`, `Minute`/`Minuten` → `min`, `Std`/`Stunden` → `h`) sowie deutsches Dezimalkomma (`1,5` → `1.5`).
  * Rechnet `d`/`day`/`days`/`Tag`/`Tage` intern in `Wert * 24` Stunden (`h`) um, sodass `cooklang-rs` nie blockiert.
  * Erzeugt für jede automatische Korrektur eine gelbe Diagnose-Warnung mit 1-Klick-Aktion **„In Datei bereinigen“**.
  * Langzeiteinheiten (`w`/`Wochen`, `mo`/`Monate`, `y`/`Jahre`) werden nicht als Küchen-Countdown behandelt, sondern als Hinweis/Meilenstein weitergereicht (siehe [Spec 002](../002-langzeit-planung-kalender/spec.md)).
* **Deutsche Anzeige:** Live-Vorschau und `templates/rezept.typ` stellen `s`/`min`/`h` auf Deutsch dar (inkl. optionaler Anzeige `2 Tage (48 h)` ab 48 h).
* **Frontmatter-Feld `rest time` (und `source`):** Ergänzung in `core/cooklang_core/frontmatter.py` (`STANDARD_KEY_ORDER`), Live-Vorschau und `templates/rezept.typ` für Pökel-, Zieh- und Ruhezeiten (z. B. `10 Tage`, `24 h`).
* **Sanfter Hausregel-Linter (gelbe Hinweise mit Zeilennummer):** Warnt vor typischen Obsidian-/App-Stolpersteinen (deutsches Komma in Mengen, `**Fett**`/`*Kursiv*` im Schritttext, Markdown-Überschriften `###`, mehrzeilige `tags:`, `cooklang-rs`-Sonderzeichen `@-`/`@+`/`@&`/`|`, isolierte `~` ohne `{}`).

### 3. Rezept-Kopf-Formular statt sichtbarem YAML

* `core/cooklang_core/frontmatter.py` trennt beim Laden YAML-Frontmatter und Rezepttext (`split_frontmatter`) und setzt sie beim Speichern verlustfrei wieder zusammen (unbekannte/eigene YAML-Schlüssel bleiben unverändert erhalten).
* Über dem `cook_editor` sitzt ein kompaktes Formular (Muster analog `TaxoCardEditor`):
  * **Immer sichtbar:** `title`, `servings` (SpinBox, reine Zahl), `course` (Dropdown), `prep time`, `cook time`, `rest time`, `tags` (speichert immer als einzeilige Komma-Liste).
  * **Einklappbar („Nährwerte & Details“):** `author`, `source`, `yield`, `calories`, `protein`, `carbohydrate`, `fat` (plus Plugin-Slot für automatische Nährwert-Berechnung aus [Spec 003](../003-taxolang-warenkunde-ersatz/spec.md)).
  * **Umschalter:** `Formular ↔ YAML-Rohtext` für Copy-Paste ganzer Rezepte.

### 4. In-Place-Sigil-Dialoge (Kapsel-Prinzip)

Doppelklick im `cook_editor` auf ein erkanntes Sigil (über erweiterte `detect_cooklang_element_at`) sowie Toolbar-Buttons öffnen kontextabhängige In-Place-Dialoge, die das bestehende Sigil sauber ersetzen:

* **`@Zutat` / Unterrezept:**
  * Umschalter *Zutat* vs. *Unterrezept* (`@./Pfad/Rezeptname` relativ zum `Rezepte/`-Stammordner ohne `.cook`-Endung) mit Dateiauswahl aus `Rezepte/`; fehlende Zieldateien sind erlaubt, inkl. Button **„Grundrezept jetzt anlegen“**.
  * Felder für Name, Menge (Komma → Punkt), Einheit, Checkboxen für `=` (fixiert/nicht skalierbar) und *Optional* (schreibt standardkompatibel `(optional)` in die Zubereitungsnotiz gemäß `CONSTITUTION.md` §3, damit Obsidian und Mobile voll kompatibel bleiben; bestehende `@?`-Präfixe werden beim Laden tolerant erkannt), sowie Zubereitungsnotiz `(…)`.
  * Erweiterungs-Slot (Fußzeile) für Plugins (z. B. TaxoLang-Warenkunde & `&Ersatz` aus [Spec 003](../003-taxolang-warenkunde-ersatz/spec.md)).
* **`#Utensil`:** Name und optionale Menge (mehrwortig automatisch mit `{}`).
* **`~Timer`:** Optionale Bezeichnung, Dauer (Komma → Punkt), deutsches Einheiten-Dropdown (*Sekunden, Minuten, Stunden, Tage* → erzeugt `s`/`min`/`h` oder bei Tagen wahlweise `×24 h` bzw. Fließtext + Eintrag in `rest time`).

---

## Akzeptanzkriterien

- [x] Fehlerhafte `.cook`-Dateien zeigen exakte Zeilennummer und Ursache statt nur einer Fehleranzahl; Klick springt auch im Formular-Modus in die richtige Zeile.
- [x] Ein Rezept mit `~Pökeln{2%d}` oder `1,5%EL` stürzt nicht ab, rendert in der Vorschau und bietet 1-Klick-Bereinigung.
- [x] `Formular ↔ Rohtext` ist zu 100 % verlustfrei inkl. unbekannter YAML-Schlüssel (Roundtrip-Test via `pytest`).
- [x] In-Place-Dialoge erzeugen 100 % `CONSTITUTION.md`-konforme Cooklang-Syntax (inkl. Mehrwort-`{}` und Punkt-Dezimalzahlen).
- [x] Keine `PySide6`-Imports in `core/cooklang_core/`.
