"""Alltagsdruck- & Etiketten-Dialog (`PrintDialog`) auf Basis von `TypstParamsWidget` & `render_typst`.

Unterstützt alle vier festen Typst-Vorlagen unter `templates/` (SPEC §3.4 & PLAN §6):
1. Einzelrezept (`rezept.typ`)
2. Einkaufsliste / Wagenkunde (`wagenkunde.typ`)
3. Vorratskammer-Bestandsliste (`pantry_inventur.typ`)
4. Gläser-Etiketten DIN A4 (`etiketten_a4.typ`) inkl. konfigurierbarem Raster & Startposition
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cooklang_core import (
    Batch,
    Pantry,
    Recipe,
    ShoppingItem,
    aggregate_shopping_list,
    find_recipe_images,
    format_quantity,
    format_timer_german,
    is_item_low,
    load_aisle_conf,
    load_menu,
    load_pantry,
    load_shopping_checked,
    parse_recipe_file,
    resolve_menu_recipes,
    scale_recipe,
)
from core.settings import AppSettings, detect_tool_path, get_app_base_dir
from core.themes import BUILTIN_THEMES, Theme
from core.typst_runner import TypstError, TypstResult, render_typst
from ui.pantry_view import location_display_name
from ui.typst_params_widget import TypstParamsWidget

PRINT_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("rezept", "Einzelrezept (DIN A4)", "rezept.typ"),
    ("wagenkunde", "Einkaufsliste / Wagenkunde (DIN A4)", "wagenkunde.typ"),
    ("pantry", "Vorratskammer-Bestandsliste (DIN A4)", "pantry_inventur.typ"),
    ("etiketten", "Gläser-Etiketten (DIN A4 mit Startposition)", "etiketten_a4.typ"),
)


def resolve_templates_dir() -> Path:
    """Findet das `templates/`-Verzeichnis (sowohl im Monorepo-Dev-Modus als auch unter Nuitka)."""
    base = get_app_base_dir()
    for cand in (base / "templates", base.parent / "templates"):
        if cand.is_dir():
            return cand.resolve()
    return (base.parent / "templates").resolve()


# ----------------------------------------------------------------------
# Datengetriebene Payload-Builder für die 4 Typst-Vorlagen (Leitplanke 3)
# ----------------------------------------------------------------------
def _format_step_text_german(step) -> str:
    """Rendert einen Schritt für den Druck mit deutscher Timer-Darstellung."""
    parts: list[str] = []
    for tok in step.tokens:
        if tok.type in ("text", "note"):
            parts.append(tok.value)
        elif tok.type == "ingredient":
            qty_unit = " ".join(p for p in (tok.quantity_text, tok.unit) if p).strip()
            parts.append(f"{tok.name} ({qty_unit})" if qty_unit else tok.name)
        elif tok.type == "cookware":
            parts.append(tok.name)
        elif tok.type == "timer":
            dur = format_timer_german(tok.quantity, tok.unit, quantity_text=tok.quantity_text)
            parts.append(f"{tok.name} ({dur})" if (tok.name and dur) else (dur or tok.name))
    return "".join(parts).strip()


def build_recipe_print_payload(recipe: Recipe, *, cover_image_name: str = "") -> dict[str, Any]:
    """Serialisiert ein `Recipe` für `templates/rezept.typ`."""
    servings_disp = format_quantity(recipe.servings) if recipe.servings else ""
    ingredients = [
        {
            "name": ing.name,
            "quantity_text": ing.quantity_text,
            "unit": ing.unit,
            "note": ing.note,
            "fixed": ing.fixed,
        }
        for ing in recipe.ingredients
    ]
    cookware = list(dict.fromkeys(c.name for c in recipe.cookware if c.name))
    timers = [
        f"{t.name + ': ' if t.name else ''}{format_timer_german(t.quantity, t.unit, quantity_text=t.quantity_text)}".strip()
        for t in recipe.timers
    ]
    sections = [
        {
            "name": sec.name,
            "steps": [{"is_note": st.is_note, "text": _format_step_text_german(st)} for st in sec.steps],
        }
        for sec in recipe.sections
    ]
    return {
        "title": recipe.title,
        "author": recipe.author,
        "source": recipe.source,
        "course": recipe.course,
        "servings_display": servings_disp,
        "yield_text": recipe.yield_text,
        "prep_time": recipe.prep_time,
        "cook_time": recipe.cook_time,
        "rest_time": recipe.rest_time,
        "tags": list(recipe.tags),
        "nutrition": recipe.nutrition.to_dict(),
        "cover_image": cover_image_name,
        "ingredients": ingredients,
        "cookware": cookware,
        "timers": timers,
        "sections": sections,
    }


def build_shopping_print_payload(
    items: Iterable[ShoppingItem],
    *,
    source_label: str = "",
    today: date | None = None,
) -> dict[str, Any]:
    """Serialisiert aggregierte Einkaufslisten-Posten nach Gängen für `templates/wagenkunde.typ`."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        grouped.setdefault(it.aisle or "Sonstiges", []).append(
            {
                "name": it.name,
                "quantity_text": it.quantity_text,
                "unit": it.unit,
                "checked": bool(it.checked),
                "in_pantry": bool(it.in_pantry),
                "sources": list(it.sources),
            }
        )
    return {
        "generated_date": (today or date.today()).isoformat(),
        "source_label": source_label,
        "groups": [{"aisle": k, "items": v} for k, v in grouped.items()],
    }


def build_pantry_print_payload(
    pantry: Pantry,
    *,
    warn_days: int = 7,
    today: date | None = None,
) -> dict[str, Any]:
    """Serialisiert `pantry.toml` für `templates/pantry_inventur.typ`."""
    ref = today or date.today()
    cutoff = ref + timedelta(days=max(1, int(warn_days)))
    locs: list[dict[str, Any]] = []
    for loc_key in sorted(pantry.locations.keys(), key=str.lower):
        rows: list[dict[str, Any]] = []
        for it in sorted(pantry.locations[loc_key], key=lambda x: x.name.lower()):
            expired = it.expire is not None and it.expire < ref
            exp_soon = it.expire is not None and ref <= it.expire <= cutoff
            rows.append(
                {
                    "name": it.name,
                    "quantity_text": it.quantity_text,
                    "unit": it.unit,
                    "bought": it.bought.isoformat() if it.bought else "—",
                    "expire": it.expire.isoformat() if it.expire else "—",
                    "low_text": it.low_text,
                    "low_unit": it.low_unit,
                    "is_expired": expired,
                    "is_expiring_soon": exp_soon,
                    "is_low": is_item_low(it),
                }
            )
        locs.append({"key": loc_key, "label": location_display_name(loc_key), "items": rows})
    return {
        "generated_date": ref.isoformat(),
        "locations": locs,
    }


def labels_from_pantry(
    pantry: Pantry,
    *,
    location_filter: str = "",
    warenkunde_service: Any = None,
) -> list[dict[str, str]]:
    """Erzeugt Etiketten-Datensätze aus `pantry.toml` (optional angereichert via Warenkunde-Service)."""
    loc_low = (location_filter or "").strip().lower()
    out: list[dict[str, str]] = []
    for item in pantry.all_items():
        if loc_low and item.location.lower() != loc_low:
            continue
        botanical = ""
        family = ""
        subtitle = ""
        image_path = ""
        if warenkunde_service is not None and hasattr(warenkunde_service, "lookup"):
            try:
                wk = warenkunde_service.lookup(item.name) or {}
                botanical = str(wk.get("botanical", "")).strip()
                family = str(wk.get("family", "")).strip()
                subtitle = str(wk.get("part", "")).strip()
                image_path = str(wk.get("image_path", "")).strip()
            except (RuntimeError, TypeError, ValueError, KeyError, AttributeError):
                pass
        meta_parts: list[str] = []
        if item.bought:
            meta_parts.append(f"Seit {item.bought.isoformat()}")
        if item.expire:
            meta_parts.append(f"MHD {item.expire.isoformat()}")
        elif item.quantity_text:
            meta_parts.append(f"{item.quantity_text} {item.unit}".strip())
        out.append(
            {
                "title": item.name,
                "botanical": botanical,
                "family": family,
                "subtitle": subtitle or location_display_name(item.location),
                "meta": " · ".join(meta_parts),
                "image_path": image_path,
            }
        )
    out.sort(key=lambda d: d["title"].lower())
    return out


def labels_from_recipe(
    recipe: Recipe,
    *,
    bottled_date: date | None = None,
    count: int = 1,
) -> list[dict[str, str]]:
    """Erzeugt Vorrats-Etiketten für ein eingekochtes Rezept (z. B. Pesto, Marmelade)."""
    d = (bottled_date or date.today()).isoformat()
    sub = recipe.yield_text or recipe.course or "Hausgemacht"
    entry = {
        "title": recipe.title,
        "botanical": "",
        "family": "",
        "subtitle": sub,
        "meta": f"Abgefüllt: {d}",
    }
    return [dict(entry) for _ in range(max(1, int(count)))]


def labels_from_batch(batch: Batch, *, count: int = 1) -> list[dict[str, str]]:
    """Erzeugt Gläser-Etiketten für einen Langzeit-Ansatz (*„Angesetzt am … · Fertig ab …“*)."""
    meta_parts: list[str] = []
    if batch.started is not None:
        meta_parts.append(f"Angesetzt am {batch.started.strftime('%d.%m.%Y')}")
    if batch.target_date is not None:
        meta_parts.append(f"Fertig ab {batch.target_date.strftime('%d.%m.%Y')}")
    entry = {
        "title": batch.title,
        "botanical": "",
        "family": "",
        "subtitle": batch.notes or "Hausgemachter Ansatz",
        "meta": " · ".join(meta_parts),
    }
    return [dict(entry) for _ in range(max(1, int(count)))]


def build_labels_print_payload(labels: list[dict[str, str]]) -> dict[str, Any]:
    """Serialisiert Etiketten-Einträge für `templates/etiketten_a4.typ`."""
    return {"labels": labels}


def compile_print_template(
    template_path: Path,
    output_pdf: Path,
    *,
    payload: dict[str, Any],
    params: dict[str, str] | None = None,
    extra_assets: list[Path] | None = None,
    typst_bin: str | Path | None = None,
) -> TypstResult:
    """Kompiliert eine Kochmaschine-Typst-Vorlage sicher im temporären `--root` zu PDF."""
    if not template_path.is_file():
        raise TypstError(f"Typst-Vorlage nicht gefunden: {template_path}")

    with tempfile.TemporaryDirectory(prefix="kochmaschine_print_") as tmp_str:
        tmp_root = Path(tmp_str)
        tpl_copy = tmp_root / template_path.name
        shutil.copy2(template_path, tpl_copy)
        for asset in extra_assets or []:
            if asset and asset.is_file():
                shutil.copy2(asset, tmp_root / asset.name)
        return render_typst(
            tpl_copy,
            output_pdf,
            inputs=params or {},
            data=payload,
            typst_bin=typst_bin,
            root_dir=tmp_root,
        )


# ----------------------------------------------------------------------
# Druck- & Etiketten-Dialog (Qt)
# ----------------------------------------------------------------------
class PrintDialog(QDialog):
    """Einheitlicher Alltagsdruck-Dialog für Rezept, Wagenkunde, Pantry-Inventur & DIN-A4-Etiketten."""

    def __init__(
        self,
        *,
        recipes_dir: Path | None = None,
        current_recipe_path: Path | None = None,
        current_menu_path: Path | None = None,
        settings: AppSettings | None = None,
        warenkunde_service: Any = None,
        initial_mode: str = "rezept",
        initial_labels: list[dict[str, str]] | None = None,
        theme: Theme | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Alltagsdruck & Gläser-Etiketten (Typst)")
        self.resize(840, 620)
        self._recipes_dir = recipes_dir.resolve() if recipes_dir else None
        self._current_recipe_path = current_recipe_path.resolve() if current_recipe_path else None
        self._current_menu_path = current_menu_path.resolve() if current_menu_path else None
        self._settings = settings
        self._warenkunde_service = warenkunde_service
        self._initial_labels = list(initial_labels) if initial_labels else None
        self._templates_dir = resolve_templates_dir()
        self._theme = theme or BUILTIN_THEMES["papier"]

        self._build_ui()
        self._apply_theme(self._theme)
        self._populate_sources()
        if self._initial_labels:
            self.labels_table.setRowCount(0)
            for row in self._initial_labels:
                self.add_label_row(row)

        idx = self.mode_combo.findData(initial_mode)
        self.mode_combo.setCurrentIndex(max(idx, 0))
        self._on_mode_changed()

    def _apply_theme(self, theme: Theme) -> None:
        self.setStyleSheet(
            f"""
            QDialog, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
                color: {theme.heading_fg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }}
            QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit, QTableWidget {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
            }}
            QPushButton {{
                background-color: {theme.paper_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # 1. Druckformat-Auswahl
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Druckvorlage:"))
        self.mode_combo = QComboBox()
        for key, label, _fname in PRINT_TEMPLATES:
            self.mode_combo.addItem(label, key)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        top_row.addWidget(self.mode_combo, stretch=1)

        typst_bin = self._resolve_typst_bin()
        self.typst_lbl = QLabel(
            f"✓ Typst: {Path(typst_bin).name}" if typst_bin else "⚠ Typst nicht gefunden"
        )
        self.typst_lbl.setStyleSheet(
            f"color: {self._theme.insert_fg if typst_bin else self._theme.delete_fg}; font-size: 11px;"
        )
        top_row.addWidget(self.typst_lbl)
        root.addLayout(top_row)

        # 2. Zweispaltiger Bereich: links Datenquelle, rechts dynamische @param-Optionen
        body = QHBoxLayout()
        body.setSpacing(10)

        src_box = QGroupBox("1. Daten & Inhalt")
        src_lay = QVBoxLayout(src_box)
        self.source_stack = QStackedWidget()
        self.source_stack.addWidget(self._build_recipe_source_page())
        self.source_stack.addWidget(self._build_shopping_source_page())
        self.source_stack.addWidget(self._build_pantry_source_page())
        self.source_stack.addWidget(self._build_labels_source_page())
        src_lay.addWidget(self.source_stack, stretch=1)
        body.addWidget(src_box, stretch=3)

        param_box = QGroupBox("2. Vorlagen-Optionen (@param)")
        param_lay = QVBoxLayout(param_box)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.params_widget = TypstParamsWidget()
        scroll.setWidget(self.params_widget)
        param_lay.addWidget(scroll, stretch=1)

        btn_reset = QPushButton("Standardwerte wiederherstellen")
        btn_reset.clicked.connect(self.params_widget.reset_defaults)
        param_lay.addWidget(btn_reset)
        body.addWidget(param_box, stretch=2)

        root.addLayout(body, stretch=1)

        # 3. Aktionsleiste
        actions = QHBoxLayout()
        actions.addStretch()
        self.btn_export_open = QPushButton("🖨 PDF erstellen & öffnen")
        self.btn_export_open.setDefault(True)
        self.btn_export_open.clicked.connect(lambda: self._run_export(open_after=True))
        self.btn_export_save = QPushButton("💾 Als PDF speichern…")
        self.btn_export_save.clicked.connect(lambda: self._run_export(open_after=False))
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.reject)

        actions.addWidget(self.btn_export_open)
        actions.addWidget(self.btn_export_save)
        actions.addWidget(btn_close)
        root.addLayout(actions)

    def _build_recipe_source_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.recipe_combo = QComboBox()
        form.addRow("Rezept (.cook):", self.recipe_combo)

        self.recipe_servings_spin = QDoubleSpinBox()
        self.recipe_servings_spin.setRange(0.0, 100.0)
        self.recipe_servings_spin.setDecimals(1)
        self.recipe_servings_spin.setSpecialValueText("Original-Portionen")
        self.recipe_servings_spin.setValue(0.0)
        form.addRow("Skalieren auf:", self.recipe_servings_spin)
        return page

    def _build_shopping_source_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.shopping_menu_combo = QComboBox()
        form.addRow("Wochenplan (.menu):", self.shopping_menu_combo)

        self.chk_shop_exclude_pantry = QCheckBox("Vorräte aus pantry.toml ausblenden")
        form.addRow("", self.chk_shop_exclude_pantry)
        return page

    def _build_pantry_source_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        self.pantry_summary_lbl = QLabel("Liest alle Lagerorte direkt aus `pantry.toml`.")
        self.pantry_summary_lbl.setWordWrap(True)
        lay.addWidget(self.pantry_summary_lbl)
        lay.addStretch()
        return page

    def _build_labels_source_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(6)

        fill_row = QHBoxLayout()
        btn_spices = QPushButton("Aus Gewürzen")
        btn_spices.clicked.connect(lambda: self.load_labels_from_pantry("spices"))
        btn_all_pantry = QPushButton("Alle Vorräte")
        btn_all_pantry.clicked.connect(lambda: self.load_labels_from_pantry(""))
        btn_cur_recipe = QPushButton("+ Aktuelles Rezept")
        btn_cur_recipe.clicked.connect(self.append_label_from_current_recipe)
        btn_add_row = QPushButton("+ Zeile")
        btn_add_row.clicked.connect(lambda: self.add_label_row({"title": "Neues Etikett"}))
        btn_clear = QPushButton("Leeren")
        btn_clear.clicked.connect(lambda: self.labels_table.setRowCount(0))

        for b in (btn_spices, btn_all_pantry, btn_cur_recipe, btn_add_row, btn_clear):
            fill_row.addWidget(b)
        lay.addLayout(fill_row)

        self.labels_table = QTableWidget(0, 5)
        self.labels_table.setHorizontalHeaderLabels(
            ["Titel", "Botanisch", "Familie", "Untertitel", "Datum / Info"]
        )
        self.labels_table.verticalHeader().setVisible(False)
        hdr = self.labels_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.labels_table, stretch=1)
        return page

    # ------------------------------------------------------------------
    # Quellen füllen & Etiketten-Tabelle
    # ------------------------------------------------------------------
    def _populate_sources(self) -> None:
        self.recipe_combo.clear()
        self.shopping_menu_combo.clear()

        if self._recipes_dir is not None and self._recipes_dir.is_dir():
            for cook in sorted(self._recipes_dir.rglob("*.cook")):
                if any(part.startswith(".") for part in cook.relative_to(self._recipes_dir).parts):
                    continue
                rel = cook.relative_to(self._recipes_dir).as_posix()
                self.recipe_combo.addItem(rel, cook.resolve())
            if self._current_recipe_path is not None:
                idx = self.recipe_combo.findData(self._current_recipe_path)
                if idx >= 0:
                    self.recipe_combo.setCurrentIndex(idx)

            for mf in sorted(self._recipes_dir.glob("*.menu")):
                self.shopping_menu_combo.addItem(mf.name, mf.resolve())
            if self._current_menu_path is not None:
                idx_m = self.shopping_menu_combo.findData(self._current_menu_path)
                if idx_m >= 0:
                    self.shopping_menu_combo.setCurrentIndex(idx_m)

            pantry = load_pantry(self._recipes_dir / "pantry.toml")
            self.pantry_summary_lbl.setText(
                f"Quelle: pantry.toml ({len(pantry.all_items())} Artikel in {len(pantry.locations)} Lagerorten)."
            )
            # Etiketten-Tabelle initial sinnvoll mit Gewürzen (oder allen Vorräten) vorbefüllen
            self.load_labels_from_pantry("spices")
            if self.labels_table.rowCount() == 0:
                self.load_labels_from_pantry("")

    def add_label_row(self, entry: dict[str, str]) -> None:
        r = self.labels_table.rowCount()
        self.labels_table.insertRow(r)
        for col, key in enumerate(("title", "botanical", "family", "subtitle", "meta")):
            item = QTableWidgetItem(str(entry.get(key, "")))
            if col == 0 and entry.get("image_path"):
                item.setData(Qt.ItemDataRole.UserRole, str(entry.get("image_path", "")))
            self.labels_table.setItem(r, col, item)

    def load_labels_from_pantry(self, location_filter: str = "") -> None:
        if self._recipes_dir is None:
            return
        pantry = load_pantry(self._recipes_dir / "pantry.toml")
        rows = labels_from_pantry(
            pantry,
            location_filter=location_filter,
            warenkunde_service=self._warenkunde_service,
        )
        self.labels_table.setRowCount(0)
        for row in rows:
            self.add_label_row(row)

    def append_label_from_current_recipe(self) -> None:
        target = self._current_recipe_path or self.recipe_combo.currentData()
        if not isinstance(target, Path) or not target.is_file():
            return
        recipe = parse_recipe_file(target)
        for row in labels_from_recipe(recipe):
            self.add_label_row(row)

    def collect_label_rows(self) -> list[dict[str, str]]:
        keys = ("title", "botanical", "family", "subtitle", "meta")
        rows: list[dict[str, str]] = []
        for r in range(self.labels_table.rowCount()):
            entry: dict[str, str] = {}
            img_path = ""
            for c, key in enumerate(keys):
                it = self.labels_table.item(r, c)
                entry[key] = it.text().strip() if it is not None else ""
                if c == 0 and it is not None:
                    img_path = str(it.data(Qt.ItemDataRole.UserRole) or "").strip()
            if any(entry.values()):
                if img_path:
                    entry["image_path"] = img_path
                rows.append(entry)
        return rows

    # ------------------------------------------------------------------
    # Moduswechsel & PDF-Erzeugung
    # ------------------------------------------------------------------
    @property
    def current_mode(self) -> str:
        return str(self.mode_combo.currentData() or "rezept")

    def _template_file_for_mode(self, mode: str) -> Path:
        for key, _label, fname in PRINT_TEMPLATES:
            if key == mode:
                return self._templates_dir / fname
        return self._templates_dir / "rezept.typ"

    def _on_mode_changed(self) -> None:
        idx = self.mode_combo.currentIndex()
        self.source_stack.setCurrentIndex(max(idx, 0))
        tpl_path = self._template_file_for_mode(self.current_mode)
        self.params_widget.load_template(tpl_path)

    def _resolve_typst_bin(self) -> str:
        if self._settings is not None:
            cfg = (self._settings.tool_paths.get("typst") or "").strip()
            if cfg and Path(cfg).is_file():
                return cfg
        return detect_tool_path("typst")

    def _prepare_current_job(self) -> tuple[Path, dict[str, Any], list[Path], str]:
        mode = self.current_mode
        tpl = self._template_file_for_mode(mode)
        extra_assets: list[Path] = []

        if mode == "rezept":
            cook_path = self.recipe_combo.currentData()
            if not isinstance(cook_path, Path) or not cook_path.is_file():
                raise ValueError("Bitte wähle ein gültiges .cook-Rezept aus.")
            recipe = parse_recipe_file(cook_path)
            target_serv = self.recipe_servings_spin.value()
            if target_serv > 0:
                recipe = scale_recipe(recipe, target_servings=target_serv)
            media = find_recipe_images(cook_path)
            cover_name = ""
            if media.cover is not None and media.cover.is_file():
                cover_name = media.cover.name
                extra_assets.append(media.cover)
            payload = build_recipe_print_payload(recipe, cover_image_name=cover_name)
            return tpl, payload, extra_assets, f"{cook_path.stem}.pdf"

        if mode == "wagenkunde":
            if self._recipes_dir is None:
                raise ValueError("Kein Rezepte-Ordner ausgewählt.")
            menu_path = self.shopping_menu_combo.currentData()
            if not isinstance(menu_path, Path) or not menu_path.is_file():
                raise ValueError("Bitte wähle einen Wochenplan (.menu) aus.")
            plan = load_menu(menu_path, base_dir=self._recipes_dir)
            recipes = resolve_menu_recipes(plan, recipes_root=self._recipes_dir, skip_missing=True)
            aisles = load_aisle_conf(self._recipes_dir / "config" / "aisle.conf")
            pantry = load_pantry(self._recipes_dir / "pantry.toml")
            checked = load_shopping_checked(self._recipes_dir / ".shopping-checked")
            items = aggregate_shopping_list(
                recipes,
                aisle_config=aisles,
                pantry=pantry,
                checked=checked,
                exclude_pantry=self.chk_shop_exclude_pantry.isChecked(),
            )
            payload = build_shopping_print_payload(items, source_label=menu_path.name)
            return tpl, payload, extra_assets, f"Wagenkunde_{menu_path.stem}.pdf"

        if mode == "pantry":
            if self._recipes_dir is None:
                raise ValueError("Kein Rezepte-Ordner ausgewählt.")
            pantry = load_pantry(self._recipes_dir / "pantry.toml")
            payload = build_pantry_print_payload(pantry)
            return tpl, payload, extra_assets, "Vorratskammer_Inventur.pdf"

        # Etiketten
        labels = self.collect_label_rows()
        if not labels:
            raise ValueError("Keine Etiketten in der Liste vorhanden.")
        prepared_labels: list[dict[str, str]] = []
        for row in labels:
            item_dict = {k: v for k, v in row.items() if k != "image_path"}
            raw_img = row.get("image_path", "").strip()
            if raw_img:
                img_p = Path(raw_img)
                if img_p.is_file():
                    extra_assets.append(img_p)
                    item_dict["image"] = img_p.name
            prepared_labels.append(item_dict)
        payload = build_labels_print_payload(prepared_labels)
        return tpl, payload, extra_assets, "Glaeser_Etiketten_A4.pdf"

    def export_pdf(self, output_pdf: Path) -> TypstResult:
        """Erzeugt das PDF für die aktuelle Dialog-Auswahl (direkt auch in Tests aufrufbar)."""
        tpl, payload, extra_assets, _suggested = self._prepare_current_job()
        typst_bin = self._resolve_typst_bin() or None
        return compile_print_template(
            tpl,
            output_pdf,
            payload=payload,
            params=self.params_widget.get_values(),
            extra_assets=extra_assets,
            typst_bin=typst_bin,
        )

    def _run_export(self, *, open_after: bool) -> None:
        try:
            _tpl, _payload, _assets, suggested_name = self._prepare_current_job()
        except ValueError as exc:
            QMessageBox.information(self, "Alltagsdruck", str(exc))
            return

        if open_after:
            out_dir = Path(tempfile.gettempdir()) / "Kochmaschine_Druck"
            out_dir.mkdir(parents=True, exist_ok=True)
            target_pdf = out_dir / suggested_name
        else:
            start_dir = str(self._recipes_dir) if self._recipes_dir else str(Path.home())
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "PDF speichern",
                str(Path(start_dir) / suggested_name),
                "PDF-Dokument (*.pdf)",
            )
            if not chosen:
                return
            target_pdf = Path(chosen)

        try:
            result = self.export_pdf(target_pdf)
        except (TypstError, ValueError, OSError) as exc:
            QMessageBox.warning(self, "Druck fehlgeschlagen", str(exc))
            return

        if open_after:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(result.output_pdf)))
        else:
            QMessageBox.information(
                self,
                "PDF erstellt",
                f"PDF erfolgreich gespeichert:\n{result.output_pdf}",
            )
