from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.plugins import PluginManager
from core.regex_store import RegexPatternStore
from core.settings import AppSettings
from core.themes import BUILTIN_THEMES, Theme, load_all_themes
from ui.command_palette import CommandPalette, PaletteCommand
from ui.plugin_dialog import PluginManagerDialog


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
    """Schlankes Grundgerüst für Kochmaschine Desktop (PySide6 + Plugin-API v2.1)."""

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

        self._view_modes: dict[str, tuple[str, QWidget, Callable[[], None] | None]] = {}
        self._active_mode: str = "recipes"

        self.setWindowTitle(tr("app.title"))
        self.resize(1220, 780)

        self._report("Baue Oberfläche…", 0.50)
        self._build_layout()
        self._build_menus_and_toolbar()

        self._report("Lade Plugins (API v2.1)…", 0.70)
        self.plugin_manager = PluginManager(self)
        self._load_plugins()

        self._setup_shortcuts()
        self.apply_theme(self.theme)
        self.statusBar().showMessage("Kochmaschine bereit.")

    # ------------------------------------------------------------------
    # Layout & Grundansichten
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # Linke Seitenleiste (Rezepte-Baum & Plugin-Tabs)
        self.left_tabs = QTabWidget(self.splitter)
        self.left_tabs.setMinimumWidth(200)
        self._recipes_tree_placeholder = _make_placeholder_view(
            "Rezepte-Ordner",
            "Hier folgt der Live-Ordnerbaum für Rezepte/ (Phase 2, Stufe 1).",
        )
        self.left_tabs.addTab(self._recipes_tree_placeholder, tr("view.recipes"))

        # Mitte: QStackedWidget für die 4 Hauptansichten + Plugin-Ansichten
        self.stack = QStackedWidget(self.splitter)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(
            "Cooklang-Rezept (.cook) hier bearbeiten oder über Datei → Rezepte-Ordner öffnen…"
        )
        self.register_view_mode("recipes", tr("view.recipes"), self.editor)
        self.register_view_mode(
            "menu",
            tr("view.menu"),
            _make_placeholder_view("Wochenplaner (.menu)", "Wochenraster Mo–So (Phase 2, Stufe 2)."),
        )
        self.register_view_mode(
            "shopping",
            tr("view.shopping"),
            _make_placeholder_view(
                "Wagenkunde (Einkaufsliste)",
                "Gruppiert nach config/aisle.conf (Phase 2, Stufe 2).",
            ),
        )
        self.register_view_mode(
            "pantry",
            tr("view.pantry"),
            _make_placeholder_view(
                "Vorratskammer (pantry.toml)",
                "Bestände, Ablaufdaten & Rezept-Abgleich (Phase 2, Stufe 3).",
            ),
        )

        # Rechte Seitenleiste (Vorschau / Warenkunde-Hinweise / Plugin-Tabs)
        self.right_tabs = QTabWidget(self.splitter)
        self.right_tabs.setMinimumWidth(220)
        self._preview_placeholder = _make_placeholder_view(
            "Live-Vorschau",
            "Portionsskalierung, Nährwert-Leiste und Rezeptbild (Phase 2, Stufe 1).",
        )
        self.right_tabs.addTab(self._preview_placeholder, "Vorschau")

        self.splitter.setSizes([250, 650, 320])
        self.setCentralWidget(self.splitter)

    def _build_menus_and_toolbar(self) -> None:
        # Kompakte Ansichten-Toolbar
        self.mode_toolbar = QToolBar("Ansichten", self)
        self.mode_toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.mode_toolbar)

        self._mode_actions: dict[str, QAction] = {}
        for mode_id, label_key in (
            ("recipes", "view.recipes"),
            ("menu", "view.menu"),
            ("shopping", "view.shopping"),
            ("pantry", "view.pantry"),
        ):
            act = QAction(tr(label_key), self)
            act.setCheckable(True)
            act.triggered.connect(lambda _chk=False, mid=mode_id: self.switch_view_mode(mid))
            self.mode_toolbar.addAction(act)
            self._mode_actions[mode_id] = act
        self._mode_actions["recipes"].setChecked(True)

        # Menüleiste
        mb = self.menuBar()
        mb.setVisible(self.settings.show_menubar)

        m_file = mb.addMenu(tr("menu.file"))
        m_file.addAction("Rezepte-Ordner wählen…", self.choose_recipes_dir)
        m_file.addAction("Rezept öffnen…", self.open_file_dialog, QKeySequence("Ctrl+O"))
        m_file.addAction("Speichern", self.save_current_file, QKeySequence("Ctrl+S"))
        m_file.addSeparator()
        m_file.addAction("Beenden", self.close, QKeySequence("Ctrl+Q"))

        m_view = mb.addMenu(tr("menu.view"))
        m_view.addAction(tr("view.recipes"), lambda: self.switch_view_mode("recipes"), QKeySequence("Ctrl+1"))
        m_view.addAction(tr("view.menu"), lambda: self.switch_view_mode("menu"), QKeySequence("Ctrl+2"))
        m_view.addAction(tr("view.shopping"), lambda: self.switch_view_mode("shopping"), QKeySequence("Ctrl+3"))
        m_view.addAction(tr("view.pantry"), lambda: self.switch_view_mode("pantry"), QKeySequence("Ctrl+4"))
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
            QPlainTextEdit {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.paper_border};
                selection-background-color: {theme.selection_bg};
                padding: 10px;
                font-family: 'Cascadia Mono', 'Consolas', monospace;
                font-size: 13px;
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
            """
        )

    def _load_plugins(self) -> None:
        self.plugin_manager.load_all(disabled_ids=self.settings.disabled_plugins)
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
    # Dateien & Rezepte-Ordner
    # ------------------------------------------------------------------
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
        self.statusBar().showMessage(f"Rezepte-Ordner: {resolved}", 4000)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_recipes_dir_changed", resolved)

    def open_file_dialog(self) -> None:
        start = str(self.recipes_dir) if self.recipes_dir and self.recipes_dir.is_dir() else str(Path.home())
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Rezept oder Wochenplan öffnen",
            start,
            "Cooklang (*.cook *.menu);;Alle Dateien (*.*)",
        )
        if chosen:
            self.open_file(Path(chosen))

    def open_file(self, path: Path) -> None:
        resolved = path.resolve()
        if not resolved.is_file():
            return
        self.current_file = resolved
        self.editor.setPlainText(resolved.read_text(encoding="utf-8"))
        self.setWindowTitle(f"{resolved.name} — {tr('app.title')}")
        self.switch_view_mode("recipes")
        self.statusBar().showMessage(f"Geöffnet: {resolved}", 3000)

    def save_current_file(self) -> None:
        if self.current_file is None:
            start = str(self.recipes_dir) if self.recipes_dir and self.recipes_dir.is_dir() else str(Path.home())
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Rezept speichern",
                start,
                "Cooklang-Rezept (*.cook);;Wochenplan (*.menu)",
            )
            if not chosen:
                return
            self.current_file = Path(chosen).resolve()

        self.current_file.write_text(self.editor.toPlainText(), encoding="utf-8")
        self.setWindowTitle(f"{self.current_file.name} — {tr('app.title')}")
        self.statusBar().showMessage(f"Gespeichert: {self.current_file.name}", 2500)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_recipe_saved", self.current_file)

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
            PaletteCommand("Rezept öffnen…", "Ctrl+O", self.open_file_dialog, "datei open cook"),
            PaletteCommand("Rezept speichern", "Ctrl+S", self.save_current_file, "datei save"),
            PaletteCommand("Ansicht: Rezepte", "Ctrl+1", lambda: self.switch_view_mode("recipes"), "ansicht editor"),
            PaletteCommand("Ansicht: Wochenplan", "Ctrl+2", lambda: self.switch_view_mode("menu"), "ansicht menu"),
            PaletteCommand("Ansicht: Wagenkunde", "Ctrl+3", lambda: self.switch_view_mode("shopping"), "einkauf liste"),
            PaletteCommand("Ansicht: Vorratskammer", "Ctrl+4", lambda: self.switch_view_mode("pantry"), "pantry vorrat"),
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
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.run_unload_hooks()
        super().closeEvent(event)
