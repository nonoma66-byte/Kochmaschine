from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    ParseDiagnostic,
    cleanup_cook_source,
    dump_frontmatter,
    split_frontmatter_detailed,
    validate_cook_syntax,
)
from core.i18n import tr
from core.plugins import PluginManager
from core.regex_store import RegexPatternStore
from core.settings import AppSettings
from core.themes import BUILTIN_THEMES, Theme, load_all_themes
from ui.command_palette import CommandPalette, PaletteCommand
from ui.cook_editor import CookEditor
from ui.kitchen_calendar_view import KitchenCalendarView, ScheduleBatchDialog
from ui.menu_planner_view import MenuPlannerView
from ui.pantry_view import PantryView
from ui.plugin_dialog import PluginManagerDialog
from ui.print_dialog import PrintDialog
from ui.recipe_header_form import RecipeHeaderForm
from ui.recipe_preview import RecipePreviewPanel
from ui.recipe_tree import RecipeTreePanel
from ui.shopping_view import ShoppingView
from ui.sigil_dialogs import CookwareSigilDialog, IngredientSigilDialog, TimerSigilDialog


def _make_placeholder_view(title: str, subtitle: str) -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.setSpacing(8)

    lbl_title = QLabel(title)
    lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl_title.setStyleSheet("font-size: 18px; font-weight: bold;")

    lbl_sub = QLabel(subtitle)
    lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl_sub.setWordWrap(True)
    lbl_sub.setStyleSheet("font-size: 12px; opacity: 0.75;")

    lay.addWidget(lbl_title)
    lay.addWidget(lbl_sub)
    return box


class MainWindow(QMainWindow):
    """Hauptfenster von Kochmaschine Desktop (PySide6 + cooklang-core + Plugin-API v2.1)."""

    def __init__(
        self,
        *,
        on_status: Callable[[str, float | None], None] | None = None,
        settings: AppSettings | None = None,
        themes: dict[str, Theme] | None = None,
    ) -> None:
        super().__init__()
        self._report = on_status or (lambda _msg, _prog=None: None)
        self.settings: AppSettings = settings or AppSettings.load()
        self.themes: dict[str, Theme] = themes if themes is not None else load_all_themes()
        self.theme: Theme = self.themes.get(self.settings.theme, BUILTIN_THEMES["papier"])
        self.regex_store = RegexPatternStore()
        self.recipes_dir: Path | None = (
            Path(self.settings.recipes_dir) if self.settings.recipes_dir else None
        )
        self.current_file: Path | None = None
        self.project = None
        self.current_doc = None
        self._header_dirty: bool = False
        self._ingredient_dialog_footers: list[Callable[..., QWidget | None]] = []

        self._header_debounce = QTimer(self)
        self._header_debounce.setSingleShot(True)
        self._header_debounce.setInterval(240)
        self._header_debounce.timeout.connect(self._refresh_preview_from_current)

        self._view_modes: dict[str, tuple[str, QWidget, Callable[[], None] | None]] = {}
        self._active_mode: str = "recipes"

        self.setWindowTitle(tr("app.title"))
        self.resize(1280, 800)

        self._report("Baue Rezept-Werkstatt…", 0.50)
        self._build_layout()
        self._build_menus_and_toolbar()

        self._report("Lade Plugins (API v2.1)…", 0.72)
        self.plugin_manager = PluginManager(self)
        self.editor.set_plugin_manager(self.plugin_manager)
        self._load_plugins()

        self._setup_shortcuts()
        self.apply_theme(self.theme)

        if self.recipes_dir is not None and self.recipes_dir.is_dir():
            self.recipe_tree.set_root_dir(self.recipes_dir)
            self.menu_view.set_recipes_dir(self.recipes_dir)
            self.shopping_view.set_recipes_dir(self.recipes_dir)
            self.pantry_view.set_recipes_dir(self.recipes_dir)
            self.calendar_view.set_recipes_dir(self.recipes_dir)
            self.statusBar().showMessage(f"Rezepte-Ordner geladen: {self.recipes_dir}", 4000)
        else:
            self.statusBar().showMessage("Kochmaschine bereit — wähle deinen Rezepte/-Ordner unter Datei.")

    # ------------------------------------------------------------------
    # Layout & Grundansichten
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # Linke Seitenleiste: Live-Ordnerbaum & Plugin-Tabs
        self.left_tabs = QTabWidget(self.splitter)
        self.left_tabs.setMinimumWidth(220)
        self.recipe_tree = RecipeTreePanel(self, theme=self.theme)
        self.recipe_tree.recipeSelected.connect(self._on_tree_recipe_selected)
        self.recipe_tree.recipeCreated.connect(self._on_tree_recipe_created)
        self.recipe_tree.recipeRenamed.connect(self._on_tree_recipe_renamed)
        self.left_tabs.addTab(self.recipe_tree, tr("view.recipes"))

        # Mitte: QStackedWidget für die 4 Hauptansichten + Plugin-Ansichten
        self.stack = QStackedWidget(self.splitter)

        # Rezept-Editor inkl. Rezept-Kopf-Formular & kompakter Cooklang-Schnellleiste
        editor_page = QWidget()
        editor_lay = QVBoxLayout(editor_page)
        editor_lay.setContentsMargins(0, 0, 0, 0)
        editor_lay.setSpacing(4)

        self.header_form = RecipeHeaderForm(editor_page, theme=self.theme)
        self.header_form.metadataChanged.connect(self._on_header_metadata_changed)
        self.header_form.rawModeToggled.connect(self._on_header_raw_mode_toggled)

        snippet_bar = QHBoxLayout()
        snippet_bar.setContentsMargins(6, 4, 6, 2)
        snippet_bar.setSpacing(4)
        self.editor = CookEditor(editor_page, theme=self.theme)
        self.editor.contentChangedDebounced.connect(self._on_editor_debounced)
        self.editor.dirtyChanged.connect(self._update_window_title)
        self.editor.sigilDoubleClicked.connect(self._on_editor_sigil_double_clicked)
        self.editor.sigilCtrlClicked.connect(self._on_editor_sigil_ctrl_clicked)

        for lbl, tip, cb in (
            ("== Abschnitt", "Cooklang-Sektion einfügen", self.editor.insert_section),
            ("@ Zutat", "Zutat oder Unterrezept per Dialog einfügen", lambda: self.open_sigil_dialog("ingredient")),
            ("# Utensil", "Küchenutensil per Dialog einfügen", lambda: self.open_sigil_dialog("cookware")),
            ("~ Timer", "Timer / Ruhezeit per Dialog einfügen", lambda: self.open_sigil_dialog("timer")),
            ("> Hinweis", "Hinweisblock einfügen", self.editor.insert_note),
        ):
            btn = QPushButton(lbl)
            btn.setToolTip(tip)
            btn.clicked.connect(cb)
            snippet_bar.addWidget(btn)
        snippet_bar.addStretch()

        self.btn_save_inline = QPushButton("💾 Speichern")
        self.btn_save_inline.setToolTip("Aktuelles Rezept speichern (Strg+S)")
        self.btn_save_inline.clicked.connect(self.save_current_file)
        snippet_bar.addWidget(self.btn_save_inline)

        editor_lay.addWidget(self.header_form)
        editor_lay.addLayout(snippet_bar)
        editor_lay.addWidget(self.editor, stretch=1)

        self.register_view_mode("recipes", tr("view.recipes"), editor_page)

        self.menu_view = MenuPlannerView(self, theme=self.theme)
        self.menu_view.menuSaved.connect(self._on_menu_saved)
        self.menu_view.openRecipeRequested.connect(self._on_tree_recipe_selected)
        self.menu_view.openShoppingRequested.connect(self.open_shopping_for_menu)
        self.register_view_mode("menu", tr("view.menu"), self.menu_view)

        self.shopping_view = ShoppingView(self, theme=self.theme)
        self.shopping_view.shoppingListSaved.connect(
            lambda p: self.statusBar().showMessage(f"Einkaufsliste gespeichert: {p.name}", 3000)
        )
        self.register_view_mode(
            "shopping",
            tr("view.shopping"),
            self.shopping_view,
            on_activate=self.shopping_view.rebuild_shopping_list,
        )

        self.pantry_view = PantryView(self, theme=self.theme)
        self.pantry_view.pantrySaved.connect(self._on_pantry_saved)
        self.pantry_view.openRecipeRequested.connect(self._on_tree_recipe_selected)
        self.register_view_mode(
            "pantry",
            tr("view.pantry"),
            self.pantry_view,
            on_activate=self.pantry_view.refresh,
        )

        self.calendar_view = KitchenCalendarView(self, theme=self.theme)
        self.calendar_view.batchesChanged.connect(self._on_batches_changed)
        self.calendar_view.pantryChanged.connect(self._on_calendar_pantry_changed)
        self.calendar_view.openRecipeRequested.connect(self._on_tree_recipe_selected)
        self.calendar_view.openMenuRequested.connect(self.open_file)
        self.calendar_view.printBatchLabelRequested.connect(
            lambda entry: self.open_print_dialog("etiketten", initial_labels=[entry])
        )
        self.register_view_mode(
            "calendar",
            tr("view.calendar"),
            self.calendar_view,
            on_activate=self.calendar_view.refresh,
        )

        # Rechte Seitenleiste: Live-Vorschau (Skalierung, Nährwerte, Bilder, Foto-Import) + Plugin-Tabs
        self.right_tabs = QTabWidget(self.splitter)
        self.right_tabs.setMinimumWidth(280)
        self.recipe_preview = RecipePreviewPanel(self, theme=self.theme)
        self.recipe_preview.mediaUpdated.connect(self._on_media_updated)
        self.recipe_preview.diagnosticClicked.connect(self._on_diagnostic_clicked)
        self.recipe_preview.cleanupRequested.connect(self._on_cleanup_requested)
        self.recipe_preview.scheduleRequested.connect(self.open_schedule_dialog)
        self.recipe_preview.ingredientClicked.connect(self._on_preview_ingredient_clicked)
        self.recipe_preview.sessionSubstitutionsCleared.connect(
            lambda: self.apply_session_substitutions({})
        )
        self.right_tabs.addTab(self.recipe_preview, "Vorschau")

        self.splitter.setSizes([260, 620, 400])
        self.setCentralWidget(self.splitter)

    def _build_menus_and_toolbar(self) -> None:
        self.mode_toolbar = QToolBar("Ansichten", self)
        self.mode_toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.mode_toolbar)

        self._mode_actions: dict[str, QAction] = {}
        for mode_id, label_key in (
            ("recipes", "view.recipes"),
            ("menu", "view.menu"),
            ("shopping", "view.shopping"),
            ("pantry", "view.pantry"),
            ("calendar", "view.calendar"),
        ):
            act = QAction(tr(label_key), self)
            act.setCheckable(True)
            act.triggered.connect(lambda _chk=False, mid=mode_id: self.switch_view_mode(mid))
            self.mode_toolbar.addAction(act)
            self._mode_actions[mode_id] = act
        self._mode_actions["recipes"].setChecked(True)

        self.mode_toolbar.addSeparator()
        act_sched = QAction("🗓 Ansatz / Terminplaner…", self)
        act_sched.setToolTip("Vorwärts-/Rückwärts-Planer, .ics-Export, batches.toml & Etikett")
        act_sched.triggered.connect(self.open_schedule_dialog)
        self.mode_toolbar.addAction(act_sched)

        act_print = QAction("🖨 Drucken & Etiketten…", self)
        act_print.setToolTip("Alltagsdruck (Rezept, Wagenkunde, Pantry-Inventur, DIN-A4-Etiketten)")
        act_print.triggered.connect(lambda: self.open_print_dialog())
        self.mode_toolbar.addAction(act_print)

        mb = self.menuBar()
        mb.setVisible(self.settings.show_menubar)

        m_file = mb.addMenu(tr("menu.file"))
        m_file.addAction("Rezepte-Ordner wählen…", self.choose_recipes_dir)
        m_file.addAction("Neues Rezept…", self.recipe_tree.prompt_new_recipe, QKeySequence("Ctrl+N"))
        m_file.addAction("Neuer Unterordner…", self.recipe_tree.prompt_new_folder)
        m_file.addSeparator()
        m_file.addAction("Rezept öffnen…", self.open_file_dialog, QKeySequence("Ctrl+O"))
        m_file.addAction("Speichern", self.save_current_file, QKeySequence("Ctrl+S"))
        m_file.addAction("Rezept in Ordner verschieben…", self.move_current_recipe)
        m_file.addAction("Foto importieren…", lambda: self.recipe_preview.prompt_import_photo(as_step_image=False))
        m_file.addSeparator()
        m_file.addAction("Drucken & Gläser-Etiketten…", lambda: self.open_print_dialog(), QKeySequence("Ctrl+Shift+P"))
        m_file.addSeparator()
        m_file.addAction("Beenden", self.close, QKeySequence("Ctrl+Q"))

        m_view = mb.addMenu(tr("menu.view"))
        m_view.addAction(tr("view.recipes"), lambda: self.switch_view_mode("recipes"), QKeySequence("Ctrl+1"))
        m_view.addAction(tr("view.menu"), lambda: self.switch_view_mode("menu"), QKeySequence("Ctrl+2"))
        m_view.addAction(tr("view.shopping"), lambda: self.switch_view_mode("shopping"), QKeySequence("Ctrl+3"))
        m_view.addAction(tr("view.pantry"), lambda: self.switch_view_mode("pantry"), QKeySequence("Ctrl+4"))
        m_view.addAction(tr("view.calendar"), lambda: self.switch_view_mode("calendar"), QKeySequence("Ctrl+5"))
        m_view.addSeparator()
        m_view.addAction("Befehlspalette öffnen", self.open_command_palette, QKeySequence("Ctrl+P"))
        m_view.addAction("Menüleiste umschalten", self.toggle_menubar, QKeySequence("Ctrl+M"))
        m_view.addSeparator()

        self.theme_menu: QMenu = m_view.addMenu("Theme")
        self._rebuild_theme_menu()

        self.plugins_menu: QMenu = mb.addMenu(tr("menu.plugins"))

    def _rebuild_theme_menu(self) -> None:
        self.theme_menu.clear()
        for key, theme in sorted(self.themes.items(), key=lambda kv: kv[1].name.lower()):
            act = QAction(theme.name, self)
            act.setCheckable(True)
            act.setChecked(key == self.theme.key)
            act.triggered.connect(lambda _chk=False, k=key: self.select_theme(k))
            self.theme_menu.addAction(act)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+P"), self, activated=self.open_command_palette)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_menubar)
        QShortcut(QKeySequence("Ctrl++"), self, activated=self.editor.zoom_in)
        QShortcut(QKeySequence("Ctrl+-"), self, activated=self.editor.zoom_out)
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.editor.reset_zoom)

    # ------------------------------------------------------------------
    # Ansichts-Umschaltung (kompatibel zu PluginManager.register_view_mode)
    # ------------------------------------------------------------------
    def register_view_mode(
        self,
        mode_id: str,
        label: str,
        widget: QWidget,
        *,
        on_activate: Callable[[], None] | None = None,
    ) -> None:
        if mode_id in self._view_modes:
            self.remove_view_mode(mode_id)
        self.stack.addWidget(widget)
        self._view_modes[mode_id] = (label, widget, on_activate)

    def remove_view_mode(self, mode_id: str) -> None:
        entry = self._view_modes.pop(mode_id, None)
        if entry is None:
            return
        _label, widget, _cb = entry
        self.stack.removeWidget(widget)
        widget.deleteLater()
        if self._active_mode == mode_id:
            self.switch_view_mode("recipes")

    def switch_view_mode(self, mode_id: str) -> None:
        entry = self._view_modes.get(mode_id)
        if entry is None:
            return
        label, widget, on_activate = entry
        self._active_mode = mode_id
        self.stack.setCurrentWidget(widget)
        for mid, act in getattr(self, "_mode_actions", {}).items():
            act.setChecked(mid == mode_id)
        if callable(on_activate):
            on_activate()
        self.statusBar().showMessage(f"Ansicht: {label}", 2500)

    def toggle_view_mode(self, mode_id: str) -> None:
        if self._active_mode == mode_id:
            self.switch_view_mode("recipes")
        else:
            self.switch_view_mode(mode_id)

    # ------------------------------------------------------------------
    # Themes & Plugins (API v2.1)
    # ------------------------------------------------------------------
    def select_theme(self, theme_key: str) -> None:
        theme = self.themes.get(theme_key)
        if theme is None:
            return
        self.theme = theme
        self.settings.theme = theme.key
        self.settings.save()
        self.apply_theme(theme)
        self._rebuild_theme_menu()
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_theme_changed", theme)

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setStyleSheet(
            f"""
            QMainWindow, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QTabWidget::pane {{
                border: 1px solid {theme.toolbar_border};
                background-color: {theme.toolbar_bg};
            }}
            QToolBar {{
                background-color: {theme.toolbar_bg};
                border-bottom: 1px solid {theme.toolbar_border};
                spacing: 4px;
                padding: 3px 6px;
            }}
            QToolButton:checked {{
                background-color: {theme.button_checked};
                border-radius: 4px;
                font-weight: bold;
            }}
            QToolButton:hover {{
                background-color: {theme.button_hover};
                border-radius: 4px;
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 8px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )
        self.header_form.apply_theme(theme)
        self.editor.apply_theme(theme)
        self.recipe_tree.apply_theme(theme)
        self.recipe_preview.apply_theme(theme)
        self.menu_view.apply_theme(theme)
        self.shopping_view.apply_theme(theme)
        self.pantry_view.apply_theme(theme)
        self.calendar_view.apply_theme(theme)

    def _register_core_event_bus(self) -> None:
        """Verdrahtet die entkoppelten Ansichten ausschließlich über den Event-Bus (Leitplanke 2)."""
        self.plugin_manager.register_event(
            "on_menu_changed",
            lambda _path=None: (
                self.shopping_view.refresh(),
                self.calendar_view.refresh(),
            ),
        )
        self.plugin_manager.register_event(
            "on_recipe_saved",
            lambda _path=None: (
                self.shopping_view.rebuild_shopping_list(),
                self.pantry_view.refresh_cookable_recipes(),
            ),
        )
        self.plugin_manager.register_event(
            "on_recipe_moved", lambda _old=None, _new=None: self.menu_view.refresh_menu_list()
        )
        self.plugin_manager.register_event(
            "on_pantry_changed",
            lambda _path=None: (
                self.shopping_view.rebuild_shopping_list(),
                self.calendar_view.refresh(),
            ),
        )
        self.plugin_manager.register_event(
            "on_batches_changed",
            lambda _path=None: self.calendar_view.refresh(),
        )
        self.plugin_manager.register_event(
            "on_recipes_dir_changed",
            lambda folder: (
                self.menu_view.set_recipes_dir(folder),
                self.shopping_view.set_recipes_dir(folder),
                self.pantry_view.set_recipes_dir(folder),
                self.calendar_view.set_recipes_dir(folder),
            ),
        )

    def _load_plugins(self) -> None:
        self.plugin_manager.load_all(disabled_ids=self.settings.disabled_plugins)
        self._register_core_event_bus()
        for key, theme in self.plugin_manager.plugin_themes.items():
            self.themes[key] = theme
        self._rebuild_theme_menu()
        self.plugin_manager.populate_menu(
            self.plugins_menu,
            on_manage=self.open_plugin_manager,
            pinned_ids=self.settings.pinned_plugins,
        )

    def open_plugin_manager(self) -> None:
        dlg = PluginManagerDialog(
            self.plugin_manager.plugins,
            parent=self,
            pinned_ids=self.settings.pinned_plugins,
        )
        if dlg.exec():
            self.settings.disabled_plugins = dlg.disabled_plugin_ids()
            self.settings.pinned_plugins = dlg.pinned_plugin_ids()
            self.settings.save()
            self._load_plugins()

    # ------------------------------------------------------------------
    # Dateien, Rezepte-Ordner & Live-Synchronisation
    # ------------------------------------------------------------------
    def _is_document_dirty(self) -> bool:
        return bool(self.editor.is_dirty or self._header_dirty)

    def _confirm_discard_if_dirty(self) -> bool:
        if not self._is_document_dirty():
            return True
        reply = QMessageBox.question(
            self,
            "Ungespeicherte Änderungen",
            "Das aktuelle Rezept hat ungespeicherte Änderungen. Zuerst speichern?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Save:
            return self.save_current_file()
        return reply == QMessageBox.StandardButton.Discard

    def _update_window_title(self, _dirty: bool = False) -> None:
        marker = " •" if self._is_document_dirty() else ""
        if self.current_file is not None:
            self.setWindowTitle(f"{self.current_file.name}{marker} — {tr('app.title')}")
        else:
            self.setWindowTitle(f"{tr('app.title')}{marker}")

    def _compute_assembled_source(self) -> tuple[str, int]:
        """Liefert `(vollständiger_cook_text, body_zeilen_offset)` für Formular- und Rohtext-Modus."""
        if self.header_form.is_raw_mode:
            return self.editor.toPlainText(), 0
        meta = self.header_form.to_metadata()
        body = self.editor.toPlainText()
        if not meta:
            return body, 0
        fm = dump_frontmatter(meta)
        clean_body = body.lstrip("\r\n")
        stripped_prefix_lines = body[: len(body) - len(clean_body)].count("\n")
        assembled = f"{fm}\n{clean_body}" if clean_body else f"{fm}\n"
        offset = max(0, fm.count("\n") + 1 - stripped_prefix_lines)
        return assembled, offset

    def current_source_text(self) -> str:
        """Liefert den vollständigen `.cook`-Quelltext (inkl. Frontmatter aus dem Formular)."""
        text, _offset = self._compute_assembled_source()
        return text

    def register_ingredient_dialog_footer(self, builder: Callable[..., QWidget | None]) -> None:
        """Erweiterungs-Slot (Spec 001 §4): Plugins können Widgets in die `@Zutat`-Dialog-Fußzeile einhängen."""
        if builder not in self._ingredient_dialog_footers:
            self._ingredient_dialog_footers.append(builder)

    def _on_header_metadata_changed(self) -> None:
        self._header_dirty = True
        self._update_window_title()
        self._header_debounce.start()

    def _on_header_raw_mode_toggled(self, raw: bool) -> None:
        was_dirty = self._is_document_dirty()
        if raw:
            # Formular -> Rohtext: kompletten Quelltext in den Editor übernehmen
            meta = self.header_form.to_metadata()
            body = self.editor.toPlainText()
            if meta:
                fm = dump_frontmatter(meta)
                full_text = f"{fm}\n{body.lstrip(chr(13) + chr(10))}"
            else:
                full_text = body
            self.editor.set_clean_text(full_text)
            if was_dirty:
                self.editor._set_dirty(True)
            self._header_dirty = False
            self._update_window_title()
        else:
            # Rohtext -> Formular: YAML trennen und ins Formular laden
            full_text = self.editor.toPlainText()
            try:
                meta, body, _offset = split_frontmatter_detailed(full_text)
            except (ValueError, TypeError) as exc:
                QMessageBox.warning(
                    self,
                    "YAML-Kopf fehlerhaft",
                    f"Wechsel ins Formular nicht möglich, solange das YAML-Frontmatter fehlerhaft ist:\n\n{exc}",
                )
                self.header_form.set_raw_mode(True, emit_signal=False)
                return
            self.header_form.load_metadata(meta)
            self.editor.set_clean_text(body.lstrip("\r\n"))
            if was_dirty:
                self.editor._set_dirty(True)
            self._header_dirty = False
            self._update_window_title()
        self._refresh_preview_from_current()

    def _refresh_preview_from_current(self) -> None:
        self.recipe_preview.update_from_source(
            self.current_source_text(),
            recipe_path=self.current_file,
            preserve_servings=True,
        )

    def _on_diagnostic_clicked(self, diag: ParseDiagnostic) -> None:
        """Springt per Klick auf eine Diagnose exakt ins Kopffeld oder die richtige Editor-Zeile."""
        self.switch_view_mode("recipes")
        if diag.section == "header" and not self.header_form.is_raw_mode:
            if diag.field_name:
                self.header_form.highlight_field(diag.field_name)
                return
            self.header_form.set_raw_mode(True, emit_signal=True)
            self.editor.jump_to_line(diag.line, diag.col)
            return

        _text, offset = self._compute_assembled_source()
        editor_line = max(1, diag.line - offset)
        self.editor.jump_to_line(editor_line, diag.col)

    def _on_cleanup_requested(self) -> None:
        """1-Klick-Bereinigung automatisch korrigierbarer Timer-/Dezimal-/Tag-Abweichungen."""
        before = self.current_source_text()
        cleaned, count = cleanup_cook_source(before)
        if count <= 0 or cleaned == before:
            self.statusBar().showMessage("Keine automatischen Syntax-Bereinigungen erforderlich.", 3000)
            return

        if self.header_form.is_raw_mode:
            self.editor.setPlainText(cleaned)
        else:
            try:
                meta, body, _offset = split_frontmatter_detailed(cleaned)
                self.header_form.load_metadata(meta)
                self.editor.setPlainText(body.lstrip("\r\n"))
                self._header_dirty = True
            except (ValueError, TypeError):
                self.header_form.set_raw_mode(True, emit_signal=False)
                self.editor.setPlainText(cleaned)

        self._update_window_title()
        self._refresh_preview_from_current()
        self.statusBar().showMessage(
            f"{count} Syntax-Hinweis(e) in der Datei bereinigt (mit Strg+S speichern).",
            4000,
        )

    def _on_editor_sigil_double_clicked(self, etype: str, info: dict) -> None:
        self.open_sigil_dialog(etype, existing=info)

    def _on_editor_sigil_ctrl_clicked(self, etype: str, info: dict) -> None:
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_sigil_ctrl_clicked", etype, info)

    def _on_preview_ingredient_clicked(self, ingredient_name: str) -> None:
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_preview_ingredient_clicked", ingredient_name)

    def apply_session_substitutions(self, substitutions: dict[str, str]) -> None:
        """Aktiviert sitzungsbasierte `&Ersatz`-Tausche für Vorschau & Wagenkunde ohne Dateiänderung."""
        self.recipe_preview.set_session_substitutions(substitutions)
        self.shopping_view.set_session_substitutions(substitutions)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_session_substitutions_changed", dict(substitutions))

    def open_sigil_dialog(self, etype: str, *, existing: dict | None = None) -> None:
        """Öffnet den In-Place-Sigil-Dialog (Neu-Einfügen oder Bearbeiten per Doppelklick)."""
        init = dict(existing or {})
        if not existing:
            selected = self.editor.textCursor().selectedText().replace("\u2029", " ").strip()
            if selected:
                init.setdefault("name", selected)

        replacement = ""
        new_rest_time = ""

        if etype == "ingredient":
            builders = list(self._ingredient_dialog_footers)
            if hasattr(self, "plugin_manager"):
                svc = self.plugin_manager.get_service("ingredient_dialog_footers")
                if isinstance(svc, list):
                    builders.extend(svc)
            dlg = IngredientSigilDialog(
                initial=init,
                recipes_dir=self.recipes_dir,
                theme=self.theme,
                footer_builders=builders,
                parent=self,
            )
            if not dlg.exec():
                if dlg.created_subrecipe_path is not None:
                    self.recipe_tree.refresh()
                return
            if dlg.created_subrecipe_path is not None:
                self.recipe_tree.refresh()
            replacement = dlg.render_sigil()
        elif etype == "cookware":
            dlg = CookwareSigilDialog(initial=init, theme=self.theme, parent=self)
            if not dlg.exec():
                return
            replacement = dlg.render_sigil()
        elif etype == "timer":
            dlg = TimerSigilDialog(initial=init, theme=self.theme, parent=self)
            if not dlg.exec():
                return
            replacement, new_rest_time = dlg.render_result()
        else:
            return

        if existing is not None and "block_number" in existing:
            self.editor.replace_span_in_block(
                int(existing["block_number"]),
                int(existing["start"]),
                int(existing["end"]),
                replacement,
            )
        else:
            cursor = self.editor.textCursor()
            cursor.beginEditBlock()
            cursor.insertText(replacement)
            cursor.endEditBlock()
            self.editor.setTextCursor(cursor)
            self.editor.setFocus()

        if new_rest_time:
            self.header_form.set_rest_time(new_rest_time)
            self._header_dirty = True
            self._update_window_title()
            self._refresh_preview_from_current()

    def _on_tree_recipe_selected(self, path: Path) -> None:
        if self.current_file is not None and path.resolve() == self.current_file.resolve():
            return
        if not self._confirm_discard_if_dirty():
            if self.current_file is not None:
                self.recipe_tree.select_recipe_path(self.current_file)
            return
        self.open_file(path)

    def _on_tree_recipe_created(self, path: Path) -> None:
        self.open_file(path)
        self.editor.setFocus()

    def _on_tree_recipe_renamed(self, old_path: Path, new_path: Path) -> None:
        if self.current_file is not None and self.current_file.resolve() == old_path.resolve():
            self.current_file = new_path.resolve()
            self._update_window_title()
            self.recipe_preview.update_from_source(
                self.current_source_text(),
                recipe_path=self.current_file,
                preserve_servings=True,
            )
        rel_display = (
            new_path.relative_to(self.recipes_dir).as_posix()
            if self.recipes_dir is not None and new_path.is_relative_to(self.recipes_dir)
            else new_path.name
        )
        self.statusBar().showMessage(f"Rezept verschoben/umbenannt: {rel_display}", 3500)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_recipe_moved", old_path, new_path)

    def move_current_recipe(self) -> None:
        """Verschiebt das aktuell geöffnete oder im Baum markierte Rezept in einen anderen Ordner."""
        target = self.current_file or self.recipe_tree.selected_recipe_path()
        if target is None or not target.is_file():
            self.recipe_tree.prompt_move_selected_recipe()
            return
        self.recipe_tree._prompt_move_recipe(target)

    def _on_editor_debounced(self, _text: str) -> None:
        self._refresh_preview_from_current()
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_text_changed_debounced", self.current_source_text())

    def _on_media_updated(self, saved_img: Path) -> None:
        self.recipe_tree.refresh()
        if self.current_file is not None:
            self.recipe_tree.select_recipe_path(self.current_file)
        self.statusBar().showMessage(f"Foto gespeichert: {saved_img.name}", 3500)

    def choose_recipes_dir(self) -> None:
        start = str(self.recipes_dir) if self.recipes_dir and self.recipes_dir.is_dir() else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "Rezepte-Ordner auswählen", start)
        if chosen:
            self.set_recipes_dir(Path(chosen))

    def set_recipes_dir(self, folder: Path) -> None:
        resolved = folder.resolve()
        if not resolved.is_dir():
            return
        self.recipes_dir = resolved
        self.settings.recipes_dir = str(resolved)
        self.settings.save()
        self.recipe_tree.set_root_dir(resolved)
        self.statusBar().showMessage(f"Rezepte-Ordner: {resolved}", 4000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_recipes_dir_changed", resolved)

    def open_file_dialog(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        start = str(self.recipes_dir) if self.recipes_dir and self.recipes_dir.is_dir() else str(Path.home())
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Rezept oder Wochenplan öffnen",
            start,
            "Cooklang (*.cook *.menu);;Alle Dateien (*.*)",
        )
        if chosen:
            self.open_file(Path(chosen))

    def _on_menu_saved(self, menu_path: Path) -> None:
        self.statusBar().showMessage(f"Wochenplan gespeichert: {menu_path.name}", 3000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_menu_changed", menu_path)

    def _on_pantry_saved(self, pantry_path: Path) -> None:
        self.statusBar().showMessage(f"Vorratskammer gespeichert: {pantry_path.name}", 3000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_pantry_changed", pantry_path)

    def _on_batches_changed(self, batches_path: Path) -> None:
        self.statusBar().showMessage(f"Ansätze gespeichert: {batches_path.name}", 3000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_batches_changed", batches_path)

    def _on_calendar_pantry_changed(self, pantry_path: Path) -> None:
        self.pantry_view.refresh()
        self.statusBar().showMessage(f"Vorrat aktualisiert: {pantry_path.name}", 3000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_pantry_changed", pantry_path)

    def open_schedule_dialog(self) -> None:
        """Öffnet den Vorwärts-/Rückwärts-Terminplaner für das aktuelle Rezept oder frei aus dem Katalog."""
        recipe = self.recipe_preview.current_recipe
        dlg = ScheduleBatchDialog(
            recipe=recipe,
            recipes_dir=self.recipes_dir,
            theme=self.theme,
            parent=self,
        )
        dlg.batchSaved.connect(self._on_batches_changed)
        dlg.printLabelRequested.connect(
            lambda entry: self.open_print_dialog("etiketten", initial_labels=[entry])
        )
        dlg.exec()

    def open_print_dialog(
        self,
        initial_mode: str | None = None,
        *,
        initial_labels: list[dict[str, str]] | None = None,
    ) -> None:
        """Öffnet den datengetriebenen Typst-Druck- & Etiketten-Dialog."""
        mode = initial_mode
        if mode is None:
            mode_map = {
                "recipes": "rezept",
                "menu": "wagenkunde",
                "shopping": "wagenkunde",
                "pantry": "pantry",
                "calendar": "etiketten",
            }
            mode = mode_map.get(self._active_mode, "rezept")

        wk_service = (
            self.plugin_manager.get_service("warenkunde") if hasattr(self, "plugin_manager") else None
        )
        dlg = PrintDialog(
            recipes_dir=self.recipes_dir,
            current_recipe_path=self.current_file,
            current_menu_path=self.menu_view.current_menu_path,
            settings=self.settings,
            warenkunde_service=wk_service,
            initial_mode=mode,
            initial_labels=initial_labels,
            theme=self.theme,
            parent=self,
        )
        dlg.exec()

    def open_shopping_for_menu(self, menu_path: Path) -> None:
        self.shopping_view.select_menu_file(menu_path)
        self.switch_view_mode("shopping")

    def open_file(self, path: Path) -> None:
        resolved = path.resolve()
        if not resolved.is_file():
            return
        if resolved.suffix.lower() == ".menu":
            if self.recipes_dir is None:
                self.set_recipes_dir(resolved.parent)
            self.menu_view.refresh_menu_list(select_path=resolved)
            self.switch_view_mode("menu")
            self.statusBar().showMessage(f"Wochenplan geöffnet: {resolved.name}", 3000)
            return
        self.current_file = resolved
        text = resolved.read_text(encoding="utf-8")
        try:
            meta, body, _offset = split_frontmatter_detailed(text)
        except (ValueError, TypeError):
            self.header_form.set_raw_mode(True, emit_signal=False)
            self.editor.set_clean_text(text)
        else:
            self.header_form.set_raw_mode(False, emit_signal=False)
            self.header_form.load_metadata(meta)
            self.editor.set_clean_text(body.lstrip("\r\n"))

        self._header_dirty = False
        self.recipe_preview.update_from_source(
            self.current_source_text(),
            recipe_path=resolved,
            preserve_servings=False,
        )
        self.recipe_tree.select_recipe_path(resolved)
        self._update_window_title()
        self.switch_view_mode("recipes")
        self.statusBar().showMessage(f"Geöffnet: {resolved.name}", 3000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_recipe_opened", resolved)

    def save_current_file(self) -> bool:
        if self.current_file is None:
            start = str(self.recipes_dir) if self.recipes_dir and self.recipes_dir.is_dir() else str(Path.home())
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Rezept speichern",
                start,
                "Cooklang-Rezept (*.cook);;Wochenplan (*.menu)",
            )
            if not chosen:
                return False
            self.current_file = Path(chosen).resolve()

        text = self.current_source_text()
        self.current_file.write_text(text, encoding="utf-8")
        self.editor.mark_saved()
        self._header_dirty = False
        self._update_window_title()
        self.recipe_preview.update_from_source(text, recipe_path=self.current_file, preserve_servings=True)
        self.recipe_tree.refresh()
        self.recipe_tree.select_recipe_path(self.current_file)
        self.statusBar().showMessage(f"Gespeichert: {self.current_file.name}", 2500)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_recipe_saved", self.current_file)
        return True

    def check_current_syntax(self) -> None:
        warns = validate_cook_syntax(self.current_source_text())
        if not warns:
            QMessageBox.information(
                self,
                "Syntax-Prüfung",
                "✓ Keine Verstöße gegen den Cooklang-Hausstandard (CONSTITUTION.md §3) gefunden.",
            )
        else:
            QMessageBox.warning(
                self,
                "Syntax-Prüfung",
                "Gefundene Hinweise:\n\n• " + "\n• ".join(warns),
            )

    # ------------------------------------------------------------------
    # Befehlspalette & Kernbefehle
    # ------------------------------------------------------------------
    def toggle_menubar(self) -> None:
        visible = not self.menuBar().isVisible()
        self.menuBar().setVisible(visible)
        self.settings.show_menubar = visible
        self.settings.save()

    def get_core_commands(self) -> list[PaletteCommand]:
        return [
            PaletteCommand("Rezepte-Ordner wählen…", "", self.choose_recipes_dir, "ordner rezepte pfad"),
            PaletteCommand("Neues Rezept…", "Ctrl+N", self.recipe_tree.prompt_new_recipe, "neu anlegen cook"),
            PaletteCommand("Neuer Unterordner…", "", self.recipe_tree.prompt_new_folder, "ordner anlegen"),
            PaletteCommand("Rezept öffnen…", "Ctrl+O", self.open_file_dialog, "datei open cook"),
            PaletteCommand("Rezept speichern", "Ctrl+S", self.save_current_file, "datei save"),
            PaletteCommand(
                "Rezept in Ordner verschieben…",
                "",
                self.move_current_recipe,
                "verschieben move ordner katalog",
            ),
            PaletteCommand(
                "Foto importieren (Titelbild)…",
                "",
                lambda: self.recipe_preview.prompt_import_photo(as_step_image=False),
                "foto bild cover kamera",
            ),
            PaletteCommand("Cooklang-Syntax prüfen", "", self.check_current_syntax, "syntax pruefen constitution"),
            PaletteCommand("Rezepte-Baum aktualisieren", "", self.recipe_tree.refresh, "reload refresh"),
            PaletteCommand("Ansicht: Rezepte", "Ctrl+1", lambda: self.switch_view_mode("recipes"), "ansicht editor"),
            PaletteCommand("Ansicht: Wochenplan", "Ctrl+2", lambda: self.switch_view_mode("menu"), "ansicht menu"),
            PaletteCommand(
                "Neuen Wochenplan anlegen (Mo–So)",
                "",
                lambda: (self.switch_view_mode("menu"), self.menu_view.create_new_week_plan()),
                "wochenplan neu menu kw",
            ),
            PaletteCommand("Ansicht: Wagenkunde", "Ctrl+3", lambda: self.switch_view_mode("shopping"), "einkauf liste"),
            PaletteCommand(
                "Supermarkt-Gänge (aisle.conf) bearbeiten…",
                "",
                self.shopping_view.edit_aisle_conf,
                "aisle gaenge einkauf sortierung",
            ),
            PaletteCommand("Ansicht: Vorratskammer", "Ctrl+4", lambda: self.switch_view_mode("pantry"), "pantry vorrat"),
            PaletteCommand(
                "Ansicht: Küchen-Kalender",
                "Ctrl+5",
                lambda: self.switch_view_mode("calendar"),
                "kalender radar batches ansaetze ablauf",
            ),
            PaletteCommand(
                "Ansatz starten / Terminplaner…",
                "",
                self.open_schedule_dialog,
                "termin planer rueckwaerts vorwaerts ics ansatz likoer sauerteig",
            ),
            PaletteCommand(
                "Drucken: Einzelrezept / Wagenkunde / Pantry…",
                "Ctrl+Shift+P",
                lambda: self.open_print_dialog(),
                "drucken pdf typst rezept",
            ),
            PaletteCommand(
                "Gläser-Etiketten (DIN A4) drucken…",
                "",
                lambda: self.open_print_dialog("etiketten"),
                "etiketten glaeser gewuerze apotheker a4 typst",
            ),
            PaletteCommand("Plugins verwalten…", "", self.open_plugin_manager, "plugin erweiterung"),
            PaletteCommand("Menüleiste umschalten", "Ctrl+M", self.toggle_menubar, "menue ansicht"),
        ]

    def open_command_palette(self) -> None:
        cmds = list(self.get_core_commands())
        for pcmd in self.plugin_manager.commands:
            cmds.append(
                PaletteCommand(
                    title=pcmd.title,
                    shortcut=pcmd.shortcut,
                    callback=pcmd.callback,
                    keywords=pcmd.keywords,
                )
            )
        palette = CommandPalette(cmds, parent=self)
        palette.popup_centered_on(self)

    def closeEvent(self, event) -> None:
        if not self._confirm_discard_if_dirty():
            event.ignore()
            return
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.run_unload_hooks()
        super().closeEvent(event)
