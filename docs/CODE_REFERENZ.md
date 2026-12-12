# Code-Referenz: KochmaschinePY

- **Version:** `v0.1.0.0`
- **Generator:** `uv run python desktop/tools/generate_docs.py`

> Automatisch und deterministisch aus Python-AST (`ast`) und Typst-Vorlagen generiert.

## Bereiche

| Bereich | Referenzdatei | Umfang |
| :--- | :--- | :--- |
| **Einstieg & Werkzeuge** (`desktop/main.py`, `desktop/tools/`) | [referenz/root.md](referenz/root.md) | 2 Python-Dateien |
| **Kernlogik** (`core/cooklang_core/` & `desktop/core/`) | [referenz/core.md](referenz/core.md) | 17 Module |
| **Benutzeroberfläche** (`desktop/ui/`) | [referenz/ui.md](referenz/ui.md) | 16 Module |
| **Plugins** (`desktop/plugins/`, API v2.1) | [referenz/plugins.md](referenz/plugins.md) | 1 Plugins |
| **Assets & Typst-Vorlagen** (`templates/` & `desktop/assets/`) | [referenz/assets.md](referenz/assets.md) | 4 `.typ`-Vorlagen |

## Pflegehinweis

```powershell
# Referenzdateien neu erzeugen
uv run python desktop/tools/generate_docs.py

# Referenz + Versionsnummern & markierte Abschnitte in README.md / README.en.md abgleichen
uv run python desktop/tools/generate_docs.py --sync-readme

# Prüfen, ob alle generierten Dateien aktuell sind (ohne Änderungen zu schreiben)
uv run python desktop/tools/generate_docs.py --check
```
