"""
Eigenständiger, profilgesteuerter TaxoLang-Zettel-Editor (`ui/taxo_card_editor.py`).

Wiederverwendbares PySide6-Widget ohne Abhängigkeiten zu SchreibmaschinePY-Interna
(keine Importe aus `core`, `ui.*` oder `plugins`) — direkt einsetzbar in
SchreibmaschinePY, Kochmaschine und einem eigenständigen TaxoLang-Editor.
"""

from __future__ import annotations

import copy
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import QStringListModel, Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

_RE_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_RE_FIELD_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]*$")


# ---------------------------------------------------------------------------
# Datenmodelle (profil- & dokumentseitig)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TaxoCardReference:
    """Leichtgewichtige Referenz auf einen vorhandenen Zettel (für `parent:` & `@`-Hilfe)."""

    card_id: str
    title: str
    kind: str = ""

    def display_label(self) -> str:
        if self.title and self.title.casefold() != self.card_id.casefold():
            return f"{self.card_id} — {self.title}"
        return self.card_id


@dataclass
class TaxoProfileSchema:
    """Geparstes TaxoLang-`.profile.toml`-Schema für die Formular-Generierung."""

    name: str = "notizkasten"
    description: str = ""
    hierarchy_field: str = "parent"
    multi_parent_field: str = "parents"
    kind_field: str = "type"
    allowed_kinds: list[str] = field(
        default_factory=lambda: ["Person", "Ort", "Zeit", "Glossar", "Quelle"]
    )
    required_fields: list[str] = field(default_factory=lambda: ["title", "type"])
    optional_fields: list[str] = field(
        default_factory=lambda: [
            "parent",
            "parents",
            "datum",
            "zeitraum",
            "sort_key",
            "ort",
            "spur",
            "quelle",
            "in_glossary",
            "tags",
        ]
    )
    alias_qualifiers: list[str] = field(default_factory=lambda: ["syn", "de", "lat", "hist", "kurz"])
    recommended_traits: list[str] = field(
        default_factory=lambda: ["Rolle", "Epoche", "Status", "Herkunft", "Bezug"]
    )

    @classmethod
    def default_notizkasten(cls) -> TaxoProfileSchema:
        return cls()

    @classmethod
    def from_toml_text(cls, toml_text: str) -> TaxoProfileSchema:
        data = tomllib.loads(toml_text or "")
        prof = data.get("profile") if isinstance(data.get("profile"), dict) else {}
        tax = data.get("taxonomy") if isinstance(data.get("taxonomy"), dict) else {}
        fm = data.get("frontmatter") if isinstance(data.get("frontmatter"), dict) else {}
        sigils = data.get("sigils") if isinstance(data.get("sigils"), dict) else {}
        sig_names = sigils.get("names") if isinstance(sigils.get("names"), dict) else {}
        sig_traits = sigils.get("traits") if isinstance(sigils.get("traits"), dict) else {}

        hierarchy_field = str(tax.get("hierarchy_field") or "parent").strip() or "parent"
        multi_parent_field = str(tax.get("multi_parent_field") or "parents").strip() or "parents"
        kind_field = str(tax.get("kind_field") or "type").strip() or "type"

        allowed_kinds = [str(x).strip() for x in (tax.get("allowed_kinds") or []) if str(x).strip()]
        required_fields = [str(x).strip() for x in (fm.get("required") or []) if str(x).strip()]
        optional_fields = [str(x).strip() for x in (fm.get("optional") or []) if str(x).strip()]

        if not required_fields:
            required_fields = ["title", kind_field]

        # Sicherstellen, dass hierarchy_field im Formular erreichbar ist
        if hierarchy_field not in required_fields and hierarchy_field not in optional_fields:
            optional_fields.insert(0, hierarchy_field)

        qualifiers = [str(x).strip() for x in (sig_names.get("qualifiers") or []) if str(x).strip()]
        traits = [str(x).strip() for x in (sig_traits.get("recommended") or []) if str(x).strip()]

        return cls(
            name=str(prof.get("name") or "taxolang").strip() or "taxolang",
            description=str(prof.get("description") or "").strip(),
            hierarchy_field=hierarchy_field,
            multi_parent_field=multi_parent_field,
            kind_field=kind_field,
            allowed_kinds=allowed_kinds,
            required_fields=required_fields,
            optional_fields=optional_fields,
            alias_qualifiers=qualifiers or ["syn", "de"],
            recommended_traits=traits,
        )

    @classmethod
    def from_toml_file(cls, path: Path) -> TaxoProfileSchema:
        if not path.is_file():
            return cls.default_notizkasten()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            return cls.from_toml_text(text)
        except Exception:
            return cls.default_notizkasten()


@dataclass
class TaxoCardDocument:
    """Verlustfreie Repräsentation eines `.taxo`-Zettels (Frontmatter + Fließtext)."""

    meta: dict[str, Any] = field(default_factory=dict)
    body: str = ""
    yaml_error: str | None = None
    raw_fallback: str = ""

    @classmethod
    def parse(cls, raw_text: str) -> TaxoCardDocument:
        text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
        m = _RE_FRONTMATTER.match(text)
        if not m:
            return cls(meta={}, body=text, yaml_error=None, raw_fallback=text)
        fm_raw = m.group(1)
        body = text[m.end() :]
        try:
            loaded = yaml.safe_load(fm_raw)
            if loaded is None:
                return cls(meta={}, body=body, yaml_error=None, raw_fallback=text)
            if isinstance(loaded, dict):
                return cls(meta=dict(loaded), body=body, yaml_error=None, raw_fallback=text)
            return cls(
                meta={},
                body=body,
                yaml_error="YAML-Frontmatter ist kein Schlüssel-Wert-Objekt.",
                raw_fallback=text,
            )
        except yaml.YAMLError as exc:
            return cls(meta={}, body=body, yaml_error=str(exc), raw_fallback=text)

    def to_text(self) -> str:
        if self.yaml_error is not None:
            return self.raw_fallback
        clean_body = (self.body or "").replace("\r\n", "\n").replace("\r", "\n")
        if self.meta:
            fm = yaml.safe_dump(
                self.meta,
                allow_unicode=True,
                sort_keys=False,
                default_flow_style=False,
            ).strip()
            if clean_body:
                if not clean_body.endswith("\n"):
                    clean_body += "\n"
                return f"---\n{fm}\n---\n{clean_body}"
            return f"---\n{fm}\n---\n"
        if clean_body and not clean_body.endswith("\n"):
            clean_body += "\n"
        return clean_body


def _is_scalar_list(val: Any) -> bool:
    return isinstance(val, list) and all(not isinstance(item, (dict, list)) for item in val)


def _is_complex_value(val: Any) -> bool:
    if isinstance(val, dict):
        return True
    if isinstance(val, list) and not _is_scalar_list(val):
        return True
    return False


def _format_alias_sigil(alias: str, qualifier: str = "syn") -> str:
    clean = " ".join(str(alias or "").split()).strip()
    if not clean:
        return ""
    if any(ch.isspace() for ch in clean) or any(ch in clean for ch in ",.;:()[]/"):
        qual = (qualifier or "syn").strip() or "syn"
        return f"~{clean}{{{qual}}}"
    return f"~{clean}"


# ---------------------------------------------------------------------------
# Sigil-fähiges Textfeld (leichtgewichtige @ / # Autovervollständigung)
# ---------------------------------------------------------------------------


class _SigilPlainTextEdit(QPlainTextEdit):
    """Fließtextfeld mit unaufdringlicher `@`- und `#`-Vervollständigung."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._entity_items: list[str] = []
        self._trait_items: list[str] = []
        self._active_sigil: str = ""

        self._model = QStringListModel(self)
        self._completer = QCompleter(self._model, self)
        self._completer.setWidget(self)
        self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.activated.connect(self._insert_completion)

    def set_completion_sources(self, entities: list[str], traits: list[str]) -> None:
        self._entity_items = list(entities)
        self._trait_items = list(traits)

    def _insert_completion(self, completion: str) -> None:
        cursor = self.textCursor()
        prefix = self._current_sigil_prefix()
        if prefix is None:
            return
        sigil, token = prefix
        for _ in range(len(token)):
            cursor.deletePreviousChar()
        if sigil == "#":
            cursor.insertText(f"{completion}{{}}")
            cursor.movePosition(cursor.MoveOperation.Left)
        else:
            cursor.insertText(completion)
        self.setTextCursor(cursor)

    def _current_sigil_prefix(self) -> tuple[str, str] | None:
        cursor = self.textCursor()
        block_text = cursor.block().text()[: cursor.positionInBlock()]
        m = re.search(r"([@#])([A-Za-z0-9ÄÖÜäöüß_\-]*)$", block_text)
        if not m:
            return None
        return m.group(1), m.group(2)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        popup = self._completer.popup()
        if popup is not None and popup.isVisible():
            if event.key() in (
                Qt.Key.Key_Enter,
                Qt.Key.Key_Return,
                Qt.Key.Key_Escape,
                Qt.Key.Key_Tab,
                Qt.Key.Key_Backtab,
            ):
                event.ignore()
                return

        super().keyPressEvent(event)

        prefix = self._current_sigil_prefix()
        if prefix is None:
            if popup is not None:
                popup.hide()
            return

        sigil, token = prefix
        source = self._entity_items if sigil == "@" else self._trait_items
        if not source:
            if popup is not None:
                popup.hide()
            return

        if sigil != self._active_sigil:
            self._model.setStringList(source)
            self._active_sigil = sigil

        self._completer.setCompletionPrefix(token)
        if self._completer.completionCount() == 0:
            if popup is not None:
                popup.hide()
            return

        rect = self.cursorRect()
        rect.setWidth(
            max(
                180,
                popup.sizeHintForColumn(0) + popup.verticalScrollBar().sizeHint().width() + 16,
            )
            if popup is not None
            else 200
        )
        self._completer.complete(rect)


# ---------------------------------------------------------------------------
# Haupt-Widget: TaxoCardEditor
# ---------------------------------------------------------------------------


class TaxoCardEditor(QWidget):
    """
    Profilgesteuerter Zettel-Editor mit dynamischem Formular, einklappbaren
    Optionalfeldern, `+ Feld`, Sigil-Hilfe und verlustfreiem Rohtext-Umschalter.
    """

    content_changed = Signal()
    save_requested = Signal(str)
    mode_changed = Signal(str)

    def __init__(
        self,
        profile: TaxoProfileSchema | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._schema: TaxoProfileSchema = profile or TaxoProfileSchema.default_notizkasten()
        self._known_cards: list[TaxoCardReference] = []
        self._current_card_id: str = ""
        self._doc: TaxoCardDocument = TaxoCardDocument()
        self._mode: str = "form"  # "form" | "raw"
        self._loading: bool = False
        self._dirty: bool = False
        self._optional_expanded: bool = False
        self._initial_splitter_sized: bool = False

        # Feld-Tracking für verlustfreien Roundtrip
        self._field_widgets: dict[str, QWidget] = {}
        self._list_fields: set[str] = set()
        self._bool_fields: set[str] = set()
        self._complex_fields: set[str] = set()
        self._extra_fields: list[str] = []

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(6)

        # Obere Werkzeugleiste
        top_bar = QHBoxLayout()
        self.lbl_profile = QLabel("")
        self.lbl_profile.setObjectName("taxoSub")
        top_bar.addWidget(self.lbl_profile)
        top_bar.addStretch(1)

        self.btn_mode_form = QPushButton("📝 Formular")
        self.btn_mode_form.setCheckable(True)
        self.btn_mode_form.setChecked(True)
        self.btn_mode_form.clicked.connect(lambda: self.set_mode("form"))

        self.btn_mode_raw = QPushButton("📄 Rohtext")
        self.btn_mode_raw.setCheckable(True)
        self.btn_mode_raw.clicked.connect(lambda: self.set_mode("raw"))

        self.btn_save = QPushButton("💾 Speichern")
        self.btn_save.setToolTip("Zettel speichern (Strg+S)")
        self.btn_save.clicked.connect(self._emit_save)

        top_bar.addWidget(self.btn_mode_form)
        top_bar.addWidget(self.btn_mode_raw)
        top_bar.addWidget(self.btn_save)
        root.addLayout(top_bar)

        # YAML-Fehlerbanner (falls Rohtext ungültiges YAML enthält)
        self.lbl_error = QLabel("")
        self.lbl_error.setObjectName("taxoError")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet(
            "padding: 4px 6px; border: 1px solid #C0504D; border-radius: 3px; font-size: 11px;"
        )
        self.lbl_error.setVisible(False)
        root.addWidget(self.lbl_error)

        # Umschaltbarer Stack: 0 = Formular, 1 = Rohtext
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # --- Seite 0: Formular + Fließtext (dynamisch per vertikalem Splitter teilbar) ---
        self.form_page = QWidget()
        form_page_l = QVBoxLayout(self.form_page)
        form_page_l.setContentsMargins(0, 0, 0, 0)
        form_page_l.setSpacing(0)

        self.form_splitter = QSplitter(Qt.Orientation.Vertical)
        self.form_splitter.setChildrenCollapsible(False)
        self.form_splitter.setHandleWidth(6)

        self.meta_scroll = QScrollArea()
        self.meta_scroll.setWidgetResizable(True)
        self.meta_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.meta_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.meta_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.meta_scroll.setMinimumHeight(96)
        self.meta_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self.meta_container = QWidget()
        self.meta_container_l = QVBoxLayout(self.meta_container)
        self.meta_container_l.setContentsMargins(2, 2, 2, 4)
        self.meta_container_l.setSpacing(6)

        self.required_form = QFormLayout()
        self.required_form.setContentsMargins(0, 0, 0, 0)
        self.required_form.setSpacing(5)
        self.meta_container_l.addLayout(self.required_form)

        # Einklappbare Optional- & Zusatzfelder + "+ Feld"-Button
        opt_hdr = QHBoxLayout()
        self.btn_toggle_optional = QPushButton("▸ Weitere Felder")
        self.btn_toggle_optional.setFlat(True)
        self.btn_toggle_optional.setStyleSheet("text-align: left; font-weight: bold;")
        self.btn_toggle_optional.clicked.connect(self._toggle_optional_section)

        self.btn_add_field = QPushButton("+ Feld")
        self.btn_add_field.setToolTip("Freies YAML-Zusatzfeld hinzufügen")
        self.btn_add_field.setFixedWidth(64)
        self.btn_add_field.clicked.connect(self._add_custom_field_interactive)

        opt_hdr.addWidget(self.btn_toggle_optional, 1)
        opt_hdr.addWidget(self.btn_add_field)
        self.meta_container_l.addLayout(opt_hdr)

        self.optional_box = QWidget()
        self.optional_form = QFormLayout(self.optional_box)
        self.optional_form.setContentsMargins(8, 2, 0, 2)
        self.optional_form.setSpacing(4)
        self.optional_box.setVisible(False)
        self.meta_container_l.addWidget(self.optional_box)

        self.meta_scroll.setWidget(self.meta_container)
        self.form_splitter.addWidget(self.meta_scroll)

        # Unterer Splitter-Bereich: Sigil-Hilfsleiste + Fließtext-Editor
        body_container = QWidget()
        body_container.setMinimumHeight(140)
        body_l = QVBoxLayout(body_container)
        body_l.setContentsMargins(0, 6, 0, 0)
        body_l.setSpacing(6)

        sigil_bar = QHBoxLayout()
        sigil_bar.setSpacing(4)
        sigil_bar.addWidget(QLabel("<b>Notizen & Sigils:</b>"))
        sigil_bar.addStretch(1)

        self.btn_sig_ref = QPushButton("@ Verweis")
        self.btn_sig_ref.setToolTip("Zettel-Verweis (@ID) einfügen")
        self.btn_sig_ref.clicked.connect(self._insert_ref_sigil)

        self.btn_sig_alias = QPushButton("~ Synonym")
        self.btn_sig_alias.setToolTip("Synonym (~Begriff) einfügen")
        self.btn_sig_alias.clicked.connect(self._insert_alias_sigil)

        self.btn_sig_trait = QPushButton("# Merkmal")
        self.btn_sig_trait.setToolTip("Merkmal/Tag (#Schlüssel{Wert}) einfügen")
        self.btn_sig_trait.clicked.connect(self._insert_trait_sigil)

        self.btn_sig_rel = QPushButton("& Bezug")
        self.btn_sig_rel.setToolTip("Beziehung (&relation: @ID) einfügen")
        self.btn_sig_rel.clicked.connect(self._insert_relation_sigil)

        self.btn_sig_sec = QPushButton("== Abschnitt")
        self.btn_sig_sec.setToolTip("Neuen == Abschnitt == einfügen")
        self.btn_sig_sec.clicked.connect(self._insert_section_sigil)

        for btn in (
            self.btn_sig_ref,
            self.btn_sig_alias,
            self.btn_sig_trait,
            self.btn_sig_rel,
            self.btn_sig_sec,
        ):
            sigil_bar.addWidget(btn)
        body_l.addLayout(sigil_bar)

        self.body_edit = _SigilPlainTextEdit()
        self.body_edit.setPlaceholderText(
            "~Synonym\n\n== Abschnitt ==\nFreitext, @Verweise, #Merkmal{Wert} und > Zitate…"
        )
        self.body_edit.textChanged.connect(self._on_form_modified)
        body_l.addWidget(self.body_edit, 1)

        self.form_splitter.addWidget(body_container)
        self.form_splitter.setStretchFactor(0, 0)
        self.form_splitter.setStretchFactor(1, 1)
        form_page_l.addWidget(self.form_splitter, 1)

        self.stack.addWidget(self.form_page)

        # --- Seite 1: Purer Rohtext ---
        self.raw_edit = QPlainTextEdit()
        mono = QFont("Consolas", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.raw_edit.setFont(mono)
        self.raw_edit.setPlaceholderText("---\ntitle: Neuer Zettel\ntype: Glossar\n---\n")
        self.raw_edit.textChanged.connect(self._on_raw_modified)
        self.stack.addWidget(self.raw_edit)

        # Shortcut Strg+S im Widget
        self._save_shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        self._save_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._save_shortcut.activated.connect(self._emit_save)

        self._update_profile_label()
        self._rebuild_form_widgets()

    # ------------------------------------------------------------------
    # Öffentliche API
    # ------------------------------------------------------------------

    def set_profile(self, schema: TaxoProfileSchema) -> None:
        self._schema = schema or TaxoProfileSchema.default_notizkasten()
        self._update_profile_label()
        self._refresh_completion_sources()
        if self._mode == "form":
            self._sync_form_to_doc()
            self._loading = True
            try:
                self._rebuild_form_widgets()
            finally:
                self._loading = False

    def set_known_cards(self, cards: list[TaxoCardReference]) -> None:
        self._known_cards = list(cards or [])
        self._refresh_completion_sources()
        if self._mode == "form" and self._field_widgets:
            self._update_parent_completers()

    def load_text(self, raw_text: str, *, card_id: str = "") -> None:
        """Lädt einen `.taxo`-Quelltext ohne Signal-Schleifen in den Editor."""
        self._loading = True
        try:
            self._current_card_id = card_id
            self._doc = TaxoCardDocument.parse(raw_text)
            self._extra_fields = []
            self._dirty = False
            self.raw_edit.setPlainText(raw_text.replace("\r\n", "\n"))

            if self._doc.yaml_error:
                self.lbl_error.setText(
                    f"YAML-Hinweis im Kopfbereich ({self._doc.yaml_error}) — "
                    "Rohtext-Modus geöffnet, damit nichts verloren geht."
                )
                self.lbl_error.setVisible(True)
                self._apply_mode_ui("raw")
            else:
                self.lbl_error.setVisible(False)
                self._rebuild_form_widgets()
                self.body_edit.setPlainText(self._doc.body)
                self._apply_mode_ui(self._mode)
        finally:
            self._loading = False

    def to_text(self) -> str:
        """Liefert den aktuellen, konsistenten `.taxo`-Quelltext."""
        if self._mode == "raw":
            return self.raw_edit.toPlainText().replace("\r\n", "\n")
        self._sync_form_to_doc()
        return self._doc.to_text()

    def mode(self) -> str:
        return self._mode

    def is_dirty(self) -> bool:
        return self._dirty

    def mark_clean(self) -> None:
        self._dirty = False

    def set_mode(self, mode: str) -> bool:
        """Wechselt verlustfrei zwischen `'form'` und `'raw'`."""
        target = "raw" if mode == "raw" else "form"
        if target == self._mode:
            self._apply_mode_ui(target)
            return True

        self._loading = True
        try:
            if target == "raw":
                self._sync_form_to_doc()
                self.raw_edit.setPlainText(self._doc.to_text())
                self.lbl_error.setVisible(False)
                self._apply_mode_ui("raw")
            else:
                raw_text = self.raw_edit.toPlainText()
                parsed = TaxoCardDocument.parse(raw_text)
                if parsed.yaml_error:
                    self.lbl_error.setText(
                        f"Wechsel ins Formular nicht möglich (YAML-Fehler: {parsed.yaml_error})."
                    )
                    self.lbl_error.setVisible(True)
                    self._apply_mode_ui("raw")
                    return False
                self._doc = parsed
                self.lbl_error.setVisible(False)
                self._rebuild_form_widgets()
                self.body_edit.setPlainText(self._doc.body)
                self._apply_mode_ui("form")
        finally:
            self._loading = False

        self.mode_changed.emit(self._mode)
        return True

    def add_custom_field(self, field_name: str, initial_value: str = "") -> bool:
        """Fügt ein freies YAML-Feld dem Formular hinzu (programmatisch oder via `+ Feld`)."""
        clean = (field_name or "").strip()
        if not clean or not _RE_FIELD_NAME.match(clean):
            return False
        if self._mode == "raw":
            if not self.set_mode("form"):
                return False

        self._sync_form_to_doc()
        if clean not in self._doc.meta:
            self._doc.meta[clean] = initial_value
        if clean not in self._extra_fields:
            self._extra_fields.append(clean)

        self._optional_expanded = True
        self._loading = True
        try:
            self._rebuild_form_widgets()
            self.optional_box.setVisible(True)
            self._update_optional_toggle_label()
        finally:
            self._loading = False

        widget = self._field_widgets.get(clean)
        if widget is not None:
            widget.setFocus()
        self._dirty = True
        self.content_changed.emit()
        return True

    # ------------------------------------------------------------------
    # Interne Formular-Verwaltung
    # ------------------------------------------------------------------

    def _apply_mode_ui(self, mode: str) -> None:
        self._mode = mode
        is_form = mode == "form"
        self.stack.setCurrentIndex(0 if is_form else 1)
        self.btn_mode_form.setChecked(is_form)
        self.btn_mode_raw.setChecked(not is_form)

    def _update_profile_label(self) -> None:
        self.lbl_profile.setText(f"Profil: {self._schema.name}")

    def _refresh_completion_sources(self) -> None:
        entities = [
            c.card_id for c in self._known_cards if c.card_id and c.card_id != self._current_card_id
        ]
        self.body_edit.set_completion_sources(entities, self._schema.recommended_traits)

    def _clear_form_layout(self, layout: QFormLayout) -> None:
        while layout.rowCount() > 0:
            layout.removeRow(0)

    def _parent_candidates(self) -> list[str]:
        return [
            c.card_id
            for c in self._known_cards
            if c.card_id and c.card_id != self._current_card_id
        ]

    def _make_field_widget(self, key: str, value: Any) -> QWidget:
        if _is_complex_value(value):
            self._complex_fields.add(key)
            lbl = QLabel("[Komplexes YAML-Feld — bleibt erhalten, im Rohtext bearbeiten]")
            lbl.setObjectName("taxoSub")
            lbl.setStyleSheet("font-style: italic; font-size: 11px;")
            return lbl

        if isinstance(value, bool) or (key == "in_glossary" and value in (None, "", True, False)):
            self._bool_fields.add(key)
            cb = QCheckBox()
            cb.setChecked(bool(value) if value is not None else False)
            cb.stateChanged.connect(self._on_form_modified)
            return cb

        if key == self._schema.kind_field and self._schema.allowed_kinds:
            combo = QComboBox()
            combo.setEditable(True)
            combo.addItems(self._schema.allowed_kinds)
            val_str = "" if value is None else str(value)
            if val_str:
                idx = combo.findText(val_str, Qt.MatchFlag.MatchFixedString)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
                else:
                    combo.setEditText(val_str)
            combo.currentTextChanged.connect(self._on_form_modified)
            return combo

        ed = QLineEdit()
        is_list = (
            _is_scalar_list(value)
            or key == self._schema.multi_parent_field
            or key in ("tags", "allergens")
        )
        if is_list:
            self._list_fields.add(key)
            if isinstance(value, list):
                ed.setText(", ".join(str(x) for x in value))
            elif value is not None:
                ed.setText(str(value))
            ed.setPlaceholderText("Kommagetrennte Liste, z. B. wert1, wert2")
        else:
            ed.setText("" if value is None else str(value))

        if key in (self._schema.hierarchy_field, self._schema.multi_parent_field):
            cands = self._parent_candidates()
            comp = QCompleter(cands, ed)
            comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            comp.setFilterMode(Qt.MatchFlag.MatchContains)
            ed.setCompleter(comp)
            if key == self._schema.hierarchy_field:
                ed.setPlaceholderText("Übergeordnete Zettel-ID (Autocomplete)…")

        ed.textChanged.connect(self._on_form_modified)
        return ed

    def _update_parent_completers(self) -> None:
        cands = self._parent_candidates()
        for key in (self._schema.hierarchy_field, self._schema.multi_parent_field):
            w = self._field_widgets.get(key)
            if isinstance(w, QLineEdit):
                comp = QCompleter(cands, w)
                comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                comp.setFilterMode(Qt.MatchFlag.MatchContains)
                w.setCompleter(comp)

    def _rebuild_form_widgets(self) -> None:
        self._clear_form_layout(self.required_form)
        self._clear_form_layout(self.optional_form)
        self._field_widgets.clear()
        self._list_fields.clear()
        self._bool_fields.clear()
        self._complex_fields.clear()

        meta = self._doc.meta
        seen: set[str] = set()

        # 1. Pflichtfelder aus Profil (immer oben sichtbar)
        for key in self._schema.required_fields:
            if key in seen:
                continue
            seen.add(key)
            w = self._make_field_widget(key, meta.get(key))
            self._field_widgets[key] = w
            self.required_form.addRow(f"{key} *:", w)

        # 2. Optionale Felder aus Profil + bereits im Dokument vorhandene unbekannte Felder + extra
        optional_order: list[str] = []
        for key in self._schema.optional_fields:
            if key not in seen:
                seen.add(key)
                optional_order.append(key)
        for key in meta.keys():
            if key not in seen:
                seen.add(key)
                optional_order.append(key)
        for key in self._extra_fields:
            if key not in seen:
                seen.add(key)
                optional_order.append(key)

        for key in optional_order:
            w = self._make_field_widget(key, meta.get(key))
            self._field_widgets[key] = w
            self.optional_form.addRow(f"{key}:", w)

        self.optional_box.setVisible(self._optional_expanded)
        self._update_optional_toggle_label()
        self._refresh_completion_sources()
        self._adjust_splitter_for_meta()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._initial_splitter_sized:
            self._initial_splitter_sized = True
            self._adjust_splitter_for_meta()

    def _adjust_splitter_for_meta(self) -> None:
        """
        Passt den vertikalen Splitter automatisch an die echte Formularhöhe an:
        Eingeklappt ohne Scrollbar, aufgeklappt großzügig (und jederzeit frei ziehbar).
        """
        self.meta_container.adjustSize()
        needed = self.meta_container.sizeHint().height() + 14
        total_h = max(self.form_splitter.height(), self.height(), 560)
        if self._optional_expanded:
            max_top = max(280, int(total_h * 0.55))
            top_h = max(160, min(needed, max_top))
        else:
            top_h = max(108, min(needed, max(200, int(total_h * 0.42))))
        bot_h = max(180, total_h - top_h)
        self.form_splitter.setSizes([top_h, bot_h])

    def _count_filled_optional_fields(self) -> int:
        req = set(self._schema.required_fields)
        count = 0
        for key, val in self._doc.meta.items():
            if key in req:
                continue
            if val is None or val == "" or val == []:
                continue
            count += 1
        return count

    def _update_optional_toggle_label(self) -> None:
        arrow = "▾" if self._optional_expanded else "▸"
        filled = self._count_filled_optional_fields()
        suffix = f" ({filled} belegt)" if filled else ""
        self.btn_toggle_optional.setText(f"{arrow} Weitere Felder{suffix}")

    def _toggle_optional_section(self) -> None:
        self._optional_expanded = not self._optional_expanded
        self.optional_box.setVisible(self._optional_expanded)
        self._update_optional_toggle_label()
        self._adjust_splitter_for_meta()

    def _sync_form_to_doc(self) -> None:
        """Überträgt Formular-Werte verlustfrei zurück in `self._doc`."""
        if self._doc.yaml_error is not None:
            return

        new_meta: dict[str, Any] = copy.deepcopy(self._doc.meta)

        for key, widget in self._field_widgets.items():
            if key in self._complex_fields:
                # Komplexe Felder niemals verändern oder löschen!
                continue

            if key in self._bool_fields and isinstance(widget, QCheckBox):
                checked = widget.isChecked()
                if key in new_meta or checked:
                    new_meta[key] = checked
                continue

            if isinstance(widget, QComboBox):
                raw_val = widget.currentText().strip()
                if raw_val:
                    new_meta[key] = raw_val
                elif key in new_meta and key not in self._schema.required_fields:
                    del new_meta[key]
                continue

            if isinstance(widget, QLineEdit):
                raw_val = widget.text().strip()
                if key in self._list_fields:
                    items = [p.strip() for p in raw_val.split(",") if p.strip()]
                    if items:
                        new_meta[key] = items
                    elif key in new_meta:
                        del new_meta[key]
                else:
                    if raw_val:
                        new_meta[key] = raw_val
                    elif key in new_meta:
                        del new_meta[key]

        self._doc.meta = new_meta
        self._doc.body = self.body_edit.toPlainText().replace("\r\n", "\n")

    # ------------------------------------------------------------------
    # Signale & Sigil-Einfügehilfen
    # ------------------------------------------------------------------

    def _on_form_modified(self, *_args: Any) -> None:
        if self._loading:
            return
        self._dirty = True
        self.content_changed.emit()

    def _on_raw_modified(self) -> None:
        if self._loading:
            return
        self._dirty = True
        self.content_changed.emit()

    def _emit_save(self) -> None:
        if self._loading:
            return
        text = self.to_text()
        self.save_requested.emit(text)

    def _add_custom_field_interactive(self) -> None:
        name, ok = QInputDialog.getText(
            self,
            "Zusatzfeld hinzufügen",
            "Name des neuen YAML-Feldes (z. B. beruf, epoche, signatur):",
        )
        if not ok or not name.strip():
            return
        self.add_custom_field(name.strip())

    def _insert_ref_sigil(self) -> None:
        cands = [
            c for c in self._known_cards if c.card_id and c.card_id != self._current_card_id
        ]
        if not cands:
            self.body_edit.insertPlainText("@")
            self.body_edit.setFocus()
            return
        menu = QMenu(self)
        for ref in cands[:40]:
            act = menu.addAction(ref.display_label())
            act.triggered.connect(
                lambda _chk=False, cid=ref.card_id: self._insert_body_snippet(f"@{cid}")
            )
        menu.exec(self.btn_sig_ref.mapToGlobal(self.btn_sig_ref.rect().bottomLeft()))

    def _insert_alias_sigil(self) -> None:
        alias, ok = QInputDialog.getText(
            self,
            "Synonym einfügen",
            "Synonym / Alternativname (z. B. Vater Franz):",
        )
        if not ok or not alias.strip():
            return
        qual = self._schema.alias_qualifiers[0] if self._schema.alias_qualifiers else "syn"
        snippet = _format_alias_sigil(alias.strip(), qualifier=qual)
        self._insert_body_snippet(snippet + "\n")

    def _insert_trait_sigil(self) -> None:
        traits = self._schema.recommended_traits
        if not traits:
            self._insert_body_snippet("#Merkmal{Wert}")
            return
        menu = QMenu(self)
        for t in traits:
            act = menu.addAction(f"#{t}{{…}}")
            act.triggered.connect(
                lambda _chk=False, tr=t: self._insert_body_snippet(f"#{tr}{{}}")
            )
        menu.exec(self.btn_sig_trait.mapToGlobal(self.btn_sig_trait.rect().bottomLeft()))

    def _insert_relation_sigil(self) -> None:
        self._insert_body_snippet("&bezug: @")

    def _insert_section_sigil(self) -> None:
        self._insert_body_snippet("\n== Abschnitt ==\n")

    def _insert_body_snippet(self, text: str) -> None:
        self.body_edit.insertPlainText(text)
        self.body_edit.setFocus()
