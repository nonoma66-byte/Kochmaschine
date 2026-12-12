"""Einkaufsliste („Wagenkunde“): Aggregation, `config/aisle.conf`, `.shopping-list` & `.shopping-checked`."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from cooklang_core.models import Pantry, Recipe, ShoppingItem
from cooklang_core.parser import format_quantity, normalize_unit, parse_quantity

DEFAULT_AISLE = "Sonstiges"
_RE_PAREN_NOTE = re.compile(r"\([^)]*\)")
_RE_NON_ALNUM = re.compile(r"[^a-z0-9äöüß]+")
_RE_SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_RE_LIST_LINE = re.compile(r"^\s*(?:-\s*\[([ xX])\]\s*|-\s*)?(.+?)\s*$")


def normalize_ingredient_key(name: str) -> str:
    """Normalisiert Zutatennamen fehlertolerant für Gruppierung, `aisle.conf` und Pantry-Abgleich."""
    s = unicodedata.normalize("NFKC", (name or "").strip().lower())
    s = _RE_PAREN_NOTE.sub(" ", s)
    s = _RE_NON_ALNUM.sub(" ", s).strip()
    return s


def _fold_umlauts(norm: str) -> str:
    return norm.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")


@dataclass
class AisleConfig:
    """Abgebildete Supermarkt-Gänge aus `config/aisle.conf` (CookCLI-kompatibel)."""

    aisle_order: list[str] = field(default_factory=list)
    item_to_aisle: dict[str, str] = field(default_factory=dict)
    canonical_names: dict[str, str] = field(default_factory=dict)

    def lookup(self, ingredient_name: str) -> tuple[str, str]:
        """Liefert `(aisle, canonical_display_name)` für eine Zutat."""
        key = normalize_ingredient_key(ingredient_name)
        if not key:
            return DEFAULT_AISLE, ingredient_name

        for candidate in _key_variants(key):
            aisle = self.item_to_aisle.get(candidate)
            if aisle is not None:
                return aisle, self.canonical_names.get(candidate, ingredient_name)
        return DEFAULT_AISLE, ingredient_name

    def aisle_rank(self, aisle: str) -> int:
        try:
            return self.aisle_order.index(aisle)
        except ValueError:
            return len(self.aisle_order) + 1


def _key_variants(norm_key: str) -> list[str]:
    variants = [norm_key]
    folded = _fold_umlauts(norm_key)
    if folded != norm_key:
        variants.append(folded)
    for suffix in ("en", "n", "s", "e"):
        if len(norm_key) > len(suffix) + 3 and norm_key.endswith(suffix):
            stem = norm_key[: -len(suffix)]
            variants.append(stem)
            fstem = _fold_umlauts(stem)
            if fstem != stem:
                variants.append(fstem)
    return variants


def parse_aisle_conf_text(text: str) -> AisleConfig:
    """Parst `config/aisle.conf` (Abschnitte `[Gang]` mit Synonymzeilen `Name|Synonym`)."""
    cfg = AisleConfig()
    current_aisle = DEFAULT_AISLE

    for raw_line in (text or "").lstrip("\ufeff").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        sec_m = _RE_SECTION.match(line)
        if sec_m:
            current_aisle = sec_m.group(1).strip() or DEFAULT_AISLE
            if current_aisle not in cfg.aisle_order:
                cfg.aisle_order.append(current_aisle)
            continue

        synonyms = [part.strip() for part in line.split("|") if part.strip()]
        if not synonyms:
            continue
        canonical = synonyms[0]
        if current_aisle not in cfg.aisle_order:
            cfg.aisle_order.append(current_aisle)
        for syn in synonyms:
            k = normalize_ingredient_key(syn)
            if not k:
                continue
            cfg.item_to_aisle.setdefault(k, current_aisle)
            cfg.canonical_names.setdefault(k, canonical)
            fk = _fold_umlauts(k)
            if fk != k:
                cfg.item_to_aisle.setdefault(fk, current_aisle)
                cfg.canonical_names.setdefault(fk, canonical)

    return cfg


def load_aisle_conf(path: Path | str) -> AisleConfig:
    """Lädt eine `aisle.conf`-Datei (gibt leere Config zurück, falls sie nicht existiert)."""
    p = Path(path)
    if not p.is_file():
        return AisleConfig()
    return parse_aisle_conf_text(p.read_text(encoding="utf-8"))


# --- Einheiten-Kombination (g/kg, ml/l, Zehe/Zehen, Zweig/Zweige) ---
_UNIT_CANON_FOR_SUM: dict[str, tuple[str, float]] = {
    "mg": ("g", 0.001),
    "g": ("g", 1.0),
    "kg": ("g", 1000.0),
    "ml": ("ml", 1.0),
    "cl": ("ml", 10.0),
    "dl": ("ml", 100.0),
    "l": ("ml", 1000.0),
    "zehe": ("Zehen", 1.0),
    "zehen": ("Zehen", 1.0),
    "zweig": ("Zweige", 1.0),
    "zweige": ("Zweige", 1.0),
    "tasse": ("Tassen", 1.0),
    "tassen": ("Tassen", 1.0),
}


def _to_base_unit(qty: float | None, unit: str) -> tuple[float | None, str]:
    norm_u = normalize_unit(unit)
    if qty is None:
        return None, norm_u
    conv = _UNIT_CANON_FOR_SUM.get(norm_u.lower())
    if conv is None:
        return qty, norm_u
    base_unit, mult = conv
    return qty * mult, base_unit


def _from_base_unit(qty: float | None, base_unit: str) -> tuple[float | None, str]:
    if qty is None:
        return None, base_unit
    if base_unit == "g" and qty >= 1000.0:
        return qty / 1000.0, "kg"
    if base_unit == "ml" and qty >= 1000.0:
        return qty / 1000.0, "l"
    if base_unit == "Zehen" and abs(qty - 1.0) < 1e-6:
        return qty, "Zehe"
    if base_unit == "Zweige" and abs(qty - 1.0) < 1e-6:
        return qty, "Zweig"
    if base_unit == "Tassen" and abs(qty - 1.0) < 1e-6:
        return qty, "Tasse"
    return qty, base_unit


def _pantry_key_set(pantry: Pantry | None) -> set[str]:
    keys: set[str] = set()
    if pantry is None:
        return keys
    for item in pantry.all_items():
        if item.quantity is not None and item.quantity <= 0:
            continue
        k = normalize_ingredient_key(item.name)
        if k:
            keys.update(_key_variants(k))
    return keys


def aggregate_shopping_list(
    recipes: Iterable[Recipe],
    *,
    aisle_config: AisleConfig | None = None,
    pantry: Pantry | None = None,
    checked: Iterable[str] | None = None,
    exclude_pantry: bool = False,
) -> list[ShoppingItem]:
    """Aggregiert Zutaten aus einem oder mehreren Rezepten nach `aisle.conf` und gleicht gegen Pantry ab."""
    aisles = aisle_config or AisleConfig()
    pantry_keys = _pantry_key_set(pantry)
    checked_keys = {normalize_ingredient_key(c) for c in (checked or ()) if normalize_ingredient_key(c)}

    # Bucket-Key: (canonical_norm_name, base_unit)
    buckets: dict[tuple[str, str], dict] = {}

    for recipe in recipes:
        for ing in recipe.ingredients:
            raw_name = ing.name.strip()
            if not raw_name:
                continue
            aisle, display_name = aisles.lookup(raw_name)
            canon_key = normalize_ingredient_key(display_name)
            base_qty, base_unit = _to_base_unit(ing.quantity, ing.unit)

            # Falls die Zutat bereits mit Mengenangabe im selben Rezept oder einem anderen Rezept
            # vorkam und jetzt ohne Menge referenziert wird (z. B. "@Zwiebel{}" im zweiten Schritt),
            # keinen separaten leeren Eintrag anlegen.
            existing_keys = [k for k in buckets if k[0] == canon_key]
            if base_qty is None and not base_unit and existing_keys:
                b = buckets[existing_keys[0]]
                if recipe.title and recipe.title not in b["sources"]:
                    b["sources"].append(recipe.title)
                continue

            bkey = (canon_key, base_unit)
            if bkey not in buckets:
                buckets[bkey] = {
                    "name": display_name,
                    "aisle": aisle,
                    "qty": base_qty,
                    "base_unit": base_unit,
                    "text_fallback": ing.quantity_text if base_qty is None else "",
                    "sources": [recipe.title] if recipe.title else [],
                }
            else:
                b = buckets[bkey]
                if base_qty is not None:
                    b["qty"] = (b["qty"] or 0.0) + base_qty
                if recipe.title and recipe.title not in b["sources"]:
                    b["sources"].append(recipe.title)

    items: list[ShoppingItem] = []
    for (canon_key, _base_unit), b in buckets.items():
        in_pantry = any(v in pantry_keys for v in _key_variants(canon_key))
        if exclude_pantry and in_pantry:
            continue
        disp_qty, disp_unit = _from_base_unit(b["qty"], b["base_unit"])
        qty_text = format_quantity(disp_qty) if disp_qty is not None else b["text_fallback"]
        is_checked = canon_key in checked_keys
        items.append(
            ShoppingItem(
                name=b["name"],
                quantity=disp_qty,
                quantity_text=qty_text,
                unit=disp_unit,
                aisle=b["aisle"],
                checked=is_checked,
                in_pantry=in_pantry,
                sources=b["sources"],
            )
        )

    items.sort(key=lambda it: (aisles.aisle_rank(it.aisle), it.aisle.lower(), it.name.lower(), it.unit.lower()))
    return items


# --- Persistenz für `.shopping-checked` und `.shopping-list` ---
def load_shopping_checked(path: Path | str) -> set[str]:
    """Liest abgehakte Einträge aus `.shopping-checked` (eine Zutat pro Zeile, normalisiert)."""
    p = Path(path)
    if not p.is_file():
        return set()
    result: set[str] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        k = normalize_ingredient_key(line)
        if k:
            result.add(k)
    return result


def save_shopping_checked(path: Path | str, checked_names: Iterable[str]) -> Path:
    """Speichert abgehakte Einträge sortiert und dublettenfrei in `.shopping-checked`."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    cleaned = sorted({name.strip() for name in checked_names if name and name.strip()}, key=str.lower)
    content = ("\n".join(cleaned) + "\n") if cleaned else ""
    target.write_text(content, encoding="utf-8")
    return target


def dump_shopping_list(items: Iterable[ShoppingItem]) -> str:
    """Formatiert eine Einkaufsliste nach Supermarkt-Gängen als menschenlesbaren UTF-8-Klartext."""
    grouped: dict[str, list[ShoppingItem]] = {}
    for item in items:
        grouped.setdefault(item.aisle or DEFAULT_AISLE, []).append(item)

    blocks: list[str] = []
    for aisle, aisle_items in grouped.items():
        lines = [f"[{aisle}]"]
        for it in aisle_items:
            mark = "x" if it.checked else " "
            qty_part = " ".join(p for p in (it.quantity_text, it.unit) if p).strip()
            suffix = f": {qty_part}" if qty_part else ""
            lines.append(f"- [{mark}] {it.name}{suffix}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks).rstrip() + ("\n" if blocks else "")


def save_shopping_list(path: Path | str, items: Iterable[ShoppingItem]) -> Path:
    """Schreibt die Einkaufsliste als `.shopping-list`."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump_shopping_list(items), encoding="utf-8")
    return target


def load_shopping_list(path: Path | str) -> list[ShoppingItem]:
    """Liest eine gespeicherte `.shopping-list`-Datei wieder ein."""
    p = Path(path)
    if not p.is_file():
        return []
    items: list[ShoppingItem] = []
    current_aisle = DEFAULT_AISLE
    for raw_line in p.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        sec_m = _RE_SECTION.match(line)
        if sec_m:
            current_aisle = sec_m.group(1).strip() or DEFAULT_AISLE
            continue
        m = _RE_LIST_LINE.match(line)
        if not m:
            continue
        checked = (m.group(1) or "").strip().lower() == "x"
        body = m.group(2).strip()
        name = body
        qty: float | None = None
        qty_text = ""
        unit = ""
        if ":" in body:
            name_part, qty_part = body.rsplit(":", 1)
            name = name_part.strip()
            qparts = qty_part.strip().split(None, 1)
            if qparts:
                qty = parse_quantity(qparts[0])
                qty_text = format_quantity(qty) if qty is not None else qparts[0]
                if len(qparts) > 1:
                    unit = normalize_unit(qparts[1])
        items.append(
            ShoppingItem(
                name=name,
                quantity=qty,
                quantity_text=qty_text,
                unit=unit,
                aisle=current_aisle,
                checked=checked,
            )
        )
    return items
