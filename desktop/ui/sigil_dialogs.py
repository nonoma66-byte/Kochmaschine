"""Kontextabhängige In-Place-Sigil-Dialoge (Spec 001 §4 – Kapsel-Prinzip).

Erzeugt 100 % CONSTITUTION.md-konforme Cooklang-Syntax für:
- `@Zutat` / Unterrezept (`@./...`) inkl. Plugin-Fußzeilen-Slot (z. B. Spec 003)
- `#Utensil`
- `~Timer` (Sekunden, Minuten, Stunden, Tage → `s`/`min`/`h` oder Fließtext + `rest time`)
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import render_cook_document
from core.themes import BUILTIN_THEMES, Theme

COMMON_UNITS: tuple[str, ...] = (
    "",
    "g",
    "kg",
    "ml",
    "l",
    "EL",
    "TL",
    "Stk.",
    "Prise",
    "Bund",
    "Zehe",
    "Zweig",
    "Tasse",
    "Dose",
    "Scheibe",
    "servings",
)

TIMER_UNITS_DE: tuple[tuple[str, str], ...] = (
    ("s", "Sekunden (s)"),
    ("min", "Minuten (min)"),
    ("h", "Stunden (h)"),
    ("d", "Tage"),
)


def _normalize_qty_for_cooklang(raw: str) -> str:
    """Konvertiert deutsches Komma (`1,5`) in Cooklang-Punkt (`1.5`)."""
    txt = (raw or "").strip()
    return re.sub(r"(\d+),(\d+)", r"\1.\2", txt)


def format_ingredient_sigil(
    *,
    name: str,
    quantity: str = "",
    unit: str = "",
    fixed: bool = False,
    optional: bool = False,
    note: str = "",
    is_subrecipe: bool = False,
) -> str:
    """Erzeugt ein standardkonformes `@Zutat`- oder `@./Unterrezept`-Sigil (CONSTITUTION §3)."""
    clean_name = (name or "").strip()
    if is_subrecipe:
        clean_name = clean_name.replace("\\", "/")
        if clean_name.lower().endswith(".cook"):
            clean_name = clean_name[:-5]
        if not clean_name.startswith("./"):
            clean_name = "./" + clean_name.lstrip("/")
    else:
        clean_name = clean_name.lstrip("@").strip()

    qty = _normalize_qty_for_cooklang(quantity)
    clean_unit = (unit or "").strip()
    if fixed and qty and not qty.startswith("="):
        qty = f"={qty}"
    elif fixed and not qty:
        qty = "="

    inner = ""
    if qty and clean_unit:
        inner = f"{qty}%{clean_unit}"
    elif qty:
        inner = qty
    elif clean_unit:
        inner = f"%{clean_unit}"

    clean_note = (note or "").strip()
    if optional:
        if not clean_note:
            clean_note = "optional"
        elif "optional" not in clean_note.lower():
            clean_note = f"{clean_note}, optional"

    needs_braces = bool(
        inner
        or clean_note
        or is_subrecipe
        or " " in clean_name
        or any(ch in clean_name for ch in ("-", "/", ".", "(", ")"))
    )
    brace_part = f"{{{inner}}}" if needs_braces else ""
    note_part = f"({clean_note})" if clean_note else ""
    return f"@{clean_name}{brace_part}{note_part}"


def format_cookware_sigil(*, name: str, quantity: str = "") -> str:
    """Erzeugt ein standardkonformes `#Utensil{}`-Sigil."""
    clean_name = (name or "").strip().lstrip("#").strip()
    qty = _normalize_qty_for_cooklang(quantity)
    return f"#{clean_name}{{{qty}}}"


def format_timer_result(
    *,
    name: str,
    duration: str,
    unit_key: str,
    days_as_rest_time: bool = False,
) -> tuple[str, str]:
    """Erzeugt `(eingefügter_text, optionales_rest_time)` für den `~Timer`-Dialog."""
    clean_name = (name or "").strip().lstrip("~").strip()
    qty = _normalize_qty_for_cooklang(duration)
    if unit_key == "d":
        try:
            val = float(qty)
        except ValueError:
            val = 1.0
        val_disp = (f"{val:g}").replace(".", ",")
        day_word = "Tag" if abs(val - 1.0) < 1e-6 else "Tage"
        if days_as_rest_time:
            rest_str = f"{val_disp} {day_word}"
            plain = f"{clean_name} ({rest_str})" if clean_name else rest_str
            return plain, rest_str
        hours = val * 24.0
        hours_str = str(round(hours)) if abs(hours - round(hours)) < 1e-6 else f"{hours:.2f}".rstrip("0").rstrip(".")
        return f"~{clean_name}{{{hours_str}%h}}", ""

    unit = unit_key if unit_key in ("s", "min", "h") else "min"
    return f"~{clean_name}{{{qty}%{unit}}}", ""


class IngredientSigilDialog(QDialog):
    """In-Place-Dialog für `@Zutat` und Unterrezepte (`@./...`) inkl. Plugin-Fußzeilen-Slot."""

    def __init__(
        self,
        *,
        initial: dict[str, Any] | None = None,
        recipes_dir: Path | None = None,
        theme: Theme | None = None,
        footer_builders: list[Callable[[IngredientSigilDialog], QWidget | None]] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Zutat / Unterrezept bearbeiten")
        self.setMinimumWidth(440)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._recipes_dir: Path | None = recipes_dir
        self._initial: dict[str, Any] = dict(initial or {})
        self.created_subrecipe_path: Path | None = None
        self.extra_action_result: dict[str, Any] | None = None

        self._build_ui()
        self._populate_initial()
        self._attach_plugin_footer(footer_builders or [])
        self._update_preview()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setSpacing(8)

        # Umschalter: Zutat vs. Unterrezept
        mode_row = QHBoxLayout()
        self.rb_ingredient = QRadioButton("Zutat (@Zutat)")
        self.rb_subrecipe = QRadioButton("Unterrezept (@./…)")
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.rb_ingredient)
        self.mode_group.addButton(self.rb_subrecipe)
        self.rb_ingredient.setChecked(True)
        self.rb_ingredient.toggled.connect(self._on_mode_changed)
        mode_row.addWidget(self.rb_ingredient)
        mode_row.addWidget(self.rb_subrecipe)
        mode_row.addStretch()
        lay.addLayout(mode_row)

        form = QFormLayout()
        form.setSpacing(6)

        # Zutat-Name
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("z. B. Rote Linsen oder Schwarzer Pfeffer")
        self.name_edit.textChanged.connect(self._update_preview)
        self.lbl_name = QLabel("Zutat:")
        form.addRow(self.lbl_name, self.name_edit)

        # Unterrezept-Auswahl + „Grundrezept jetzt anlegen“
        self.subrecipe_row_widget = QWidget()
        sub_row = QHBoxLayout(self.subrecipe_row_widget)
        sub_row.setContentsMargins(0, 0, 0, 0)
        sub_row.setSpacing(4)
        self.subrecipe_combo = QComboBox()
        self.subrecipe_combo.setEditable(True)
        self._load_available_subrecipes()
        self.subrecipe_combo.currentTextChanged.connect(self._update_preview)
        self.btn_create_subrecipe = QPushButton("+ Grundrezept anlegen")
        self.btn_create_subrecipe.setToolTip("Legt eine fehlende Zieldatei im Rezepte-Ordner sofort an")
        self.btn_create_subrecipe.clicked.connect(self._create_missing_subrecipe)
        sub_row.addWidget(self.subrecipe_combo, stretch=1)
        sub_row.addWidget(self.btn_create_subrecipe)
        self.lbl_subrecipe = QLabel("Unterrezept:")
        form.addRow(self.lbl_subrecipe, self.subrecipe_row_widget)

        # Menge & Einheit
        qty_row = QHBoxLayout()
        self.qty_edit = QLineEdit()
        self.qty_edit.setPlaceholderText("z. B. 250 oder 1.5")
        self.qty_edit.textChanged.connect(self._update_preview)
        self.unit_combo = QComboBox()
        self.unit_combo.setEditable(True)
        self.unit_combo.addItems(list(COMMON_UNITS))
        self.unit_combo.currentTextChanged.connect(self._update_preview)
        qty_row.addWidget(self.qty_edit, stretch=1)
        qty_row.addWidget(QLabel("Einheit:"))
        qty_row.addWidget(self.unit_combo, stretch=1)
        form.addRow("Menge:", qty_row)

        # Optionen: Fixiert (=) & Optional ((optional))
        opt_row = QHBoxLayout()
        self.chk_fixed = QCheckBox("Fixierte Menge (=, nicht skalierbar)")
        self.chk_fixed.toggled.connect(self._update_preview)
        self.chk_optional = QCheckBox("Optional")
        self.chk_optional.setToolTip("Schreibt standardkompatibel (optional) als Zubereitungsnotiz")
        self.chk_optional.toggled.connect(self._update_preview)
        opt_row.addWidget(self.chk_fixed)
        opt_row.addWidget(self.chk_optional)
        opt_row.addStretch()
        form.addRow("Optionen:", opt_row)

        # Zubereitungsnotiz
        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("z. B. fein gewürfelt, gewaschen")
        self.note_edit.textChanged.connect(self._update_preview)
        form.addRow("Notiz (…):", self.note_edit)

        lay.addLayout(form)

        # Live-Syntax-Vorschau
        self.preview_lbl = QLabel("")
        self.preview_lbl.setStyleSheet(
            f"background:{self._theme.code_bg};padding:5px 8px;border-radius:4px;"
            "font-family:Cascadia Mono,Consolas,monospace;"
        )
        lay.addWidget(self.preview_lbl)

        # Erweiterungs-Slot (Fußzeile) für Plugins (z. B. Spec 003 Warenkunde & &Ersatz)
        self.plugin_footer_frame = QFrame()
        self.plugin_footer_layout = QHBoxLayout(self.plugin_footer_frame)
        self.plugin_footer_layout.setContentsMargins(0, 4, 0, 0)
        self.plugin_footer_layout.setSpacing(6)
        self.plugin_footer_frame.hide()
        lay.addWidget(self.plugin_footer_frame)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

    def _load_available_subrecipes(self) -> None:
        self.subrecipe_combo.clear()
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            return
        refs: list[str] = []
        for cook_file in sorted(self._recipes_dir.rglob("*.cook")):
            rel = cook_file.relative_to(self._recipes_dir).with_suffix("").as_posix()
            refs.append(f"./{rel}")
        self.subrecipe_combo.addItems(refs)

    def _populate_initial(self) -> None:
        init = self._initial
        is_sub = bool(init.get("is_subrecipe")) or str(init.get("name", "")).startswith("./")
        if is_sub:
            self.rb_subrecipe.setChecked(True)
            ref = str(init.get("name") or "").strip()
            if ref.lower().endswith(".cook"):
                ref = ref[:-5]
            if ref and not ref.startswith("./"):
                ref = f"./{ref}"
            self.subrecipe_combo.setCurrentText(ref)
        else:
            self.rb_ingredient.setChecked(True)
            self.name_edit.setText(str(init.get("name") or "").strip())

        self.qty_edit.setText(str(init.get("quantity") or "").strip())
        self.unit_combo.setCurrentText(str(init.get("unit") or "").strip())
        self.chk_fixed.setChecked(bool(init.get("fixed", False)))

        raw_note = str(init.get("note") or "").strip()
        is_opt = bool(init.get("optional", False))
        if raw_note.lower() == "optional":
            is_opt = True
            raw_note = ""
        elif re.search(r"(?:,\s*|\b)optional\b", raw_note, re.IGNORECASE):
            is_opt = True
            raw_note = re.sub(r"(?:,\s*)?\boptional\b(?:\s*,)?", "", raw_note, flags=re.IGNORECASE).strip(" ,")
        self.chk_optional.setChecked(is_opt)
        self.note_edit.setText(raw_note)
        self._on_mode_changed()

    def _attach_plugin_footer(
        self,
        builders: list[Callable[[IngredientSigilDialog], QWidget | None]],
    ) -> None:
        added = False
        for builder in builders:
            try:
                widget = builder(self)
            except (RuntimeError, TypeError, ValueError, KeyError, AttributeError):
                widget = None
            if widget is not None:
                self.plugin_footer_layout.addWidget(widget)
                added = True
        if added:
            self.plugin_footer_layout.addStretch()
            self.plugin_footer_frame.show()

    def _on_mode_changed(self) -> None:
        is_sub = self.rb_subrecipe.isChecked()
        self.lbl_name.setVisible(not is_sub)
        self.name_edit.setVisible(not is_sub)
        self.lbl_subrecipe.setVisible(is_sub)
        self.subrecipe_row_widget.setVisible(is_sub)
        self._update_preview()

    def current_ingredient_name(self) -> str:
        if self.rb_subrecipe.isChecked():
            return self.subrecipe_combo.currentText().strip()
        return self.name_edit.text().strip()

    def _target_subrecipe_file(self) -> Path | None:
        if self._recipes_dir is None or not self._recipes_dir.is_dir():
            return None
        raw = self.subrecipe_combo.currentText().strip().replace("\\", "/")
        if not raw:
            return None
        rel = raw[2:] if raw.startswith("./") else raw.lstrip("/")
        if not rel.lower().endswith(".cook"):
            rel += ".cook"
        return (self._recipes_dir / rel).resolve()

    def _create_missing_subrecipe(self) -> None:
        target = self._target_subrecipe_file()
        if target is None:
            QMessageBox.information(
                self,
                "Grundrezept anlegen",
                "Bitte zuerst einen Rezepte-Ordner wählen und einen Pfad für das Unterrezept angeben.",
            )
            return
        if target.is_file():
            QMessageBox.information(
                self,
                "Grundrezept existiert bereits",
                f"Die Datei {target.name} existiert bereits.",
            )
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        title = target.stem.replace("_", " ")
        content = render_cook_document(
            {"title": title, "servings": 4, "course": "Grundrezept", "tags": "rezept, grundrezept"},
            "== Zubereitung ==\n\n",
        )
        target.write_text(content, encoding="utf-8")
        self.created_subrecipe_path = target
        cur_txt = self.subrecipe_combo.currentText()
        self._load_available_subrecipes()
        self.subrecipe_combo.setCurrentText(cur_txt)
        self._update_preview()
        QMessageBox.information(
            self,
            "Grundrezept angelegt",
            f"Das Grundrezept wurde unter\n{target}\nangelegt.",
        )

    def _update_preview(self) -> None:
        if self.rb_subrecipe.isChecked():
            target = self._target_subrecipe_file()
            missing = target is not None and not target.is_file()
            self.btn_create_subrecipe.setEnabled(missing)
        self.preview_lbl.setText(self.render_sigil())

    def render_sigil(self) -> str:
        is_sub = self.rb_subrecipe.isChecked()
        name = self.subrecipe_combo.currentText() if is_sub else self.name_edit.text()
        return format_ingredient_sigil(
            name=name,
            quantity=self.qty_edit.text(),
            unit=self.unit_combo.currentText(),
            fixed=self.chk_fixed.isChecked(),
            optional=self.chk_optional.isChecked(),
            note=self.note_edit.text(),
            is_subrecipe=is_sub,
        )

    def _on_accept(self) -> None:
        if not self.current_ingredient_name():
            QMessageBox.warning(self, "Eingabe fehlt", "Bitte gib einen Namen bzw. Unterrezept-Pfad an.")
            return
        self.accept()


class CookwareSigilDialog(QDialog):
    """In-Place-Dialog für `#Utensil{}`."""

    def __init__(
        self,
        *,
        initial: dict[str, Any] | None = None,
        theme: Theme | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Küchenutensil bearbeiten")
        self.setMinimumWidth(360)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        init = dict(initial or {})

        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit(str(init.get("name") or "").strip())
        self.name_edit.setPlaceholderText("z. B. Großer Topf oder Gusseisenpfanne")
        self.name_edit.textChanged.connect(self._update_preview)

        self.qty_edit = QLineEdit(str(init.get("quantity") or "").strip())
        self.qty_edit.setPlaceholderText("optional, z. B. 2")
        self.qty_edit.textChanged.connect(self._update_preview)

        form.addRow("Utensil:", self.name_edit)
        form.addRow("Menge:", self.qty_edit)
        lay.addLayout(form)

        self.preview_lbl = QLabel("")
        self.preview_lbl.setStyleSheet(
            f"background:{self._theme.code_bg};padding:5px 8px;border-radius:4px;"
            "font-family:Cascadia Mono,Consolas,monospace;"
        )
        lay.addWidget(self.preview_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self._update_preview()

    def _update_preview(self) -> None:
        self.preview_lbl.setText(self.render_sigil())

    def render_sigil(self) -> str:
        return format_cookware_sigil(name=self.name_edit.text(), quantity=self.qty_edit.text())

    def _on_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Eingabe fehlt", "Bitte gib den Namen des Utensils an.")
            return
        self.accept()


class TimerSigilDialog(QDialog):
    """In-Place-Dialog für `~Timer{Dauer%Einheit}` mit deutschem Einheiten-Dropdown."""

    def __init__(
        self,
        *,
        initial: dict[str, Any] | None = None,
        theme: Theme | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Timer / Ruhezeit bearbeiten")
        self.setMinimumWidth(400)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        init = dict(initial or {})

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit(str(init.get("name") or "").strip())
        self.name_edit.setPlaceholderText("optional, z. B. Köcheln oder Teigruhe")
        self.name_edit.textChanged.connect(self._update_preview)

        self.duration_edit = QLineEdit(str(init.get("quantity") or "15").strip())
        self.duration_edit.setPlaceholderText("z. B. 20 oder 1,5")
        self.duration_edit.textChanged.connect(self._update_preview)

        self.unit_combo = QComboBox()
        for key, label in TIMER_UNITS_DE:
            self.unit_combo.addItem(label, key)
        self._select_initial_unit(str(init.get("unit") or "min").strip().lower())
        self.unit_combo.currentIndexChanged.connect(self._on_unit_changed)

        form.addRow("Bezeichnung:", self.name_edit)
        form.addRow("Dauer:", self.duration_edit)
        form.addRow("Einheit:", self.unit_combo)
        lay.addLayout(form)

        # Optionen bei Tagen: ×24 h als Timer ODER Fließtext + rest time
        self.days_box = QWidget()
        days_lay = QVBoxLayout(self.days_box)
        days_lay.setContentsMargins(0, 2, 0, 2)
        self.rb_days_hours = QRadioButton("Als Cooklang-Timer (×24 h, z. B. ~Pökeln{48%h})")
        self.rb_days_rest = QRadioButton("Als Fließtext + Ruhezeit (`rest time`) im Rezeptkopf")
        self.rb_days_hours.setChecked(True)
        self.rb_days_hours.toggled.connect(self._update_preview)
        days_lay.addWidget(self.rb_days_hours)
        days_lay.addWidget(self.rb_days_rest)
        lay.addWidget(self.days_box)

        self.preview_lbl = QLabel("")
        self.preview_lbl.setStyleSheet(
            f"background:{self._theme.code_bg};padding:5px 8px;border-radius:4px;"
            "font-family:Cascadia Mono,Consolas,monospace;"
        )
        lay.addWidget(self.preview_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self._on_unit_changed()

    def _select_initial_unit(self, raw_unit: str) -> None:
        mapping = {
            "s": "s",
            "sek": "s",
            "sekunden": "s",
            "min": "min",
            "minuten": "min",
            "h": "h",
            "std": "h",
            "stunden": "h",
            "d": "d",
            "tag": "d",
            "tage": "d",
        }
        key = mapping.get(raw_unit, "min")
        idx = self.unit_combo.findData(key)
        if idx >= 0:
            self.unit_combo.setCurrentIndex(idx)

    def _on_unit_changed(self) -> None:
        is_days = self.unit_combo.currentData() == "d"
        self.days_box.setVisible(is_days)
        self._update_preview()

    def _update_preview(self) -> None:
        sigil, rest_t = self.render_result()
        if rest_t:
            self.preview_lbl.setText(f"{sigil}   (+ rest time: {rest_t})")
        else:
            self.preview_lbl.setText(sigil)

    def render_result(self) -> tuple[str, str]:
        return format_timer_result(
            name=self.name_edit.text(),
            duration=self.duration_edit.text(),
            unit_key=str(self.unit_combo.currentData() or "min"),
            days_as_rest_time=self.rb_days_rest.isChecked(),
        )

    def render_sigil(self) -> str:
        return self.render_result()[0]

    def _on_accept(self) -> None:
        if not self.duration_edit.text().strip():
            QMessageBox.warning(self, "Eingabe fehlt", "Bitte gib eine Dauer an.")
            return
        self.accept()
