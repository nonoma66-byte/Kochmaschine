from __future__ import annotations

import ast
from datetime import date
from pathlib import Path

from PIL import Image

from cooklang_core import (
    Ingredient,
    MenuDay,
    MenuEntry,
    MenuPlan,
    Recipe,
    aggregate_shopping_list,
    dump_frontmatter,
    expiring_items,
    find_recipe_images,
    import_recipe_image,
    load_aisle_conf,
    load_menu,
    load_pantry,
    load_shopping_checked,
    load_shopping_list,
    low_stock_items,
    match_recipe_against_pantry,
    next_step_image_number,
    parse_recipe_file,
    rename_recipe_media,
    render_cook_document,
    resolve_menu_recipes,
    save_menu,
    save_pantry,
    save_shopping_checked,
    save_shopping_list,
    scale_recipe,
    split_frontmatter,
    validate_cook_syntax,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "Rezepte"


def test_core_has_zero_qt_imports() -> None:
    """Leitplanke 1 (PLAN.md §7): Keine Datei in core/ darf PySide6 oder Qt importieren."""
    core_dir = REPO_ROOT / "core"
    py_files = list(core_dir.rglob("*.py"))
    assert py_files, "Keine Python-Dateien unter core/ gefunden."

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(("PySide", "PyQt")), (
                        f"Verbotener Qt-Import {alias.name!r} in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert not mod.startswith(("PySide", "PyQt")), (
                    f"Verbotener Qt-Import {mod!r} in {py_file}"
                )


def test_all_fixture_recipes_comply_with_constitution_syntax() -> None:
    cook_files = sorted(FIXTURES.rglob("*.cook"))
    assert len(cook_files) >= 3
    for cook_file in cook_files:
        warnings = validate_cook_syntax(cook_file.read_text(encoding="utf-8"))
        assert warnings == [], f"{cook_file.name}: {warnings}"


def test_frontmatter_roundtrip_and_syntax_validator() -> None:
    meta = {
        "title": "Testgericht",
        "author": "Sven",
        "servings": 4,
        "calories": "350 kcal",
        "protein": "15 g",
        "tags": ["rezept", "schnell", "vegan", "Rezept"],
    }
    fm = dump_frontmatter(meta)
    assert "tags: rezept, schnell, vegan\n" in fm
    assert "servings: 4\n" in fm

    doc = render_cook_document(meta, "== Zubereitung ==\n\n@Salz{=1%TL} zugeben.\n")
    parsed_meta, body = split_frontmatter(doc)
    assert parsed_meta["title"] == "Testgericht"
    assert parsed_meta["servings"] == 4
    assert parsed_meta["tags"] == "rezept, schnell, vegan"
    assert "== Zubereitung ==" in body
    assert validate_cook_syntax(doc) == []

    bad_cook = (
        "---\n"
        "title: Kaputt\n"
        "tags:\n"
        "  - eins\n"
        "---\n\n"
        "### Falsch\n"
        "**Fett** mit @Mehl{1,5%EL} und @-Geheim{} ~Kurz{5%Minuten}.\n"
    )
    warns = validate_cook_syntax(bad_cook)
    assert len(warns) >= 5


def test_parse_recipe_file_and_scaling_respects_fixed_quantities() -> None:
    recipe = parse_recipe_file(FIXTURES / "Hauptgerichte" / "Linseneintopf.cook")
    assert recipe.title == "Roter Linseneintopf mit Kreuzkümmel"
    assert recipe.author == "Sven"
    assert recipe.servings == 4.0
    assert recipe.course == "Hauptgericht"
    assert "vegan" in recipe.tags
    assert recipe.nutrition.calories == "430 kcal"
    assert recipe.nutrition.protein == "23 g"
    assert [s.name for s in recipe.sections] == ["Vorbereitung", "Zubereitung"]
    assert any("Linsen immer gründlich waschen" in n for n in recipe.notes)
    assert any(c.name == "Großer Topf" for c in recipe.cookware)
    assert any(t.name == "Köcheln" and t.quantity == 20.0 and t.unit == "min" for t in recipe.timers)

    by_name = {ing.name: ing for ing in recipe.ingredients if ing.quantity is not None}
    assert by_name["Rote Linsen"].quantity == 250.0
    assert by_name["Rote Linsen"].fixed is False
    assert by_name["Olivenöl"].quantity == 1.0
    assert by_name["Olivenöl"].fixed is True
    assert by_name["Kreuzkümmel"].quantity == 1.5
    assert by_name["Kreuzkümmel"].fixed is True

    # Verdoppeln auf 8 Portionen: normale Zutaten x2, feste (=) bleiben exakt gleich!
    doubled = scale_recipe(recipe, target_servings=8)
    assert doubled.servings == 8.0
    assert doubled.scale_factor == 2.0
    d_by_name = {ing.name: ing for ing in doubled.ingredients if ing.quantity is not None}
    assert d_by_name["Rote Linsen"].quantity == 500.0
    assert d_by_name["Möhren"].quantity == 400.0
    assert d_by_name["Olivenöl"].quantity == 1.0
    assert d_by_name["Kreuzkümmel"].quantity == 1.5
    assert d_by_name["Salz"].quantity == 1.0

    # Auch inline-Tokens im Schritt sind korrekt skaliert bzw. fixiert
    step_ing_tokens = [
        tok
        for sec in doubled.sections
        for st in sec.steps
        for tok in st.tokens
        if tok.type == "ingredient" and tok.quantity is not None
    ]
    linsen_tok = next(t for t in step_ing_tokens if t.name == "Rote Linsen")
    oel_tok = next(t for t in step_ing_tokens if t.name == "Olivenöl")
    assert linsen_tok.quantity == 500.0
    assert oel_tok.quantity == 1.0


def test_media_discovery_import_and_rename(tmp_path: Path) -> None:
    cook = FIXTURES / "Hauptgerichte" / "Linseneintopf.cook"
    media = find_recipe_images(cook)
    assert media.cover is not None and media.cover.name == "Linseneintopf.jpg"
    assert 1 in media.step_images and media.step_images[1].name == "Linseneintopf.1.jpg"
    assert next_step_image_number(cook) == 2

    # Import eines großen RGBA-PNGs -> skaliertes RGB-JPEG
    src_png = tmp_path / "kamera_roh.png"
    Image.new("RGBA", (2400, 1200), (120, 180, 90, 200)).save(src_png, "PNG")
    target_cook = tmp_path / "Suppe.cook"
    target_cook.write_text("== Zubereitung ==\n\nTest.\n", encoding="utf-8")

    saved_cover = import_recipe_image(src_png, target_cook, max_size=800)
    assert saved_cover == tmp_path / "Suppe.jpg"
    with Image.open(saved_cover) as check_img:
        assert check_img.mode == "RGB"
        assert max(check_img.size) == 800

    saved_step = import_recipe_image(src_png, target_cook, step_number=1, max_size=600)
    assert saved_step == tmp_path / "Suppe.1.jpg"

    # Umbenennen des Rezepts nimmt Cover + Schrittbild mit
    renamed_cook = tmp_path / "Archiv" / "Kuerbissuppe.cook"
    moved = rename_recipe_media(target_cook, renamed_cook)
    assert len(moved) == 2
    assert (tmp_path / "Archiv" / "Kuerbissuppe.jpg").is_file()
    assert (tmp_path / "Archiv" / "Kuerbissuppe.1.jpg").is_file()


def test_menu_load_resolve_and_roundtrip(tmp_path: Path) -> None:
    plan = load_menu(FIXTURES / "Wochenplan_KW50.menu")
    assert len(plan.days) == 2
    assert plan.days[0].date_iso == "2026-12-07"
    assert plan.days[1].date_iso == "2026-12-08"
    assert len(plan.days[1].entries) == 2

    recipes = resolve_menu_recipes(plan)
    assert len(recipes) == 3
    # Ofenkartoffeln: Basis 2 Portionen -> im Menü 4 Portionen (600 g -> 1200 g)
    kartoffeln = recipes[1]
    assert kartoffeln.servings == 4.0
    k_ing = next(i for i in kartoffeln.ingredients if "Kartoffeln" in i.name)
    assert k_ing.quantity == 1200.0
    # Pesto: Basis 4 Portionen -> im Menü 2 Portionen (40 g Parmesan -> 20 g)
    pesto = recipes[2]
    assert pesto.servings == 2.0
    p_ing = next(i for i in pesto.ingredients if i.name == "Parmesan")
    assert p_ing.quantity == 20.0

    # Roundtrip
    out_menu = tmp_path / "KW51.menu"
    new_plan = MenuPlan(
        days=[
            MenuDay(
                heading="Mittwoch (2026-12-16)",
                date_iso="2026-12-16",
                entries=[MenuEntry(recipe_ref="./Hauptgerichte/Linseneintopf.cook", servings=6)],
            )
        ]
    )
    save_menu(new_plan, out_menu)
    reloaded = load_menu(out_menu)
    assert reloaded.days[0].heading == "Mittwoch (2026-12-16)"
    assert reloaded.days[0].entries[0].servings == 6.0


def test_shopping_aggregation_aisles_pantry_and_persistence(tmp_path: Path) -> None:
    aisles = load_aisle_conf(FIXTURES / "config" / "aisle.conf")
    assert aisles.lookup("Karotten") == ("Obst & Gemüse", "Möhren")
    assert aisles.lookup("Cumin") == ("Öle & Gewürze", "Kreuzkümmel")

    pantry = load_pantry(FIXTURES / "pantry.toml")
    checked = load_shopping_checked(FIXTURES / ".shopping-checked")
    menu_recipes = resolve_menu_recipes(load_menu(FIXTURES / "Wochenplan_KW50.menu"))

    items = aggregate_shopping_list(
        menu_recipes,
        aisle_config=aisles,
        pantry=pantry,
        checked=checked,
    )
    assert items
    # Sortierreihenfolge folgt aisle.conf: Obst & Gemüse vor Trockensortiment vor Öle & Gewürze vor Kühlregal
    aisle_positions = [aisles.aisle_rank(i.aisle) for i in items]
    assert aisle_positions == sorted(aisle_positions)

    # Kartoffeln: 1200 g -> automatisch 1,2 kg formatiert
    kart_item = next(i for i in items if i.name == "Festkochende Kartoffeln")
    assert kart_item.aisle == "Obst & Gemüse"
    assert kart_item.quantity == 1.2
    assert kart_item.unit == "kg"
    assert kart_item.quantity_text == "1,2"

    # Knoblauch: 2 Zehen (Linseneintopf) + 0.5 Zehe (halbes Pesto) = 2.5 Zehen
    knobi = next(i for i in items if i.name == "Knoblauch")
    assert knobi.quantity == 2.5
    assert knobi.unit == "Zehen"

    # Pantry-Markierung & Abhak-Status
    linsen = next(i for i in items if i.name == "Rote Linsen")
    assert linsen.in_pantry is True
    oel_el = next(i for i in items if i.name == "Olivenöl" and i.unit == "EL")
    assert oel_el.in_pantry is True
    assert oel_el.checked is True

    # exclude_pantry blendet vorhandene Vorräte aus
    filtered = aggregate_shopping_list(menu_recipes, aisle_config=aisles, pantry=pantry, exclude_pantry=True)
    assert all(not i.in_pantry for i in filtered)
    assert all(i.name != "Rote Linsen" for i in filtered)

    # Metrische Addition über zwei künstliche Rezepte (600 g + 650 g = 1.25 kg)
    r1 = Recipe(title="A", ingredients=[Ingredient("Mehl", 600.0, "600", "g")])
    r2 = Recipe(title="B", ingredients=[Ingredient("Mehl", 0.65, "0,65", "kg")])
    summed = aggregate_shopping_list([r1, r2])
    assert len(summed) == 1
    assert summed[0].quantity == 1.25
    assert summed[0].unit == "kg"

    # Persistenz-Roundtrip für .shopping-list und .shopping-checked
    list_path = tmp_path / ".shopping-list"
    save_shopping_list(list_path, items)
    reloaded_list = load_shopping_list(list_path)
    assert len(reloaded_list) == len(items)

    chk_path = tmp_path / ".shopping-checked"
    save_shopping_checked(chk_path, ["Olivenöl", "Salz", "olivenöl"])
    assert "olivenöl" in load_shopping_checked(chk_path)


def test_pantry_expiry_low_stock_recipe_match_and_roundtrip(tmp_path: Path) -> None:
    pantry = load_pantry(FIXTURES / "pantry.toml")
    assert set(pantry.locations.keys()) == {"fridge", "pantry", "spices"}

    exp = expiring_items(pantry, within_days=7, today=date(2026, 12, 12))
    exp_names = [i.name for i in exp]
    assert exp_names == ["Milch", "Parmesan"]

    low = low_stock_items(pantry)
    low_names = {i.name for i in low}
    assert low_names == {"Milch", "Schwarzer Pfeffer"}

    recipe = parse_recipe_file(FIXTURES / "Hauptgerichte" / "Linseneintopf.cook")
    match = match_recipe_against_pantry(recipe, pantry)
    avail_names = {i.name for i in match.available}
    miss_names = {i.name for i in match.missing}
    assert {"Rote Linsen", "Olivenöl", "Tomatenmark", "Kreuzkümmel", "Salz", "Schwarzer Pfeffer"} <= avail_names
    assert {"Zwiebel", "Knoblauch", "Möhren", "Gemüsebrühe", "Zitronensaft"} <= miss_names
    assert 0.4 < match.coverage_ratio < 0.7

    out_toml = tmp_path / "pantry_copy.toml"
    save_pantry(pantry, out_toml)
    reloaded = load_pantry(out_toml)
    assert len(reloaded.all_items()) == len(pantry.all_items())
    assert expiring_items(reloaded, within_days=7, today=date(2026, 12, 12))[0].name == "Milch"


def test_resolve_cook2json_binary_finds_nuitka_standalone_exe(tmp_path: Path, monkeypatch) -> None:
    import sys

    from cooklang_core import resolve_cook2json_binary

    fake_dist = tmp_path / "main.dist"
    fake_bin = fake_dist / "assets" / "bin" / ("cook2json.exe" if sys.platform == "win32" else "cook2json")
    fake_bin.parent.mkdir(parents=True)
    fake_bin.write_bytes(b"stub")
    fake_exe = fake_dist / "KochmaschinePY.exe"
    fake_exe.write_bytes(b"stub")

    monkeypatch.delenv("COOK2JSON_BIN", raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    assert resolve_cook2json_binary() == fake_bin.resolve()
