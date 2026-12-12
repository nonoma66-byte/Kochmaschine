"""
Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang (.taxo) & Cooklang (.cook).

Nutzt die einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) und rendert
das Ergebnis über Jinja2-Templates aus `assets/import_templates/` (inkl. Benutzer-Overrides
in `%APPDATA%\\SchreibmaschinePY\\import_templates\\`) direkt zu sauberem Djot.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.import_pipeline import (
    ImportPipelineError,
    WarenkundeIndex,
    enrich_cooklang_with_warenkunde,
    extract_cooklang_json,
    extract_taxolang_json,
    get_user_import_templates_dir,
    list_import_templates,
    prepare_taxolang_context,
    render_import_template,
    resolve_import_binary,
    scale_cooklang_recipe,
)
from core.themes import BUILTIN_THEMES, Theme


class FachImportDialog(QDialog):
    """Import-Dialog für strukturierte Fachdaten (.taxo / .cook) über JSON + Jinja2 -> Djot."""

    def __init__(self, parent=None, *, initial_dir: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Fachdaten importieren (TaxoLang / Cooklang → Djot)")
        self.resize(740, 620)
        self._initial_dir = Path(initial_dir) if initial_dir else Path.home()
        self._loading = False
        self._last_json: dict[str, Any] | None = None
        self.result_djot: str = ""
        self.insert_mode: str = "cursor"  # "cursor" | "new_doc"

        self._build_ui()
        self._apply_theme(getattr(parent, "theme", None) or BUILTIN_THEMES["papier"])
        self._refresh_format_state()

    def _apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(f"""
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
            QLineEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 6px;
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{ background-color: {theme.button_hover}; }}
        """)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # --- Quelle & Format ---
        src_box = QGroupBox("1. Quelle & Format")
        src_form = QFormLayout(src_box)

        self.format_combo = QComboBox()
        self.format_combo.addItem("TaxoLang (.taxo)", "taxolang")
        self.format_combo.addItem("Cooklang (.cook)", "cooklang")
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        src_form.addRow("Format:", self.format_combo)

        self.binary_status_lbl = QLabel()
        self.binary_status_lbl.setWordWrap(True)
        src_form.addRow("Parser-Binary:", self.binary_status_lbl)

        file_row = QHBoxLayout()
        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("Pfad zu einer .taxo- oder .cook-Datei…")
        btn_file = QPushButton("Durchsuchen…")
        btn_file.clicked.connect(self._pick_source_file)
        file_row.addWidget(self.file_edit, stretch=1)
        file_row.addWidget(btn_file)
        src_form.addRow("Quelldatei:", file_row)

        root.addWidget(src_box)

        # --- TaxoLang-Optionen ---
        self.taxo_box = QGroupBox("2. TaxoLang-Optionen")
        taxo_form = QFormLayout(self.taxo_box)
        prof_row = QHBoxLayout()
        self.profile_edit = QLineEdit()
        self.profile_edit.setPlaceholderText("Optional: .profile.toml (z. B. biologie.profile.toml)")
        btn_prof = QPushButton("Profil wählen…")
        btn_prof.clicked.connect(self._pick_profile_file)
        prof_row.addWidget(self.profile_edit, stretch=1)
        prof_row.addWidget(btn_prof)
        taxo_form.addRow("Fachprofil:", prof_row)
        root.addWidget(self.taxo_box)

        # --- Cooklang-Optionen ---
        self.cook_box = QGroupBox("2. Cooklang-Optionen")
        cook_form = QFormLayout(self.cook_box)

        serv_row = QHBoxLayout()
        self.servings_spin = QDoubleSpinBox()
        self.servings_spin.setRange(0.0, 200.0)
        self.servings_spin.setDecimals(1)
        self.servings_spin.setSingleStep(1.0)
        self.servings_spin.setSpecialValueText("Original übernehmen")
        self.servings_spin.setValue(0.0)
        self.chk_norm_units = QCheckBox("Einheiten vereinheitlichen (tbsp → EL, gramm → g …)")
        self.chk_norm_units.setChecked(True)
        serv_row.addWidget(self.servings_spin)
        serv_row.addWidget(self.chk_norm_units, stretch=1)
        cook_form.addRow("Portionen:", serv_row)

        wk_row = QHBoxLayout()
        self.warenkunde_edit = QLineEdit()
        self.warenkunde_edit.setPlaceholderText("Optional: Warenkunde-JSON-Index für Synonym-Abgleich…")
        btn_wk = QPushButton("Index wählen…")
        btn_wk.clicked.connect(self._pick_warenkunde_file)
        wk_row.addWidget(self.warenkunde_edit, stretch=1)
        wk_row.addWidget(btn_wk)
        cook_form.addRow("Warenkunde-Index:", wk_row)
        root.addWidget(self.cook_box)

        # --- Template & Vorschau ---
        tpl_box = QGroupBox("3. Djot-Vorlage (Jinja2) & Vorschau")
        tpl_vbox = QVBoxLayout(tpl_box)

        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("Vorlage:"))
        self.template_combo = QComboBox()
        tpl_row.addWidget(self.template_combo, stretch=1)
        self.btn_render = QPushButton("Vorschau erzeugen")
        self.btn_render.clicked.connect(self.generate_preview)
        tpl_row.addWidget(self.btn_render)
        tpl_vbox.addLayout(tpl_row)

        user_tpl_hint = QLabel(
            f"Eigene Vorlagen können unter {get_user_import_templates_dir()} abgelegt werden."
        )
        user_tpl_hint.setStyleSheet("font-size: 10.5px; color: gray;")
        user_tpl_hint.setWordWrap(True)
        tpl_vbox.addWidget(user_tpl_hint)

        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setPlaceholderText("Hier erscheint das gerenderte Djot (vor dem Einfügen editierbar)…")
        tpl_vbox.addWidget(self.preview_edit, stretch=1)

        root.addWidget(tpl_box, stretch=1)

        # --- Aktionsleiste ---
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_insert_cursor = QPushButton("Am Cursor einfügen")
        self.btn_insert_cursor.setDefault(True)
        self.btn_insert_cursor.clicked.connect(lambda: self._accept_with_mode("cursor"))
        self.btn_insert_new = QPushButton("Als neues Dokument")
        self.btn_insert_new.clicked.connect(lambda: self._accept_with_mode("new_doc"))
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)

        btn_row.addWidget(self.btn_insert_cursor)
        btn_row.addWidget(self.btn_insert_new)
        btn_row.addWidget(btn_cancel)
        root.addLayout(btn_row)

    @property
    def current_format(self) -> str:
        return str(self.format_combo.currentData() or "taxolang")

    def _on_format_changed(self) -> None:
        if self._loading:
            return
        self._last_json = None
        self._refresh_format_state()

    def _refresh_format_state(self) -> None:
        self._loading = True
        try:
            fmt = self.current_format
            self.taxo_box.setVisible(fmt == "taxolang")
            self.cook_box.setVisible(fmt == "cooklang")

            exe = resolve_import_binary(fmt)
            if exe is not None:
                self.binary_status_lbl.setText(f"✓ Gefunden: {exe}")
                self.binary_status_lbl.setStyleSheet("color: #2E7D32;")
            else:
                expected = "taxolang.exe / taxo.exe" if fmt == "taxolang" else "cook2json.exe"
                self.binary_status_lbl.setText(
                    f"⚠ Nicht gefunden ({expected} in assets/bin/ oder Benutzerverzeichnis ablegen)."
                )
                self.binary_status_lbl.setStyleSheet("color: #B23B3B;")

            self.template_combo.clear()
            for entry in list_import_templates(fmt):
                label = f"{entry.name} (Benutzervorlage)" if entry.is_user_override else entry.name
                self.template_combo.addItem(label, entry.name)
        finally:
            self._loading = False

    def _pick_source_file(self) -> None:
        fmt = self.current_format
        flt = (
            "TaxoLang-Dateien (*.taxo);;Alle Dateien (*.*)"
            if fmt == "taxolang"
            else "Cooklang-Rezepte (*.cook);;Alle Dateien (*.*)"
        )
        chosen, _ = QFileDialog.getOpenFileName(self, "Fachdatei auswählen", str(self._initial_dir), flt)
        if not chosen:
            return
        p = Path(chosen)
        self.file_edit.setText(str(p))
        self._initial_dir = p.parent
        ext = p.suffix.lower()
        if ext == ".taxo" and self.current_format != "taxolang":
            self.format_combo.setCurrentIndex(0)
        elif ext == ".cook" and self.current_format != "cooklang":
            self.format_combo.setCurrentIndex(1)
        self._last_json = None

    def _pick_profile_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "TaxoLang-Profil auswählen",
            str(self._initial_dir),
            "TOML-Profile (*.toml);;Alle Dateien (*.*)",
        )
        if chosen:
            self.profile_edit.setText(chosen)

    def _pick_warenkunde_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Warenkunde-JSON-Index auswählen",
            str(self._initial_dir),
            "JSON-Dateien (*.json);;Alle Dateien (*.*)",
        )
        if chosen:
            self.warenkunde_edit.setText(chosen)

    def generate_preview(self) -> bool:
        """Führt Extraktion, Aufbereitung und Jinja2-Rendering aus und füllt die Vorschau."""
        src_text = self.file_edit.text().strip()
        if not src_text:
            QMessageBox.information(self, "Datei fehlt", "Bitte zuerst eine .taxo- oder .cook-Datei auswählen.")
            return False

        tpl_name = str(self.template_combo.currentData() or "").strip()
        if not tpl_name:
            QMessageBox.warning(self, "Vorlage fehlt", "Keine Jinja2-Importvorlage für dieses Format gefunden.")
            return False

        fmt = self.current_format
        src_path = Path(src_text)
        try:
            if fmt == "taxolang":
                prof_str = self.profile_edit.text().strip()
                prof_path = Path(prof_str) if prof_str else None
                raw_json = extract_taxolang_json(src_path, profile_path=prof_path)
                context = prepare_taxolang_context(raw_json, source_name=src_path.name)
            else:
                raw_json = extract_cooklang_json(src_path)
                target_serv = self.servings_spin.value() if self.servings_spin.value() > 0 else None
                context = scale_cooklang_recipe(
                    raw_json,
                    target_servings=target_serv,
                    normalize_units=self.chk_norm_units.isChecked(),
                    source_name=src_path.name,
                )
                wk_str = self.warenkunde_edit.text().strip()
                if wk_str:
                    wk_idx = WarenkundeIndex.from_json_file(Path(wk_str))
                    context = enrich_cooklang_with_warenkunde(context, wk_idx)

            rendered = render_import_template(fmt, tpl_name, context)
        except ImportPipelineError as exc:
            QMessageBox.warning(self, "Fach-Import fehlgeschlagen", str(exc))
            return False

        self._last_json = raw_json
        self.preview_edit.setPlainText(rendered)
        return True

    def _accept_with_mode(self, mode: str) -> None:
        if not self.preview_edit.toPlainText().strip():
            if not self.generate_preview():
                return
        self.result_djot = self.preview_edit.toPlainText().strip() + "\n"
        self.insert_mode = mode
        self.accept()
