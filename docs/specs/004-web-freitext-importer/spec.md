# Spec 004: Web- & Freitext-Importer (JSON-LD + optionales geteiltes GLiNER)

**Status:** Entwurf | **Betrifft:** `core/cooklang_core/`, `plugins/web_importer/` (bzw. `desktop/plugins/`)

---

## Ziel

Rezepte aus dem Web, aus lokalen JSON-Exporten oder aus unstrukturiertem Freitext (E-Mails, abgetippte Zettel, kopierte Webseiten) mit minimaler Nacharbeit in sauberes, regelkonformes Cooklang umwandeln – 100 % offline-fähig im Regel-/Freitext-Modus und ohne doppelten KI-Modell-Download auf der Festplatte.

---

## Umfang & Anforderungen

### 1. Qt-freier Regel-Konverter (`core/cooklang_core/importer.py`)

* **JSON-LD- & JSON-Extraktion:**
  * Extrahiert Schema.org `application/ld+json` (`"@type": "Recipe"`, inkl. Verschachtelung in `@graph`-Arrays sowie `HowToSection`/`HowToStep`).
  * Liest lokale JSON-Rezeptdateien (Schema.org, Tandoor-/Mealie-Export).
* **Automatisches Mapping in das Kochmaschine-Format (`CONSTITUTION.md` §3):**
  * YAML-Frontmatter: `title`, `author`, `source` (URL), `servings` (reine Zahl), ISO-8601-Zeiten (`PT20M` → `20 min`, `PT1H30M` → `1 h 30 min`), flache Nährwerte (`calories`, `protein`, `carbohydrate`, `fat`), `tags` (einzeilig kommasepariert).
  * Deutscher Mengen- & Einheiten-Normalisierer: wandelt Brüche (`½` → `0.5`, `1 1/2` → `1.5`), Kommas (`1,5` → `1.5`), feste Mengen (`Öl zum Braten` → `=`), Mehrwort-Zutaten (`@Schwarzer Pfeffer{}`) und Leitungswasser (ohne `@`) sauber um.
  * **Einmal-Annotation:** Regelbasierter Abgleich der `recipeIngredient`-Liste in `recipeInstructions`; jede Menge wird maximal beim **ersten** Treffer annotiert (verhindert Mehrfachzählung auf der Einkaufsliste). Nicht zugeordnete Zutaten landen sauber in `== Vorbereitung ==`.

### 2. Importer-Plugin (`plugins/web_importer.py`, API v2.1)

* **Eingabequellen:**
  1. **URL-Import (asynchron über `ctx.run_background`):** Lädt HTML per opt-in Netzwerkabruf und extrahiert JSON-LD.
  2. **Zwischenablage / HTML- oder Freitext-Einfügen:** Ausfallsicherer Fallback für Websites mit Bot-Schutz (403) sowie für E-Mails und abgetippte Rezepte.
  3. **Datei-Import:** Lokale `.json`/`.html`/`.txt`-Dateien.
* **Titelbild-Download (opt-in):** Lädt optional das Rezeptbild aus JSON-LD herunter und legt es über `core/cooklang_core/media.py` skaliert als `Rezeptname.jpg` neben der `.cook`-Datei ab.
* **Interaktiver Vorschau-Dialog:** Zeigt das generierte `.cook`-Ergebnis inklusive Diagnose-Check (aus [Spec 001](../001-editor-komfort-diagnosen/spec.md)) vor dem Speichern zur schnellen Kontrolle und Korrektur.

### 3. Optionaler GLiNER-Turbo (geteiltes Modell mit `SchreibmaschinePY`)

* **Gemeinsame Modell-Suchkette (null doppelter Speicherplatz):**
  1. Expliziter Pfad aus den Plugin-Einstellungen.
  2. Gemeinsamer Ökosystem-Ordner (`%LOCALAPPDATA%\Maschine\models\gliner\` bzw. `~/.local/share/maschine/models/gliner/`).
  3. Lesender Fallback auf den bestehenden `SchreibmaschinePY`-Modellordner / lokalen HuggingFace-Cache.
* **Packaging-Grenze (schlanker Nuitka-Build):** Das Basis-Setup von `KochmaschinePY` bündelt keine schwere ML-Runtime; die optionale GLiNER-Inferenz nutzt die geteilte lokale Runtime/Umgebung bzw. einen optionalen Helper-Aufruf, sodass das Basis-Paket klein bleibt.
* **Ressourcenschonung:** Striktes *Lazy Loading* (Modell wird erst bei Klick auf „Analysieren“ geladen, nie beim Programmstart) und automatisches Entladen nach Inaktivität.
* **Zero-Shot-Labels für Rezepte:** `["Zutat", "Menge", "Einheit", "Küchengerät", "Zeitangabe", "Temperatur"]`.
* **Drei Einsatzfälle:**
  1. **Freitext-zu-Cooklang:** Unstrukturierte Rezepttexte in `@`/`#`/`~`-Syntax überführen.
  2. **Turbo für JSON-LD:** Zuverlässigeres Zuordnen gebeugter Zutatennamen (*„1 Zwiebel“* → *„die Zwiebeln“*) in die Zubereitungsschritte.
  3. **Editor-Assistent:** Optionale Aktion *„Fehlende `#Utensilien` & `~Timer` vorschlagen“*.
* **Graceful Fallback:** Ist kein GLiNER-Modell oder keine ML-Runtime vorhanden, arbeitet das Plugin nahtlos rein regelbasiert ohne Fehlermeldung.

---

## Akzeptanzkriterien

- [ ] Standard-Rezept-URLs und lokale JSON-LD-Exporte (inkl. `@graph` und `HowToSection`) erzeugen sofort parsbares Cooklang ohne Syntaxfehler.
- [ ] Mehrfach im Text erwähnte Zutaten werden nicht mehrfach mit Mengen annotiert (kein Vervielfachen auf der Einkaufsliste).
- [ ] Zwischenablage-/HTML-/Freitext-Import funktioniert komplett offline.
- [ ] Vorhandenes GLiNER-Modell aus `SchreibmaschinePY` wird ohne Neudownload erkannt und lesend genutzt.
- [ ] Ohne installiertes GLiNER startet und importiert das Plugin fehlerfrei im Regel-Modus.
- [ ] `core/cooklang_core/importer.py` ist 100 % Qt-frei und mit `pytest` getestet.
