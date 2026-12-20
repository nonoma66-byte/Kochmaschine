"""Tests für Spec 001: Klartext-Diagnosen, Timer-Normalisierung, Kopf-Formular & In-Place-Sigil-Dialoge."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton

from cooklang_core import (
    cleanup_cook_source,
    dump_frontmatter,
    format_timer_german,
    lint_cook_syntax,
    parse_recipe_text,
    preprocess_cook_source,
    render_cook_document,
    split_frontmatter,
)
from core.settings import AppSettings
from core.themes import load_all_themes
from ui.cook_editor import CookEditor, detect_cooklang_element_at
from ui.main_window import MainWindow
from ui.print_dialog import build_recipe_print_payload
from ui.recipe_header_form import RecipeHeaderForm
from ui.sigil_dialogs import (
    CookwareSigilDialog,
    IngredientSigilDialog,
    TimerSigilDialog,
    format_cookware_sigil,
    format_ingredient_sigil,
    format_timer_result,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "Rezepte"


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_cook2json_structured_diagnostics_on_invalid_unit() -> None:
    raw = "---\ntitle: Fehlerrezept\nservings: 2\n---\n\nTeig ~Ruhen{5%Aepfel} lassen.\n"
    recipe = parse_recipe_text(raw)
    parser_errors = [d for d in recipe.diagnostics if d.source == "parser" and d.severity == "error"]
    assert parser_errors
    assert parser_errors[0].line == 6
    assert parser_errors[0].col >= 1
    assert "Aepfel" in parser_errors[0].message or "Aepfel" in parser_errors[0].snippet


def test_timer_normalization_comma_cleanup_and_long_term_hints() -> None:
    raw = (
        "---\n"
        "title: Pökelbraten\n"
        "servings: 4\n"
        "rest time: 2 Tage\n"
        "tags:\n"
        "  - vorrat\n"
        "  - braten\n"
        "---\n\n"
        "== Vorbereitung ==\n\n"
        "@Mehl{1,5%EL} mischen und ~Pökeln{2%d} sowie ~Kurz{30%Sekunden} ruhen lassen.\n"
        "Danach ~Reifen{8%Wochen} im Keller lagern.\n"
    )
    pre, norm_diags, hints = preprocess_cook_source(raw)
    assert "~Pökeln{48%h}" in pre
    assert "~Kurz{30%s}" in pre
    assert "@Mehl{1.5%EL}" in pre
    assert "Reifen (8 Wochen)" in pre
    assert any("8 Wochen" in h for h in hints)
    assert len(norm_diags) == 4
    assert all(d.fixable for d in norm_diags)

    # Parsen stürzt trotz ~Pökeln{2%d} und 1,5%EL nicht ab und liefert strukturierte Diagnosen
    recipe = parse_recipe_text(raw)
    assert recipe.title == "Pökelbraten"
    assert recipe.rest_time == "2 Tage"
    assert any(t.name == "Pökeln" and t.quantity == 48.0 and t.unit == "h" for t in recipe.timers)
    assert any(i.name == "Mehl" and i.quantity == 1.5 for i in recipe.ingredients)
    assert any(d.fixable for d in recipe.diagnostics)

    # 1-Klick-Bereinigung macht die Datei regelkonform
    cleaned, count = cleanup_cook_source(raw)
    assert count >= 4
    assert "~Pökeln{48%h}" in cleaned
    assert "@Mehl{1.5%EL}" in cleaned
    assert "tags: vorrat, braten" in cleaned
    assert lint_cook_syntax(cleaned) == []


def test_german_timer_formatting_and_print_payload() -> None:
    assert format_timer_german(30, "s") == "30 Sek."
    assert format_timer_german(15, "min") == "15 Min."
    assert format_timer_german(1.5, "h") == "1,5 Std."
    assert format_timer_german(48, "h") == "2 Tage (48 h)"
    assert format_timer_german(60, "h") == "2,5 Tage (60 h)"

    src = (
        "---\n"
        "title: Sauerteig\n"
        "servings: 1\n"
        "rest time: 48 h\n"
        "source: https://example.org/brot\n"
        "---\n\n"
        "Teig ~Gare{48%h} ruhen lassen.\n"
    )
    recipe = parse_recipe_text(src)
    payload = build_recipe_print_payload(recipe)
    assert payload["rest_time"] == "48 h"
    assert payload["source"] == "https://example.org/brot"
    assert payload["timers"] == ["Gare: 2 Tage (48 h)"]
    assert "2 Tage (48 h)" in payload["sections"][0]["steps"][0]["text"]


def test_linter_detects_isolated_tilde_and_ignores_comments() -> None:
    src = (
        "---\n"
        "title: Lintertest\n"
        "servings: 2\n"
        "---\n\n"
        "-- Kommentar mit ~15 min und **fett** wird ignoriert\n"
        "[- Blockkommentar mit ### Überschrift und @Mehl{1,5%g} -]\n"
        "Hier steht ein isoliertes ~15 min im Text.\n"
    )
    diags = lint_cook_syntax(src)
    assert len(diags) == 1
    assert diags[0].line == 8
    assert "Isoliertes `~`" in diags[0].message


def test_frontmatter_lossless_roundtrip_unknown_keys() -> None:
    meta = {
        "title": "Geheimrezept",
        "servings": 4,
        "rest time": "12 h",
        "source": "Omas Heft S. 42",
        "tags": "rezept, klassiker",
        "difficulty": "mittel",
        "custom_rating": 5,
        "custom_list": ["herbst", "winter"],
    }
    doc = render_cook_document(meta, "== Zubereitung ==\n\n@Salz{=1%TL} zugeben.\n")
    parsed, body = split_frontmatter(doc)
    assert parsed["difficulty"] == "mittel"
    assert parsed["custom_rating"] == 5
    assert parsed["custom_list"] == ["herbst", "winter"]
    assert parsed["rest time"] == "12 h"
    assert parsed["source"] == "Omas Heft S. 42"
    assert "== Zubereitung ==" in body


def test_cook_editor_extended_sigil_detection_and_replace() -> None:
    _ensure_qapp()
    line = "@./Vorrat/Pesto{=2%EL}(optional) in #Großer Topf{1} für ~Köcheln{20%min} erhitzen."

    hit_ing = detect_cooklang_element_at(line, 5)
    assert hit_ing is not None and hit_ing[0] == "ingredient"
    assert hit_ing[1]["is_subrecipe"] is True
    assert hit_ing[1]["fixed"] is True
    assert hit_ing[1]["optional"] is True
    assert hit_ing[1]["unit"] == "EL"

    hit_cw = detect_cooklang_element_at(line, 40)
    assert hit_cw is not None and hit_cw[0] == "cookware"
    assert hit_cw[1]["name"] == "Großer Topf"
    assert hit_cw[1]["quantity"] == "1"

    hit_tm = detect_cooklang_element_at(line, 62)
    assert hit_tm is not None and hit_tm[0] == "timer"
    assert hit_tm[1]["name"] == "Köcheln"
    assert hit_tm[1]["quantity"] == "20"
    assert hit_tm[1]["unit"] == "min"

    ed = CookEditor()
    ed.set_clean_text(line)
    assert ed.replace_span_in_block(0, hit_tm[1]["start"], hit_tm[1]["end"], "~Sanft köcheln{25%min}")
    assert "~Sanft köcheln{25%min}" in ed.toPlainText()


def test_sigil_formatters_and_dialogs(tmp_path: Path) -> None:
    _ensure_qapp()
    assert (
        format_ingredient_sigil(
            name="Schwarzer Pfeffer",
            quantity="1,5",
            unit="TL",
            fixed=True,
            optional=True,
            note="frisch gemahlen",
        )
        == "@Schwarzer Pfeffer{=1.5%TL}(frisch gemahlen, optional)"
    )
    assert (
        format_ingredient_sigil(name="Vorrat/Pesto.cook", quantity="2", unit="EL", is_subrecipe=True)
        == "@./Vorrat/Pesto{2%EL}"
    )
    assert format_cookware_sigil(name="Große Pfanne", quantity="") == "#Große Pfanne{}"
    assert format_timer_result(name="Pökeln", duration="2", unit_key="d", days_as_rest_time=False) == (
        "~Pökeln{48%h}",
        "",
    )
    assert format_timer_result(name="Pökeln", duration="2", unit_key="d", days_as_rest_time=True) == (
        "Pökeln (2 Tage)",
        "2 Tage",
    )

    # Plugin-Fußzeilen-Slot im IngredientSigilDialog
    footer_called: list[str] = []

    def _build_footer(dlg: IngredientSigilDialog) -> QPushButton:
        footer_called.append(dlg.current_ingredient_name())
        return QPushButton("Warenkunde öffnen")

    dlg = IngredientSigilDialog(
        initial={"name": "Kreuzkümmel", "quantity": "1", "unit": "TL"},
        recipes_dir=tmp_path,
        footer_builders=[_build_footer],
    )
    assert footer_called == ["Kreuzkümmel"]
    assert not dlg.plugin_footer_frame.isHidden()
    assert dlg.render_sigil() == "@Kreuzkümmel{1%TL}"

    cw_dlg = CookwareSigilDialog(initial={"name": "Topf"})
    assert cw_dlg.render_sigil() == "#Topf{}"

    tm_dlg = TimerSigilDialog(initial={"name": "Ruhe", "quantity": "3", "unit": "d"})
    tm_dlg.rb_days_rest.setChecked(True)
    assert tm_dlg.render_result() == ("Ruhe (3 Tage)", "3 Tage")


def test_header_form_roundtrip_and_main_window_diagnostics_jump_and_cleanup(tmp_path: Path) -> None:
    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)

    # Rezept mit unbekanntem YAML-Key + ~Pökeln{2%d} + 1,5%EL anlegen
    test_cook = work_recipes / "Test_Diagnose.cook"
    test_cook.write_text(
        "---\n"
        "title: Diagnose-Test\n"
        "servings: 4\n"
        "rest time: 2 Tage\n"
        "tags: rezept, test\n"
        "custom_note: bleibt erhalten\n"
        "---\n\n"
        "== Zubereitung ==\n\n"
        "@Mehl{1,5%EL} anrühren.\n"
        "Danach ~Pökeln{2%d} ruhen lassen.\n",
        encoding="utf-8",
    )

    form = RecipeHeaderForm()
    meta, _body = split_frontmatter(test_cook.read_text(encoding="utf-8"))
    form.load_metadata(meta)
    assert form.title_edit.text() == "Diagnose-Test"
    assert form.rest_time_edit.text() == "2 Tage"
    rebuilt_meta = form.to_metadata()
    assert rebuilt_meta["custom_note"] == "bleibt erhalten"
    assert "custom_note: bleibt erhalten" in dump_frontmatter(rebuilt_meta)

    settings = AppSettings(recipes_dir=str(work_recipes))
    win = MainWindow(settings=settings, themes=load_all_themes())
    try:
        win.open_file(test_cook)
        assert not win.header_form.is_raw_mode
        assert win.header_form.title_edit.text() == "Diagnose-Test"
        # Editor zeigt nur den Body (ohne YAML-Kopf)
        assert "---" not in win.editor.toPlainText()
        assert win.recipe_preview.current_recipe is not None
        assert "2 Tage (48 h)" in win.recipe_preview.browser.toHtml()
        assert not win.recipe_preview.diag_frame.isHidden()
        assert not win.recipe_preview.btn_cleanup_syntax.isHidden()

        # Klick auf Diagnose in der Zeile mit ~Pökeln{2%d} springt exakt in die richtige Editor-Zeile
        poekeln_diag = next(d for d in win.recipe_preview.diagnostics if "Pökeln" in d.message)
        win._on_diagnostic_clicked(poekeln_diag)
        cursor_line_text = win.editor.textCursor().block().text()
        assert "~Pökeln{2%d}" in cursor_line_text

        # Umschalter Formular -> Rohtext -> Formular ist 100 % verlustfrei inkl. custom_note
        win.header_form.set_raw_mode(True, emit_signal=True)
        assert "custom_note: bleibt erhalten" in win.editor.toPlainText()
        win.header_form.set_raw_mode(False, emit_signal=True)
        assert win.header_form.to_metadata()["custom_note"] == "bleibt erhalten"

        # 1-Klick-Bereinigung korrigiert @Mehl{1,5%EL} und ~Pökeln{2%d}
        win._on_cleanup_requested()
        assert "@Mehl{1.5%EL}" in win.editor.toPlainText()
        assert "~Pökeln{48%h}" in win.editor.toPlainText()
        assert win.recipe_preview.diagnostics == []
        assert "✓ Konform" in win.recipe_preview.syntax_lbl.text()

        # Speichern bewahrt custom_note und die bereinigte Syntax
        assert win.save_current_file() is True
        saved_text = test_cook.read_text(encoding="utf-8")
        assert "custom_note: bleibt erhalten" in saved_text
        assert "~Pökeln{48%h}" in saved_text
        assert "@Mehl{1.5%EL}" in saved_text
    finally:
        win.editor.mark_saved()
        win._header_dirty = False
        win.close()
