"""Web- & Freitext-Importer-Plugin für Kochmaschine Desktop (Plugin-API v2.1, Spec 004).

- 100 % offline-fähig im Regel-/Zwischenablage-/Datei-Modus
- Opt-in URL-Abruf & Titelbild-Download asynchron über `ctx.run_background`
- Optionales geteiltes GLiNER-Modell (Maschine / SchreibmaschinePY / HF-Cache) mit Lazy Loading
  und Auto-Unload nach Inaktivität
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QMessageBox, QWidget

from cooklang_core import split_frontmatter_detailed, suggest_cookware_and_timers

from .dialog import ImporterSettingsDialog, RecipeImportDialog, SuggestMarkupDialog
from .gliner_bridge import RECIPE_GLINER_LABELS, GLiNERBridge

PLUGIN_META: dict[str, Any] = {
    "name": "Web- & Freitext-Importer",
    "version": "1.0.0",
    "description": (
        "Importiert Rezepte aus Web-URLs (JSON-LD), Tandoor/Mealie-JSON, HTML oder Freitext "
        "in regelkonformes Cooklang — inkl. optionalem geteiltem GLiNER-Turbo."
    ),
    "category": "Quellen & Medien",
}


class WebImporterController:
    """Steuert Konfiguration, `GLiNERBridge`, Import-Dialog und Editor-Assistent."""

    def __init__(self, ctx) -> None:
        self.ctx = ctx
        self._config: dict[str, Any] = ctx.load_config(
            {
                "gliner_model_dir": "",
                "gliner_sidecar_path": "",
                "gliner_idle_unload_seconds": 180.0,
            }
        )
        self.bridge = GLiNERBridge(
            custom_model_dir=str(self._config.get("gliner_model_dir") or ""),
            custom_sidecar_path=str(self._config.get("gliner_sidecar_path") or ""),
            idle_unload_seconds=float(self._config.get("gliner_idle_unload_seconds", 180.0)),
        )

    def current_source_text(self) -> str:
        win = self.ctx.window
        if hasattr(win, "current_source_text"):
            return str(win.current_source_text())
        return self.ctx.get_text()

    def apply_source_to_editor(self, new_source: str) -> None:
        win = self.ctx.window
        header_form = getattr(win, "header_form", None)
        if header_form is not None and not header_form.is_raw_mode:
            try:
                meta, body, _off = split_frontmatter_detailed(new_source)
                header_form.load_metadata(meta)
                self.ctx.editor.setPlainText(body.lstrip("\r\n"))
                win._header_dirty = True
            except (ValueError, TypeError):
                self.ctx.editor.setPlainText(new_source)
        else:
            self.ctx.editor.setPlainText(new_source)
        if hasattr(win, "_update_window_title"):
            win._update_window_title()
        if hasattr(win, "_refresh_preview_from_current"):
            win._refresh_preview_from_current()

    def open_import_dialog(self, parent: QWidget | None = None) -> RecipeImportDialog:
        recipes_dir = getattr(self.ctx.window, "recipes_dir", None)
        dlg = RecipeImportDialog(
            self,
            recipes_dir=recipes_dir,
            parent=parent or self.ctx.window,
        )
        dlg.exec()
        return dlg

    def open_suggest_markup_dialog(self) -> None:
        source = self.current_source_text()
        if not source.strip():
            QMessageBox.information(
                self.ctx.window,
                "Utensilien & Timer vorschlagen",
                "Kein Rezepttext im Editor geöffnet.",
            )
            return
        disc = self.bridge.discover()
        entities = (
            self.bridge.predict_entities(source, RECIPE_GLINER_LABELS)
            if disc.available
            else None
        )
        suggested, descriptions = suggest_cookware_and_timers(source, entities=entities)
        if not descriptions or suggested == source:
            QMessageBox.information(
                self.ctx.window,
                "Utensilien & Timer vorschlagen",
                "Keine fehlenden #Utensilien oder ~Timer erkannt.",
            )
            return
        theme = getattr(self.ctx.window, "theme", None)
        dlg = SuggestMarkupDialog(
            source,
            suggested,
            descriptions,
            theme=theme,
            parent=self.ctx.window,
        )
        if dlg.exec():
            self.apply_source_to_editor(dlg.preview_edit.toPlainText())
            self.ctx.show_status(f"{len(descriptions)} Markierung(en) übernommen.")

    def open_settings_dialog(self, parent: QWidget | None = None) -> bool:
        dlg = ImporterSettingsDialog(
            self.bridge,
            self._config,
            parent=parent or self.ctx.window,
        )
        if dlg.exec():
            self._config = dlg.updated_config()
            self.ctx.save_config(self._config)
            self.bridge.configure(
                custom_model_dir=str(self._config.get("gliner_model_dir") or ""),
                custom_sidecar_path=str(self._config.get("gliner_sidecar_path") or ""),
                idle_unload_seconds=float(self._config.get("gliner_idle_unload_seconds", 180.0)),
            )
            return True
        return False

    def cleanup(self) -> None:
        self.bridge.unload()


def register(ctx) -> None:
    """Offizieller Plugin-API-v2.1-Einstiegspunkt für Kochmaschine Desktop."""
    ctrl = WebImporterController(ctx)
    ctx.register_service("web_importer", ctrl)

    ctx.add_command(
        "Rezept importieren (Web / Datei / Freitext)…",
        ctrl.open_import_dialog,
        shortcut="Ctrl+Shift+I",
        keywords="import web url json-ld tandoor mealie freitext zwischenablage",
    )
    ctx.add_command(
        "Fehlende #Utensilien & ~Timer vorschlagen",
        ctrl.open_suggest_markup_dialog,
        keywords="utensilien timer vorschlag gliner assistent",
    )
    ctx.add_command(
        "Importer-Einstellungen (GLiNER)…",
        ctrl.open_settings_dialog,
        keywords="gliner einstellungen import modell sidecar",
    )

    ctx.on_unload(ctrl.cleanup)
