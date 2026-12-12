"""Theme-adaptiver `QSyntaxHighlighter` für Cooklang (`.cook`) gemäß CONSTITUTION.md §3."""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from core.themes import BUILTIN_THEMES, Theme

# Block-States für mehrzeiliges YAML-Frontmatter und [- ... -] Blockkommentare
_STATE_NORMAL = 0
_STATE_FRONTMATTER = 1
_STATE_BLOCK_COMMENT = 2

_RE_FM_FENCE = re.compile(r"^\s*---\s*$")
_RE_FM_KEY = re.compile(r"^([A-Za-z0-9_ -]+)(:)(\s*)(.*)$")
_RE_SECTION = re.compile(r"^\s*==+\s*.*?\s*==+\s*$")
_RE_NOTE = re.compile(r"^\s*>.*$")
_RE_LINE_COMMENT = re.compile(r"--.*$")
_RE_INLINE_COMMENT = re.compile(r"\[-\s*.*?-\]")

# Zutaten: @Mehrwortige Zutat{menge%einheit}(notiz) oder @Einwort
_RE_INGREDIENT = re.compile(
    r"@([^@#~\n{}]+?\{[^{}\n]*\}(?:\([^)\n]*\))?|[^\s@#~\n{}.,;:!?()]+)"
)
# Utensilien: #Große Pfanne{} oder #Pfanne
_RE_COOKWARE = re.compile(
    r"#([^@#~\n{}]+?\{[^{}\n]*\}(?:\([^)\n]*\))?|[^\s@#~\n{}.,;:!?()]+)"
)
# Timer: ~Teigruhe{15%min} oder ~{10%min}
_RE_TIMER = re.compile(r"~([^@#~\n{}]*\{[^{}\n]*\})")
_RE_BRACE_CONTENT = re.compile(r"\{[^{}\n]*\}")

# Warnmuster gegen CONSTITUTION.md §3
_RE_WARN_MD_HEADING = re.compile(r"^\s*#{1,6}\s+\S.*$")
_RE_WARN_DECIMAL_COMMA = re.compile(r"\{[^{}\n]*\d,\d[^{}\n]*\}")


def _fmt(
    fg: str,
    *,
    bold: bool = False,
    italic: bool = False,
    bg: str = "",
    underline_wave: bool = False,
) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(fg))
    if bold:
        fmt.setFontWeight(QFont.Weight.Bold)
    if italic:
        fmt.setFontItalic(True)
    if bg:
        fmt.setBackground(QColor(bg))
    if underline_wave:
        fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
        fmt.setUnderlineColor(QColor(fg))
    return fmt


class CooklangHighlighter(QSyntaxHighlighter):
    """Syntax-Highlighting für YAML-Kopf, Sektionen, Zutaten, Utensilien, Timer & Hinweise."""

    def __init__(self, document: QTextDocument, theme: Theme | None = None) -> None:
        super().__init__(document)
        self._theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._build_formats()

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._build_formats()
        self.rehighlight()

    def _build_formats(self) -> None:
        t = self._theme
        self._fmt_fence = _fmt(t.marker_fg, bold=True)
        self._fmt_fm_key = _fmt(t.heading_fg, bold=True)
        self._fmt_fm_val = _fmt(t.code_fg)
        self._fmt_section = _fmt(t.heading_fg, bold=True)
        self._fmt_ingredient = _fmt(t.container_fg, bold=True)
        self._fmt_qty = _fmt(t.code_fg, bg=t.code_bg)
        self._fmt_cookware = _fmt(t.footnote_fg, bold=True)
        self._fmt_timer = _fmt(t.ribbon_accent, bold=True)
        self._fmt_note = _fmt(t.sup_sub_fg, italic=True)
        self._fmt_comment = _fmt(t.comment_fg, italic=True)
        self._fmt_warn = _fmt(t.spellcheck_fg, underline_wave=True)

    def highlightBlock(self, text: str) -> None:
        block_num = self.currentBlock().blockNumber()
        prev_state = self.previousBlockState()

        # 1. YAML-Frontmatter ganz am Dokumentanfang (Zeile 0 beginnt mit `---`)
        if block_num == 0 and _RE_FM_FENCE.match(text):
            self.setFormat(0, len(text), self._fmt_fence)
            self.setCurrentBlockState(_STATE_FRONTMATTER)
            return

        if prev_state == _STATE_FRONTMATTER:
            if _RE_FM_FENCE.match(text):
                self.setFormat(0, len(text), self._fmt_fence)
                self.setCurrentBlockState(_STATE_NORMAL)
                return
            m = _RE_FM_KEY.match(text)
            if m:
                self.setFormat(m.start(1), m.end(1) - m.start(1), self._fmt_fm_key)
                self.setFormat(m.start(2), 1, self._fmt_fence)
                self.setFormat(m.start(4), m.end(4) - m.start(4), self._fmt_fm_val)
            else:
                self.setFormat(0, len(text), self._fmt_fm_val)
            self.setCurrentBlockState(_STATE_FRONTMATTER)
            return

        # 2. Mehrzeilige Blockkommentare [- ... -]
        if prev_state == _STATE_BLOCK_COMMENT:
            end_idx = text.find("-]")
            if end_idx == -1:
                self.setFormat(0, len(text), self._fmt_comment)
                self.setCurrentBlockState(_STATE_BLOCK_COMMENT)
                return
            self.setFormat(0, end_idx + 2, self._fmt_comment)
            self.setCurrentBlockState(_STATE_NORMAL)
        else:
            self.setCurrentBlockState(_STATE_NORMAL)

        # 3. Sektionsüberschriften (== Abschnitt ==)
        if _RE_SECTION.match(text):
            self.setFormat(0, len(text), self._fmt_section)
            return

        # 4. Warnung bei Markdown-Überschriften (### ...)
        if _RE_WARN_MD_HEADING.match(text):
            self.setFormat(0, len(text), self._fmt_warn)
            return

        # 5. Hinweise (> Tipp: ...)
        if _RE_NOTE.match(text):
            self.setFormat(0, len(text), self._fmt_note)
            return

        # 6. Cooklang-Elemente: Zutaten, Utensilien, Timer
        for m in _RE_INGREDIENT.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._fmt_ingredient)
            for bm in _RE_BRACE_CONTENT.finditer(text, m.start(), m.end()):
                self.setFormat(bm.start(), bm.end() - bm.start(), self._fmt_qty)

        for m in _RE_COOKWARE.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._fmt_cookware)

        for m in _RE_TIMER.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._fmt_timer)

        # 7. Warnung bei Dezimalkomma in Mengen {1,5%EL}
        for m in _RE_WARN_DECIMAL_COMMA.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._fmt_warn)

        # 8. Inline- & Zeilenkommentare (-- ... und [- ... -])
        for m in _RE_INLINE_COMMENT.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._fmt_comment)

        open_idx = text.find("[-")
        if open_idx != -1 and text.find("-]", open_idx + 2) == -1:
            self.setFormat(open_idx, len(text) - open_idx, self._fmt_comment)
            self.setCurrentBlockState(_STATE_BLOCK_COMMENT)
            return

        cm = _RE_LINE_COMMENT.search(text)
        if cm:
            self.setFormat(cm.start(), len(text) - cm.start(), self._fmt_comment)
