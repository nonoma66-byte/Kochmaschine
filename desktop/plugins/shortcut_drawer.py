"""
Shortcut-Spickzettel (Overlay-Plugin) für SchreibmaschinePY (Plugin-API v2.1).

Blendet per Umschalt+F1 (oder Statusleisten-Button) ein zentriertes, themenadaptives
Overlay mit allen aktuellen Kern- und Plugin-Tastenkürzeln als Tastenkappen ein.
- Live-Suchfilter (Titel, Kürzel, Kategorie, Stichwörter)
- Direkte Ausführung per Klick (oder Enter auf den ersten Treffer)
- Pin-Modus (📌) zum dauerhaften Offenlassen während des Schreibens
- 100 % dynamisch aus Kern + aktiven Plugins, sauberes Aufräumen via ctx.on_unload()
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Shortcut-Spickzettel (Overlay)",
    "version": "1.0",
    "category": "Optik & UI",
    "description": (
        "Schnelles Shortcut-Overlay (Umschalt+F1) mit allen aktiven Kern- und Plugin-Kürzeln "
        "als Tastenkappen, Live-Suchfilter, direkter Ausführung per Klick und Pin-Modus."
    ),
}

DEFAULT_CONFIG: dict[str, Any] = {
    "include_without_shortcut": False,
    "pinned": False,
}

CATEGORY_ORDER: tuple[str, ...] = (
    "Datei & Projekt",
    "Text & Djot-Formatierung",
    "Lektorat & Suche",
    "Ansicht & Mechanik",
    "Plugins",
)

_TOKEN_MAP: dict[str, str] = {
    "ctrl": "Strg",
    "control": "Strg",
    "strg": "Strg",
    "shift": "Umschalt",
    "umschalt": "Umschalt",
    "alt": "Alt",
    "meta": "Win",
    "return": "Enter",
    "enter": "Enter",
    "esc": "Esc",
    "escape": "Esc",
    "tab": "Tab",
    "space": "Leertaste",
    "backspace": "⌫",
    "del": "Entf",
    "delete": "Entf",
    "plus": "+",
    "minus": "−",
    "-": "−",
}


@dataclass
class ShortcutEntry:
    """Ein einzelner Eintrag im Shortcut-Spickzettel."""

    title: str
    shortcut: str
    tokens: list[str] = field(default_factory=list)
    category: str = "Ansicht & Mechanik"
    source: str = "core"
    keywords: str = ""
    callback: Callable[[], Any] | None = None


def normalize_shortcut_tokens(raw: str) -> list[str]:
    """Zerlegt einen Shortcut-String (z. B. 'Ctrl+Shift+T' oder 'Strg++') in saubere Tastenkappen."""
    s = (raw or "").strip()
    if not s:
        return []

    # Sonderfall: 'Ctrl++' oder 'Strg++' (Zoom vergrößern)
    trailing_plus = s.endswith("++")
    if trailing_plus:
        s = s[:-1]

    raw_parts = [p.strip() for p in s.split("+") if p.strip()]
    if trailing_plus:
        raw_parts.append("+")

    tokens: list[str] = []
    for part in raw_parts:
        low = part.lower()
        mapped = _TOKEN_MAP.get(low)
        if mapped is not None:
            tokens.append(mapped)
        elif len(part) == 1:
            tokens.append(part.upper())
        elif re.match(r"^f\d{1,2}$", low):
            tokens.append(part.upper())
        else:
            tokens.append(part)
    return tokens


def format_shortcut_display(raw: str) -> str:
    """Liefert eine einheitlich normalisierte Textdarstellung (z. B. 'Strg+Umschalt+T')."""
    tokens = normalize_shortcut_tokens(raw)
    return "+".join(tokens)


def categorize_entry(title: str, shortcut: str, source: str, keywords: str) -> str:
    """Ordnet einen Befehl sauber in eine der 5 Spickzettel-Rubriken ein."""
    if source != "core":
        return "Plugins"

    blob = f"{title} {shortcut} {keywords}".lower()
    if any(
        kw in blob
        for kw in (
            "lektorat",
            "suchen",
            "ersetzen",
            "find",
            "notiz",
            "einfügen ({+",
            "streichen ({-",
            "hervorheben",
            "kommentar",
            "f12",
        )
    ):
        return "Lektorat & Suche"

    if any(
        kw in blob
        for kw in (
            "datei",
            "speichern",
            "öffnen",
            "projekt",
            "export",
            "import",
            "einstellung",
            "lexikon",
            "zeitschiene",
            "quellen",
            "plugin",
        )
    ):
        return "Datei & Projekt"

    if any(
        kw in blob
        for kw in (
            "fett",
            "kursiv",
            "hochgestellt",
            "tiefgestellt",
            "überschrift",
            "fußnote",
            "tabelle",
            "glyphen",
            "zwischenablage",
            "paste",
            "sonderzeichen",
        )
    ):
        return "Text & Djot-Formatierung"

    return "Ansicht & Mechanik"


def _extra_editor_entries(ctx: Any) -> list[ShortcutEntry]:
    """Ergänzt direkte Editor- & Hauptfenster-Shortcuts, die nicht in get_core_commands() stehen."""
    win = getattr(ctx, "window", None)
    ed = getattr(ctx, "editor", None)

    def _safe_wrap(left: str, right: str) -> Callable[[], Any] | None:
        if ed is not None and hasattr(ed, "wrap_selection"):
            return lambda: ed.wrap_selection(left, right)
        return None

    specs: list[tuple[str, str, str, str, Callable[[], Any] | None]] = [
        (
            "Befehlspalette öffnen",
            "Ctrl+P",
            "Ansicht & Mechanik",
            "palette befehle suchen kommando",
            getattr(win, "open_command_palette", None) if win is not None else None,
        ),
        ("Fett (*Text*)", "Ctrl+B", "Text & Djot-Formatierung", "fett bold formatierung", _safe_wrap("*", "*")),
        ("Kursiv (_Text_)", "Ctrl+I", "Text & Djot-Formatierung", "kursiv italic formatierung", _safe_wrap("_", "_")),
        ("Hochgestellt (^Text^)", "Ctrl+Alt+H", "Text & Djot-Formatierung", "hochgestellt sup", _safe_wrap("^", "^")),
        ("Tiefgestellt (~Text~)", "Ctrl+Alt+T", "Text & Djot-Formatierung", "tiefgestellt sub", _safe_wrap("~", "~")),
        (
            "Fußnote einfügen ([^1])",
            "Ctrl+Shift+F",
            "Text & Djot-Formatierung",
            "fußnote anmerkung footnote",
            getattr(ed, "insert_footnote", None) if ed is not None else None,
        ),
        (
            "Überschrift Ebene 1–6",
            "Ctrl+1",
            "Text & Djot-Formatierung",
            "überschrift heading h1 h2 h3 strg+1 strg+2 strg+3 strg+4 strg+5 strg+6",
            (lambda: ed.set_heading_level(1)) if (ed is not None and hasattr(ed, "set_heading_level")) else None,
        ),
        (
            "Lektorat: Hervorheben ({=Text=})",
            "Ctrl+Shift+M",
            "Lektorat & Suche",
            "lektorat marker hervorheben highlight",
            _safe_wrap("{=", "=}"),
        ),
        (
            "Lektorat: Unsichtbare Notiz ({% … %})",
            "Ctrl+Shift+N",
            "Lektorat & Suche",
            "lektorat notiz kommentar unsichtbar",
            _safe_wrap("{% ", " %}"),
        ),
        (
            "Schrift vergrößern (Zoom +)",
            "Ctrl++",
            "Ansicht & Mechanik",
            "zoom groesser schrift ansicht",
            getattr(ed, "zoom_in", None) if ed is not None else None,
        ),
        (
            "Schrift verkleinern (Zoom −)",
            "Ctrl+-",
            "Ansicht & Mechanik",
            "zoom kleiner schrift ansicht",
            getattr(ed, "zoom_out", None) if ed is not None else None,
        ),
        (
            "Zoom zurücksetzen",
            "Ctrl+0",
            "Ansicht & Mechanik",
            "zoom standard 100% ansicht",
            getattr(ed, "reset_zoom", None) if ed is not None else None,
        ),
    ]

    out: list[ShortcutEntry] = []
    for title, sc, cat, kw, cb in specs:
        toks = normalize_shortcut_tokens(sc)
        out.append(
            ShortcutEntry(
                title=title,
                shortcut="+".join(toks),
                tokens=toks,
                category=cat,
                source="core",
                keywords=kw,
                callback=cb,
            )
        )
    return out


def collect_shortcut_entries(ctx: Any, *, include_without_shortcut: bool = False) -> list[ShortcutEntry]:
    """Sammelt live alle Kern-, Editor- und Plugin-Befehle inkl. Callbacks und Tastenkappen."""
    entries: list[ShortcutEntry] = []
    seen_shortcuts: set[str] = set()
    seen_titles: set[str] = set()

    win = getattr(ctx, "window", None)

    # 1. Kernbefehle direkt inkl. Callback
    if win is not None and hasattr(win, "get_core_commands"):
        for cmd in win.get_core_commands():
            sc_raw = str(getattr(cmd, "shortcut", "") or "").strip()
            toks = normalize_shortcut_tokens(sc_raw)
            if not toks and not include_without_shortcut:
                continue
            sc_disp = "+".join(toks)
            title = str(getattr(cmd, "title", "") or "").strip()
            if not title:
                continue
            kw = str(getattr(cmd, "keywords", "") or "")
            entries.append(
                ShortcutEntry(
                    title=title,
                    shortcut=sc_disp,
                    tokens=toks,
                    category=categorize_entry(title, sc_disp, "core", kw),
                    source="core",
                    keywords=kw,
                    callback=getattr(cmd, "callback", None),
                )
            )
            if sc_disp:
                seen_shortcuts.add(sc_disp.lower())
            seen_titles.add(title.lower())

    # 2. Direkte Editor-/Formatierungs-Shortcuts ergänzen (ohne Dubletten)
    for extra in _extra_editor_entries(ctx):
        if extra.shortcut.lower() in seen_shortcuts or extra.title.lower() in seen_titles:
            continue
        entries.append(extra)
        if extra.shortcut:
            seen_shortcuts.add(extra.shortcut.lower())
        seen_titles.add(extra.title.lower())

    # 3. Aktive Plugin-Befehle inkl. Callback (bevorzugt direkt aus plugin_manager.commands)
    pm = getattr(win, "plugin_manager", None) if win is not None else None
    plugin_cmds = getattr(pm, "commands", None) if pm is not None else None
    if plugin_cmds is not None:
        for pcmd in plugin_cmds:
            sc_raw = str(getattr(pcmd, "shortcut", "") or "").strip()
            toks = normalize_shortcut_tokens(sc_raw)
            if not toks and not include_without_shortcut:
                continue
            sc_disp = "+".join(toks)
            title = str(getattr(pcmd, "title", "") or "").strip()
            if not title:
                continue
            pid = str(getattr(pcmd, "plugin_id", "plugin") or "plugin")
            kw = f"{getattr(pcmd, 'keywords', '')} {pid}".strip()
            entries.append(
                ShortcutEntry(
                    title=title,
                    shortcut=sc_disp,
                    tokens=toks,
                    category="Plugins",
                    source=pid,
                    keywords=kw,
                    callback=getattr(pcmd, "callback", None),
                )
            )
    elif hasattr(ctx, "get_all_commands"):
        # Fallback für Minimal-Contexts (z. B. Tests)
        for item in ctx.get_all_commands():
            src = str(item.get("source", "core") or "core")
            if src == "core" and seen_titles:
                continue
            sc_raw = str(item.get("shortcut", "") or "").strip()
            toks = normalize_shortcut_tokens(sc_raw)
            if not toks and not include_without_shortcut:
                continue
            sc_disp = "+".join(toks)
            title = str(item.get("title", "") or "").strip()
            if not title or title.lower() in seen_titles:
                continue
            kw = str(item.get("keywords", "") or "")
            entries.append(
                ShortcutEntry(
                    title=title,
                    shortcut=sc_disp,
                    tokens=toks,
                    category=categorize_entry(title, sc_disp, src, kw),
                    source=src,
                    keywords=kw,
                    callback=None,
                )
            )

    cat_rank = {c: i for i, c in enumerate(CATEGORY_ORDER)}
    entries.sort(key=lambda e: (cat_rank.get(e.category, 99), 0 if e.tokens else 1, e.title.lower()))
    return entries


def filter_shortcut_entries(entries: list[ShortcutEntry], query: str) -> list[ShortcutEntry]:
    """Filtert Shortcut-Einträge case-insensitiv über alle Wörter der Suchanfrage."""
    terms = [t.strip().lower() for t in (query or "").split() if t.strip()]
    if not terms:
        return list(entries)

    matched: list[ShortcutEntry] = []
    for e in entries:
        haystack = f"{e.title} {e.shortcut} {' '.join(e.tokens)} {e.category} {e.keywords} {e.source}".lower()
        if all(t in haystack for t in terms):
            matched.append(e)
    return matched


# -----------------------------------------------------------------------------
# Overlay-UI (Tastenkappen, Live-Filter, Klick-Ausführung & Pin-Modus)
# -----------------------------------------------------------------------------
class _ShortcutRowButton(QPushButton):
    """Klickbare Spickzettel-Zeile: links Befehlsname, rechts edle Tastenkappen-Badges."""

    def __init__(self, entry: ShortcutEntry, on_trigger: Callable[[ShortcutEntry], None], parent=None):
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("shortcutRowBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor if entry.callback else Qt.CursorShape.ArrowCursor)
        self.setFlat(True)
        self.setMinimumHeight(30)
        if entry.callback is not None:
            self.setToolTip(f"Klicken zum Ausführen: {entry.title}")
            self.clicked.connect(lambda _chk=False: on_trigger(entry))
        else:
            self.setToolTip(entry.title)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(6)

        lbl_title = QLabel(entry.title, self)
        lbl_title.setObjectName("shortcutTitleLbl")
        lbl_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(lbl_title, 1)

        if entry.tokens:
            for idx, tok in enumerate(entry.tokens):
                if idx > 0:
                    plus = QLabel("+", self)
                    plus.setObjectName("shortcutPlusLbl")
                    plus.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                    lay.addWidget(plus)
                cap = QLabel(tok, self)
                cap.setObjectName("shortcutKeycap")
                cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cap.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                lay.addWidget(cap)
        else:
            none_lbl = QLabel("—", self)
            none_lbl.setObjectName("shortcutPlusLbl")
            none_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(none_lbl)


class _HostResizeWatcher(QObject):
    """Beobachtet Größenänderungen am Hauptfenster/Host, damit die angepinnte Schublade am Blattrand bleibt."""

    def __init__(self, on_resize: Callable[[], None], parent=None):
        super().__init__(parent)
        self._on_resize = on_resize

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest):
            self._on_resize()
        return False


class ShortcutOverlayDialog(QWidget):
    """Shortcut-Overlay: zentriertes Popup (ungepinnt) oder halbtransparente linke Schublade bis zum Blattrand (angepinnt)."""

    def __init__(self, ctx: Any, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._cfg = ctx.load_config(dict(DEFAULT_CONFIG)) or dict(DEFAULT_CONFIG)
        self._pinned = bool(self._cfg.get("pinned", False))
        self._all_entries: list[ShortcutEntry] = []
        self._visible_entries: list[ShortcutEntry] = []
        self._loading = False
        self._watcher: _HostResizeWatcher | None = None
        self._watched_host: QWidget | None = None
        self._watched_splitter: Any = None

        self.setWindowTitle("Shortcut-Spickzettel — KochmaschinePY")
        self.setAutoFillBackground(False)
        self.resize(820, 560)
        self._build_ui()
        self._apply_window_mode(initial=True)
        self.apply_theme(getattr(ctx, "theme", None))

    def _get_area_widget(self) -> QWidget | None:
        """Referenzfläche für die Geometrie (centralWidget / Splitter) — wird NICHT als Parent genutzt!"""
        win = getattr(self.ctx, "window", None)
        if win is None:
            return None
        central = win.centralWidget() if hasattr(win, "centralWidget") else None
        return central if central is not None else win

    def _install_host_watchers(self) -> None:
        self._remove_host_watchers()
        win = getattr(self.ctx, "window", None)
        if win is None:
            return
        self._watcher = _HostResizeWatcher(self._schedule_pinned_reposition, self)
        win.installEventFilter(self._watcher)
        self._watched_host = win
        splitter = getattr(win, "splitter", None)
        if splitter is not None and hasattr(splitter, "splitterMoved"):
            try:
                splitter.splitterMoved.connect(self._on_splitter_moved)
                self._watched_splitter = splitter
            except Exception:
                self._watched_splitter = None

    def _remove_host_watchers(self) -> None:
        if self._watched_host is not None and self._watcher is not None:
            try:
                self._watched_host.removeEventFilter(self._watcher)
            except RuntimeError:
                pass
        if self._watched_splitter is not None:
            try:
                self._watched_splitter.splitterMoved.disconnect(self._on_splitter_moved)
            except Exception:
                pass
        self._watched_host = None
        self._watched_splitter = None
        self._watcher = None

    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        self._schedule_pinned_reposition()

    def _schedule_pinned_reposition(self) -> None:
        if self._pinned and self.isVisible():
            QTimer.singleShot(0, self.reposition_pinned)

    def compute_pinned_geometry(self) -> tuple[int, int, int, int]:
        """Berechnet (x, y, w, h) in MainWindow-Koordinaten links über dem Panel exakt bis zum Blattrand."""
        win = getattr(self.ctx, "window", None)
        if win is None:
            return (8, 8, 320, 520)

        area = self._get_area_widget() or win
        area_origin = area.mapTo(win, QPoint(0, 0)) if area is not win else QPoint(0, 0)
        area_w = max(320, area.width())
        area_h = max(240, area.height())
        margin = 6

        left_x = area_origin.x() + margin
        top_y = area_origin.y() + margin

        target_right: int | None = None
        ed = getattr(self.ctx, "editor", None)
        if ed is not None and hasattr(ed, "paper_horizontal_bounds") and hasattr(ed, "viewport"):
            try:
                vp = ed.viewport()
                if vp is not None and vp.isVisible():
                    vp_origin = vp.mapTo(win, QPoint(0, 0))
                    paper_left, _paper_w = ed.paper_horizontal_bounds()
                    target_right = vp_origin.x() + int(paper_left) - 10
            except Exception:
                target_right = None

        if target_right is None:
            left_tabs = getattr(win, "left_tabs", None)
            if left_tabs is not None and left_tabs.isVisible() and left_tabs.width() > 80:
                target_right = area_origin.x() + left_tabs.width() + 24
            else:
                target_right = area_origin.x() + int(area_w * 0.30)

        min_w = min(260, max(200, area_w // 2))
        max_w = min(460, max(min_w, int(area_w * 0.45)))
        drawer_w = max(min_w, min(max_w, target_right - left_x))
        return (left_x, top_y, drawer_w, max(200, area_h - 2 * margin))

    def reposition_pinned(self) -> None:
        """Positioniert die angepinnte Schublade exakt links bis zum Blattrand."""
        if not self._pinned:
            return
        x, y, w, h = self.compute_pinned_geometry()
        self.setGeometry(x, y, w, h)
        self.raise_()

    def _apply_window_mode(self, *, initial: bool = False) -> None:
        was_visible = self.isVisible()
        win = getattr(self.ctx, "window", None)

        if self._pinned and win is not None:
            # Wichtig: direkt an win (QMainWindow) hängen, NICHT an QSplitter,
            # damit QSplitter das Overlay niemals als zusätzliche Splitter-Spalte einsortiert!
            self.setParent(win, Qt.WindowType.Widget)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self._install_host_watchers()
            if not initial and was_visible:
                self.reposition_pinned()
                self.show()
                self.raise_()
        else:
            self._remove_host_watchers()
            self.setParent(win, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            if not initial and was_visible:
                self._center_popup_over_window()
                self.show()
                self.raise_()
                self.activateWindow()

        if hasattr(self, "lbl_hint"):
            self._update_mode_chrome()

    def _update_mode_chrome(self) -> None:
        if self._pinned:
            self.lbl_heading.setText("⌨️ Shortcuts")
            self.lbl_count.setVisible(False)
            self.chk_all_cmds.setText("Alle")
            self.lbl_hint.setText("Am Blattrand angepinnt · Klick führt aus · 📌 Lösen")
            self.search_edit.setPlaceholderText("Filtern (Enter = ausführen)…")
        else:
            self.lbl_heading.setText("⌨️ Shortcut-Spickzettel")
            self.lbl_count.setVisible(True)
            self.chk_all_cmds.setText("Auch ohne Kürzel")
            self.lbl_hint.setText(
                "Klick auf einen Eintrag führt den Befehl direkt aus · Umschalt+F1 oder Esc zum Schließen"
            )
            self.search_edit.setPlaceholderText(
                "Filtern nach Befehl, Kürzel (z. B. Strg+E, F8) oder Plugin… (Enter = ausführen)"
            )

    def _center_popup_over_window(self) -> None:
        win = getattr(self.ctx, "window", None)
        if win is not None:
            w = min(860, max(640, int(win.width() * 0.72)))
            h = min(600, max(440, int(win.height() * 0.72)))
            self.resize(w, h)
            center = win.frameGeometry().center()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame(self)
        self.card.setObjectName("shortcutOverlayCard")
        root = QVBoxLayout(self.card)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        # --- Kopfzeile: Titel, Pin-Button, Schließen ---
        header = QHBoxLayout()
        header.setSpacing(8)
        self.lbl_heading = QLabel("⌨️ Shortcut-Spickzettel", self.card)
        self.lbl_heading.setObjectName("shortcutOverlayHeading")
        header.addWidget(self.lbl_heading)

        self.lbl_count = QLabel("", self.card)
        self.lbl_count.setObjectName("shortcutOverlayMeta")
        header.addWidget(self.lbl_count)
        header.addStretch()

        self.btn_pin = QPushButton("📌 Anpinnen", self.card)
        self.btn_pin.setObjectName("shortcutPinBtn")
        self.btn_pin.setCheckable(True)
        self.btn_pin.setChecked(self._pinned)
        self.btn_pin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pin.setToolTip("Angepinnt bleibt das Fenster beim Tippen im Editor offen")
        self.btn_pin.toggled.connect(self._on_pin_toggled)
        header.addWidget(self.btn_pin)

        btn_close = QPushButton("✕", self.card)
        btn_close.setObjectName("shortcutCloseBtn")
        btn_close.setMaximumWidth(30)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setToolTip("Schließen (Esc)")
        btn_close.clicked.connect(self.hide)
        header.addWidget(btn_close)
        root.addLayout(header)

        # --- Suchleiste + Schalter ---
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.search_edit = QLineEdit(self.card)
        self.search_edit.setObjectName("shortcutSearchEdit")
        self.search_edit.setPlaceholderText("Filtern nach Befehl, Kürzel (z. B. Strg+E, F8) oder Plugin… (Enter = ausführen)")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._rebuild_grid)
        self.search_edit.returnPressed.connect(self._trigger_first_visible)
        filter_row.addWidget(self.search_edit, 1)

        self.chk_all_cmds = QCheckBox("Auch ohne Kürzel", self.card)
        self.chk_all_cmds.setChecked(bool(self._cfg.get("include_without_shortcut", False)))
        self.chk_all_cmds.toggled.connect(self._on_include_all_toggled)
        filter_row.addWidget(self.chk_all_cmds)
        root.addLayout(filter_row)

        # --- Scrollbereich mit 2-Spalten-Kategorien ---
        self.scroll = QScrollArea(self.card)
        self.scroll.setObjectName("shortcutScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.content_widget = QWidget()
        self.content_widget.setObjectName("shortcutContent")
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(2, 2, 6, 4)
        self.content_layout.setSpacing(12)
        self.scroll.setWidget(self.content_widget)
        root.addWidget(self.scroll, 1)

        # --- Fußhinweis ---
        self.lbl_hint = QLabel(
            "Klick auf einen Eintrag führt den Befehl direkt aus · Umschalt+F1 oder Esc zum Schließen",
            self.card,
        )
        self.lbl_hint.setObjectName("shortcutOverlayMeta")
        root.addWidget(self.lbl_hint)

        outer.addWidget(self.card)
        self._update_pin_button_label()
        self._update_mode_chrome()

    def _update_pin_button_label(self) -> None:
        self.btn_pin.setText("📌 Lösen" if self._pinned else "📌 Anpinnen")

    def apply_theme(self, theme: Any) -> None:
        paper_bg = str(getattr(theme, "paper_bg", "#FBF9F4") or "#FBF9F4")
        text_fg = str(getattr(theme, "text_fg", "#2B2A27") or "#2B2A27")
        dim_fg = str(getattr(theme, "marker_fg", "#6E6A62") or "#6E6A62")
        border = str(getattr(theme, "toolbar_border", "#CFC7B4") or "#CFC7B4")
        toolbar_bg = str(getattr(theme, "toolbar_bg", "#EFECE2") or "#EFECE2")
        hover_bg = str(getattr(theme, "button_hover", "#E2DCCB") or "#E2DCCB")
        checked_bg = str(getattr(theme, "button_checked", "#D6CEB8") or "#D6CEB8")
        accent = str(getattr(theme, "ribbon_accent", "#B23B3B") or "#B23B3B")
        code_bg = str(getattr(theme, "code_bg", "#EAE5D8") or "#EAE5D8")

        base_col = QColor(paper_bg)
        is_dark = base_col.lightness() < 128
        keycap_border = "#5A5A62" if is_dark else border

        # Im angepinnten Modus dezent halbtransparent über dem linken Panel / Schreibtischrand
        card_bg = (
            f"rgba({base_col.red()}, {base_col.green()}, {base_col.blue()}, 224)"
            if self._pinned
            else paper_bg
        )
        tb_col = QColor(toolbar_bg)
        input_bg = (
            f"rgba({tb_col.red()}, {tb_col.green()}, {tb_col.blue()}, 235)"
            if self._pinned
            else toolbar_bg
        )

        self.setStyleSheet(
            f"""
            #shortcutOverlayCard {{
                background: {card_bg};
                border: 1.5px solid {border};
                border-radius: 10px;
            }}
            #shortcutContent, #shortcutScroll {{
                background: transparent;
            }}
            #shortcutOverlayHeading {{
                color: {text_fg};
                font-size: 14px;
                font-weight: bold;
            }}
            #shortcutOverlayMeta {{
                color: {dim_fg};
                font-size: 11px;
            }}
            #shortcutSearchEdit {{
                background: {input_bg};
                color: {text_fg};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 5px 9px;
                font-size: 12px;
            }}
            #shortcutSearchEdit:focus {{
                border: 1.5px solid {accent};
            }}
            #shortcutPinBtn, #shortcutCloseBtn {{
                background: {input_bg};
                color: {text_fg};
                border: 1px solid {border};
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 11.5px;
            }}
            #shortcutPinBtn:hover, #shortcutCloseBtn:hover {{
                background: {hover_bg};
            }}
            #shortcutPinBtn:checked {{
                background: {checked_bg};
                border-color: {accent};
                font-weight: bold;
            }}
            #shortcutCatHeader {{
                color: {accent};
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 0.4px;
                padding-bottom: 2px;
                border-bottom: 1px solid {border};
            }}
            #shortcutRowBtn {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 6px;
                text-align: left;
            }}
            #shortcutRowBtn:hover {{
                background: {hover_bg};
                border-color: {border};
            }}
            #shortcutTitleLbl {{
                color: {text_fg};
                font-size: 12px;
            }}
            #shortcutPlusLbl {{
                color: {dim_fg};
                font-size: 10.5px;
            }}
            #shortcutKeycap {{
                background: {code_bg};
                color: {text_fg};
                border: 1px solid {keycap_border};
                border-bottom: 2px solid {keycap_border};
                border-radius: 4px;
                padding: 1px 5px;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 10.5px;
                font-weight: bold;
            }}
            QCheckBox {{
                color: {text_fg};
                font-size: 11px;
            }}
            """
        )

    def refresh_entries(self) -> None:
        """Lädt alle aktuellen Kern- & Plugin-Befehle neu und aktualisiert die Ansicht."""
        self._all_entries = collect_shortcut_entries(
            self.ctx,
            include_without_shortcut=self.chk_all_cmds.isChecked(),
        )
        self._rebuild_grid()

    def _clear_content_layout(self) -> None:
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _rebuild_grid(self) -> None:
        self._clear_content_layout()
        query = self.search_edit.text().strip()
        self._visible_entries = filter_shortcut_entries(self._all_entries, query)

        total = len(self._all_entries)
        shown = len(self._visible_entries)
        self.lbl_count.setText(f"({shown} von {total})" if query else f"({total} Einträge)")

        if not self._visible_entries:
            empty = QLabel("Keine passenden Tastenkürzel gefunden.", self.content_widget)
            empty.setObjectName("shortcutOverlayMeta")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.content_layout.addWidget(empty)
            self.content_layout.addStretch()
            return

        grouped: dict[str, list[ShortcutEntry]] = {}
        for entry in self._visible_entries:
            grouped.setdefault(entry.category, []).append(entry)

        ordered_cats = [c for c in CATEGORY_ORDER if c in grouped] + [
            c for c in grouped if c not in CATEGORY_ORDER
        ]

        # Angepinnt (schmale linke Schublade): 1 Spalte; zentriertes Overlay: 2 Spalten
        cols = 1 if self._pinned else 2

        for cat in ordered_cats:
            section = QWidget(self.content_widget)
            sec_lay = QVBoxLayout(section)
            sec_lay.setContentsMargins(0, 0, 0, 0)
            sec_lay.setSpacing(4)

            hdr = QLabel(cat.upper(), section)
            hdr.setObjectName("shortcutCatHeader")
            sec_lay.addWidget(hdr)

            grid = QGridLayout()
            grid.setContentsMargins(0, 2, 0, 0)
            grid.setHorizontalSpacing(14 if cols == 2 else 4)
            grid.setVerticalSpacing(2)
            for c_i in range(cols):
                grid.setColumnStretch(c_i, 1)

            for idx, entry in enumerate(grouped[cat]):
                btn = _ShortcutRowButton(entry, self._execute_entry, section)
                grid.addWidget(btn, idx // cols, idx % cols)

            sec_lay.addLayout(grid)
            self.content_layout.addWidget(section)

        self.content_layout.addStretch()

    def _execute_entry(self, entry: ShortcutEntry) -> None:
        if entry.callback is None:
            return
        if not self._pinned:
            self.hide()
        cb = entry.callback
        QTimer.singleShot(0, cb)

    def _trigger_first_visible(self) -> None:
        for entry in self._visible_entries:
            if entry.callback is not None:
                self._execute_entry(entry)
                return

    def _on_pin_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._pinned = bool(checked)
        self._update_pin_button_label()
        self._cfg["pinned"] = self._pinned
        self.ctx.save_config(self._cfg)
        self._apply_window_mode(initial=False)
        self.apply_theme(getattr(self.ctx, "theme", None))
        self._rebuild_grid()

    def _on_include_all_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._cfg["include_without_shortcut"] = bool(checked)
        self.ctx.save_config(self._cfg)
        self.refresh_entries()

    def popup_centered(self) -> None:
        """Aktualisiert alle Kürzel, positioniert Overlay/Schublade passend und fokussiert die Suche."""
        self.apply_theme(getattr(self.ctx, "theme", None))
        self.refresh_entries()

        if self._pinned:
            self.reposition_pinned()
            self.show()
            self.raise_()
        else:
            self._center_popup_over_window()
            self.show()
            self.raise_()
            self.activateWindow()
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def cleanup(self) -> None:
        """Entfernt Event-Filter und schließt das Widget sauber."""
        self._remove_host_watchers()
        self.hide()
        self.close()
        self.deleteLater()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        if event.key() == Qt.Key.Key_F1 and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.hide()
            return
        super().keyPressEvent(event)


# -----------------------------------------------------------------------------
# Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def register(ctx: Any) -> None:
    """Registriert das Shortcut-Spickzettel-Overlay samt Statusleisten-Button und on_unload-Hygiene."""
    state: dict[str, Any] = {"overlay": None, "status_btn": None}

    def _ensure_overlay() -> ShortcutOverlayDialog:
        dlg = state["overlay"]
        if dlg is None:
            dlg = ShortcutOverlayDialog(ctx, parent=ctx.window)
            state["overlay"] = dlg
        return dlg

    def toggle_overlay() -> None:
        dlg = _ensure_overlay()
        if dlg.isVisible():
            dlg.hide()
        else:
            dlg.popup_centered()

    ctx.add_command(
        title="Shortcut-Spickzettel (Overlay)",
        callback=toggle_overlay,
        shortcut="Shift+F1",
        keywords="shortcut tastenkuerzel spickzettel overlay hilfe cheatsheet tasten",
        category="Optik & UI",
    )

    # Dezenter Schnellzugriff in der Statusleiste
    status_btn = QPushButton("⌨ ?")
    status_btn.setFlat(True)
    status_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    status_btn.setToolTip("Shortcut-Spickzettel ein-/ausblenden (Umschalt+F1)")
    status_btn.setMaximumWidth(42)
    status_btn.clicked.connect(toggle_overlay)
    ctx.add_status_widget(status_btn)
    state["status_btn"] = status_btn

    def _on_theme_changed(theme: Any) -> None:
        dlg = state["overlay"]
        if dlg is not None:
            dlg.apply_theme(theme)

    ctx.on("on_theme_changed", _on_theme_changed)

    def _cleanup() -> None:
        dlg = state.get("overlay")
        if dlg is not None:
            dlg.cleanup()
            state["overlay"] = None
        btn = state.get("status_btn")
        if btn is not None:
            btn.setParent(None)
            btn.deleteLater()
            state["status_btn"] = None

    ctx.on_unload(_cleanup)
