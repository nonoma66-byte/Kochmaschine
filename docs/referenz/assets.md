# Code-Referenz: Assets & Typst-Vorlagen (`assets/`)

> **Version:** `v0.2.0` | **Typst-Vorlagen:** 4 | [← Zurück zum Index](../CODE_REFERENZ.md)

Automatisch aus den `.typ`-Vorlagen (`templates/`) sowie der Ordnerstruktur unter `desktop/assets/` generiert.

## Inhaltsverzeichnis (Typst-Vorlagen)

- [`templates/etiketten_a4.typ`](#templatesetiketten-a4typ) (190 Z.) — Kochmaschine — Millimetergenaue Gläser-Etiketten (DIN A4)
- [`templates/pantry_inventur.typ`](#templatespantry-inventurtyp) (114 Z.) — Kochmaschine — Vorratskammer-Bestandsliste (`pantry.toml`, DIN A4)
- [`templates/rezept.typ`](#templatesrezepttyp) (192 Z.) — Kochmaschine — Einzelrezept (DIN A4, schlicht & zweispaltig)
- [`templates/wagenkunde.typ`](#templateswagenkundetyp) (91 Z.) — Kochmaschine — Einkaufsliste („Wagenkunde“, DIN A4)

---

## `templates/etiketten_a4.typ`

Kochmaschine — Millimetergenaue Gläser-Etiketten (DIN A4)
Unterstützt frei konfigurierbare Bogenraster, Startposition für angebrochene Bögen
und optionalen Apotheker-Look (botanischer Name & Familie aus TaxoLang-Warenkunde).

### Deklarative `@param`-Optionen (Export-Dialog)

| Schlüssel | Typ | Beschriftung | Standard | Gruppe |
| :--- | :--- | :--- | :--- | :--- |
| `cols` | `int(1..6)` | Spalten pro Bogen | `3` | Etikettenbogen (DIN A4) |
| `rows` | `int(1..16)` | Zeilen pro Bogen | `8` | Etikettenbogen (DIN A4) |
| `margin_top_mm` | `float(0..30)` | Rand oben/unten (mm) | `13` | Etikettenbogen (DIN A4) |
| `margin_left_mm` | `float(0..30)` | Rand links/rechts (mm) | `7` | Etikettenbogen (DIN A4) |
| `gap_x_mm` | `float(0..15)` | Horizontaler Abstand (mm) | `2.5` | Etikettenbogen (DIN A4) |
| `gap_y_mm` | `float(0..15)` | Vertikaler Abstand (mm) | `0` | Etikettenbogen (DIN A4) |
| `start_index` | `int(1..96)` | Startposition (angebrochener Bogen) | `1` | Drucksteuerung |
| `style` | `choice(schlicht, apotheker)` | Etiketten-Stil | `apotheker` | Gestaltung |
| `show_cut_lines` | `bool` | Hilfs-/Schnittlinien drucken | `false` | Gestaltung |

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `data` | `–` |
| `cols` | `"3"` |
| `rows` | `"8"` |
| `margin_top_mm` | `"13"` |
| `margin_left_mm` | `"7"` |
| `gap_x_mm` | `"2.5"` |
| `gap_y_mm` | `"0"` |
| `start_index` | `"1"` |
| `style` | `"apotheker"` |
| `show_cut_lines` | `"false"` |

### Öffentliche Funktionen & Makros

- **`#render_label(entry)`** *(Z. 46)*

---

## `templates/pantry_inventur.typ`

Kochmaschine — Vorratskammer-Bestandsliste (`pantry.toml`, DIN A4)
Inventurliste gruppiert nach Lagerorten inkl. Mengen, Ablaufdaten & Mindestbestand-Warnungen.

### Deklarative `@param`-Optionen (Export-Dialog)

| Schlüssel | Typ | Beschriftung | Standard | Gruppe |
| :--- | :--- | :--- | :--- | :--- |
| `title` | `str` | Überschrift | `Vorratskammer — Bestandsliste` | Allgemein |
| `only_warnings` | `bool` | Nur ablaufende / niedrige Artikel drucken | `false` | Filter |
| `show_bought` | `bool` | Kaufdatum-Spalte anzeigen | `true` | Inhalt |

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `data` | `–` |
| `title` | `"Vorratskammer — Bestandsliste"` |
| `only_warnings` | `"false"` |
| `show_bought` | `"true"` |

---

## `templates/rezept.typ`

Kochmaschine — Einzelrezept (DIN A4, schlicht & zweispaltig)
Datengetrieben über `json(sys.inputs.at("data"))` aus `cooklang-core`.

### Deklarative `@param`-Optionen (Export-Dialog)

| Schlüssel | Typ | Beschriftung | Standard | Gruppe |
| :--- | :--- | :--- | :--- | :--- |
| `show_photo` | `bool` | Titelbild anzeigen | `true` | Inhalt |
| `show_nutrition` | `bool` | Nährwert-Leiste anzeigen | `true` | Inhalt |
| `show_cookware` | `bool` | Utensilien & Timer anzeigen | `true` | Inhalt |
| `font_size` | `float(8.5..13)` | Grundschriftgröße (pt) | `10` | Typografie |

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `data` | `–` |
| `show_photo` | `"true"` |
| `show_nutrition` | `"true"` |
| `show_cookware` | `"true"` |
| `font_size` | `"10"` |

---

## `templates/wagenkunde.typ`

Kochmaschine — Einkaufsliste („Wagenkunde“, DIN A4)
Gruppiert nach Supermarkt-Gängen aus `config/aisle.conf` mit Abhak-Kästchen.

### Deklarative `@param`-Optionen (Export-Dialog)

| Schlüssel | Typ | Beschriftung | Standard | Gruppe |
| :--- | :--- | :--- | :--- | :--- |
| `title` | `str` | Überschrift | `Einkaufsliste (Wagenkunde)` | Allgemein |
| `columns` | `int(1..3)` | Spaltenanzahl | `2` | Layout |
| `show_sources` | `bool` | Rezept-Herkunft anzeigen | `false` | Inhalt |
| `show_pantry_badge` | `bool` | Vorrats-Hinweis anzeigen | `true` | Inhalt |

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `data` | `–` |
| `title` | `"Einkaufsliste (Wagenkunde)"` |
| `columns` | `"2"` |
| `show_sources` | `"false"` |
| `show_pantry_badge` | `"true"` |

---

## Asset-Inventar (`assets/`)

| Unterordner | Anzahl Dateien | Beispiele |
| :--- | ---: | :--- |
| `assets/bin/` | 3 | `cook2json.exe`, `README.txt`, `taxolang.exe` |
| `assets/i18n/` | 2 | `de.json`, `en.json` |
| `assets/import_templates/` | 3 | `kochbuch.dj.j2`, `botanik.dj.j2`, `warenkunde.dj.j2` |
