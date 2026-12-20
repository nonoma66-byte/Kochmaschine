"""Live-Rezeptvorschau (`RecipePreviewPanel`) mit Skalierung, Nährwert-Leiste, Bildern & Foto-Import."""

from __future__ import annotations

import copy
import html
from pathlib import Path
from urllib.parse import quote, unquote

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    CooklangParseError,
    ParseDiagnostic,
    Recipe,
    find_recipe_images,
    format_quantity,
    format_timer_german,
    import_recipe_image,
    lint_cook_syntax,
    next_step_image_number,
    parse_recipe_text,
    scale_recipe,
)
from core.themes import BUILTIN_THEMES, Theme


def _esc(text: str) -> str:
    return html.escape(text or "")


class RecipePreviewPanel(QWidget):
    """Rechte Seitenleiste: gerenderte Rezeptvorschau, Diagnosen, Portionsskalierung, Nährwerte & Foto-Import."""

    mediaUpdated = Signal(Path)
    diagnosticClicked = Signal(object)  # ParseDiagnostic
    cleanupRequested = Signal()
    scheduleRequested = Signal()
    ingredientClicked = Signal(str)
    sessionSubstitutionsCleared = Signal()

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._recipe_path: Path | None = None
        self._base_recipe: Recipe | None = None
        self._display_recipe: Recipe | None = None
        self._diagnostics: list[ParseDiagnostic] = []
        self._session_substitutions: dict[str, str] = {}
        self._updating_spin: bool = False

        self._build_ui()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Obere Steuerleiste: Portionen + Reset + Foto-Import + Syntax-Badge
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(6)

        ctrl_row.addWidget(QLabel("Portionen:"))
        self.servings_spin = QDoubleSpinBox()
        self.servings_spin.setRange(0.5, 100.0)
        self.servings_spin.setDecimals(1)
        self.servings_spin.setSingleStep(1.0)
        self.servings_spin.setValue(2.0)
        self.servings_spin.setFixedWidth(70)
        self.servings_spin.valueChanged.connect(self._on_servings_changed)
        ctrl_row.addWidget(self.servings_spin)

        self.btn_reset_servings = QPushButton("↺")
        self.btn_reset_servings.setFixedWidth(28)
        self.btn_reset_servings.setToolTip("Auf Original-Portionen zurücksetzen")
        self.btn_reset_servings.clicked.connect(self.reset_servings)
        ctrl_row.addWidget(self.btn_reset_servings)

        ctrl_row.addStretch()

        self.btn_schedule_recipe = QPushButton("🗓 Planen…")
        self.btn_schedule_recipe.setToolTip(
            "Vorwärts-/Rückwärts-Terminplaner & Ansatz starten (.ics, batches.toml, Etikett)"
        )
        self.btn_schedule_recipe.clicked.connect(self.scheduleRequested.emit)
        ctrl_row.addWidget(self.btn_schedule_recipe)

        self.btn_import_photo = QPushButton("📷 Foto…")
        self.btn_import_photo.setToolTip("Titelbild (Rezeptname.jpg) oder Schrittbild (.1.jpg) importieren")
        self.btn_import_photo.clicked.connect(self._show_photo_import_menu)
        ctrl_row.addWidget(self.btn_import_photo)

        layout.addLayout(ctrl_row)

        # Kompaktes Status- & Nährwert-Band
        info_row = QHBoxLayout()
        info_row.setSpacing(6)
        self.nutrition_lbl = QLabel("")
        self.nutrition_lbl.setWordWrap(True)
        self.nutrition_lbl.setObjectName("nutritionBar")
        self.nutrition_lbl.hide()

        self.syntax_lbl = QLabel("")
        self.syntax_lbl.setObjectName("syntaxBadge")
        self.syntax_lbl.hide()

        info_row.addWidget(self.nutrition_lbl, stretch=1)
        info_row.addWidget(self.syntax_lbl)
        layout.addLayout(info_row)

        # Ausklappbares Diagnose-Banner (Fehler & Warnungen mit Klick-Sprung + 1-Klick-Bereinigung)
        self.diag_frame = QFrame()
        self.diag_frame.setObjectName("diagnosticsBanner")
        diag_lay = QVBoxLayout(self.diag_frame)
        diag_lay.setContentsMargins(6, 4, 6, 4)
        diag_lay.setSpacing(4)

        diag_head = QHBoxLayout()
        diag_head.setSpacing(6)
        self.diag_toggle_btn = QPushButton("▸ Diagnosen")
        self.diag_toggle_btn.setCheckable(True)
        self.diag_toggle_btn.setChecked(False)
        self.diag_toggle_btn.toggled.connect(self._on_diag_toggled)
        diag_head.addWidget(self.diag_toggle_btn, stretch=1)

        self.btn_cleanup_syntax = QPushButton("✨ In Datei bereinigen")
        self.btn_cleanup_syntax.setToolTip(
            "Korrigiert automatisch normalisierbare Timer-Einheiten, Dezimalkommas und mehrzeilige Tags"
        )
        self.btn_cleanup_syntax.clicked.connect(self.cleanupRequested.emit)
        self.btn_cleanup_syntax.hide()
        diag_head.addWidget(self.btn_cleanup_syntax)
        diag_lay.addLayout(diag_head)

        self.diag_list = QListWidget()
        self.diag_list.setMaximumHeight(135)
        self.diag_list.itemClicked.connect(self._on_diag_item_clicked)
        self.diag_list.hide()
        diag_lay.addWidget(self.diag_list)

        self.diag_frame.hide()
        layout.addWidget(self.diag_frame)

        # Sitzungs-Tausch-Banner (Spec 003 Modus 3 — Originaldatei bleibt unverändert)
        self.swap_banner = QFrame()
        self.swap_banner.setObjectName("diagnosticsBanner")
        swap_lay = QHBoxLayout(self.swap_banner)
        swap_lay.setContentsMargins(6, 4, 6, 4)
        self.swap_lbl = QLabel("")
        self.swap_lbl.setWordWrap(True)
        self.swap_lbl.setStyleSheet("font-size: 11px;")
        self.btn_clear_swaps = QPushButton("↺ Zurücksetzen")
        self.btn_clear_swaps.clicked.connect(self._on_clear_session_swaps)
        swap_lay.addWidget(self.swap_lbl, stretch=1)
        swap_lay.addWidget(self.btn_clear_swaps)
        self.swap_banner.hide()
        layout.addWidget(self.swap_banner)

        # Titelbild-Vorschau (wird automatisch eingeblendet, wenn Rezeptname.jpg existiert)
        self.cover_frame = QFrame()
        self.cover_frame.setObjectName("coverFrame")
        cover_lay = QVBoxLayout(self.cover_frame)
        cover_lay.setContentsMargins(0, 0, 0, 0)
        self.cover_lbl = QLabel()
        self.cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_lbl.setMaximumHeight(190)
        cover_lay.addWidget(self.cover_lbl)
        self.cover_frame.hide()
        layout.addWidget(self.cover_frame)

        # Gerenderter Rezept-Inhalt
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self._on_anchor_clicked)
        self.browser.setHtml(
            "<p style='opacity:0.7;'>Wähle links ein Rezept aus oder beginne im Editor zu schreiben.</p>"
        )
        layout.addWidget(self.browser, stretch=1)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QDoubleSpinBox, QTextBrowser {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
            }}
            QTextBrowser {{
                padding: 8px;
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11.5px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            QLabel#nutritionBar {{
                background-color: {theme.code_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 7px;
                font-size: 11px;
            }}
            QLabel#syntaxBadge {{
                font-size: 11px;
                font-weight: bold;
                padding: 3px 6px;
                border-radius: 4px;
            }}
            QFrame#diagnosticsBanner {{
                background-color: {theme.code_bg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
            }}
            QListWidget {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 3px;
                font-size: 11.5px;
            }}
            """
        )
        if self._display_recipe is not None:
            self._render_current_recipe()

    # ------------------------------------------------------------------
    # Rezept aktualisieren & skalieren
    # ------------------------------------------------------------------
    @property
    def current_recipe(self) -> Recipe | None:
        return self._display_recipe

    @property
    def diagnostics(self) -> list[ParseDiagnostic]:
        return list(self._diagnostics)

    def update_from_source(
        self,
        source: str,
        *,
        recipe_path: Path | None = None,
        preserve_servings: bool = False,
    ) -> None:
        """Parst den Cooklang-Quelltext über `cooklang-core` und aktualisiert die Live-Vorschau."""
        same_file = (
            preserve_servings
            and recipe_path is not None
            and self._recipe_path is not None
            and recipe_path.resolve() == self._recipe_path.resolve()
        )
        prev_target = self.servings_spin.value() if same_file else None
        self._recipe_path = recipe_path.resolve() if recipe_path is not None else None
        self.btn_import_photo.setEnabled(self._recipe_path is not None)

        if not (source or "").strip():
            self._base_recipe = None
            self._display_recipe = None
            self._diagnostics = []
            self.nutrition_lbl.hide()
            self.syntax_lbl.hide()
            self.diag_frame.hide()
            self.cover_frame.hide()
            self.browser.setHtml(
                "<p style='opacity:0.7;'>Leeres Rezept — füge Kopfdaten, Zutaten (`@`) und Schritte hinzu.</p>"
            )
            return

        try:
            recipe = parse_recipe_text(source, path=self._recipe_path)
        except CooklangParseError as exc:
            self._base_recipe = None
            self._display_recipe = None
            self._diagnostics = list(exc.diagnostics) if exc.diagnostics else lint_cook_syntax(source)
            if not self._diagnostics:
                self._diagnostics = [
                    ParseDiagnostic(severity="error", line=1, col=1, message=str(exc), source="parser")
                ]
            self._update_diagnostics_ui()
            self.nutrition_lbl.hide()
            self.cover_frame.hide()
            self.browser.setHtml(
                f"<h3 style='color:{self._theme.spellcheck_fg};'>Parser-Fehler</h3>"
                f"<p>Klicke oben auf einen Diagnose-Eintrag, um direkt zur betroffenen Zeile zu springen.</p>"
                f"<pre>{_esc(str(exc))}</pre>"
            )
            return

        self._diagnostics = list(recipe.diagnostics)
        self._update_diagnostics_ui()

        self._base_recipe = recipe
        base_serv = recipe.base_servings or recipe.servings

        self._updating_spin = True
        try:
            if base_serv and base_serv > 0:
                self.servings_spin.setEnabled(True)
                self.btn_reset_servings.setEnabled(True)
                target = prev_target if (prev_target and prev_target > 0) else base_serv
                self.servings_spin.setValue(float(target))
            else:
                self.servings_spin.setEnabled(False)
                self.btn_reset_servings.setEnabled(False)
        finally:
            self._updating_spin = False

        if prev_target and base_serv and abs(prev_target - base_serv) > 1e-6:
            self._display_recipe = scale_recipe(recipe, target_servings=prev_target)
        else:
            self._display_recipe = recipe

        self._update_cover_image()
        self._update_nutrition_bar()
        self._render_current_recipe()

    def set_target_servings(self, servings: float) -> None:
        """Setzt die Ziel-Portionenzahl programmatisch und skaliert sofort neu."""
        if servings > 0:
            self.servings_spin.setValue(float(servings))

    def reset_servings(self) -> None:
        if self._base_recipe is None:
            return
        base = self._base_recipe.base_servings or self._base_recipe.servings
        if base and base > 0:
            self.servings_spin.setValue(float(base))

    def _on_servings_changed(self, value: float) -> None:
        if self._updating_spin or self._base_recipe is None:
            return
        if value <= 0:
            return
        self._display_recipe = scale_recipe(self._base_recipe, target_servings=value)
        self._render_current_recipe()

    # ------------------------------------------------------------------
    # Medien-Vorschau & Foto-Import
    # ------------------------------------------------------------------
    def _update_cover_image(self) -> None:
        if self._recipe_path is None:
            self.cover_frame.hide()
            return
        media = find_recipe_images(self._recipe_path)
        if media.cover is None or not media.cover.is_file():
            self.cover_frame.hide()
            return
        pix = QPixmap(str(media.cover))
        if pix.isNull():
            self.cover_frame.hide()
            return
        scaled = pix.scaled(
            420,
            185,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.cover_lbl.setPixmap(scaled)
        self.cover_lbl.setToolTip(media.cover.name)
        self.cover_frame.show()

    def import_photo_from_file(self, source_image: Path, *, step_number: int | None = None) -> Path | None:
        """Importiert ein Foto normiert als `Rezeptname.jpg` bzw. `Rezeptname.<n>.jpg`."""
        if self._recipe_path is None:
            return None
        saved = import_recipe_image(source_image, self._recipe_path, step_number=step_number)
        self._update_cover_image()
        if self._display_recipe is not None:
            self._render_current_recipe()
        self.mediaUpdated.emit(saved)
        return saved

    def prompt_import_photo(self, *, as_step_image: bool = False) -> Path | None:
        if self._recipe_path is None:
            QMessageBox.information(
                self,
                "Foto importieren",
                "Bitte speichere das Rezept zuerst, damit das Foto daneben abgelegt werden kann.",
            )
            return None

        start_dir = str(self._recipe_path.parent)
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Rezeptfoto auswählen",
            start_dir,
            "Bilder (*.jpg *.jpeg *.png *.webp);;Alle Dateien (*.*)",
        )
        if not chosen:
            return None

        step_num = next_step_image_number(self._recipe_path) if as_step_image else None
        try:
            return self.import_photo_from_file(Path(chosen), step_number=step_num)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Foto importieren", str(exc))
            return None

    def _show_photo_import_menu(self) -> None:
        if self._recipe_path is None:
            self.prompt_import_photo(as_step_image=False)
            return
        menu = QMenu(self)
        next_step = next_step_image_number(self._recipe_path)
        menu.addAction(
            f"Als Titelbild speichern ({self._recipe_path.stem}.jpg)",
            lambda: self.prompt_import_photo(as_step_image=False),
        )
        menu.addAction(
            f"Als Schrittbild speichern ({self._recipe_path.stem}.{next_step}.jpg)",
            lambda: self.prompt_import_photo(as_step_image=True),
        )
        menu.exec(self.btn_import_photo.mapToGlobal(self.btn_import_photo.rect().bottomLeft()))

    # ------------------------------------------------------------------
    # Diagnose-Banner, Nährwert-Leiste & HTML-Rendering
    # ------------------------------------------------------------------
    def _on_diag_toggled(self, checked: bool) -> None:
        self.diag_list.setVisible(checked)
        self._refresh_diag_toggle_label()

    def _refresh_diag_toggle_label(self) -> None:
        arrow = "▾" if self.diag_toggle_btn.isChecked() else "▸"
        n_err = sum(1 for d in self._diagnostics if d.severity == "error")
        n_warn = len(self._diagnostics) - n_err
        parts: list[str] = []
        if n_err:
            parts.append(f"{n_err} Fehler")
        if n_warn:
            parts.append(f"{n_warn} Hinweis(e)")
        summary = ", ".join(parts) or "Diagnosen"
        self.diag_toggle_btn.setText(f"{arrow} {summary}")

    def _on_diag_item_clicked(self, item: QListWidgetItem) -> None:
        diag = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(diag, ParseDiagnostic):
            self.diagnosticClicked.emit(diag)

    def _update_diagnostics_ui(self) -> None:
        self.diag_list.clear()
        if not self._diagnostics:
            self.syntax_lbl.setText("✓ Konform")
            self.syntax_lbl.setToolTip("Entspricht dem Cooklang-Hausstandard (CONSTITUTION.md §3).")
            self.syntax_lbl.setStyleSheet(f"color: {self._theme.insert_fg};")
            self.syntax_lbl.show()
            self.diag_frame.hide()
            return

        n_err = sum(1 for d in self._diagnostics if d.severity == "error")
        n_warn = len(self._diagnostics) - n_err
        has_fixable = any(d.fixable for d in self._diagnostics)

        if n_err:
            self.syntax_lbl.setText(f"✕ {n_err} Fehler" + (f" · ⚠ {n_warn}" if n_warn else ""))
            self.syntax_lbl.setStyleSheet(f"color: {self._theme.spellcheck_fg};")
        else:
            self.syntax_lbl.setText(f"⚠ {n_warn} Hinweis(e)")
            self.syntax_lbl.setStyleSheet(f"color: {self._theme.spellcheck_fg};")
        self.syntax_lbl.setToolTip(
            "\n".join(f"Zeile {d.line}: {d.message}" for d in self._diagnostics)
        )
        self.syntax_lbl.show()

        for diag in self._diagnostics:
            icon = "⛔" if diag.severity == "error" else "⚠"
            loc = f"Kopf ({diag.field_name})" if (diag.section == "header" and diag.field_name) else f"Zeile {diag.line}"
            text = f"{icon} {loc}: {diag.message}"
            item = QListWidgetItem(text)
            if diag.snippet:
                item.setToolTip(f"Stelle: {diag.snippet}")
            item.setData(Qt.ItemDataRole.UserRole, diag)
            self.diag_list.addItem(item)

        self.btn_cleanup_syntax.setVisible(has_fixable)
        if n_err > 0 and not self.diag_toggle_btn.isChecked():
            self.diag_toggle_btn.setChecked(True)
        self._refresh_diag_toggle_label()
        self.diag_frame.show()

    def _update_nutrition_bar(self) -> None:
        rec = self._display_recipe
        if rec is None or rec.nutrition.is_empty():
            self.nutrition_lbl.hide()
            return
        parts: list[str] = []
        n = rec.nutrition
        if n.calories:
            parts.append(f"🔥 {n.calories}")
        if n.protein:
            parts.append(f"Eiweiß {n.protein}")
        if n.carbohydrate:
            parts.append(f"KH {n.carbohydrate}")
        if n.fat:
            parts.append(f"Fett {n.fat}")
        self.nutrition_lbl.setText("Pro Portion:  " + "  ·  ".join(parts))
        self.nutrition_lbl.show()

    def set_session_substitutions(self, substitutions: dict[str, str]) -> None:
        """Aktiviert/aktualisiert sitzungsbasierte `&Ersatz`-Tausche ohne Änderung der `.cook`-Datei."""
        self._session_substitutions = {
            " ".join(str(k).strip().lower().split()): str(v).strip()
            for k, v in (substitutions or {}).items()
            if str(k).strip() and str(v).strip()
        }
        if self._session_substitutions:
            pairs = ", ".join(f"{k} → {v}" for k, v in self._session_substitutions.items())
            self.swap_lbl.setText(f"⇄ Sitzungs-Tausch aktiv (Original unverändert): {pairs}")
            self.swap_banner.show()
        else:
            self.swap_banner.hide()
        if self._display_recipe is not None:
            self._render_current_recipe()

    def _on_clear_session_swaps(self) -> None:
        self.set_session_substitutions({})
        self.sessionSubstitutionsCleared.emit()

    def _on_anchor_clicked(self, url: QUrl) -> None:
        raw = url.toString()
        if raw.startswith("ingredient:"):
            name = unquote(raw.split(":", 1)[1]).strip()
            if name:
                self.ingredientClicked.emit(name)

    def _effective_recipe_for_render(self, recipe: Recipe) -> Recipe:
        if not self._session_substitutions:
            return recipe
        cloned = copy.deepcopy(recipe)
        for ing in cloned.ingredients:
            key = " ".join(ing.name.strip().lower().split())
            if key in self._session_substitutions:
                ing.name = self._session_substitutions[key]
        for sec in cloned.sections:
            for step in sec.steps:
                for tok in step.tokens:
                    if tok.type == "ingredient":
                        key = " ".join(tok.name.strip().lower().split())
                        if key in self._session_substitutions:
                            tok.name = self._session_substitutions[key]
        return cloned

    def _render_current_recipe(self) -> None:
        raw_rec = self._display_recipe
        if raw_rec is None:
            return
        rec = self._effective_recipe_for_render(raw_rec)
        t = self._theme

        meta_chips: list[str] = []
        if rec.course:
            meta_chips.append(f"🍽 {_esc(rec.course)}")
        if rec.servings:
            serv_txt = format_quantity(rec.servings)
            meta_chips.append(f"👥 {serv_txt} Port.")
        if rec.yield_text:
            meta_chips.append(f"🫙 {_esc(rec.yield_text)}")
        if rec.prep_time:
            meta_chips.append(f"🔪 {_esc(rec.prep_time)}")
        if rec.cook_time:
            meta_chips.append(f"🔥 {_esc(rec.cook_time)}")
        if rec.rest_time:
            meta_chips.append(f"⏳ {_esc(rec.rest_time)}")

        meta_html = ""
        if meta_chips:
            pills = " ".join(
                f"<span style='background:{t.code_bg};padding:2px 6px;border-radius:4px;'>{c}</span>"
                for c in meta_chips
            )
            meta_html = f"<div style='margin:4px 0 8px 0;font-size:11.5px;'>{pills}</div>"

        tags_html = ""
        if rec.tags:
            tag_spans = " ".join(
                f"<span style='color:{t.comment_fg};font-size:11px;'>#{_esc(tg)}</span>" for tg in rec.tags
            )
            tags_html = f"<div style='margin-bottom:8px;'>{tag_spans}</div>"

        # Zutatenliste (dublettenfreie Anzeige mit Mengen)
        ing_rows: list[str] = []
        for ing in rec.ingredients:
            qty_unit = " ".join(p for p in (ing.quantity_text, ing.unit) if p).strip()
            qty_html = f"<b>{_esc(qty_unit)}</b> " if qty_unit else ""
            note_html = f" <span style='color:{t.comment_fg};'>({_esc(ing.note)})</span>" if ing.note else ""
            fix_html = (
                f" <span style='color:{t.comment_fg};font-size:10px;' title='Feste Menge (=)'>[fix]</span>"
                if ing.fixed
                else ""
            )
            ing_url = f"ingredient:{quote(ing.name)}"
            ing_link = (
                f"<a href='{ing_url}' style='color:inherit;text-decoration:none;' "
                f"title='Klicken für Warenkunde'>{_esc(ing.name)}</a>"
            )
            ing_rows.append(f"<li>{qty_html}{ing_link}{note_html}{fix_html}</li>")

        ing_html = ""
        if ing_rows:
            ing_html = (
                f"<h3 style='color:{t.heading_fg};margin:10px 0 4px 0;'>Zutaten</h3>"
                f"<ul style='margin:0 0 8px 16px;padding:0;'>{''.join(ing_rows)}</ul>"
            )

        # Utensilien & Timer
        extras: list[str] = []
        if rec.cookware:
            cw_names = ", ".join(dict.fromkeys(c.name for c in rec.cookware if c.name))
            if cw_names:
                extras.append(f"<b>Utensilien:</b> {_esc(cw_names)}")
        if rec.timers:
            tm_parts = []
            for tm in rec.timers:
                dur = format_timer_german(tm.quantity, tm.unit, quantity_text=tm.quantity_text)
                tm_parts.append(f"{tm.name + ': ' if tm.name else ''}{dur}".strip())
            if tm_parts:
                extras.append(f"<b>Timer:</b> {_esc(', '.join(tm_parts))}")
        extras_html = (
            f"<div style='font-size:11.5px;color:{t.comment_fg};margin:6px 0;'>"
            + "<br>".join(extras)
            + "</div>"
            if extras
            else ""
        )

        # Sektionen & Schritte
        sec_blocks: list[str] = []
        for sec in rec.sections:
            if sec.name:
                sec_blocks.append(f"<h3 style='color:{t.heading_fg};margin:12px 0 4px 0;'>{_esc(sec.name)}</h3>")
            step_num = 0
            for step in sec.steps:
                if step.is_note:
                    sec_blocks.append(
                        f"<div style='background:{t.code_bg};border-left:3px solid {t.ribbon_accent};"
                        f"padding:6px 9px;margin:6px 0;font-style:italic;'>{_esc(step.plain_text())}</div>"
                    )
                    continue
                step_num += 1
                tok_html_parts: list[str] = []
                for tok in step.tokens:
                    if tok.type == "text":
                        tok_html_parts.append(_esc(tok.value))
                    elif tok.type == "ingredient":
                        qu = " ".join(p for p in (tok.quantity_text, tok.unit) if p).strip()
                        lbl = f"{_esc(tok.name)} ({_esc(qu)})" if qu else _esc(tok.name)
                        ing_url = f"ingredient:{quote(tok.name)}"
                        tok_html_parts.append(
                            f"<a href='{ing_url}' style='color:{t.container_fg};font-weight:bold;"
                            f"text-decoration:none;' title='Klicken für Warenkunde'>{lbl}</a>"
                        )
                    elif tok.type == "cookware":
                        tok_html_parts.append(f"<span style='color:{t.footnote_fg};'>{_esc(tok.name)}</span>")
                    elif tok.type == "timer":
                        dur = format_timer_german(tok.quantity, tok.unit, quantity_text=tok.quantity_text)
                        tlbl = f"{tok.name} ({dur})" if (tok.name and dur) else (dur or tok.name)
                        tok_html_parts.append(f"<b style='color:{t.ribbon_accent};'>⏱ {_esc(tlbl)}</b>")
                sec_blocks.append(
                    f"<p style='margin:4px 0 6px 0;'><b>{step_num}.</b> {''.join(tok_html_parts)}</p>"
                )

        # Schrittbilder-Hinweis (falls vorhanden)
        step_imgs_html = ""
        if self._recipe_path is not None:
            media = find_recipe_images(self._recipe_path)
            if media.step_images:
                thumbs = " ".join(
                    f"<img src='{img_path.as_uri()}' width='110' style='margin:3px;border-radius:4px;'>"
                    for img_path in media.step_images.values()
                )
                step_imgs_html = (
                    f"<h4 style='color:{t.heading_fg};margin:12px 0 4px 0;'>Schrittbilder</h4>"
                    f"<div>{thumbs}</div>"
                )

        full_html = (
            f"<html><body style='font-family:Segoe UI,sans-serif;font-size:12.5px;color:{t.text_fg};'>"
            f"<h2 style='color:{t.heading_fg};margin:0 0 4px 0;'>{_esc(rec.title)}</h2>"
            f"{meta_html}{tags_html}{ing_html}{extras_html}{''.join(sec_blocks)}{step_imgs_html}"
            f"</body></html>"
        )
        self.browser.setHtml(full_html)
