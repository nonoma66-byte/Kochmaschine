"""
Deklarativer Typst-Rückkanal-Parser (// @param ...).

Reines Standardbibliothek-Modul ohne GUI- oder App-Abhängigkeiten — direkt
wiederverwendbar in SchreibmaschinePY, Kochmaschine, TaxoLang-Editor und Screenmaschine.

Unterstützte Header-Syntax in .typ-Vorlagen:
    // @param <key> | <type[(args)]> | <label> [| default=<val>] [| meta=<meta_key>] [| group=<name>] [| hint=<text>]

Unterstützte Typen:
    - str
    - bool
    - int  oder int(min..max)
    - float oder float(min..max)
    - choice(a,b,c)
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_PARAM_LINE_RE = re.compile(r"^\s*//\s*@param\s+(.+?)\s*$")
_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_TYPE_RE = re.compile(r"^(str|bool|int|float|choice)(?:\((.*)\))?$", re.IGNORECASE)
_RANGE_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*\.\.\s*(-?\d+(?:\.\d+)?)\s*$")

_TRUE_TOKENS = frozenset({"true", "1", "yes", "ja", "on"})
_FALSE_TOKENS = frozenset({"false", "0", "no", "nein", "off", ""})


@dataclass(frozen=True)
class TypstParam:
    """Ein aus einer .typ-Vorlage deklarativ gelesener sys.inputs-Parameter."""

    key: str
    param_type: str  # "str" | "int" | "float" | "bool" | "choice"
    label: str
    default: str = ""
    choices: tuple[str, ...] = ()
    min_value: float | None = None
    max_value: float | None = None
    meta: str = ""
    group: str = ""
    hint: str = ""

    def default_as_bool(self) -> bool:
        return self.default.strip().lower() in _TRUE_TOKENS

    def default_as_int(self, fallback: int = 0) -> int:
        try:
            val = int(float(self.default.strip())) if self.default.strip() else fallback
        except ValueError:
            val = fallback
        if self.min_value is not None:
            val = max(int(self.min_value), val)
        if self.max_value is not None:
            val = min(int(self.max_value), val)
        return val

    def default_as_float(self, fallback: float = 0.0) -> float:
        try:
            val = float(self.default.strip()) if self.default.strip() else fallback
        except ValueError:
            val = fallback
        if self.min_value is not None:
            val = max(float(self.min_value), val)
        if self.max_value is not None:
            val = min(float(self.max_value), val)
        return val

    def resolve_initial_value(self, metadata: Mapping[str, Any] | None = None) -> str:
        """
        Bestimmt den Startwert für die UI: prüft zuerst eine optionale Metadaten-Zuordnung
        (auch kommagetrennte Fallback-Schlüssel wie 'titel,title') und fällt auf `default` zurück.
        """
        if self.meta and metadata:
            for meta_key in (m.strip() for m in self.meta.split(",") if m.strip()):
                raw = metadata.get(meta_key)
                if raw is None:
                    continue
                if isinstance(raw, bool):
                    val = "true" if raw else "false"
                else:
                    val = str(raw).strip()
                if val:
                    return val
        return self.default

    def format_typst_input(self, value: Any) -> str:
        """Konvertiert einen UI-/Python-Wert in das erwartete Typst-sys.inputs-Stringformat."""
        if self.param_type == "bool":
            if isinstance(value, str):
                return "true" if value.strip().lower() in _TRUE_TOKENS else "false"
            return "true" if bool(value) else "false"
        if self.param_type == "int":
            try:
                ival = int(value)
            except (TypeError, ValueError):
                ival = self.default_as_int()
            if self.min_value is not None:
                ival = max(int(self.min_value), ival)
            if self.max_value is not None:
                ival = min(int(self.max_value), ival)
            return str(ival)
        if self.param_type == "float":
            try:
                fval = float(value)
            except (TypeError, ValueError):
                fval = self.default_as_float()
            if self.min_value is not None:
                fval = max(float(self.min_value), fval)
            if self.max_value is not None:
                fval = min(float(self.max_value), fval)
            return f"{fval:g}"
        return str(value if value is not None else "")


def _parse_type_spec(
    type_spec: str,
    *,
    source: str,
    line_no: int,
) -> tuple[str, tuple[str, ...], float | None, float | None] | None:
    match = _TYPE_RE.match(type_spec.strip())
    if not match:
        logger.warning("%s:%d: Ungültige @param-Typangabe %r — übersprungen.", source, line_no, type_spec)
        return None

    ptype = match.group(1).lower()
    raw_args = match.group(2)

    if ptype in ("str", "bool"):
        if raw_args is not None and raw_args.strip():
            logger.warning("%s:%d: Unerwartete Argumente bei Typ %r — ignoriert.", source, line_no, type_spec)
        return ptype, (), None, None

    if ptype == "choice":
        if raw_args is None:
            logger.warning("%s:%d: Typ 'choice' benötigt Auswahlwerte choice(a,b,...) — übersprungen.", source, line_no)
            return None
        choices = tuple(item.strip() for item in raw_args.split(",") if item.strip())
        if not choices:
            logger.warning("%s:%d: Leere Auswahlliste in %r — übersprungen.", source, line_no, type_spec)
            return None
        return ptype, choices, None, None

    # int / float mit optionalem Bereich (min..max)
    min_val: float | None = None
    max_val: float | None = None
    if raw_args is not None and raw_args.strip():
        rmatch = _RANGE_RE.match(raw_args)
        if not rmatch:
            logger.warning("%s:%d: Ungültiger Zahlenbereich %r — übersprungen.", source, line_no, type_spec)
            return None
        try:
            lo = int(float(rmatch.group(1))) if ptype == "int" else float(rmatch.group(1))
            hi = int(float(rmatch.group(2))) if ptype == "int" else float(rmatch.group(2))
        except ValueError:
            logger.warning("%s:%d: Ungültige Zahlenwerte in %r — übersprungen.", source, line_no, type_spec)
            return None
        if lo > hi:
            logger.warning("%s:%d: Minimum größer als Maximum in %r — übersprungen.", source, line_no, type_spec)
            return None
        min_val = float(lo)
        max_val = float(hi)

    return ptype, (), min_val, max_val


def _normalize_default(
    ptype: str,
    raw_default: str,
    choices: tuple[str, ...],
    min_val: float | None,
    max_val: float | None,
    *,
    source: str,
    line_no: int,
) -> str:
    val = raw_default.strip()
    if ptype == "str":
        return val
    if ptype == "bool":
        low = val.lower()
        if low in _TRUE_TOKENS:
            return "true"
        if low in _FALSE_TOKENS:
            return "false"
        logger.warning("%s:%d: Ungültiger bool-Standardwert %r -> 'false'.", source, line_no, raw_default)
        return "false"
    if ptype == "choice":
        if val in choices:
            return val
        if val:
            logger.warning(
                "%s:%d: Standardwert %r nicht in Auswahl %s -> %r.",
                source,
                line_no,
                raw_default,
                choices,
                choices[0],
            )
        return choices[0]
    if ptype == "int":
        fallback = int(min_val) if min_val is not None else 0
        if not val:
            return str(fallback)
        try:
            ival = int(float(val))
        except ValueError:
            logger.warning("%s:%d: Ungültiger int-Standardwert %r -> %d.", source, line_no, raw_default, fallback)
            ival = fallback
        if min_val is not None:
            ival = max(int(min_val), ival)
        if max_val is not None:
            ival = min(int(max_val), ival)
        return str(ival)
    if ptype == "float":
        fallback_f = float(min_val) if min_val is not None else 0.0
        if not val:
            return f"{fallback_f:g}"
        try:
            fval = float(val)
        except ValueError:
            logger.warning("%s:%d: Ungültiger float-Standardwert %r -> %g.", source, line_no, raw_default, fallback_f)
            fval = fallback_f
        if min_val is not None:
            fval = max(float(min_val), fval)
        if max_val is not None:
            fval = min(float(max_val), fval)
        return f"{fval:g}"
    return val


def parse_typst_params_from_text(text: str, *, source: str = "<string>") -> list[TypstParam]:
    """
    Parst alle gültigen `// @param ...`-Deklarationen aus einem Typst-Quelltext.
    Fehlerhafte Zeilen werden protokolliert und sicher übersprungen.
    """
    params: list[TypstParam] = []
    seen_keys: set[str] = set()

    for line_no, line in enumerate(text.splitlines(), start=1):
        match = _PARAM_LINE_RE.match(line)
        if not match:
            continue

        body = match.group(1)
        parts = [p.strip() for p in body.split("|")]
        if len(parts) < 3:
            logger.warning(
                "%s:%d: Unvollständige @param-Zeile (mindestens Name | Typ | Label erwartet) — übersprungen.",
                source,
                line_no,
            )
            continue

        key, type_spec, label = parts[0], parts[1], parts[2]
        if not _KEY_RE.match(key):
            logger.warning("%s:%d: Ungültiger Parameter-Schlüssel %r — übersprungen.", source, line_no, key)
            continue
        if key in seen_keys:
            logger.warning("%s:%d: Doppelter Parameter-Schlüssel %r — übersprungen.", source, line_no, key)
            continue
        if not label:
            label = key

        parsed_type = _parse_type_spec(type_spec, source=source, line_no=line_no)
        if parsed_type is None:
            continue
        ptype, choices, min_val, max_val = parsed_type

        opts: dict[str, str] = {"default": "", "meta": "", "group": "", "hint": ""}
        for raw_opt in parts[3:]:
            if not raw_opt:
                continue
            if "=" not in raw_opt:
                logger.warning("%s:%d: Ungültige @param-Option %r — ignoriert.", source, line_no, raw_opt)
                continue
            opt_key, opt_val = raw_opt.split("=", 1)
            opt_key = opt_key.strip().lower()
            if opt_key in opts:
                opts[opt_key] = opt_val.strip()
            else:
                logger.warning("%s:%d: Unbekannte @param-Option %r — ignoriert.", source, line_no, opt_key)

        default_val = _normalize_default(
            ptype,
            opts["default"],
            choices,
            min_val,
            max_val,
            source=source,
            line_no=line_no,
        )

        seen_keys.add(key)
        params.append(
            TypstParam(
                key=key,
                param_type=ptype,
                label=label,
                default=default_val,
                choices=choices,
                min_value=min_val,
                max_value=max_val,
                meta=opts["meta"],
                group=opts["group"],
                hint=opts["hint"],
            )
        )

    return params


def parse_typst_params(template_path: Path | str) -> list[TypstParam]:
    """Liest und parst alle `// @param`-Deklarationen einer `.typ`-Vorlagendatei fehlertolerant."""
    path = Path(template_path)
    if not path.is_file():
        return []
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.warning("Typst-Vorlage %s konnte nicht gelesen werden: %s", path, exc)
        return []
    return parse_typst_params_from_text(content, source=str(path))


def group_typst_params(
    params: Iterable[TypstParam],
    default_group: str = "Allgemein",
) -> list[tuple[str, list[TypstParam]]]:
    """Gruppiert Parameter stabil in ihrer Deklarationsreihenfolge nach `group`."""
    grouped: dict[str, list[TypstParam]] = {}
    for param in params:
        grp = param.group.strip() or default_group
        grouped.setdefault(grp, []).append(param)
    return list(grouped.items())


def _self_test() -> None:
    sample = """
    // @param font_family | choice(serif,sans,cmr) | Schriftfamilie | default=serif | group=Typografie
    // @param justify     | bool | Blocksatz | default=true | group=Typografie
    // @param header_text | str | Kopfzeilentext | default= | meta=titel | group=Kopfzeile | hint=Freitext
    // @param start_page  | int(1..999) | Startseite | default=1 | group=Kopfzeile
    // @param margin_top  | float(8..45) | Rand oben | default=25.5 | group=Ränder
    // @param kaputt | unknown(1,2) | Darf übersprungen werden
    // @param unvollstaendig | str
    """
    parsed = parse_typst_params_from_text(sample, source="<selftest>")
    assert [p.key for p in parsed] == ["font_family", "justify", "header_text", "start_page", "margin_top"]
    assert parsed[0].choices == ("serif", "sans", "cmr")
    assert parsed[1].default_as_bool() is True
    assert parsed[2].resolve_initial_value({"titel": "Mein Artikel"}) == "Mein Artikel"
    assert parsed[3].default_as_int() == 1
    assert parsed[4].default_as_float() == 25.5
    print(f"Selbsttest bestanden: {len(parsed)} gültige Parameter erkannt.")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for arg in sys.argv[1:]:
            found = parse_typst_params(arg)
            print(f"{arg}: {len(found)} Parameter")
            for p in found:
                print(f"  - {p.key} ({p.param_type}): {p.label} [default={p.default!r}, group={p.group!r}]")
    else:
        _self_test()
