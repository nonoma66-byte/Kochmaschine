"""Portables TaxoLang-Warenkunde-Plugin (Plugin-API v2.1, Spec 003).

Lauffähig ohne Code-Änderung in **Kochmaschine Desktop** und **SchreibmaschinePY**:
- Asynchroner `~Name`/`~Synonym`-Index über `core/taxolang_engine.py` (3-Stufen-Fallback)
- Kollisionsfreie Interaktion: Hover, `Strg+Klick` → `TaxoCardEditor`, Vorschau-Klick,
  `@Zutat`-Dialog-Fußzeile (Warenkunde öffnen/anlegen, `> Rezepthinweis:`, 3-Modi-`&Ersatz`-Tausch)
- Dezente `&Konflikt`-Hinweise im Seitenpanel
- Nährwert-Assistent im Rezept-Kopf-Formular
- Apotheker-Etiketten-Service (inkl. `.spice.jpg`) & bebildertes Buch-Glossar
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ui.taxo_card_editor import TaxoCardDocument, TaxoCardEditor, TaxoCardReference, TaxoProfileSchema

from .service import (
    NutritionEstimate,
    WarenkundeEntry,
    WarenkundeIndex,
    build_new_taxo_card_text,
    calculate_recipe_nutrition,
    normalize_lookup_key,
    render_warenkunde_glossary_djot,
    replace_ingredient_in_cook_source,
    save_variant_recipe_file,
)

PLUGIN_META: dict[str, Any] = {
    "name": "TaxoLang Warenkunde",
    "version": "1.0.0",
    "description": (
        "Kulinarische Warenkunde (.taxo): Hover-Kurzprofile, TaxoCardEditor, "
        "&Ersatz-Tausch in 3 Modi, &Konflikt-Check, Nährwert-Assistent & Apotheker-Etiketten."
    ),
    "category": "Werkzeuge",
}

_DEFAULT_PROFILE_FILE = Path(__file__).resolve().parent / "warenkunde.profile.toml"


def _slugify_filename(name: str) -> str:
    clean = (name or "Neue_Zutat").strip()
    repl = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"}
    for src, dst in repl.items():
        clean = clean.replace(src, dst)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", clean).strip("_")
    return slug or "Neue_Zutat"


class WarenkundeController:
    """Kapselt Zustand, asynchronen Index, UI-Panel und Plugin-Service (`warenkunde`)."""

    def __init__(self, ctx) -> None:
        self.ctx = ctx
        self._config: dict[str, Any] = ctx.load_config(
            {"warenkunde_dir": "", "profile_path": ""}
        )
        self.index: WarenkundeIndex = WarenkundeIndex()
        self.session_substitutions: dict[str, str] = {}
        self._active_card_path: Path | None = None
        self._nutrition_btn: QPushButton | None = None
        self._footer_builder = self._build_ingredient_dialog_footer
        self._schema: TaxoProfileSchema = self._load_profile_schema()

        self.panel = self._build_side_panel()

    # ------------------------------------------------------------------
    # Öffentliche Service-API (`ctx.get_service("warenkunde")`)
    # ------------------------------------------------------------------
    def lookup(self, name: str) -> dict[str, str]:
        """Etiketten- & Kurzdaten-Brücke (u. a. für `PrintDialog` & `etiketten_a4.typ`)."""
        return self.index.lookup(name)

    def find_entry(self, name: str) -> WarenkundeEntry | None:
        return self.index.find_entry(name)

    def set_warenkunde_dir(self, folder: Path | str, *, sync: bool = False) -> None:
        resolved = Path(folder).resolve()
        if not resolved.is_dir():
            return
        self._config["warenkunde_dir"] = str(resolved)
        self.ctx.save_config(self._config)
        self._schema = self._load_profile_schema()
        self.card_editor.set_profile(self._schema)
        self.reload_index(sync=sync)

    @property
    def warenkunde_dir(self) -> Path | None:
        raw = str(self._config.get("warenkunde_dir") or "").strip()
        if raw:
            p = Path(raw)
            if p.is_dir():
                return p.resolve()
        # Automatische Suche nach `Warenkunde/` im Rezepte-Ordner oder direkt daneben
        rec_dir = getattr(self.ctx.window, "recipes_dir", None)
        if isinstance(rec_dir, Path):
            for cand in (rec_dir / "Warenkunde", rec_dir.parent / "Warenkunde"):
                if cand.is_dir():
                    return cand.resolve()
        return None

    def _resolve_profile_path(self) -> Path:
        raw = str(self._config.get("profile_path") or "").strip()
        if raw and Path(raw).is_file():
            return Path(raw).resolve()
        wk_dir = self.warenkunde_dir
        if wk_dir is not None:
            for cand in (wk_dir / "warenkunde.profile.toml", wk_dir / ".taxo.profile.toml"):
                if cand.is_file():
                    return cand.resolve()
        return _DEFAULT_PROFILE_FILE

    def _load_profile_schema(self) -> TaxoProfileSchema:
        prof = self._resolve_profile_path()
        if prof.is_file():
            return TaxoProfileSchema.from_toml_file(prof)
        return TaxoProfileSchema.default_notizkasten()

    def reload_index(self, *, sync: bool = False) -> None:
        wk_dir = self.warenkunde_dir
        if wk_dir is None:
            self.index = WarenkundeIndex()
            self._apply_loaded_index(self.index)
            return

        prof = self._resolve_profile_path()
        prof_arg: Path | None = prof if prof.is_file() else None

        if sync:
            idx = WarenkundeIndex.load_directory(wk_dir, profile_spec=prof_arg)
            self._apply_loaded_index(idx)
            return

        self.status_lbl.setText("Indiziere Warenkunde…")
        self.ctx.run_background(
            lambda: WarenkundeIndex.load_directory(wk_dir, profile_spec=prof_arg),
            on_done=self._apply_loaded_index,
            on_error=lambda err: self.status_lbl.setText(f"Index-Fehler: {err}"),
        )

    def _apply_loaded_index(self, idx: WarenkundeIndex) -> None:
        self.index = idx
        refs = [
            TaxoCardReference(card_id=e.card_id, title=e.title, kind=e.kind)
            for e in idx.entries
        ]
        self.card_editor.set_known_cards(refs)
        self._populate_entries_list()
        if idx.root_dir is not None:
            self.status_lbl.setText(f"{len(idx.entries)} Einträge ({idx.root_dir.name})")
        else:
            self.status_lbl.setText("Kein Warenkunde-Ordner gewählt.")
        self.refresh_recipe_conflicts()

    # ------------------------------------------------------------------
    # Seitenpanel mit Konflikt-Banner, Suche & TaxoCardEditor
    # ------------------------------------------------------------------
    def _build_side_panel(self) -> QWidget:
        panel = QWidget()
        root = QVBoxLayout(panel)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(4)
        self.btn_pick_dir = QPushButton("📂 Ordner…")
        self.btn_pick_dir.setToolTip("Warenkunde-Ordner (.taxo + warenkunde.profile.toml) wählen")
        self.btn_pick_dir.clicked.connect(self._choose_warenkunde_dir)
        top.addWidget(self.btn_pick_dir)

        self.btn_new_card = QPushButton("+ Neu")
        self.btn_new_card.setToolTip("Neuen Warenkunde-Zettel (.taxo) anlegen")
        self.btn_new_card.clicked.connect(lambda: self.open_or_create_card(""))
        top.addWidget(self.btn_new_card)

        self.btn_reload = QPushButton("↻")
        self.btn_reload.setFixedWidth(28)
        self.btn_reload.setToolTip("Warenkunde-Index neu laden")
        self.btn_reload.clicked.connect(lambda: self.reload_index(sync=False))
        top.addWidget(self.btn_reload)

        top.addStretch()
        self.status_lbl = QLabel("Bereit")
        self.status_lbl.setStyleSheet("font-size: 11px;")
        top.addWidget(self.status_lbl)
        root.addLayout(top)

        # Dezentes &Konflikt-Hinweisbanner
        self.conflict_frame = QFrame()
        self.conflict_frame.setObjectName("warenkundeConflictBanner")
        self.conflict_frame.setStyleSheet(
            "QFrame#warenkundeConflictBanner { border: 1px solid #C97A2B; border-radius: 4px; padding: 4px; }"
        )
        c_lay = QVBoxLayout(self.conflict_frame)
        c_lay.setContentsMargins(6, 4, 6, 4)
        self.conflict_lbl = QLabel("")
        self.conflict_lbl.setWordWrap(True)
        self.conflict_lbl.setStyleSheet("font-size: 11.5px;")
        c_lay.addWidget(self.conflict_lbl)
        self.conflict_frame.hide()
        root.addWidget(self.conflict_frame)

        # Suche + Trefferliste + TaxoCardEditor
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Zutat, Synonym oder botanischen Namen suchen…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._populate_entries_list)
        root.addWidget(self.search_edit)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.entries_list = QListWidget()
        self.entries_list.setMaximumHeight(165)
        self.entries_list.itemClicked.connect(self._on_entry_list_clicked)
        splitter.addWidget(self.entries_list)

        self.card_editor = TaxoCardEditor(profile=self._schema, parent=panel)
        self.card_editor.save_requested.connect(self._on_card_editor_save)
        splitter.addWidget(self.card_editor)
        splitter.setSizes([130, 380])
        root.addWidget(splitter, stretch=1)

        return panel

    def _choose_warenkunde_dir(self) -> None:
        start = str(self.warenkunde_dir) if self.warenkunde_dir else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(
            self.ctx.window, "Warenkunde-Ordner auswählen", start
        )
        if chosen:
            self.set_warenkunde_dir(Path(chosen), sync=False)

    def _populate_entries_list(self) -> None:
        query = normalize_lookup_key(self.search_edit.text())
        self.entries_list.clear()
        for entry in sorted(self.index.entries, key=lambda e: e.title.lower()):
            haystack = " ".join(
                [
                    entry.title,
                    entry.botanical_display(),
                    entry.family,
                    *(lbl for lbl, _q in entry.aliases),
                ]
            ).lower()
            if query and query not in haystack:
                continue
            bot = entry.botanical_display()
            label = f"{entry.title} ({bot})" if bot else entry.title
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry.path)
            self.entries_list.addItem(item)

    def _on_entry_list_clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(path, Path) and path.is_file():
            self._load_card_file(path)

    def _focus_panel_tab(self) -> None:
        tabs = getattr(self.ctx.window, "right_tabs", None)
        if tabs is not None:
            idx = tabs.indexOf(self.panel)
            if idx >= 0:
                tabs.setCurrentIndex(idx)

    def _load_card_file(self, path: Path) -> None:
        resolved = path.resolve()
        self._active_card_path = resolved
        raw = resolved.read_text(encoding="utf-8", errors="replace") if resolved.is_file() else ""
        self.card_editor.load_text(raw, card_id=resolved.stem)

    def open_or_create_card(self, ingredient_name: str, *, allow_prompt: bool = True) -> bool:
        """Öffnet den `.taxo`-Zettel im `TaxoCardEditor` oder legt vorbefüllt eine neue Datei an."""
        self._focus_panel_tab()
        entry = self.index.find_entry(ingredient_name) if ingredient_name else None
        if entry is not None and entry.path.is_file():
            self._load_card_file(entry.path)
            return True

        wk_dir = self.warenkunde_dir
        if wk_dir is None:
            if allow_prompt:
                QMessageBox.information(
                    self.ctx.window,
                    "Warenkunde-Ordner fehlt",
                    "Bitte wähle zuerst einen Warenkunde-Ordner über „📂 Ordner…“.",
                )
            return False

        target_name = (ingredient_name or "").strip()
        if not target_name and allow_prompt:
            txt, ok = QInputDialog.getText(
                self.ctx.window,
                "Neuer Warenkunde-Zettel",
                "Name der Zutat / des Gewürzes:",
            )
            if not ok or not txt.strip():
                return False
            target_name = txt.strip()
        elif not target_name:
            return False

        new_path = wk_dir / f"{_slugify_filename(target_name)}.taxo"
        self._active_card_path = new_path.resolve()
        template = build_new_taxo_card_text(target_name)
        self.card_editor.load_text(template, card_id=new_path.stem)
        self.ctx.show_status(
            f"Neuer Warenkunde-Zettel für „{target_name}“ vorbereitet — mit 💾 Speichern anlegen."
        )
        return True

    def _on_card_editor_save(self, text: str) -> None:
        target = self._active_card_path
        if target is None:
            wk_dir = self.warenkunde_dir
            if wk_dir is None:
                return
            parsed_meta = TaxoCardDocument.parse(text).meta
            meta_title = str(parsed_meta.get("title") or "Zutat").strip()
            target = (wk_dir / f"{_slugify_filename(meta_title)}.taxo").resolve()
            self._active_card_path = target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        self.card_editor.mark_clean()
        self.reload_index(sync=True)
        self.ctx.show_status(f"Warenkunde gespeichert: {target.name}")

    # ------------------------------------------------------------------
    # Live-&Konflikt-Prüfung & Editor-/Vorschau-Events
    # ------------------------------------------------------------------
    def _current_recipe_object(self):
        preview = getattr(self.ctx.window, "recipe_preview", None)
        return getattr(preview, "current_recipe", None) if preview is not None else None

    def refresh_recipe_conflicts(self, *_args: Any) -> list[tuple[str, str, str]]:
        rec = self._current_recipe_object()
        if rec is None or not self.index.entries:
            self.conflict_frame.hide()
            return []
        ing_names = [getattr(i, "name", "") for i in getattr(rec, "ingredients", [])]
        conflicts = self.index.find_conflicts(ing_names)
        if not conflicts:
            self.conflict_frame.hide()
            return []
        lines = [f"⚠ {msg}" for _a, _b, msg in conflicts]
        self.conflict_lbl.setText("<b>Aromen-Konflikt im Rezept:</b><br>" + "<br>".join(lines))
        self.conflict_frame.show()
        return conflicts

    def hover_ingredient(self, info: dict[str, Any]) -> str | None:
        name = str(info.get("name", "")).strip()
        if not name or info.get("is_subrecipe"):
            return None
        return self.index.render_hover_html(name)

    def on_sigil_ctrl_clicked(self, etype: str, info: dict[str, Any]) -> None:
        if etype != "ingredient":
            return
        name = str(info.get("name", "")).strip()
        if name:
            self.open_or_create_card(name)

    def on_preview_ingredient_clicked(self, ingredient_name: str) -> None:
        if ingredient_name:
            self.open_or_create_card(ingredient_name)

    # ------------------------------------------------------------------
    # 3-Modi-&Ersatz-Tausch & @Zutat-Dialog-Fußzeile (Spec 001 + 003)
    # ------------------------------------------------------------------
    def _current_full_source(self) -> str:
        win = self.ctx.window
        if hasattr(win, "current_source_text"):
            return str(win.current_source_text())
        return self.ctx.get_text()

    def _apply_full_source_to_window(self, new_source: str) -> None:
        win = self.ctx.window
        header_form = getattr(win, "header_form", None)
        if header_form is not None and not header_form.is_raw_mode:
            try:
                from cooklang_core import split_frontmatter_detailed

                meta, body, _off = split_frontmatter_detailed(new_source)
                header_form.load_metadata(meta)
                self.ctx.editor.setPlainText(body.lstrip("\r\n"))
                win._header_dirty = True
            except (ValueError, TypeError, ImportError):
                self.ctx.editor.setPlainText(new_source)
        else:
            self.ctx.editor.setPlainText(new_source)
        if hasattr(win, "_update_window_title"):
            win._update_window_title()
        if hasattr(win, "_refresh_preview_from_current"):
            win._refresh_preview_from_current()

    def apply_substitution(
        self,
        old_name: str,
        new_name: str,
        *,
        mode: str = "replace",
        variant_label: str = "vegan",
        extra_tag: str = "",
    ) -> dict[str, Any]:
        """Führt einen `&Ersatz`-Tausch in einem der 3 Modi aus (`replace` | `variant` | `session`)."""
        clean_old = (old_name or "").strip()
        clean_new = (new_name or "").strip()
        if not clean_old or not clean_new:
            return {"ok": False, "mode": mode, "message": "Zutat oder Ersatz fehlt."}

        if mode == "replace":
            src = self._current_full_source()
            updated, count = replace_ingredient_in_cook_source(src, clean_old, clean_new)
            if count > 0:
                self._apply_full_source_to_window(updated)
            self.ctx.show_status(f"Im Rezept ersetzt: {clean_old} → {clean_new} ({count}×)")
            return {"ok": True, "mode": "replace", "count": count}

        if mode == "variant":
            win = self.ctx.window
            cur_file = getattr(win, "current_file", None)
            if not isinstance(cur_file, Path) or not cur_file.is_file():
                return {
                    "ok": False,
                    "mode": "variant",
                    "message": "Bitte speichere das Original-Rezept zuerst, bevor eine Variante angelegt wird.",
                }
            src = self._current_full_source()
            variant_path, count = save_variant_recipe_file(
                cur_file,
                src,
                clean_old,
                clean_new,
                variant_label=variant_label or "Variante",
                extra_tag=extra_tag or (variant_label or "").lower(),
            )
            tree = getattr(win, "recipe_tree", None)
            if tree is not None and hasattr(tree, "refresh"):
                tree.refresh()
            self.ctx.show_status(f"Rezept-Variante gespeichert: {variant_path.name}")
            return {"ok": True, "mode": "variant", "path": variant_path, "count": count}

        # Modus 3: Nur für heute / Einkaufsliste (sitzungsbasiert, Dateien bleiben unberührt)
        self.session_substitutions[normalize_lookup_key(clean_old)] = clean_new
        win = self.ctx.window
        if hasattr(win, "apply_session_substitutions"):
            win.apply_session_substitutions(dict(self.session_substitutions))
        self.ctx.show_status(f"Sitzungs-Tausch aktiv: {clean_old} → {clean_new} (Original unverändert)")
        return {"ok": True, "mode": "session", "substitutions": dict(self.session_substitutions)}

    def clear_session_substitutions(self) -> None:
        self.session_substitutions.clear()
        win = self.ctx.window
        if hasattr(win, "apply_session_substitutions"):
            win.apply_session_substitutions({})

    def _insert_recipe_hint_into_editor(self, hint_text: str) -> None:
        clean = (hint_text or "").strip()
        if not clean:
            return
        cur = self.ctx.editor.toPlainText()
        sep = "\n\n" if (cur and not cur.endswith("\n\n")) else ("" if not cur else "\n")
        self.ctx.editor.setPlainText(f"{cur.rstrip()}{sep}> Rezepthinweis: {clean}\n")
        self.ctx.show_status("Rezepthinweis aus Warenkunde ins Rezept übernommen.")

    def _build_ingredient_dialog_footer(self, dialog) -> QWidget:
        """Fußzeilen-Erweiterung im `@Zutat`-Dialog (Spec 001 + Spec 003)."""
        box = QFrame(dialog)
        box.setObjectName("warenkundeDialogFooter")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(5)

        title_lbl = QLabel("<b>Warenkunde &amp; &amp;Ersatz-Tausch</b>")
        lay.addWidget(title_lbl)

        # Zeile 1: Warenkunde öffnen/anlegen + Rezepthinweis übernehmen
        row1 = QHBoxLayout()
        btn_open_wk = QPushButton("📖 Warenkunde öffnen")
        btn_hint = QPushButton("💬 Rezepthinweis übernehmen")
        row1.addWidget(btn_open_wk)
        row1.addWidget(btn_hint)
        row1.addStretch()
        lay.addLayout(row1)

        # Zeile 2: &Ersatz-Auswahl + 3-Modi-Tausch
        swap_row = QHBoxLayout()
        swap_combo = QComboBox()
        swap_combo.setMinimumWidth(145)
        mode_combo = QComboBox()
        mode_combo.addItem("Im Rezept ersetzen", "replace")
        mode_combo.addItem("Als Variante speichern", "variant")
        mode_combo.addItem("Nur für heute / Einkaufsliste", "session")
        btn_swap = QPushButton("⇄ Tauschen")
        swap_row.addWidget(swap_combo, stretch=1)
        swap_row.addWidget(mode_combo)
        swap_row.addWidget(btn_swap)
        lay.addLayout(swap_row)

        def _current_ing_name() -> str:
            if hasattr(dialog, "radio_subrecipe") and dialog.radio_subrecipe.isChecked():
                return str(dialog.subrecipe_combo.currentText()).strip()
            return str(dialog.name_edit.text()).strip()

        def _refresh_footer() -> None:
            ing_name = _current_ing_name()
            is_sub = hasattr(dialog, "radio_subrecipe") and dialog.radio_subrecipe.isChecked()
            entry = None if is_sub else self.index.find_entry(ing_name)

            if entry is not None:
                btn_open_wk.setText("📖 Warenkunde öffnen")
                btn_hint.setEnabled(bool(entry.recipe_hints))
                btn_hint.setToolTip(entry.recipe_hints[0] if entry.recipe_hints else "Kein Rezepthinweis vorhanden")
            else:
                btn_open_wk.setText("+ In Warenkunde anlegen")
                btn_hint.setEnabled(False)
                btn_hint.setToolTip("Kein Warenkunde-Eintrag vorhanden")

            swap_combo.clear()
            if is_sub and hasattr(dialog, "subrecipe_combo"):
                cur_sub = ing_name
                for i in range(dialog.subrecipe_combo.count()):
                    cand = dialog.subrecipe_combo.itemText(i).strip()
                    if cand and cand != cur_sub:
                        swap_combo.addItem(cand, cand)
            elif entry is not None:
                for sub in self.index.find_substitutes(ing_name):
                    swap_combo.addItem(sub["name"], sub["name"])

            has_swaps = swap_combo.count() > 0
            swap_combo.setVisible(has_swaps)
            mode_combo.setVisible(has_swaps)
            btn_swap.setVisible(has_swaps)

        def _on_open_wk() -> None:
            name = _current_ing_name()
            self.open_or_create_card(name)

        def _on_take_hint() -> None:
            entry = self.index.find_entry(_current_ing_name())
            if entry and entry.recipe_hints:
                self._insert_recipe_hint_into_editor(entry.recipe_hints[0])

        def _on_swap() -> None:
            old_name = _current_ing_name()
            new_name = str(swap_combo.currentData() or swap_combo.currentText()).strip()
            mode = str(mode_combo.currentData() or "replace")
            if not old_name or not new_name:
                return
            variant_lbl = "vegan"
            if mode == "variant":
                lbl, ok = QInputDialog.getText(
                    dialog,
                    "Als Variante speichern",
                    "Varianten-Zusatz (z. B. `vegan`, `vegetarisch`, `ohne Milch`):",
                    text="vegan",
                )
                if not ok or not lbl.strip():
                    return
                variant_lbl = lbl.strip()
            res = self.apply_substitution(old_name, new_name, mode=mode, variant_label=variant_lbl)
            dialog.extra_action_result = res
            if mode == "replace" and hasattr(dialog, "name_edit"):
                dialog.name_edit.setText(new_name)
                dialog.reject()  # Bereits vollflächig im Quelltext ersetzt
            elif mode in ("variant", "session"):
                dialog.reject()

        btn_open_wk.clicked.connect(_on_open_wk)
        btn_hint.clicked.connect(_on_take_hint)
        btn_swap.clicked.connect(_on_swap)

        if hasattr(dialog, "name_edit"):
            dialog.name_edit.textChanged.connect(lambda _t: _refresh_footer())
        if hasattr(dialog, "radio_subrecipe"):
            dialog.radio_subrecipe.toggled.connect(lambda _c: _refresh_footer())
        if hasattr(dialog, "subrecipe_combo"):
            dialog.subrecipe_combo.currentTextChanged.connect(lambda _t: _refresh_footer())

        # Referenzen für Tests zugänglich halten
        box.btn_open_wk = btn_open_wk  # type: ignore[attr-defined]
        box.btn_hint = btn_hint  # type: ignore[attr-defined]
        box.swap_combo = swap_combo  # type: ignore[attr-defined]
        box.mode_combo = mode_combo  # type: ignore[attr-defined]
        box.btn_swap = btn_swap  # type: ignore[attr-defined]

        _refresh_footer()
        return box

    # ------------------------------------------------------------------
    # Nährwert-Assistent im Rezept-Kopf-Formular (Spec 001 + 003)
    # ------------------------------------------------------------------
    def run_nutrition_assistant(self, *, interactive: bool = True) -> NutritionEstimate | None:
        rec = self._current_recipe_object()
        if rec is None:
            if interactive:
                QMessageBox.information(
                    self.ctx.window,
                    "Nährwert-Assistent",
                    "Kein gültiges Rezept geladen.",
                )
            return None

        est = calculate_recipe_nutrition(
            getattr(rec, "ingredients", []),
            servings=getattr(rec, "servings", None),
            index=self.index,
        )

        header_form = getattr(self.ctx.window, "header_form", None)
        if est.per_serving and header_form is not None and hasattr(header_form, "set_nutrition_values"):
            header_form.set_nutrition_values(
                calories=est.per_serving.get("calories", ""),
                protein=est.per_serving.get("protein", ""),
                carbohydrate=est.per_serving.get("carbohydrate", ""),
                fat=est.per_serving.get("fat", ""),
            )

        if interactive:
            lines: list[str] = []
            if est.per_serving:
                lines.append(
                    f"Berechnet pro Portion ({est.servings:g} Port.): "
                    + ", ".join(f"{k}: {v}" for k, v in est.per_serving.items())
                )
                lines.append("")
                lines.append("Eingerechnet:\n• " + "\n• ".join(est.included))
            else:
                lines.append("Keine Zutaten konnten automatisch aus der Warenkunde berechnet werden.")
            if est.skipped:
                lines.append("")
                lines.append(
                    "Nicht eingerechnet:\n• "
                    + "\n• ".join(f"{n}: {reason}" for n, reason in est.skipped)
                )
            QMessageBox.information(
                self.ctx.window,
                "Nährwert-Assistent (Warenkunde)",
                "\n".join(lines),
            )
        return est

    # ------------------------------------------------------------------
    # Bebildertes Buch-Glossar exportieren (SchreibmaschinePY / Kochmaschine)
    # ------------------------------------------------------------------
    def export_glossary_interactive(self) -> Path | None:
        if not self.index.entries:
            QMessageBox.information(
                self.ctx.window,
                "Warenkunde-Glossar",
                "Keine Warenkunde-Einträge im aktuellen Ordner gefunden.",
            )
            return None

        djot_text = render_warenkunde_glossary_djot(self.index, include_media=True)
        proj = self.ctx.project
        if proj is not None and hasattr(proj, "add_file"):
            out = proj.add_file("warenkunde_glossar.dj", djot_text)
            self.ctx.show_status("Warenkunde-Glossar dem Projekt hinzugefügt.")
            return Path(out) if out else None

        start = str(self.warenkunde_dir or Path.home())
        chosen, _ = QFileDialog.getSaveFileName(
            self.ctx.window,
            "Warenkunde-Glossar exportieren",
            str(Path(start) / "Warenkunde_Glossar.dj"),
            "Djot / Markdown (*.dj *.md);;Alle Dateien (*.*)",
        )
        if not chosen:
            return None
        target = Path(chosen).resolve()
        target.write_text(djot_text, encoding="utf-8")
        self.ctx.show_status(f"Warenkunde-Glossar exportiert: {target.name}")
        return target

    # ------------------------------------------------------------------
    # Aufräumen beim Entladen
    # ------------------------------------------------------------------
    def cleanup(self) -> None:
        win = self.ctx.window
        if self._nutrition_btn is not None:
            self._nutrition_btn.setParent(None)
            self._nutrition_btn.deleteLater()
            self._nutrition_btn = None
        footers = getattr(win, "_ingredient_dialog_footers", None)
        if isinstance(footers, list) and self._footer_builder in footers:
            footers.remove(self._footer_builder)
        self.clear_session_substitutions()


def register(ctx) -> None:
    """Offizieller Plugin-API-v2.1-Einstiegspunkt für Kochmaschine & SchreibmaschinePY."""
    ctrl = WarenkundeController(ctx)

    # 1. Service & Seitenpanel registrieren
    ctx.register_service("warenkunde", ctrl)
    ctx.add_panel_tab("right", ctrl.panel, "Warenkunde")

    # 2. Kollisionsfreie Editor- & Vorschau-Hooks
    ctx.register_hover_provider("ingredient", ctrl.hover_ingredient)
    ctx.on("on_sigil_ctrl_clicked", ctrl.on_sigil_ctrl_clicked)
    ctx.on("on_preview_ingredient_clicked", ctrl.on_preview_ingredient_clicked)
    ctx.on("on_recipe_opened", ctrl.refresh_recipe_conflicts)
    ctx.on("on_recipe_saved", ctrl.refresh_recipe_conflicts)
    ctx.on("on_text_changed_debounced", ctrl.refresh_recipe_conflicts)

    # 3. Erweiterungs-Slots aus Spec 001 (sofern Host Kochmaschine ist)
    win = ctx.window
    if hasattr(win, "register_ingredient_dialog_footer"):
        win.register_ingredient_dialog_footer(ctrl._footer_builder)

    header_form = getattr(win, "header_form", None)
    if header_form is not None and hasattr(header_form, "add_nutrition_action"):
        ctrl._nutrition_btn = header_form.add_nutrition_action(
            "🧮 Nährwerte aus Warenkunde",
            lambda: ctrl.run_nutrition_assistant(interactive=True),
            tooltip="Berechnet Kalorien, Eiweiß, KH und Fett pro Portion aus .taxo-Warenkunde",
        )

    # 4. Befehle für Menü & Befehlspalette
    ctx.add_command(
        "Warenkunde-Ordner wählen…",
        ctrl._choose_warenkunde_dir,
        keywords="warenkunde taxo ordner gewuerze",
    )
    ctx.add_command(
        "Warenkunde-Index neu laden",
        lambda: ctrl.reload_index(sync=False),
        keywords="warenkunde reload index",
    )
    ctx.add_command(
        "Nährwerte aus Warenkunde berechnen",
        lambda: ctrl.run_nutrition_assistant(interactive=True),
        keywords="naehrwerte kalorien warenkunde berechnen",
    )
    ctx.add_command(
        "Warenkunde-Glossar exportieren (Djot)…",
        ctrl.export_glossary_interactive,
        keywords="glossar buch export djot warenkunde",
    )
    ctx.add_command(
        "Sitzungs-Tausch (&Ersatz) zurücksetzen",
        ctrl.clear_session_substitutions,
        keywords="ersatz tausch sitzung reset",
    )

    ctx.on_unload(ctrl.cleanup)

    # 5. Initialen Index asynchron aufbauen (falls Warenkunde-Ordner bereits bekannt)
    if ctrl.warenkunde_dir is not None:
        ctrl.reload_index(sync=False)
