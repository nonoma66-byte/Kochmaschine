"""PySide6-Dialoge für das Web- & Freitext-Importer-Plugin (Spec 004)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    CooklangParseError,
    EntitySpan,
    ImportResult,
    cleanup_cook_source,
    import_auto,
    import_from_html,
    lint_cook_syntax,
    parse_recipe_text,
)
from ui.cook_highlighter import CooklangHighlighter

from .fetcher import FetchError, download_cover_image, fetch_url_html
from .gliner_bridge import RECIPE_GLINER_LABELS, GLiNERBridge


def slugify_recipe_filename(title: str) -> str:
    """Erzeugt einen sauberen, dateisystemfreundlichen Dateinamen (ohne `.cook`)."""
    clean = (title or "Importiertes_Rezept").strip()
    repl = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"}
    for src, dst in repl.items():
        clean = clean.replace(src, dst)
    clean = re.sub(r"[^A-Za-z0-9 _-]+", "", clean)
    clean = re.sub(r"\s+", "_", clean).strip("_.- ")
    return clean[:80] or "Importiertes_Rezept"


class ImporterSettingsDialog(QDialog):
    """Konfiguration für optionales geteiltes GLiNER-Modell & Auto-Unload."""

    def __init__(
        self,
        bridge: GLiNERBridge,
        config: dict[str, Any],
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Importer-Einstellungen (Optionales GLiNER)")
        self.resize(540, 260)
        self._bridge = bridge
        self._config = dict(config)

        root = QVBoxLayout(self)
        form = QFormLayout()

        # Modellordner
        m_row = QHBoxLayout()
        self.model_dir_edit = QLineEdit(str(config.get("gliner_model_dir") or ""))
        self.model_dir_edit.setPlaceholderText("Automatisch (Maschine / SchreibmaschinePY / HF-Cache)")
        btn_m = QPushButton("Durchsuchen…")
        btn_m.clicked.connect(self._browse_model_dir)
        m_row.addWidget(self.model_dir_edit, stretch=1)
        m_row.addWidget(btn_m)
        form.addRow("GLiNER-Modellordner:", m_row)

        # Sidecar-Pfad
        s_row = QHBoxLayout()
        self.sidecar_edit = QLineEdit(str(config.get("gliner_sidecar_path") or ""))
        self.sidecar_edit.setPlaceholderText("Automatisch (geteilter text-core-sidecar)")
        btn_s = QPushButton("Durchsuchen…")
        btn_s.clicked.connect(self._browse_sidecar)
        s_row.addWidget(self.sidecar_edit, stretch=1)
        s_row.addWidget(btn_s)
        form.addRow("Sidecar-Programm:", s_row)

        # Auto-Unload
        self.unload_spin = QDoubleSpinBox()
        self.unload_spin.setRange(0.0, 3600.0)
        self.unload_spin.setDecimals(0)
        self.unload_spin.setSuffix(" s")
        self.unload_spin.setValue(float(config.get("gliner_idle_unload_seconds", 180.0)))
        self.unload_spin.setToolTip("Entlädt das Modell nach Inaktivität automatisch (0 = nie).")
        form.addRow("Auto-Unload nach:", self.unload_spin)

        root.addLayout(form)

        # Live-Status
        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        root.addWidget(self.status_lbl)
        self._refresh_status()

        btn_row = QHBoxLayout()
        btn_probe = QPushButton("Erkennung prüfen")
        btn_probe.clicked.connect(self._probe)
        btn_row.addWidget(btn_probe)
        btn_row.addStretch()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        btn_row.addWidget(buttons)
        root.addLayout(btn_row)

    def _browse_model_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "GLiNER-Modellordner auswählen", self.model_dir_edit.text() or str(Path.home())
        )
        if chosen:
            self.model_dir_edit.setText(chosen)

    def _browse_sidecar(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "text-core-sidecar auswählen", self.sidecar_edit.text() or str(Path.home())
        )
        if chosen:
            self.sidecar_edit.setText(chosen)

    def _refresh_status(self) -> None:
        disc = self._bridge.discover(force_refresh=True)
        if disc.available:
            self.status_lbl.setText(f"✓ <b>GLiNER bereit</b> ({disc.backend}): {disc.model_dir}")
        else:
            self.status_lbl.setText(f"ℹ {disc.reason}")

    def _probe(self) -> None:
        self._bridge.configure(
            custom_model_dir=self.model_dir_edit.text().strip(),
            custom_sidecar_path=self.sidecar_edit.text().strip(),
            idle_unload_seconds=self.unload_spin.value(),
        )
        self._refresh_status()

    def updated_config(self) -> dict[str, Any]:
        cfg = dict(self._config)
        cfg["gliner_model_dir"] = self.model_dir_edit.text().strip()
        cfg["gliner_sidecar_path"] = self.sidecar_edit.text().strip()
        cfg["gliner_idle_unload_seconds"] = float(self.unload_spin.value())
        return cfg


class RecipeImportDialog(QDialog):
    """Interaktiver Import-Dialog (Web-URL / Zwischenablage & Freitext / Datei) mit Live-Diagnose."""

    def __init__(
        self,
        controller,
        *,
        recipes_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.recipes_dir = Path(recipes_dir).resolve() if recipes_dir else None
        self._last_result: ImportResult | None = None
        self._filename_manually_edited = False
        self._diag_timer = QTimer(self)
        self._diag_timer.setSingleShot(True)
        self._diag_timer.setInterval(260)
        self._diag_timer.timeout.connect(self._update_live_diagnostics)

        self.saved_path: Path | None = None
        self.applied_to_editor: bool = False

        self.setWindowTitle("Rezept importieren (Web / Datei / Freitext)")
        self.resize(860, 680)
        self._build_ui()
        self._refresh_gliner_status()
        self._populate_target_folders()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        # Obere Statuszeile: optionales GLiNER
        gl_row = QHBoxLayout()
        self.gliner_status_lbl = QLabel("")
        self.gliner_status_lbl.setWordWrap(True)
        gl_row.addWidget(self.gliner_status_lbl, stretch=1)

        self.chk_use_gliner = QCheckBox("GLiNER-Turbo nutzen")
        self.chk_use_gliner.setChecked(False)
        gl_row.addWidget(self.chk_use_gliner)

        self.btn_gliner_cfg = QPushButton("⚙ GLiNER…")
        self.btn_gliner_cfg.clicked.connect(self._open_settings)
        gl_row.addWidget(self.btn_gliner_cfg)
        root.addLayout(gl_row)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # Eingabe-Tabs
        self.tabs = QTabWidget()

        # Tab 1: Web-URL (asynchron, opt-in)
        tab_url = QWidget()
        u_lay = QVBoxLayout(tab_url)
        u_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://beispiel.de/rezept-linsensuppe")
        self.btn_fetch_url = QPushButton("Laden & Umwandeln")
        self.btn_fetch_url.clicked.connect(self._on_fetch_url)
        u_row.addWidget(self.url_edit, stretch=1)
        u_row.addWidget(self.btn_fetch_url)
        u_lay.addLayout(u_row)

        self.chk_download_cover = QCheckBox(
            "Titelbild herunterladen (opt-in, skaliert als Rezeptname.jpg)"
        )
        self.chk_download_cover.setChecked(False)
        u_lay.addWidget(self.chk_download_cover)

        self.url_hint_lbl = QLabel(
            "Hinweis: Netzwerkabruf erfolgt erst nach Klick. Bei Bot-Schutz (HTTP 403) "
            "einfach den Seitenquelltext oder Rezepttext im zweiten Tab einfügen."
        )
        self.url_hint_lbl.setWordWrap(True)
        self.url_hint_lbl.setStyleSheet("font-size: 11px; opacity: 0.8;")
        u_lay.addWidget(self.url_hint_lbl)
        u_lay.addStretch()
        self.tabs.addTab(tab_url, "Web-URL")

        # Tab 2: Zwischenablage / HTML / Freitext (100 % offline)
        tab_text = QWidget()
        t_lay = QVBoxLayout(tab_text)
        self.raw_text_edit = QPlainTextEdit()
        self.raw_text_edit.setPlaceholderText(
            "Rezept-Freitext, HTML-Quelltext (mit JSON-LD) oder JSON hier einfügen…"
        )
        t_lay.addWidget(self.raw_text_edit, stretch=1)
        t_btns = QHBoxLayout()
        self.btn_paste_clipboard = QPushButton("Aus Zwischenablage einfügen")
        self.btn_paste_clipboard.clicked.connect(self._on_paste_clipboard)
        self.btn_convert_text = QPushButton("Analysieren & Umwandeln")
        self.btn_convert_text.clicked.connect(self._on_convert_text)
        t_btns.addWidget(self.btn_paste_clipboard)
        t_btns.addStretch()
        t_btns.addWidget(self.btn_convert_text)
        t_lay.addLayout(t_btns)
        self.tabs.addTab(tab_text, "Zwischenablage / Freitext / HTML")

        # Tab 3: Datei-Import (.json / .html / .txt)
        tab_file = QWidget()
        f_lay = QVBoxLayout(tab_file)
        f_row = QHBoxLayout()
        self.file_path_edit = QLineEdit()
        self.file_path_edit.setPlaceholderText("Lokale .json-, .html- oder .txt-Datei wählen…")
        self.btn_browse_file = QPushButton("Datei wählen…")
        self.btn_browse_file.clicked.connect(self._on_browse_file)
        self.btn_convert_file = QPushButton("Datei umwandeln")
        self.btn_convert_file.clicked.connect(self._on_convert_file)
        f_row.addWidget(self.file_path_edit, stretch=1)
        f_row.addWidget(self.btn_browse_file)
        f_row.addWidget(self.btn_convert_file)
        f_lay.addLayout(f_row)
        f_lay.addWidget(
            QLabel("Unterstützt Schema.org JSON-LD, Tandoor-, Mealie-Exporte, HTML und Klartext.")
        )
        f_lay.addStretch()
        self.tabs.addTab(tab_file, "Datei (.json / .html / .txt)")

        splitter.addWidget(self.tabs)

        # Vorschau + Live-Diagnose
        prev_box = QWidget()
        p_lay = QVBoxLayout(prev_box)
        p_lay.setContentsMargins(0, 4, 0, 0)
        p_head = QHBoxLayout()
        self.preview_summary_lbl = QLabel("<b>Cooklang-Vorschau</b>")
        p_head.addWidget(self.preview_summary_lbl, stretch=1)
        self.btn_cleanup = QPushButton("✨ Bereinigen")
        self.btn_cleanup.clicked.connect(self._on_cleanup_preview)
        p_head.addWidget(self.btn_cleanup)
        p_lay.addLayout(p_head)

        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setPlaceholderText("Hier erscheint das umgewandelte .cook-Rezept zur Kontrolle…")
        theme = getattr(self.controller.ctx.window, "theme", None)
        self._highlighter = CooklangHighlighter(self.preview_edit.document(), theme=theme)
        self.preview_edit.textChanged.connect(lambda: self._diag_timer.start())
        p_lay.addWidget(self.preview_edit, stretch=1)

        self.diag_status_lbl = QLabel("Keine Vorschau geladen.")
        self.diag_status_lbl.setWordWrap(True)
        p_lay.addWidget(self.diag_status_lbl)

        self.diag_list = QListWidget()
        self.diag_list.setMaximumHeight(95)
        self.diag_list.hide()
        p_lay.addWidget(self.diag_list)

        splitter.addWidget(prev_box)
        splitter.setSizes([215, 360])
        root.addWidget(splitter, stretch=1)

        # Speicherziel
        save_row = QHBoxLayout()
        save_row.addWidget(QLabel("Zielordner:"))
        self.folder_combo = QComboBox()
        self.folder_combo.setMinimumWidth(180)
        save_row.addWidget(self.folder_combo)

        save_row.addWidget(QLabel("Dateiname:"))
        self.filename_edit = QLineEdit()
        self.filename_edit.setPlaceholderText("Rezeptname")
        self.filename_edit.textEdited.connect(self._on_filename_edited)
        save_row.addWidget(self.filename_edit, stretch=1)
        save_row.addWidget(QLabel(".cook"))
        root.addLayout(save_row)

        # Fußzeilen-Buttons
        foot = QHBoxLayout()
        self.btn_save_open = QPushButton("Speichern & öffnen")
        self.btn_save_open.clicked.connect(self._on_save_and_open)
        self.btn_apply_editor = QPushButton("In aktuellen Editor übernehmen")
        self.btn_apply_editor.clicked.connect(self._on_apply_to_editor)
        self.btn_close = QPushButton("Schließen")
        self.btn_close.clicked.connect(self.reject)
        foot.addStretch()
        foot.addWidget(self.btn_apply_editor)
        foot.addWidget(self.btn_save_open)
        foot.addWidget(self.btn_close)
        root.addLayout(foot)

    # ------------------------------------------------------------------
    # Hilfsfunktionen
    # ------------------------------------------------------------------
    def _on_filename_edited(self, _text: str) -> None:
        self._filename_manually_edited = True

    def _refresh_gliner_status(self) -> None:
        disc = self.controller.bridge.discover()
        if disc.available:
            self.gliner_status_lbl.setText(f"✓ GLiNER bereit ({disc.backend}: {disc.source})")
            self.chk_use_gliner.setEnabled(True)
        else:
            self.gliner_status_lbl.setText(f"Regel-Modus aktiv ({disc.reason})")
            self.chk_use_gliner.setChecked(False)
            self.chk_use_gliner.setEnabled(False)

    def _open_settings(self) -> None:
        self.controller.open_settings_dialog(parent=self)
        self._refresh_gliner_status()

    def _populate_target_folders(self) -> None:
        self.folder_combo.clear()
        if self.recipes_dir is None or not self.recipes_dir.is_dir():
            self.folder_combo.addItem("(Speicherort beim Speichern wählen)", None)
            return
        self.folder_combo.addItem(f"{self.recipes_dir.name}/", self.recipes_dir)
        for sub in sorted(self.recipes_dir.rglob("*")):
            if not sub.is_dir():
                continue
            rel_parts = sub.relative_to(self.recipes_dir).parts
            if any(p.startswith(".") or p.lower() == "config" for p in rel_parts):
                continue
            self.folder_combo.addItem("/".join(rel_parts), sub)

    def _maybe_predict_entities(self, raw_text: str) -> list[EntitySpan] | None:
        if not self.chk_use_gliner.isChecked():
            return None
        spans = self.controller.bridge.predict_entities(raw_text, RECIPE_GLINER_LABELS)
        return spans or None

    def _apply_import_result(self, result: ImportResult) -> None:
        self._last_result = result
        self.preview_edit.setPlainText(result.cook_text)
        if not self._filename_manually_edited:
            self.filename_edit.setText(slugify_recipe_filename(result.data.title))

        info_parts = [f"Format: <b>{result.data.format_detected or 'unbekannt'}</b>"]
        if result.matched_ingredients:
            info_parts.append(f"{len(result.matched_ingredients)} zugeordnet")
        if result.unmatched_ingredients:
            info_parts.append(f"{len(result.unmatched_ingredients)} in Vorbereitung")
        if result.used_entities:
            info_parts.append("GLiNER-Turbo aktiv")
        self.preview_summary_lbl.setText(" · ".join(info_parts))
        self._update_live_diagnostics()

    def _update_live_diagnostics(self) -> None:
        text = self.preview_edit.toPlainText()
        if not text.strip():
            self.diag_status_lbl.setText("Keine Vorschau geladen.")
            self.diag_list.hide()
            return

        messages: list[str] = []
        if self._last_result and self._last_result.warnings:
            messages.extend(f"ℹ {w}" for w in self._last_result.warnings)

        try:
            recipe = parse_recipe_text(text)
            for diag in recipe.diagnostics:
                prefix = "✖" if diag.severity == "error" else "⚠"
                messages.append(f"{prefix} Zeile {diag.line}: {diag.message}")
        except (CooklangParseError, OSError, RuntimeError, ValueError) as exc:
            for diag in lint_cook_syntax(text):
                prefix = "✖" if diag.severity == "error" else "⚠"
                messages.append(f"{prefix} Zeile {diag.line}: {diag.message}")
            if not messages:
                messages.append(f"✖ Parser-Fehler: {exc}")

        self.diag_list.clear()
        if messages:
            self.diag_status_lbl.setText(f"{len(messages)} Hinweis(e) / Diagnose(n) gefunden.")
            for msg in messages:
                self.diag_list.addItem(msg)
            self.diag_list.show()
        else:
            self.diag_status_lbl.setText("✓ Regelkonform (0 Fehler, 0 Warnungen).")
            self.diag_list.hide()

    # ------------------------------------------------------------------
    # Eingabe-Aktionen
    # ------------------------------------------------------------------
    def _on_paste_clipboard(self) -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None:
            self.raw_text_edit.setPlainText(cb.text())

    def convert_raw_text(
        self,
        raw_text: str,
        *,
        source_url: str = "",
        filename: str = "",
        use_gliner: bool | None = None,
    ) -> ImportResult:
        """Öffentliche Konvertierungs-API (auch direkt von Tests nutzbar)."""
        entities: list[EntitySpan] | None = None
        if use_gliner if use_gliner is not None else self.chk_use_gliner.isChecked():
            entities = self.controller.bridge.predict_entities(raw_text, RECIPE_GLINER_LABELS) or None
        res = import_auto(raw_text, source_url=source_url, filename=filename, entities=entities)
        self._apply_import_result(res)
        return res

    def _on_convert_text(self) -> None:
        raw = self.raw_text_edit.toPlainText()
        if not raw.strip():
            QMessageBox.information(self, "Leere Eingabe", "Bitte Rezepttext, HTML oder JSON einfügen.")
            return
        try:
            self.convert_raw_text(raw)
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Import-Fehler", str(exc))

    def _on_browse_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Rezeptdatei auswählen",
            str(self.recipes_dir or Path.home()),
            "Rezepte (*.json *.html *.htm *.txt);;Alle Dateien (*.*)",
        )
        if chosen:
            self.file_path_edit.setText(chosen)

    def _on_convert_file(self) -> None:
        path_str = self.file_path_edit.text().strip()
        if not path_str:
            self._on_browse_file()
            path_str = self.file_path_edit.text().strip()
        if not path_str:
            return
        fpath = Path(path_str)
        if not fpath.is_file():
            QMessageBox.warning(self, "Datei fehlt", f"Datei nicht gefunden: {fpath}")
            return
        try:
            raw = fpath.read_text(encoding="utf-8", errors="replace")
            self.convert_raw_text(raw, filename=fpath.name)
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Import-Fehler", str(exc))

    def _on_fetch_url(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.information(self, "URL fehlt", "Bitte eine Rezept-URL eingeben.")
            return
        self.btn_fetch_url.setEnabled(False)
        self.diag_status_lbl.setText("Lade Webseite im Hintergrund…")
        use_gl = self.chk_use_gliner.isChecked()

        def _worker() -> ImportResult:
            html_text, final_url = fetch_url_html(url)
            ents = (
                self.controller.bridge.predict_entities(html_text, RECIPE_GLINER_LABELS)
                if use_gl
                else None
            )
            return import_from_html(html_text, source_url=final_url, entities=ents or None)

        def _done(result: ImportResult) -> None:
            self.btn_fetch_url.setEnabled(True)
            self._apply_import_result(result)

        def _err(err_msg: str) -> None:
            self.btn_fetch_url.setEnabled(True)
            self.diag_status_lbl.setText(f"✖ {err_msg}")
            QMessageBox.warning(self, "URL-Import fehlgeschlagen", err_msg)

        self.controller.ctx.run_background(_worker, on_done=_done, on_error=_err)

    def _on_cleanup_preview(self) -> None:
        cur = self.preview_edit.toPlainText()
        if not cur.strip():
            return
        cleaned, changes = cleanup_cook_source(cur)
        self.preview_edit.setPlainText(cleaned)
        if changes:
            self.diag_status_lbl.setText(f"✨ {len(changes)} Bereinigung(en) angewendet.")
        self._update_live_diagnostics()

    # ------------------------------------------------------------------
    # Speichern / Übernehmen
    # ------------------------------------------------------------------
    def _resolve_target_cook_path(self) -> Path | None:
        stem = slugify_recipe_filename(self.filename_edit.text() or "Importiertes_Rezept")
        folder = self.folder_combo.currentData()
        if isinstance(folder, Path) and folder.is_dir():
            return (folder / f"{stem}.cook").resolve()
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            "Importiertes Rezept speichern",
            str(Path.home() / f"{stem}.cook"),
            "Cooklang-Rezept (*.cook)",
        )
        return Path(chosen).resolve() if chosen else None

    def _on_save_and_open(self) -> None:
        cook_text = self.preview_edit.toPlainText().strip()
        if not cook_text:
            QMessageBox.information(self, "Leere Vorschau", "Bitte zuerst ein Rezept umwandeln.")
            return
        target = self._resolve_target_cook_path()
        if target is None:
            return
        if target.exists():
            ans = QMessageBox.question(
                self,
                "Datei existiert bereits",
                f"„{target.name}“ überschreiben?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(cook_text + "\n", encoding="utf-8")
        self.saved_path = target

        # Optionales Titelbild (strikt opt-in)
        img_url = self._last_result.data.image_url if self._last_result else ""
        if self.chk_download_cover.isChecked() and img_url:
            def _dl() -> Path:
                return download_cover_image(img_url, target)

            def _dl_done(saved_img: Path) -> None:
                self.controller.ctx.show_status(f"Titelbild gespeichert: {saved_img.name}")
                if hasattr(self.controller.ctx.window, "open_file"):
                    self.controller.ctx.window.open_file(target)

            def _dl_err(msg: str) -> None:
                self.controller.ctx.show_status(f"Titelbild übersprungen: {msg}")
                if hasattr(self.controller.ctx.window, "open_file"):
                    self.controller.ctx.window.open_file(target)

            self.controller.ctx.run_background(_dl, on_done=_dl_done, on_error=_dl_err)
        else:
            win = self.controller.ctx.window
            if hasattr(win, "open_file"):
                win.open_file(target)
            tree = getattr(win, "recipe_tree", None)
            if tree is not None and hasattr(tree, "refresh"):
                tree.refresh()
            self.controller.ctx.show_status(f"Importiert: {target.name}")

        self.accept()

    def _on_apply_to_editor(self) -> None:
        cook_text = self.preview_edit.toPlainText().strip()
        if not cook_text:
            QMessageBox.information(self, "Leere Vorschau", "Bitte zuerst ein Rezept umwandeln.")
            return
        self.controller.apply_source_to_editor(cook_text + "\n")
        self.applied_to_editor = True
        self.accept()


class SuggestMarkupDialog(QDialog):
    """Vorschau-Dialog für den Editor-Assistenten (*Fehlende #Utensilien & ~Timer*)."""

    def __init__(
        self,
        original_source: str,
        suggested_source: str,
        descriptions: list[str],
        *,
        theme=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Vorschläge: #Utensilien & ~Timer")
        self.resize(680, 480)
        self.suggested_source = suggested_source

        root = QVBoxLayout(self)
        root.addWidget(QLabel(f"<b>{len(descriptions)} Vorschlag/Vorschläge gefunden:</b>"))

        lst = QListWidget()
        lst.setMaximumHeight(130)
        for d in descriptions:
            lst.addItem(d)
        root.addWidget(lst)

        root.addWidget(QLabel("Vorschau nach Übernahme:"))
        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setPlainText(suggested_source)
        self._highlighter = CooklangHighlighter(self.preview_edit.document(), theme=theme)
        root.addWidget(self.preview_edit, stretch=1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel
        )
        btn_apply = buttons.button(QDialogButtonBox.StandardButton.Apply)
        if btn_apply is not None:
            btn_apply.setText("Übernehmen")
            btn_apply.clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)


__all__ = [
    "FetchError",
    "ImporterSettingsDialog",
    "RecipeImportDialog",
    "SuggestMarkupDialog",
    "slugify_recipe_filename",
]
