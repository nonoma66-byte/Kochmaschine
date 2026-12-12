from __future__ import annotations

import ast
import os
import shutil
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from cooklang_core import load_menu, load_shopping_checked, load_shopping_list
from core.settings import AppSettings
from core.themes import load_all_themes
from ui.main_window import MainWindow
from ui.menu_planner_view import MenuPlannerView
from ui.shopping_view import ShoppingView

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "Rezepte"


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_views_are_decoupled_per_plan_guideline_2() -> None:
    """Leitplanke 2 (PLAN.md §7): Ansichten dürfen sich nicht gegenseitig importieren."""
    ui_dir = REPO_ROOT / "desktop" / "ui"
    checks = {
        "menu_planner_view.py": {"ui.shopping_view", "ui.cook_editor", "ui.pantry_view"},
        "shopping_view.py": {"ui.menu_planner_view", "ui.cook_editor", "ui.pantry_view"},
    }
    for fname, forbidden in checks.items():
        tree = ast.parse((ui_dir / fname).read_text(encoding="utf-8"), filename=fname)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in forbidden, f"{fname} darf {node.module} nicht direkt importieren!"


def test_menu_planner_load_edit_and_new_week(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    view = MenuPlannerView()
    view.set_recipes_dir(work_recipes)
    assert view.current_menu_path == (work_recipes / "Wochenplan_KW50.menu").resolve()
    assert len(view.current_plan.days) == 2

    # Rezept zu Tag 0 hinzufügen & sofort persistieren
    pesto = work_recipes / "Vorrat" / "Kraeuter_Pesto.cook"
    view.add_recipe_to_day(0, pesto, servings=6.0, auto_save=True)
    reloaded = load_menu(work_recipes / "Wochenplan_KW50.menu")
    assert len(reloaded.days[0].entries) == 2
    assert reloaded.days[0].entries[1].servings == 6.0

    # Eintrag wieder entfernen
    view.remove_entry_from_day(0, 1, auto_save=True)
    assert len(load_menu(work_recipes / "Wochenplan_KW50.menu").days[0].entries) == 1

    # Neue 7-Tage-Woche (Mo–So) anlegen
    created = view.create_new_week_plan(start_date=date(2026, 12, 14))
    assert created is not None and created.is_file()
    new_plan = load_menu(created)
    assert len(new_plan.days) == 7
    assert new_plan.days[0].heading == "Montag (2026-12-14)"
    assert new_plan.days[6].heading == "Sonntag (2026-12-20)"


def test_shopping_view_menu_mode_pantry_toggle_checked_and_recipe_mode(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    view = ShoppingView()
    view.set_recipes_dir(work_recipes)
    assert len(view.current_items) > 0
    assert any(it.in_pantry for it in view.current_items)

    # Vorräte ausblenden
    view.chk_exclude_pantry.setChecked(True)
    assert all(not it.in_pantry for it in view.current_items)
    view.chk_exclude_pantry.setChecked(False)

    # Abhaken eines Postens im Baum persistiert in .shopping-checked
    first_aisle = view.shopping_tree.topLevelItem(0)
    assert first_aisle is not None and first_aisle.childCount() > 0
    first_row = first_aisle.child(0)
    first_name = first_row.text(0)
    first_row.setCheckState(0, Qt.CheckState.Checked)
    saved_checked = load_shopping_checked(work_recipes / ".shopping-checked")
    assert first_name.lower() in saved_checked

    # .shopping-list speichern & wieder laden
    list_file = view.save_list_file()
    assert list_file is not None and list_file.is_file()
    assert len(load_shopping_list(list_file)) == len(view.current_items)

    # Einzelrezept-Modus: nur Pesto anhaken
    view.source_mode_combo.setCurrentIndex(1)
    assert view.recipe_list.count() == 3
    for i in range(view.recipe_list.count()):
        it = view.recipe_list.item(i)
        if it and "Pesto" in it.text():
            it.setCheckState(Qt.CheckState.Checked)
    names = {it.name for it in view.current_items}
    assert {"Basilikum", "Pinienkerne", "Parmesan"} <= names
    assert "Rote Linsen" not in names


def test_main_window_event_bus_syncs_menu_to_shopping(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    menu_events: list[Path] = []
    win = MainWindow(settings=AppSettings(recipes_dir=str(work_recipes)), themes=load_all_themes())
    try:
        win.plugin_manager.register_event("on_menu_changed", menu_events.append)
        # Neue Woche erstellen, nur Pesto planen -> ShoppingView aktualisiert sich automatisch via Event-Bus
        new_menu = win.menu_view.create_new_week_plan(start_date=date(2026, 12, 14))
        assert new_menu is not None
        assert menu_events[-1] == new_menu

        win.menu_view.add_recipe_to_day(0, work_recipes / "Vorrat" / "Kraeuter_Pesto.cook", servings=4.0)
        win.open_shopping_for_menu(new_menu)
        assert win._active_mode == "shopping"
        names = {it.name for it in win.shopping_view.current_items}
        assert "Basilikum" in names
        assert "Rote Linsen" not in names
    finally:
        win.close()
