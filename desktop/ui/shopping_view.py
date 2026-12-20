"""Einkaufslisten-Ansicht („Wagenkunde“, `ShoppingView`) gemäß SPEC §3.3.

Generiert Einkaufslisten aus einem Wochenplan (`.menu`) oder frei ausgewählten Rezepten,
gruppiert nach `config/aisle.conf`, gleicht gegen `pantry.toml` ab und persistiert
Abhak-Status in `.shopping-checked` sowie Klartext-Export in `.shopping-list`.
"""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    CooklangParseError,
    Recipe,
    ShoppingItem,
    aggregate_shopping_list,
    dump_shopping_list,
    load_aisle_conf,
    load_menu,
    load_pantry,
    load_shopping_checked,
    normalize_ingredient_key,
    parse_recipe_file,
    resolve_menu_recipes,
    save_shopping_checked,
    save_shopping_list,
    split_frontmatter,
)
from core.themes import BUILTIN_THEMES, Theme

_ROLE_ITEM_NAME = Qt.ItemDataRole.UserRole
_ROLE_RECIPE_PATH = Qt.ItemDataRole.UserRole + 1

_DEFAULT_AISLE_CONF = """[Obst & Gemüse]
Zwiebel|Zwiebeln
Knoblauch
Möhren|Karotten
Kartoffeln
Tomaten

[Trockensortiment & Konserven]
Linsen
Nudeln
Reis
Mehl

[Öle & Gewürze]
Olivenöl
Salz
Schwarzer Pfeffer|Pfeffer

[Kühlregal]
Milch
Butter
Käse
"""


class _AisleEditorDialog(QDialog):
    """Kleiner Klartext-Editor für `config/aisle.conf`."""

    def __init__(self, aisle_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Supermarkt-Gänge bearbeiten — {aisle_path.name}")
        self.resize(520, 440)
        self._path = aisle_path

        layout = QVBoxLayout(self)
        hint = QLabel(
            "Ordne Zutaten pro Abschnitt `[Gang]` zu. Synonyme trennst du mit `|` (z. B. `Möhren|Karotten`)."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.editor = QPlainTextEdit()
        if aisle_path.is_file():
            self.editor.setPlainText(aisle_path.read_text(encoding="utf-8"))
        else:
            self.editor.setPlainText(_DEFAULT_AISLE_CONF)
        layout.addWidget(self.editor, stretch=1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save_and_accept(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(self.editor.toPlainText().rstrip() + "\n", encoding="utf-8")
        self.accept()


class ShoppingView(QWidget):
    """Wagenkunde-Ansicht: Einkaufsliste aus `.menu` oder Rezeptauswahl + `aisle.conf` + Pantry-Abgleich."""

    shoppingListSaved = Signal(Path)

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._recipes_dir: Path | None = None
        self._items: list[ShoppingItem] = []
        self._checked_names: set[str] = set()
        self._session_substitutions: dict[str, str] = {}
        self._updating_ui: bool = False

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

        top.addWidget(QLabel("Quelle:"))
        self.source_mode_combo = QComboBox()
        self.source_mode_combo.addItem("Wochenplan (.menu)", "menu")
        self.source_mode_combo.addItem("Einzelrezepte wählen", "recipes")
        self.source_mode_combo.currentIndexChanged.connect(self._on_source_mode_changed)
        top.addWidget(self.source_mode_combo)

        self.menu_combo = QComboBox()
        self.menu_combo.setMinimumWidth(190)
        self.menu_combo.currentIndexChanged.connect(self._on_menu_selected)
        top.addWidget(self.menu_combo, stretch=1)

        self.chk_exclude_pantry = QCheckBox("Vorräte ausblenden")
        self.chk_exclude_pantry.setToolTip("Blendet Zutaten aus, die laut pantry.toml bereits vorrätig sind")
        self.chk_exclude_pantry.toggled.connect(self.rebuild_shopping_list)
        top.addWidget(self.chk_exclude_pantry)

        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setFixedWidth(28)
        self.btn_refresh.setToolTip("Einkaufsliste neu berechnen")
        self.btn_refresh.clicked.connect(self.refresh)
        top.addWidget(self.btn_refresh)

        root.addLayout(top)

        # Hauptbereich: links (nur im Einzelrezept-Modus) Rezept-Checkliste, rechts Einkaufs-Baum
        self.inner_splitter = QSplitter(Qt.Orientation.Horizontal, self)

        self.recipe_picker_box = QWidget()
        rp_lay = QVBoxLayout(self.recipe_picker_box)
        rp_lay.setContentsMargins(0, 0, 4, 0)
        rp_lay.setSpacing(4)
        self.recipe_filter_edit = QLineEdit()
        self.recipe_filter_edit.setPlaceholderText("Rezepte filtern…")
        self.recipe_filter_edit.setClearButtonEnabled(True)
        self.recipe_filter_edit.textChanged.connect(self._filter_recipe_list)
        rp_lay.addWidget(self.recipe_filter_edit)

        self.recipe_list = QListWidget()
        self.recipe_list.itemChanged.connect(self._on_recipe_check_changed)
        rp_lay.addWidget(self.recipe_list, stretch=1)
        self.recipe_picker_box.hide()
        self.inner_splitter.addWidget(self.recipe_picker_box)

        # Einkaufsliste nach Supermarkt-Gängen
        self.shopping_tree = QTreeWidget()
        self.shopping_tree.setHeaderLabels(["Zutat", "Menge", "Status / Rezepte"])
        self.shopping_tree.setColumnWidth(0, 260)
        self.shopping_tree.setColumnWidth(1, 105)
        self.shopping_tree.itemChanged.connect(self._on_shopping_item_checked)
        self.inner_splitter.addWidget(self.shopping_tree)
        self.inner_splitter.setSizes([240, 560])
        root.addWidget(self.inner_splitter, stretch=1)

        # Untere Aktionsleiste
        bottom = QHBoxLayout()
        bottom.setSpacing(6)

        self.btn_save_list = QPushButton("💾 .shopping-list speichern")
        self.btn_save_list.clicked.connect(self.save_list_file)
        bottom.addWidget(self.btn_save_list)

        self.btn_copy = QPushButton("📋 Kopieren")
        self.btn_copy.setToolTip("Einkaufsliste als Klartext in die Zwischenablage kopieren")
        self.btn_copy.clicked.connect(self.copy_to_clipboard)
        bottom.addWidget(self.btn_copy)

        self.btn_clear_checked = QPushButton("Haken leeren")
        self.btn_clear_checked.clicked.connect(self.clear_all_checked)
        bottom.addWidget(self.btn_clear_checked)

        self.btn_edit_aisles = QPushButton("⚙ Gänge (aisle.conf)")
        self.btn_edit_aisles.clicked.connect(self.edit_aisle_conf)
        bottom.addWidget(self.btn_edit_aisles)

        bottom.addStretch()

        self.status_lbl = QLabel("Wähle einen Rezepte-Ordner, um die Wagenkunde zu nutzen.")
        self.status_lbl.setStyleSheet("font-size: 11px;")
        bottom.addWidget(self.status_lbl)

        root.addLayout(bottom)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QComboBox, QLineEdit, QListWidget, QTreeWidget {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 5px;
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
    # Datenquelle & Aktualisierung
    # ------------------------------------------------------------------
    @property
    def current_items(self) -> list[ShoppingItem]:
        return list(self._items)

    def set_recipes_dir(self, folder: Path | str | None) -> None:
        self._recipes_dir = Path(folder).resolve() if folder else None
        self.refresh()

    def select_menu_file(self, menu_path: Path) -> None:
        """Wechselt in den Wochenplan-Modus und wählt gezielt eine `.menu`-Datei aus."""
        self._updating_ui = True
        try:
            self.source_mode_combo.setCurrentIndex(0)
            self.recipe_picker_box.hide()
            self.menu_combo.show()
        finally:
            self._updating_ui = False
        self.refresh(preferred_menu=menu_path.resolve())

    def refresh(self, *, preferred_menu: Path | None = None) -> None:
        self._updating_ui = True
        try:
            prev_menu = preferred_menu or self.menu_combo.currentData()
            self.menu_combo.clear()
            self.recipe_list.clear()

            if self._recipes_dir is None or not self._recipes_dir.is_dir():
                self._items = []
                self.shopping_tree.clear()
                self.status_lbl.setText("Kein Rezepte-Ordner gewählt.")
                return

            # Abhak-Status aus .shopping-checked laden
            checked_file = self._recipes_dir / ".shopping-checked"
            self._checked_names = load_shopping_checked(checked_file)

            # Verfügbare .menu-Dateien füllen
            menu_files = sorted(self._recipes_dir.glob("*.menu"), key=lambda p: p.name.lower())
            for mf in menu_files:
                self.menu_combo.addItem(mf.name, mf.resolve())
            if menu_files:
                idx = self.menu_combo.findData(prev_menu) if isinstance(prev_menu, Path) else 0
                self.menu_combo.setCurrentIndex(max(idx, 0))

            # Verfügbare .cook-Rezepte für den Einzelrezept-Modus füllen
            for cook in sorted(self._recipes_dir.rglob("*.cook")):
                if any(part.startswith(".") for part in cook.relative_to(self._recipes_dir).parts):
                    continue
                title = cook.stem.replace("_", " ")
                try:
                    meta, _ = split_frontmatter(cook.read_text(encoding="utf-8", errors="replace"))
                    if meta.get("title"):
                        title = str(meta["title"]).strip()
                except (OSError, ValueError, TypeError):
                    pass
                item = QListWidgetItem(title)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
                item.setData(_ROLE_RECIPE_PATH, cook.resolve())
                item.setToolTip(cook.relative_to(self._recipes_dir).as_posix())
                self.recipe_list.addItem(item)
        finally:
            self._updating_ui = False

        self.rebuild_shopping_list()

    def _on_source_mode_changed(self) -> None:
        if self._updating_ui:
            return
        mode = str(self.source_mode_combo.currentData() or "menu")
        is_recipes = mode == "recipes"
        self.recipe_picker_box.setVisible(is_recipes)
        self.menu_combo.setVisible(not is_recipes)
        self.rebuild_shopping_list()

    def _on_menu_selected(self) -> None:
        if not self._updating_ui:
            self.rebuild_shopping_list()

    def _on_recipe_check_changed(self, _item: QListWidgetItem) -> None:
        if not self._updating_ui:
            self.rebuild_shopping_list()

    def _filter_recipe_list(self, query: str) -> None:
        needle = query.strip().lower()
        for row in range(self.recipe_list.count()):
            it = self.recipe_list.item(row)
            if it is None:
                continue
            blob = f"{it.text()} {it.toolTip()}".lower()
            it.setHidden(bool(needle) and needle not in blob)

    def _collect_source_recipes(self) -> list[Recipe]:
        if self._recipes_dir is None:
            return []
        mode = str(self.source_mode_combo.currentData() or "menu")
        recipes: list[Recipe] = []
        if mode == "menu":
            menu_path = self.menu_combo.currentData()
            if isinstance(menu_path, Path) and menu_path.is_file():
                plan = load_menu(menu_path, base_dir=self._recipes_dir)
                recipes = resolve_menu_recipes(plan, recipes_root=self._recipes_dir, skip_missing=True)
        else:
            for row in range(self.recipe_list.count()):
                it = self.recipe_list.item(row)
                if it is None or it.checkState() != Qt.CheckState.Checked:
                    continue
                p = it.data(_ROLE_RECIPE_PATH)
                if isinstance(p, Path) and p.is_file():
                    recipes.append(parse_recipe_file(p))
        return recipes

    def set_session_substitutions(self, substitutions: dict[str, str]) -> None:
        """Aktiviert sitzungsbasierte `&Ersatz`-Tausche in-memory für die Einkaufsliste (Spec 003 Modus 3)."""
        self._session_substitutions = {
            " ".join(str(k).strip().lower().split()): str(v).strip()
            for k, v in (substitutions or {}).items()
            if str(k).strip() and str(v).strip()
        }
        self.rebuild_shopping_list()

    def _apply_session_substitutions(self, recipes: list[Recipe]) -> list[Recipe]:
        if not self._session_substitutions:
            return recipes
        out: list[Recipe] = []
        for rec in recipes:
            cloned = copy.deepcopy(rec)
            for ing in cloned.ingredients:
                key = " ".join(ing.name.strip().lower().split())
                if key in self._session_substitutions:
                    ing.name = self._session_substitutions[key]
            out.append(cloned)
        return out

    def rebuild_shopping_list(self) -> None:
        """Berechnet die aggregierte Einkaufsliste neu und aktualisiert den Gang-Baum."""
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            return

        try:
            recipes = self._apply_session_substitutions(self._collect_source_recipes())
        except CooklangParseError as exc:
            self.status_lbl.setText(f"Parser-Fehler: {exc}")
            return

        aisle_cfg = load_aisle_conf(self._recipes_dir / "config" / "aisle.conf")
        pantry = load_pantry(self._recipes_dir / "pantry.toml")
        self._items = aggregate_shopping_list(
            recipes,
            aisle_config=aisle_cfg,
            pantry=pantry,
            checked=self._checked_names,
            exclude_pantry=self.chk_exclude_pantry.isChecked(),
        )
        self._populate_tree()

        open_count = sum(1 for it in self._items if not it.checked)
        pantry_count = sum(1 for it in self._items if it.in_pantry)
        self.status_lbl.setText(
            f"{len(self._items)} Posten ({open_count} offen, {pantry_count} im Vorrat) aus {len(recipes)} Rezept(en)"
        )

    def _populate_tree(self) -> None:
        self._updating_ui = True
        try:
            self.shopping_tree.clear()
            grouped: dict[str, list[ShoppingItem]] = {}
            for item in self._items:
                grouped.setdefault(item.aisle, []).append(item)

            bold_font = QFont()
            bold_font.setBold(True)
            strike_font = QFont()
            strike_font.setStrikeOut(True)

            for aisle_name, aisle_items in grouped.items():
                aisle_node = QTreeWidgetItem([f"{aisle_name} ({len(aisle_items)})", "", ""])
                aisle_node.setFont(0, bold_font)
                aisle_node.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.shopping_tree.addTopLevelItem(aisle_node)

                for it in aisle_items:
                    qty_str = " ".join(p for p in (it.quantity_text, it.unit) if p).strip()
                    status_parts: list[str] = []
                    if it.in_pantry:
                        status_parts.append("🥫 Vorrat")
                    if it.sources:
                        status_parts.append(", ".join(it.sources))
                    row_item = QTreeWidgetItem([it.name, qty_str, " · ".join(status_parts)])
                    row_item.setFlags(
                        Qt.ItemFlag.ItemIsEnabled
                        | Qt.ItemFlag.ItemIsUserCheckable
                        | Qt.ItemFlag.ItemIsSelectable
                    )
                    row_item.setCheckState(
                        0, Qt.CheckState.Checked if it.checked else Qt.CheckState.Unchecked
                    )
                    row_item.setData(0, _ROLE_ITEM_NAME, it.name)
                    if it.checked:
                        row_item.setFont(0, strike_font)
                        row_item.setFont(1, strike_font)
                    aisle_node.addChild(row_item)

                aisle_node.setExpanded(True)
        finally:
            self._updating_ui = False

    # ------------------------------------------------------------------
    # Abhaken, Speichern, Zwischenablage & `aisle.conf`
    # ------------------------------------------------------------------
    def _on_shopping_item_checked(self, item: QTreeWidgetItem, column: int) -> None:
        if self._updating_ui or column != 0 or self._recipes_dir is None:
            return
        name = item.data(0, _ROLE_ITEM_NAME)
        if not name:
            return
        norm_key = normalize_ingredient_key(str(name))
        is_checked = item.checkState(0) == Qt.CheckState.Checked

        if is_checked:
            self._checked_names.add(norm_key)
        else:
            self._checked_names.discard(norm_key)

        for it in self._items:
            if normalize_ingredient_key(it.name) == norm_key:
                it.checked = is_checked

        font = QFont()
        font.setStrikeOut(is_checked)
        self._updating_ui = True
        try:
            item.setFont(0, font)
            item.setFont(1, font)
        finally:
            self._updating_ui = False

        save_shopping_checked(self._recipes_dir / ".shopping-checked", self._checked_names)
        open_count = sum(1 for it in self._items if not it.checked)
        self.status_lbl.setText(f"{len(self._items)} Posten ({open_count} offen) — Abhak-Status gespeichert.")

    def clear_all_checked(self) -> None:
        if self._recipes_dir is None:
            return
        self._checked_names.clear()
        save_shopping_checked(self._recipes_dir / ".shopping-checked", [])
        self.rebuild_shopping_list()

    def save_list_file(self) -> Path | None:
        if self._recipes_dir is None:
            return None
        target = save_shopping_list(self._recipes_dir / ".shopping-list", self._items)
        self.status_lbl.setText(f"Gespeichert: {target.name}")
        self.shoppingListSaved.emit(target)
        return target

    def copy_to_clipboard(self) -> None:
        text = dump_shopping_list(self._items)
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(text)
            self.status_lbl.setText("Einkaufsliste in die Zwischenablage kopiert.")

    def edit_aisle_conf(self) -> None:
        if self._recipes_dir is None:
            QMessageBox.information(self, "Gänge", "Bitte zuerst einen Rezepte-Ordner auswählen.")
            return
        dlg = _AisleEditorDialog(self._recipes_dir / "config" / "aisle.conf", parent=self)
        if dlg.exec():
            self.rebuild_shopping_list()
            self.status_lbl.setText("config/aisle.conf aktualisiert.")
