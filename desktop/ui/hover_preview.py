"""
Hover-Vorschau, Element-Erkennung & asynchroner Typst-SVG-Cache (`ui/hover_preview.py`).

Ermöglicht interaktives Papier im `TypewriterEditor` auf Basis von `DocumentAnalyzer`-Spans
und erfüllt damit gemeinsam Spec 005 (Etappe 3.2) und Spec 004 (AP 1):
- Erkennt Djot-Elemente an Cursor-/Mausposition (`raw_block`, `table`, `image`, `image_row`,
  `footnote`, `citation`).
- Rendert Typst-Snippets asynchron über `typst compile --format svg` (SHA-256-Cache,
  `CREATE_NO_WINDOW`, `QSvgRenderer`).
- Zeigt Bild-Thumbnails, Fußnotentexte, BibTeX-Kurzinfos und beliebige Plugin-Hover-Provider
  in einem fokusschonenden, Theme-konformen Popup an.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QByteArray, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap, QTextCursor
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

try:
    from core.djot_engine import span_classes, span_has_class
except ImportError:
    def span_classes(span: Any) -> list[str]:
        raw = str((getattr(span, "attrs", None) or {}).get("class", "") or "")
        return [c for c in raw.split() if c]

    def span_has_class(span: Any, cls_name: str) -> bool:
        target = (cls_name or "").strip().lower()
        return any(c.lower() == target for c in span_classes(span))
from core.themes import BUILTIN_THEMES, Theme

try:
    from PySide6.QtSvg import QSvgRenderer
except ImportError:
    QSvgRenderer = None  # type: ignore[assignment]

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_RE_CITE_INLINE = re.compile(r"\[([^\[\]\n]*@[A-Za-z0-9_:-]+[^\[\]\n]*)\]")
_RE_CITE_KEY = re.compile(r"@([A-Za-z0-9_:-]+)")
_RE_IMG_MD = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)")


def _slice_doc(doc, start: int, end: int) -> str:
    doc_max = max(0, doc.characterCount() - 1)
    lo = max(0, min(start, doc_max))
    hi = max(lo, min(end, doc_max))
    cur = QTextCursor(doc)
    cur.setPosition(lo)
    cur.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
    return cur.selectedText().replace("\u2029", "\n")


def find_footnote_definition_text(full_text: str, label: str) -> str | None:
    """Sucht den Definitionstext für eine Fußnote `[^label]: ...` im aktuellen Dokument."""
    if not label or not full_text:
        return None
    pattern = re.compile(
        rf"^\[\^{re.escape(label)}\]:\s*(.+?)(?=\n\S|\n\n|\Z)",
        flags=re.MULTILINE | re.DOTALL,
    )
    m = pattern.search(full_text)
    if not m:
        return None
    lines = [ln.strip() for ln in m.group(1).splitlines() if ln.strip()]
    return " ".join(lines) if lines else None


def find_footnote_definition_pos(full_text: str, label: str) -> int | None:
    """Liefert den Zeichen-Offset der Fußnoten-Definition `[^label]:` (für Strg+Klick-Sprung)."""
    if not label or not full_text:
        return None
    m = re.search(rf"^\[\^{re.escape(label)}\]:", full_text, flags=re.MULTILINE)
    return m.start() if m else None


def detect_element_at(editor, pos: int, *, capsule=None) -> tuple[str, dict[str, Any]] | None:
    """Erkennt das interaktive Djot-Element an einer Dokument-Position (UTF-16) oder Kapsel.

    Gibt `(element_type, info_dict)` zurück oder `None`.
    """
    doc = editor.document()
    analyzer = getattr(editor, "analyzer", None)

    # 1. Direkt über eine Kapsel (z. B. Klick/Hover auf eingeklappten Block)
    if capsule is not None:
        sp = capsule.span
        raw = _slice_doc(doc, capsule.start_pos, capsule.end_pos)
        content = (
            _slice_doc(doc, sp.content_start, sp.content_end)
            if sp is not None
            else raw
        )
        attrs = dict(getattr(sp, "attrs", None) or {}) if sp is not None else {}
        if capsule.kind == "typst_table":
            etype = "table"
        elif capsule.kind == "typst_block":
            etype = "raw_block"
        elif capsule.kind == "image_row":
            etype = "image_row"
        elif capsule.kind.startswith("div:"):
            etype = capsule.kind
        else:
            etype = "image"
        return etype, {
            "type": etype,
            "capsule_kind": capsule.kind,
            "start": capsule.start_pos,
            "end": capsule.end_pos,
            "text": raw,
            "content": content,
            "attrs": attrs,
            "span": sp,
            "capsule": capsule,
            "key": attrs.get("url", ""),
        }

    # 2. AST-Spans aus DocumentAnalyzer (innen -> außen)
    deferred_div_hit: tuple[str, dict[str, Any]] | None = None
    if analyzer is not None and getattr(analyzer, "is_native", False):
        active = analyzer.spans_at(pos)
        for sp in reversed(active):
            kind = sp.kind
            attrs = dict(sp.attrs or {})

            if kind == "footnote_ref":
                raw = _slice_doc(doc, sp.start, sp.end)
                return "footnote", {
                    "type": "footnote",
                    "start": sp.start,
                    "end": sp.end,
                    "text": raw,
                    "content": attrs.get("label", ""),
                    "attrs": attrs,
                    "span": sp,
                    "capsule": None,
                    "key": attrs.get("label", ""),
                }

            if kind == "image":
                raw = _slice_doc(doc, sp.start, sp.end)
                return "image", {
                    "type": "image",
                    "start": sp.start,
                    "end": sp.end,
                    "text": raw,
                    "content": _slice_doc(doc, sp.content_start, sp.content_end),
                    "attrs": attrs,
                    "span": sp,
                    "capsule": None,
                    "key": attrs.get("url", ""),
                }

            if kind == "raw_block" and str(attrs.get("format", "")).strip().lower() == "typst":
                raw = _slice_doc(doc, sp.start, sp.end)
                content = _slice_doc(doc, sp.content_start, sp.content_end)
                is_table = "#table(" in content or "#with-table-style(" in content
                etype = "table" if is_table else "raw_block"
                return etype, {
                    "type": etype,
                    "start": sp.start,
                    "end": sp.end,
                    "text": raw,
                    "content": content,
                    "attrs": attrs,
                    "span": sp,
                    "capsule": None,
                    "key": "",
                }

            if kind == "table":
                raw = _slice_doc(doc, sp.start, sp.end)
                return "table", {
                    "type": "table",
                    "start": sp.start,
                    "end": sp.end,
                    "text": raw,
                    "content": raw,
                    "attrs": attrs,
                    "span": sp,
                    "capsule": None,
                    "key": "",
                }

            if kind == "div" and span_has_class(sp, "bildreihe"):
                raw = _slice_doc(doc, sp.start, sp.end)
                return "image_row", {
                    "type": "image_row",
                    "start": sp.start,
                    "end": sp.end,
                    "text": raw,
                    "content": _slice_doc(doc, sp.content_start, sp.content_end),
                    "attrs": attrs,
                    "span": sp,
                    "capsule": None,
                    "key": "",
                }

            if kind == "div" and deferred_div_hit is None:
                classes = span_classes(sp)
                if classes:
                    div_etype = f"div:{classes[0].lower()}"
                    raw = _slice_doc(doc, sp.start, sp.end)
                    deferred_div_hit = (
                        div_etype,
                        {
                            "type": div_etype,
                            "start": sp.start,
                            "end": sp.end,
                            "text": raw,
                            "content": _slice_doc(doc, sp.content_start, sp.content_end),
                            "attrs": attrs,
                            "span": sp,
                            "capsule": None,
                            "key": classes[0].lower(),
                        },
                    )

            # Codeblöcke nicht nach [@key]-Zitaten durchsuchen
            if kind in ("code_block", "verbatim", "frontmatter"):
                return None

    # 3. BibTeX-Zitate ([@key] / [@key, S. 12]) in der aktuellen Zeile (vor generischem Div-Treffer)
    blk = doc.findBlock(pos)
    if blk.isValid():
        line = blk.text()
        col = pos - blk.position()
        for m in _RE_CITE_INLINE.finditer(line):
            if m.start() <= col <= m.end():
                km = _RE_CITE_KEY.search(m.group(1))
                if km:
                    cite_key = km.group(1)
                    return "citation", {
                        "type": "citation",
                        "start": blk.position() + m.start(),
                        "end": blk.position() + m.end(),
                        "text": m.group(0),
                        "content": m.group(1),
                        "attrs": {"key": cite_key},
                        "span": None,
                        "capsule": None,
                        "key": cite_key,
                    }

    if deferred_div_hit is not None:
        return deferred_div_hit

    return None


def resolve_image_file(url: str, base_dirs: list[Path] | None = None) -> Path | None:
    """Löst einen relativen oder absoluten Bildpfad sicher lokal auf."""
    raw = (url or "").strip().strip("<>")
    if not raw or raw.lower().startswith(("http://", "https://", "data:")):
        return None
    p = Path(raw)
    if p.is_absolute() and p.is_file():
        return p
    for base in base_dirs or []:
        if not base:
            continue
        cand = (base / raw).resolve()
        if cand.is_file():
            return cand
        cand2 = (base / "bilder" / p.name).resolve()
        if cand2.is_file():
            return cand2
    return None


class TypstSvgPreviewCache(QObject):
    """Asynchroner, SHA-256-gecachter SVG-Renderer für Typst-Snippets (`typst compile --format svg`)."""

    svgReady = Signal(str, bytes)
    svgFailed = Signal(str, str)

    def __init__(
        self,
        *,
        typst_exe_resolver: Callable[[], str | None] | None = None,
        templates_dir: Path | None = None,
        max_entries: int = 64,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._typst_exe_resolver = typst_exe_resolver
        self._templates_dir = templates_dir
        self._max_entries = max(8, int(max_entries))
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._in_flight: set[str] = set()
        self._lock = threading.Lock()

    @staticmethod
    def hash_snippet(snippet: str) -> str:
        return hashlib.sha256((snippet or "").encode("utf-8")).hexdigest()[:16]

    def get_cached(self, snippet: str) -> bytes | None:
        key = self.hash_snippet(snippet)
        with self._lock:
            data = self._cache.get(key)
            if data is not None:
                self._cache.move_to_end(key)
            return data

    def _resolve_typst(self) -> str | None:
        if callable(self._typst_exe_resolver):
            try:
                exe = self._typst_exe_resolver()
                if exe:
                    return str(exe)
            except Exception:
                pass
        return shutil.which("typst")

    def _build_preview_source(self, snippet: str, has_table_style: bool) -> str:
        header_lines = [
            '#set page(width: 15cm, height: auto, margin: 8pt, fill: white)',
            '#set text(size: 9.5pt, lang: "de")',
        ]
        if has_table_style:
            header_lines.append('#import "table_style.typ": *')
        return "\n".join(header_lines) + "\n\n" + snippet.strip() + "\n"

    def compile_sync(self, snippet: str, *, root_dir: Path | None = None) -> bytes:
        """Kompiliert ein Typst-Snippet synchron zu SVG-Bytes (nutzbar für Tests & Worker)."""
        typst = self._resolve_typst()
        if not typst:
            raise RuntimeError("Typst ist nicht installiert.")

        with tempfile.TemporaryDirectory(prefix="sm_svg_preview_") as tmp_str:
            tmp_dir = Path(tmp_str)
            has_table_style = False
            if self._templates_dir and (self._templates_dir / "table_style.typ").is_file():
                shutil.copy2(self._templates_dir / "table_style.typ", tmp_dir / "table_style.typ")
                has_table_style = True

            src = self._build_preview_source(snippet, has_table_style)
            src_file = tmp_dir / "preview.typ"
            src_file.write_text(src, encoding="utf-8")

            cmd = [typst, "compile", "--format", "svg", "--root", str(tmp_dir), str(src_file), "-"]
            proc = subprocess.run(
                cmd,
                cwd=str(root_dir or tmp_dir),
                capture_output=True,
                timeout=12,
                creationflags=_SUBPROCESS_FLAGS,
            )
            if proc.returncode != 0 or not proc.stdout:
                err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
                raise RuntimeError(err or f"Typst SVG-Fehler (Exit {proc.returncode})")
            return proc.stdout

    def request_svg(self, snippet: str, *, root_dir: Path | None = None) -> tuple[str, bytes | None]:
        """Liefert `(hash_key, cached_svg_or_None)` und startet bei Cache-Miss einen Hintergrund-Build."""
        key = self.hash_snippet(snippet)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return key, self._cache[key]
            if key in self._in_flight:
                return key, None
            self._in_flight.add(key)

        def _worker() -> None:
            try:
                svg_bytes = self.compile_sync(snippet, root_dir=root_dir)
            except Exception as exc:
                with self._lock:
                    self._in_flight.discard(key)
                self.svgFailed.emit(key, str(exc))
                return

            with self._lock:
                self._in_flight.discard(key)
                self._cache[key] = svg_bytes
                self._cache.move_to_end(key)
                while len(self._cache) > self._max_entries:
                    self._cache.popitem(last=False)
            self.svgReady.emit(key, svg_bytes)

        t = threading.Thread(target=_worker, daemon=True, name=f"sm-svg-{key[:6]}")
        t.start()
        return key, None


class HoverPreviewPopup(QFrame):
    """Fokusschonendes, Theme-konformes Hover-Popup für SVGs, Thumbnails & HTML-Tooltips."""

    MAX_IMG_W = 360
    MAX_IMG_H = 260

    def __init__(self, parent=None, theme: Theme | None = None):
        super().__init__(
            parent,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setObjectName("hoverPreviewPopup")
        self._pending_svg_key: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        self._title_lbl = QLabel()
        self._title_lbl.setObjectName("hoverTitle")
        self._title_lbl.setWordWrap(True)
        self._title_lbl.hide()
        layout.addWidget(self._title_lbl)

        self._img_lbl = QLabel()
        self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_lbl.hide()
        layout.addWidget(self._img_lbl)

        self._body_lbl = QLabel()
        self._body_lbl.setObjectName("hoverBody")
        self._body_lbl.setWordWrap(True)
        self._body_lbl.setMaximumWidth(380)
        self._body_lbl.setTextFormat(Qt.TextFormat.RichText)
        self._body_lbl.hide()
        layout.addWidget(self._body_lbl)

        self._hint_lbl = QLabel()
        self._hint_lbl.setObjectName("hoverHint")
        self._hint_lbl.hide()
        layout.addWidget(self._hint_lbl)

        self.apply_theme(theme or BUILTIN_THEMES["papier"])

    @property
    def pending_svg_key(self) -> str | None:
        return self._pending_svg_key

    def apply_theme(self, theme: Theme) -> None:
        self.setStyleSheet(f"""
            QFrame#hoverPreviewPopup {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 6px;
            }}
            QLabel#hoverTitle {{
                color: {theme.heading_fg};
                font-weight: bold;
                font-size: 11.5px;
            }}
            QLabel#hoverBody {{
                color: {theme.text_fg};
                font-size: 11.5px;
            }}
            QLabel#hoverHint {{
                color: {theme.comment_fg};
                font-size: 10px;
            }}
        """)

    def _reset(self) -> None:
        self._pending_svg_key = None
        self._title_lbl.hide()
        self._img_lbl.clear()
        self._img_lbl.hide()
        self._body_lbl.hide()
        self._hint_lbl.hide()

    def _position_and_show(self, global_pos: QPoint) -> None:
        self.adjustSize()
        x = global_pos.x() + 14
        y = global_pos.y() + 18
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            if x + self.width() > avail.right() - 8:
                x = max(avail.left() + 8, global_pos.x() - self.width() - 14)
            if y + self.height() > avail.bottom() - 8:
                y = max(avail.top() + 8, global_pos.y() - self.height() - 14)
        self.move(x, y)
        self.show()

    def show_html(self, html_text: str, global_pos: QPoint, *, title: str = "", hint: str = "") -> None:
        self._reset()
        if title:
            self._title_lbl.setText(title)
            self._title_lbl.show()
        self._body_lbl.setText(html_text)
        self._body_lbl.show()
        if hint:
            self._hint_lbl.setText(hint)
            self._hint_lbl.show()
        self._position_and_show(global_pos)

    def show_image_file(self, img_path: Path, global_pos: QPoint, *, title: str = "", hint: str = "") -> bool:
        pix = QPixmap(str(img_path))
        if pix.isNull():
            return False
        scaled = pix.scaled(
            self.MAX_IMG_W,
            self.MAX_IMG_H,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._reset()
        if title:
            self._title_lbl.setText(title)
            self._title_lbl.show()
        self._img_lbl.setPixmap(scaled)
        self._img_lbl.show()
        if hint:
            self._hint_lbl.setText(hint)
            self._hint_lbl.show()
        self._position_and_show(global_pos)
        return True

    def show_svg_loading(self, svg_key: str, global_pos: QPoint, *, title: str = "", hint: str = "") -> None:
        self._reset()
        self._pending_svg_key = svg_key
        if title:
            self._title_lbl.setText(title)
            self._title_lbl.show()
        self._body_lbl.setText("<i>Vorschau wird gerendert…</i>")
        self._body_lbl.show()
        if hint:
            self._hint_lbl.setText(hint)
            self._hint_lbl.show()
        self._position_and_show(global_pos)

    def render_svg_bytes(self, svg_bytes: bytes) -> QPixmap | None:
        if QSvgRenderer is None or not svg_bytes:
            return None
        renderer = QSvgRenderer(QByteArray(svg_bytes))
        if not renderer.isValid():
            return None
        def_sz = renderer.defaultSize()
        w = max(80, def_sz.width())
        h = max(40, def_sz.height())
        scale = min(self.MAX_IMG_W / float(w), self.MAX_IMG_H / float(h), 1.5)
        tw = max(40, int(round(w * scale)))
        th = max(24, int(round(h * scale)))
        pix = QPixmap(tw, th)
        pix.fill(QColor(255, 255, 255))
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        renderer.render(painter)
        painter.end()
        return pix

    def show_svg(self, svg_bytes: bytes, global_pos: QPoint, *, title: str = "", hint: str = "") -> bool:
        pix = self.render_svg_bytes(svg_bytes)
        if pix is None:
            return False
        self._reset()
        if title:
            self._title_lbl.setText(title)
            self._title_lbl.show()
        self._img_lbl.setPixmap(pix)
        self._img_lbl.show()
        if hint:
            self._hint_lbl.setText(hint)
            self._hint_lbl.show()
        self._position_and_show(global_pos)
        return True

    def update_pending_svg(self, svg_key: str, svg_bytes: bytes) -> bool:
        if not self.isVisible() or self._pending_svg_key != svg_key:
            return False
        pix = self.render_svg_bytes(svg_bytes)
        if pix is None:
            return False
        self._pending_svg_key = None
        self._body_lbl.hide()
        self._img_lbl.setPixmap(pix)
        self._img_lbl.show()
        self.adjustSize()
        return True

    def update_pending_error(self, svg_key: str, error_msg: str) -> None:
        if not self.isVisible() or self._pending_svg_key != svg_key:
            return
        self._pending_svg_key = None
        short = html.escape((error_msg or "Typst-Vorschau nicht verfügbar")[:160])
        self._body_lbl.setText(f"<i>{short}</i>")
        self._body_lbl.show()
        self.adjustSize()
