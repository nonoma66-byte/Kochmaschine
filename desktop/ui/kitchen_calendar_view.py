"""Küchen-Kalender („Küchen-Radar“) & Vorwärts-/Rückwärts-Terminplaner (`ScheduleBatchDialog`).

Entkoppelt gemäß PLAN-Leitplanke 2: Keine Direktimporte anderer Ansichten (`menu_planner_view`,
`shopping_view`, `pantry_view`, `cook_editor`). Kommunikation läuft über Signale & Event-Bus.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, Qt, QTime, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QTextCharFormat
from PySide6.QtWidgets import (
    QButtonGroup,
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    BATCHES_FILENAME,
    Batch,
    CalendarEvent,
    Recipe,
    SchedulePhase,
    SchedulePlan,
    build_schedule_plan,
    collect_kitchen_events,
    create_batch_from_plan,
    export_plan_ics,
    extract_recipe_phases,
    is_long_term_schedule,
    load_batches,
    parse_recipe_file,
    remove_batch,
    render_batch_ics,
    transfer_batch_to_pantry,
    upsert_batch,
)
from core.themes import BUILTIN_THEMES, Theme

PHASE_UNIT_CHOICES: tuple[tuple[str, str], ...] = (
    ("min", "Minuten"),
    ("h", "Stunden"),
    ("d", "Tage"),
    ("w", "Wochen"),
    ("mo", "Monate"),
    ("y", "Jahre"),
)

_KIND_ICONS: dict[str, str] = {
    "shopping": "🛒",
    "start": "▶",
    "step": "⏱",
    "finish": "✓",
    "meal": "🍽",
    "expire": "🥫",
}

_STATUS_LABELS: dict[str, str] = {
    "active": "Aktiv",
    "ready": "Fertig",
    "transferred": "Im Vorrat",
    "archived": "Archiviert",
}


def build_batch_label_entry(
    *,
    title: str,
    started: date | None,
    target_date: date | None,
    notes: str = "",
) -> dict[str, str]:
    """Erzeugt einen Etiketten-Datensatz (*„Angesetzt am … / Fertig ab …“*) für `etiketten_a4.typ`."""
    meta_parts: list[str] = []
    if started is not None:
        meta_parts.append(f"Angesetzt am {started.strftime('%d.%m.%Y')}")
    if target_date is not None:
        meta_parts.append(f"Fertig ab {target_date.strftime('%d.%m.%Y')}")
    return {
        "title": title.strip() or "Ansatz",
        "botanical": "",
        "family": "",
        "subtitle": notes.strip() or "Hausgemachter Ansatz",
        "meta": " · ".join(meta_parts),
    }


def _to_qdatetime(dt: datetime) -> QDateTime:
    return QDateTime(
        QDate(dt.year, dt.month, dt.day),
        QTime(dt.hour, dt.minute, 0),
    )


def _from_qdatetime(qdt: QDateTime) -> datetime:
    d = qdt.date()
    t = qdt.time()
    return datetime(d.year(), d.month(), d.day(), t.hour(), t.minute(), 0)


# ----------------------------------------------------------------------
# Dialog: Vorwärts-/Rückwärts-Terminplaner & „Ansatz starten“
# ----------------------------------------------------------------------
class ScheduleBatchDialog(QDialog):
    """Direkt-Workflow: Etappen anpassen → `.ics`-Export + `batches.toml` + Gläser-Etikett."""

    batchSaved = Signal(Path)
    printLabelRequested = Signal(dict)

    def __init__(
        self,
        *,
        recipe: Recipe | None = None,
        recipes_dir: Path | None = None,
        theme: Theme | None = None,
        now: datetime | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Terminplaner & Ansatz starten")
        self.resize(860, 660)
        self._recipes_dir: Path | None = recipes_dir.resolve() if recipes_dir else None
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._now_override: datetime | None = now
        self._recipe: Recipe | None = recipe
        self._recipe_ref: str = ""
        self._suppress_recalc: bool = False
        self._last_plan: SchedulePlan | None = None
        self.saved_batch: Batch | None = None

        self._build_ui()
        self._apply_theme(self._theme)
        self._populate_recipe_combo()
        if recipe is not None:
            self.load_recipe(recipe)
        elif self.recipe_combo.count() > 0:
            self._on_recipe_combo_changed()
        else:
            self._set_phases([SchedulePhase("Zubereitung", 60.0, "min", source="manual")])
            self.recalculate()

    def _now(self) -> datetime:
        return self._now_override or datetime.now()

    def _apply_theme(self, theme: Theme) -> None:
        self.setStyleSheet(
            f"""
            QDialog, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
                color: {theme.heading_fg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }}
            QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit, QDateTimeEdit, QTableWidget {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            QFrame#pastWarningFrame {{
                background-color: {theme.code_bg};
                border: 1px solid {theme.delete_fg};
                border-radius: 4px;
            }}
            """
        )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        # 1. Rezept & Planungsmodus
        top_box = QGroupBox("1. Projekt & Zeitrichtung")
        form = QFormLayout(top_box)
        form.setSpacing(6)

        rec_row = QHBoxLayout()
        self.recipe_combo = QComboBox()
        self.recipe_combo.currentIndexChanged.connect(self._on_recipe_combo_changed)
        rec_row.addWidget(self.recipe_combo, stretch=1)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Bezeichnung des Ansatzes / Projekts")
        self.title_edit.textChanged.connect(self.recalculate)
        rec_row.addWidget(self.title_edit, stretch=1)
        form.addRow("Rezept / Titel:", rec_row)

        mode_row = QHBoxLayout()
        self.radio_forward = QRadioButton("Vorwärts („Ich starte am …“)")
        self.radio_backward = QRadioButton("Rückwärts („Fertig am …“)")
        self.radio_forward.setChecked(True)
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.radio_forward)
        self._mode_group.addButton(self.radio_backward)
        self.radio_forward.toggled.connect(self._on_mode_or_anchor_changed)
        self.radio_backward.toggled.connect(self._on_mode_or_anchor_changed)
        mode_row.addWidget(self.radio_forward)
        mode_row.addWidget(self.radio_backward)
        mode_row.addStretch()
        form.addRow("Planungsmodus:", mode_row)

        anchor_row = QHBoxLayout()
        self.anchor_lbl = QLabel("Startdatum:")
        self.anchor_edit = QDateTimeEdit(_to_qdatetime(self._now()))
        self.anchor_edit.setCalendarPopup(True)
        self.anchor_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.anchor_edit.dateTimeChanged.connect(self.recalculate)
        anchor_row.addWidget(self.anchor_lbl)
        anchor_row.addWidget(self.anchor_edit)

        self.chk_all_day = QCheckBox("Ganztägig (Mehrtages-/Langzeitprojekt)")
        self.chk_all_day.toggled.connect(self._on_all_day_toggled)
        anchor_row.addWidget(self.chk_all_day)

        anchor_row.addSpacing(12)
        anchor_row.addWidget(QLabel("Einkaufs-Vorlauf:"))
        self.lead_days_spin = QSpinBox()
        self.lead_days_spin.setRange(0, 30)
        self.lead_days_spin.setValue(3)
        self.lead_days_spin.setSuffix(" Tage")
        self.lead_days_spin.setSpecialValueText("Aus")
        self.lead_days_spin.valueChanged.connect(self.recalculate)
        anchor_row.addWidget(self.lead_days_spin)
        anchor_row.addStretch()
        form.addRow("Zeitanker:", anchor_row)

        root.addWidget(top_box)

        # 2. Vergangenheits-Warnung (nur sichtbar, wenn Rückwärts-Start < heute)
        self.warning_frame = QFrame()
        self.warning_frame.setObjectName("pastWarningFrame")
        warn_lay = QHBoxLayout(self.warning_frame)
        warn_lay.setContentsMargins(8, 5, 8, 5)
        self.warning_lbl = QLabel("")
        self.warning_lbl.setWordWrap(True)
        self.warning_lbl.setStyleSheet(f"color: {self._theme.delete_fg}; font-weight: bold;")
        self.btn_start_today = QPushButton("Start auf heute setzen")
        self.btn_start_today.clicked.connect(self._switch_to_start_today)
        warn_lay.addWidget(self.warning_lbl, stretch=1)
        warn_lay.addWidget(self.btn_start_today)
        self.warning_frame.hide()
        root.addWidget(self.warning_frame)

        # 3. Etappen (links) & Berechnete Meilensteine (rechts)
        mid_splitter = QSplitter(Qt.Orientation.Horizontal)

        phases_box = QGroupBox("2. Zeit-Etappen (frei anpassbar)")
        phases_lay = QVBoxLayout(phases_box)
        p_btns = QHBoxLayout()
        btn_add_p = QPushButton("+ Etappe")
        btn_add_p.clicked.connect(lambda: self._append_phase_row(SchedulePhase("Neue Etappe", 1.0, "d")))
        btn_del_p = QPushButton("Entfernen")
        btn_del_p.clicked.connect(self._remove_selected_phase)
        btn_up_p = QPushButton("↑")
        btn_up_p.setFixedWidth(30)
        btn_up_p.clicked.connect(lambda: self._move_selected_phase(-1))
        btn_dn_p = QPushButton("↓")
        btn_dn_p.setFixedWidth(30)
        btn_dn_p.clicked.connect(lambda: self._move_selected_phase(+1))
        for b in (btn_add_p, btn_del_p, btn_up_p, btn_dn_p):
            p_btns.addWidget(b)
        p_btns.addStretch()
        phases_lay.addLayout(p_btns)

        self.phases_table = QTableWidget(0, 4)
        self.phases_table.setHorizontalHeaderLabels(["Etappe", "Dauer", "Einheit", "Hinweis"])
        self.phases_table.verticalHeader().setVisible(False)
        phdr = self.phases_table.horizontalHeader()
        phdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        phdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        phdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        phdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.phases_table.itemChanged.connect(lambda _it: self.recalculate())
        phases_lay.addWidget(self.phases_table, stretch=1)
        mid_splitter.addWidget(phases_box)

        ms_box = QGroupBox("3. Berechnete Meilensteine")
        ms_lay = QVBoxLayout(ms_box)
        self.summary_lbl = QLabel("")
        self.summary_lbl.setWordWrap(True)
        ms_lay.addWidget(self.summary_lbl)

        self.milestones_table = QTableWidget(0, 3)
        self.milestones_table.setHorizontalHeaderLabels(["Termin", "Typ", "Meilenstein"])
        self.milestones_table.verticalHeader().setVisible(False)
        self.milestones_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        mhdr = self.milestones_table.horizontalHeader()
        mhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        mhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        mhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        ms_lay.addWidget(self.milestones_table, stretch=1)

        notes_row = QHBoxLayout()
        notes_row.addWidget(QLabel("Notiz:"))
        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText("z. B. 2 Gläser à 500 ml, kühl & dunkel lagern")
        notes_row.addWidget(self.notes_edit, stretch=1)
        ms_lay.addLayout(notes_row)

        mid_splitter.addWidget(ms_box)
        mid_splitter.setSizes([430, 410])
        root.addWidget(mid_splitter, stretch=1)

        # 4. Direkt-Workflow-Aktionen (Spec 002 §3)
        actions = QHBoxLayout()
        self.btn_export_ics = QPushButton("📅 Als .ics exportieren…")
        self.btn_export_ics.clicked.connect(self._on_export_ics_clicked)
        self.btn_save_batch = QPushButton("🫙 In batches.toml speichern")
        self.btn_save_batch.setDefault(True)
        self.btn_save_batch.clicked.connect(self._on_save_batch_clicked)
        self.btn_print_label = QPushButton("🏷 Gläser-Etikett drucken…")
        self.btn_print_label.clicked.connect(self._on_print_label_clicked)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)

        actions.addWidget(self.btn_export_ics)
        actions.addWidget(self.btn_save_batch)
        actions.addWidget(self.btn_print_label)
        actions.addStretch()
        actions.addWidget(btn_close)
        root.addLayout(actions)

    # ------------------------------------------------------------------
    # Rezept- & Etappen-Verwaltung
    # ------------------------------------------------------------------
    def _populate_recipe_combo(self) -> None:
        self._suppress_recalc = True
        try:
            self.recipe_combo.clear()
            self.recipe_combo.addItem("(Freies Projekt / aktuelles Rezept)", None)
            if self._recipes_dir is not None and self._recipes_dir.is_dir():
                for cook in sorted(self._recipes_dir.rglob("*.cook")):
                    if any(part.startswith(".") for part in cook.relative_to(self._recipes_dir).parts):
                        continue
                    rel = cook.relative_to(self._recipes_dir).as_posix()
                    self.recipe_combo.addItem(rel, cook.resolve())
        finally:
            self._suppress_recalc = False

    def load_recipe(self, recipe: Recipe) -> None:
        self._recipe = recipe
        self._suppress_recalc = True
        try:
            self.title_edit.setText(recipe.title or "Rezept")
            if recipe.path is not None and self._recipes_dir is not None and recipe.path.is_relative_to(self._recipes_dir):
                self._recipe_ref = recipe.path.relative_to(self._recipes_dir).as_posix()
                idx = self.recipe_combo.findData(recipe.path.resolve())
                if idx >= 0:
                    self.recipe_combo.setCurrentIndex(idx)
            else:
                self._recipe_ref = recipe.path.name if recipe.path else ""

            phases = extract_recipe_phases(recipe)
            if not phases:
                phases = [SchedulePhase("Zubereitung", 60.0, "min", source="manual")]
            self._set_phases(phases)
            long_term = is_long_term_schedule(phases)
            self.chk_all_day.setChecked(long_term)
            self._update_anchor_display_format(long_term)
        finally:
            self._suppress_recalc = False
        self.recalculate()

    def _on_recipe_combo_changed(self) -> None:
        if self._suppress_recalc:
            return
        cook_path = self.recipe_combo.currentData()
        if not isinstance(cook_path, Path) or not cook_path.is_file():
            return
        try:
            recipe = parse_recipe_file(cook_path)
        except OSError:
            return
        self.load_recipe(recipe)

    def _set_phases(self, phases: list[SchedulePhase]) -> None:
        prev = self._suppress_recalc
        self._suppress_recalc = True
        try:
            self.phases_table.setRowCount(0)
            for p in phases:
                self._append_phase_row(p, recalc=False)
        finally:
            self._suppress_recalc = prev

    def _append_phase_row(self, phase: SchedulePhase, *, recalc: bool = True) -> None:
        prev = self._suppress_recalc
        self._suppress_recalc = True
        try:
            r = self.phases_table.rowCount()
            self.phases_table.insertRow(r)
            self.phases_table.setItem(r, 0, QTableWidgetItem(phase.title))

            spin = QDoubleSpinBox()
            spin.setRange(0.5, 9999.0)
            spin.setDecimals(1)
            spin.setValue(max(0.5, float(phase.amount)))
            spin.valueChanged.connect(lambda _v: self.recalculate())
            self.phases_table.setCellWidget(r, 1, spin)

            unit_combo = QComboBox()
            for code, label in PHASE_UNIT_CHOICES:
                unit_combo.addItem(label, code)
            idx = unit_combo.findData(phase.unit)
            unit_combo.setCurrentIndex(max(idx, 0))
            unit_combo.currentIndexChanged.connect(lambda _i: self.recalculate())
            self.phases_table.setCellWidget(r, 2, unit_combo)

            self.phases_table.setItem(r, 3, QTableWidgetItem(phase.notes))
        finally:
            self._suppress_recalc = prev
        if recalc:
            self.recalculate()

    def _remove_selected_phase(self) -> None:
        row = self.phases_table.currentRow()
        if row < 0 and self.phases_table.rowCount() > 0:
            row = self.phases_table.rowCount() - 1
        if row >= 0:
            self.phases_table.removeRow(row)
            self.recalculate()

    def _move_selected_phase(self, delta: int) -> None:
        row = self.phases_table.currentRow()
        target = row + delta
        if row < 0 or not (0 <= target < self.phases_table.rowCount()):
            return
        phases = self.collect_phases()
        phases[row], phases[target] = phases[target], phases[row]
        self._set_phases(phases)
        self.phases_table.selectRow(target)
        self.recalculate()

    def collect_phases(self) -> list[SchedulePhase]:
        out: list[SchedulePhase] = []
        for r in range(self.phases_table.rowCount()):
            it_title = self.phases_table.item(r, 0)
            title = it_title.text().strip() if it_title else f"Etappe {r + 1}"
            spin = self.phases_table.cellWidget(r, 1)
            amount = float(spin.value()) if isinstance(spin, QDoubleSpinBox) else 1.0
            combo = self.phases_table.cellWidget(r, 2)
            unit = str(combo.currentData() or "min") if isinstance(combo, QComboBox) else "min"
            it_notes = self.phases_table.item(r, 3)
            notes = it_notes.text().strip() if it_notes else ""
            out.append(SchedulePhase(title=title or f"Etappe {r + 1}", amount=amount, unit=unit, notes=notes))
        return out

    # ------------------------------------------------------------------
    # Live-Neuberechnung & Aktionen
    # ------------------------------------------------------------------
    def _update_anchor_display_format(self, all_day: bool) -> None:
        self.anchor_edit.setDisplayFormat("dd.MM.yyyy" if all_day else "dd.MM.yyyy HH:mm")

    def _on_all_day_toggled(self, checked: bool) -> None:
        self._update_anchor_display_format(checked)
        self.recalculate()

    def _on_mode_or_anchor_changed(self) -> None:
        is_back = self.radio_backward.isChecked()
        self.anchor_lbl.setText("Zieldatum (Fertig am):" if is_back else "Startdatum:")
        self.recalculate()

    def _switch_to_start_today(self) -> None:
        self._suppress_recalc = True
        try:
            self.radio_forward.setChecked(True)
            self.anchor_lbl.setText("Startdatum:")
            self.anchor_edit.setDateTime(_to_qdatetime(self._now()))
        finally:
            self._suppress_recalc = False
        self.recalculate()

    def current_plan(self) -> SchedulePlan:
        mode = "backward" if self.radio_backward.isChecked() else "forward"
        anchor_dt = _from_qdatetime(self.anchor_edit.dateTime())
        all_day = self.chk_all_day.isChecked()
        phases = self.collect_phases()
        return build_schedule_plan(
            self.title_edit.text().strip() or "Ansatz",
            phases=phases,
            mode=mode,
            anchor=anchor_dt.date() if all_day else anchor_dt,
            shopping_lead_days=self.lead_days_spin.value(),
            all_day=all_day,
            now=self._now(),
            recipe_ref=self._recipe_ref,
        )

    def recalculate(self) -> None:
        if self._suppress_recalc:
            return
        plan = self.current_plan()
        self._last_plan = plan

        if plan.starts_in_past:
            self.warning_lbl.setText(plan.past_warning)
            self.warning_frame.show()
        else:
            self.warning_frame.hide()

        fmt = "%d.%m.%Y" if plan.all_day else "%d.%m.%Y %H:%M"
        start_txt = plan.start_at.strftime(fmt) if plan.start_at else "—"
        finish_txt = plan.finish_at.strftime(fmt) if plan.finish_at else "—"
        self.summary_lbl.setText(f"<b>Start:</b> {start_txt} &nbsp;→&nbsp; <b>Fertig:</b> {finish_txt}")

        self.milestones_table.setRowCount(0)
        for ms in plan.milestones:
            r = self.milestones_table.rowCount()
            self.milestones_table.insertRow(r)
            ts = ms.at.strftime("%d.%m.%Y") if ms.all_day else ms.at.strftime("%d.%m.%Y %H:%M")
            icon = _KIND_ICONS.get(ms.kind, "•")
            self.milestones_table.setItem(r, 0, QTableWidgetItem(ts))
            self.milestones_table.setItem(r, 1, QTableWidgetItem(icon))
            self.milestones_table.setItem(r, 2, QTableWidgetItem(ms.title))

    def export_ics(self, output_path: Path) -> Path:
        plan = self.current_plan()
        return export_plan_ics(plan, output_path)

    def save_to_batches(self) -> Batch | None:
        if self._recipes_dir is None:
            return None
        batches_path = self._recipes_dir / BATCHES_FILENAME
        existing = load_batches(batches_path)
        plan = self.current_plan()
        batch = create_batch_from_plan(
            plan,
            notes=self.notes_edit.text().strip(),
            existing_ids=[b.id for b in existing],
        )
        upsert_batch(batches_path, batch)
        self.saved_batch = batch
        self.batchSaved.emit(batches_path)
        return batch

    def build_label_entry(self) -> dict[str, str]:
        plan = self.current_plan()
        return build_batch_label_entry(
            title=plan.recipe_title,
            started=plan.start_at.date() if plan.start_at else None,
            target_date=plan.finish_at.date() if plan.finish_at else None,
            notes=self.notes_edit.text().strip(),
        )

    def _on_export_ics_clicked(self) -> None:
        plan = self.current_plan()
        safe_stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in plan.recipe_title).strip("_") or "terminplan"
        start_dir = str(self._recipes_dir) if self._recipes_dir else str(Path.home())
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            "Kalenderdatei (.ics) exportieren",
            str(Path(start_dir) / f"{safe_stem}.ics"),
            "iCalendar (*.ics)",
        )
        if not chosen:
            return
        try:
            saved = self.export_ics(Path(chosen))
        except OSError as exc:
            QMessageBox.warning(self, "ICS-Export fehlgeschlagen", str(exc))
            return
        QMessageBox.information(
            self,
            "ICS-Export erfolgreich",
            f"Kalenderdatei mit {len(plan.milestones)} Meilensteinen gespeichert:\n{saved}",
        )

    def _on_save_batch_clicked(self) -> None:
        if self._recipes_dir is None:
            QMessageBox.information(
                self,
                "Rezepte-Ordner fehlt",
                "Bitte wähle zuerst einen Rezepte-Ordner, damit batches.toml dort gespeichert werden kann.",
            )
            return
        batch = self.save_to_batches()
        if batch is not None:
            QMessageBox.information(
                self,
                "Ansatz gespeichert",
                f"Ansatz „{batch.title}“ wurde in {BATCHES_FILENAME} eingetragen.",
            )

    def _on_print_label_clicked(self) -> None:
        self.printLabelRequested.emit(self.build_label_entry())


# ----------------------------------------------------------------------
# Hauptansicht: Küchen-Radar (`QCalendarWidget` + Aktive Ansätze)
# ----------------------------------------------------------------------
class KitchenCalendarView(QWidget):
    """Schlankes Küchen-Radar aus `.menu`, `pantry.toml` (`expire`) und `batches.toml`."""

    batchesChanged = Signal(Path)
    pantryChanged = Signal(Path)
    openRecipeRequested = Signal(Path)
    openMenuRequested = Signal(Path)
    printBatchLabelRequested = Signal(dict)

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self._recipes_dir: Path | None = None
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._events: list[CalendarEvent] = []
        self._events_by_date: dict[date, list[CalendarEvent]] = {}
        self._batches: list[Batch] = []

        self._build_ui()
        self.apply_theme(self._theme)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # Obere Werkzeugleiste
        bar = QHBoxLayout()
        self.btn_new_batch = QPushButton("+ Ansatz / Termin planen…")
        self.btn_new_batch.clicked.connect(lambda: self.open_schedule_dialog())
        bar.addWidget(self.btn_new_batch)

        self.btn_refresh = QPushButton("↻ Aktualisieren")
        self.btn_refresh.clicked.connect(self.refresh)
        bar.addWidget(self.btn_refresh)

        bar.addSpacing(12)
        self.chk_show_menu = QCheckBox("🍽 Wochenplan (.menu)")
        self.chk_show_menu.setChecked(True)
        self.chk_show_menu.toggled.connect(self.refresh)
        bar.addWidget(self.chk_show_menu)

        self.chk_show_pantry = QCheckBox("🥫 Ablaufdaten (pantry.toml)")
        self.chk_show_pantry.setChecked(True)
        self.chk_show_pantry.toggled.connect(self.refresh)
        bar.addWidget(self.chk_show_pantry)

        self.chk_show_batches = QCheckBox("🫙 Aktive Ansätze (batches.toml)")
        self.chk_show_batches.setChecked(True)
        self.chk_show_batches.toggled.connect(self.refresh)
        bar.addWidget(self.chk_show_batches)

        bar.addStretch()
        self.status_lbl = QLabel("")
        bar.addWidget(self.status_lbl)
        root.addLayout(bar)

        # Hauptbereich: Links Kalender + Tagesdetails, Rechts Aktive Ansätze
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_box = QWidget()
        left_lay = QVBoxLayout(left_box)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(6)

        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.selectionChanged.connect(self._populate_selected_day)
        left_lay.addWidget(self.calendar, stretch=3)

        day_group = QGroupBox("Termine am ausgewählten Tag")
        day_lay = QVBoxLayout(day_group)
        self.day_title_lbl = QLabel("")
        day_lay.addWidget(self.day_title_lbl)
        self.day_events_list = QListWidget()
        self.day_events_list.itemDoubleClicked.connect(self._on_day_event_double_clicked)
        day_lay.addWidget(self.day_events_list, stretch=1)
        left_lay.addWidget(day_group, stretch=2)

        splitter.addWidget(left_box)

        # Rechte Seite: Aktive Ansätze (`batches.toml`)
        right_group = QGroupBox("Aktive Ansätze (batches.toml)")
        right_lay = QVBoxLayout(right_group)
        right_lay.setSpacing(6)

        self.batches_table = QTableWidget(0, 4)
        self.batches_table.setHorizontalHeaderLabels(["Ansatz", "Start", "Fertig", "Status"])
        self.batches_table.verticalHeader().setVisible(False)
        self.batches_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.batches_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.batches_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        bhdr = self.batches_table.horizontalHeader()
        bhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        bhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        bhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        bhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.batches_table.itemSelectionChanged.connect(self._populate_selected_batch_milestones)
        right_lay.addWidget(self.batches_table, stretch=2)

        right_lay.addWidget(QLabel("Meilensteine des ausgewählten Ansatzes:"))
        self.batch_milestones_list = QListWidget()
        self.batch_milestones_list.itemChanged.connect(self._on_batch_milestone_toggled)
        right_lay.addWidget(self.batch_milestones_list, stretch=2)

        batch_actions = QHBoxLayout()
        self.btn_batch_ics = QPushButton("📅 .ics")
        self.btn_batch_ics.setToolTip("Meilensteine des Ansatzes als .ics exportieren")
        self.btn_batch_ics.clicked.connect(self._export_selected_batch_ics)

        self.btn_batch_label = QPushButton("🏷 Etikett")
        self.btn_batch_label.setToolTip("Gläser-Etikett mit Angesetzt-/Fertig-Datum drucken")
        self.btn_batch_label.clicked.connect(self._print_selected_batch_label)

        self.btn_transfer_pantry = QPushButton("🥫 In pantry.toml übernehmen")
        self.btn_transfer_pantry.setToolTip("Fertigen Ansatz als Vorrat in pantry.toml eintragen")
        self.btn_transfer_pantry.clicked.connect(self._transfer_selected_batch_to_pantry)

        self.btn_delete_batch = QPushButton("🗑")
        self.btn_delete_batch.setToolTip("Ansatz aus batches.toml entfernen")
        self.btn_delete_batch.setFixedWidth(34)
        self.btn_delete_batch.clicked.connect(self._delete_selected_batch)

        for b in (self.btn_batch_ics, self.btn_batch_label, self.btn_transfer_pantry, self.btn_delete_batch):
            batch_actions.addWidget(b)
        right_lay.addLayout(batch_actions)

        splitter.addWidget(right_group)
        splitter.setSizes([520, 440])
        root.addWidget(splitter, stretch=1)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
                color: {theme.heading_fg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }}
            QTableWidget, QListWidget {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 9px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )
        self._highlight_calendar_dates()

    # ------------------------------------------------------------------
    # Daten laden & Kalender aktualisieren
    # ------------------------------------------------------------------
    def set_recipes_dir(self, folder: Path | None) -> None:
        self._recipes_dir = folder.resolve() if folder and folder.is_dir() else None
        self.refresh()

    @property
    def current_events(self) -> list[CalendarEvent]:
        return list(self._events)

    @property
    def current_batches(self) -> list[Batch]:
        return list(self._batches)

    def refresh(self) -> None:
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            self._events = []
            self._events_by_date = {}
            self._batches = []
            self.batches_table.setRowCount(0)
            self.batch_milestones_list.clear()
            self.day_events_list.clear()
            self.status_lbl.setText("Kein Rezepte-Ordner geladen.")
            return

        self._events = collect_kitchen_events(
            self._recipes_dir,
            include_menu=self.chk_show_menu.isChecked(),
            include_pantry=self.chk_show_pantry.isChecked(),
            include_batches=self.chk_show_batches.isChecked(),
        )
        by_date: dict[date, list[CalendarEvent]] = {}
        for ev in self._events:
            by_date.setdefault(ev.event_date, []).append(ev)
        self._events_by_date = by_date

        self._batches = load_batches(self._recipes_dir / BATCHES_FILENAME)
        self._highlight_calendar_dates()
        self._populate_selected_day()
        self._populate_batches_table()
        self.status_lbl.setText(
            f"{len(self._events)} Termine · {len(self._batches)} Ansätze"
        )

    def _highlight_calendar_dates(self) -> None:
        # Vorherige Formatierungen zurücksetzen
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())

        for ev_date, evs in self._events_by_date.items():
            sources = {e.source for e in evs}
            fmt = QTextCharFormat()
            fmt.setFontWeight(QFont.Weight.Bold)
            if "pantry" in sources and "batch" not in sources and "menu" not in sources:
                fmt.setBackground(QBrush(QColor("#F9E2DF")))
                fmt.setForeground(QBrush(QColor("#8B2620")))
            elif "batch" in sources:
                fmt.setBackground(QBrush(QColor("#E3EEDB")))
                fmt.setForeground(QBrush(QColor("#234E2B")))
            else:
                fmt.setBackground(QBrush(QColor("#E2ECF7")))
                fmt.setForeground(QBrush(QColor("#1E436E")))
            self.calendar.setDateTextFormat(QDate(ev_date.year, ev_date.month, ev_date.day), fmt)

    def select_date(self, target_date: date) -> None:
        self.calendar.setSelectedDate(QDate(target_date.year, target_date.month, target_date.day))
        self._populate_selected_day()

    def _populate_selected_day(self) -> None:
        qd = self.calendar.selectedDate()
        sel_date = date(qd.year(), qd.month(), qd.day())
        evs = self._events_by_date.get(sel_date, [])
        self.day_title_lbl.setText(
            f"<b>{sel_date.strftime('%d.%m.%Y')}</b> — {len(evs)} Eintrag/Einträge"
        )
        self.day_events_list.clear()
        for ev in evs:
            icon = _KIND_ICONS.get(ev.kind, "•")
            time_prefix = (
                f"{ev.at.strftime('%H:%M')} · "
                if (ev.at is not None and not ev.all_day)
                else ""
            )
            done_mark = " [erledigt]" if ev.done else ""
            txt = f"{icon} {time_prefix}{ev.title}{done_mark}"
            if ev.subtitle:
                txt += f"  ({ev.subtitle})"
            item = QListWidgetItem(txt)
            item.setData(Qt.ItemDataRole.UserRole, ev)
            self.day_events_list.addItem(item)

    def _on_day_event_double_clicked(self, item: QListWidgetItem) -> None:
        ev = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(ev, CalendarEvent) or ev.ref_path is None:
            return
        if ev.ref_path.suffix.lower() == ".cook" and ev.ref_path.is_file():
            self.openRecipeRequested.emit(ev.ref_path)
        elif ev.ref_path.suffix.lower() == ".menu" and ev.ref_path.is_file():
            self.openMenuRequested.emit(ev.ref_path)

    # ------------------------------------------------------------------
    # Aktive Ansätze (batches.toml)
    # ------------------------------------------------------------------
    def _populate_batches_table(self) -> None:
        prev_id = self._selected_batch_id()
        self.batches_table.setRowCount(0)
        sel_row = -1
        for idx, batch in enumerate(self._batches):
            r = self.batches_table.rowCount()
            self.batches_table.insertRow(r)
            title_item = QTableWidgetItem(batch.title)
            title_item.setData(Qt.ItemDataRole.UserRole, batch.id)
            self.batches_table.setItem(r, 0, title_item)
            self.batches_table.setItem(
                r, 1, QTableWidgetItem(batch.started.strftime("%d.%m.%Y") if batch.started else "—")
            )
            self.batches_table.setItem(
                r, 2, QTableWidgetItem(batch.target_date.strftime("%d.%m.%Y") if batch.target_date else "—")
            )
            self.batches_table.setItem(
                r, 3, QTableWidgetItem(_STATUS_LABELS.get(batch.status, batch.status))
            )
            if batch.id == prev_id:
                sel_row = idx
        if sel_row >= 0:
            self.batches_table.selectRow(sel_row)
        elif self.batches_table.rowCount() > 0:
            self.batches_table.selectRow(0)
        else:
            self.batch_milestones_list.clear()

    def _selected_batch_id(self) -> str:
        row = self.batches_table.currentRow()
        if row < 0:
            return ""
        item = self.batches_table.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole) or "") if item else ""

    def _selected_batch(self) -> Batch | None:
        bid = self._selected_batch_id()
        if not bid:
            return None
        return next((b for b in self._batches if b.id == bid), None)

    def _populate_selected_batch_milestones(self) -> None:
        self.batch_milestones_list.blockSignals(True)
        try:
            self.batch_milestones_list.clear()
            batch = self._selected_batch()
            if batch is None:
                return
            for idx, ms in enumerate(batch.milestones):
                ts = ms.at.strftime("%d.%m.%Y") if ms.all_day else ms.at.strftime("%d.%m.%Y %H:%M")
                icon = _KIND_ICONS.get(ms.kind, "•")
                it = QListWidgetItem(f"{icon} {ts} — {ms.title}")
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if ms.done else Qt.CheckState.Unchecked)
                it.setData(Qt.ItemDataRole.UserRole, idx)
                self.batch_milestones_list.addItem(it)
        finally:
            self.batch_milestones_list.blockSignals(False)

    def _on_batch_milestone_toggled(self, item: QListWidgetItem) -> None:
        if self._recipes_dir is None:
            return
        batch = self._selected_batch()
        idx = item.data(Qt.ItemDataRole.UserRole)
        if batch is None or not isinstance(idx, int) or not (0 <= idx < len(batch.milestones)):
            return
        batch.milestones[idx].done = item.checkState() == Qt.CheckState.Checked
        if batch.milestones and all(m.done for m in batch.milestones) and batch.status == "active":
            batch.status = "ready"
        batches_path = self._recipes_dir / BATCHES_FILENAME
        upsert_batch(batches_path, batch)
        self.batchesChanged.emit(batches_path)
        self.refresh()

    def open_schedule_dialog(self, recipe: Recipe | None = None) -> ScheduleBatchDialog:
        dlg = ScheduleBatchDialog(
            recipe=recipe,
            recipes_dir=self._recipes_dir,
            theme=self._theme,
            parent=self,
        )
        dlg.batchSaved.connect(self._on_dialog_batch_saved)
        dlg.printLabelRequested.connect(self.printBatchLabelRequested.emit)
        dlg.exec()
        return dlg

    def _on_dialog_batch_saved(self, batches_path: Path) -> None:
        self.refresh()
        self.batchesChanged.emit(batches_path)

    def _export_selected_batch_ics(self) -> None:
        batch = self._selected_batch()
        if batch is None:
            return
        start_dir = str(self._recipes_dir) if self._recipes_dir else str(Path.home())
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            "Ansatz als .ics exportieren",
            str(Path(start_dir) / f"{batch.id}.ics"),
            "iCalendar (*.ics)",
        )
        if not chosen:
            return
        Path(chosen).write_bytes(render_batch_ics(batch).encode("utf-8"))
        QMessageBox.information(self, "ICS-Export", f"Kalenderdatei gespeichert:\n{chosen}")

    def _print_selected_batch_label(self) -> None:
        batch = self._selected_batch()
        if batch is None:
            return
        entry = build_batch_label_entry(
            title=batch.title,
            started=batch.started,
            target_date=batch.target_date,
            notes=batch.notes,
        )
        self.printBatchLabelRequested.emit(entry)

    def transfer_batch_to_pantry_now(
        self,
        batch_id: str,
        *,
        location: str = "pantry",
        quantity_text: str = "1",
        unit: str = "Ansatz",
    ) -> bool:
        """Programmatische & 1-Klick-Übernahme eines Ansatzes in `pantry.toml`."""
        if self._recipes_dir is None:
            return False
        batch = next((b for b in self._batches if b.id == batch_id), None)
        if batch is None:
            return False
        pantry_path = self._recipes_dir / "pantry.toml"
        batches_path = self._recipes_dir / BATCHES_FILENAME
        transfer_batch_to_pantry(
            batch,
            pantry_path,
            location=location,
            quantity_text=quantity_text,
            unit=unit,
            batches_path=batches_path,
        )
        self.refresh()
        self.batchesChanged.emit(batches_path)
        self.pantryChanged.emit(pantry_path)
        return True

    def _transfer_selected_batch_to_pantry(self) -> None:
        batch = self._selected_batch()
        if batch is None:
            return
        qty_raw, ok = QInputDialog.getText(
            self,
            "In Vorratskammer übernehmen",
            f"Menge für „{batch.title}“ (z. B. `2 Gläser`, `0.7 l` oder `1 Ansatz`):",
            text="1 Ansatz",
        )
        if not ok:
            return
        parts = qty_raw.strip().split(None, 1)
        qty_txt = parts[0] if parts else "1"
        unit = parts[1] if len(parts) > 1 else ""
        if self.transfer_batch_to_pantry_now(batch.id, quantity_text=qty_txt, unit=unit):
            QMessageBox.information(
                self,
                "In Vorrat übernommen",
                f"„{batch.title}“ wurde als Vorrat in pantry.toml eingetragen.",
            )

    def _delete_selected_batch(self) -> None:
        if self._recipes_dir is None:
            return
        batch = self._selected_batch()
        if batch is None:
            return
        batches_path = self._recipes_dir / BATCHES_FILENAME
        remove_batch(batches_path, batch.id)
        self.refresh()
        self.batchesChanged.emit(batches_path)
