from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)


@dataclass
class PaletteCommand:
    title: str
    shortcut: str
    callback: Callable[[], None]
    keywords: str = ""


class CommandPalette(QDialog):
    """Mauslose Befehlspalette (Strg+P) zum schnellen Auslösen aller App-Aktionen."""

    commandExecuted = Signal()

    def __init__(self, commands: list[PaletteCommand], parent=None):
        super().__init__(parent)
        self.commands = commands
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup
        )
        self.setFixedWidth(480)
        self._build_ui()
        self._apply_styles()
        self._populate("")

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Befehl suchen… (z. B. Rezept, Wochenplan, Einkauf, Theme, Plugin)")
        self.search_input.textChanged.connect(self._populate)
        layout.addWidget(self.search_input)

        self.result_list = QListWidget()
        self.result_list.setMaximumHeight(280)
        self.result_list.itemActivated.connect(self._activate_item)
        self.result_list.itemClicked.connect(self._activate_item)
        layout.addWidget(self.result_list)

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #EFECE2;
                border: 1px solid #C8C1B4;
                border-radius: 6px;
            }
            QLineEdit {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #C8C1B4;
                border-radius: 4px;
                padding: 7px 10px;
                font-size: 13px;
            }
            QListWidget {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #DFD9CA;
                border-radius: 4px;
                padding: 3px;
                font-size: 12px;
            }
            QListWidget::item {
                padding: 6px 8px;
                border-radius: 3px;
            }
            QListWidget::item:selected {
                background-color: #D8CEB8;
                color: #1A1917;
            }
        """)

    def set_commands(self, commands: list[PaletteCommand]):
        self.commands = commands
        self._populate(self.search_input.text())

    def _populate(self, query: str):
        self.result_list.clear()
        needle = query.strip().lower()
        terms = needle.split() if needle else []

        for cmd in self.commands:
            haystack = f"{cmd.title} {cmd.shortcut} {cmd.keywords}".lower()
            if all(term in haystack for term in terms):
                label = f"{cmd.title}    [{cmd.shortcut}]" if cmd.shortcut else cmd.title
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, cmd)
                self.result_list.addItem(item)

        if self.result_list.count() > 0:
            self.result_list.setCurrentRow(0)

    def _activate_item(self, item: QListWidgetItem):
        cmd = item.data(Qt.ItemDataRole.UserRole)
        self.hide()
        if isinstance(cmd, PaletteCommand):
            cmd.callback()
            self.commandExecuted.emit()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.hide()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            current = self.result_list.currentItem()
            if current is not None:
                self._activate_item(current)
            return
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            row = self.result_list.currentRow()
            if key == Qt.Key.Key_Down and row + 1 < self.result_list.count():
                self.result_list.setCurrentRow(row + 1)
            elif key == Qt.Key.Key_Up and row - 1 >= 0:
                self.result_list.setCurrentRow(row - 1)
            return
        super().keyPressEvent(event)

    def popup_centered_on(self, parent_widget):
        self.search_input.clear()
        self._populate("")
        top_left = parent_widget.mapToGlobal(parent_widget.rect().topLeft())
        x = top_left.x() + max(16, (parent_widget.width() - self.width()) // 2)
        y = top_left.y() + max(24, int(parent_widget.height() * 0.14))
        self.move(x, y)
        self.show()
        self.search_input.setFocus()