"""Kompaktes Rezept-Kopf-Formular (`RecipeHeaderForm`) nach dem Muster von `TaxoCardEditor`.

Trennt YAML-Metadaten sauber vom Cooklang-Body im Editor, bewahrt unbekannte
YAML-Schlüssel verlustfrei und bietet einen Umschalter `Formular ↔ YAML-Rohtext`
sowie einen Plugin-Slot im Bereich „Nährwerte & Details“ (z. B. Spec 003).
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import format_tags
from core.themes import BUILTIN_THEMES, Theme

STANDARD_COURSES: tuple[str, ...] = (
    "",
    "Vorspeise",
    "Suppe",
    "Salat",
    "Hauptgericht",
    "Beilage",
    "Dessert",
    "Backen",
    "Frühstück",
    "Snack",
    "Getränk",
    "Vorrat",
    "Grundrezept",
    "Sauce",
)

_KNOWN_KEYS_LOWER: frozenset[str] = frozenset(
    {
        "title",
        "author",
        "source",
        "servings",
        "yield",
        "prep time",
        "prep_time",
        "cook time",
        "cook_time",
        "rest time",
        "rest_time",
        "course",
        "calories",
        "protein",
        "carbohydrate",
        "fat",
        "tags",
    }
)


class RecipeHeaderForm(QFrame):
    """Kompaktes Formular über dem `CookEditor` für das verbindliche YAML-Frontmatter."""

    metadataChanged = Signal()
    rawModeToggled = Signal(bool)  # True = YAML-Rohtext, False = Formular-Modus

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("recipeHeaderForm")
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._suppress_signals: bool = False
        self._raw_mode: bool = False
        self._extra_metadata: dict[str, Any] = {}
        self._field_widgets: dict[str, QWidget] = {}

        self._build_ui()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(6)

        # Kopfzeile: Titel + Details-Toggle + Formular/Rohtext-Umschalter
        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)

        lbl_head = QLabel("Rezeptkopf")
        lbl_head.setObjectName("headerFormTitle")
        top_bar.addWidget(lbl_head)

        self.btn_toggle_details = QPushButton("▸ Nährwerte & Details")
        self.btn_toggle_details.setCheckable(True)
        self.btn_toggle_details.setChecked(False)
        self.btn_toggle_details.setToolTip("Autor, Quelle, Ertrag und Nährwerte pro Portion ein-/ausblenden")
        self.btn_toggle_details.toggled.connect(self._on_details_toggled)
        top_bar.addWidget(self.btn_toggle_details)

        top_bar.addStretch()

        self.btn_raw_toggle = QPushButton("YAML-Rohtext")
        self.btn_raw_toggle.setCheckable(True)
        self.btn_raw_toggle.setChecked(False)
        self.btn_raw_toggle.setToolTip("Zwischen Formular und vollständigem YAML-Rohtext umschalten")
        self.btn_raw_toggle.toggled.connect(self._on_raw_toggled)
        top_bar.addWidget(self.btn_raw_toggle)

        root.addLayout(top_bar)

        # Container für alle Formularfelder (wird im Rohtext-Modus eingeklappt)
        self.form_container = QWidget(self)
        form_lay = QVBoxLayout(self.form_container)
        form_lay.setContentsMargins(0, 0, 0, 0)
        form_lay.setSpacing(5)

        # Immer sichtbare Kernfelder
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Rezepttitel…")
        self.title_edit.textChanged.connect(self._emit_changed)

        self.servings_spin = QDoubleSpinBox()
        self.servings_spin.setRange(0.0, 500.0)
        self.servings_spin.setDecimals(1)
        self.servings_spin.setSingleStep(1.0)
        self.servings_spin.setSpecialValueText("—")
        self.servings_spin.setValue(0.0)
        self.servings_spin.setFixedWidth(78)
        self.servings_spin.valueChanged.connect(self._emit_changed)

        self.course_combo = QComboBox()
        self.course_combo.setEditable(True)
        self.course_combo.addItems(list(STANDARD_COURSES))
        self.course_combo.setMinimumWidth(120)
        self.course_combo.currentTextChanged.connect(self._emit_changed)

        grid.addWidget(QLabel("Titel:"), 0, 0)
        grid.addWidget(self.title_edit, 0, 1, 1, 3)
        grid.addWidget(QLabel("Port.:"), 0, 4)
        grid.addWidget(self.servings_spin, 0, 5)
        grid.addWidget(QLabel("Gang:"), 0, 6)
        grid.addWidget(self.course_combo, 0, 7)

        self.prep_time_edit = QLineEdit()
        self.prep_time_edit.setPlaceholderText("z. B. 15 min")
        self.prep_time_edit.textChanged.connect(self._emit_changed)

        self.cook_time_edit = QLineEdit()
        self.cook_time_edit.setPlaceholderText("z. B. 30 min")
        self.cook_time_edit.textChanged.connect(self._emit_changed)

        self.rest_time_edit = QLineEdit()
        self.rest_time_edit.setPlaceholderText("z. B. 24 h / 10 Tage")
        self.rest_time_edit.textChanged.connect(self._emit_changed)

        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("rezept, schnell, vegan")
        self.tags_edit.textChanged.connect(self._emit_changed)

        grid.addWidget(QLabel("Vorb.:"), 1, 0)
        grid.addWidget(self.prep_time_edit, 1, 1)
        grid.addWidget(QLabel("Garzeit:"), 1, 2)
        grid.addWidget(self.cook_time_edit, 1, 3)
        grid.addWidget(QLabel("Ruhezeit:"), 1, 4)
        grid.addWidget(self.rest_time_edit, 1, 5)
        grid.addWidget(QLabel("Tags:"), 1, 6)
        grid.addWidget(self.tags_edit, 1, 7)

        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(3, 2)
        grid.setColumnStretch(5, 1)
        grid.setColumnStretch(7, 3)
        form_lay.addLayout(grid)

        # Einklappbarer Bereich: Nährwerte & Details + Plugin-Slot
        self.details_widget = QWidget(self.form_container)
        det_lay = QVBoxLayout(self.details_widget)
        det_lay.setContentsMargins(0, 4, 0, 0)
        det_lay.setSpacing(4)

        det_grid = QGridLayout()
        det_grid.setContentsMargins(0, 0, 0, 0)
        det_grid.setHorizontalSpacing(8)
        det_grid.setVerticalSpacing(4)

        self.author_edit = QLineEdit()
        self.author_edit.setPlaceholderText("Autor…")
        self.author_edit.textChanged.connect(self._emit_changed)

        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("URL oder Buchquelle…")
        self.source_edit.textChanged.connect(self._emit_changed)

        self.yield_edit = QLineEdit()
        self.yield_edit.setPlaceholderText("z. B. 4 Gläser à 200 ml")
        self.yield_edit.textChanged.connect(self._emit_changed)

        det_grid.addWidget(QLabel("Autor:"), 0, 0)
        det_grid.addWidget(self.author_edit, 0, 1)
        det_grid.addWidget(QLabel("Quelle:"), 0, 2)
        det_grid.addWidget(self.source_edit, 0, 3, 1, 3)
        det_grid.addWidget(QLabel("Ergibt:"), 0, 6)
        det_grid.addWidget(self.yield_edit, 0, 7)

        self.calories_edit = QLineEdit()
        self.calories_edit.setPlaceholderText("z. B. 430 kcal")
        self.calories_edit.textChanged.connect(self._emit_changed)

        self.protein_edit = QLineEdit()
        self.protein_edit.setPlaceholderText("z. B. 23 g")
        self.protein_edit.textChanged.connect(self._emit_changed)

        self.carbohydrate_edit = QLineEdit()
        self.carbohydrate_edit.setPlaceholderText("z. B. 48 g")
        self.carbohydrate_edit.textChanged.connect(self._emit_changed)

        self.fat_edit = QLineEdit()
        self.fat_edit.setPlaceholderText("z. B. 12 g")
        self.fat_edit.textChanged.connect(self._emit_changed)

        det_grid.addWidget(QLabel("Kalorien:"), 1, 0)
        det_grid.addWidget(self.calories_edit, 1, 1)
        det_grid.addWidget(QLabel("Eiweiß:"), 1, 2)
        det_grid.addWidget(self.protein_edit, 1, 3)
        det_grid.addWidget(QLabel("KH:"), 1, 4)
        det_grid.addWidget(self.carbohydrate_edit, 1, 5)
        det_grid.addWidget(QLabel("Fett:"), 1, 6)
        det_grid.addWidget(self.fat_edit, 1, 7)

        det_grid.setColumnStretch(1, 1)
        det_grid.setColumnStretch(3, 1)
        det_grid.setColumnStretch(5, 1)
        det_grid.setColumnStretch(7, 1)
        det_lay.addLayout(det_grid)

        # Plugin-Slot (z. B. für Nährwert-Assistent aus Spec 003)
        self.details_plugin_bar = QHBoxLayout()
        self.details_plugin_bar.setContentsMargins(0, 2, 0, 0)
        self.details_plugin_bar.setSpacing(6)
        self.details_plugin_bar.addStretch()
        det_lay.addLayout(self.details_plugin_bar)

        self.details_widget.hide()
        form_lay.addWidget(self.details_widget)
        root.addWidget(self.form_container)

        self._field_widgets = {
            "title": self.title_edit,
            "servings": self.servings_spin,
            "course": self.course_combo,
            "prep time": self.prep_time_edit,
            "cook time": self.cook_time_edit,
            "rest time": self.rest_time_edit,
            "tags": self.tags_edit,
            "author": self.author_edit,
            "source": self.source_edit,
            "yield": self.yield_edit,
            "calories": self.calories_edit,
            "protein": self.protein_edit,
            "carbohydrate": self.carbohydrate_edit,
            "fat": self.fat_edit,
        }

    # ------------------------------------------------------------------
    # Plugin-Slot & Theme
    # ------------------------------------------------------------------
    def add_details_widget(self, widget: QWidget) -> None:
        """Hängt ein Plugin-Widget (z. B. Nährwert-Assistent) in den Details-Bereich ein."""
        insert_idx = max(0, self.details_plugin_bar.count() - 1)
        self.details_plugin_bar.insertWidget(insert_idx, widget)

    def add_nutrition_action(self, label: str, callback: Callable[[], Any], *, tooltip: str = "") -> QPushButton:
        """Komfort-Helfer für Plugins, um eine Aktion im Nährwert-Slot einzuhängen."""
        btn = QPushButton(label, self.details_widget)
        if tooltip:
            btn.setToolTip(tooltip)
        btn.clicked.connect(callback)
        self.add_details_widget(btn)
        return btn

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QFrame#recipeHeaderForm {{
                background-color: {theme.toolbar_bg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
            }}
            QLabel#headerFormTitle {{
                font-weight: bold;
                color: {theme.heading_fg};
            }}
            QLineEdit, QDoubleSpinBox, QComboBox {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 3px;
                padding: 2px 5px;
            }}
            """
        )

    # ------------------------------------------------------------------
    # Modus & Datenbindung (100 % verlustfrei inkl. unbekannter YAML-Keys)
    # ------------------------------------------------------------------
    @property
    def is_raw_mode(self) -> bool:
        return self._raw_mode

    def set_raw_mode(self, raw: bool, *, emit_signal: bool = True) -> None:
        self._raw_mode = bool(raw)
        self.btn_raw_toggle.blockSignals(True)
        self.btn_raw_toggle.setChecked(self._raw_mode)
        self.btn_raw_toggle.setText("Formular-Ansicht" if self._raw_mode else "YAML-Rohtext")
        self.btn_raw_toggle.blockSignals(False)
        self.form_container.setVisible(not self._raw_mode)
        self.btn_toggle_details.setEnabled(not self._raw_mode)
        if emit_signal:
            self.rawModeToggled.emit(self._raw_mode)

    def _on_raw_toggled(self, checked: bool) -> None:
        self.set_raw_mode(checked, emit_signal=True)

    def _on_details_toggled(self, checked: bool) -> None:
        self.details_widget.setVisible(checked)
        self.btn_toggle_details.setText("▾ Nährwerte & Details" if checked else "▸ Nährwerte & Details")

    def _emit_changed(self, *_args) -> None:
        if not self._suppress_signals:
            self.metadataChanged.emit()

    def load_metadata(self, metadata: dict[str, Any]) -> None:
        """Lädt YAML-Metadaten ins Formular und bewahrt unbekannte Schlüssel verlustfrei."""
        self._suppress_signals = True
        try:
            self._extra_metadata = {}
            low_map: dict[str, Any] = {}
            for k, v in (metadata or {}).items():
                ks = str(k).strip()
                if not ks:
                    continue
                kl = ks.lower()
                if kl in _KNOWN_KEYS_LOWER:
                    low_map[kl] = v
                else:
                    self._extra_metadata[ks] = copy.deepcopy(v)

            self.title_edit.setText(str(low_map.get("title") or "").strip())

            raw_serv = low_map.get("servings")
            serv_val = 0.0
            if isinstance(raw_serv, (int, float)) and not isinstance(raw_serv, bool) and raw_serv > 0:
                serv_val = float(raw_serv)
            elif raw_serv is not None:
                try:
                    serv_val = max(0.0, float(str(raw_serv).strip().replace(",", ".")))
                except ValueError:
                    serv_val = 0.0
            self.servings_spin.setValue(serv_val)

            self.course_combo.setCurrentText(str(low_map.get("course") or "").strip())
            self.prep_time_edit.setText(str(low_map.get("prep time") or low_map.get("prep_time") or "").strip())
            self.cook_time_edit.setText(str(low_map.get("cook time") or low_map.get("cook_time") or "").strip())
            self.rest_time_edit.setText(str(low_map.get("rest time") or low_map.get("rest_time") or "").strip())
            self.tags_edit.setText(format_tags(low_map.get("tags")))

            self.author_edit.setText(str(low_map.get("author") or "").strip())
            self.source_edit.setText(str(low_map.get("source") or "").strip())
            self.yield_edit.setText(str(low_map.get("yield") or "").strip())
            self.calories_edit.setText(str(low_map.get("calories") or "").strip())
            self.protein_edit.setText(str(low_map.get("protein") or "").strip())
            self.carbohydrate_edit.setText(str(low_map.get("carbohydrate") or "").strip())
            self.fat_edit.setText(str(low_map.get("fat") or "").strip())
        finally:
            self._suppress_signals = False

    def to_metadata(self) -> dict[str, Any]:
        """Liefert das vollständige Metadaten-Dict (Formularfelder + erhaltene Extra-Keys)."""
        out: dict[str, Any] = copy.deepcopy(self._extra_metadata)

        def _put(key: str, text: str) -> None:
            clean = text.strip()
            if clean:
                out[key] = clean

        _put("title", self.title_edit.text())
        _put("author", self.author_edit.text())
        _put("source", self.source_edit.text())

        serv = self.servings_spin.value()
        if serv > 0:
            out["servings"] = round(serv) if abs(serv - round(serv)) < 1e-9 else serv

        _put("yield", self.yield_edit.text())
        _put("prep time", self.prep_time_edit.text())
        _put("cook time", self.cook_time_edit.text())
        _put("rest time", self.rest_time_edit.text())
        _put("course", self.course_combo.currentText())
        _put("calories", self.calories_edit.text())
        _put("protein", self.protein_edit.text())
        _put("carbohydrate", self.carbohydrate_edit.text())
        _put("fat", self.fat_edit.text())

        tags_str = format_tags(self.tags_edit.text())
        if tags_str:
            out["tags"] = tags_str

        return out

    def set_rest_time(self, rest_time: str) -> None:
        """Setzt `rest time` im Formular (z. B. aus dem `~Timer`-Dialog bei Tagen)."""
        self.rest_time_edit.setText(rest_time.strip())

    def set_nutrition_values(
        self,
        *,
        calories: str = "",
        protein: str = "",
        carbohydrate: str = "",
        fat: str = "",
    ) -> None:
        """Übernimmt berechnete Nährwerte (z. B. vom Warenkunde-Plugin) ins Formular."""
        self._suppress_signals = True
        try:
            if calories:
                self.calories_edit.setText(calories.strip())
            if protein:
                self.protein_edit.setText(protein.strip())
            if carbohydrate:
                self.carbohydrate_edit.setText(carbohydrate.strip())
            if fat:
                self.fat_edit.setText(fat.strip())
        finally:
            self._suppress_signals = False
        if not self.btn_toggle_details.isChecked():
            self.btn_toggle_details.setChecked(True)
        self.metadataChanged.emit()

    def highlight_field(self, field_name: str) -> None:
        """Fokussiert und hebt ein bestimmtes Formularfeld kurz hervor (Klick auf Kopf-Diagnose)."""
        key = (field_name or "").strip().lower()
        widget = self._field_widgets.get(key)
        if widget is None:
            return
        if widget.parent() is self.details_widget and not self.btn_toggle_details.isChecked():
            self.btn_toggle_details.setChecked(True)
        widget.setFocus()
        orig_style = widget.styleSheet()
        widget.setStyleSheet(f"border: 2px solid {self._theme.spellcheck_fg};")
        QTimer.singleShot(1400, lambda w=widget, s=orig_style: w.setStyleSheet(s))
