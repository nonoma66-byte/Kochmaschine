from __future__ import annotations

import ast
import os
import shutil
from datetime import date, datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate, QDateTime, QTime
from PySide6.QtWidgets import QApplication

from cooklang_core import (
    BATCHES_FILENAME,
    build_schedule_plan,
    collect_kitchen_events,
    create_batch_from_plan,
    extract_recipe_phases,
    load_batches,
    load_pantry,
    parse_recipe_text,
    render_plan_ics,
    transfer_batch_to_pantry,
    upsert_batch,
)
from core.settings import AppSettings
from core.themes import load_all_themes
from ui.kitchen_calendar_view import ScheduleBatchDialog
from ui.main_window import MainWindow
from ui.print_dialog import PrintDialog

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "Rezepte"


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


SCHLEHENLIKOER_COOK = """---
title: Schlehenlikör
author: Test
servings: 1
yield: 1.5 l
tags: likör, winter, langzeit
---

== Ansetzen & Mazeration ==
@Schlehen{500%g} anpieksen, mit @Kandiszucker{250%g} und @Korn{700%ml} in #Großes Einmachglas{} geben und 8 Wochen kühl und dunkel ziehen lassen.

== Abfüllen & Nachreife ==
Durch ein Tuch abseihen, in Flaschen füllen und weitere 4 Wochen nachreifen lassen.

> Hinweis: Hält sich ungeöffnet mindestens 12 Monate im dunklen Keller.
"""


def test_backward_schlehenlikoer_8w_plus_4w_ready_24_dec() -> None:
    recipe = parse_recipe_text(SCHLEHENLIKOER_COOK)
    phases = extract_recipe_phases(recipe)
    assert len(phases) == 2
    assert phases[0].amount == 8.0 and phases[0].unit == "w"
    assert phases[1].amount == 4.0 and phases[1].unit == "w"
    # Der `> Hinweis:` mit "12 Monate" darf NICHT als Herstellungs-Etappe landen
    assert all(p.unit != "mo" for p in phases)

    plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=date(2026, 12, 24),
        shopping_lead_days=3,
        now=datetime(2026, 8, 1, 10, 0),
        recipe_ref="Getraenke/Schlehenlikoer.cook",
    )
    assert plan.all_day is True
    assert plan.starts_in_past is False
    assert plan.start_at is not None and plan.start_at.date() == date(2026, 10, 1)
    assert plan.finish_at is not None and plan.finish_at.date() == date(2026, 12, 24)

    by_kind = {m.kind: m for m in plan.milestones}
    assert by_kind["shopping"].at.date() == date(2026, 9, 28)
    assert by_kind["start"].at.date() == date(2026, 10, 1)
    assert by_kind["step"].at.date() == date(2026, 11, 26)
    assert by_kind["finish"].at.date() == date(2026, 12, 24)

    # Rückwärts-Planung mit Start in der Vergangenheit -> Warnung + Alternativ-Fertigdatum
    late_plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=date(2026, 12, 24),
        shopping_lead_days=3,
        now=datetime(2026, 11, 10, 9, 0),
    )
    assert late_plan.starts_in_past is True
    assert late_plan.alternative_finish_at is not None
    assert late_plan.alternative_finish_at.date() == date(2027, 2, 2)
    assert "Vergangenheit" in late_plan.past_warning
    assert "02.02.2027" in late_plan.past_warning


def test_backward_short_term_sourdough_and_roast_at_13_00() -> None:
    sourdough_cook = """---
title: Sauerteigbrot
servings: 1
---

== Teigbereitung ==
@Weizenmehl{500%g} mit Wasser vermengen und ~Autolyse{30%min} quellen lassen.

== Gare ==
Mit @Sauerteig{100%g} falten und ~Stockgare{2%h} gehen lassen.

== Backen ==
Im #Gusseisentopf{} ~Backen{45%min} knusprig backen.
"""
    recipe = parse_recipe_text(sourdough_cook)
    phases = extract_recipe_phases(recipe)
    assert [(p.amount, p.unit) for p in phases] == [(30.0, "min"), (2.0, "h"), (45.0, "min")]

    plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=datetime(2026, 12, 20, 13, 0),
        shopping_lead_days=0,
        now=datetime(2026, 12, 20, 8, 0),
    )
    assert plan.all_day is False
    assert plan.starts_in_past is False
    assert plan.start_at == datetime(2026, 12, 20, 9, 45)
    assert plan.finish_at == datetime(2026, 12, 20, 13, 0)
    assert [m.at for m in plan.milestones] == [
        datetime(2026, 12, 20, 9, 45),
        datetime(2026, 12, 20, 10, 15),
        datetime(2026, 12, 20, 12, 15),
        datetime(2026, 12, 20, 13, 0),
    ]

    # Zu spät dran: jetzt ist schon 10:30 Uhr -> Alternative 13:45 Uhr
    late_plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=datetime(2026, 12, 20, 13, 0),
        shopping_lead_days=0,
        now=datetime(2026, 12, 20, 10, 30),
    )
    assert late_plan.starts_in_past is True
    assert late_plan.alternative_finish_at == datetime(2026, 12, 20, 13, 45)


def test_metadata_fallback_and_calendar_months() -> None:
    meta_only = """---
title: Knoblauch-Honig-Ferment
servings: 1
prep time: 15 min
rest time: 2 Monate
---

@Knoblauch{200%g} mit @Honig{300%g} in ein Glas geben.
"""
    recipe = parse_recipe_text(meta_only)
    phases = extract_recipe_phases(recipe)
    assert len(phases) == 2
    assert phases[0].title == "Vorbereitung" and phases[0].unit == "min"
    assert phases[1].title == "Ruhe- / Reifezeit" and phases[1].amount == 2.0 and phases[1].unit == "mo"

    plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=date(2026, 12, 24),
        shopping_lead_days=0,
        now=datetime(2026, 9, 1, 9, 0),
    )
    assert plan.all_day is True
    assert plan.start_at is not None and plan.start_at.date() == date(2026, 10, 24)


def test_ics_export_rfc5545_all_day_timed_and_75_octet_folding() -> None:
    recipe = parse_recipe_text(SCHLEHENLIKOER_COOK)
    plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=date(2026, 12, 24),
        shopping_lead_days=3,
        now=datetime(2026, 8, 1, 10, 0),
        recipe_ref="Getraenke/Schlehenlikoer.cook",
    )
    # Extra-lange Notiz mit Umlauten, Komma und Semikolon für Folding & Escaping
    plan.milestones[1].notes = (
        "Schlehen gründlich anpieksen; mit Kandiszucker, Gewürznelken und kräftigem Korn "
        "übergießen und an einem kühlen, dunklen Ort ruhen lassen."
    )
    ics_text = render_plan_ics(plan, dtstamp=datetime(2026, 9, 1, 12, 0))

    assert "\r\n" in ics_text
    assert ics_text.startswith("BEGIN:VCALENDAR\r\n")
    assert ics_text.endswith("END:VCALENDAR\r\n")
    assert "VERSION:2.0\r\n" in ics_text
    assert "DTSTART;VALUE=DATE:20261001\r\n" in ics_text
    assert "DTEND;VALUE=DATE:20261002\r\n" in ics_text
    assert "DTSTART;VALUE=DATE:20261224\r\n" in ics_text
    assert "BEGIN:VALARM\r\n" in ics_text
    assert "TRIGGER:-PT12H\r\n" in ics_text
    assert "UID:" in ics_text
    assert "DTSTAMP:20260901T120000Z\r\n" in ics_text
    assert "\\;" in ics_text and "\\," in ics_text

    # Jede physische Zeile darf maximal 75 UTF-8-Oktette lang sein (RFC 5545 §3.1)
    for raw_line in ics_text.split("\r\n"):
        assert len(raw_line.encode("utf-8")) <= 75

    # Kurzzeit-Event -> echte Uhrzeit-Events ohne VALUE=DATE
    timed_plan = build_schedule_plan(
        "Sonntagsbraten",
        phases=[extract_recipe_phases(parse_recipe_text("---\ntitle: B\n---\n~Braten{90%min}\n"))[0]],
        mode="backward",
        anchor=datetime(2026, 12, 20, 13, 0),
        shopping_lead_days=0,
        now=datetime(2026, 12, 20, 8, 0),
    )
    timed_ics = render_plan_ics(timed_plan, dtstamp=datetime(2026, 12, 20, 8, 0))
    assert "DTSTART:20261220T113000\r\n" in timed_ics
    assert "DTEND:20261220T114500\r\n" in timed_ics
    assert "TRIGGER:-PT15M\r\n" in timed_ics


def test_batches_toml_isolated_from_pantry_and_transfer(tmp_path: Path) -> None:
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)
    pantry_file = work_recipes / "pantry.toml"
    pantry_bytes_before = pantry_file.read_bytes()

    recipe = parse_recipe_text(SCHLEHENLIKOER_COOK)
    plan = build_schedule_plan(
        recipe,
        mode="backward",
        anchor=date(2026, 12, 24),
        shopping_lead_days=3,
        now=datetime(2026, 8, 1, 10, 0),
        recipe_ref="Schlehenlikoer.cook",
    )
    batch = create_batch_from_plan(plan, notes="2 Bügelgläser")
    batches_file = work_recipes / BATCHES_FILENAME
    upsert_batch(batches_file, batch)

    # pantry.toml darf durch batches.toml-Operationen NICHT verändert werden!
    assert pantry_file.read_bytes() == pantry_bytes_before

    reloaded = load_batches(batches_file)
    assert len(reloaded) == 1
    assert reloaded[0].title == "Schlehenlikör"
    assert reloaded[0].started == date(2026, 10, 1)
    assert reloaded[0].target_date == date(2026, 12, 24)
    assert len(reloaded[0].milestones) == 4

    # Explizite Übergabe in pantry.toml
    item = transfer_batch_to_pantry(
        reloaded[0],
        pantry_file,
        location="pantry",
        quantity_text="1.5",
        unit="l",
        batches_path=batches_file,
    )
    assert item.name == "Schlehenlikör"
    pantry_after = load_pantry(pantry_file)
    assert any(it.name == "Schlehenlikör" and it.unit == "l" for it in pantry_after.all_items())
    assert load_batches(batches_file)[0].status == "transferred"


def test_kitchen_calendar_view_decoupling_and_end_to_end_workflow(tmp_path: Path) -> None:
    # Leitplanke 2: KitchenCalendarView darf keine anderen Views direkt importieren
    cal_file = REPO_ROOT / "desktop" / "ui" / "kitchen_calendar_view.py"
    tree = ast.parse(cal_file.read_text(encoding="utf-8"), filename=str(cal_file))
    forbidden = {"ui.menu_planner_view", "ui.shopping_view", "ui.pantry_view", "ui.cook_editor"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert node.module not in forbidden

    _ensure_qapp()
    work_recipes = tmp_path / "Rezepte"
    shutil.copytree(FIXTURES, work_recipes)
    likoer_path = work_recipes / "Schlehenlikoer.cook"
    likoer_path.write_text(SCHLEHENLIKOER_COOK, encoding="utf-8")

    # 1. Direkt-Workflow im ScheduleBatchDialog: Rückwärts 24.12. -> batches.toml + .ics + Typst-Etikett
    recipe = parse_recipe_text(SCHLEHENLIKOER_COOK, path=likoer_path)
    dlg = ScheduleBatchDialog(
        recipe=recipe,
        recipes_dir=work_recipes,
        now=datetime(2026, 8, 1, 10, 0),
    )
    dlg.radio_backward.setChecked(True)
    dlg.anchor_edit.setDateTime(QDateTime(QDate(2026, 12, 24), QTime(0, 0)))
    dlg.notes_edit.setText("Weihnachts-Charge")

    plan = dlg.current_plan()
    assert plan.start_at is not None and plan.start_at.date() == date(2026, 10, 1)
    assert dlg.milestones_table.rowCount() == 4

    saved_batch = dlg.save_to_batches()
    assert saved_batch is not None
    ics_out = dlg.export_ics(tmp_path / "schlehenlikoer.ics")
    assert ics_out.is_file() and "DTSTART;VALUE=DATE:20261001" in ics_out.read_text(encoding="utf-8")

    label_entry = dlg.build_label_entry()
    assert "Angesetzt am 01.10.2026" in label_entry["meta"]
    assert "Fertig ab 24.12.2026" in label_entry["meta"]
    dlg.close()

    # Gläser-Etikett über PrintDialog mit realem Typst zu PDF rendern
    print_dlg = PrintDialog(
        recipes_dir=work_recipes,
        initial_mode="etiketten",
        initial_labels=[label_entry],
    )
    pdf_out = tmp_path / "ansatz_etikett.pdf"
    res = print_dlg.export_pdf(pdf_out)
    assert res.output_pdf.is_file()
    assert res.output_pdf.read_bytes().startswith(b"%PDF-")
    print_dlg.close()

    # 2. Küchen-Radar im MainWindow vereint .menu + pantry.toml (expire) + batches.toml
    events = collect_kitchen_events(work_recipes)
    sources = {ev.source for ev in events}
    assert {"menu", "pantry", "batch"}.issubset(sources)

    win = MainWindow(settings=AppSettings(recipes_dir=str(work_recipes)), themes=load_all_themes())
    try:
        win.switch_view_mode("calendar")
        assert len(win.calendar_view.current_batches) == 1
        assert len(win.calendar_view.current_events) == len(events)

        win.calendar_view.select_date(date(2026, 12, 24))
        assert win.calendar_view.day_events_list.count() >= 1

        # 1-Klick-Übernahme in pantry.toml aktualisiert PantryView per MainWindow-Signal/Event-Bus
        ok = win.calendar_view.transfer_batch_to_pantry_now(
            saved_batch.id, quantity_text="1.5", unit="l"
        )
        assert ok is True
        pantry_names = [it.name for it in load_pantry(work_recipes / "pantry.toml").all_items()]
        assert "Schlehenlikör" in pantry_names
    finally:
        win.editor.mark_saved()
        win._header_dirty = False
        win.close()
