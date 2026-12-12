"""Cooklang-Editor (`CookEditor`) mit Syntax-Highlighting, Zoom, Debounce & Plugin-Hover-Hooks."""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import QPoint, QTimer, Signal
from PySide6.QtGui import QFont, QMouseEvent, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

from core.themes import BUILTIN_THEMES, Theme
from ui.cook_highlighter import CooklangHighlighter
from ui.hover_preview import HoverPreviewPopup

_RE_INGREDIENT_AT_CURSOR = re.compile(
    r"@(?P<name>[^@#~\n{}]+?)(?:\{(?P<qty>[^{}\n]*)\})?(?:\((?P<note>[^)\n]*)\))?"
    r"(?=(?:[\s.,;:!?)]|$))"
)
_RE_INGREDIENT_BRACED = re.compile(
    r"@(?P<name>[^@#~\n{}]+?)\{(?P<qty>[^{}\n]*)\}(?:\((?P<note>[^)\n]*)\))?"
)
_RE_INGREDIENT_SINGLE = re.compile(r"@(?P<name>[^\s@#~\n{}.,;:!?()]+)")


def detect_cooklang_element_at(text: str, col: int) -> tuple[str, dict[str, Any]] | None:
    """Erkennt `@Zutat` an einer Zeilenposition (für Plugin-API v2.1 Hover-Provider, z. B. Warenkunde)."""
    for pattern in (_RE_INGREDIENT_BRACED, _RE_INGREDIENT_SINGLE):
        for m in pattern.finditer(text):
            if m.start() <= col <= m.end():
                name = m.group("name").strip()
                if not name:
                    continue
                return "ingredient", {
                    "type": "ingredient",
                    "name": name,
                    "key": name,
                    "text": m.group(0),
                    "start": m.start(),
                    "end": m.end(),
                }
    return None


class CookEditor(QPlainTextEdit):
    """Fokussierter `.cook`-Quelltext-Editor mit Syntax-Highlighting und Plugin-Hover-Brücke."""

    contentChangedDebounced = Signal(str)
    dirtyChanged = Signal(bool)

    DEFAULT_FONT_PT = 11.5

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._font_pt: float = self.DEFAULT_FONT_PT
        self._dirty: bool = False
        self._suppress_dirty: bool = False
        self._last_text: str = ""
        self._plugin_manager: Any = None
        self._hover_pos: QPoint | None = None

        self.setMouseTracking(True)
        self.setTabStopDistance(28.0)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setPlaceholderText(
            "Cooklang-Rezept (.cook) hier bearbeiten oder links ein Rezept auswählen…"
        )

        self._apply_font()
        self.highlighter = CooklangHighlighter(self.document(), theme=self._theme)
        self._hover_popup = HoverPreviewPopup(self, theme=self._theme)

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(240)
        self._debounce_timer.timeout.connect(self._emit_debounced)

        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(380)
        self._hover_timer.timeout.connect(self._trigger_hover_check)

        self.textChanged.connect(self._on_text_changed)
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # Plugin-Manager & Theme
    # ------------------------------------------------------------------
    def set_plugin_manager(self, plugin_manager: Any) -> None:
        self._plugin_manager = plugin_manager

    def _apply_font(self) -> None:
        font = QFont("Cascadia Mono", round(self._font_pt))
        font.setPointSizeF(self._font_pt)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        prev_suppress = self._suppress_dirty
        self._suppress_dirty = True
        try:
            self.highlighter.apply_theme(theme)
        finally:
            self._suppress_dirty = prev_suppress
        self._hover_popup.apply_theme(theme)
        self.setStyleSheet(
            f"""
            QPlainTextEdit {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.paper_border};
                selection-background-color: {theme.selection_bg};
                padding: 12px;
            }}
            """
        )

    # ------------------------------------------------------------------
    # Text-, Dirty- & Debounce-Verwaltung
    # ------------------------------------------------------------------
    @property
    def is_dirty(self) -> bool:
        return self._dirty

    def set_clean_text(self, text: str) -> None:
        """Lädt Text programmatisch ohne den Dirty-Status auszulösen."""
        self._suppress_dirty = True
        try:
            self.setPlainText(text)
            self._last_text = self.toPlainText()
            self.document().setModified(False)
            self._set_dirty(False)
        finally:
            self._suppress_dirty = False
        self.contentChangedDebounced.emit(text)

    def mark_saved(self) -> None:
        self._last_text = self.toPlainText()
        self.document().setModified(False)
        self._set_dirty(False)

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self.dirtyChanged.emit(dirty)

    def _on_text_changed(self) -> None:
        if self._suppress_dirty:
            return
        current = self.toPlainText()
        if current == self._last_text:
            return
        self._last_text = current
        self._set_dirty(True)
        self._debounce_timer.start()

    def _emit_debounced(self) -> None:
        self.contentChangedDebounced.emit(self.toPlainText())

    # ------------------------------------------------------------------
    # Zoom & Cooklang-Einfügehilfen
    # ------------------------------------------------------------------
    def zoom_in(self) -> None:
        self._font_pt = min(24.0, self._font_pt + 1.0)
        self._apply_font()

    def zoom_out(self) -> None:
        self._font_pt = max(8.0, self._font_pt - 1.0)
        self._apply_font()

    def reset_zoom(self) -> None:
        self._font_pt = self.DEFAULT_FONT_PT
        self._apply_font()

    def insert_snippet(self, prefix: str, placeholder: str, suffix: str = "") -> None:
        """Fügt ein Cooklang-Konstrukt ein oder umschließt die aktuelle Textauswahl."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n").strip()
        core_text = selected or placeholder
        cursor.beginEditBlock()
        cursor.insertText(f"{prefix}{core_text}{suffix}")
        cursor.endEditBlock()
        if not selected and placeholder:
            end_pos = cursor.position() - len(suffix)
            cursor.setPosition(end_pos - len(placeholder))
            cursor.setPosition(end_pos, QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cursor)
        self.setFocus()

    def insert_section(self) -> None:
        self.insert_snippet("\n== ", "Abschnitt", " ==\n\n")

    def insert_ingredient(self) -> None:
        self.insert_snippet("@", "Zutat", "{100%g}")

    def insert_cookware(self) -> None:
        self.insert_snippet("#", "Topf", "{}")

    def insert_timer(self) -> None:
        self.insert_snippet("~", "Garzeit", "{15%min}")

    def insert_note(self) -> None:
        self.insert_snippet("\n> Hinweis: ", "Tipp zur Zubereitung", "\n")

    # ------------------------------------------------------------------
    # Plugin-API v2.1: Hover-Provider (z. B. TaxoLang-Warenkunde auf @Zutat)
    # ------------------------------------------------------------------
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        super().mouseMoveEvent(event)
        if self._plugin_manager is None or not getattr(self._plugin_manager, "hover_providers", None):
            return
        self._hover_pos = event.position().toPoint()
        self._hover_popup.hide()
        self._hover_timer.start()

    def leaveEvent(self, event) -> None:
        self._hover_timer.stop()
        self._hover_popup.hide()
        super().leaveEvent(event)

    def _trigger_hover_check(self) -> None:
        if self._hover_pos is None or self._plugin_manager is None:
            return
        providers = getattr(self._plugin_manager, "hover_providers", {})
        if not providers:
            return
        cursor = self.cursorForPosition(self._hover_pos)
        block = cursor.block()
        if not block.isValid():
            return
        hit = detect_cooklang_element_at(block.text(), cursor.positionInBlock())
        if hit is None:
            return
        etype, info = hit
        for cb in providers.get(etype, []):
            try:
                html_out = cb(info)
            except (RuntimeError, TypeError, ValueError, KeyError, AttributeError):
                continue
            if html_out:
                gpos = self.viewport().mapToGlobal(self._hover_pos)
                self._hover_popup.show_html(str(html_out), gpos, title=info.get("name", ""))
                return
