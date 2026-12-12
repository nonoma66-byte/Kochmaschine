from __future__ import annotations

import ast
import os
import shutil
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from cooklang_core import PantryItem, load_pantry
from core.settings import AppSettings
from core.themes import load_all_themes
from ui.main_window import MainWindow
from ui.pantry_view import PantryView
from ui.print_dialog import PrintDialog

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "Rezepte"


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_pantry_view_is_decoupled_from_other_views() -> None:
    pantry_file = REPO_ROOT / "desktop" / "ui" / "pantry_view.py"
    tree = ast.parse(pantry_file.read_text(encoding="utf-8"), filename=str(pantry_file))
    forbidden = {"ui.menu_planner_view", "ui.shopping_view", "ui.cook_editor"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert node.module not in forbidden


def test_pantry_view_crud_filters_and_cookable(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    view = PantryView()
    view.set_recipes_dir(work_recipes)
    view.refresh(today=date(2026, 12, 12))
    assert view.table.rowCount() == 8

    # Filter: nur unter Mindestbestand (Milch + Schwarzer Pfeffer)
    view.chk_only_low.setChecked(True)
    assert view.table.rowCount() == 2
    view.chk_only_low.setChecked(False)

    # Filter: nur ablaufend/abgelaufen (Milch + Parmesan)
    view.chk_only_expiring.setChecked(True)
    view._populate_inventory_table(today=date(2026, 12, 12))
    assert view.table.rowCount() == 2
    view.chk_only_expiring.setChecked(False)

    # Artikel hinzufügen & in pantry.toml persistieren
    view.add_or_update_item(
        PantryItem(
            name="Basilikum",
            location="fridge",
            quantity=1.0,
            quantity_text="1",
            unit="Bund",
        )
    )
    reloaded = load_pantry(work_recipes / "pantry.toml")
    assert any(it.name == "Basilikum" for it in reloaded.all_items())

    # „Was kann ich kochen?“-Ranking
    cookable = view.compute_cookable_recipes(min_ratio=0.0)
    assert len(cookable) == 3
    assert cookable[0][1].coverage_ratio >= cookable[-1][1].coverage_ratio

    # Artikel wieder entfernen
    assert view.remove_item("fridge", "Basilikum") is True
    assert all(it.name != "Basilikum" for it in load_pantry(work_recipes / "pantry.toml").all_items())


def test_print_dialog_compiles_all_four_typst_templates_to_real_pdfs(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    class _DummyWarenkunde:
        def lookup(self, name: str) -> dict[str, str]:
            if "pfeffer" in name.lower():
                return {"botanical": "Piper nigrum", "family": "Piperaceae", "part": "Beeren"}
            if "kreuzkümmel" in name.lower():
                return {"botanical": "Cuminum cyminum", "family": "Apiaceae", "part": "Samen"}
            return {}

    dlg = PrintDialog(
        recipes_dir=work_recipes,
        current_recipe_path=work_recipes / "Hauptgerichte" / "Linseneintopf.cook",
        current_menu_path=work_recipes / "Wochenplan_KW50.menu",
        warenkunde_service=_DummyWarenkunde(),
        initial_mode="rezept",
    )

    # 1. Einzelrezept (inkl. Titelbild + Skalierung)
    dlg.recipe_servings_spin.setValue(6.0)
    pdf_rezept = tmp_path / "rezept.pdf"
    res1 = dlg.export_pdf(pdf_rezept)
    assert res1.output_pdf.is_file()
    assert res1.output_pdf.read_bytes().startswith(b"%PDF-")

    # 2. Wagenkunde (Einkaufsliste)
    dlg.mode_combo.setCurrentIndex(dlg.mode_combo.findData("wagenkunde"))
    assert dlg.params_widget.has_params()
    pdf_shop = tmp_path / "wagenkunde.pdf"
    res2 = dlg.export_pdf(pdf_shop)
    assert res2.output_pdf.is_file()
    assert res2.output_pdf.read_bytes().startswith(b"%PDF-")

    # 3. Pantry-Inventur
    dlg.mode_combo.setCurrentIndex(dlg.mode_combo.findData("pantry"))
    pdf_pantry = tmp_path / "pantry.pdf"
    res3 = dlg.export_pdf(pdf_pantry)
    assert res3.output_pdf.is_file()
    assert res3.output_pdf.read_bytes().startswith(b"%PDF-")

    # 4. Gläser-Etiketten DIN A4 (Apotheker-Look + Startposition 5 + Schnittlinien + Rezept-Etikett)
    dlg.mode_combo.setCurrentIndex(dlg.mode_combo.findData("etiketten"))
    dlg.append_label_from_current_recipe()
    rows = dlg.collect_label_rows()
    assert any(r["botanical"] == "Piper nigrum" for r in rows)
    dlg.params_widget.set_values({"start_index": "5", "style": "apotheker", "show_cut_lines": "true"})
    pdf_labels_ap = tmp_path / "etiketten_apotheker.pdf"
    res4 = dlg.export_pdf(pdf_labels_ap)
    assert res4.output_pdf.is_file()
    assert res4.output_pdf.read_bytes().startswith(b"%PDF-")

    # Schlichter Stil ebenfalls prüfen
    dlg.params_widget.set_values({"start_index": "1", "style": "schlicht", "cols": "4", "rows": "10"})
    pdf_labels_plain = tmp_path / "etiketten_schlicht.pdf"
    res5 = dlg.export_pdf(pdf_labels_plain)
    assert res5.output_pdf.is_file()
    assert res5.output_pdf.read_bytes().startswith(b"%PDF-")
    dlg.close()


def test_main_window_pantry_event_updates_shopping(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    pantry_events: list[Path] = []
    win = MainWindow(settings=AppSettings(recipes_dir=str(work_recipes)), themes=load_all_themes())
    try:
        win.plugin_manager.register_event("on_pantry_changed", pantry_events.append)
        # Vorher ist Basilikum NICHT im Vorrat
        basil_before = next(it for it in win.shopping_view.current_items if it.name == "Basilikum")
        assert basil_before.in_pantry is False

        # In PantryView hinzufügen -> Event-Bus aktualisiert ShoppingView automatisch!
        win.pantry_view.add_or_update_item(
            PantryItem(name="Basilikum", location="fridge", quantity=1.0, quantity_text="1", unit="Bund")
        )
        assert len(pantry_events) == 1
        basil_after = next(it for it in win.shopping_view.current_items if it.name == "Basilikum")
        assert basil_after.in_pantry is True
    finally:
        win.close()
