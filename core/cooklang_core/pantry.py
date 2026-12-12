"""Vorratskammer (`pantry.toml`): Parser, Writer, Ablauf-Check, Mindestbestand & Rezept-Abgleich."""

from __future__ import annotations

import tomllib
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import tomli_w

from cooklang_core.models import Pantry, PantryItem, PantryMatchResult, Recipe
from cooklang_core.parser import format_quantity, normalize_unit, parse_quantity
from cooklang_core.shopping import _key_variants, _to_base_unit, normalize_ingredient_key


def _parse_pantry_qty(raw: Any) -> tuple[float | None, str, str]:
    """Parst CookCLI-Mengenstrings wie `"500%g"`, `"0.5%l"`, `"1%Tube"` oder reine Zahlen."""
    if raw is None:
        return None, "", ""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        q = float(raw)
        return q, format_quantity(q, decimal_comma=False), ""

    text = str(raw).strip()
    if not text:
        return None, "", ""
    if "%" in text:
        q_part, u_part = text.split("%", 1)
        q = parse_quantity(q_part)
        unit = normalize_unit(u_part)
        q_txt = format_quantity(q) if q is not None else q_part.strip()
        return q, q_txt, unit

    parts = text.split(None, 1)
    q = parse_quantity(parts[0])
    if q is not None:
        unit = normalize_unit(parts[1]) if len(parts) > 1 else ""
        return q, format_quantity(q), unit
    return None, text, ""


def _format_pantry_qty(qty: float | None, unit: str, fallback_text: str = "") -> str:
    if qty is None:
        return fallback_text.strip()
    q_str = format_quantity(qty, decimal_comma=False)
    return f"{q_str}%{unit}" if unit else q_str


def _parse_iso_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse_pantry_toml(text: str, *, path: Path | None = None) -> Pantry:
    """Parst den Inhalt einer `pantry.toml`-Datei in ein `Pantry`-Modell."""
    raw = tomllib.loads((text or "").lstrip("\ufeff")) if (text or "").strip() else {}
    locations: dict[str, list[PantryItem]] = {}

    for loc_name, section_data in raw.items():
        if not isinstance(section_data, dict):
            continue
        items: list[PantryItem] = []
        for item_name, entry in section_data.items():
            if isinstance(entry, dict):
                q, q_txt, unit = _parse_pantry_qty(entry.get("quantity"))
                low_q, low_txt, low_unit = _parse_pantry_qty(entry.get("low"))
                extra = {
                    k: v
                    for k, v in entry.items()
                    if k not in ("quantity", "bought", "expire", "low")
                }
                items.append(
                    PantryItem(
                        name=str(item_name).strip(),
                        location=str(loc_name).strip(),
                        quantity=q,
                        quantity_text=q_txt,
                        unit=unit,
                        bought=_parse_iso_date(entry.get("bought")),
                        expire=_parse_iso_date(entry.get("expire")),
                        low=low_q,
                        low_unit=low_unit,
                        low_text=low_txt,
                        raw_extra=extra,
                    )
                )
            else:
                q, q_txt, unit = _parse_pantry_qty(entry)
                items.append(
                    PantryItem(
                        name=str(item_name).strip(),
                        location=str(loc_name).strip(),
                        quantity=q,
                        quantity_text=q_txt,
                        unit=unit,
                    )
                )
        locations[str(loc_name).strip()] = items

    return Pantry(locations=locations, path=path.resolve() if path is not None else None)


def load_pantry(path: Path | str) -> Pantry:
    """Lädt eine `pantry.toml`-Datei (gibt eine leere `Pantry` zurück, falls sie fehlt)."""
    p = Path(path).resolve()
    if not p.is_file():
        return Pantry(path=p)
    return parse_pantry_toml(p.read_text(encoding="utf-8"), path=p)


def dump_pantry_toml(pantry: Pantry) -> str:
    """Serialisiert eine `Pantry` als CookCLI-kompatibles TOML."""
    payload: dict[str, dict[str, Any]] = {}
    for loc, items in pantry.locations.items():
        sec: dict[str, Any] = {}
        for it in items:
            qty_str = _format_pantry_qty(it.quantity, it.unit, it.quantity_text)
            low_str = _format_pantry_qty(it.low, it.low_unit, it.low_text)
            has_attrs = any((it.bought, it.expire, low_str, it.raw_extra))
            if not has_attrs:
                sec[it.name] = qty_str
            else:
                tbl: dict[str, Any] = {}
                if qty_str:
                    tbl["quantity"] = qty_str
                if it.bought is not None:
                    tbl["bought"] = it.bought.isoformat()
                if it.expire is not None:
                    tbl["expire"] = it.expire.isoformat()
                if low_str:
                    tbl["low"] = low_str
                for k, v in it.raw_extra.items():
                    if v is not None:
                        tbl[k] = v
                sec[it.name] = tbl
        payload[loc] = sec
    return tomli_w.dumps(payload)


def save_pantry(pantry: Pantry, path: Path | str) -> Path:
    """Speichert die Vorratskammer als UTF-8 `pantry.toml`."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump_pantry_toml(pantry), encoding="utf-8")
    pantry.path = target
    return target


def expiring_items(
    pantry: Pantry,
    *,
    within_days: int = 7,
    today: date | None = None,
) -> list[PantryItem]:
    """Liefert alle abgelaufenen sowie innerhalb von `within_days` ablaufenden Vorräte (sortiert)."""
    ref = today or date.today()
    cutoff = ref + timedelta(days=max(0, int(within_days)))
    hits = [item for item in pantry.all_items() if item.expire is not None and item.expire <= cutoff]
    hits.sort(key=lambda it: (it.expire or date.max, it.name.lower()))
    return hits


def is_item_low(item: PantryItem) -> bool:
    """Prüft einheitenbewusst, ob der Bestand eines Artikels den Mindestbestand `low` unterschreitet."""
    if item.quantity is None or item.low is None:
        return False
    q_base, q_unit = _to_base_unit(item.quantity, item.unit)
    l_base, l_unit = _to_base_unit(item.low, item.low_unit or item.unit)
    if q_base is None or l_base is None:
        return False
    if q_unit and l_unit and q_unit != l_unit:
        return False
    return q_base <= l_base


def low_stock_items(pantry: Pantry) -> list[PantryItem]:
    """Liefert alle Vorräte, die ihren konfigurierten Mindestbestand (`low`) erreicht/unterschritten haben."""
    return [item for item in pantry.all_items() if is_item_low(item)]


def match_recipe_against_pantry(recipe: Recipe, pantry: Pantry) -> PantryMatchResult:
    """Gleicht alle eindeutigen Zutaten eines Rezepts gegen die Vorratskammer ab."""
    pantry_keys: set[str] = set()
    for item in pantry.all_items():
        if item.quantity is not None and item.quantity <= 0:
            continue
        k = normalize_ingredient_key(item.name)
        if k:
            pantry_keys.update(_key_variants(k))

    available = []
    missing = []
    seen: set[str] = set()
    for ing in recipe.ingredients:
        k = normalize_ingredient_key(ing.name)
        if not k or k in seen:
            continue
        seen.add(k)
        if any(v in pantry_keys for v in _key_variants(k)):
            available.append(ing)
        else:
            missing.append(ing)

    return PantryMatchResult(recipe_title=recipe.title, available=available, missing=missing)
