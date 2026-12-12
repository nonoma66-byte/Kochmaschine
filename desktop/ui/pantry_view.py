"""Vorratskammer-Ansicht (`PantryView`) für `pantry.toml` (SPEC §3.3).

Funktionen:
- Tabellarische Bestandsübersicht nach Lagerort (`fridge`, `freezer`, `pantry`, `spices`, …)
- Hervorhebung abgelaufener / bald ablaufender Artikel (`expire`) & unterschrittener Mindestbestände (`low`)
- Hinzufügen, Bearbeiten und Entfernen von Vorräten mit direkter Persistenz in `pantry.toml`
- Tab „Was kann ich kochen?“: Rezept-Abgleich aller `.cook`-Dateien gegen die Vorratskammer
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    CooklangParseError,
    Pantry,
    PantryItem,
    PantryMatchResult,
    format_quantity,
    is_item_low,
    load_pantry,
    match_recipe_against_pantry,
    normalize_unit,
    parse_quantity,
    parse_recipe_file,
    save_pantry,
)
from core.themes import BUILTIN_THEMES, Theme

LOCATION_LABELS: dict[str, str] = {
    "fridge": "Kühlschrank",
    "freezer": "Gefrierfach",
    "pantry": "Vorratsschrank",
    "spices": "Gewürze",
}

_ROLE_ITEM_REF = Qt.ItemDataRole.UserRole  # (location, name)
_ROLE_RECIPE_PATH = Qt.ItemDataRole.UserRole + 1


def location_display_name(key: str) -> str:
    low = (key or "").strip().lower()
    if low in LOCATION_LABELS:
        return f"{LOCATION_LABELS[low]} ({key})"
    return key or "Vorrat"


def _parse_optional_iso_date(raw: str) -> date | None:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    return date.fromisoformat(cleaned)


class _PantryItemDialog(QDialog):
    """Dialog zum Anlegen oder Bearbeiten eines Vorrats-Eintrags für `pantry.toml`."""

    def __init__(
        self,
        existing_locations: list[str],
        *,
        item: PantryItem | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Vorrat bearbeiten" if item is not None else "Neuer Vorrats-Artikel")
        self.resize(420, 290)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self.name_edit = QLineEdit(item.name if item else "")
        self.name_edit.setPlaceholderText("z. B. Rote Linsen, Olivenöl, Kreuzkümmel")
        form.addRow("Artikel:", self.name_edit)

        self.loc_combo = QComboBox()
        self.loc_combo.setEditable(True)
        loc_choices = list(dict.fromkeys(["fridge", "freezer", "pantry", "spices", *existing_locations]))
        for loc in loc_choices:
            self.loc_combo.addItem(loc)
        if item is not None:
            self.loc_combo.setCurrentText(item.location)
        else:
            self.loc_combo.setCurrentText("pantry")
        form.addRow("Lagerort:", self.loc_combo)

        qty_row = QHBoxLayout()
        self.qty_edit = QLineEdit(
            format_quantity(item.quantity, decimal_comma=False) if (item and item.quantity is not None) else (item.quantity_text if item else "")
        )
        self.qty_edit.setPlaceholderText("Menge (z. B. 500)")
        self.unit_edit = QLineEdit(item.unit if item else "")
        self.unit_edit.setPlaceholderText("Einheit (g, ml, l, Stk.)")
        qty_row.addWidget(self.qty_edit, stretch=1)
        qty_row.addWidget(self.unit_edit, stretch=1)
        form.addRow("Bestand:", qty_row)

        low_row = QHBoxLayout()
        self.low_edit = QLineEdit(
            format_quantity(item.low, decimal_comma=False) if (item and item.low is not None) else ""
        )
        self.low_edit.setPlaceholderText("Mindestbestand (z. B. 100)")
        self.low_unit_edit = QLineEdit(item.low_unit if item else "")
        self.low_unit_edit.setPlaceholderText("Einheit (optional)")
        low_row.addWidget(self.low_edit, stretch=1)
        low_row.addWidget(self.low_unit_edit, stretch=1)
        form.addRow("Mindestbestand:", low_row)

        self.bought_edit = QLineEdit(item.bought.isoformat() if (item and item.bought) else "")
        self.bought_edit.setPlaceholderText("YYYY-MM-DD (optional)")
        form.addRow("Gekauft am:", self.bought_edit)

        self.expire_edit = QLineEdit(item.expire.isoformat() if (item and item.expire) else "")
        self.expire_edit.setPlaceholderText("YYYY-MM-DD (optional)")
        form.addRow("Haltbar bis:", self.expire_edit)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Vorrat", "Bitte gib einen Artikelnamen an.")
            return
        if not self.loc_combo.currentText().strip():
            QMessageBox.warning(self, "Vorrat", "Bitte gib einen Lagerort an.")
            return
        for lbl, edit in (("Kaufdatum", self.bought_edit), ("Ablaufdatum", self.expire_edit)):
            try:
                _parse_optional_iso_date(edit.text())
            except ValueError:
                QMessageBox.warning(self, "Vorrat", f"Ungültiges {lbl} (erwartet YYYY-MM-DD).")
                return
        self.accept()

    def build_item(self) -> PantryItem:
        raw_q = self.qty_edit.text().strip()
        q = parse_quantity(raw_q)
        unit = normalize_unit(self.unit_edit.text().strip())
        q_txt = format_quantity(q) if q is not None else raw_q

        raw_low = self.low_edit.text().strip()
        low_q = parse_quantity(raw_low)
        low_unit = normalize_unit(self.low_unit_edit.text().strip()) or (unit if low_q is not None else "")
        low_txt = format_quantity(low_q) if low_q is not None else raw_low

        return PantryItem(
            name=self.name_edit.text().strip(),
            location=self.loc_combo.currentText().strip(),
            quantity=q,
            quantity_text=q_txt,
            unit=unit,
            bought=_parse_optional_iso_date(self.bought_edit.text()),
            expire=_parse_optional_iso_date(self.expire_edit.text()),
            low=low_q,
            low_unit=low_unit,
            low_text=low_txt,
        )


class PantryView(QWidget):
    """Vorratskammer (`pantry.toml`) mit Bestands-Tabelle, Warnungen & „Was kann ich kochen?“."""

    pantrySaved = Signal(Path)
    openRecipeRequested = Signal(Path)

    def __init__(self, parent=None, *, theme: Theme | None = None, warn_days: int = 7) -> None:
        super().__init__(parent)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._recipes_dir: Path | None = None
        self._pantry: Pantry = Pantry()
        self._warn_days: int = max(1, int(warn_days))
        self._updating_filters: bool = False

        self._build_ui()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_inventory_tab(), "Bestand (pantry.toml)")
        self.tabs.addTab(self._build_cookable_tab(), "🍳 Was kann ich kochen?")
        root.addWidget(self.tabs, stretch=1)

        self.status_lbl = QLabel("Wähle einen Rezepte-Ordner, um pantry.toml zu verwalten.")
        self.status_lbl.setStyleSheet("font-size: 11px;")
        root.addWidget(self.status_lbl)

    def _build_inventory_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        # Aktions- & Filterleiste
        bar = QHBoxLayout()
        bar.setSpacing(6)

        self.btn_add = QPushButton("+ Artikel")
        self.btn_add.clicked.connect(self.prompt_add_item)
        bar.addWidget(self.btn_add)

        self.btn_edit = QPushButton("✎ Bearbeiten")
        self.btn_edit.clicked.connect(self.prompt_edit_selected)
        bar.addWidget(self.btn_edit)

        self.btn_delete = QPushButton("✕ Entfernen")
        self.btn_delete.clicked.connect(self.remove_selected_item)
        bar.addWidget(self.btn_delete)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Vorräte suchen…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._populate_inventory_table)
        bar.addWidget(self.search_edit, stretch=1)

        self.loc_filter_combo = QComboBox()
        self.loc_filter_combo.addItem("Alle Lagerorte", "")
        self.loc_filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        bar.addWidget(self.loc_filter_combo)

        self.chk_only_expiring = QCheckBox("Ablaufend")
        self.chk_only_expiring.toggled.connect(self._populate_inventory_table)
        bar.addWidget(self.chk_only_expiring)

        self.chk_only_low = QCheckBox("Niedrig")
        self.chk_only_low.toggled.connect(self._populate_inventory_table)
        bar.addWidget(self.chk_only_low)

        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setFixedWidth(28)
        self.btn_refresh.setToolTip("pantry.toml neu laden")
        self.btn_refresh.clicked.connect(self.refresh)
        bar.addWidget(self.btn_refresh)

        lay.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Artikel", "Lagerort", "Bestand", "Mindestbestand", "Haltbar bis", "Status"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemDoubleClicked.connect(lambda _it: self.prompt_edit_selected())

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)

        lay.addWidget(self.table, stretch=1)
        return tab

    def _build_cookable_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        bar.addWidget(QLabel("Mindest-Abdeckung (%):"))
        self.min_cov_spin = QSpinBox()
        self.min_cov_spin.setRange(0, 100)
        self.min_cov_spin.setSingleStep(10)
        self.min_cov_spin.setValue(0)
        self.min_cov_spin.setSuffix(" %")
        self.min_cov_spin.valueChanged.connect(self.refresh_cookable_recipes)
        bar.addWidget(self.min_cov_spin)

        self.btn_recalc_cookable = QPushButton("↻ Rezepte abgleichen")
        self.btn_recalc_cookable.clicked.connect(self.refresh_cookable_recipes)
        bar.addWidget(self.btn_recalc_cookable)
        bar.addStretch()
        lay.addLayout(bar)

        self.cookable_table = QTableWidget(0, 4)
        self.cookable_table.setHorizontalHeaderLabels(
            ["Rezept", "Abdeckung", "Vorhanden", "Fehlende Zutaten"]
        )
        self.cookable_table.verticalHeader().setVisible(False)
        self.cookable_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.cookable_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.cookable_table.itemDoubleClicked.connect(self._on_cookable_activated)

        chdr = self.cookable_table.horizontalHeader()
        chdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        chdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        chdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        chdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        lay.addWidget(self.cookable_table, stretch=1)
        return tab

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLineEdit, QComboBox, QSpinBox, QTableWidget {{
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
                padding: 4px 8px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )

    # ------------------------------------------------------------------
    # Laden, Filtern & CRUD
    # ------------------------------------------------------------------
    @property
    def pantry(self) -> Pantry:
        return self._pantry

    def set_recipes_dir(self, folder: Path | str | None) -> None:
        self._recipes_dir = Path(folder).resolve() if folder else None
        self.refresh()

    def refresh(self, *, today: date | None = None) -> None:
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            self._pantry = Pantry()
            self.table.setRowCount(0)
            self.cookable_table.setRowCount(0)
            self.status_lbl.setText("Kein Rezepte-Ordner gewählt.")
            return

        pantry_path = self._recipes_dir / "pantry.toml"
        self._pantry = load_pantry(pantry_path)

        self._updating_filters = True
        try:
            prev = str(self.loc_filter_combo.currentData() or "")
            self.loc_filter_combo.clear()
            self.loc_filter_combo.addItem("Alle Lagerorte", "")
            for loc in sorted(self._pantry.locations.keys(), key=str.lower):
                self.loc_filter_combo.addItem(location_display_name(loc), loc)
            idx = self.loc_filter_combo.findData(prev)
            self.loc_filter_combo.setCurrentIndex(max(idx, 0))
        finally:
            self._updating_filters = False

        self._populate_inventory_table(today=today)
        self.refresh_cookable_recipes()

    def _on_filter_changed(self) -> None:
        if not self._updating_filters:
            self._populate_inventory_table()

    def _populate_inventory_table(self, *, today: date | None = None) -> None:
        ref = today or date.today()
        cutoff = ref + timedelta(days=self._warn_days)
        needle = self.search_edit.text().strip().lower()
        loc_filter = str(self.loc_filter_combo.currentData() or "").strip().lower()
        only_exp = self.chk_only_expiring.isChecked()
        only_low = self.chk_only_low.isChecked()

        rows: list[tuple[PantryItem, bool, bool, bool]] = []
        total_exp = 0
        total_low = 0

        for item in self._pantry.all_items():
            expired = item.expire is not None and item.expire < ref
            expiring_soon = item.expire is not None and ref <= item.expire <= cutoff
            low = is_item_low(item)
            if expired or expiring_soon:
                total_exp += 1
            if low:
                total_low += 1

            if loc_filter and item.location.lower() != loc_filter:
                continue
            if needle and needle not in f"{item.name} {item.location}".lower():
                continue
            if only_exp and not (expired or expiring_soon):
                continue
            if only_low and not low:
                continue
            rows.append((item, expired, expiring_soon, low))

        rows.sort(key=lambda r: (r[0].location.lower(), r[0].name.lower()))
        self.table.setRowCount(len(rows))
        bold_font = QFont()
        bold_font.setBold(True)

        for r_idx, (item, expired, exp_soon, low) in enumerate(rows):
            qty_str = " ".join(p for p in (item.quantity_text, item.unit) if p).strip() or "—"
            low_str = " ".join(p for p in (item.low_text, item.low_unit) if p).strip() or "—"
            exp_str = item.expire.isoformat() if item.expire else "—"

            flags: list[str] = []
            if expired:
                flags.append("⛔ Abgelaufen")
            elif exp_soon:
                flags.append("⏰ Läuft bald ab")
            if low:
                flags.append("⚠ Niedrig")
            status_str = " · ".join(flags) if flags else "✓ OK"

            cells = [
                QTableWidgetItem(item.name),
                QTableWidgetItem(location_display_name(item.location)),
                QTableWidgetItem(qty_str),
                QTableWidgetItem(low_str),
                QTableWidgetItem(exp_str),
                QTableWidgetItem(status_str),
            ]
            cells[0].setData(_ROLE_ITEM_REF, (item.location, item.name))

            for c_idx, cell in enumerate(cells):
                if expired:
                    cell.setForeground(QColor(self._theme.delete_fg))
                    if c_idx in (0, 4, 5):
                        cell.setFont(bold_font)
                elif exp_soon or low:
                    cell.setForeground(QColor(self._theme.ribbon_accent))
                    if c_idx in (0, 5):
                        cell.setFont(bold_font)
                self.table.setItem(r_idx, c_idx, cell)

        total_all = len(self._pantry.all_items())
        self.status_lbl.setText(
            f"{total_all} Vorrats-Artikel · {total_exp} ablaufend/abgelaufen · {total_low} unter Mindestbestand"
        )

    def add_or_update_item(
        self,
        new_item: PantryItem,
        *,
        replace_ref: tuple[str, str] | None = None,
    ) -> Path | None:
        """Speichert einen neuen oder bearbeiteten Artikel direkt in `pantry.toml`."""
        if self._recipes_dir is None:
            return None
        if replace_ref is not None:
            old_loc, old_name = replace_ref
            old_list = self._pantry.locations.get(old_loc, [])
            self._pantry.locations[old_loc] = [
                it for it in old_list if it.name.lower() != old_name.lower()
            ]
            if not self._pantry.locations[old_loc]:
                self._pantry.locations.pop(old_loc, None)

        loc_list = self._pantry.locations.setdefault(new_item.location, [])
        loc_list = [it for it in loc_list if it.name.lower() != new_item.name.lower()]
        loc_list.append(new_item)
        self._pantry.locations[new_item.location] = loc_list

        target = save_pantry(self._pantry, self._recipes_dir / "pantry.toml")
        self.refresh()
        self.pantrySaved.emit(target)
        return target

    def remove_item(self, location: str, name: str) -> bool:
        """Entfernt einen Artikel aus `pantry.toml`."""
        if self._recipes_dir is None:
            return False
        loc_list = self._pantry.locations.get(location)
        if not loc_list:
            return False
        before = len(loc_list)
        remaining = [it for it in loc_list if it.name.lower() != name.lower()]
        if len(remaining) == before:
            return False
        if remaining:
            self._pantry.locations[location] = remaining
        else:
            self._pantry.locations.pop(location, None)
        target = save_pantry(self._pantry, self._recipes_dir / "pantry.toml")
        self.refresh()
        self.pantrySaved.emit(target)
        return True

    def _selected_item_ref(self) -> tuple[str, str] | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        cell = self.table.item(row, 0)
        if cell is None:
            return None
        ref = cell.data(_ROLE_ITEM_REF)
        return ref if isinstance(ref, tuple) and len(ref) == 2 else None

    def prompt_add_item(self) -> None:
        if self._recipes_dir is None:
            QMessageBox.information(self, "Vorratskammer", "Bitte zuerst einen Rezepte-Ordner auswählen.")
            return
        dlg = _PantryItemDialog(list(self._pantry.locations.keys()), parent=self)
        if dlg.exec():
            self.add_or_update_item(dlg.build_item())

    def prompt_edit_selected(self) -> None:
        ref = self._selected_item_ref()
        if ref is None:
            return
        loc, name = ref
        found = next(
            (it for it in self._pantry.locations.get(loc, []) if it.name.lower() == name.lower()),
            None,
        )
        if found is None:
            return
        dlg = _PantryItemDialog(list(self._pantry.locations.keys()), item=found, parent=self)
        if dlg.exec():
            self.add_or_update_item(dlg.build_item(), replace_ref=ref)

    def remove_selected_item(self) -> None:
        ref = self._selected_item_ref()
        if ref is None:
            return
        loc, name = ref
        self.remove_item(loc, name)

    # ------------------------------------------------------------------
    # „Was kann ich kochen?“-Abgleich
    # ------------------------------------------------------------------
    def compute_cookable_recipes(self, *, min_ratio: float = 0.0) -> list[tuple[Path, PantryMatchResult]]:
        """Gleicht alle `.cook`-Rezepte im `Rezepte/`-Ordner gegen die Vorratskammer ab."""
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            return []

        results: list[tuple[Path, PantryMatchResult]] = []
        for cook_file in sorted(self._recipes_dir.rglob("*.cook")):
            if any(part.startswith(".") for part in cook_file.relative_to(self._recipes_dir).parts):
                continue
            try:
                recipe = parse_recipe_file(cook_file)
            except (OSError, CooklangParseError):
                continue
            match = match_recipe_against_pantry(recipe, self._pantry)
            if match.coverage_ratio >= min_ratio:
                results.append((cook_file.resolve(), match))

        results.sort(key=lambda pair: (-pair[1].coverage_ratio, len(pair[1].missing), pair[1].recipe_title.lower()))
        return results

    def refresh_cookable_recipes(self) -> None:
        min_ratio = self.min_cov_spin.value() / 100.0
        matches = self.compute_cookable_recipes(min_ratio=min_ratio)
        self.cookable_table.setRowCount(len(matches))

        for r_idx, (path, match) in enumerate(matches):
            pct = f"{round(match.coverage_ratio * 100)} %"
            avail_txt = f"{len(match.available)} / {len(match.available) + len(match.missing)}"
            miss_txt = ", ".join(i.name for i in match.missing) if match.missing else "✓ Alles vorrätig!"

            c0 = QTableWidgetItem(match.recipe_title)
            c0.setData(_ROLE_RECIPE_PATH, path)
            c0.setToolTip("Doppelklick zum Öffnen im Rezept-Editor")
            c1 = QTableWidgetItem(pct)
            c2 = QTableWidgetItem(avail_txt)
            c3 = QTableWidgetItem(miss_txt)

            if not match.missing:
                c1.setForeground(QColor(self._theme.insert_fg))
                c3.setForeground(QColor(self._theme.insert_fg))

            self.cookable_table.setItem(r_idx, 0, c0)
            self.cookable_table.setItem(r_idx, 1, c1)
            self.cookable_table.setItem(r_idx, 2, c2)
            self.cookable_table.setItem(r_idx, 3, c3)

    def _on_cookable_activated(self, item: QTableWidgetItem) -> None:
        row = item.row()
        c0 = self.cookable_table.item(row, 0)
        if c0 is None:
            return
        path = c0.data(_ROLE_RECIPE_PATH)
        if isinstance(path, Path) and path.is_file():
            self.openRecipeRequested.emit(path)
