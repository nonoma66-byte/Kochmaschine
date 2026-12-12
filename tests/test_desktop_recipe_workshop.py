from __future__ import annotations

import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

from core.settings import AppSettings
from core.themes import BUILTIN_THEMES, load_all_themes
from ui.cook_editor import CookEditor, detect_cooklang_element_at
from ui.main_window import MainWindow
from ui.recipe_preview import RecipePreviewPanel
from ui.recipe_tree import RecipeTreePanel

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "Rezepte"


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_recipe_tree_search_filters_and_crud(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    tree = RecipeTreePanel()
    tree.set_root_dir(work_recipes)
    assert len(tree.visible_recipe_paths()) == 3

    # Suche nach Zutat (@Kreuzkümmel)
    tree.search_edit.setText("Kreuzkümmel")
    assert [p.name for p in tree.visible_recipe_paths()] == ["Linseneintopf.cook"]

    # Gang-Filter
    tree.search_edit.clear()
    idx_beilage = tree.course_combo.findData("Beilage")
    assert idx_beilage > 0
    tree.course_combo.setCurrentIndex(idx_beilage)
    assert [p.name for p in tree.visible_recipe_paths()] == ["Ofenkartoffeln.cook"]

    # Tag-Filter
    tree.course_combo.setCurrentIndex(0)
    idx_vorrat = tree.tag_combo.findData("vorrat")
    assert idx_vorrat > 0
    tree.tag_combo.setCurrentIndex(idx_vorrat)
    assert [p.name for p in tree.visible_recipe_paths()] == ["Kraeuter_Pesto.cook"]
    tree.tag_combo.setCurrentIndex(0)

    # + Ordner und + Rezept
    new_dir = tree.create_folder(work_recipes, "Suppen")
    assert new_dir.is_dir()
    new_cook = tree.create_recipe(new_dir, "Tomatensuppe", author="Sven")
    assert new_cook.is_file()
    assert "title: Tomatensuppe" in new_cook.read_text(encoding="utf-8")

    # Umbenennen nimmt Cover + Schrittbild mit
    old_linsen = work_recipes / "Hauptgerichte" / "Linseneintopf.cook"
    renamed = tree.rename_recipe(old_linsen, "Roter_Linseneintopf")
    assert renamed.name == "Roter_Linseneintopf.cook"
    assert (work_recipes / "Hauptgerichte" / "Roter_Linseneintopf.jpg").is_file()
    assert (work_recipes / "Hauptgerichte" / "Roter_Linseneintopf.1.jpg").is_file()

    # Verschieben in anderen Unterordner nimmt Bilder ebenfalls mit
    moved = tree.move_recipe(renamed, new_dir)
    assert moved == new_dir / "Roter_Linseneintopf.cook"
    assert (new_dir / "Roter_Linseneintopf.jpg").is_file()

    # Drag-and-Drop-Zielauflösung & Drop zurück in den Hauptordner
    tree._on_recipe_dropped(moved, work_recipes)
    assert (work_recipes / "Roter_Linseneintopf.cook").is_file()
    assert (work_recipes / "Roter_Linseneintopf.jpg").is_file()
    assert not moved.exists()


def test_cook_editor_highlighting_snippets_and_element_detection() -> None:
    _ensure_qapp()
    ed = CookEditor()
    text = (FIXTURES / "Hauptgerichte" / "Linseneintopf.cook").read_text(encoding="utf-8")
    ed.set_clean_text(text)
    assert ed.is_dirty is False

    for theme in BUILTIN_THEMES.values():
        ed.apply_theme(theme)

    # Einfügehilfen markieren Dokument als geändert
    ed.insert_timer()
    assert ed.is_dirty is True
    assert "~Garzeit{15%min}" in ed.toPlainText()

    # Element-Erkennung für Plugin-Hover-Provider (@Zutat)
    line = "@Rote Linsen{250%g} mit @Salz würzen."
    hit1 = detect_cooklang_element_at(line, 5)
    assert hit1 is not None and hit1[0] == "ingredient" and hit1[1]["name"] == "Rote Linsen"
    hit2 = detect_cooklang_element_at(line, 26)
    assert hit2 is not None and hit2[0] == "ingredient" and hit2[1]["name"] == "Salz"


def test_recipe_preview_scaling_nutrition_and_photo_import(tmp_path: Path) -> None:
    _ensure_qapp()
    cook = tmp_path / "Linseneintopf.cook"
    shutil.copy2(FIXTURES / "Hauptgerichte" / "Linseneintopf.cook", cook)
    shutil.copy2(FIXTURES / "Hauptgerichte" / "Linseneintopf.jpg", tmp_path / "Linseneintopf.jpg")

    preview = RecipePreviewPanel()
    preview.update_from_source(cook.read_text(encoding="utf-8"), recipe_path=cook)
    assert preview.current_recipe is not None
    assert "430 kcal" in preview.nutrition_lbl.text()
    assert "✓ Konform" in preview.syntax_lbl.text()
    assert not preview.cover_frame.isHidden()

    # Portionsskalierung verdoppeln: Linsen 250 -> 500 g, fixes Olivenöl bleibt 1 EL
    preview.set_target_servings(8.0)
    html_out = preview.browser.toHtml()
    assert "500 g" in html_out
    assert "1 EL" in html_out

    # Foto-Import als Schrittbild (.1.jpg)
    raw_photo = tmp_path / "kamera.png"
    Image.new("RGB", (1800, 1200), (200, 140, 80)).save(raw_photo, "PNG")
    imported = preview.import_photo_from_file(raw_photo, step_number=1)
    assert imported == tmp_path / "Linseneintopf.1.jpg"
    assert imported.is_file()


def test_main_window_recipe_workshop_flow(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    saved_events: list[Path] = []
    settings = AppSettings(recipes_dir=str(work_recipes))
    win = MainWindow(settings=settings, themes=load_all_themes())
    try:
        win.plugin_manager.register_event("on_recipe_saved", saved_events.append)
        assert len(win.recipe_tree.visible_recipe_paths()) == 3

        target = work_recipes / "Beilagen" / "Ofenkartoffeln.cook"
        win.open_file(target)
        assert win.current_file == target.resolve()
        assert win.recipe_preview.current_recipe is not None
        assert "Ofenkartoffeln" in win.recipe_preview.current_recipe.title

        # Bearbeiten & Speichern löst Plugin-Event `on_recipe_saved` aus
        win.editor.appendPlainText("\n> Tipp: Mit Kräuterquark servieren.\n")
        assert win.editor.is_dirty is True
        assert win.save_current_file() is True
        assert win.editor.is_dirty is False
        assert saved_events == [target.resolve()]
        assert "Kräuterquark" in target.read_text(encoding="utf-8")
    finally:
        win.close()
