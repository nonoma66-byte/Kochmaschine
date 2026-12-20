"""Cooklang-Parser & Portionsskalierung auf Basis von `cooklang-rs` (`cook2json`).

Null Qt-Abhängigkeiten — gemeinsam nutzbar in Desktop, SchreibmaschinePY-Plugin und Tests.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from cooklang_core.frontmatter import (
    _FRONTMATTER_RE,
    _RE_MULTILINE_TAGS,
    _mask_comments,
    _offset_to_line_col,
    extract_nutrition,
    frontmatter_line_offset,
    lint_cook_syntax,
    parse_tags,
    render_cook_document,
    split_frontmatter,
)
from cooklang_core.models import (
    Cookware,
    Ingredient,
    ParseDiagnostic,
    Recipe,
    Section,
    Step,
    StepToken,
    Timer,
)

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_RE_LEADING_NUMBER = re.compile(r"^\s*(\d+(?:[.,]\d+)?)")
_RE_FRACTION = re.compile(r"^\s*(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)\s*$")

UNIT_NORMALIZATION_MAP: dict[str, str] = {
    "g": "g",
    "gr": "g",
    "gr.": "g",
    "gram": "g",
    "grams": "g",
    "gramm": "g",
    "kg": "kg",
    "kilo": "kg",
    "kilogram": "kg",
    "kilogramm": "kg",
    "mg": "mg",
    "ml": "ml",
    "milliliter": "ml",
    "millilitre": "ml",
    "cl": "cl",
    "dl": "dl",
    "l": "l",
    "liter": "l",
    "litre": "l",
    "el": "EL",
    "esslöffel": "EL",
    "essloeffel": "EL",
    "tbsp": "EL",
    "tbsp.": "EL",
    "tablespoon": "EL",
    "tablespoons": "EL",
    "tl": "TL",
    "teelöffel": "TL",
    "teeloeffel": "TL",
    "tsp": "TL",
    "tsp.": "TL",
    "teaspoon": "TL",
    "teaspoons": "TL",
    "stk": "Stk.",
    "stk.": "Stk.",
    "stück": "Stk.",
    "stueck": "Stk.",
    "pc": "Stk.",
    "pcs": "Stk.",
    "piece": "Stk.",
    "pieces": "Stk.",
    "prise": "Prise",
    "prisen": "Prise",
    "pinch": "Prise",
    "pinches": "Prise",
    "bund": "Bund",
    "bunch": "Bund",
    "zehe": "Zehe",
    "zehen": "Zehen",
    "clove": "Zehe",
    "cloves": "Zehen",
    "zweig": "Zweig",
    "zweige": "Zweige",
    "tasse": "Tasse",
    "tassen": "Tassen",
    "cup": "Tasse",
    "cups": "Tassen",
}


_TIMER_UNIT_MAP: dict[str, str] = {
    "s": "s",
    "sek": "s",
    "sek.": "s",
    "sekunde": "s",
    "sekunden": "s",
    "sec": "s",
    "sec.": "s",
    "secs": "s",
    "second": "s",
    "seconds": "s",
    "min": "min",
    "min.": "min",
    "m": "min",
    "minute": "min",
    "minutes": "min",
    "minuten": "min",
    "h": "h",
    "hr": "h",
    "hrs": "h",
    "hour": "h",
    "hours": "h",
    "std": "h",
    "std.": "h",
    "stunde": "h",
    "stunden": "h",
}

_TIMER_DAY_UNITS: frozenset[str] = frozenset({"d", "day", "days", "tag", "tage", "tagen"})
_TIMER_LONG_UNITS: dict[str, str] = {
    "w": "Wochen",
    "wk": "Wochen",
    "wks": "Wochen",
    "week": "Woche",
    "weeks": "Wochen",
    "woche": "Woche",
    "wochen": "Wochen",
    "mo": "Monate",
    "mon": "Monate",
    "month": "Monat",
    "months": "Monate",
    "monat": "Monat",
    "monate": "Monate",
    "monaten": "Monaten",
    "y": "Jahre",
    "yr": "Jahre",
    "yrs": "Jahre",
    "year": "Jahr",
    "years": "Jahre",
    "jahr": "Jahr",
    "jahre": "Jahre",
    "jahren": "Jahren",
}

_RE_TIMER_CONSTRUCT = re.compile(
    r"~(?P<name>[^@#~\n{}]*)\{(?P<qty>[^{}%\n]*?)(?:%(?P<unit>[^{}%\n]+))?\}"
)
_RE_BRACED_DECIMAL_COMMA = re.compile(r"\{[^{}\n]*\d+,\d+[^{}\n]*\}")


class CooklangParseError(RuntimeError):
    """Wird geworfen, wenn `cook2json` fehlt oder eine `.cook`-Datei nicht geparst werden kann."""

    def __init__(self, message: str, *, diagnostics: list[ParseDiagnostic] | None = None) -> None:
        super().__init__(message)
        self.diagnostics: list[ParseDiagnostic] = list(diagnostics or [])


def format_timer_german(
    quantity: float | None,
    unit: str,
    *,
    quantity_text: str = "",
) -> str:
    """Formatiert Timer-Einheiten (`s`/`min`/`h`) auf Deutsch (inkl. `2 Tage (48 h)` ab 48 h)."""
    u = (unit or "").strip().lower()
    q_txt = quantity_text.strip() or format_quantity(quantity)
    if not q_txt and not u:
        return ""
    if u == "s":
        return f"{q_txt} Sek.".strip()
    if u == "min":
        return f"{q_txt} Min.".strip()
    if u == "h":
        if quantity is not None and quantity >= 48.0:
            days = quantity / 24.0
            days_txt = format_quantity(days)
            hours_txt = format_quantity(quantity)
            return f"{days_txt} Tage ({hours_txt} h)"
        return f"{q_txt} Std.".strip()
    return f"{q_txt} {unit.strip()}".strip()


def _format_cook_number(value: float) -> str:
    """Formatiert eine Zahl mit Punkt für standardkonforme Cooklang-Syntax."""
    if abs(value - round(value)) < 1e-6:
        return str(round(value))
    return f"{value:.3f}".rstrip("0").rstrip(".")


def preprocess_cook_source(source: str) -> tuple[str, list[ParseDiagnostic], list[str]]:
    """Normalisiert Timer-Varianten & Dezimalkommas im Speicher vor `cook2json`.

    Liefert `(bereinigter_quelltext, warnungen, langzeit_hinweise)`.
    """
    normalized = (source or "").lstrip("\ufeff")
    fm_match = _FRONTMATTER_RE.match(normalized)
    if fm_match:
        prefix = normalized[: fm_match.end()]
        body = normalized[fm_match.end() :]
        body_offset = prefix.count("\n")
    else:
        prefix = ""
        body = normalized
        body_offset = 0

    masked = _mask_comments(body)
    replacements: list[tuple[int, int, str]] = []
    diags: list[ParseDiagnostic] = []
    long_term_hints: list[str] = []
    handled_spans: list[tuple[int, int]] = []

    # 1. Timer normalisieren (~...{...%...})
    for m in _RE_TIMER_CONSTRUCT.finditer(masked):
        start, end = m.span()
        raw_token = body[start:end]
        raw_name = body[m.start("name") : m.end("name")]
        raw_qty = body[m.start("qty") : m.end("qty")]
        raw_unit = body[m.start("unit") : m.end("unit")] if m.group("unit") is not None else ""

        rel_line, col = _offset_to_line_col(masked, start)
        abs_line = body_offset + rel_line

        qty_clean = re.sub(r"(\d+),(\d+)", r"\1.\2", raw_qty.strip())
        comma_changed = qty_clean != raw_qty.strip()
        unit_stripped = raw_unit.strip()
        unit_low = unit_stripped.lower()

        if not unit_stripped:
            if comma_changed:
                new_tok = f"~{raw_name}{{{qty_clean}}}"
                replacements.append((start, end, new_tok))
                handled_spans.append((start, end))
                diags.append(
                    ParseDiagnostic(
                        severity="warning",
                        line=abs_line,
                        col=col,
                        message=f"Dezimalkomma im Timer korrigiert: `{raw_token}` → `{new_tok}`.",
                        snippet=raw_token,
                        source="normalizer",
                        section="body",
                        fixable=True,
                    )
                )
            continue

        # a) Langzeiteinheiten (Wochen / Monate / Jahre) → Klartext-Meilenstein statt Countdown
        if unit_low in _TIMER_LONG_UNITS:
            de_unit = _TIMER_LONG_UNITS[unit_low]
            qty_disp = qty_clean.replace(".", ",")
            label = raw_name.strip()
            plain_repl = f"{label} ({qty_disp} {de_unit})" if label else f"{qty_disp} {de_unit}"
            replacements.append((start, end, plain_repl))
            handled_spans.append((start, end))
            long_term_hints.append(plain_repl)
            diags.append(
                ParseDiagnostic(
                    severity="warning",
                    line=abs_line,
                    col=col,
                    message=(
                        f"Langzeit-Angabe `{raw_token}` als Meilenstein (`{plain_repl}`) behandelt — "
                        "für lange Ruhezeiten bitte Fließtext + `rest time` im Kopf verwenden."
                    ),
                    snippet=raw_token,
                    source="normalizer",
                    section="body",
                    fixable=True,
                )
            )
            continue

        # b) Tage (d/Tag/Tage) → Wert * 24 h
        if unit_low in _TIMER_DAY_UNITS:
            val = parse_quantity(qty_clean)
            if val is not None and val > 0:
                hours = _format_cook_number(val * 24.0)
                new_tok = f"~{raw_name}{{{hours}%h}}"
                replacements.append((start, end, new_tok))
                handled_spans.append((start, end))
                diags.append(
                    ParseDiagnostic(
                        severity="warning",
                        line=abs_line,
                        col=col,
                        message=(
                            f"Timer in Tagen automatisch umgerechnet: `{raw_token}` → `{new_tok}` "
                            "(erlaubt sind nur `s`, `min`, `h`)."
                        ),
                        snippet=raw_token,
                        source="normalizer",
                        section="body",
                        fixable=True,
                    )
                )
                continue

        # c) Deutsche/englische Varianten (sek/Minuten/Std → s/min/h) oder Komma → Punkt
        mapped_unit = _TIMER_UNIT_MAP.get(unit_low)
        if mapped_unit is not None and (mapped_unit != unit_stripped or comma_changed):
            new_tok = f"~{raw_name}{{{qty_clean}%{mapped_unit}}}"
            replacements.append((start, end, new_tok))
            handled_spans.append((start, end))
            diags.append(
                ParseDiagnostic(
                    severity="warning",
                    line=abs_line,
                    col=col,
                    message=f"Timer normalisiert: `{raw_token}` → `{new_tok}`.",
                    snippet=raw_token,
                    source="normalizer",
                    section="body",
                    fixable=True,
                )
            )

    # 2. Dezimalkommas in übrigen `{...}`-Mengenangaben (z. B. `@Mehl{1,5%EL}`)
    for m in _RE_BRACED_DECIMAL_COMMA.finditer(masked):
        start, end = m.span()
        if any(hs <= start and end <= he for hs, he in handled_spans):
            continue
        raw_brace = body[start:end]
        fixed_brace = re.sub(r"(\d+),(\d+)", r"\1.\2", raw_brace)
        if fixed_brace == raw_brace:
            continue
        rel_line, col = _offset_to_line_col(masked, start)
        replacements.append((start, end, fixed_brace))
        diags.append(
            ParseDiagnostic(
                severity="warning",
                line=body_offset + rel_line,
                col=col,
                message=f"Dezimalkomma in Menge korrigiert: `{raw_brace}` → `{fixed_brace}`.",
                snippet=raw_brace,
                source="normalizer",
                section="body",
                fixable=True,
            )
        )

    if not replacements:
        return normalized, diags, long_term_hints

    replacements.sort(key=lambda item: item[0])
    chunks: list[str] = []
    pos = 0
    for start, end, repl in replacements:
        if start < pos:
            continue
        chunks.append(body[pos:start])
        chunks.append(repl)
        pos = end
    chunks.append(body[pos:])
    rebuilt_body = "".join(chunks)
    diags.sort(key=lambda d: (d.line, d.col))
    return prefix + rebuilt_body, diags, long_term_hints


def cleanup_cook_source(source: str) -> tuple[str, int]:
    """Bereinigt automatisch korrigierbare Syntax-Abweichungen (1-Klick „In Datei bereinigen“).

    Liefert `(bereinigter_text, anzahl_korrekturen)`.
    """
    cleaned, norm_diags, _hints = preprocess_cook_source(source)
    changes = len(norm_diags)

    # Optional: mehrzeiliges `tags:` im Frontmatter einzeilig bereinigen
    fm_match = _FRONTMATTER_RE.match(cleaned)
    if fm_match and _RE_MULTILINE_TAGS.search(fm_match.group(1)):
        try:
            meta, body = split_frontmatter(cleaned)
            cleaned = render_cook_document(meta, body)
            changes += 1
        except (ValueError, TypeError):
            pass

    return cleaned, changes


def normalize_unit(unit: str | None) -> str:
    """Vereinheitlicht gängige Koch-Einheiten (z. B. `tbsp` → `EL`, `gramm` → `g`)."""
    raw = (unit or "").strip()
    if not raw:
        return ""
    return UNIT_NORMALIZATION_MAP.get(raw.lower(), raw)


def parse_quantity(value: Any) -> float | None:
    """Parst Zahlen, Dezimal-Strings (`1.5`/`1,5`) und Brüche (`1/2`, `1 1/2`) zu float."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return None
    m_frac = _RE_FRACTION.match(s)
    if m_frac:
        whole = int(m_frac.group(1)) if m_frac.group(1) else 0
        num = int(m_frac.group(2))
        den = int(m_frac.group(3))
        if den != 0:
            return whole + (num / den)
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def format_quantity(value: float | None, *, decimal_comma: bool = True) -> str:
    """Formatiert Mengen sauber ohne Floating-Point-Artefakte."""
    if value is None:
        return ""
    if abs(value - round(value)) < 1e-6:
        return str(round(value))
    txt = f"{value:.2f}".rstrip("0").rstrip(".")
    return txt.replace(".", ",") if decimal_comma else txt


def resolve_cook2json_binary(explicit_path: Path | str | None = None) -> Path | None:
    """Sucht das `cook2json`-Binary (Umgebung, Nuitka/Frozen, Benutzerordner, Dev-Assets, Cargo, PATH)."""
    if explicit_path is not None:
        p = Path(explicit_path).expanduser().resolve()
        if p.is_file():
            return p

    env_override = os.environ.get("COOK2JSON_BIN", "").strip()
    if env_override:
        p = Path(env_override).expanduser().resolve()
        if p.is_file():
            return p

    exe_name = "cook2json.exe" if os.name == "nt" else "cook2json"
    candidates: list[Path] = []

    # 1. Nuitka (--standalone) / Frozen-Executable: <dist>/assets/bin/cook2json.exe
    exe_dir = Path(sys.executable).resolve().parent
    candidates.append(exe_dir / "assets" / "bin" / exe_name)
    candidates.append(exe_dir / exe_name)

    # 2. Benutzer-Override (%APPDATA%\KochmaschinePY\bin\cook2json.exe)
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        candidates.append(Path(appdata) / "KochmaschinePY" / "bin" / exe_name)
    else:
        candidates.append(Path.home() / ".config" / "KochmaschinePY" / "bin" / exe_name)

    # 3. Monorepo-Dev-Pfade & Nachbar-Repo
    repo_root = Path(__file__).resolve().parent.parent.parent
    candidates.extend(
        [
            repo_root / "desktop" / "assets" / "bin" / exe_name,
            repo_root / "tools" / "cook2json" / "target" / "release" / exe_name,
            repo_root / "tools" / "cook2json" / "target" / "debug" / exe_name,
            repo_root / "assets" / "bin" / exe_name,
            repo_root.parent / "Schreibmaschine" / "assets" / "bin" / exe_name,
        ]
    )
    for cand in candidates:
        if cand.is_file():
            return cand

    hit = shutil.which(exe_name) or shutil.which("cook2json")
    if hit and Path(hit).is_file():
        return Path(hit)
    return None


def _run_cook2json(source: str, *, binary_path: Path | str | None = None, timeout: int = 15) -> dict[str, Any]:
    exe = resolve_cook2json_binary(binary_path)
    if exe is None:
        raise CooklangParseError(
            "cook2json-Binary nicht gefunden. Bitte `cargo build --release --manifest-path tools/cook2json/Cargo.toml` "
            "ausführen oder `COOK2JSON_BIN` setzen."
        )

    try:
        proc = subprocess.run(
            [str(exe), "-"],
            input=source,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=_SUBPROCESS_FLAGS,
        )
    except FileNotFoundError as exc:
        raise CooklangParseError(f"cook2json nicht ausführbar: {exe}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CooklangParseError("Zeitüberschreitung beim Ausführen von cook2json.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise CooklangParseError(err or f"cook2json meldete Fehlercode {proc.returncode}.")

    raw = (proc.stdout or "").strip()
    if not raw:
        raise CooklangParseError("cook2json lieferte keine JSON-Ausgabe.")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CooklangParseError(f"Ungültiges JSON von cook2json: {exc}") from exc

    if not isinstance(data, dict):
        raise CooklangParseError("cook2json lieferte kein JSON-Objekt.")
    return data


def _extract_servings(metadata: dict[str, Any]) -> float | None:
    for key in ("servings", "Servings", "portionen", "Portionen"):
        if key in metadata:
            q = parse_quantity(metadata[key])
            if q and q > 0:
                return q
            m = _RE_LEADING_NUMBER.match(str(metadata[key]))
            if m:
                q2 = parse_quantity(m.group(1))
                if q2 and q2 > 0:
                    return q2
    return None


def _build_ingredient(raw: dict[str, Any], do_norm_units: bool) -> Ingredient:
    raw_qty = raw.get("quantity")
    q = parse_quantity(raw_qty)
    qty_text = format_quantity(q) if q is not None else (str(raw_qty).strip() if raw_qty is not None else "")
    raw_unit = raw.get("units") if "units" in raw else raw.get("unit", "")
    unit = normalize_unit(raw_unit) if do_norm_units else str(raw_unit or "").strip()
    return Ingredient(
        name=str(raw.get("name", "")).strip(),
        quantity=q,
        quantity_text=qty_text,
        unit=unit,
        note=str(raw.get("note") or "").strip(),
        fixed=bool(raw.get("fixed", False)),
    )


def _build_token(raw: dict[str, Any], do_norm_units: bool) -> StepToken:
    ttype = str(raw.get("type", "text"))
    if ttype in ("text", "note"):
        return StepToken(type=ttype, value=str(raw.get("value", "")))
    if ttype == "ingredient":
        ing = _build_ingredient(raw, do_norm_units)
        return StepToken(
            type="ingredient",
            name=ing.name,
            quantity=ing.quantity,
            quantity_text=ing.quantity_text,
            unit=ing.unit,
            note=ing.note,
            fixed=ing.fixed,
        )
    if ttype == "cookware":
        q = parse_quantity(raw.get("quantity"))
        return StepToken(
            type="cookware",
            name=str(raw.get("name", "")).strip(),
            quantity=q,
            quantity_text=format_quantity(q) if q is not None else "",
            note=str(raw.get("note") or "").strip(),
        )
    if ttype == "timer":
        q = parse_quantity(raw.get("quantity"))
        return StepToken(
            type="timer",
            name=str(raw.get("name") or "").strip(),
            quantity=q,
            quantity_text=format_quantity(q) if q is not None else "",
            unit=str(raw.get("units") or raw.get("unit") or "").strip(),
        )
    return StepToken(type="text", value=str(raw.get("value", "")))


def _parse_cook2json_diagnostics(
    raw_items: Any,
    *,
    fm_line_offset: int,
) -> list[ParseDiagnostic]:
    out: list[ParseDiagnostic] = []
    if not isinstance(raw_items, list):
        return out
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        sev = str(item.get("severity") or "error").strip().lower()
        if sev not in ("error", "warning"):
            sev = "error"
        line = max(1, int(item.get("line") or 1))
        col = max(1, int(item.get("col") or 1))
        msg = str(item.get("message") or "").strip()
        snippet = str(item.get("snippet") or "").strip()
        section = "header" if (fm_line_offset > 0 and line <= fm_line_offset) else "body"
        out.append(
            ParseDiagnostic(
                severity=sev,
                line=line,
                col=col,
                message=msg or "Unbekannter Parser-Hinweis.",
                snippet=snippet,
                source="parser",
                section=section,
            )
        )
    return out


def _merge_diagnostics(
    parser_diags: list[ParseDiagnostic],
    norm_diags: list[ParseDiagnostic],
    lint_diags: list[ParseDiagnostic],
) -> list[ParseDiagnostic]:
    """Führt Parser-, Normalizer- und Linter-Diagnosen dublettenfrei zusammen."""
    merged: list[ParseDiagnostic] = [*parser_diags, *norm_diags]
    norm_lines_fixable = {d.line for d in norm_diags if d.fixable}

    for d in lint_diags:
        # Linter-Warnung für bereits vom Normalizer mit Ersatztext gemeldete Zeile nicht doppelt anzeigen
        if d.fixable and d.section == "body" and d.line in norm_lines_fixable:
            continue
        merged.append(d)

    merged.sort(key=lambda d: (0 if d.severity == "error" else 1, d.line, d.col))
    return merged


def parse_recipe_text(
    source: str,
    *,
    path: Path | None = None,
    target_servings: float | None = None,
    scale_factor: float | None = None,
    normalize_units: bool = True,
    binary_path: Path | str | None = None,
) -> Recipe:
    """Parst einen `.cook`-Quelltext über `cooklang-rs` (`cook2json`) in ein `Recipe`-Modell."""
    preprocessed, norm_diags, long_term_hints = preprocess_cook_source(source)
    raw_json = _run_cook2json(preprocessed, binary_path=binary_path)

    fm_offset = frontmatter_line_offset(source)
    parser_diags = _parse_cook2json_diagnostics(
        raw_json.get("diagnostics"),
        fm_line_offset=fm_offset,
    )
    lint_diags = lint_cook_syntax(source)
    all_diagnostics = _merge_diagnostics(parser_diags, norm_diags, lint_diags)

    has_content = bool(
        raw_json.get("sections") or raw_json.get("ingredients") or raw_json.get("metadata")
    )
    if raw_json.get("ok") is False and not has_content:
        first_msg = next(
            (f"Zeile {d.line}: {d.message}" for d in all_diagnostics if d.severity == "error"),
            "Fehler beim Parsen der Cooklang-Datei.",
        )
        raise CooklangParseError(first_msg, diagnostics=all_diagnostics)

    # Metadaten aus cook2json mit sauberem Frontmatter zusammenführen
    fm_meta: dict[str, Any] = {}
    try:
        fm_meta, _ = split_frontmatter(source)
    except ValueError:
        pass
    metadata = dict(raw_json.get("metadata") or {})
    for k, v in fm_meta.items():
        metadata.setdefault(k, v)

    low_meta = {str(k).strip().lower(): v for k, v in metadata.items()}
    title = str(low_meta.get("title") or low_meta.get("name") or "").strip()
    if not title:
        title = path.stem.replace("_", " ") if path is not None else "Unbenanntes Rezept"

    base_servings = _extract_servings(metadata)
    nutrition = extract_nutrition(metadata)
    tags = parse_tags(low_meta.get("tags"))

    ingredients = [
        _build_ingredient(item, normalize_units)
        for item in (raw_json.get("ingredients") or [])
        if isinstance(item, dict)
    ]
    cookware = [
        Cookware(
            name=str(item.get("name", "")).strip(),
            quantity=parse_quantity(item.get("quantity")),
            quantity_text=format_quantity(parse_quantity(item.get("quantity"))),
            note=str(item.get("note") or "").strip(),
        )
        for item in (raw_json.get("cookware") or [])
        if isinstance(item, dict)
    ]
    timers = [
        Timer(
            name=str(item.get("name") or "").strip(),
            quantity=parse_quantity(item.get("quantity")),
            quantity_text=format_quantity(parse_quantity(item.get("quantity"))),
            unit=str(item.get("units") or item.get("unit") or "").strip(),
        )
        for item in (raw_json.get("timers") or [])
        if isinstance(item, dict)
    ]

    sections: list[Section] = []
    notes: list[str] = []
    for raw_sec in raw_json.get("sections") or []:
        if not isinstance(raw_sec, dict):
            continue
        sec_steps: list[Step] = []
        for raw_step in raw_sec.get("steps") or []:
            if not isinstance(raw_step, list):
                continue
            tokens = [_build_token(tok, normalize_units) for tok in raw_step if isinstance(tok, dict)]
            is_note = bool(tokens) and all(t.type == "note" for t in tokens)
            step = Step(tokens=tokens, is_note=is_note)
            sec_steps.append(step)
            if is_note:
                note_txt = step.plain_text()
                if note_txt:
                    notes.append(note_txt)
        sections.append(Section(name=str(raw_sec.get("name") or "").strip(), steps=sec_steps))

    recipe = Recipe(
        title=title,
        path=path.resolve() if path is not None else None,
        author=str(low_meta.get("author") or "").strip(),
        source=str(low_meta.get("source") or "").strip(),
        servings=base_servings,
        base_servings=base_servings,
        yield_text=str(low_meta.get("yield") or "").strip(),
        prep_time=str(low_meta.get("prep time") or low_meta.get("prep_time") or "").strip(),
        cook_time=str(low_meta.get("cook time") or low_meta.get("cook_time") or "").strip(),
        rest_time=str(low_meta.get("rest time") or low_meta.get("rest_time") or "").strip(),
        course=str(low_meta.get("course") or "").strip(),
        tags=tags,
        nutrition=nutrition,
        metadata=metadata,
        ingredients=ingredients,
        cookware=cookware,
        timers=timers,
        sections=sections,
        notes=notes,
        diagnostics=all_diagnostics,
        long_term_hints=long_term_hints,
        scale_factor=1.0,
    )

    if target_servings is not None or scale_factor is not None:
        return scale_recipe(recipe, target_servings=target_servings, scale_factor=scale_factor)
    return recipe


def parse_recipe_file(
    path: Path | str,
    *,
    target_servings: float | None = None,
    scale_factor: float | None = None,
    normalize_units: bool = True,
    binary_path: Path | str | None = None,
) -> Recipe:
    """Liest und parst eine `.cook`-Datei von der Festplatte."""
    file_path = Path(path).resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"Rezeptdatei nicht gefunden: {file_path}")
    text = file_path.read_text(encoding="utf-8")
    return parse_recipe_text(
        text,
        path=file_path,
        target_servings=target_servings,
        scale_factor=scale_factor,
        normalize_units=normalize_units,
        binary_path=binary_path,
    )


def scale_recipe(
    recipe: Recipe,
    *,
    target_servings: float | None = None,
    scale_factor: float | None = None,
) -> Recipe:
    """Skaliert ein `Recipe` auf Wunschportionen oder Faktor — feste Mengen (`=`) bleiben unverändert!"""
    scaled = copy.deepcopy(recipe)
    base = scaled.base_servings or scaled.servings

    factor = 1.0
    if scale_factor is not None and scale_factor > 0:
        factor = float(scale_factor)
    elif target_servings is not None and target_servings > 0 and base and base > 0:
        factor = float(target_servings) / float(base)

    # Relativer Multiplikator gegenüber aktuellem Zustand
    prev_factor = scaled.scale_factor if scaled.scale_factor > 0 else 1.0
    rel_mult = factor / prev_factor

    for ing in scaled.ingredients:
        if ing.fixed or ing.quantity is None:
            continue
        ing.quantity = ing.quantity * rel_mult
        ing.quantity_text = format_quantity(ing.quantity)

    for sec in scaled.sections:
        for step in sec.steps:
            for tok in step.tokens:
                if tok.type == "ingredient" and not tok.fixed and tok.quantity is not None:
                    tok.quantity = tok.quantity * rel_mult
                    tok.quantity_text = format_quantity(tok.quantity)

    scaled.scale_factor = factor
    if target_servings is not None and target_servings > 0:
        scaled.servings = float(target_servings)
    elif base is not None:
        scaled.servings = float(base) * factor
    return scaled
