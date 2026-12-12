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

from cooklang_core.frontmatter import extract_nutrition, parse_tags, split_frontmatter
from cooklang_core.models import (
    Cookware,
    Ingredient,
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


class CooklangParseError(RuntimeError):
    """Wird geworfen, wenn `cook2json` fehlt oder eine `.cook`-Datei nicht geparst werden kann."""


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
    raw_json = _run_cook2json(source, binary_path=binary_path)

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
        servings=base_servings,
        base_servings=base_servings,
        yield_text=str(low_meta.get("yield") or "").strip(),
        prep_time=str(low_meta.get("prep time") or low_meta.get("prep_time") or "").strip(),
        cook_time=str(low_meta.get("cook time") or low_meta.get("cook_time") or "").strip(),
        course=str(low_meta.get("course") or "").strip(),
        tags=tags,
        nutrition=nutrition,
        metadata=metadata,
        ingredients=ingredients,
        cookware=cookware,
        timers=timers,
        sections=sections,
        notes=notes,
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
