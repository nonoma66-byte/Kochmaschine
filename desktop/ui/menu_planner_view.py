"""Visueller Wochenplaner (`MenuPlannerView`) zum Bearbeiten von `.menu`-Dateien (SPEC §3.3).

Entkoppelt gemäß Leitplanke 2 (PLAN.md §7): kennt weder Editor noch Einkaufsliste direkt,
greift ausschließlich auf `cooklang_core` zu und meldet Änderungen über Signale / Event-Bus.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    MenuDay,
    MenuEntry,
    MenuPlan,
    load_menu,
    save_menu,
    split_frontmatter,
)
from core.themes import BUILTIN_THEMES, Theme

WEEKDAY_NAMES_DE: tuple[str, ...] = (
    "Montag",
    "Dienstag",
    "Mittwoch",
    "Donnerstag",
    "Freitag",
    "Samstag",
    "Sonntag",
)


def _read_recipe_meta_fast(cook_path: Path) -> tuple[str, float]:
    """Liest Titel & Standard-Portionen blitzschnell aus dem Frontmatter."""
    title = cook_path.stem.replace("_", " ")
    servings = 2.0
    try:
        raw = cook_path.read_text(encoding="utf-8", errors="replace")
        meta, _ = split_frontmatter(raw)
        low = {str(k).strip().lower(): v for k, v in meta.items()}
        if low.get("title"):
            title = str(low["title"]).strip()
        if low.get("servings"):
            val = float(str(low["servings"]).replace(",", ".").split()[0])
            if val > 0:
                servings = val
    except (OSError, ValueError, TypeError):
        pass
    return title, servings


def _make_rel_ref(recipe_path: Path, root_dir: Path) -> str:
    try:
        rel = recipe_path.resolve().relative_to(root_dir.resolve()).as_posix()
        return f"./{rel}"
    except ValueError:
        return recipe_path.as_posix()


def _create_empty_week_plan(start_monday: date) -> MenuPlan:
    days: list[MenuDay] = []
    for offset, wname in enumerate(WEEKDAY_NAMES_DE):
        d = start_monday + timedelta(days=offset)
        iso = d.isoformat()
        days.append(MenuDay(heading=f"{wname} ({iso})", date_iso=iso, entries=[]))
    return MenuPlan(days=days)


class _RecipePickerDialog(QDialog):
    """Kompakter Auswahldialog zum Zuordnen eines Rezepts inkl. Portionszahl zu einem Wochentag."""

    def __init__(self, recipes_dir: Path, day_heading: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Rezept hinzufügen — {day_heading}")
        self.resize(460, 420)
        self._recipes_dir = recipes_dir
        self._all_items: list[tuple[str, str, Path, float]] = []

        layout = QVBoxLayout(self)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Rezept suchen…")
        self.search_edit.textChanged.connect(self._populate)
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_selected)
        self.list_widget.itemDoubleClicked.connect(lambda _it: self.accept())
        layout.addWidget(self.list_widget, stretch=1)

        form = QFormLayout()
        self.servings_spin = QDoubleSpinBox()
        self.servings_spin.setRange(0.5, 100.0)
        self.servings_spin.setDecimals(1)
        self.servings_spin.setSingleStep(1.0)
        self.servings_spin.setValue(2.0)
        form.addRow("Portionen:", self.servings_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        for cook in sorted(recipes_dir.rglob("*.cook")):
            if any(part.startswith(".") for part in cook.relative_to(recipes_dir).parts):
                continue
            title, default_serv = _read_recipe_meta_fast(cook)
            rel = cook.relative_to(recipes_dir).as_posix()
            self._all_items.append((title, rel, cook.resolve(), default_serv))

        self._populate("")

    def _populate(self, query: str) -> None:
        self.list_widget.clear()
        terms = [t.strip().lower() for t in query.split() if t.strip()]
        for title, rel, path, serv in self._all_items:
            blob = f"{title} {rel}".lower()
            if all(t in blob for t in terms):
                item = QListWidgetItem(f"{title}  ({rel})")
                item.setData(Qt.ItemDataRole.UserRole, (path, serv))
                self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _on_selected(self, current: QListWidgetItem | None, _prev=None) -> None:
        if current is None:
            return
        data = current.data(Qt.ItemDataRole.UserRole)
        if data:
            _path, serv = data
            self.servings_spin.setValue(float(serv))

    def selected_result(self) -> tuple[Path, float] | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return None
        path, _serv = data
        return path, float(self.servings_spin.value())


class _DayCard(QFrame):
    """Eine Tageskarte im Wochenraster — unterstützt Klick (`+ Rezept`) und Drag & Drop von `.cook`-Dateien."""

    addRequested = Signal(int)
    recipeDropped = Signal(int, Path)
    entryServingsChanged = Signal(int, int, float)
    entryRemoveRequested = Signal(int, int)
    entryOpenRequested = Signal(Path)

    def __init__(self, day_index: int, day: MenuDay, recipes_dir: Path | None, parent=None) -> None:
        super().__init__(parent)
        self.day_index = day_index
        self._day = day
        self._recipes_dir = recipes_dir
        self.setObjectName("menuDayCard")
        self.setAcceptDrops(True)
        self.setMinimumWidth(240)
        self.setMinimumHeight(140)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        header = QHBoxLayout()
        lbl = QLabel(day.heading)
        lbl.setObjectName("menuDayHeader")
        lbl.setWordWrap(True)
        header.addWidget(lbl, stretch=1)

        btn_add = QPushButton("+ Rezept")
        btn_add.setToolTip(f"Rezept für {day.heading} hinzufügen")
        btn_add.clicked.connect(lambda: self.addRequested.emit(self.day_index))
        header.addWidget(btn_add)
        root.addLayout(header)

        if not day.entries:
            empty = QLabel("Noch nichts geplant (Klick oder .cook hierher ziehen)")
            empty.setObjectName("menuEmptyHint")
            empty.setWordWrap(True)
            root.addWidget(empty)
        else:
            for e_idx, entry in enumerate(day.entries):
                root.addWidget(self._build_entry_row(e_idx, entry))

        root.addStretch()

    def _build_entry_row(self, entry_idx: int, entry: MenuEntry) -> QWidget:
        row_w = QWidget()
        row = QHBoxLayout(row_w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        resolved = entry.resolved_path
        if resolved is None and self._recipes_dir is not None:
            cleaned = entry.recipe_ref.strip().replace("\\", "/").removeprefix("./")
            cand = (self._recipes_dir / cleaned).resolve()
            if cand.is_file():
                resolved = cand

        if resolved is not None and resolved.is_file():
            title, default_serv = _read_recipe_meta_fast(resolved)
            lbl_btn = QPushButton(f"🍽 {title}")
            lbl_btn.setFlat(True)
            lbl_btn.setToolTip(f"Öffnen: {entry.recipe_ref}")
            lbl_btn.setStyleSheet("text-align: left; padding: 2px 4px;")
            lbl_btn.clicked.connect(lambda _chk=False, p=resolved: self.entryOpenRequested.emit(p))
            row.addWidget(lbl_btn, stretch=1)
            cur_serv = entry.servings if (entry.servings and entry.servings > 0) else default_serv
        else:
            missing_lbl = QLabel(f"⚠ {entry.recipe_ref}")
            missing_lbl.setToolTip("Rezeptdatei nicht gefunden")
            row.addWidget(missing_lbl, stretch=1)
            cur_serv = entry.servings if (entry.servings and entry.servings > 0) else 2.0

        spin = QDoubleSpinBox()
        spin.setRange(0.5, 100.0)
        spin.setDecimals(1)
        spin.setSingleStep(1.0)
        spin.setSuffix(" P.")
        spin.setFixedWidth(72)
        spin.setValue(float(cur_serv))
        spin.valueChanged.connect(
            lambda val, di=self.day_index, ei=entry_idx: self.entryServingsChanged.emit(di, ei, float(val))
        )
        row.addWidget(spin)

        btn_del = QPushButton("✕")
        btn_del.setFixedWidth(24)
        btn_del.setToolTip("Eintrag entfernen")
        btn_del.clicked.connect(
            lambda _chk=False, di=self.day_index, ei=entry_idx: self.entryRemoveRequested.emit(di, ei)
        )
        row.addWidget(btn_del)
        return row_w

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(".cook"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        accepted = False
        for url in event.mimeData().urls():
            if url.isLocalFile() and url.toLocalFile().lower().endswith(".cook"):
                p = Path(url.toLocalFile()).resolve()
                if p.is_file():
                    self.recipeDropped.emit(self.day_index, p)
                    accepted = True
        if accepted:
            event.acceptProposedAction()
        else:
            event.ignore()


class MenuPlannerView(QWidget):
    """Visuelles Wochenraster (Mo–So) zum Lesen, Bearbeiten & Speichern von `.menu`-Dateien."""

    menuSaved = Signal(Path)
    openRecipeRequested = Signal(Path)
    openShoppingRequested = Signal(Path)

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._recipes_dir: Path | None = None
        self._current_menu_path: Path | None = None
        self._plan: MenuPlan = MenuPlan()
        self._loading_combo: bool = False

        self._build_ui()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        # Obere Steuerleiste
        top = QHBoxLayout()
        top.setSpacing(6)

        top.addWidget(QLabel("Wochenplan:"))
        self.menu_combo = QComboBox()
        self.menu_combo.setMinimumWidth(220)
        self.menu_combo.currentIndexChanged.connect(self._on_menu_combo_changed)
        top.addWidget(self.menu_combo, stretch=1)

        self.btn_new_week = QPushButton("+ Neue Woche")
        self.btn_new_week.setToolTip("Neuen 7-Tage-Wochenplan (Mo–So) als .menu anlegen")
        self.btn_new_week.clicked.connect(self.create_new_week_plan)
        top.addWidget(self.btn_new_week)

        self.btn_save = QPushButton("💾 Speichern")
        self.btn_save.setToolTip("Aktiven Wochenplan als .menu-Datei speichern")
        self.btn_save.clicked.connect(self.save_current_menu)
        top.addWidget(self.btn_save)

        self.btn_to_shopping = QPushButton("🛒 Einkaufsliste")
        self.btn_to_shopping.setToolTip("Einkaufsliste (Wagenkunde) aus diesem Wochenplan öffnen")
        self.btn_to_shopping.clicked.connect(self._request_shopping_for_current)
        top.addWidget(self.btn_to_shopping)

        root.addLayout(top)

        # Scrollbares Wochenraster (2 Spalten)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.grid_host = QWidget()
        self.grid_layout = QGridLayout(self.grid_host)
        self.grid_layout.setContentsMargins(2, 2, 2, 2)
        self.grid_layout.setSpacing(10)
        self.scroll.setWidget(self.grid_host)
        root.addWidget(self.scroll, stretch=1)

        self.status_lbl = QLabel("Wähle einen Rezepte-Ordner, um Wochenpläne (.menu) zu bearbeiten.")
        self.status_lbl.setStyleSheet("font-size: 11px;")
        root.addWidget(self.status_lbl)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QComboBox, QDoubleSpinBox {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
            QFrame#menuDayCard {{
                background-color: {theme.paper_bg};
                border: 1px solid {theme.paper_border};
                border-radius: 6px;
            }}
            QLabel#menuDayHeader {{
                color: {theme.heading_fg};
                font-weight: bold;
                font-size: 13px;
            }}
            QLabel#menuEmptyHint {{
                color: {theme.comment_fg};
                font-size: 11px;
                font-style: italic;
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
    # Laden & Verwalten von `.menu`-Dateien
    # ------------------------------------------------------------------
    @property
    def current_menu_path(self) -> Path | None:
        return self._current_menu_path

    @property
    def current_plan(self) -> MenuPlan:
        return self._plan

    def set_recipes_dir(self, folder: Path | str | None) -> None:
        self._recipes_dir = Path(folder).resolve() if folder else None
        self.refresh_menu_list()

    def refresh_menu_list(self, select_path: Path | None = None) -> None:
        self._loading_combo = True
        try:
            prev = select_path.resolve() if select_path else self._current_menu_path
            self.menu_combo.clear()
            if self._recipes_dir is None or not self._recipes_dir.is_dir():
                self._current_menu_path = None
                self._plan = MenuPlan()
                self._rebuild_grid()
                return

            menu_files = sorted(self._recipes_dir.glob("*.menu"), key=lambda p: p.name.lower())
            for mf in menu_files:
                self.menu_combo.addItem(mf.name, mf.resolve())

            if menu_files:
                idx = self.menu_combo.findData(prev) if prev else 0
                idx = max(idx, 0)
                self.menu_combo.setCurrentIndex(idx)
                chosen = self.menu_combo.itemData(idx)
                if isinstance(chosen, Path):
                    self.load_menu_file(chosen)
            else:
                self._current_menu_path = None
                self._plan = MenuPlan()
                self._rebuild_grid()
                self.status_lbl.setText(
                    "Noch keine .menu-Datei vorhanden — klicke auf „+ Neue Woche“."
                )
        finally:
            self._loading_combo = False

    def _on_menu_combo_changed(self) -> None:
        if self._loading_combo:
            return
        chosen = self.menu_combo.currentData()
        if isinstance(chosen, Path) and chosen.is_file():
            self.load_menu_file(chosen)

    def load_menu_file(self, menu_path: Path) -> None:
        resolved = menu_path.resolve()
        if not resolved.is_file():
            return
        self._current_menu_path = resolved
        self._plan = load_menu(resolved, base_dir=self._recipes_dir or resolved.parent)
        self._rebuild_grid()
        total_entries = sum(len(d.entries) for d in self._plan.days)
        self.status_lbl.setText(
            f"Geladen: {resolved.name} ({len(self._plan.days)} Tage, {total_entries} geplante Rezepte)"
        )

    def create_new_week_plan(self, *, start_date: date | None = None) -> Path | None:
        """Erstellt eine neue 7-Tage-`.menu`-Datei ab Montag der aktuellen/nächsten Woche."""
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            QMessageBox.information(self, "Wochenplan", "Bitte zuerst einen Rezepte-Ordner auswählen.")
            return None

        ref = start_date or date.today()
        monday = ref - timedelta(days=ref.weekday())
        iso_year, iso_week, _ = monday.isocalendar()
        base_name = f"Wochenplan_{iso_year}_KW{iso_week:02d}.menu"
        target = self._recipes_dir / base_name
        suffix = 2
        while target.exists():
            target = self._recipes_dir / f"Wochenplan_{iso_year}_KW{iso_week:02d}_{suffix}.menu"
            suffix += 1

        plan = _create_empty_week_plan(monday)
        save_menu(plan, target)
        self.refresh_menu_list(select_path=target)
        self.menuSaved.emit(target)
        return target

    def save_current_menu(self) -> bool:
        if self._current_menu_path is None:
            if self._recipes_dir is None:
                return False
            created = self.create_new_week_plan()
            return created is not None
        save_menu(self._plan, self._current_menu_path)
        self.status_lbl.setText(f"Gespeichert: {self._current_menu_path.name}")
        self.menuSaved.emit(self._current_menu_path)
        return True

    # ------------------------------------------------------------------
    # Tageskarten & Bearbeitung
    # ------------------------------------------------------------------
    def _rebuild_grid(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not self._plan.days:
            hint = QLabel(
                "Kein aktiver Wochenplan. Klicke oben auf „+ Neue Woche“ oder wähle eine .menu-Datei."
            )
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setWordWrap(True)
            self.grid_layout.addWidget(hint, 0, 0)
            return

        cols = 2
        for idx, day in enumerate(self._plan.days):
            card = _DayCard(idx, day, self._recipes_dir, self.grid_host)
            card.addRequested.connect(self._prompt_add_recipe)
            card.recipeDropped.connect(self.add_recipe_to_day)
            card.entryServingsChanged.connect(self._on_entry_servings_changed)
            card.entryRemoveRequested.connect(self.remove_entry_from_day)
            card.entryOpenRequested.connect(self.openRecipeRequested.emit)
            self.grid_layout.addWidget(card, idx // cols, idx % cols)

    def add_recipe_to_day(
        self,
        day_index: int,
        recipe_path: Path,
        *,
        servings: float | None = None,
        auto_save: bool = True,
    ) -> None:
        """Fügt ein Rezept (inkl. Ziel-Portionen) einem Tag hinzu und speichert optional sofort."""
        if not (0 <= day_index < len(self._plan.days)) or self._recipes_dir is None:
            return
        resolved = recipe_path.resolve()
        if not resolved.is_file():
            return
        _title, default_serv = _read_recipe_meta_fast(resolved)
        eff_serv = float(servings) if (servings is not None and servings > 0) else default_serv
        ref = _make_rel_ref(resolved, self._recipes_dir)
        self._plan.days[day_index].entries.append(
            MenuEntry(recipe_ref=ref, servings=eff_serv, resolved_path=resolved)
        )
        self._rebuild_grid()
        if auto_save and self._current_menu_path is not None:
            self.save_current_menu()

    def remove_entry_from_day(self, day_index: int, entry_index: int, *, auto_save: bool = True) -> None:
        if not (0 <= day_index < len(self._plan.days)):
            return
        entries = self._plan.days[day_index].entries
        if not (0 <= entry_index < len(entries)):
            return
        entries.pop(entry_index)
        self._rebuild_grid()
        if auto_save and self._current_menu_path is not None:
            self.save_current_menu()

    def _on_entry_servings_changed(self, day_index: int, entry_index: int, servings: float) -> None:
        if not (0 <= day_index < len(self._plan.days)):
            return
        entries = self._plan.days[day_index].entries
        if 0 <= entry_index < len(entries):
            entries[entry_index].servings = servings
            if self._current_menu_path is not None:
                self.save_current_menu()

    def _prompt_add_recipe(self, day_index: int) -> None:
        if self._recipes_dir is None or not (0 <= day_index < len(self._plan.days)):
            return
        dlg = _RecipePickerDialog(self._recipes_dir, self._plan.days[day_index].heading, parent=self)
        if not dlg.exec():
            return
        res = dlg.selected_result()
        if res is None:
            return
        recipe_path, servings = res
        self.add_recipe_to_day(day_index, recipe_path, servings=servings, auto_save=True)

    def _request_shopping_for_current(self) -> None:
        if self._current_menu_path is not None:
            self.save_current_menu()
            self.openShoppingRequested.emit(self._current_menu_path)
