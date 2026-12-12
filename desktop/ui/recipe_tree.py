"""Live-Ordnerbaum für `Rezepte/` (`RecipeTreePanel`) mit Suche, Filtern & Dateiverwaltung."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, QUrl, Signal
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    find_recipe_images,
    parse_tags,
    rename_recipe_media,
    render_cook_document,
    split_frontmatter,
)
from core.themes import BUILTIN_THEMES, Theme

_IGNORED_DIRS = frozenset({"config", ".git", ".snapshots", ".obsidian", "__pycache__"})
_RE_ING_FAST = re.compile(r"@([^@#~\n{}]+?)(?=\{)|@([^\s@#~\n{}.,;:!?()]+)")
_RE_SAFE_FILENAME = re.compile(r'[<>:"/\\|?*]+')

_ROLE_PATH = Qt.ItemDataRole.UserRole
_ROLE_KIND = Qt.ItemDataRole.UserRole + 1  # "dir" | "recipe"


@dataclass
class _RecipeEntry:
    path: Path
    title: str
    course: str = ""
    tags: list[str] = field(default_factory=list)
    ingredients_blob: str = ""
    has_cover: bool = False


def _sanitize_filename(name: str) -> str:
    cleaned = _RE_SAFE_FILENAME.sub("", (name or "").strip()).strip(". ")
    return cleaned


def _index_recipe_file(cook_path: Path) -> _RecipeEntry:
    """Liest Titel, Gang, Tags & `@`-Zutaten blitzschnell direkt aus dem Klartext (ohne Subprozess)."""
    try:
        raw = cook_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return _RecipeEntry(path=cook_path, title=cook_path.stem.replace("_", " "))

    meta: dict = {}
    body = raw
    try:
        meta, body = split_frontmatter(raw)
    except (ValueError, TypeError):
        pass

    low = {str(k).strip().lower(): v for k, v in meta.items()}
    title = str(low.get("title") or "").strip() or cook_path.stem.replace("_", " ")
    course = str(low.get("course") or "").strip()
    tags = parse_tags(low.get("tags"))
    ing_names = [m.group(1) or m.group(2) or "" for m in _RE_ING_FAST.finditer(body)]
    media = find_recipe_images(cook_path)
    return _RecipeEntry(
        path=cook_path,
        title=title,
        course=course,
        tags=tags,
        ingredients_blob=" ".join(n.strip().lower() for n in ing_names if n.strip()),
        has_cover=media.cover is not None,
    )


class _DraggableRecipeTree(QTreeWidget):
    """QTreeWidget mit sauberem Drag-and-Drop von Rezepten in Unterordner oder den Hauptordner."""

    recipeDropRequested = Signal(Path, Path)  # (src_recipe_path, target_dir)

    def __init__(self, get_root_dir, parent=None) -> None:
        super().__init__(parent)
        self._get_root_dir = get_root_dir
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def mimeData(self, items: list[QTreeWidgetItem]) -> QMimeData:
        """Hängt lokale `.cook`-Dateipfade als URLs an, damit auch andere Ansichten (z. B. Wochenplaner) Drops annehmen."""
        mime = super().mimeData(items)
        urls: list[QUrl] = []
        for item in items:
            if item.data(0, _ROLE_KIND) == "recipe":
                p = item.data(0, _ROLE_PATH)
                if isinstance(p, Path) and p.is_file():
                    urls.append(QUrl.fromLocalFile(str(p)))
        if urls:
            mime.setUrls(urls)
        return mime

    def resolve_drop_dir(self, target_item: QTreeWidgetItem | None) -> Path | None:
        """Bestimmt den Zielordner für einen Drop (Ordner, Elternordner eines Rezepts oder Hauptordner)."""
        if target_item is not None:
            t_path = target_item.data(0, _ROLE_PATH)
            t_kind = target_item.data(0, _ROLE_KIND)
            if isinstance(t_path, Path):
                return t_path if t_kind == "dir" else t_path.parent
        return self._get_root_dir()

    def dropEvent(self, event: QDropEvent) -> None:
        dragged = self.currentItem()
        if dragged is None or dragged.data(0, _ROLE_KIND) != "recipe":
            event.ignore()
            return

        src_path = dragged.data(0, _ROLE_PATH)
        if not isinstance(src_path, Path) or not src_path.is_file():
            event.ignore()
            return

        target_item = self.itemAt(event.position().toPoint())
        target_dir = self.resolve_drop_dir(target_item)
        # Qt soll den Baum nicht selbst umsortieren — move_recipe + refresh erledigen das atomar.
        event.ignore()
        if target_dir is not None and target_dir.is_dir() and target_dir.resolve() != src_path.parent.resolve():
            self.recipeDropRequested.emit(src_path, target_dir)


class RecipeTreePanel(QWidget):
    """Linke Seitenleiste: Ordnerbaum, Suche, Tag-/Gang-Filter, `+ Rezept`, `+ Ordner`, Umbenennen/Verschieben."""

    recipeSelected = Signal(Path)
    recipeCreated = Signal(Path)
    recipeRenamed = Signal(Path, Path)
    folderChanged = Signal()

    def __init__(self, parent=None, *, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._root_dir: Path | None = None
        self._entries: dict[Path, _RecipeEntry] = {}
        self._updating_filters: bool = False

        self._build_ui()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Aktionszeile: + Rezept | + Ordner | Verschieben | Aktualisieren
        act_row = QHBoxLayout()
        act_row.setSpacing(4)

        self.btn_new_recipe = QPushButton("+ Rezept")
        self.btn_new_recipe.setToolTip("Neues Cooklang-Rezept (.cook) anlegen")
        self.btn_new_recipe.clicked.connect(self.prompt_new_recipe)

        self.btn_new_folder = QPushButton("+ Ordner")
        self.btn_new_folder.setToolTip("Neuen Unterordner in Rezepte/ anlegen")
        self.btn_new_folder.clicked.connect(self.prompt_new_folder)

        self.btn_move_recipe = QPushButton("↪")
        self.btn_move_recipe.setFixedWidth(28)
        self.btn_move_recipe.setToolTip("Markiertes Rezept in einen anderen Ordner verschieben")
        self.btn_move_recipe.setEnabled(False)
        self.btn_move_recipe.clicked.connect(self.prompt_move_selected_recipe)

        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setFixedWidth(28)
        self.btn_refresh.setToolTip("Ordnerbaum neu aus dem Dateisystem einlesen")
        self.btn_refresh.clicked.connect(self.refresh)

        act_row.addWidget(self.btn_new_recipe)
        act_row.addWidget(self.btn_new_folder)
        act_row.addWidget(self.btn_move_recipe)
        act_row.addWidget(self.btn_refresh)
        layout.addLayout(act_row)

        # Suche
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Suchen (Titel, @Zutat, Tag)…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._rebuild_tree)
        layout.addWidget(self.search_edit)

        # Filter: Gang & Tag
        flt_row = QHBoxLayout()
        flt_row.setSpacing(4)

        self.course_combo = QComboBox()
        self.course_combo.addItem("Alle Gänge", "")
        self.course_combo.currentIndexChanged.connect(self._on_filter_changed)

        self.tag_combo = QComboBox()
        self.tag_combo.addItem("Alle Tags", "")
        self.tag_combo.currentIndexChanged.connect(self._on_filter_changed)

        flt_row.addWidget(self.course_combo, stretch=1)
        flt_row.addWidget(self.tag_combo, stretch=1)
        layout.addLayout(flt_row)

        # Ordner-Baum (mit Drag-and-Drop für Rezepte)
        self.tree = _DraggableRecipeTree(lambda: self._root_dir, self)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)
        self.tree.itemClicked.connect(self._on_item_activated)
        self.tree.itemActivated.connect(self._on_item_activated)
        self.tree.currentItemChanged.connect(self._on_current_item_changed)
        self.tree.recipeDropRequested.connect(self._on_recipe_dropped)
        layout.addWidget(self.tree, stretch=1)

        # Status-/Ordnerzeile
        self.status_lbl = QLabel("Kein Rezepte-Ordner gewählt.")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("font-size: 11px;")
        layout.addWidget(self.status_lbl)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLineEdit, QComboBox, QTreeWidget {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 5px;
            }}
            QTreeWidget::item:selected {{
                background-color: {theme.selection_bg};
                color: {theme.text_fg};
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 7px;
                font-size: 11.5px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )

    # ------------------------------------------------------------------
    # Laden, Indexieren & Filtern
    # ------------------------------------------------------------------
    @property
    def root_dir(self) -> Path | None:
        return self._root_dir

    def set_root_dir(self, folder: Path | str | None) -> None:
        if folder is None:
            self._root_dir = None
            self._entries.clear()
            self.tree.clear()
            self.status_lbl.setText("Kein Rezepte-Ordner gewählt.")
            return
        resolved = Path(folder).resolve()
        if not resolved.is_dir():
            return
        self._root_dir = resolved
        self.refresh()

    def refresh(self) -> None:
        """Liest den `Rezepte/`-Ordner vollständig frisch aus dem Dateisystem ein."""
        self._entries.clear()
        if self._root_dir is None or not self._root_dir.is_dir():
            self.tree.clear()
            self.status_lbl.setText("Kein Rezepte-Ordner gewählt.")
            return

        courses: set[str] = set()
        tags: set[str] = set()
        for cook_file in sorted(self._root_dir.rglob("*.cook")):
            if self._is_ignored_path(cook_file):
                continue
            entry = _index_recipe_file(cook_file)
            self._entries[cook_file.resolve()] = entry
            if entry.course:
                courses.add(entry.course)
            tags.update(entry.tags)

        self._updating_filters = True
        try:
            prev_course = str(self.course_combo.currentData() or "")
            self.course_combo.clear()
            self.course_combo.addItem("Alle Gänge", "")
            for c in sorted(courses, key=str.lower):
                self.course_combo.addItem(c, c)
            idx_c = self.course_combo.findData(prev_course)
            self.course_combo.setCurrentIndex(max(idx_c, 0))

            prev_tag = str(self.tag_combo.currentData() or "")
            self.tag_combo.clear()
            self.tag_combo.addItem("Alle Tags", "")
            for t in sorted(tags, key=str.lower):
                self.tag_combo.addItem(f"#{t}", t)
            idx_t = self.tag_combo.findData(prev_tag)
            self.tag_combo.setCurrentIndex(max(idx_t, 0))
        finally:
            self._updating_filters = False

        self._rebuild_tree()

    def _is_ignored_path(self, path: Path) -> bool:
        if self._root_dir is None:
            return False
        try:
            rel_parts = path.resolve().relative_to(self._root_dir).parts
        except ValueError:
            return True
        return any(part.startswith(".") or part.lower() in _IGNORED_DIRS for part in rel_parts[:-1])

    def _on_filter_changed(self) -> None:
        if not self._updating_filters:
            self._rebuild_tree()

    def _matches_filters(self, entry: _RecipeEntry) -> bool:
        sel_course = str(self.course_combo.currentData() or "").strip().lower()
        if sel_course and entry.course.lower() != sel_course:
            return False

        sel_tag = str(self.tag_combo.currentData() or "").strip().lower()
        if sel_tag and sel_tag not in {t.lower() for t in entry.tags}:
            return False

        query = self.search_edit.text().strip().lower()
        if not query:
            return True

        terms = [t.lstrip("@#") for t in query.split() if t.lstrip("@#")]
        haystack = " ".join(
            [
                entry.title.lower(),
                entry.path.stem.lower(),
                entry.course.lower(),
                " ".join(t.lower() for t in entry.tags),
                entry.ingredients_blob,
            ]
        )
        return all(term in haystack for term in terms)

    def _rebuild_tree(self) -> None:
        self.tree.clear()
        if self._root_dir is None or not self._root_dir.is_dir():
            return

        has_filter = bool(
            self.search_edit.text().strip()
            or self.course_combo.currentData()
            or self.tag_combo.currentData()
        )
        visible_count = self._populate_dir(self._root_dir, None, has_filter=has_filter)
        self.tree.expandAll()
        total = len(self._entries)
        if has_filter:
            self.status_lbl.setText(f"{visible_count} von {total} Rezepten in {self._root_dir.name}/")
        else:
            self.status_lbl.setText(f"{total} Rezept(e) in {self._root_dir.name}/")

    def _populate_dir(self, folder: Path, parent_item: QTreeWidgetItem | None, *, has_filter: bool) -> int:
        shown = 0
        try:
            children = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return 0

        for child in children:
            if child.name.startswith("."):
                continue
            if child.is_dir():
                if child.name.lower() in _IGNORED_DIRS:
                    continue
                dir_item = QTreeWidgetItem([f"📁 {child.name}"])
                dir_item.setData(0, _ROLE_PATH, child.resolve())
                dir_item.setData(0, _ROLE_KIND, "dir")
                dir_item.setFlags((dir_item.flags() | Qt.ItemFlag.ItemIsDropEnabled) & ~Qt.ItemFlag.ItemIsDragEnabled)
                sub_count = self._populate_dir(child, dir_item, has_filter=has_filter)
                if has_filter and sub_count == 0:
                    continue
                if parent_item is None:
                    self.tree.addTopLevelItem(dir_item)
                else:
                    parent_item.addChild(dir_item)
                shown += sub_count
            elif child.is_file() and child.suffix.lower() == ".cook":
                entry = self._entries.get(child.resolve()) or _index_recipe_file(child.resolve())
                if not self._matches_filters(entry):
                    continue
                icon = "🍽 " if entry.has_cover else "📄 "
                item = QTreeWidgetItem([f"{icon}{entry.title}"])
                item.setData(0, _ROLE_PATH, entry.path)
                item.setData(0, _ROLE_KIND, "recipe")
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled)
                tip_parts = [entry.path.name]
                if entry.course:
                    tip_parts.append(f"Gang: {entry.course}")
                if entry.tags:
                    tip_parts.append("Tags: " + ", ".join(entry.tags))
                item.setToolTip(0, "\n".join(tip_parts))
                if parent_item is None:
                    self.tree.addTopLevelItem(item)
                else:
                    parent_item.addChild(item)
                shown += 1
        return shown

    def visible_recipe_paths(self) -> list[Path]:
        """Liefert alle aktuell im Baum sichtbaren Rezeptpfade (nützlich für Filter & Tests)."""
        out: list[Path] = []

        def _walk(item: QTreeWidgetItem) -> None:
            if item.data(0, _ROLE_KIND) == "recipe":
                p = item.data(0, _ROLE_PATH)
                if isinstance(p, Path):
                    out.append(p)
            for i in range(item.childCount()):
                _walk(item.child(i))

        for i in range(self.tree.topLevelItemCount()):
            _walk(self.tree.topLevelItem(i))
        return out

    def select_recipe_path(self, path: Path) -> None:
        """Markiert ein bestimmtes Rezept im Baum."""
        target = path.resolve()

        def _walk(item: QTreeWidgetItem) -> bool:
            if item.data(0, _ROLE_KIND) == "recipe" and item.data(0, _ROLE_PATH) == target:
                self.tree.setCurrentItem(item)
                return True
            for i in range(item.childCount()):
                if _walk(item.child(i)):
                    return True
            return False

        for i in range(self.tree.topLevelItemCount()):
            if _walk(self.tree.topLevelItem(i)):
                return

    # ------------------------------------------------------------------
    # Auswahl, Kontextmenü & CRUD-Operationen
    # ------------------------------------------------------------------
    def _selected_target_dir(self) -> Path | None:
        if self._root_dir is None:
            return None
        item = self.tree.currentItem()
        if item is None:
            return self._root_dir
        p = item.data(0, _ROLE_PATH)
        kind = item.data(0, _ROLE_KIND)
        if isinstance(p, Path):
            return p if kind == "dir" else p.parent
        return self._root_dir

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, _prev=None) -> None:
        is_recipe = current is not None and current.data(0, _ROLE_KIND) == "recipe"
        self.btn_move_recipe.setEnabled(is_recipe)

    def _on_recipe_dropped(self, src_path: Path, target_dir: Path) -> None:
        try:
            self.move_recipe(src_path, target_dir)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Verschieben", str(exc))

    def selected_recipe_path(self) -> Path | None:
        """Liefert den Pfad des aktuell markierten Rezepts im Baum (oder None)."""
        item = self.tree.currentItem()
        if item is not None and item.data(0, _ROLE_KIND) == "recipe":
            p = item.data(0, _ROLE_PATH)
            if isinstance(p, Path) and p.is_file():
                return p
        return None

    def prompt_move_selected_recipe(self) -> None:
        """Öffnet den Verschieben-Dialog für das aktuell im Baum markierte Rezept."""
        path = self.selected_recipe_path()
        if path is None:
            QMessageBox.information(
                self,
                "Rezept verschieben",
                "Bitte wähle zuerst ein Rezept im Baum aus (oder ziehe es per Drag & Drop auf einen Ordner).",
            )
            return
        self._prompt_move_recipe(path)

    def _on_item_activated(self, item: QTreeWidgetItem, _col: int = 0) -> None:
        if item.data(0, _ROLE_KIND) == "recipe":
            p = item.data(0, _ROLE_PATH)
            if isinstance(p, Path) and p.is_file():
                self.recipeSelected.emit(p)

    def create_folder(self, parent_dir: Path, name: str) -> Path:
        """Legt einen neuen Unterordner an und aktualisiert den Baum."""
        safe = _sanitize_filename(name)
        if not safe:
            raise ValueError("Ordnername darf nicht leer sein.")
        target = (parent_dir / safe).resolve()
        target.mkdir(parents=True, exist_ok=True)
        self.refresh()
        self.folderChanged.emit()
        return target

    def create_recipe(self, target_dir: Path, title: str, *, author: str = "") -> Path:
        """Erstellt ein neues, regelkonformes `.cook`-Rezept gemäß CONSTITUTION.md §3."""
        clean_title = (title or "").strip()
        stem = _sanitize_filename(clean_title)
        if not stem:
            raise ValueError("Rezeptname darf nicht leer sein.")
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path = (target_dir / f"{stem}.cook").resolve()
        if file_path.exists():
            raise FileExistsError(f"Datei existiert bereits: {file_path.name}")

        meta: dict = {
            "title": clean_title,
            "servings": 2,
            "tags": "rezept",
        }
        if author.strip():
            meta["author"] = author.strip()

        body = "== Vorbereitung ==\n\n\n== Zubereitung ==\n\n"
        file_path.write_text(render_cook_document(meta, body), encoding="utf-8")
        self.refresh()
        self.select_recipe_path(file_path)
        self.recipeCreated.emit(file_path)
        return file_path

    def rename_recipe(self, old_path: Path, new_stem: str) -> Path:
        """Benennt ein `.cook`-Rezept samt zugehöriger Bilder (`Rezeptname.jpg` / `.1.jpg`) um."""
        safe = _sanitize_filename(new_stem)
        if not safe:
            raise ValueError("Neuer Name darf nicht leer sein.")
        old_resolved = old_path.resolve()
        new_path = (old_resolved.parent / f"{safe}.cook").resolve()
        if new_path == old_resolved:
            return old_resolved
        if new_path.exists():
            raise FileExistsError(f"Ziel existiert bereits: {new_path.name}")

        rename_recipe_media(old_resolved, new_path)
        old_resolved.rename(new_path)
        self.refresh()
        self.select_recipe_path(new_path)
        self.recipeRenamed.emit(old_resolved, new_path)
        return new_path

    def move_recipe(self, src_path: Path, target_dir: Path) -> Path:
        """Verschiebt ein `.cook`-Rezept samt Bildern in einen anderen Unterordner."""
        src = src_path.resolve()
        dst_dir = target_dir.resolve()
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = (dst_dir / src.name).resolve()
        if dst == src:
            return src
        if dst.exists():
            raise FileExistsError(f"Ziel existiert bereits: {dst.name}")

        rename_recipe_media(src, dst)
        src.rename(dst)
        self.refresh()
        self.select_recipe_path(dst)
        self.recipeRenamed.emit(src, dst)
        return dst

    def _list_subfolders(self) -> list[Path]:
        if self._root_dir is None:
            return []
        dirs = [self._root_dir]
        for p in sorted(self._root_dir.rglob("*")):
            if (
                p.is_dir()
                and not p.name.startswith(".")
                and p.name.lower() not in _IGNORED_DIRS
                and not self._is_ignored_path(p / "x.cook")
            ):
                dirs.append(p.resolve())
        return dirs

    # --- Interaktive Dialoge ---
    def prompt_new_folder(self) -> None:
        parent_dir = self._selected_target_dir()
        if parent_dir is None:
            QMessageBox.information(self, "Ordner anlegen", "Bitte zuerst einen Rezepte-Ordner öffnen.")
            return
        name, ok = QInputDialog.getText(self, "Neuer Unterordner", "Ordnername:")
        if not ok or not name.strip():
            return
        try:
            self.create_folder(parent_dir, name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Ordner anlegen", str(exc))

    def prompt_new_recipe(self) -> None:
        target_dir = self._selected_target_dir()
        if target_dir is None:
            QMessageBox.information(self, "Neues Rezept", "Bitte zuerst einen Rezepte-Ordner öffnen.")
            return
        title, ok = QInputDialog.getText(self, "Neues Rezept", "Rezepttitel:")
        if not ok or not title.strip():
            return
        try:
            self.create_recipe(target_dir, title)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Neues Rezept", str(exc))

    def _prompt_rename_item(self, item: QTreeWidgetItem) -> None:
        path = item.data(0, _ROLE_PATH)
        kind = item.data(0, _ROLE_KIND)
        if not isinstance(path, Path):
            return
        current = path.stem if kind == "recipe" else path.name
        new_name, ok = QInputDialog.getText(self, "Umbenennen", "Neuer Name:", text=current)
        if not ok or not new_name.strip():
            return
        try:
            if kind == "recipe":
                self.rename_recipe(path, new_name)
            else:
                safe = _sanitize_filename(new_name)
                if not safe:
                    return
                dst = (path.parent / safe).resolve()
                if dst != path:
                    path.rename(dst)
                    self.refresh()
                    self.folderChanged.emit()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Umbenennen", str(exc))

    def _prompt_move_recipe(self, recipe_path: Path) -> None:
        if self._root_dir is None:
            return
        folders = self._list_subfolders()
        labels: list[str] = []
        for f in folders:
            if f == self._root_dir:
                labels.append(f"{self._root_dir.name}/ (Hauptordner)")
            else:
                labels.append(f.relative_to(self._root_dir).as_posix() + "/")
        chosen, ok = QInputDialog.getItem(self, "Rezept verschieben", "Zielordner:", labels, 0, False)
        if not ok or chosen not in labels:
            return
        target_dir = folders[labels.index(chosen)]
        try:
            self.move_recipe(recipe_path, target_dir)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Verschieben", str(exc))

    def _show_context_menu(self, pos) -> None:
        if self._root_dir is None:
            return
        item = self.tree.itemAt(pos)
        menu = QMenu(self)
        menu.addAction("+ Neues Rezept…", self.prompt_new_recipe)
        menu.addAction("+ Neuer Unterordner…", self.prompt_new_folder)

        if item is not None:
            kind = item.data(0, _ROLE_KIND)
            path = item.data(0, _ROLE_PATH)
            menu.addSeparator()
            menu.addAction("Umbenennen…", lambda: self._prompt_rename_item(item))
            if kind == "recipe" and isinstance(path, Path):
                menu.addAction("In Ordner verschieben…", lambda p=path: self._prompt_move_recipe(p))

        menu.addSeparator()
        menu.addAction("Aktualisieren", self.refresh)
        menu.exec(self.tree.viewport().mapToGlobal(pos))
