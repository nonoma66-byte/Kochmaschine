from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.i18n import init_i18n, tr
from core.import_pipeline import format_quantity, normalize_unit, scale_cooklang_recipe
from core.regex_store import RegexPatternStore
from core.settings import APP_NAME, AppSettings, get_user_data_dir
from core.themes import BUILTIN_THEMES, load_all_themes
from core.typst_params import parse_typst_params_from_text
from ui.command_palette import CommandPalette, PaletteCommand
from ui.hover_preview import HoverPreviewPopup
from ui.main_window import MainWindow
from ui.splash import TypewriterSplash
from ui.typst_params_widget import TypstParamsWidget


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_app_identity_is_separated() -> None:
    assert APP_NAME == "KochmaschinePY"
    assert get_user_data_dir().name == "KochmaschinePY"


def test_settings_roundtrip_recipes_dir(tmp_path: Path) -> None:
    target = tmp_path / "settings.json"
    s = AppSettings(theme="nacht", recipes_dir="D:/Rezepte")
    s.save(target)
    loaded = AppSettings.load(target)
    assert loaded.theme == "nacht"
    assert loaded.recipes_dir == "D:/Rezepte"


def test_i18n_and_typst_params_and_regex_store(tmp_path: Path) -> None:
    init_i18n("de")
    assert tr("app.title") == "Kochmaschine"
    assert tr("view.shopping") == "Wagenkunde"

    params = parse_typst_params_from_text(
        "// @param start_index | int(1..40) | Startposition | default=1 | group=Etiketten\n"
    )
    assert len(params) == 1
    assert params[0].key == "start_index"
    assert params[0].default_as_int() == 1

    store = RegexPatternStore(tmp_path / "regex_patterns.json")
    store.upsert_favorite("Komma zu Punkt", r"(\d),(\d)", r"$1.$2")
    assert store.get_favorite("Komma zu Punkt") is not None


def test_cooklang_scaling_helper() -> None:
    assert normalize_unit("tbsp") == "EL"
    assert format_quantity(1.5) == "1,5"
    scaled = scale_cooklang_recipe(
        {
            "metadata": {"title": "Linsensuppe", "servings": 2},
            "ingredients": [{"name": "Linsen", "quantity": 100, "units": "gramm"}],
            "steps": [],
        },
        target_servings=4,
    )
    assert scaled["ingredients"][0]["quantity"] == 200.0
    assert scaled["ingredients"][0]["unit"] == "g"


def test_desktop_widgets_and_plugin_api_v2_1(tmp_path: Path) -> None:
    _ensure_qapp()
    settings = AppSettings()
    themes = load_all_themes()
    assert "papier" in themes

    splash = TypewriterSplash(theme=BUILTIN_THEMES["papier"], version="0.1.0.0")
    assert splash.TITLE_TEXT == "Die Kochmaschine"
    assert splash._has_custom_image is True
    splash.close()

    ico_path = Path(__file__).resolve().parent.parent / "desktop" / "assets" / "app.ico"
    ico = QIcon(str(ico_path))
    assert not ico.isNull()
    assert len(ico.availableSizes()) == 7

    params_widget = TypstParamsWidget()
    params_widget.load_template("// @param cols | int(1..6) | Spalten | default=3\n")
    assert params_widget.get_values() == {"cols": "3"}

    popup = HoverPreviewPopup()
    popup.close()

    palette = CommandPalette([PaletteCommand("Test", "Ctrl+T", lambda: None)])
    assert palette.result_list.count() == 1
    palette.close()

    win = MainWindow(settings=settings, themes=themes)
    try:
        # Plugin-API v2.1 hat shortcut_drawer.py fehlerfrei geladen
        loaded_ids = {p.plugin_id: p for p in win.plugin_manager.plugins}
        assert "shortcut_drawer" in loaded_ids
        assert loaded_ids["shortcut_drawer"].error is None

        win.switch_view_mode("menu")
        assert win._active_mode == "menu"
        win.switch_view_mode("shopping")
        assert win._active_mode == "shopping"
        win.switch_view_mode("pantry")
        assert win._active_mode == "pantry"
    finally:
        win.close()
