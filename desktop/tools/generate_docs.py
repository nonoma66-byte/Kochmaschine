#!/usr/bin/env python3
"""
AST- & Typst-Dokumentationsgenerator für SchreibmaschinePY.

Erzeugt eine nach Projektbereichen getrennte Code- und Vorlagen-Referenz
(reine Python-Standardbibliothek, 100 % offline, deterministisch ohne Zeitstempel):
  - docs/CODE_REFERENZ.md        (kompakter Übersichts-Index)
  - docs/referenz/root.md        (Einstiegspunkte & Werkzeuge im Root / tools/)
  - docs/referenz/core.md        (Kernmodule unter core/)
  - docs/referenz/ui.md          (PySide6-Oberfläche unter ui/)
  - docs/referenz/plugins.md     (Plugins unter plugins/ inkl. PLUGIN_META-Tabelle)
  - docs/referenz/assets.md      (Typst-Vorlagen unter assets/templates/ & Asset-Inventar)

Optionale README-Synchronisation (--sync-readme):
  - Aktualisiert Versions-Badges & Überschriften in README.md / README.en.md aus snap_config.ini
  - Aktualisiert markierte Blöcke (<!-- AUTO:PLUGINS:START --> ... <!-- AUTO:PLUGINS:END -->
    sowie <!-- AUTO:RECENT:START --> ... <!-- AUTO:RECENT:END --> in README.md aus 02_CHANGELOG.md)

Aufruf:
  uv run python tools/generate_docs.py
  uv run python tools/generate_docs.py --sync-readme
  uv run python tools/generate_docs.py --check
"""

from __future__ import annotations

import argparse
import ast
import configparser
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.typst_params import parse_typst_params  # noqa: E402

DOCS_DIR = REPO_ROOT / "docs"
REF_DIR = DOCS_DIR / "referenz"
INDEX_FILE = DOCS_DIR / "CODE_REFERENZ.md"
SNAP_CONFIG = ROOT_DIR / "snap_config.ini"
CHANGELOG_FILE = REPO_ROOT / "02_CHANGELOG.md"


# ---------------------------------------------------------------------------
# Versions- & Hilfsfunktionen
# ---------------------------------------------------------------------------
def read_project_version() -> tuple[str, str]:
    """Liest Projektname und Version aus snap_config.ini (Single Source of Truth)."""
    name = "KochmaschinePY"
    version = "0.1.0.0"
    if SNAP_CONFIG.exists():
        cp = configparser.ConfigParser()
        cp.read(SNAP_CONFIG, encoding="utf-8")
        if cp.has_section("Projekt"):
            name = cp.get("Projekt", "name", fallback=name).strip() or name
            version = cp.get("Projekt", "version", fallback=version).strip() or version
    return name, version


def _slug_anchor(text: str) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9äöüß_/\s.-]", "", s)
    s = s.replace("/", "").replace(".", "").replace("_", "-").replace(" ", "-")
    return re.sub(r"-+", "-", s).strip("-")


def _clean_doc(doc: str | None) -> str:
    if not doc:
        return ""
    lines = [ln.rstrip() for ln in doc.strip().splitlines()]
    return "\n".join(lines).strip()


def _first_doc_line(doc: str | None) -> str:
    cleaned = _clean_doc(doc)
    if not cleaned:
        return ""
    return cleaned.splitlines()[0].strip()


def _format_arg_list(args: ast.arguments) -> str:
    parts: list[str] = []

    def _fmt_arg(a: ast.arg, default: ast.expr | None = None) -> str:
        out = a.arg
        if a.annotation is not None:
            out += f": {ast.unparse(a.annotation)}"
        if default is not None:
            d_str = ast.unparse(default)
            if len(d_str) > 36:
                d_str = "…"
            out += f" = {d_str}"
        return out

    pos_all = list(args.posonlyargs) + list(args.args)
    n_defaults = len(args.defaults)
    default_offset = len(pos_all) - n_defaults

    for idx, a in enumerate(pos_all):
        d = args.defaults[idx - default_offset] if idx >= default_offset else None
        parts.append(_fmt_arg(a, d))
        if args.posonlyargs and idx == len(args.posonlyargs) - 1:
            parts.append("/")

    if args.vararg is not None:
        parts.append("*" + _fmt_arg(args.vararg))
    elif args.kwonlyargs:
        parts.append("*")

    for a, d in zip(args.kwonlyargs, args.kw_defaults):
        parts.append(_fmt_arg(a, d))

    if args.kwarg is not None:
        parts.append("**" + _fmt_arg(args.kwarg))

    return ", ".join(parts)


def _format_func_sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else ""
    sig = f"{prefix}{node.name}({_format_arg_list(node.args)})"
    if node.returns is not None:
        sig += f" -> {ast.unparse(node.returns)}"
    return sig


def _is_dataclass(cls_node: ast.ClassDef) -> bool:
    for dec in cls_node.decorator_list:
        txt = ast.unparse(dec)
        if txt == "dataclass" or txt.startswith("dataclass(") or txt.endswith(".dataclass"):
            return True
    return False


# ---------------------------------------------------------------------------
# Python AST-Analyse
# ---------------------------------------------------------------------------
@dataclass
class PyFuncInfo:
    name: str
    signature: str
    doc: str
    lineno: int
    is_private: bool


@dataclass
class PyClassInfo:
    name: str
    bases: list[str]
    doc: str
    lineno: int
    is_dataclass: bool
    fields: list[tuple[str, str]] = field(default_factory=list)
    methods: list[PyFuncInfo] = field(default_factory=list)


@dataclass
class PyModuleInfo:
    rel_path: str
    doc: str
    classes: list[PyClassInfo] = field(default_factory=list)
    functions: list[PyFuncInfo] = field(default_factory=list)
    plugin_meta: dict[str, Any] | None = None
    line_count: int = 0


def parse_python_module(path: Path) -> PyModuleInfo:
    """Analysiert eine Python-Datei rein statisch per ast.parse (ohne Import-Seiteneffekte)."""
    src = path.read_text(encoding="utf-8", errors="replace")
    rel = path.relative_to(REPO_ROOT).as_posix()
    tree = ast.parse(src, filename=str(path))

    info = PyModuleInfo(
        rel_path=rel,
        doc=_clean_doc(ast.get_docstring(tree)),
        line_count=len(src.splitlines()),
    )

    for node in tree.body:
        # PLUGIN_META-Dictionary auslesen (falls vorhanden)
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "PLUGIN_META":
                    try:
                        val = ast.literal_eval(node.value)
                        if isinstance(val, dict):
                            info.plugin_meta = val
                    except Exception:
                        pass

        elif isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases]
            is_dc = _is_dataclass(node)
            fields_list: list[tuple[str, str]] = []
            methods: list[PyFuncInfo] = []

            for item in node.body:
                if is_dc and isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    ann = ast.unparse(item.annotation) if item.annotation else ""
                    fields_list.append((item.target.id, ann))
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # Nur öffentliche Methoden + __init__ dokumentieren (interne _-Helfer ausblenden,
                    # außer sie tragen einen expliziten Docstring)
                    is_priv = item.name.startswith("_") and item.name != "__init__"
                    m_doc = _clean_doc(ast.get_docstring(item))
                    if is_priv and not m_doc:
                        continue
                    methods.append(
                        PyFuncInfo(
                            name=item.name,
                            signature=_format_func_sig(item),
                            doc=m_doc,
                            lineno=item.lineno,
                            is_private=is_priv,
                        )
                    )

            info.classes.append(
                PyClassInfo(
                    name=node.name,
                    bases=bases,
                    doc=_clean_doc(ast.get_docstring(node)),
                    lineno=node.lineno,
                    is_dataclass=is_dc,
                    fields=fields_list,
                    methods=methods,
                )
            )

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            is_priv = node.name.startswith("_")
            f_doc = _clean_doc(ast.get_docstring(node))
            if is_priv and not f_doc:
                continue
            info.functions.append(
                PyFuncInfo(
                    name=node.name,
                    signature=_format_func_sig(node),
                    doc=f_doc,
                    lineno=node.lineno,
                    is_private=is_priv,
                )
            )

    return info


def render_python_section(
    title: str,
    subtitle: str,
    modules: list[PyModuleInfo],
    version: str,
    *,
    include_plugin_table: bool = False,
) -> str:
    out: list[str] = [
        f"# {title}",
        "",
        f"> **Version:** `v{version}` | **Module:** {len(modules)} | [← Zurück zum Index](../CODE_REFERENZ.md)",
        "",
        subtitle,
        "",
    ]

    if include_plugin_table:
        plugin_rows = [m for m in modules if m.plugin_meta]
        if plugin_rows:
            out.append("## Plugin-Übersicht (`PLUGIN_META`)")
            out.append("")
            out.append("| Datei | Name | Version | Kategorie | Modi | Beschreibung |")
            out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
            for m in plugin_rows:
                meta = m.plugin_meta or {}
                fname = Path(m.rel_path).name
                p_name = str(meta.get("name", fname)).replace("|", "\\|")
                p_ver = str(meta.get("version", "–")).replace("|", "\\|")
                p_cat = str(meta.get("category", "Sonstiges")).replace("|", "\\|")
                modes_raw = meta.get("modes")
                p_modes = ", ".join(str(x) for x in modes_raw) if isinstance(modes_raw, (list, tuple)) else "alle"
                p_desc = str(meta.get("description", "")).replace("\n", " ").replace("|", "\\|")
                out.append(f"| `{fname}` | {p_name} | `{p_ver}` | {p_cat} | `{p_modes}` | {p_desc} |")
            out.append("")

    # Inhaltsverzeichnis
    out.append("## Inhaltsverzeichnis")
    out.append("")
    for m in modules:
        summary = _first_doc_line(m.doc)
        if not summary and m.plugin_meta:
            summary = str(m.plugin_meta.get("name", ""))
        suffix = f" — {summary}" if summary else ""
        out.append(f"- [`{m.rel_path}`](#{_slug_anchor(m.rel_path)}) ({m.line_count} Z.){suffix}")
    out.append("")

    for m in modules:
        out.append("---")
        out.append("")
        out.append(f"## `{m.rel_path}`")
        out.append("")
        if m.doc:
            out.append(m.doc)
            out.append("")

        if m.classes:
            out.append("### Klassen")
            out.append("")
            for cls in m.classes:
                bases_str = f"({', '.join(cls.bases)})" if cls.bases else ""
                dc_badge = " *(dataclass)*" if cls.is_dataclass else ""
                out.append(f"#### `class {cls.name}{bases_str}`{dc_badge} *(Z. {cls.lineno})*")
                out.append("")
                if cls.doc:
                    out.append(cls.doc)
                    out.append("")
                if cls.fields:
                    field_summary = ", ".join(f"`{fn}: {ft}`" if ft else f"`{fn}`" for fn, ft in cls.fields)
                    out.append(f"- **Felder:** {field_summary}")
                for meth in cls.methods:
                    out.append(f"- **`{meth.signature}`**")
                    if meth.doc:
                        for dln in meth.doc.splitlines():
                            out.append(f"  > {dln}" if dln.strip() else "  >")
                out.append("")

        if m.functions:
            out.append("### Funktionen")
            out.append("")
            for fn in m.functions:
                out.append(f"- **`{fn.signature}`** *(Z. {fn.lineno})*")
                if fn.doc:
                    for dln in fn.doc.splitlines():
                        out.append(f"  > {dln}" if dln.strip() else "  >")
            out.append("")

    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Typst-Vorlagen & Asset-Analyse
# ---------------------------------------------------------------------------
_TYPST_IMPORT_RE = re.compile(r'^\s*#import\s+"([^"]+)"(?:\s*:\s*(.+))?\s*$')
_TYPST_SYS_INPUT_START_RE = re.compile(r'sys\.inputs\.at\(\s*"([^"]+)"')
_TYPST_LET_FN_RE = re.compile(r"^\s*#let\s+([A-Za-z][A-Za-z0-9_-]*)\s*\((.*)")


def _extract_typst_sys_inputs(src: str) -> list[tuple[str, str]]:
    """Extrahiert alle sys.inputs.at("key", default: ...) mit balancierten Klammern."""
    seen: set[str] = set()
    results: list[tuple[str, str]] = []
    n = len(src)

    for m in _TYPST_SYS_INPUT_START_RE.finditer(src):
        key = m.group(1).strip()
        if key in seen:
            continue
        # Bis zur passenden schließenden Klammer von sys.inputs.at(...) scannen
        open_pos = src.find("(", m.start())
        depth = 0
        in_str = False
        end_pos = n
        i = open_pos
        while i < n:
            ch = src[i]
            if in_str:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        end_pos = i
                        break
            i += 1

        inner = src[m.end() : end_pos]
        m_def = re.search(r"default\s*:\s*(.+)$", inner, re.DOTALL)
        default_val = re.sub(r"\s+", " ", m_def.group(1).strip()) if m_def else ""
        if len(default_val) > 54:
            default_val = default_val[:51] + "…"
        seen.add(key)
        results.append((key, default_val))

    return results


@dataclass
class TypstFuncInfo:
    name: str
    params: str
    comment: str
    lineno: int


@dataclass
class TypstTemplateInfo:
    rel_path: str
    header_doc: str
    imports: list[str]
    params: list[Any]
    sys_inputs: list[tuple[str, str]]
    functions: list[TypstFuncInfo]
    line_count: int


def _extract_typst_fn_params(lines: list[str], start_idx: int) -> str:
    """Sammelt (auch mehrzeilige) Funktionsparameter bis zur schließenden Klammer."""
    buf: list[str] = []
    depth = 0
    started = False
    for idx in range(start_idx, min(len(lines), start_idx + 20)):
        ln = lines[idx]
        for ch in ln:
            if ch == "(":
                depth += 1
                if not started:
                    started = True
                    continue
            elif ch == ")":
                depth -= 1
                if started and depth == 0:
                    joined = " ".join(p.strip() for p in "".join(buf).splitlines() if p.strip())
                    return re.sub(r"\s+", " ", joined).rstrip(",")
            if started:
                buf.append(ch)
        if started:
            buf.append(" ")
    return "…"


def parse_typst_template(path: Path) -> TypstTemplateInfo:
    """Analysiert eine .typ-Vorlage statisch (Kopfkommentar, Imports, @param, sys.inputs, #let-Funktionen)."""
    src = path.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    rel = path.relative_to(REPO_ROOT).as_posix()

    # 1. Kopfkommentar (führende //-Zeilen ohne @param und Trennlinien)
    header_lines: list[str] = []
    for ln in lines:
        st = ln.strip()
        if not st:
            if header_lines:
                break
            continue
        if st.startswith("//"):
            body = st[2:].strip()
            if body.startswith("@param") or (body and set(body) <= {"=", "-"}):
                continue
            if body:
                header_lines.append(body)
        else:
            break

    # 2. Imports
    imports: list[str] = []
    for ln in lines:
        m = _TYPST_IMPORT_RE.match(ln)
        if m:
            mod = m.group(1)
            syms = (m.group(2) or "").strip()
            imports.append(f"`{mod}` ({syms})" if syms else f"`{mod}`")

    # 3. Deklarative @param-Header via core.typst_params
    params = parse_typst_params(path)

    # 4. Alle sys.inputs.at("key", default: ...) sammeln (dedupliziert, balanciert)
    sys_inputs = _extract_typst_sys_inputs(src)

    # 5. Öffentliche #let-Funktionen (ohne führenden Unterstrich _) inkl. direkt darüberstehendem Kommentar
    functions: list[TypstFuncInfo] = []
    for idx, ln in enumerate(lines):
        m = _TYPST_LET_FN_RE.match(ln)
        if not m:
            continue
        fn_name = m.group(1)
        if fn_name.startswith("_"):
            continue
        fn_params = _extract_typst_fn_params(lines, idx)
        # Direkt davor stehende //-Zeilen einsammeln
        comm_lines: list[str] = []
        j = idx - 1
        while j >= 0 and lines[j].strip().startswith("//"):
            cbody = lines[j].strip()[2:].strip()
            if cbody and not (set(cbody) <= {"=", "-"}):
                comm_lines.append(cbody)
            j -= 1
        comm_lines.reverse()
        functions.append(
            TypstFuncInfo(
                name=fn_name,
                params=fn_params,
                comment=" ".join(comm_lines),
                lineno=idx + 1,
            )
        )

    return TypstTemplateInfo(
        rel_path=rel,
        header_doc="\n".join(header_lines),
        imports=imports,
        params=params,
        sys_inputs=sys_inputs,
        functions=functions,
        line_count=len(lines),
    )


def render_assets_section(templates: list[TypstTemplateInfo], version: str) -> str:
    out: list[str] = [
        "# Code-Referenz: Assets & Typst-Vorlagen (`assets/`)",
        "",
        f"> **Version:** `v{version}` | **Typst-Vorlagen:** {len(templates)} | [← Zurück zum Index](../CODE_REFERENZ.md)",
        "",
        "Automatisch aus den `.typ`-Vorlagen (`templates/`) sowie der Ordnerstruktur unter `desktop/assets/` generiert.",
        "",
        "## Inhaltsverzeichnis (Typst-Vorlagen)",
        "",
    ]
    for tpl in templates:
        first = _first_doc_line(tpl.header_doc)
        suffix = f" — {first}" if first else ""
        out.append(f"- [`{tpl.rel_path}`](#{_slug_anchor(tpl.rel_path)}) ({tpl.line_count} Z.){suffix}")
    out.append("")

    for tpl in templates:
        out.append("---")
        out.append("")
        out.append(f"## `{tpl.rel_path}`")
        out.append("")
        if tpl.header_doc:
            out.append(tpl.header_doc)
            out.append("")

        if tpl.imports:
            out.append(f"- **Imports:** {', '.join(tpl.imports)}")
            out.append("")

        if tpl.params:
            out.append("### Deklarative `@param`-Optionen (Export-Dialog)")
            out.append("")
            out.append("| Schlüssel | Typ | Beschriftung | Standard | Gruppe |")
            out.append("| :--- | :--- | :--- | :--- | :--- |")
            for p in tpl.params:
                type_s = p.param_type
                if p.choices:
                    type_s += f"({', '.join(p.choices)})"
                elif p.min_value is not None and p.max_value is not None:
                    type_s += f"({p.min_value:g}..{p.max_value:g})"
                out.append(
                    f"| `{p.key}` | `{type_s}` | {p.label} | `{p.default}` | {p.group or 'Allgemein'} |"
                )
            out.append("")

        if tpl.sys_inputs:
            out.append("### Unterstützte `sys.inputs`")
            out.append("")
            out.append("| Schlüssel | Standardwert |")
            out.append("| :--- | :--- |")
            for k, d in tpl.sys_inputs:
                out.append(f"| `{k}` | `{d or '–'}` |")
            out.append("")

        if tpl.functions:
            out.append("### Öffentliche Funktionen & Makros")
            out.append("")
            for fn in tpl.functions:
                out.append(f"- **`#{fn.name}({fn.params})`** *(Z. {fn.lineno})*")
                if fn.comment:
                    out.append(f"  > {fn.comment}")
            out.append("")

    # Kompaktes Asset-Inventar
    assets_dir = ROOT_DIR / "assets"
    if assets_dir.exists():
        out.append("---")
        out.append("")
        out.append("## Asset-Inventar (`assets/`)")
        out.append("")
        out.append("| Unterordner | Anzahl Dateien | Beispiele |")
        out.append("| :--- | ---: | :--- |")
        for sub in sorted(p for p in assets_dir.iterdir() if p.is_dir()):
            files = sorted(f for f in sub.rglob("*") if f.is_file())
            if not files:
                continue
            sample = ", ".join(f"`{f.name}`" for f in files[:5])
            if len(files) > 5:
                sample += f", … (+{len(files) - 5})"
            out.append(f"| `assets/{sub.name}/` | {len(files)} | {sample} |")
        out.append("")

    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Index-Datei & README-Synchronisation
# ---------------------------------------------------------------------------
def render_index(
    name: str,
    version: str,
    counts: dict[str, int],
) -> str:
    return (
        f"# Code-Referenz: {name}\n"
        "\n"
        f"- **Version:** `v{version}`\n"
        "- **Generator:** `uv run python desktop/tools/generate_docs.py`\n"
        "\n"
        "> Automatisch und deterministisch aus Python-AST (`ast`) und Typst-Vorlagen generiert.\n"
        "\n"
        "## Bereiche\n"
        "\n"
        "| Bereich | Referenzdatei | Umfang |\n"
        "| :--- | :--- | :--- |\n"
        f"| **Einstieg & Werkzeuge** (`desktop/main.py`, `desktop/tools/`) | [referenz/root.md](referenz/root.md) | {counts['root']} Python-Dateien |\n"
        f"| **Kernlogik** (`core/cooklang_core/` & `desktop/core/`) | [referenz/core.md](referenz/core.md) | {counts['core']} Module |\n"
        f"| **Benutzeroberfläche** (`desktop/ui/`) | [referenz/ui.md](referenz/ui.md) | {counts['ui']} Module |\n"
        f"| **Plugins** (`desktop/plugins/`, API v2.1) | [referenz/plugins.md](referenz/plugins.md) | {counts['plugins']} Plugins |\n"
        f"| **Assets & Typst-Vorlagen** (`templates/` & `desktop/assets/`) | [referenz/assets.md](referenz/assets.md) | {counts['assets']} `.typ`-Vorlagen |\n"
        "\n"
        "## Pflegehinweis\n"
        "\n"
        "```powershell\n"
        "# Referenzdateien neu erzeugen\n"
        "uv run python desktop/tools/generate_docs.py\n"
        "\n"
        "# Referenz + Versionsnummern & markierte Abschnitte in README.md / README.en.md abgleichen\n"
        "uv run python desktop/tools/generate_docs.py --sync-readme\n"
        "\n"
        "# Prüfen, ob alle generierten Dateien aktuell sind (ohne Änderungen zu schreiben)\n"
        "uv run python desktop/tools/generate_docs.py --check\n"
        "```\n"
    )


def _extract_latest_changelog_bullets(max_items: int = 6) -> tuple[str, list[str]]:
    """Liest den obersten Release-Block aus 02_CHANGELOG.md."""
    if not CHANGELOG_FILE.exists():
        return "", []
    lines = CHANGELOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    heading = ""
    bullets: list[str] = []
    in_first = False
    for ln in lines:
        st = ln.strip()
        if st.startswith("## "):
            if in_first:
                break
            in_first = True
            heading = st[3:].strip()
            continue
        if in_first and st.startswith(("- ", "* ")):
            bullets.append(st[2:].strip())
            if len(bullets) >= max_items:
                break
    return heading, bullets


def _build_readme_plugins_block(plugin_modules: list[PyModuleInfo], lang: str) -> str:
    by_cat: dict[str, list[str]] = {}
    for m in plugin_modules:
        meta = m.plugin_meta or {}
        if meta.get("admin_only"):
            continue
        cat = str(meta.get("category", "Sonstiges"))
        fname = Path(m.rel_path).name
        ver = str(meta.get("version", "")).strip()
        ver_s = f" (v{ver})" if ver else ""
        label = str(meta.get("name", fname)).strip()
        by_cat.setdefault(cat, []).append(f"`{fname}`{ver_s} — {label}")

    lines: list[str] = []
    for cat in sorted(by_cat.keys()):
        lines.append(f"  * **{cat}:** " + ", ".join(by_cat[cat]))
    return "\n".join(lines)


def _replace_marker_block(text: str, marker: str, replacement: str) -> tuple[str, bool]:
    pattern = re.compile(
        rf"(<!--\s*AUTO:{re.escape(marker)}:START\s*-->)(.*?)(<!--\s*AUTO:{re.escape(marker)}:END\s*-->)",
        re.DOTALL,
    )
    if not pattern.search(text):
        return text, False
    new_text = pattern.sub(rf"\1\n{replacement}\n\3", text, count=1)
    return new_text, True


def sync_readme_file(
    path: Path,
    version: str,
    plugin_modules: list[PyModuleInfo],
    *,
    lang: str,
    check_only: bool = False,
) -> tuple[bool, list[str]]:
    """Synchronisiert Version & optionale AUTO-Marker in README.md / README.en.md."""
    if not path.exists():
        return False, []

    orig = path.read_text(encoding="utf-8")
    updated = orig
    notes: list[str] = []

    # 1. Version-Badge aktualisieren
    updated = re.sub(
        r"(https://img\.shields\.io/badge/Version-)([0-9]+(?:\.[0-9]+)*)(-blue)",
        rf"\g<1>{version}\g<3>",
        updated,
    )
    # 2. Highlights-Überschrift aktualisieren
    if lang == "de":
        updated = re.sub(
            r"(## ✨ Highlights & Funktionen \(Stand v)([0-9]+(?:\.[0-9]+)*)(\))",
            rf"\g<1>{version}\g<3>",
            updated,
        )
    else:
        updated = re.sub(
            r"(## ✨ Highlights & Features \(v)([0-9]+(?:\.[0-9]+)*)(\))",
            rf"\g<1>{version}\g<3>",
            updated,
        )

    # 3. Optionaler AUTO:PLUGINS-Block
    plugins_md = _build_readme_plugins_block(plugin_modules, lang=lang)
    updated, had_plugins = _replace_marker_block(updated, "PLUGINS", plugins_md)
    if had_plugins:
        notes.append(f"{path.name}: AUTO:PLUGINS aktualisiert")

    # 4. Optionaler AUTO:RECENT-Block (nur DE automatisch aus 02_CHANGELOG.md)
    if lang == "de":
        ch_head, ch_bullets = _extract_latest_changelog_bullets()
        if ch_bullets:
            recent_lines = [f"### 🆕 Neu in {ch_head}" if ch_head else f"### 🆕 Neu in v{version}"]
            recent_lines.extend(f"* {b}" for b in ch_bullets)
            updated, had_recent = _replace_marker_block(updated, "RECENT", "\n".join(recent_lines))
            if had_recent:
                notes.append(f"{path.name}: AUTO:RECENT aus 02_CHANGELOG.md aktualisiert")

    changed = updated != orig
    if changed and not check_only:
        path.write_text(updated, encoding="utf-8")
    return changed, notes


# ---------------------------------------------------------------------------
# Hauptlauf
# ---------------------------------------------------------------------------
def _write_or_check(path: Path, content: str, check_only: bool) -> bool:
    """Schreibt Datei bei Bedarf und meldet True, falls der Inhalt abweicht/geändert wurde."""
    existing = path.read_text(encoding="utf-8") if path.exists() else None
    if existing == content:
        return False
    if not check_only:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return True


def collect_and_generate(*, sync_readme: bool = False, check_only: bool = False) -> int:
    proj_name, version = read_project_version()

    root_files = sorted(p for p in ROOT_DIR.glob("*.py") if p.is_file())
    tools_dir = ROOT_DIR / "tools"
    if tools_dir.is_dir():
        root_files.extend(sorted(p for p in tools_dir.glob("*.py") if p.is_file()))

    core_files = []
    shared_core = REPO_ROOT / "core" / "cooklang_core"
    if shared_core.is_dir():
        core_files.extend(sorted(p for p in shared_core.glob("*.py") if p.is_file()))
    core_files.extend(sorted(p for p in (ROOT_DIR / "core").glob("*.py") if p.is_file()))
    ui_files = sorted(p for p in (ROOT_DIR / "ui").glob("*.py") if p.is_file())
    plugin_files = sorted(p for p in (ROOT_DIR / "plugins").glob("*.py") if p.is_file())
    typst_files = []
    for tpl_dir in (REPO_ROOT / "templates", ROOT_DIR / "assets" / "templates"):
        if tpl_dir.is_dir():
            typst_files.extend(sorted(p for p in tpl_dir.glob("*.typ") if p.is_file()))

    root_mods = [parse_python_module(p) for p in root_files]
    core_mods = [parse_python_module(p) for p in core_files]
    ui_mods = [parse_python_module(p) for p in ui_files]
    plugin_mods = [parse_python_module(p) for p in plugin_files]
    typst_tpls = [parse_typst_template(p) for p in typst_files]

    outputs: dict[Path, str] = {
        REF_DIR / "root.md": render_python_section(
            "Code-Referenz: Einstieg & Werkzeuge (`root` / `tools/`)",
            "Startskripte im Projektstamm sowie Entwickler-Werkzeuge unter `tools/`.",
            root_mods,
            version,
        ),
        REF_DIR / "core.md": render_python_section(
            "Code-Referenz: Kernlogik (`core/`)",
            "UI-entkoppelte Kernmodule für Projekte, Dokumente, Export/Import, Tabellen, Typografie und Plugins.",
            core_mods,
            version,
        ),
        REF_DIR / "ui.md": render_python_section(
            "Code-Referenz: Benutzeroberfläche (`ui/`)",
            "PySide6-Fenster, Editor, Highlighter, Panels und Dialoge.",
            ui_mods,
            version,
        ),
        REF_DIR / "plugins.md": render_python_section(
            "Code-Referenz: Plugins (`plugins/`)",
            "Dynamisch geladene Erweiterungen nach Plugin-API v2.1.",
            plugin_mods,
            version,
            include_plugin_table=True,
        ),
        REF_DIR / "assets.md": render_assets_section(typst_tpls, version),
        INDEX_FILE: render_index(
            proj_name,
            version,
            {
                "root": len(root_mods),
                "core": len(core_mods),
                "ui": len(ui_mods),
                "plugins": len(plugin_mods),
                "assets": len(typst_tpls),
            },
        ),
    }

    changed_files: list[str] = []
    for out_path, content in outputs.items():
        if _write_or_check(out_path, content, check_only=check_only):
            changed_files.append(out_path.relative_to(REPO_ROOT).as_posix())

    if sync_readme:
        for fname, lang in (("README.md", "de"), ("README.en.md", "en")):
            rpath = REPO_ROOT / fname
            r_changed, r_notes = sync_readme_file(
                rpath,
                version,
                plugin_mods,
                lang=lang,
                check_only=check_only,
            )
            for n in r_notes:
                print(f"  [README] {n}")
            if r_changed:
                changed_files.append(fname)

    if check_only:
        if changed_files:
            print("Veraltete Dokumentationsdateien erkannt:")
            for cf in changed_files:
                print(f"  - {cf}")
            print("Bitte aktualisieren mit: uv run python desktop/tools/generate_docs.py")
            return 1
        print("Dokumentation ist aktuell.")
        return 0

    if changed_files:
        print(f"Dokumentation aktualisiert ({len(changed_files)} Datei(en)):")
        for cf in changed_files:
            print(f"  - {cf}")
    else:
        print("Alle Dokumentationsdateien waren bereits aktuell.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generiert aufgeteilte AST-/Typst-Code-Referenzen und synchronisiert optional die READMEs."
    )
    parser.add_argument(
        "--sync-readme",
        action="store_true",
        help="Synchronisiert zusätzlich Versionsnummern & AUTO-Marker in README.md / README.en.md.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Prüft nur, ob die generierte Dokumentation aktuell ist (schreibt keine Dateien).",
    )
    args = parser.parse_args(argv)
    return collect_and_generate(sync_readme=args.sync_readme, check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
