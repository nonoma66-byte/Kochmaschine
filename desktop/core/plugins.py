from __future__ import annotations

import importlib.util
import json
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QPushButton

from core.settings import get_app_base_dir, get_user_data_dir

CATEGORY_ORDER: tuple[str, ...] = (
    "Lektorat",
    "Quellen & Medien",
    "Optik & UI",
    "Werkzeuge",
    "Audio & Sprache",
    "Büro & Post",
    "KI",
)

# Automatische Kategorie-Zuordnung für bestehende Plugins ohne eigenes "category" in PLUGIN_META
_DEFAULT_CATEGORIES: dict[str, str] = {
    "fuellwoerter": "Lektorat",
    "mikrotypografie": "Lektorat",
    "format_pruefung": "Lektorat",
    "fussnoten_bereinigen": "Lektorat",
    "bilder": "Quellen & Medien",
    "url_to_bib": "Quellen & Medien",
    "bib_editor": "Quellen & Medien",
    "daisy_wheel": "Optik & UI",
    "chassis_picker": "Optik & UI",
    "sound_picker": "Optik & UI",
    "theme_editor": "Optik & UI",
    "shortcut_drawer": "Optik & UI",
    "blindtext": "Werkzeuge",
    "openthesaurus": "Werkzeuge",
    "papier_vorschau": "Werkzeuge",
}


def get_plugin_dirs() -> list[Path]:
    """Liefert alle Plugin-Suchordner (Monorepo-`plugins/`, App-`plugins/` & Benutzerordner)."""
    dirs: list[Path] = []
    seen: set[Path] = set()

    base = get_app_base_dir()
    monorepo_plugins = base.parent / "plugins"
    app_plugins = base / "plugins"
    user_plugins = get_user_data_dir() / "plugins"

    app_plugins.mkdir(parents=True, exist_ok=True)
    user_plugins.mkdir(parents=True, exist_ok=True)

    for cand in (monorepo_plugins, app_plugins, user_plugins):
        if cand.is_dir():
            resolved = cand.resolve()
            if resolved not in seen:
                seen.add(resolved)
                dirs.append(cand)
    return dirs


class _BackgroundWorker(QThread):
    """Zentraler Hintergrund-Thread für Plugin-Aufgaben (Netzwerk, CLI-Tools, KI)."""

    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any], parent=None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
            self.finished_ok.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


@dataclass
class PluginCommand:
    plugin_id: str
    title: str
    callback: Callable[[], Any]
    shortcut: str = ""
    keywords: str = ""
    menu_label: str | None = None
    category: str = "Sonstiges"


@dataclass
class PluginInfo:
    plugin_id: str
    name: str
    version: str = "1.0"
    description: str = ""
    category: str = "Sonstiges"
    admin_only: bool = False
    modes: list[str] = field(default_factory=list)
    path: Path | None = None
    error: str | None = None
    enabled: bool = True
    hidden_reason: str = ""


class AppContext:
    """Offizielle Schnittstelle (API v2.1), die jedes Plugin in register(ctx) erhält."""

    def __init__(self, manager: PluginManager, plugin_id: str, category: str = "Sonstiges"):
        self._manager = manager
        self.plugin_id = plugin_id
        self._category = category

    # --- Direktzugriff auf Kern-Objekte & Status (v2.1) ---
    @property
    def window(self):
        return self._manager.window

    @property
    def editor(self):
        return self._manager.window.editor

    @property
    def analyzer(self):
        """Liefert den DocumentAnalyzer des Editors (oder None)."""
        return getattr(self.editor, "analyzer", None)

    @property
    def project(self):
        return getattr(self._manager.window, "project", None)

    @property
    def current_doc(self):
        return getattr(self._manager.window, "current_doc", None)

    @property
    def theme(self):
        """Liefert das aktuell aktive Theme-Objekt."""
        return getattr(self._manager.window, "theme", None)

    @property
    def is_admin(self) -> bool:
        """True zuhause (unverwaltet) oder im Büro mit --admin; False im gesperrten Büro-Normalbetrieb."""
        return bool(self._manager.is_admin)

    @property
    def app_mode(self) -> str:
        """Aktiver Anwendungsmodus: 'publication' oder 'office'."""
        return str(self._manager.app_mode)

    @property
    def data_dir(self) -> Path:
        """Beschreibbarer Datenordner für größere Plugin-Daten (z. B. Modelle, Caches)."""
        folder = get_user_data_dir() / "plugin_data" / self.plugin_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    @property
    def bib_path(self) -> Path | None:
        proj = self.project
        if proj is not None:
            root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
            if root:
                return root / "literatur.bib"
        doc = self.current_doc
        if doc is not None and getattr(doc, "path", None):
            return doc.path.parent / "literatur.bib"
        return None

    @property
    def lexicon(self):
        panel = getattr(self._manager.window, "lexicon_panel", None)
        return getattr(panel, "lexicon", None) if panel else None

    @property
    def timeline(self):
        """Liefert die ProjectTimeline (zeitschiene.yaml) des aktuellen Projekts, falls offen."""
        proj = self.project
        if proj is None:
            return None
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        if not root:
            return None
        try:
            from core.timeline import ProjectTimeline

            if hasattr(ProjectTimeline, "load"):
                return ProjectTimeline.load(root)
            return ProjectTimeline(root)
        except Exception:
            traceback.print_exc()
            return None

    @property
    def regex_store(self):
        """Liefert den gemeinsamen Regex-Verlauf & Favoriten-Speicher (regex_patterns.json)."""
        existing = getattr(self._manager.window, "regex_store", None)
        if existing is not None:
            return existing
        store = getattr(self._manager, "_regex_store", None)
        if store is None:
            from core.regex_store import RegexPatternStore

            store = RegexPatternStore()
            self._manager._regex_store = store
        return store

    # --- Befehle, Menüs, Events & Services ---
    def add_command(
        self,
        title: str,
        callback: Callable[[], Any],
        shortcut: str = "",
        keywords: str = "",
        menu_label: str | None = None,
        category: str | None = None,
    ) -> None:
        """Registriert einen Befehl für Plugins-Menü, Befehlspalette (Strg+P) und optional Shortcut."""
        cmd = PluginCommand(
            plugin_id=self.plugin_id,
            title=title,
            callback=callback,
            shortcut=shortcut,
            keywords=keywords,
            menu_label=menu_label,
            category=(category or self._category or "Sonstiges").strip() or "Sonstiges",
        )
        self._manager.register_command(cmd)

    def get_all_commands(self) -> list[dict[str, str]]:
        """Liefert alle Kern- und Plugin-Befehle inkl. Shortcuts (z. B. für Shortcut-Spickzettel)."""
        result: list[dict[str, str]] = []
        if hasattr(self.window, "get_core_commands"):
            for cmd in self.window.get_core_commands():
                result.append(
                    {
                        "source": "core",
                        "title": cmd.title,
                        "shortcut": cmd.shortcut,
                        "keywords": cmd.keywords,
                    }
                )
        for pcmd in self._manager.commands:
            result.append(
                {
                    "source": pcmd.plugin_id,
                    "title": pcmd.title,
                    "shortcut": pcmd.shortcut,
                    "keywords": pcmd.keywords,
                }
            )
        return result

    def add_context_menu_hook(self, hook_fn: Callable[[Any, Any], None]) -> None:
        """Hängt eine Funktion hook_fn(menu, editor) ins Rechtsklick-Menü des Editors ein."""
        if hasattr(self.editor, "add_context_menu_hook"):
            self.editor.add_context_menu_hook(hook_fn)

    def on(self, event_name: str, callback: Callable[..., Any]) -> None:
        """Abonniert App-Events: on_project_opened, on_document_opened, on_document_saved,
        on_text_changed_debounced, on_export_options, on_after_export, on_theme_changed."""
        self._manager.register_event(event_name, callback)

    def emit(self, event_name: str, *args: Any, **kwargs: Any) -> None:
        """Sendet ein Event über den Plugin-Event-Bus (auch für eigene Plugin-Events)."""
        self._manager.emit(event_name, *args, **kwargs)

    def register_service(self, name: str, service: Any) -> None:
        """Registriert einen benannten Service für andere Plugins (z. B. 'warenkunde')."""
        self._manager.register_service(name, service)

    def get_service(self, name: str, default: Any = None) -> Any:
        """Liefert einen von einem anderen Plugin registrierten Service oder default."""
        return self._manager.get_service(name, default)

    def on_unload(self, callback: Callable[[], Any]) -> None:
        """Registriert eine Aufräumfunktion (wird beim Deaktivieren/Neuladen und Beenden aufgerufen)."""
        self._manager.register_unload_hook(callback)

    # --- Themes & Mechanik ---
    def register_theme(self, theme) -> None:
        """Registriert ein zusätzliches Theme-Objekt und aktualisiert die Theme-Auswahl."""
        self._manager.register_theme(theme)

    def register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None:
        """Registriert eine eigene 60-FPS-Zeichenroutine für theme.typebar_style (z. B. 'daisywheel')."""
        self._manager.register_typebar_renderer(style_name, draw_fn)

    # --- Interaktives Papier ---
    def register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None:
        """Registriert einen Bearbeitungs-Handler für Djot-Elemente ('image', 'citation', 'footnote', ...)."""
        self._manager.register_element_handler(element_type, callback)

    def register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None:
        """Registriert einen Hover-Tooltip-Provider (liefert HTML/Text) für ein Djot-Element (z. B. 'citation', 'div:rezept')."""
        self._manager.register_hover_provider(element_type, callback)

    def register_capsule_provider(
        self,
        div_class: str,
        *,
        label_fn: Callable[[str, Any], tuple[str, str]] | None = None,
        icon: str = "◆",
    ) -> None:
        """Registriert eine ::: <div_class>-Klasse für automatisches Kapsel-Folding im Editor (z. B. 'einblendung', 'rezept')."""
        self._manager.register_capsule_provider(div_class, label_fn=label_fn, icon=icon)

    # --- Export-, Import- & Metadaten-Hooks (v2.1) ---
    def register_export_preprocessor(
        self,
        fn: Callable[[str, Any], str],
        priority: int = 50,
    ) -> None:
        """Wandelt Plugin-Blöcke (z. B. ::: rezept) vor Pandoc in Djot oder Raw-Typst um."""
        self._manager.register_export_preprocessor(fn, priority=priority)

    def register_import_postprocessor(
        self,
        fn: Callable[[str, str], str],
        priority: int = 50,
    ) -> None:
        """Bereinigt oder transformiert Djot-Text direkt nach Import oder bereinigtem Einfügen."""
        self._manager.register_import_postprocessor(fn, priority=priority)

    def register_metadata_schema(
        self,
        schema_id: str,
        title: str,
        fields: list[dict[str, Any]],
    ) -> None:
        """Registriert ein Zusatz-Metadaten-Schema für den YAML-Kopf im linken Projektpanel."""
        self._manager.register_metadata_schema(self.plugin_id, schema_id, title, fields)

    def add_bib_entry(
        self,
        entry_type: str,
        key: str,
        fields: dict[str, str],
        bib_path: Path | None = None,
    ) -> tuple[bool, str]:
        """Schreibt einen BibTeX-Eintrag dublettensicher in literatur.bib."""
        target = bib_path or self.bib_path
        if target is None:
            return False, "Kein Projekt oder Dokument geöffnet (kein Pfad für literatur.bib)."

        clean_key = (key or "").strip()
        if not clean_key or any(ch.isspace() or ch in ",{}" for ch in clean_key):
            return False, f"Ungültiger Citation-Key: '{clean_key}'."

        try:
            from ui.bib_dialog import parse_bib_entries

            existing = parse_bib_entries(target) if target.exists() else []
            existing_keys = {str(e.get("key", "")).strip().lower() for e in existing if e.get("key")}
            if clean_key.lower() in existing_keys:
                return False, f"Citation-Key '{clean_key}' existiert bereits in {target.name}."

            pairs = [(str(k).strip(), str(v).strip()) for k, v in fields.items() if str(k).strip() and str(v).strip()]
            if not pairs:
                return False, "Keine auswertbaren BibTeX-Felder angegeben."

            body = ",\n".join(f"  {k} = {{{v}}}" for k, v in pairs)
            entry_text = f"@{(entry_type or 'misc').strip()}{{{clean_key},\n{body}\n}}"

            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as fh:
                fh.write(f"\n{entry_text}\n")
            return True, f"Eintrag @{clean_key} in {target.name} gespeichert."
        except Exception as exc:
            return False, str(exc)

    # --- Ansichten, UI-Erweiterungen & Hintergrund-Threads ---
    def register_view_mode(
        self,
        mode_id: str,
        label: str,
        widget,
        shortcut: str = "",
        on_activate: Callable[[], Any] | None = None,
    ) -> None:
        """Registriert eine alternative Hauptansicht im mittleren QStackedWidget (z. B. Papier-Vorschau)."""
        self._manager.register_view_mode(
            plugin_id=self.plugin_id,
            mode_id=mode_id,
            label=label,
            widget=widget,
            shortcut=shortcut,
            on_activate=on_activate,
            category=self._category,
        )

    def switch_view_mode(self, mode_id: str = "editor") -> None:
        """Wechselt die mittlere Hauptansicht (z. B. zurück auf 'editor' oder auf ein Plugin-View)."""
        if hasattr(self.window, "switch_view_mode"):
            self.window.switch_view_mode(mode_id)

    def add_panel_tab(self, side: str, widget, title: str) -> None:
        """Fügt einen eigenen Tab links ('left') oder rechts ('right') ein (wird beim Neuladen abgeräumt)."""
        self._manager.add_panel_tab(side, widget, title)

    def add_panel_button(
        self,
        panel: str,
        label: str,
        callback: Callable[[], Any],
        tooltip: str = "",
    ):
        """Hängt einen Button an ein Seitenpanel ('notes', 'tools', 'view', 'project') und räumt ihn sauber ab."""
        return self._manager.add_panel_button(panel, label, callback, tooltip=tooltip)

    def add_status_widget(self, widget) -> None:
        """Fügt ein dauerhaftes Widget in die Statusleiste ein (wird beim Neuladen abgeräumt)."""
        self._manager.add_status_widget(widget)

    def run_background(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> _BackgroundWorker:
        """Führt fn() in einem sicheren QThread aus und liefert das Ergebnis an den UI-Thread zurück."""
        return self._manager.run_background(fn, on_done=on_done, on_error=on_error)

    def render_typst(
        self,
        template: str | Path,
        output_pdf: str | Path,
        *,
        inputs: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        root_dir: str | Path | None = None,
        font_paths: list[Path] | None = None,
        cwd: str | Path | None = None,
    ):
        """Kompiliert eine Typst-Vorlage (optional mit JSON-Daten) über den konfigurierten Typst-Pfad."""
        from core.typst_runner import render_typst as _render_typst

        settings = getattr(self.window, "settings", None)
        typst_bin = None
        if settings is not None:
            typst_bin = (settings.tool_paths.get("typst") or "").strip() or None

        return _render_typst(
            template=Path(template),
            output_pdf=Path(output_pdf),
            inputs=inputs,
            data=data,
            typst_bin=typst_bin,
            root_dir=Path(root_dir) if root_dir else None,
            font_paths=font_paths,
            cwd=Path(cwd) if cwd else None,
        )

    # --- Editor-Helfer ---
    def get_text(self) -> str:
        return self.editor.toPlainText()

    def get_selection(self) -> str:
        return self.editor.textCursor().selectedText().replace("\u2029", "\n")

    def insert_text(self, text: str) -> None:
        cursor = self.editor.textCursor()
        cursor.insertText(text)
        self.editor.setFocus()

    def replace_selection(self, text: str) -> None:
        cursor = self.editor.textCursor()
        cursor.insertText(text)
        self.editor.setFocus()

    def set_highlights(self, ranges: list[tuple[int, int]], color: str = "#F3E5AB") -> None:
        """Hebt Textbereiche [(start, length), ...] farbig im Editor hervor."""
        if hasattr(self.editor, "set_plugin_highlights"):
            self.editor.set_plugin_highlights(self.plugin_id, ranges, color)

    def clear_highlights(self) -> None:
        if hasattr(self.editor, "clear_plugin_highlights"):
            self.editor.clear_plugin_highlights(self.plugin_id)

    def add_completer_words(self, words: list[str] | set[str]) -> None:
        """Fügt dem Ghostwriter-Completer zusätzliche Vorschlagswörter hinzu."""
        completer = getattr(self.editor, "completer", None)
        if completer and hasattr(completer, "priority_words"):
            completer.priority_words.update(str(w).strip() for w in words if str(w).strip())

    # --- Status & globale / projektbezogene Plugin-Einstellungen ---
    def show_status(self, message: str, timeout_ms: int = 3500) -> None:
        sb = self.window.statusBar()
        if sb:
            sb.showMessage(message, timeout_ms)

    def _config_path(self) -> Path:
        cfg_dir = get_user_data_dir() / "plugin_configs"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        return cfg_dir / f"{self.plugin_id}.json"

    def load_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]:
        """Lädt globale Plugin-Einstellungen aus <user_data_dir>/plugin_configs/."""
        path = self._config_path()
        base = dict(default or {})
        if not path.exists():
            return base
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                base.update(data)
        except (OSError, ValueError):
            pass
        return base

    def save_config(self, data: dict[str, Any]) -> None:
        """Speichert globale Plugin-Einstellungen als JSON im Benutzerordner."""
        path = self._config_path()
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _project_yaml_path(self) -> Path | None:
        proj = self.project
        if proj is None:
            return None
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        return (root / "projekt.yaml") if root else None

    def load_project_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]:
        """Lädt projektbezogene Plugin-Daten unter plugins.<plugin_id> aus projekt.yaml."""
        base = dict(default or {})
        yaml_path = self._project_yaml_path()
        if yaml_path is None or not yaml_path.exists():
            return base
        try:
            raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
            if isinstance(raw, dict):
                plugins_sec = raw.get("plugins")
                if isinstance(plugins_sec, dict):
                    own = plugins_sec.get(self.plugin_id)
                    if isinstance(own, dict):
                        base.update(own)
        except (OSError, yaml.YAMLError):
            pass
        return base

    def save_project_config(self, data: dict[str, Any]) -> bool:
        """Speichert projektbezogene Plugin-Daten unter plugins.<plugin_id> in projekt.yaml."""
        yaml_path = self._project_yaml_path()
        if yaml_path is None:
            return False
        try:
            raw: dict[str, Any] = {}
            if yaml_path.exists():
                loaded = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
            plugins_sec = raw.setdefault("plugins", {})
            if not isinstance(plugins_sec, dict):
                plugins_sec = {}
                raw["plugins"] = plugins_sec
            plugins_sec[self.plugin_id] = dict(data)
            yaml_path.write_text(
                yaml.safe_dump(raw, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            return True
        except (OSError, yaml.YAMLError):
            traceback.print_exc()
            return False


class PluginManager:
    """Lädt .py- und .pyc-Plugins (API v2.1), verwaltet Kategorien, Pinning, Hooks & Rechte."""

    def __init__(self, window, is_admin: bool = True, app_mode: str = "publication"):
        self.window = window
        self.is_admin = is_admin
        self.app_mode = app_mode

        self.plugins: list[PluginInfo] = []
        self.commands: list[PluginCommand] = []
        self._events: dict[str, list[Callable[..., Any]]] = {}
        self._shortcuts: list[QShortcut] = []
        self._unload_hooks: list[Callable[[], Any]] = []
        self._workers: list[_BackgroundWorker] = []

        # Registries v2.0 / v2.1
        self.plugin_themes: dict[str, Any] = {}
        self.typebar_renderers: dict[str, Callable[..., Any]] = {}
        self.element_handlers: dict[str, list[Callable[..., Any]]] = {}
        self.hover_providers: dict[str, list[Callable[..., str | None]]] = {}
        self.capsule_providers: dict[str, dict[str, Any]] = {}
        self._export_preprocessors: list[tuple[int, Callable[[str, Any], str]]] = []
        self._import_postprocessors: list[tuple[int, Callable[[str, str], str]]] = []
        self.metadata_schemas: dict[str, dict[str, Any]] = {}
        self._services: dict[str, Any] = {}

        self._view_mode_ids: list[str] = []
        self._panel_tabs: list[tuple[Any, Any]] = []
        self._panel_buttons: list[QPushButton] = []
        self._status_widgets: list[Any] = []

    def run_unload_hooks(self) -> None:
        """Führt alle registrierten on_unload-Callbacks sicher aus."""
        for cb in list(self._unload_hooks):
            try:
                cb()
            except Exception:
                traceback.print_exc()
        self._unload_hooks.clear()

    def clear_loaded(self) -> None:
        """Entfernt alle geladenen Plugin-Befehle, Shortcuts, Events, Views, Tabs, Buttons & Hooks."""
        self.run_unload_hooks()

        for sc in self._shortcuts:
            sc.setParent(None)
            sc.deleteLater()
        self._shortcuts.clear()
        self.commands.clear()
        self._events.clear()
        self.plugins.clear()

        # Plugin-Ansichten aus dem QStackedWidget abräumen
        if hasattr(self.window, "remove_view_mode"):
            for mode_id in list(self._view_mode_ids):
                self.window.remove_view_mode(mode_id)
        self._view_mode_ids.clear()

        # Plugin-Tabs aus linkem/rechtem Panel entfernen
        for tab_widget, widget in list(self._panel_tabs):
            idx = tab_widget.indexOf(widget)
            if idx >= 0:
                tab_widget.removeTab(idx)
            widget.deleteLater()
        self._panel_tabs.clear()

        # Offizielle Panel-Buttons abräumen
        for btn in list(self._panel_buttons):
            btn.setParent(None)
            btn.deleteLater()
        self._panel_buttons.clear()

        # Statusleisten-Widgets entfernen
        sb = self.window.statusBar()
        for widget in list(self._status_widgets):
            if sb is not None:
                sb.removeWidget(widget)
            widget.deleteLater()
        self._status_widgets.clear()

        # Registries & Editor-Hooks leeren
        self.plugin_themes.clear()
        self.typebar_renderers.clear()
        self.element_handlers.clear()
        self.hover_providers.clear()
        self.capsule_providers.clear()
        if hasattr(self.window, "editor") and hasattr(self.window.editor, "capsule_manager"):
            self.window.editor.capsule_manager.set_plugin_providers({})
        self._export_preprocessors.clear()
        self._import_postprocessors.clear()
        self.metadata_schemas.clear()
        self._services.clear()

        editor = self.window.editor
        if hasattr(editor, "_plugin_context_menu_hooks"):
            editor._plugin_context_menu_hooks.clear()
        if hasattr(editor, "_plugin_highlights"):
            editor._plugin_highlights.clear()
            editor._apply_plugin_highlights()
        if hasattr(editor, "clear_plugin_typebar_renderers"):
            editor.clear_plugin_typebar_renderers()

    def register_command(self, cmd: PluginCommand) -> None:
        self.commands.append(cmd)
        if cmd.shortcut:
            sc = QShortcut(QKeySequence(cmd.shortcut), self.window)
            sc.activated.connect(cmd.callback)
            self._shortcuts.append(sc)

    def register_event(self, event_name: str, callback: Callable[..., Any]) -> None:
        self._events.setdefault(event_name, []).append(callback)

    def register_unload_hook(self, callback: Callable[[], Any]) -> None:
        if callback not in self._unload_hooks:
            self._unload_hooks.append(callback)

    def register_theme(self, theme) -> None:
        key = getattr(theme, "key", None)
        if key:
            self.plugin_themes[str(key)] = theme

    def register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None:
        name = str(style_name).strip()
        if not name or not callable(draw_fn):
            return
        self.typebar_renderers[name] = draw_fn
        if hasattr(self.window.editor, "register_typebar_renderer"):
            self.window.editor.register_typebar_renderer(name, draw_fn)

    def register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None:
        etype = str(element_type).strip().lower()
        if etype and callable(callback):
            self.element_handlers.setdefault(etype, []).append(callback)

    def register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None:
        etype = str(element_type).strip().lower()
        if etype and callable(callback):
            self.hover_providers.setdefault(etype, []).append(callback)

    def register_capsule_provider(
        self,
        div_class: str,
        *,
        label_fn: Callable[[str, Any], tuple[str, str]] | None = None,
        icon: str = "◆",
    ) -> None:
        cls_key = str(div_class or "").strip().lstrip(".").lower()
        if not cls_key:
            return
        self.capsule_providers[cls_key] = {
            "label_fn": label_fn,
            "icon": str(icon or "◆"),
        }
        if hasattr(self.window, "editor") and hasattr(self.window.editor, "capsule_manager"):
            self.window.editor.capsule_manager.set_plugin_providers(self.capsule_providers)

    def register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None:
        if callable(fn):
            self._export_preprocessors.append((int(priority), fn))
            self._export_preprocessors.sort(key=lambda item: item[0])

    def register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None:
        if callable(fn):
            self._import_postprocessors.append((int(priority), fn))
            self._import_postprocessors.sort(key=lambda item: item[0])

    def run_export_preprocessors(self, djot_text: str, options: Any) -> str:
        """Führt alle registrierten Export-Preprocessoren nach Priorität aus."""
        text = djot_text
        for _prio, fn in self._export_preprocessors:
            try:
                res = fn(text, options)
                if isinstance(res, str):
                    text = res
            except Exception:
                traceback.print_exc()
        return text

    def run_import_postprocessors(self, djot_text: str, source_kind: str = "import") -> str:
        """Führt alle registrierten Import-Postprocessoren nach Priorität aus."""
        text = djot_text
        for _prio, fn in self._import_postprocessors:
            try:
                res = fn(text, source_kind)
                if isinstance(res, str):
                    text = res
            except Exception:
                traceback.print_exc()
        return text

    def register_metadata_schema(
        self,
        plugin_id: str,
        schema_id: str,
        title: str,
        fields: list[dict[str, Any]],
    ) -> None:
        sid = str(schema_id).strip()
        if not sid:
            return
        self.metadata_schemas[sid] = {
            "plugin_id": plugin_id,
            "schema_id": sid,
            "title": str(title or sid),
            "fields": list(fields),
        }

    def register_view_mode(
        self,
        plugin_id: str,
        mode_id: str,
        label: str,
        widget,
        shortcut: str = "",
        on_activate: Callable[[], Any] | None = None,
        category: str = "Werkzeuge",
    ) -> None:
        if not hasattr(self.window, "register_view_mode"):
            return
        self.window.register_view_mode(mode_id, label, widget, on_activate=on_activate)
        self._view_mode_ids.append(mode_id)
        self.register_command(
            PluginCommand(
                plugin_id=plugin_id,
                title=f"Ansicht umschalten: {label}",
                callback=lambda mid=mode_id: self.window.toggle_view_mode(mid),
                shortcut=shortcut,
                keywords=f"ansicht view {label.lower()} {mode_id.lower()}",
                category=category,
            )
        )

    def add_panel_tab(self, side: str, widget, title: str) -> None:
        target = self.window.left_tabs if str(side).lower() == "left" else self.window.right_tabs
        target.addTab(widget, title)
        self._panel_tabs.append((target, widget))

    def add_panel_button(
        self,
        panel: str,
        label: str,
        callback: Callable[[], Any],
        tooltip: str = "",
    ) -> QPushButton | None:
        panel_map = {
            "notes": getattr(self.window, "notes_panel", None),
            "tools": getattr(self.window, "tools_panel", None),
            "view": getattr(self.window, "view_panel", None),
            "project": getattr(self.window, "project_tree", None),
        }
        target = panel_map.get(str(panel).lower())
        if target is None or target.layout() is None:
            return None

        btn = QPushButton(label, target)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            btn.setToolTip(tooltip)
        btn.clicked.connect(callback)
        target.layout().addWidget(btn)
        self._panel_buttons.append(btn)
        return btn

    def add_status_widget(self, widget) -> None:
        sb = self.window.statusBar()
        if sb is not None:
            sb.addPermanentWidget(widget)
            self._status_widgets.append(widget)

    def run_background(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> _BackgroundWorker:
        worker = _BackgroundWorker(fn, parent=self.window)
        if callable(on_done):
            worker.finished_ok.connect(on_done)
        if callable(on_error):
            worker.failed.connect(on_error)

        def _cleanup():
            if worker in self._workers:
                self._workers.remove(worker)
            worker.deleteLater()

        worker.finished.connect(_cleanup)
        self._workers.append(worker)
        worker.start()
        return worker

    def emit(self, event_name: str, *args, **kwargs) -> None:
        for cb in self._events.get(event_name, []):
            try:
                cb(*args, **kwargs)
            except Exception:
                traceback.print_exc()

    def register_service(self, name: str, service: Any) -> None:
        key = str(name).strip()
        if key:
            self._services[key] = service

    def get_service(self, name: str, default: Any = None) -> Any:
        key = str(name).strip()
        return self._services.get(key, default) if key else default

    def load_all(self, disabled_ids: set[str] | list[str] | None = None) -> None:
        """Scannt alle Plugin-Ordner und lädt alle nicht deaktivierten .py- und .pyc-Plugins."""
        self.clear_loaded()
        disabled = set(disabled_ids or ())

        candidates: dict[str, Path] = {}
        for folder in get_plugin_dirs():
            if not folder.exists():
                continue
            for py_file in sorted(folder.glob("*.py")):
                if py_file.name.startswith("_"):
                    continue
                candidates[py_file.stem] = py_file
            for pyc_file in sorted(folder.glob("*.pyc")):
                if pyc_file.name.startswith("_"):
                    continue
                candidates.setdefault(pyc_file.stem, pyc_file)
            for subdir in sorted(folder.iterdir()):
                if not subdir.is_dir() or subdir.name.startswith(("_", ".")):
                    continue
                init_py = subdir / "__init__.py"
                if init_py.is_file():
                    candidates.setdefault(subdir.name, init_py)

        for plugin_id, path in sorted(candidates.items()):
            default_cat = _DEFAULT_CATEGORIES.get(plugin_id, "Sonstiges")
            if plugin_id in disabled:
                self.plugins.append(
                    PluginInfo(
                        plugin_id=plugin_id,
                        name=plugin_id,
                        description="(Deaktiviert)",
                        category=default_cat,
                        path=path,
                        enabled=False,
                    )
                )
                continue
            self._load_single_plugin(plugin_id, path, default_cat)

    def _load_single_plugin(self, plugin_id: str, path: Path, default_cat: str) -> None:
        module_name = f"schreibmaschine_plugin_{plugin_id}"
        try:
            search_locs = [str(path.parent)] if path.name == "__init__.py" else None
            spec = importlib.util.spec_from_file_location(
                module_name,
                str(path),
                submodule_search_locations=search_locs,
            )
            if spec is None or spec.loader is None:
                raise ImportError(f"Konnte Modul-Spec für {path.name} nicht erstellen.")
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)

            meta = getattr(module, "PLUGIN_META", {}) or {}
            category = str(meta.get("category") or default_cat or "Sonstiges").strip() or "Sonstiges"
            admin_only = bool(meta.get("admin_only", False))
            raw_modes = meta.get("modes") or []
            modes = [str(m).strip().lower() for m in raw_modes if str(m).strip()]

            info = PluginInfo(
                plugin_id=plugin_id,
                name=str(meta.get("name", plugin_id)),
                version=str(meta.get("version", "1.0")),
                description=str(meta.get("description", "")),
                category=category,
                admin_only=admin_only,
                modes=modes,
                path=path,
                enabled=True,
            )

            # Admin- & Modus-Filter (v2.1)
            if admin_only and not self.is_admin:
                info.hidden_reason = "Nur im Admin-Modus (--admin)"
                self.plugins.append(info)
                return
            if modes and self.app_mode.lower() not in modes:
                info.hidden_reason = f"Nur für Modus: {', '.join(modes)}"
                self.plugins.append(info)
                return

            register_fn = getattr(module, "register", None)
            if callable(register_fn):
                ctx = AppContext(self, plugin_id, category=category)
                register_fn(ctx)

            self.plugins.append(info)
        except Exception as exc:
            traceback.print_exc()
            self.plugins.append(
                PluginInfo(
                    plugin_id=plugin_id,
                    name=plugin_id,
                    category=default_cat,
                    path=path,
                    error=str(exc),
                    enabled=True,
                )
            )

    def populate_menu(
        self,
        menu,
        on_manage: Callable[[], Any] | None = None,
        pinned_ids: list[str] | None = None,
    ) -> None:
        """Füllt das Top-Level-Menü 'Plugins' mit Schnellzugriff (Pinning) und Kategorie-Untermenüs."""
        menu.clear()

        def _fmt_label(cmd: PluginCommand) -> str:
            lbl = cmd.menu_label or cmd.title
            return f"{lbl} ({cmd.shortcut})" if cmd.shortcut else lbl

        if not self.commands:
            empty = menu.addAction("(Keine aktiven Plugins)")
            empty.setEnabled(False)
        else:
            # 1. Angepinnte Plugins (nur einblenden, wenn tatsächlich mindestens 1 gepinnt & aktiv)
            pinned_order = [str(pid) for pid in (pinned_ids or []) if str(pid)]
            pinned_cmds: list[PluginCommand] = []
            for pid in pinned_order:
                for cmd in self.commands:
                    if cmd.plugin_id == pid:
                        pinned_cmds.append(cmd)
                        break  # Hauptbefehl des gepinnten Plugins

            if pinned_cmds:
                for cmd in pinned_cmds:
                    menu.addAction(f"★ {_fmt_label(cmd)}", cmd.callback)
                menu.addSeparator()

            # 2. Nach Kategorien gruppieren
            by_cat: dict[str, list[PluginCommand]] = {}
            for cmd in self.commands:
                by_cat.setdefault(cmd.category or "Sonstiges", []).append(cmd)

            ordered_cats: list[str] = [c for c in CATEGORY_ORDER if c in by_cat]
            extra_cats = sorted(c for c in by_cat if c not in CATEGORY_ORDER and c != "Sonstiges")
            ordered_cats.extend(extra_cats)
            if "Sonstiges" in by_cat:
                ordered_cats.append("Sonstiges")

            for cat in ordered_cats:
                sub = menu.addMenu(cat)
                for cmd in by_cat[cat]:
                    sub.addAction(_fmt_label(cmd), cmd.callback)

        if callable(on_manage):
            menu.addSeparator()
            menu.addAction("Plugins verwalten…", on_manage)