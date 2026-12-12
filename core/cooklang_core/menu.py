"""Parser, Writer und Rezept-Auflösung für `.menu`-Wochenpläne (SPEC §2 & §3.3).

Standardformat:
    == Montag (2026-12-07) ==

    @./Hauptgerichte/Linseneintopf.cook{4%servings}
"""

from __future__ import annotations

import re
from pathlib import Path

from cooklang_core.models import MenuDay, MenuEntry, MenuPlan, Recipe
from cooklang_core.parser import format_quantity, parse_quantity, parse_recipe_file

_RE_SECTION = re.compile(r"^\s*==+\s*(.+?)\s*==+\s*$")
_RE_ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_RE_RECIPE_REF = re.compile(r"@([^\s{}]+(?:\s+[^\s{}]+)*?\.cook)(?:\{([^}]*)\})?", re.IGNORECASE)


def _parse_menu_servings(raw_brace: str | None) -> float | None:
    if not raw_brace:
        return None
    head = raw_brace.split("%", 1)[0].strip().lstrip("=")
    val = parse_quantity(head)
    return val if (val is not None and val > 0) else None


def _resolve_ref_path(ref: str, base_dir: Path | None) -> Path | None:
    if base_dir is None:
        return None
    cleaned = ref.strip().replace("\\", "/").removeprefix("./")
    candidate = (base_dir / cleaned).resolve()
    return candidate


def parse_menu_text(
    text: str,
    *,
    base_dir: Path | str | None = None,
    path: Path | None = None,
) -> MenuPlan:
    """Parst den Inhalt einer `.menu`-Datei in ein strukturiertes `MenuPlan`-Modell."""
    root = Path(base_dir).resolve() if base_dir is not None else (path.resolve().parent if path else None)
    days: list[MenuDay] = []
    current_day: MenuDay | None = None

    for line in (text or "").lstrip("\ufeff").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue

        sec_match = _RE_SECTION.match(stripped)
        if sec_match:
            heading = sec_match.group(1).strip()
            date_m = _RE_ISO_DATE.search(heading)
            current_day = MenuDay(heading=heading, date_iso=date_m.group(1) if date_m else "")
            days.append(current_day)
            continue

        refs = list(_RE_RECIPE_REF.finditer(stripped))
        if not refs:
            continue

        if current_day is None:
            current_day = MenuDay(heading="Allgemein")
            days.append(current_day)

        for m in refs:
            ref_str = m.group(1).strip()
            servings = _parse_menu_servings(m.group(2))
            current_day.entries.append(
                MenuEntry(
                    recipe_ref=ref_str,
                    servings=servings,
                    resolved_path=_resolve_ref_path(ref_str, root),
                )
            )

    return MenuPlan(days=days, path=path.resolve() if path is not None else None)


def load_menu(path: Path | str, *, base_dir: Path | str | None = None) -> MenuPlan:
    """Lädt eine `.menu`-Datei von der Platte."""
    menu_path = Path(path).resolve()
    if not menu_path.is_file():
        raise FileNotFoundError(f"Menüdatei nicht gefunden: {menu_path}")
    text = menu_path.read_text(encoding="utf-8")
    return parse_menu_text(text, base_dir=base_dir or menu_path.parent, path=menu_path)


def _format_ref(entry: MenuEntry) -> str:
    ref = entry.recipe_ref.strip().replace("\\", "/")
    if not ref.startswith(("./", "../")) and not Path(ref).is_absolute():
        ref = f"./{ref}"
    if entry.servings is not None and entry.servings > 0:
        qty = format_quantity(entry.servings, decimal_comma=False)
        return f"@{ref}{{{qty}%servings}}"
    return f"@{ref}{{}}"


def dump_menu(plan: MenuPlan) -> str:
    """Serialisiert einen `MenuPlan` als standardkonforme `.menu`-Klartextdatei."""
    blocks: list[str] = []
    for day in plan.days:
        lines = [f"== {day.heading} =="]
        if day.entries:
            lines.append("")
            for entry in day.entries:
                lines.append(_format_ref(entry))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks).rstrip() + ("\n" if blocks else "")


def save_menu(plan: MenuPlan, path: Path | str) -> Path:
    """Schreibt einen `MenuPlan` als UTF-8-Datei (`.menu`)."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump_menu(plan), encoding="utf-8")
    plan.path = target
    return target


def resolve_menu_recipes(
    plan: MenuPlan,
    *,
    recipes_root: Path | str | None = None,
    binary_path: Path | str | None = None,
    skip_missing: bool = False,
) -> list[Recipe]:
    """Lädt und skaliert alle im Wochenplan referenzierten Rezepte auf ihre geplanten Portionen."""
    base = Path(recipes_root).resolve() if recipes_root is not None else (
        plan.path.parent if plan.path is not None else None
    )
    recipes: list[Recipe] = []
    for day in plan.days:
        for entry in day.entries:
            target = entry.resolved_path or _resolve_ref_path(entry.recipe_ref, base)
            if target is None or not target.is_file():
                if skip_missing:
                    continue
                raise FileNotFoundError(f"Referenziertes Rezept nicht gefunden: {entry.recipe_ref}")
            recipes.append(
                parse_recipe_file(
                    target,
                    target_servings=entry.servings,
                    binary_path=binary_path,
                )
            )
    return recipes
