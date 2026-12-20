# Spec 003: TaxoLang-Warenkunde-Plugin & `&Ersatz`-Tausch

**Status:** Umgesetzt | **Betrifft:** `desktop/core/`, `desktop/ui/`, `plugins/taxolang_warenkunde/`, `templates/etiketten_a4.typ`

---

## Ziel

Die fertige TaxoLang-Infrastruktur aus `SchreibmaschinePY v5.6.0.0` (Spec 023) in der **Kochmaschine** über die gemeinsame Plugin-API v2.1 wiederverwenden – für Live-Warenkunde, schnellen Zutaten-Tausch (z. B. vegan/vegetarisch), Nährwert-Hilfe und Apotheker-Etiketten.

---

## Umfang & Anforderungen

### 1. Übernahme der TaxoLang-Basis aus `SchreibmaschinePY v5.6.0.0`

* Übernahme von `core/taxolang_engine.py` (3-Stufen-Fallback: PyO3 `taxolang 0.2.0` → `taxo`/`taxolang` CLI unter `assets/bin/` → Pure-Python).
* Übernahme des profilgetriebenen Widgets `ui/taxo_card_editor.py` (`TaxoCardEditor`, `TaxoProfileSchema`).
* Konfiguration eines lokalen Warenkunde-Ordners mit Profil `warenkunde.profile.toml` (TaxoLang v0.2.0) über `ctx.load_config()` / `ctx.save_config()`.
* **Portabilität (`CONSTITUTION.md` §6):** Das Plugin unter `plugins/taxolang_warenkunde/` nutzt ausschließlich die offizielle `AppContext`-Schnittstelle (API v2.1) und gemeinsame Bausteine, sodass es ohne Code-Änderung sowohl in **Kochmaschine Desktop** als auch in **SchreibmaschinePY** lauffähig bleibt.

### 2. Plugin `plugins/taxolang_warenkunde/` (Plugin-API v2.1)

* Lädt und indiziert `.taxo`-Dateien asynchron (`ctx.run_background`) über `~Name{de}` und `~Synonym{syn}` (normalisiert, case-insensitiv) für schnelles Matching gegen `@Zutaten`.
* **Kollisionsfreie Interaktion im Editor:**
  * **Hover (`register_hover_provider`):** Zeigt Kurzprofil (botanischer Name, `#Aroma`, `#Rauchpunkt`, `&Harmoniert`, `&Ersatz`, `&Konflikt`, `&Bestandteil`).
  * **`Strg + Klick` auf `@Zutat`:** Öffnet direkt den zugehörigen `.taxo`-Zettel im `TaxoCardEditor` (oder bietet Neuanlage vorbefüllt mit `~Name{de}` an).
  * **Fußzeile im `@Zutat`-In-Place-Dialog ([Spec 001](../001-editor-komfort-diagnosen/spec.md)):** Buttons `[Warenkunde öffnen]` / `[+ In Warenkunde anlegen]` sowie `[Rezepthinweis übernehmen]` (fügt `> Rezepthinweis:`-Blöcke aus der `.taxo`-Datei ins aktive Rezept ein).
  * **Live-Vorschau:** Einfacher Klick auf eine Zutat öffnet direkt die Warenkunde-Ansicht.
* **Dezente `&Konflikt`-Hinweise:** Markiert im Seitenpanel, wenn zwei Zutaten mit `&Konflikt`-Beziehung im selben Rezept vorkommen.
* **Buch-Glossar (SchreibmaschinePY):** Behält den Export-Befehl für ein bebildertes Warenkunde-Glossar (inkl. `media:`-Bildnachweisen) bei.

### 3. Ein-Klick-Tausch (Vegan / Vegetarisch / Alternativen)

* Schlägt im `@Zutat`-Dialog passende Alternativen aus `&Ersatz` (und alternative Unterrezepte bei `@./...`) vor.
* Beim Tauschen wählt der Nutzer aus 3 Modi:
  1. **Im Rezept ersetzen:** Ändert die aktive `.cook`-Datei direkt.
  2. **Als Variante speichern:** Erstellt z. B. `Rezeptname (vegan).cook` inkl. passendem Tag in der einzeiligen `tags:`-Zeile.
  3. **Nur für heute / Einkaufsliste:** Sitzungsbasierte Ersetzung für die Live-Vorschau und die „Wagenkunde“-Einkaufslistengenerierung, ohne die Original-`.cook`-Datei oder die CookCLI-Kompatibilität von `.menu`-Dateien zu verändern.

### 4. Brücken zu Nährwerten & Apotheker-Etiketten

* **Nährwert-Assistent:** Button im Kopf-Formular ([Spec 001](../001-editor-komfort-diagnosen/spec.md)) berechnet `calories`, `protein`, `carbohydrate`, `fat` pro Portion aus `nutrition_per_100g` der gematchten `.taxo`-Dateien und `servings`.
  * Direkte Berechnung für Masse-/Volumen-Einheiten (`g`, `kg`, näherungsweise `ml`, `l`) + kleine Standard-Umrechnungstabelle für `EL`/`TL`.
  * Transparente Zusammenfassung, welche Zutaten mangels Gramm-Umrechnung oder fehlendem `.taxo`-Eintrag nicht eingerechnet wurden.
* **Apotheker-Etiketten:** Liefert botanischen Namen (`genus` + `epithet` + `author`), Familie, `#Pflanzenteil` und optional `.spice.jpg` an `templates/etiketten_a4.typ` (inkl. abwärtskompatibler Bild-Unterstützung in der Typst-Vorlage).

---

## Akzeptanzkriterien

- [x] Plugin läuft ohne Änderung an der Plugin-API v2.1; bei deaktiviertem Plugin bleibt der Kern vollständig fehlerfrei.
- [x] Doppelklick auf `@Zutat` (Rezept-Syntax), Hover (Kurzinfo) und `Strg+Klick` (Warenkunde) kollidieren nicht.
- [x] `TaxoCardEditor` rendert das Formular dynamisch aus `warenkunde.profile.toml` und speichert verlustfrei.
- [x] Nährwert-Assistent weist nicht berechenbare Zutaten transparent aus und schreibt valide flache YAML-Werte.
- [x] Alle 3 `&Ersatz`-Modi funktionieren sauber ohne unerwünschte Seiteneffekte auf `.cook`/`.menu`-Dateien.
