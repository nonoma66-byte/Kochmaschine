"""
Wiederverwendbares Qt-Formular-Widget für Typst-`@param`-Vorlagenfelder (`ui/typst_params_widget.py`).

Vollständig entkoppelt von Buch- und Projektlogik — direkt wiederverwendbar in
SchreibmaschinePY, Kochmaschine (Etiketten-/Rezeptdruck) und TaxoLang-Editor (Steckbriefe).

API (Spec 004, AP 2):
- `load_template(path_or_source, *, metadata=None, initial_values=None) -> list[TypstParam]`
- `get_values() -> dict[str, str]`
- `set_values(values: dict[str, Any]) -> None`
- `reset_defaults(*, metadata=None) -> None`
- `has_params() -> bool`
- Signal `valuesChanged(dict)`
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.typst_params import (
    TypstParam,
    group_typst_params,
    parse_typst_params,
    parse_typst_params_from_text,
)


class TypstParamsWidget(QWidget):
    """Generiert aus Typst-`@param`-Kommentaren automatisch ein gruppiertes Qt-Formular."""

    valuesChanged = Signal(dict)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._loading: bool = False
        self._params: list[TypstParam] = []
        self._widgets: dict[str, tuple[TypstParam, QWidget]] = {}
        self._last_metadata: dict[str, str] = {}

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(6)

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def params(self) -> list[TypstParam]:
        return list(self._params)

    @property
    def param_widgets(self) -> dict[str, tuple[TypstParam, QWidget]]:
        return self._widgets

    def has_params(self) -> bool:
        return bool(self._widgets)

    # ------------------------------------------------------------------
    # Laden, Auslesen, Setzen, Zurücksetzen
    # ------------------------------------------------------------------
    def clear(self) -> None:
        self._clear_layout(self._root_layout)
        self._params = []
        self._widgets = {}

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget is not None:
                widget.deleteLater()
            elif child_layout is not None:
                self._clear_layout(child_layout)

    def load_template(
        self,
        path_or_source: Path | str,
        *,
        metadata: dict[str, str] | None = None,
        initial_values: dict[str, Any] | None = None,
    ) -> list[TypstParam]:
        """Lädt `@param`-Felder aus einer `.typ`-Datei oder direktem Typst-Quelltext."""
        self._loading = True
        try:
            self.clear()
            self._last_metadata = dict(metadata or {})

            if isinstance(path_or_source, Path):
                params = parse_typst_params(path_or_source)
            else:
                raw = str(path_or_source or "")
                if not raw.strip():
                    params = []
                elif "\n" not in raw and Path(raw).is_file():
                    params = parse_typst_params(raw)
                elif "\n" in raw or "@param" in raw:
                    params = parse_typst_params_from_text(raw)
                else:
                    params = parse_typst_params(raw)

            self._params = list(params)
            if not params:
                return []

            grouped = group_typst_params(params, default_group="")
            show_group_headers = len(grouped) > 1 or any(grp for grp, _ in grouped)

            for grp_name, grp_params in grouped:
                if show_group_headers and grp_name:
                    grp_lbl = QLabel(grp_name)
                    grp_lbl.setStyleSheet("font-weight: bold; font-size: 11px; margin-top: 4px;")
                    self._root_layout.addWidget(grp_lbl)

                form = QFormLayout()
                form.setContentsMargins(0, 0, 0, 0)
                form.setSpacing(6)
                for param in grp_params:
                    init_val = param.resolve_initial_value(self._last_metadata)
                    if initial_values and param.key in initial_values:
                        init_val = str(initial_values[param.key])
                    widget = self._create_param_widget(param, init_val)
                    if param.param_type == "bool":
                        form.addRow("", widget)
                    else:
                        form.addRow(f"{param.label}:", widget)
                    self._widgets[param.key] = (param, widget)
                self._root_layout.addLayout(form)

            return list(self._params)
        finally:
            self._loading = False

    def _create_param_widget(self, param: TypstParam, initial_val: str) -> QWidget:
        if param.param_type == "bool":
            w: QWidget = QCheckBox(param.label)
            w.setChecked(param.format_typst_input(initial_val) == "true")
            w.toggled.connect(self._on_widget_changed)
        elif param.param_type == "int":
            w = QSpinBox()
            lo = int(param.min_value) if param.min_value is not None else -999999
            hi = int(param.max_value) if param.max_value is not None else 999999
            w.setRange(lo, hi)
            try:
                val = int(float(initial_val)) if initial_val.strip() else param.default_as_int()
            except ValueError:
                val = param.default_as_int()
            w.setValue(max(lo, min(hi, val)))
            w.valueChanged.connect(self._on_widget_changed)
        elif param.param_type == "float":
            w = QDoubleSpinBox()
            lo_f = float(param.min_value) if param.min_value is not None else -999999.0
            hi_f = float(param.max_value) if param.max_value is not None else 999999.0
            w.setRange(lo_f, hi_f)
            w.setDecimals(2)
            w.setSingleStep(0.5)
            try:
                val_f = float(initial_val) if initial_val.strip() else param.default_as_float()
            except ValueError:
                val_f = param.default_as_float()
            w.setValue(max(lo_f, min(hi_f, val_f)))
            w.valueChanged.connect(self._on_widget_changed)
        elif param.param_type == "choice":
            w = QComboBox()
            for ch in param.choices:
                w.addItem(ch, userData=ch)
            idx = w.findData(initial_val)
            w.setCurrentIndex(idx if idx >= 0 else 0)
            w.currentIndexChanged.connect(self._on_widget_changed)
        else:
            w = QLineEdit(initial_val)
            w.textChanged.connect(self._on_widget_changed)

        if param.hint:
            w.setToolTip(param.hint)
        return w

    def _on_widget_changed(self, *_args) -> None:
        if self._loading:
            return
        self.valuesChanged.emit(self.get_values())

    @staticmethod
    def read_widget_value(param: TypstParam, widget: QWidget) -> str:
        if isinstance(widget, QCheckBox):
            return param.format_typst_input(widget.isChecked())
        if isinstance(widget, QSpinBox):
            return param.format_typst_input(widget.value())
        if isinstance(widget, QDoubleSpinBox):
            return param.format_typst_input(widget.value())
        if isinstance(widget, QComboBox):
            return param.format_typst_input(widget.currentData() or widget.currentText())
        if isinstance(widget, QLineEdit):
            return param.format_typst_input(widget.text().strip())
        return param.default

    def get_values(self) -> dict[str, str]:
        """Liefert alle Parameterwerte als Typst-`sys.inputs`-taugliches `dict[str, str]`."""
        return {
            key: self.read_widget_value(param, widget)
            for key, (param, widget) in self._widgets.items()
        }

    def set_values(self, values: dict[str, Any]) -> None:
        """Setzt Parameterwerte programmatisch ohne mehrfache Signal-Schleifen."""
        if not values:
            return
        self._loading = True
        try:
            for key, raw_val in values.items():
                entry = self._widgets.get(str(key))
                if entry is None:
                    continue
                param, widget = entry
                val_str = str(raw_val)
                if isinstance(widget, QCheckBox):
                    widget.setChecked(param.format_typst_input(val_str) == "true")
                elif isinstance(widget, QSpinBox):
                    try:
                        widget.setValue(int(float(val_str)))
                    except ValueError:
                        pass
                elif isinstance(widget, QDoubleSpinBox):
                    try:
                        widget.setValue(float(val_str))
                    except ValueError:
                        pass
                elif isinstance(widget, QComboBox):
                    idx = widget.findData(val_str)
                    if idx >= 0:
                        widget.setCurrentIndex(idx)
                elif isinstance(widget, QLineEdit):
                    widget.setText(val_str)
        finally:
            self._loading = False
        self.valuesChanged.emit(self.get_values())

    def reset_defaults(self, *, metadata: dict[str, str] | None = None) -> None:
        """Setzt alle geladenen Felder auf ihre Standard-/Metadaten-Werte zurück."""
        meta = self._last_metadata if metadata is None else dict(metadata)
        defaults = {
            param.key: param.resolve_initial_value(meta)
            for param in self._params
        }
        self.set_values(defaults)
