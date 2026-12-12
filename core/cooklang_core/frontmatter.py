"""Strenger YAML-Frontmatter-Reader/-Writer & Syntax-Validator gemäß CONSTITUTION.md §3.

Regeln:
- YAML-Kopf eingeschlossen durch `---` oben und unten.
- `servings` als reine Zahl (int/float).
- Flache Nährwerte pro Portion (`calories`, `protein`, `carbohydrate`, `fat`).
- `tags` zwingend als einzeilige Komma-Liste (niemals eingerückte YAML-Liste).
- Keine Markdown-Überschriften (`###`), kein `**fett**` / `*kursiv*`, keine Dezimalkommas in `{...}`,
  Timer nach `%` nur `s`, `min`, `h`, keine `cooklang-rs`-Sonderzeichen `@-`, `@+`, `@&`, `|`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

import yaml

from cooklang_core.models import Nutrition

STANDARD_KEY_ORDER: tuple[str, ...] = (
    "title",
    "author",
    "servings",
    "yield",
    "prep time",
    "cook time",
    "course",
    "calories",
    "protein",
    "carbohydrate",
    "fat",
    "tags",
)

_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_RE_MD_HEADING = re.compile(r"^\s*#{1,6}\s+\S", re.MULTILINE)
_RE_MD_BOLD_ITALIC = re.compile(r"(\*\*[^*\n]+\*\*|(?<!\*)\*[^*\n]+\*(?!\*))")
_RE_DECIMAL_COMMA_QTY = re.compile(r"\{[^{}\n]*\d,\d[^{}\n]*\}")
_RE_TIMER_UNIT = re.compile(r"~[^{}\n]*\{[^{}\n]*%([^}%\n]+)\}")
_RE_FORBIDDEN_COOKLANG_EXT = re.compile(r"(?:@[-+&]|\{[^{}\n]*\|[^{}\n]*\})")
_RE_MULTILINE_TAGS = re.compile(r"^tags\s*:\s*$", re.MULTILINE | re.IGNORECASE)
_VALID_TIMER_UNITS = frozenset({"s", "min", "h"})


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Trennt optionales YAML-Frontmatter sauber vom Cooklang-Body."""
    normalized = (text or "").lstrip("\ufeff")
    match = _FRONTMATTER_RE.match(normalized)
    if not match:
        return {}, normalized

    raw_yaml = match.group(1)
    body = normalized[match.end() :]
    try:
        loaded = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise ValueError(f"Ungültiges YAML-Frontmatter: {exc}") from exc

    if loaded is None:
        return {}, body
    if not isinstance(loaded, dict):
        raise TypeError("YAML-Frontmatter muss ein Schlüssel-Wert-Objekt sein.")
    return {str(k).strip(): v for k, v in loaded.items()}, body


def parse_tags(raw: Any) -> list[str]:
    """Normalisiert `tags` (einzeilig kommasepariert oder Liste) in eine bereinigte Liste."""
    if raw is None:
        return []
    if isinstance(raw, str):
        items = raw.split(",")
    elif isinstance(raw, Iterable):
        items = [str(item) for item in raw]
    else:
        items = [str(raw)]

    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = item.strip()
        if not clean:
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            result.append(clean)
    return result


def format_tags(tags: Iterable[str] | str | None) -> str:
    """Formatiert Tags streng als einzeilige, kommaseparierte Zeichenkette."""
    return ", ".join(parse_tags(tags))


def extract_nutrition(metadata: Mapping[str, Any]) -> Nutrition:
    """Liest die flachen Nährwert-Schlüssel aus dem Frontmatter."""
    low_map = {str(k).strip().lower(): v for k, v in metadata.items()}

    def _get(key: str) -> str:
        val = low_map.get(key)
        return str(val).strip() if val is not None else ""

    return Nutrition(
        calories=_get("calories"),
        protein=_get("protein"),
        carbohydrate=_get("carbohydrate"),
        fat=_get("fat"),
    )


def _format_scalar(value: Any) -> str:
    """Formatiert einen skalaren YAML-Wert einzeilig und sicher für Obsidian/CookCLI."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if abs(value - round(value)) < 1e-9:
            return str(round(value))
        return f"{value:g}"

    text = " ".join(str(value).splitlines()).strip()
    if not text:
        return '""'
    # Quoting nur wenn YAML-Steuerzeichen zu Fehlinterpretationen führen würden
    needs_quote = (
        text[0] in ("-", "?", ":", "[", "]", "{", "}", "#", "&", "*", "!", "|", ">", "'", '"', "%", "@", "`")
        or ": " in text
        or " #" in text
    )
    if needs_quote:
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


def _normalize_servings(raw: Any) -> int | float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    if isinstance(raw, float):
        if raw <= 0:
            return None
        return round(raw) if abs(raw - round(raw)) < 1e-9 else raw
    m = re.match(r"^\s*(\d+(?:[.,]\d+)?)", str(raw))
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    if val <= 0:
        return None
    return round(val) if abs(val - round(val)) < 1e-9 else val


def dump_frontmatter(metadata: Mapping[str, Any]) -> str:
    """Serialisiert Metadaten streng konform zu CONSTITUTION.md §3 als YAML-Frontmatter."""
    cleaned: dict[str, Any] = {}
    for raw_k, raw_v in metadata.items():
        k = str(raw_k).strip()
        if not k or raw_v is None:
            continue
        low = k.lower()
        if low == "tags":
            tag_str = format_tags(raw_v)
            if tag_str:
                cleaned["tags"] = tag_str
        elif low == "servings":
            serv = _normalize_servings(raw_v)
            if serv is not None:
                cleaned["servings"] = serv
        else:
            val_str = str(raw_v).strip() if not isinstance(raw_v, (int, float, bool)) else raw_v
            if val_str != "":
                cleaned[k] = val_str

    lines: list[str] = ["---"]
    written: set[str] = set()
    for key in STANDARD_KEY_ORDER:
        if key in cleaned:
            lines.append(f"{key}: {_format_scalar(cleaned[key])}")
            written.add(key)
    for key in sorted(k for k in cleaned if k not in written):
        lines.append(f"{key}: {_format_scalar(cleaned[key])}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def render_cook_document(metadata: Mapping[str, Any], body: str) -> str:
    """Fügt regelkonformes Frontmatter und Rezept-Body sauber zu einer `.cook`-Datei zusammen."""
    fm = dump_frontmatter(metadata) if metadata else ""
    clean_body = (body or "").lstrip("\r\n").rstrip() + "\n"
    if fm:
        return f"{fm}\n{clean_body}"
    return clean_body


def validate_cook_syntax(text: str) -> list[str]:
    """Prüft einen `.cook`-Quelltext auf Verstöße gegen CONSTITUTION.md §3.

    Liefert eine Liste deutschsprachiger Warnungen (leer = vollständig konform).
    """
    warnings: list[str] = []
    normalized = (text or "").lstrip("\ufeff")

    fm_match = _FRONTMATTER_RE.match(normalized)
    if fm_match:
        raw_yaml = fm_match.group(1)
        if _RE_MULTILINE_TAGS.search(raw_yaml):
            warnings.append("YAML-Frontmatter: `tags` muss einzeilig kommasepariert sein (keine YAML-Liste).")
        try:
            meta, body = split_frontmatter(normalized)
        except ValueError as exc:
            warnings.append(str(exc))
            return warnings
        if "servings" in meta and _normalize_servings(meta["servings"]) is None:
            warnings.append("YAML-Frontmatter: `servings` muss eine reine positive Zahl sein.")
    else:
        body = normalized

    if _RE_MD_HEADING.search(body):
        warnings.append("Markdown-Überschriften (`###`) entdeckt — bitte `== Abschnitt ==` verwenden.")
    if _RE_MD_BOLD_ITALIC.search(body):
        warnings.append("Markdown-Fett/Kursiv (`**...**` / `*...*`) im Rezepttext nicht erlaubt.")
    if _RE_DECIMAL_COMMA_QTY.search(body):
        warnings.append("Dezimalkomma in Mengenangabe `{...}` entdeckt — bitte Dezimalpunkt verwenden.")
    for m in _RE_TIMER_UNIT.finditer(body):
        unit = m.group(1).strip()
        if unit not in _VALID_TIMER_UNITS:
            warnings.append(f"Ungültige Timer-Einheit `{unit}` (erlaubt sind nur `s`, `min`, `h`).")
    if _RE_FORBIDDEN_COOKLANG_EXT.search(body):
        warnings.append("Nicht-standardisierte cooklang-rs-Erweiterung (`@-`, `@+`, `@&` oder `|`) entdeckt.")

    return warnings
