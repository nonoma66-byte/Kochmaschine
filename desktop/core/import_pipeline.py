"""
Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) für TaxoLang (.taxo) & Cooklang (.cook).

Architektur (Spec 005, Phase 4):
1. Extraktion: Externe MIT-Binaries (`taxolang.exe` / `taxo.exe`, `cook2json.exe`)
   werden per `subprocess.run(..., creationflags=CREATE_NO_WINDOW)` aufgerufen und
   liefern strukturiertes JSON auf `stdout`.
2. Aufbereitung (Python):
   - TaxoLang: Aufbereitung von `meta`, `sections`, `aliases`, `attributes`, `relations`.
   - Cooklang: Portionsskalierung, Einheiten-Vereinheitlichung sowie optionaler Abgleich
     gegen einen Warenkunde-JSON-Index (inkl. normalisiertem Alias-/Synonym-Matching).
3. Rendering (Jinja2):
   - Rendert das aufbereitete JSON über Templates aus `assets/import_templates/<format>/`
     mit Vorrang für Benutzer-Vorlagen aus `get_user_data_dir() / "import_templates/<format>/"`.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import ChoiceLoader, Environment, FileSystemLoader, StrictUndefined

from core.settings import APP_NAME, get_user_data_dir

try:
    from core.plugins import get_app_base_dir

    _BASE_DIR = get_app_base_dir()
except Exception:
    _BASE_DIR = Path(__file__).resolve().parent.parent

BIN_DIR = _BASE_DIR / "assets" / "bin"
IMPORT_TEMPLATES_DIR = _BASE_DIR / "assets" / "import_templates"
_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


class ImportPipelineError(RuntimeError):
    """Fehler bei der JSON-Extraktion, Aufbereitung oder dem Template-Rendering."""


@dataclass(frozen=True)
class TemplateEntry:
    name: str
    path: Path
    is_user_override: bool


def get_user_bin_dir() -> Path:
    return get_user_data_dir() / "bin"


def get_user_import_templates_dir() -> Path:
    return get_user_data_dir() / "import_templates"


# ----------------------------------------------------------------------
# 1. Nuitka-sicherer Binary-Resolver & Subprocess-Extraktion
# ----------------------------------------------------------------------
def resolve_import_binary(tool_key: str) -> Path | None:
    """Sucht das passende MIT-CLI-Binary für `'taxolang'` oder `'cooklang'`."""
    key = (tool_key or "").strip().lower()
    is_win = os.name == "nt"

    if key in ("taxolang", "taxo"):
        names = ("taxolang.exe", "taxo.exe") if is_win else ("taxolang", "taxo")
        repo_root = _BASE_DIR.parent
        dev_candidates = [
            repo_root.parent / "TaxoLang" / "target" / "release" / ("taxo.exe" if is_win else "taxo"),
            repo_root.parent / "TaxoLang" / "target" / "release" / ("taxolang.exe" if is_win else "taxolang"),
            repo_root.parent / "Schreibmaschine" / "assets" / "bin" / ("taxolang.exe" if is_win else "taxolang"),
        ]
    elif key in ("cooklang", "cook", "cook2json"):
        names = ("cook2json.exe",) if is_win else ("cook2json",)
        repo_root = _BASE_DIR.parent
        dev_candidates = [
            repo_root / "tools" / "cook2json" / "target" / "release" / ("cook2json.exe" if is_win else "cook2json"),
            repo_root / "target" / "release" / ("cook2json.exe" if is_win else "cook2json"),
            repo_root.parent / "Schreibmaschine" / "assets" / "bin" / ("cook2json.exe" if is_win else "cook2json"),
        ]
    else:
        return None

    search_dirs = [get_user_bin_dir(), BIN_DIR]
    for d in search_dirs:
        if d.is_dir():
            for n in names:
                cand = d / n
                if cand.is_file():
                    return cand

    for n in names:
        hit = shutil.which(n)
        if hit and Path(hit).is_file():
            return Path(hit)

    for cand in dev_candidates:
        if cand.is_file():
            return cand

    return None


def _run_json_cli(cmd: list[str], *, cwd: Path | None = None, timeout: int = 20) -> Any:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd and cwd.is_dir() else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_SUBPROCESS_FLAGS,
        )
    except FileNotFoundError as exc:
        raise ImportPipelineError(f"Programm nicht gefunden: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ImportPipelineError(f"Zeitüberschreitung beim Ausführen von {Path(cmd[0]).name}.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise ImportPipelineError(err or f"{Path(cmd[0]).name} meldete Fehlercode {proc.returncode}.")

    raw = (proc.stdout or "").strip()
    if not raw:
        raise ImportPipelineError(f"{Path(cmd[0]).name} lieferte keine JSON-Ausgabe.")

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ImportPipelineError(f"Ungültiges JSON von {Path(cmd[0]).name}: {exc}") from exc


def extract_taxolang_json(
    taxo_path: Path,
    *,
    profile_path: Path | None = None,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Parst eine `.taxo`-Datei über `taxolang.exe` / `taxo.exe` und liefert das JSON-Dict."""
    src = Path(taxo_path).resolve()
    if not src.is_file():
        raise ImportPipelineError(f"TaxoLang-Datei nicht gefunden: {src}")

    exe = binary_path or resolve_import_binary("taxolang")
    if exe is None or not Path(exe).is_file():
        raise ImportPipelineError(
            f"Kein TaxoLang-Binary gefunden (`taxolang.exe` / `taxo.exe` in `assets/bin/` oder `%APPDATA%\\{APP_NAME}\\bin\\`)."
        )

    cmd = [str(Path(exe).resolve()), "parse", str(src), "--format", "json"]
    if profile_path is not None and Path(profile_path).is_file():
        cmd.extend(["--profile", str(Path(profile_path).resolve())])

    data = _run_json_cli(cmd, cwd=src.parent)
    if not isinstance(data, dict):
        raise ImportPipelineError("TaxoLang lieferte kein JSON-Objekt.")
    return data


def extract_cooklang_json(
    cook_path: Path,
    *,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Parst eine `.cook`-Datei über `cook2json.exe` und liefert das JSON-Dict."""
    src = Path(cook_path).resolve()
    if not src.is_file():
        raise ImportPipelineError(f"Cooklang-Datei nicht gefunden: {src}")

    exe = binary_path or resolve_import_binary("cooklang")
    if exe is None or not Path(exe).is_file():
        raise ImportPipelineError(
            f"Kein Cooklang-Binary gefunden (`cook2json.exe` in `assets/bin/` oder `%APPDATA%\\{APP_NAME}\\bin\\`)."
        )

    data = _run_json_cli([str(Path(exe).resolve()), str(src)], cwd=src.parent)
    if not isinstance(data, dict):
        raise ImportPipelineError("cook2json lieferte kein JSON-Objekt.")
    return data


# ----------------------------------------------------------------------
# 2. TaxoLang-Aufbereitung für Jinja2-Templates
# ----------------------------------------------------------------------
def _render_taxo_nodes_to_text(nodes: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type", ""))
        if ntype == "text":
            parts.append(str(n.get("text", "")))
        elif ntype == "alias":
            parts.append(str(n.get("label", "")))
        elif ntype == "attribute":
            key = str(n.get("key", "")).strip()
            val = str(n.get("value", n.get("label", ""))).strip()
            parts.append(f"{key}: {val}" if (key and val) else (val or key))
        elif ntype == "relation":
            rel = str(n.get("kind", n.get("relation", ""))).strip()
            target = str(n.get("target", n.get("label", ""))).strip()
            parts.append(f"{rel} {target}".strip() if rel else target)
        elif ntype == "entity_ref":
            parts.append(str(n.get("label", n.get("target", ""))))
        else:
            fallback = n.get("text") or n.get("label") or n.get("value") or ""
            if fallback:
                parts.append(str(fallback))
    return "".join(parts).strip()


def prepare_taxolang_context(data: dict[str, Any], *, source_name: str = "") -> dict[str, Any]:
    """Bereitet rohes TaxoLang-JSON komfortabel für Djot-Jinja2-Templates auf."""
    meta = dict(data.get("meta") or {})
    raw_sections = data.get("sections") or []

    aliases: list[dict[str, str]] = []
    attributes: list[dict[str, str]] = []
    relations: list[dict[str, str]] = []
    entity_refs: list[str] = []
    sections: list[dict[str, Any]] = []

    for sec in raw_sections:
        if not isinstance(sec, dict):
            continue
        sec_title = str(sec.get("title", "")).strip()
        paragraphs: list[str] = []
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            nodes = blk.get("nodes") or []
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ntype = str(n.get("type", ""))
                if ntype == "alias":
                    lbl = str(n.get("label", "")).strip()
                    if lbl:
                        aliases.append({"label": lbl, "kind": str(n.get("kind", ""))})
                elif ntype == "attribute":
                    attributes.append(
                        {
                            "key": str(n.get("key", "")).strip(),
                            "value": str(n.get("value", n.get("label", ""))).strip(),
                        }
                    )
                elif ntype == "relation":
                    relations.append(
                        {
                            "kind": str(n.get("kind", n.get("relation", ""))).strip(),
                            "target": str(n.get("target", n.get("label", ""))).strip(),
                        }
                    )
                elif ntype == "entity_ref":
                    ref = str(n.get("label", n.get("target", ""))).strip()
                    if ref and ref not in entity_refs:
                        entity_refs.append(ref)
            txt = _render_taxo_nodes_to_text(nodes)
            if txt:
                paragraphs.append(txt)
        sections.append({"title": sec_title, "paragraphs": paragraphs, "blocks": sec.get("blocks") or []})

    # Titel bestimmen: explizites meta.title -> erster deutscher Alias -> genus + epithet -> Dateiname
    title = str(meta.get("title", "")).strip()
    if not title:
        de_alias = next((a["label"] for a in aliases if a.get("kind") == "de"), "")
        if de_alias:
            title = de_alias
    if not title and meta.get("genus"):
        title = " ".join(str(p) for p in (meta.get("genus"), meta.get("epithet")) if p).strip()
    if not title and aliases:
        title = aliases[0]["label"]
    if not title:
        title = Path(source_name).stem.replace("_", " ") if source_name else "TaxoLang-Eintrag"

    scientific_name = str(meta.get("botanical", "")).strip()
    if not scientific_name and meta.get("genus"):
        scientific_name = " ".join(str(p) for p in (meta.get("genus"), meta.get("epithet")) if p).strip()

    return {
        "title": title,
        "scientific_name": scientific_name,
        "meta": meta,
        "aliases": aliases,
        "attributes": attributes,
        "relations": relations,
        "entity_refs": entity_refs,
        "sections": sections,
        "source_name": source_name,
        "raw": data,
    }


# ----------------------------------------------------------------------
# 3. Cooklang-Aufbereitung: Skalierung, Einheiten & Warenkunde-Matching
# ----------------------------------------------------------------------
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
    "tasse": "Tasse",
    "tassen": "Tassen",
    "cup": "Tasse",
    "cups": "Tassen",
}

_RE_LEADING_NUMBER = re.compile(r"^\s*(\d+(?:[.,]\d+)?)")
_RE_FRACTION = re.compile(r"^\s*(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)\s*$")


def normalize_unit(unit: str | None) -> str:
    """Vereinheitlicht gängige Koch-Einheiten (z. B. `tbsp` → `EL`, `gramm` → `g`)."""
    raw = (unit or "").strip()
    if not raw:
        return ""
    return UNIT_NORMALIZATION_MAP.get(raw.lower(), raw)


def parse_quantity(value: Any) -> float | None:
    """Parst Zahlen, Dezimal-Strings (`1,5` / `1.5`) und Brüche (`1/2`, `1 1/2`) zu float."""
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
    """Formatiert skalierte Mengen sauber ohne Floating-Point-Artefakte."""
    if value is None:
        return ""
    if abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    # Auf 2 Nachkommastellen runden und überflüssige Nullen entfernen
    txt = f"{value:.2f}".rstrip("0").rstrip(".")
    return txt.replace(".", ",") if decimal_comma else txt


def extract_base_servings(metadata: dict[str, Any]) -> float | None:
    """Liest die Ausgangs-Portionenzahl aus Cooklang-Metadaten (`servings` / `portionen`)."""
    for key in ("servings", "Servings", "portionen", "Portionen", "yield", "Yield"):
        if key in metadata:
            raw = metadata[key]
            q = parse_quantity(raw)
            if q and q > 0:
                return q
            m = _RE_LEADING_NUMBER.match(str(raw))
            if m:
                val = parse_quantity(m.group(1))
                if val and val > 0:
                    return val
    return None


def _scale_ingredient_dict(ing: dict[str, Any], factor: float, do_norm_units: bool) -> dict[str, Any]:
    item = copy.deepcopy(ing)
    raw_qty = item.get("quantity")
    # cooklang-rs liefert z. B. {"type": "number", "value": 250} oder direkt 250 / "250"
    if isinstance(raw_qty, dict) and "value" in raw_qty:
        q = parse_quantity(raw_qty.get("value"))
    else:
        q = parse_quantity(raw_qty)

    if q is not None:
        scaled = q * factor
        item["quantity_num"] = scaled
        item["quantity_display"] = format_quantity(scaled)
        item["quantity"] = scaled
    else:
        item["quantity_num"] = None
        item["quantity_display"] = str(raw_qty).strip() if raw_qty is not None else ""

    raw_unit = item.get("units") if "units" in item else item.get("unit", "")
    unit_str = normalize_unit(raw_unit) if do_norm_units else str(raw_unit or "").strip()
    item["unit"] = unit_str
    item["units"] = unit_str
    return item


def scale_cooklang_recipe(
    data: dict[str, Any],
    *,
    target_servings: float | None = None,
    scale_factor: float | None = None,
    normalize_units: bool = True,
    source_name: str = "",
) -> dict[str, Any]:
    """Skaliert ein Cooklang-JSON-Rezept auf Wunschportionen und vereinheitlicht Einheiten."""
    recipe = copy.deepcopy(data)
    metadata = dict(recipe.get("metadata") or {})
    base_servings = extract_base_servings(metadata)

    factor = 1.0
    if scale_factor is not None and scale_factor > 0:
        factor = float(scale_factor)
    elif target_servings is not None and target_servings > 0 and base_servings and base_servings > 0:
        factor = float(target_servings) / float(base_servings)

    effective_servings = (
        target_servings
        if (target_servings is not None and target_servings > 0)
        else (base_servings * factor if base_servings else None)
    )

    ingredients = [
        _scale_ingredient_dict(ing, factor, normalize_units)
        for ing in (recipe.get("ingredients") or [])
        if isinstance(ing, dict)
    ]

    # Auch innerhalb von Schritten (`steps`) ggf. referenzierte Zutaten mit skalieren
    steps_out: list[Any] = []
    for step in recipe.get("steps") or []:
        if isinstance(step, list):
            new_step = []
            for tok in step:
                if isinstance(tok, dict) and tok.get("type") == "ingredient":
                    new_step.append(_scale_ingredient_dict(tok, factor, normalize_units))
                else:
                    new_step.append(tok)
            steps_out.append(new_step)
        elif isinstance(step, dict):
            new_step_dict = copy.deepcopy(step)
            if isinstance(new_step_dict.get("items"), list):
                new_step_dict["items"] = [
                    _scale_ingredient_dict(tok, factor, normalize_units)
                    if isinstance(tok, dict) and tok.get("type") == "ingredient"
                    else tok
                    for tok in new_step_dict["items"]
                ]
            steps_out.append(new_step_dict)
        else:
            steps_out.append(step)

    title = (
        str(metadata.get("title") or metadata.get("Title") or metadata.get("name") or "").strip()
        or (Path(source_name).stem.replace("_", " ") if source_name else "Rezept")
    )

    recipe["title"] = title
    recipe["metadata"] = metadata
    recipe["ingredients"] = ingredients
    recipe["steps"] = steps_out
    recipe["scale_factor"] = factor
    recipe["base_servings"] = base_servings
    recipe["servings_display"] = format_quantity(effective_servings) if effective_servings else ""
    recipe["warenkunde_notes"] = []
    recipe["source_name"] = source_name
    return recipe


# ----------------------------------------------------------------------
# 4. Warenkunde-Index & normalisiertes Alias-/Synonym-Matching
# ----------------------------------------------------------------------
_RE_PAREN_NOTE = re.compile(r"\([^)]*\)")
_RE_NON_ALNUM = re.compile(r"[^a-z0-9äöüß]+")


def normalize_term(term: str) -> str:
    """Normalisiert einen Zutatennamen für fehlertolerantes Alias-/Synonym-Matching."""
    s = unicodedata.normalize("NFKC", (term or "").strip().lower())
    s = _RE_PAREN_NOTE.sub(" ", s)
    s = _RE_NON_ALNUM.sub(" ", s).strip()
    return s


def _fold_umlauts(norm: str) -> str:
    return (
        norm.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )


class WarenkundeIndex:
    """Schneller Synonym-/Alias-Index aus TaxoLang-Warenkunde-JSON-Daten."""

    def __init__(self, entries: list[dict[str, Any]] | None = None):
        self._entries: list[dict[str, Any]] = []
        self._lookup: dict[str, dict[str, Any]] = {}
        for entry in entries or []:
            self.add_entry(entry)

    def add_entry(self, entry: dict[str, Any]) -> None:
        if not isinstance(entry, dict):
            return
        # Unterstützt sowohl flache Index-Einträge als auch direkte TaxoLang-JSON-Objekte (`meta` + `sections`)
        if "meta" in entry and "sections" in entry and "name" not in entry:
            ctx = prepare_taxolang_context(entry)
            first_para = ""
            for sec in ctx["sections"]:
                if sec.get("paragraphs"):
                    first_para = sec["paragraphs"][0]
                    break
            norm_entry = {
                "name": ctx["title"],
                "botanical": ctx["scientific_name"],
                "origin": ctx["meta"].get("origin", ""),
                "kind": ctx["meta"].get("kind", ""),
                "summary": first_para,
                "aliases": [a["label"] for a in ctx["aliases"]],
                "meta": ctx["meta"],
            }
        else:
            norm_entry = dict(entry)
            norm_entry.setdefault("name", str(entry.get("title", "")).strip())
            norm_entry.setdefault("aliases", list(entry.get("aliases") or entry.get("synonyms") or []))

        self._entries.append(norm_entry)
        candidates = [norm_entry.get("name", ""), norm_entry.get("botanical", "")]
        for al in norm_entry.get("aliases") or []:
            if isinstance(al, dict):
                candidates.append(al.get("label", ""))
            else:
                candidates.append(str(al))

        for cand in candidates:
            key = normalize_term(str(cand))
            if not key:
                continue
            self._lookup.setdefault(key, norm_entry)
            folded = _fold_umlauts(key)
            if folded != key:
                self._lookup.setdefault(folded, norm_entry)

    @classmethod
    def from_json_file(cls, json_path: Path) -> "WarenkundeIndex":
        p = Path(json_path)
        if not p.is_file():
            raise ImportPipelineError(f"Warenkunde-Index nicht gefunden: {p}")
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ImportPipelineError(f"Warenkunde-Index konnte nicht gelesen werden: {exc}") from exc

        if isinstance(raw, list):
            return cls(raw)
        if isinstance(raw, dict):
            if isinstance(raw.get("entries"), list):
                return cls(raw["entries"])
            if isinstance(raw.get("items"), list):
                return cls(raw["items"])
            # Einzelnes TaxoLang-JSON-Dokument
            return cls([raw])
        raise ImportPipelineError("Warenkunde-JSON hat ein unerwartetes Format.")

    def match(self, ingredient_name: str) -> dict[str, Any] | None:
        key = normalize_term(ingredient_name)
        if not key:
            return None
        hit = self._lookup.get(key) or self._lookup.get(_fold_umlauts(key))
        if hit is not None:
            return hit
        # Sanfter Suffix-Fallback für deutsche Plural-/Genitivformen (z. B. "zwiebeln" -> "zwiebel")
        for suffix in ("en", "n", "s", "e"):
            if len(key) > len(suffix) + 3 and key.endswith(suffix):
                stem = key[: -len(suffix)]
                hit = self._lookup.get(stem) or self._lookup.get(_fold_umlauts(stem))
                if hit is not None:
                    return hit
        return None

    def __len__(self) -> int:
        return len(self._entries)


def enrich_cooklang_with_warenkunde(
    recipe: dict[str, Any],
    index: WarenkundeIndex | None,
) -> dict[str, Any]:
    """Gleicht alle Zutaten gegen den Warenkunde-Index ab und hängt Treffer an."""
    out = copy.deepcopy(recipe)
    if index is None or len(index) == 0:
        out.setdefault("warenkunde_notes", [])
        return out

    notes: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for ing in out.get("ingredients") or []:
        if not isinstance(ing, dict):
            continue
        ing_name = str(ing.get("name", "")).strip()
        hit = index.match(ing_name)
        if hit is not None:
            ing["warenkunde"] = hit
            canonical = str(hit.get("name", ing_name))
            if canonical not in seen_names:
                seen_names.add(canonical)
                notes.append(hit)

    out["warenkunde_notes"] = notes
    return out


# ----------------------------------------------------------------------
# 5. Jinja2-Template-Loader (mit User-Overrides in AppData) & Renderer
# ----------------------------------------------------------------------
def list_import_templates(
    fmt: str,
    *,
    builtin_dir: Path | None = None,
    user_dir: Path | None = None,
) -> list[TemplateEntry]:
    """Listet alle Jinja2-Templates für `'taxolang'` oder `'cooklang'` (User-Overrides gewinnen)."""
    sub = (fmt or "").strip().lower()
    b_dir = (builtin_dir or IMPORT_TEMPLATES_DIR) / sub
    u_dir = (user_dir or get_user_import_templates_dir()) / sub

    found: dict[str, TemplateEntry] = {}
    if b_dir.is_dir():
        for p in sorted(b_dir.glob("*.j2")):
            found[p.name] = TemplateEntry(name=p.name, path=p, is_user_override=False)
    if u_dir.is_dir():
        for p in sorted(u_dir.glob("*.j2")):
            found[p.name] = TemplateEntry(name=p.name, path=p, is_user_override=True)

    return [found[k] for k in sorted(found.keys())]


_RE_DJOT_SPECIAL = re.compile(r"([*_`~\^\[\]{}\\])")


def escape_djot_inline(value: Any) -> str:
    """Escapet Djot-Steuerzeichen (z. B. '*' bei Rote-Liste-Status '*') in rohen Datenwerten."""
    s = str(value if value is not None else "")
    return _RE_DJOT_SPECIAL.sub(r"\\\1", s)


def render_import_template(
    fmt: str,
    template_name: str,
    context: dict[str, Any],
    *,
    builtin_dir: Path | None = None,
    user_dir: Path | None = None,
) -> str:
    """Rendert den aufbereiteten JSON-Kontext per Jinja2 zu sauberem Djot."""
    sub = (fmt or "").strip().lower()
    loaders = []
    u_sub = (user_dir or get_user_import_templates_dir()) / sub
    b_sub = (builtin_dir or IMPORT_TEMPLATES_DIR) / sub

    if u_sub.is_dir():
        loaders.append(FileSystemLoader(str(u_sub)))
    if b_sub.is_dir():
        loaders.append(FileSystemLoader(str(b_sub)))

    if not loaders:
        raise ImportPipelineError(f"Kein Import-Template-Verzeichnis für '{sub}' gefunden.")

    env = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["djot"] = escape_djot_inline
    try:
        tpl = env.get_template(template_name)
        rendered = tpl.render(**context)
    except Exception as exc:
        raise ImportPipelineError(f"Template-Rendering fehlgeschlagen ({template_name}): {exc}") from exc

    return re.sub(r"\n{3,}", "\n\n", rendered).strip() + "\n"
