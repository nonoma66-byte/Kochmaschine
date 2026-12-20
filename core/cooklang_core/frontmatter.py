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

from cooklang_core.models import Nutrition, ParseDiagnostic

STANDARD_KEY_ORDER: tuple[str, ...] = (
    "title",
    "author",
    "source",
    "servings",
    "yield",
    "prep time",
    "cook time",
    "rest time",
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
_RE_ISOLATED_TILDE = re.compile(r"(?<!\w)~(?!\s*[^{}\n]*\{)")
_RE_MULTILINE_TAGS = re.compile(r"^tags\s*:\s*$", re.MULTILINE | re.IGNORECASE)
_RE_BLOCK_COMMENT = re.compile(r"\[-[\s\S]*?-\]")
_RE_LINE_COMMENT = re.compile(r"--[^\n]*")
_VALID_TIMER_UNITS = frozenset({"s", "min", "h"})


def _mask_comments(text: str) -> str:
    """Ersetzt Cooklang-Kommentare zeilen- und spaltentreu durch Leerzeichen."""

    def _keep_newlines(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))

    masked = _RE_BLOCK_COMMENT.sub(_keep_newlines, text)
    return _RE_LINE_COMMENT.sub(_keep_newlines, masked)


def _offset_to_line_col(text: str, offset: int) -> tuple[int, int]:
    """Berechnet 1-basierte Zeile und Spalte für einen Zeichen-Offset."""
    clamped = max(0, min(offset, len(text)))
    line = text.count("\n", 0, clamped) + 1
    line_start = text.rfind("\n", 0, clamped)
    col = clamped - line_start if line_start >= 0 else clamped + 1
    return line, col


def split_frontmatter_detailed(text: str) -> tuple[dict[str, Any], str, int]:
    """Trennt YAML-Frontmatter vom Body und liefert zusätzlich den Zeilen-Offset des Bodys."""
    normalized = (text or "").lstrip("\ufeff")
    match = _FRONTMATTER_RE.match(normalized)
    if not match:
        return {}, normalized, 0

    raw_yaml = match.group(1)
    body = normalized[match.end() :]
    body_line_offset = normalized[: match.end()].count("\n")
    try:
        loaded = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise ValueError(f"Ungültiges YAML-Frontmatter: {exc}") from exc

    if loaded is None:
        return {}, body, body_line_offset
    if not isinstance(loaded, dict):
        raise TypeError("YAML-Frontmatter muss ein Schlüssel-Wert-Objekt sein.")
    return {str(k).strip(): v for k, v in loaded.items()}, body, body_line_offset


def frontmatter_line_offset(text: str) -> int:
    """Liefert die Anzahl der Zeilen, die das YAML-Frontmatter vor dem Body einnimmt."""
    normalized = (text or "").lstrip("\ufeff")
    match = _FRONTMATTER_RE.match(normalized)
    if not match:
        return 0
    return normalized[: match.end()].count("\n")


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Trennt optionales YAML-Frontmatter sauber vom Cooklang-Body."""
    meta, body, _offset = split_frontmatter_detailed(text)
    return meta, body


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
    """Formatiert einen skalaren oder komplexen YAML-Wert sicher und verlustfrei."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if abs(value - round(value)) < 1e-9:
            return str(round(value))
        return f"{value:g}"
    if isinstance(value, (list, dict)):
        dumped = yaml.safe_dump(
            value,
            allow_unicode=True,
            default_flow_style=True,
            sort_keys=False,
            width=10_000,
        ).strip()
        return dumped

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
        elif isinstance(raw_v, (list, dict)):
            if raw_v:
                cleaned[k] = raw_v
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


def lint_cook_syntax(text: str) -> list[ParseDiagnostic]:
    """Prüft einen `.cook`-Quelltext zeilengenau auf Verstöße gegen CONSTITUTION.md §3.

    Liefert strukturierte `ParseDiagnostic`-Objekte (leer = vollständig konform).
    """
    diags: list[ParseDiagnostic] = []
    normalized = (text or "").lstrip("\ufeff")

    fm_match = _FRONTMATTER_RE.match(normalized)
    body_offset = 0
    if fm_match:
        raw_yaml = fm_match.group(1)
        yaml_start_line = 2  # Zeile 1 ist `---`
        m_tags = _RE_MULTILINE_TAGS.search(raw_yaml)
        if m_tags:
            rel_line, col = _offset_to_line_col(raw_yaml, m_tags.start())
            diags.append(
                ParseDiagnostic(
                    severity="warning",
                    line=yaml_start_line + rel_line - 1,
                    col=col,
                    message="YAML-Frontmatter: `tags` muss einzeilig kommasepariert sein (keine YAML-Liste).",
                    snippet=m_tags.group(0).strip(),
                    source="linter",
                    section="header",
                    field_name="tags",
                    fixable=True,
                )
            )
        try:
            meta, body, body_offset = split_frontmatter_detailed(normalized)
        except ValueError as exc:
            diags.append(
                ParseDiagnostic(
                    severity="error",
                    line=1,
                    col=1,
                    message=str(exc),
                    snippet="---",
                    source="linter",
                    section="header",
                )
            )
            return diags
        if "servings" in meta and _normalize_servings(meta["servings"]) is None:
            m_serv = re.search(r"^servings\s*:.*$", raw_yaml, re.MULTILINE | re.IGNORECASE)
            rel_line = _offset_to_line_col(raw_yaml, m_serv.start())[0] if m_serv else 1
            diags.append(
                ParseDiagnostic(
                    severity="warning",
                    line=yaml_start_line + rel_line - 1,
                    col=1,
                    message="YAML-Frontmatter: `servings` muss eine reine positive Zahl sein.",
                    snippet=m_serv.group(0).strip() if m_serv else "servings",
                    source="linter",
                    section="header",
                    field_name="servings",
                )
            )
    else:
        body = normalized

    masked_body = _mask_comments(body)

    for m in _RE_MD_HEADING.finditer(masked_body):
        rel_line, col = _offset_to_line_col(masked_body, m.start())
        diags.append(
            ParseDiagnostic(
                severity="warning",
                line=body_offset + rel_line,
                col=col,
                message="Markdown-Überschriften (`###`) entdeckt — bitte `== Abschnitt ==` verwenden.",
                snippet=body[m.start() : m.end()].strip(),
                source="linter",
                section="body",
            )
        )

    for m in _RE_MD_BOLD_ITALIC.finditer(masked_body):
        rel_line, col = _offset_to_line_col(masked_body, m.start())
        diags.append(
            ParseDiagnostic(
                severity="warning",
                line=body_offset + rel_line,
                col=col,
                message="Markdown-Fett/Kursiv (`**...**` / `*...*`) im Rezepttext nicht erlaubt.",
                snippet=body[m.start() : m.end()].strip(),
                source="linter",
                section="body",
            )
        )

    for m in _RE_DECIMAL_COMMA_QTY.finditer(masked_body):
        rel_line, col = _offset_to_line_col(masked_body, m.start())
        diags.append(
            ParseDiagnostic(
                severity="warning",
                line=body_offset + rel_line,
                col=col,
                message="Dezimalkomma in Mengenangabe `{...}` entdeckt — bitte Dezimalpunkt verwenden.",
                snippet=body[m.start() : m.end()].strip(),
                source="linter",
                section="body",
                fixable=True,
            )
        )

    for m in _RE_TIMER_UNIT.finditer(masked_body):
        unit = m.group(1).strip()
        if unit not in _VALID_TIMER_UNITS:
            rel_line, col = _offset_to_line_col(masked_body, m.start())
            diags.append(
                ParseDiagnostic(
                    severity="warning",
                    line=body_offset + rel_line,
                    col=col,
                    message=f"Ungültige Timer-Einheit `{unit}` (erlaubt sind nur `s`, `min`, `h`).",
                    snippet=body[m.start() : m.end()].strip(),
                    source="linter",
                    section="body",
                    fixable=True,
                )
            )

    for m in _RE_FORBIDDEN_COOKLANG_EXT.finditer(masked_body):
        rel_line, col = _offset_to_line_col(masked_body, m.start())
        diags.append(
            ParseDiagnostic(
                severity="warning",
                line=body_offset + rel_line,
                col=col,
                message="Nicht-standardisierte cooklang-rs-Erweiterung (`@-`, `@+`, `@&` oder `|`) entdeckt.",
                snippet=body[m.start() : m.end()].strip(),
                source="linter",
                section="body",
            )
        )

    for m in _RE_ISOLATED_TILDE.finditer(masked_body):
        rel_line, col = _offset_to_line_col(masked_body, m.start())
        line_start = body.rfind("\n", 0, m.start()) + 1
        line_end = body.find("\n", m.start())
        if line_end < 0:
            line_end = len(body)
        diags.append(
            ParseDiagnostic(
                severity="warning",
                line=body_offset + rel_line,
                col=col,
                message="Isoliertes `~` ohne `{Dauer%Einheit}` entdeckt — für Timer `~Name{15%min}` verwenden.",
                snippet=body[line_start:line_end].strip()[:80],
                source="linter",
                section="body",
            )
        )

    diags.sort(key=lambda d: (d.line, d.col))
    return diags


def validate_cook_syntax(text: str) -> list[str]:
    """Prüft einen `.cook`-Quelltext auf Verstöße gegen CONSTITUTION.md §3.

    Liefert eine Liste deutschsprachiger Warnungen (leer = vollständig konform).
    """
    return [d.message for d in lint_cook_syntax(text)]
