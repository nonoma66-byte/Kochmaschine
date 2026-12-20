from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from cooklang_core import parse_recipe_text
from core import taxolang_engine
from core.settings import AppSettings
from core.themes import load_all_themes
from ui.main_window import MainWindow
from ui.print_dialog import PrintDialog
from ui.sigil_dialogs import IngredientSigilDialog
from ui.taxo_card_editor import TaxoCardDocument, TaxoCardEditor, TaxoProfileSchema

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "Rezepte"
PLUGIN_DIR = REPO_ROOT / "plugins" / "taxolang_warenkunde"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from plugins.taxolang_warenkunde.service import (
    WarenkundeIndex,
    calculate_recipe_nutrition,
    render_warenkunde_glossary_djot,
)


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _write_tiny_jpg(path: Path) -> Path:
    img = QImage(32, 32, QImage.Format.Format_RGB32)
    img.fill(QColor("#7A5C2E"))
    assert img.save(str(path), "JPG")
    return path


OLIVENOEL_TAXO = """---
kind: oil
parent: Pflanzenoele
botanical: Olea europaea
family: Oleaceae
lang: de
origin: Mittelmeerraum
nutrition_per_100g:
  calories: 884 kcal
  fat: 100 g
  carbohydrate: 0 g
  protein: 0 g
  salt: 0 g
media:
  default:
    author: "Test Fotografie"
    license: "CC-BY-SA 4.0"
---

== Charakter & Verwendung ==
~Olivenöl nativ extra{de} – auch ~Olivenöl{syn} oder ~Extra Vergine{it} – hat ein #Aroma{fruchtig, grasig} und einen #Rauchpunkt{160-190%°C}.

== Küche & Kombinatorik ==
Es &Harmoniert{Allium sativum} und &Harmoniert{Ocimum basilicum}. Zum heißen Braten dient &Ersatz{Rapsöl raffiniert}.

> Rezepthinweis: Nicht über 180 °C erhitzen.
"""

GARAM_MASALA_TAXO = """---
kind: blend
parent: Gewuerzmischungen
lang: de
origin: Nordindien
nutrition_per_100g:
  calories: 379 kcal
  protein: 15 g
  carbohydrate: 45 g
  fat: 15 g
---

== Charakter & Verwendung ==
~Garam Masala{de} – auch ~Indische Gewürzmischung{syn} – mit #Aroma{warm, süßlich-würzig}.
Enthält &Bestandteil{Cuminum cyminum} und &Bestandteil{Piper nigrum}.

== Küche & Kombinatorik ==
Im Notfall dient &Ersatz{Currypulver}. Eine klare &Konflikt{Anethum graveolens} entsteht mit feinem Dill.

> Rezepthinweis: Erst in den letzten 5 Minuten einrühren.
"""

DILL_TAXO = """---
kind: botanical
genus: Anethum
epithet: graveolens
author: L.
family: Apiaceae
lang: de
---

== Charakter & Verwendung ==
~Dill{de} – auch ~Gurkenkraut{syn} – #Pflanzenteil{Kraut} mit #Aroma{frisch, fein-anisartig}.
"""

PFEFFER_TAXO = """---
kind: botanical
genus: Piper
epithet: nigrum
author: L.
family: Piperaceae
lang: de
nutrition_per_100g:
  calories: 251 kcal
  protein: 10.4 g
  carbohydrate: 64 g
  fat: 3.3 g
media:
  spice:
    author: "Gewürzarchiv"
    license: "CC-BY-SA 4.0"
---

== Charakter & Verwendung ==
~Schwarzer Pfeffer{de} – auch ~Pfeffer{syn} – #Pflanzenteil{Beeren} mit #Aroma{scharf, holzig-warm}.
"""


def _seed_warenkunde_dir(target: Path) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PLUGIN_DIR / "warenkunde.profile.toml", target / "warenkunde.profile.toml")
    (target / "Olivenoel.taxo").write_text(OLIVENOEL_TAXO, encoding="utf-8")
    (target / "Garam_Masala.taxo").write_text(GARAM_MASALA_TAXO, encoding="utf-8")
    (target / "Dill.taxo").write_text(DILL_TAXO, encoding="utf-8")
    (target / "Schwarzer_Pfeffer.taxo").write_text(PFEFFER_TAXO, encoding="utf-8")
    _write_tiny_jpg(target / "Schwarzer_Pfeffer.spice.jpg")
    _write_tiny_jpg(target / "Olivenoel.default.jpg")
    return target


def test_taxolang_engine_v02_cli_and_pure_python_fallback(tmp_path: Path) -> None:
    info = taxolang_engine.get_backend_info()
    assert info.mode in ("native", "cli", "python")
    assert info.is_v02_capable is True

    taxo_file = tmp_path / "Olivenoel.taxo"
    taxo_file.write_text(OLIVENOEL_TAXO, encoding="utf-8")

    # 1. Reguläres Parsing (PyO3 oder taxo 0.2.0 CLI)
    parsed_cli = taxolang_engine.parse_file(taxo_file)
    assert parsed_cli["meta"]["botanical"] == "Olea europaea"
    assert len(parsed_cli["sections"]) >= 2

    # 2. Pure-Python-Fallback liefert kompatible Struktur
    parsed_py = taxolang_engine.parse_taxo_text_pure_python(OLIVENOEL_TAXO, path=taxo_file)
    assert parsed_py["meta"]["botanical"] == "Olea europaea"
    py_nodes = [
        n
        for sec in parsed_py["sections"]
        for blk in sec["blocks"]
        for n in blk["nodes"]
    ]
    assert any(n.get("type") == "alias" and n.get("label") == "Olivenöl" for n in py_nodes)
    assert any(n.get("type") == "attribute" and n.get("key") == "Rauchpunkt" for n in py_nodes)
    assert any(n.get("type") == "relation" and n.get("relation_type") == "Ersatz" for n in py_nodes)


def test_taxo_card_editor_renders_warenkunde_profile_losslessly() -> None:
    _ensure_qapp()
    schema = TaxoProfileSchema.from_toml_file(PLUGIN_DIR / "warenkunde.profile.toml")
    assert schema.name == "warenkunde"
    assert schema.kind_field == "kind"
    assert {"botanical", "oil", "blend"}.issubset(set(schema.allowed_kinds))

    editor = TaxoCardEditor(profile=schema)
    editor.load_text(OLIVENOEL_TAXO, card_id="Olivenoel")
    assert TaxoCardDocument.parse(editor.to_text()).meta["botanical"] == "Olea europaea"

    # Formular -> Rohtext -> Formular Roundtrip bewahrt komplexe Blöcke (nutrition_per_100g, media)
    editor.set_mode("raw")
    raw_txt = editor.to_text()
    assert "nutrition_per_100g" in raw_txt
    assert "884 kcal" in raw_txt
    assert "CC-BY-SA 4.0" in raw_txt
    editor.set_mode("form")
    assert TaxoCardDocument.parse(editor.to_text()).meta["nutrition_per_100g"]["calories"] == "884 kcal"
    editor.close()


def test_warenkunde_index_conflicts_substitutes_hover_nutrition_and_glossary(tmp_path: Path) -> None:
    _ensure_qapp()
    wk_dir = _seed_warenkunde_dir(tmp_path / "Warenkunde")
    idx = WarenkundeIndex.load_directory(wk_dir, profile_spec=wk_dir / "warenkunde.profile.toml")
    assert len(idx.entries) == 4

    # Matching über ~Name{de} und ~Synonym{syn} (case-insensitiv)
    oil = idx.find_entry("olivenöl")
    assert oil is not None and oil.botanical == "Olea europaea"
    assert idx.find_entry("Extra Vergine") is oil
    assert idx.find_entry("indische gewürzmischung") is not None

    # Hover-HTML
    hover_html = idx.render_hover_html("Olivenöl")
    assert hover_html is not None
    assert "Olea europaea" in hover_html
    assert "Rauchpunkt" in hover_html
    assert "Rapsöl raffiniert" in hover_html

    # &Konflikt-Erkennung (Garam Masala -> Anethum graveolens == Dill)
    conflicts = idx.find_conflicts(["Garam Masala", "Dill", "Olivenöl"])
    assert len(conflicts) == 1
    assert "Konflikt" in conflicts[0][2]

    # &Ersatz-Vorschläge
    subs = idx.find_substitutes("Olivenöl")
    assert any(s["name"] == "Rapsöl raffiniert" for s in subs)

    # Nährwert-Assistent inkl. transparenter Liste nicht berechenbarer Zutaten
    rec = parse_recipe_text(
        """---
title: Testgericht
servings: 2
---

@Olivenöl{2%EL} erhitzen, @Garam Masala{10%g}, @Zwiebel{1%Stück} und @Unbekanntes Kraut{5%g} anbraten.
"""
    )
    est = calculate_recipe_nutrition(rec.ingredients, servings=rec.servings, index=idx)
    assert est.per_serving["calories"].endswith(" kcal")
    assert est.per_serving["fat"].endswith(" g")
    assert len(est.included) == 2
    skipped_names = [n for n, _reason in est.skipped]
    assert "Zwiebel" in skipped_names
    assert "Unbekanntes Kraut" in skipped_names

    # Bebildertes Buch-Glossar inkl. media:-Nachweis
    glossary = render_warenkunde_glossary_djot(idx, include_media=True)
    assert "# Warenkunde-Glossar" in glossary
    assert "Piper nigrum L." in glossary
    assert "CC-BY-SA 4.0" in glossary
    assert "Olivenoel.default.jpg" in glossary

    # Apotheker-Etikett mit .spice.jpg kompiliert über Typst zu realem PDF
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)
    print_dlg = PrintDialog(
        recipes_dir=work_recipes,
        warenkunde_service=idx,
        initial_mode="etiketten",
    )
    rows = print_dlg.collect_label_rows()
    pepper_row = next(r for r in rows if "pfeffer" in r["title"].lower())
    assert pepper_row["botanical"] == "Piper nigrum L."
    assert pepper_row["family"] == "Piperaceae"
    assert pepper_row["subtitle"] == "Beeren"
    assert pepper_row["image_path"].endswith("Schwarzer_Pfeffer.spice.jpg")

    pdf_out = tmp_path / "apotheker_spice.pdf"
    res = print_dlg.export_pdf(pdf_out)
    assert res.output_pdf.is_file()
    assert res.output_pdf.read_bytes().startswith(b"%PDF-")
    print_dlg.close()


def test_plugin_disabled_clean_and_enabled_full_interactions_and_3_swap_modes(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)
    wk_dir = _seed_warenkunde_dir(tmp_path / "Warenkunde")

    # 1. Bei deaktiviertem Plugin bleibt der Kern 100 % fehlerfrei
    win_off = MainWindow(
        settings=AppSettings(recipes_dir=str(work_recipes), disabled_plugins=["taxolang_warenkunde"]),
        themes=load_all_themes(),
    )
    try:
        assert win_off.plugin_manager.get_service("warenkunde") is None
        win_off.open_file(work_recipes / "Hauptgerichte" / "Linseneintopf.cook")
        assert win_off.recipe_preview.current_recipe is not None
    finally:
        win_off.editor.mark_saved()
        win_off._header_dirty = False
        win_off.close()

    # 2. Aktiviertes Plugin: Hover, Strg+Klick, Konflikt-Banner, Nährwert-Assistent, Dialog-Slot, 3 Tausch-Modi
    recipe_path = work_recipes / "Hauptgerichte" / "Curry_Test.cook"
    recipe_src = """---
title: Curry Test
author: Test
servings: 2
tags: schnell, hauptgericht
---

== Zubereitung ==
@Olivenöl{2%EL} in #Pfanne{} erhitzen, @Garam Masala{10%g} und @Dill{1%Bund} zugeben.
"""
    recipe_path.write_text(recipe_src, encoding="utf-8")

    win = MainWindow(
        settings=AppSettings(recipes_dir=str(work_recipes)),
        themes=load_all_themes(),
    )
    try:
        wk = win.plugin_manager.get_service("warenkunde")
        assert wk is not None
        wk.set_warenkunde_dir(wk_dir, sync=True)

        win.open_file(recipe_path)
        assert not wk.conflict_frame.isHidden()
        assert "Konflikt" in wk.conflict_lbl.text()

        # Hover-Provider liefert Kurzprofil ohne Kollision
        hover_providers = win.plugin_manager.hover_providers.get("ingredient", [])
        assert len(hover_providers) >= 1
        assert "Olea europaea" in (hover_providers[0]({"name": "Olivenöl"}) or "")

        # Strg+Klick öffnet Olivenoel.taxo im TaxoCardEditor
        win._on_editor_sigil_ctrl_clicked("ingredient", {"name": "Olivenöl"})
        assert wk._active_card_path is not None and wk._active_card_path.name == "Olivenoel.taxo"
        assert "Olea europaea" in wk.card_editor.to_text()

        # Vorschau-Klick öffnet Dill.taxo
        win._on_preview_ingredient_clicked("Dill")
        assert wk._active_card_path is not None and wk._active_card_path.name == "Dill.taxo"
        assert "Anethum" in wk.card_editor.to_text()

        # Nährwert-Assistent schreibt flache YAML-Werte ins RecipeHeaderForm
        est = wk.run_nutrition_assistant(interactive=False)
        assert est is not None and est.per_serving["calories"].endswith(" kcal")
        assert win.header_form.calories_edit.text().endswith(" kcal")

        # @Zutat-Dialog-Fußzeile zeigt Warenkunde-Buttons & &Ersatz-Optionen
        dlg = IngredientSigilDialog(
            initial={"name": "Olivenöl", "quantity": "2", "unit": "EL"},
            recipes_dir=work_recipes,
            footer_builders=list(win._ingredient_dialog_footers),
            parent=win,
        )
        footer = dlg.findChild(object, "warenkundeDialogFooter")
        assert footer is not None
        assert footer.swap_combo.count() >= 1
        assert footer.btn_hint.isEnabled() is True
        dlg.close()

        # --- Modus 3: Sitzungsbasiert ("Nur für heute / Einkaufsliste") ---
        original_cook_bytes = recipe_path.read_bytes()
        menu_path = work_recipes / "Wochenplan_KW50.menu"
        original_menu_bytes = menu_path.read_bytes()

        res_sess = wk.apply_substitution("Olivenöl", "Rapsöl raffiniert", mode="session")
        assert res_sess["ok"] is True
        assert "Rapsöl raffiniert" in win.recipe_preview.browser.toHtml()
        assert any(it.name == "Rapsöl raffiniert" for it in win.shopping_view.current_items)
        # Originaldateien auf Platte bleiben 100 % unverändert!
        assert recipe_path.read_bytes() == original_cook_bytes
        assert menu_path.read_bytes() == original_menu_bytes
        wk.clear_session_substitutions()

        # --- Modus 2: Als Variante speichern ---
        res_var = wk.apply_substitution(
            "Olivenöl", "Rapsöl raffiniert", mode="variant", variant_label="heiß"
        )
        assert res_var["ok"] is True
        var_path = Path(res_var["path"])
        assert var_path.is_file()
        var_text = var_path.read_text(encoding="utf-8")
        assert "@Rapsöl raffiniert{2%EL}" in var_text
        assert "tags: schnell, hauptgericht, heiß" in var_text
        assert recipe_path.read_bytes() == original_cook_bytes

        # --- Modus 1: Im Rezept ersetzen ---
        res_rep = wk.apply_substitution("Olivenöl", "Rapsöl raffiniert", mode="replace")
        assert res_rep["ok"] is True and res_rep["count"] == 1
        assert "@Rapsöl raffiniert{2%EL}" in win.current_source_text()
    finally:
        win.editor.mark_saved()
        win._header_dirty = False
        win.close()
