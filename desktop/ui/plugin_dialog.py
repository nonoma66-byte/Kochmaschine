from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.plugins import PluginInfo, get_plugin_dirs

MAX_PINNED_PLUGINS = 4


class PluginManagerDialog(QDialog):
    """Aktiviert, deaktiviert und pinnt installierte Plugins nach Kategorien."""

    def __init__(
        self,
        plugins: list[PluginInfo],
        parent=None,
        pinned_ids: list[str] | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Plugins verwalten")
        self.resize(740, 440)
        self._plugins = sorted(plugins, key=lambda p: (p.category.lower(), p.name.lower()))
        self._pinned_set = set(pinned_ids or [])
        self._updating = False
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        info = QLabel(
            f"Plugins aktivieren/deaktivieren oder bis zu {MAX_PINNED_PLUGINS} Favoriten "
            "für den Schnellzugriff ganz oben im Plugins-Menü anpinnen:"
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table = QTableWidget(len(self._plugins), 5)
        self.table.setHorizontalHeaderLabels(["Aktiv", "Pin", "Plugin", "Kategorie", "Beschreibung / Status"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(False)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

        self._updating = True
        for row, p in enumerate(self._plugins):
            # Spalte 0: Aktiv
            chk_active = QTableWidgetItem()
            chk_active.setData(Qt.ItemDataRole.UserRole, p.plugin_id)
            chk_active.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            chk_active.setCheckState(Qt.CheckState.Checked if p.enabled else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, chk_active)

            # Spalte 1: Anpinnen
            chk_pin = QTableWidgetItem()
            chk_pin.setData(Qt.ItemDataRole.UserRole, p.plugin_id)
            can_pin = p.enabled and not p.error and not p.hidden_reason
            pin_flags = Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable
            if can_pin:
                pin_flags |= Qt.ItemFlag.ItemIsEnabled
            chk_pin.setFlags(pin_flags)
            chk_pin.setCheckState(
                Qt.CheckState.Checked if (can_pin and p.plugin_id in self._pinned_set) else Qt.CheckState.Unchecked
            )
            chk_pin.setToolTip("Hauptbefehl ganz oben im Plugins-Menü anpinnen")
            self.table.setItem(row, 1, chk_pin)

            # Spalte 2: Name + Version
            name_item = QTableWidgetItem(f"{p.name} (v{p.version})")
            self.table.setItem(row, 2, name_item)

            # Spalte 3: Kategorie
            cat_text = f"{p.category} [Admin]" if p.admin_only else p.category
            self.table.setItem(row, 3, QTableWidgetItem(cat_text))

            # Spalte 4: Status / Beschreibung
            if p.error:
                status = f"FEHLER: {p.error}"
            elif p.hidden_reason:
                status = f"({p.hidden_reason})"
            else:
                status = p.description or ""
            status_item = QTableWidgetItem(status)
            status_item.setToolTip(status)
            self.table.setItem(row, 4, status_item)

        self._updating = False
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table, stretch=1)

        btn_row = QHBoxLayout()
        btn_folder = QPushButton("Plugin-Ordner öffnen")
        btn_folder.clicked.connect(self._open_plugin_folder)
        btn_row.addWidget(btn_folder)
        btn_row.addStretch()

        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Übernehmen")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def _on_item_changed(self, item: QTableWidgetItem):
        if self._updating:
            return
        self._updating = True
        try:
            row = item.row()
            col = item.column()
            if col == 0:
                # Wenn deaktiviert, Pin automatisch entfernen
                pin_item = self.table.item(row, 1)
                if pin_item is not None:
                    is_active = item.checkState() == Qt.CheckState.Checked
                    if not is_active:
                        pin_item.setCheckState(Qt.CheckState.Unchecked)
                        pin_item.setFlags(pin_item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                    else:
                        pin_item.setFlags(pin_item.flags() | Qt.ItemFlag.ItemIsEnabled)
            elif col == 1 and item.checkState() == Qt.CheckState.Checked:
                if len(self.pinned_plugin_ids()) > MAX_PINNED_PLUGINS:
                    item.setCheckState(Qt.CheckState.Unchecked)
                    QMessageBox.information(
                        self,
                        "Anpinnen",
                        f"Es können maximal {MAX_PINNED_PLUGINS} Plugins gleichzeitig angepinnt werden.",
                    )
        finally:
            self._updating = False

    def _open_plugin_folder(self):
        dirs = get_plugin_dirs()
        if dirs:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(dirs[0])))

    def disabled_plugin_ids(self) -> list[str]:
        disabled: list[str] = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is None:
                continue
            pid = item.data(Qt.ItemDataRole.UserRole)
            if pid and item.checkState() != Qt.CheckState.Checked:
                disabled.append(str(pid))
        return disabled

    def pinned_plugin_ids(self) -> list[str]:
        pinned: list[str] = []
        for row in range(self.table.rowCount()):
            act_item = self.table.item(row, 0)
            pin_item = self.table.item(row, 1)
            if act_item is None or pin_item is None:
                continue
            pid = pin_item.data(Qt.ItemDataRole.UserRole)
            if (
                pid
                and act_item.checkState() == Qt.CheckState.Checked
                and pin_item.checkState() == Qt.CheckState.Checked
            ):
                pinned.append(str(pid))
        return pinned[:MAX_PINNED_PLUGINS]