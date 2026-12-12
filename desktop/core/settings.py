from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_NAME: str = "KochmaschinePY"
IGNORE_DICT_TOKEN = "__ignore__"

VALID_EXPORT_FORMATS: tuple[str, ...] = (
    "pdf_book",
    "pdf_letter",
    "epub",
    "html",
    "html_site",
    "docx",
    "odt",
    "latex",
    "icml",
    "markdown",
)
VALID_PAPER_FORMATS: tuple[str, ...] = ("a5", "jahrbuch", "taschenbuch", "a4")
VALID_NOTES_MODES: tuple[str, ...] = ("footnotes", "end_before_refs", "end_after_refs", "chapter")

DEFAULT_EXPORT_DEFAULTS: dict[str, Any] = {
    "format_key": "pdf_book",
    "template_name": "",
    "paper": "a5",
    "columns": 1,
    "font_size": 10.5,
    "margin_inside": 20.0,
    "margin_outside": 16.0,
    "notes_mode": "footnotes",
    "csl_style": "",
    "include_frontmatter": False,
    "include_toc": False,
    "toc_depth": 2,
    "output_dir": "",
}


def normalize_export_defaults(
    raw: dict[str, Any] | None,
    *,
    partial: bool = False,
) -> dict[str, Any]:
    """
    Normalisiert und validiert ein Export-Defaults-Dictionary defensiv gegen fehlende
    oder ungültige Werte.
    - partial=False: liefert immer alle Schlüssel mit sicheren Fallbacks (für settings.json).
    - partial=True: liefert nur explizit gesetzte, gültige Überschreibungen (für projekt.yaml).
    """
    src = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {} if partial else dict(DEFAULT_EXPORT_DEFAULTS)

    if "format_key" in src and src["format_key"] is not None:
        val = str(src["format_key"]).strip()
        if val in VALID_EXPORT_FORMATS:
            out["format_key"] = val

    if "template_name" in src and src["template_name"] is not None:
        val = str(src["template_name"]).strip()
        if not partial or val:
            out["template_name"] = val

    if "paper" in src and src["paper"] is not None:
        val = str(src["paper"]).strip().lower()
        if val in VALID_PAPER_FORMATS:
            out["paper"] = val

    if "columns" in src and src["columns"] is not None:
        try:
            out["columns"] = max(1, min(2, int(src["columns"])))
        except (TypeError, ValueError):
            pass

    if "font_size" in src and src["font_size"] is not None:
        try:
            out["font_size"] = round(max(8.0, min(16.0, float(src["font_size"]))), 2)
        except (TypeError, ValueError):
            pass

    if "margin_inside" in src and src["margin_inside"] is not None:
        try:
            out["margin_inside"] = round(max(8.0, min(45.0, float(src["margin_inside"]))), 2)
        except (TypeError, ValueError):
            pass

    if "margin_outside" in src and src["margin_outside"] is not None:
        try:
            out["margin_outside"] = round(max(8.0, min(45.0, float(src["margin_outside"]))), 2)
        except (TypeError, ValueError):
            pass

    if "notes_mode" in src and src["notes_mode"] is not None:
        val = str(src["notes_mode"]).strip()
        if val in VALID_NOTES_MODES:
            out["notes_mode"] = val

    if "csl_style" in src and src["csl_style"] is not None:
        val = str(src["csl_style"]).strip()
        if not partial or val:
            out["csl_style"] = val

    if "include_frontmatter" in src and src["include_frontmatter"] is not None:
        out["include_frontmatter"] = bool(src["include_frontmatter"])

    if "include_toc" in src and src["include_toc"] is not None:
        out["include_toc"] = bool(src["include_toc"])

    if "toc_depth" in src and src["toc_depth"] is not None:
        try:
            out["toc_depth"] = max(1, min(6, int(src["toc_depth"])))
        except (TypeError, ValueError):
            pass

    if "output_dir" in src and src["output_dir"] is not None:
        val = str(src["output_dir"]).strip()
        if not partial or val:
            out["output_dir"] = val

    return out


def get_app_base_dir() -> Path:
    r"""Liefert das Programmverzeichnis – sowohl im Dev-Modus als auch unter Nuitka (--standalone)."""
    if "__compiled__" in globals() or getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    r"""
    Liefert den beschreibbaren Benutzer-Datenordner (%APPDATA%\<APP_NAME>).
    Liegt eine Datei 'portable.flag' im Programmordner, wird portabel dort gespeichert.
    """
    app_dir = get_app_base_dir()
    if (app_dir / "portable.flag").exists():
        return app_dir

    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / APP_NAME
    return Path.home() / ".config" / APP_NAME


def get_default_documents_dir() -> Path:
    """
    Liefert den echten Dokumente-Ordner des Benutzers (auch bei verschobenen
    Windows-Bibliotheken wie D:\\Users\\...\\Dokumente oder OneDrive).
    Fällt defensiv auf ~/Documents bzw. das Home-Verzeichnis zurück.
    """
    if os.name == "nt":
        try:
            import ctypes
            import uuid

            class _GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", ctypes.c_ulong),
                    ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            folder_id = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")
            guid = _GUID(
                folder_id.time_low,
                folder_id.time_mid,
                folder_id.time_hi_version,
                (ctypes.c_ubyte * 8)(*folder_id.bytes[8:]),
            )
            ptr = ctypes.c_wchar_p()
            try:
                hr = ctypes.windll.shell32.SHGetKnownFolderPath(
                    ctypes.byref(guid), 0, None, ctypes.byref(ptr)
                )
                if hr == 0 and ptr.value:
                    candidate = Path(ptr.value)
                    if candidate.is_dir():
                        return candidate
            finally:
                if ptr.value:
                    ctypes.windll.ole32.CoTaskMemFree(ptr)
        except (AttributeError, OSError, ValueError):
            pass

    for fallback in (Path.home() / "Documents", Path.home() / "Dokumente"):
        if fallback.is_dir():
            return fallback
    return Path.home()


DEFAULT_SETTINGS_PATH = get_user_data_dir() / "settings.json"
DEFAULT_DICTS_DIR = get_app_base_dir() / "assets" / "dicts"

# Cache für --version-Prüfungen: {aufgelöster_pfad: funktioniert_bool}
_TOOL_CHECK_CACHE: dict[str, bool] = {}


def _is_working_executable(exe_path: str) -> bool:
    """Prüft einmalig (gecacht), ob eine ausführbare Datei wirklich startet (--version -> Exit 0)."""
    resolved = str(Path(exe_path).resolve()) if Path(exe_path).is_file() else exe_path
    if resolved in _TOOL_CHECK_CACHE:
        return _TOOL_CHECK_CACHE[resolved]

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [exe_path, "--version"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=creationflags,
        )
        ok = proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False

    _TOOL_CHECK_CACHE[resolved] = ok
    return ok


def _iter_tool_candidates(tool_key: str) -> list[str]:
    """Sammelt alle möglichen Fundorte (kompletter PATH + typische Windows-Installationsordner)."""
    exe_names: dict[str, list[str]] = {
        "pandoc": ["pandoc.exe", "pandoc"] if os.name == "nt" else ["pandoc"],
        "typst": ["typst.exe", "typst"] if os.name == "nt" else ["typst"],
        "latex": (
            ["xelatex.exe", "lualatex.exe", "pdflatex.exe"]
            if os.name == "nt"
            else ["xelatex", "lualatex", "pdflatex"]
        ),
    }

    found: list[str] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        if p.is_file():
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                found.append(str(p))

    # 1. Alle Ordner im System-PATH der Reihe nach prüfen (nicht nach dem 1. Treffer abbrechen!)
    path_dirs = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d.strip()]
    for name in exe_names.get(tool_key, []):
        for folder in path_dirs:
            _add(Path(folder) / name)

    # 2. Typische Windows-Standardpfade als Fallback (z. B. nach frischer Installation)
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        if tool_key == "pandoc":
            for extra in (
                Path(local_app) / "Pandoc" / "pandoc.exe" if local_app else None,
                Path(prog_files) / "Pandoc" / "pandoc.exe",
            ):
                if extra is not None:
                    _add(extra)
        elif tool_key == "typst" and local_app:
            _add(Path(local_app) / "Typst" / "typst.exe")

    return found


def detect_tool_path(tool_key: str) -> str:
    """Sucht externe Programme (Pandoc, Typst, LaTeX) und überspringt defekte Shims."""
    for candidate in _iter_tool_candidates(tool_key):
        if _is_working_executable(candidate):
            return candidate
    return ""


def is_tool_available(path_str: str) -> bool:
    """Prüft, ob ein konfigurierter Programmpfad existiert und tatsächlich ausführbar ist."""
    cleaned = (path_str or "").strip()
    if not cleaned:
        return False
    p = Path(cleaned)
    if p.is_file():
        return _is_working_executable(str(p))
    which_hit = shutil.which(cleaned)
    if which_hit:
        return _is_working_executable(which_hit)
    return False


def get_dict_dirs() -> list[Path]:
    """
    Liefert alle Suchordner für Hunspell-Wörterbücher (.dic/.aff):
    zuerst das Benutzerverzeichnis (%APPDATA%\\KochmaschinePY\\dicts),
    danach assets/dicts im Programmverzeichnis (Nuitka- & Portable-sicher).
    """
    candidates = [get_user_data_dir() / "dicts", DEFAULT_DICTS_DIR]
    dirs: list[Path] = []
    seen: set[str] = set()
    for folder in candidates:
        key = _norm_path_key(str(folder))
        if key not in seen:
            seen.add(key)
            dirs.append(folder)
    return dirs


def list_installed_dicts(dicts_dir: Path | None = None) -> list[str]:
    """Listet alle vorhandenen Hunspell-Wörterbücher (.dic + .aff) aus Benutzer- und App-Ordner auf."""
    folders = [dicts_dir] if dicts_dir is not None else get_dict_dirs()
    found: set[str] = set()
    for folder in folders:
        if not folder.exists():
            continue
        for dic_file in folder.glob("*.dic"):
            if dic_file.with_suffix(".aff").exists():
                found.add(dic_file.stem)
    return sorted(found)


def _norm_path_key(path_str: str) -> str:
    """Normalisiert einen Pfad für dublettenfreie Vergleiche (unter Windows case-insensitive)."""
    try:
        resolved = str(Path(path_str).resolve())
    except OSError:
        resolved = str(path_str)
    return resolved.lower() if os.name == "nt" else resolved


@dataclass
class AppSettings:
    """Globale Programmeinstellungen (gespeichert in settings.json)."""

    ui_language: str = "de"
    default_project_language: str = "de"
    theme: str = "papier"
    show_menubar: bool = True
    recipes_dir: str = ""
    tool_paths: dict[str, str] = field(
        default_factory=lambda: {
            "pandoc": "",
            "typst": "",
            "latex": "",
        }
    )
    language_dicts: dict[str, str] = field(
        default_factory=lambda: {
            "de": "de_DE",
            "en": "en_US",
            "fr": "fr_FR",
            "la": IGNORE_DICT_TOKEN,
        }
    )
    normseite: dict[str, int] = field(
        default_factory=lambda: {
            "chars_per_page": 1800,
            "letter_first_page_chars": 1200,
            "letter_follow_page_chars": 1800,
        }
    )
    export_defaults: dict[str, Any] = field(
        default_factory=lambda: dict(DEFAULT_EXPORT_DEFAULTS)
    )
    recent_glyphs: list[str] = field(
        default_factory=lambda: ["ø", "Ø", "æ", "å", "ð", "þ", "∗", "†", "—", "…"]
    )
    recent_files: list[str] = field(default_factory=list)
    recent_projects: list[str] = field(default_factory=list)
    disabled_plugins: list[str] = field(default_factory=list)
    pinned_plugins: list[str] = field(default_factory=list)

    def add_recent_file(self, path: Path | str, limit: int = 5) -> None:
        """Merkt eine zuletzt geöffnete Datei (neueste zuerst, max. `limit` Einträge)."""
        cleaned = str(Path(path).resolve())
        key = _norm_path_key(cleaned)
        updated = [cleaned] + [p for p in self.recent_files if _norm_path_key(p) != key]
        self.recent_files = updated[: max(1, limit)]
        self.save()

    def remove_recent_file(self, path: Path | str) -> None:
        key = _norm_path_key(str(path))
        self.recent_files = [p for p in self.recent_files if _norm_path_key(p) != key]
        self.save()

    def clear_recent_files(self) -> None:
        self.recent_files = []
        self.save()

    def add_recent_project(self, path: Path | str, limit: int = 5) -> None:
        """Merkt einen zuletzt geöffneten Projektordner (neueste zuerst, max. `limit` Einträge)."""
        cleaned = str(Path(path).resolve())
        key = _norm_path_key(cleaned)
        updated = [cleaned] + [p for p in self.recent_projects if _norm_path_key(p) != key]
        self.recent_projects = updated[: max(1, limit)]
        self.save()

    def remove_recent_project(self, path: Path | str) -> None:
        key = _norm_path_key(str(path))
        self.recent_projects = [p for p in self.recent_projects if _norm_path_key(p) != key]
        self.save()

    def clear_recent_projects(self) -> None:
        self.recent_projects = []
        self.save()

    def auto_detect_missing_tools(self, verify_existing: bool = True) -> bool:
        """
        Füllt leere oder defekte Programmpfade automatisch mit funktionierenden Binaries.
        Bei verify_existing=False (Programmstart) werden bestehende Dateipfade ohne Subprozess akzeptiert.
        """
        changed = False
        for key in ("pandoc", "typst", "latex"):
            current = (self.tool_paths.get(key) or "").strip()
            if not verify_existing and current and Path(current).is_file():
                continue
            if not is_tool_available(current):
                detected = detect_tool_path(key)
                if detected and detected != current:
                    self.tool_paths[key] = detected
                    changed = True
        return changed

    def available_tools(self) -> dict[str, bool]:
        """Liefert den Verfügbarkeitsstatus aller Export-/Import-Werkzeuge."""
        return {
            key: is_tool_available(self.tool_paths.get(key, ""))
            for key in ("pandoc", "typst", "latex")
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "ui_language": self.ui_language,
            "default_project_language": self.default_project_language,
            "theme": self.theme,
            "show_menubar": self.show_menubar,
            "recipes_dir": self.recipes_dir,
            "tool_paths": dict(self.tool_paths),
            "language_dicts": dict(self.language_dicts),
            "normseite": dict(self.normseite),
            "export_defaults": normalize_export_defaults(self.export_defaults, partial=False),
            "recent_glyphs": list(self.recent_glyphs),
            "recent_files": list(self.recent_files),
            "recent_projects": list(self.recent_projects),
            "disabled_plugins": list(self.disabled_plugins),
            "pinned_plugins": list(self.pinned_plugins),
        }

    @classmethod
    def load(cls, path: Path | None = None) -> AppSettings:
        target = path or DEFAULT_SETTINGS_PATH
        settings = cls()

        # Einmalige Migration aus altem Projektordner, falls im Benutzerordner noch nichts liegt
        source = target
        migrated = False
        if path is None and not target.exists():
            legacy = get_app_base_dir() / "settings.json"
            if legacy.exists() and legacy.resolve() != target.resolve():
                source = legacy
                migrated = True

        if source.exists():
            try:
                raw = json.loads(source.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    settings.ui_language = str(raw.get("ui_language", settings.ui_language))
                    settings.default_project_language = str(
                        raw.get("default_project_language", settings.default_project_language)
                    )
                    settings.theme = str(raw.get("theme", settings.theme))
                    settings.show_menubar = bool(raw.get("show_menubar", settings.show_menubar))
                    settings.recipes_dir = str(raw.get("recipes_dir", settings.recipes_dir) or "").strip()

                    if isinstance(raw.get("tool_paths"), dict):
                        settings.tool_paths.update(
                            {str(k): str(v) for k, v in raw["tool_paths"].items()}
                        )
                    if isinstance(raw.get("language_dicts"), dict):
                        settings.language_dicts = {
                            str(k).strip().lower(): str(v).strip()
                            for k, v in raw["language_dicts"].items()
                            if str(k).strip()
                        }
                    if isinstance(raw.get("normseite"), dict):
                        for k in ("chars_per_page", "letter_first_page_chars", "letter_follow_page_chars"):
                            if k in raw["normseite"]:
                                settings.normseite[k] = max(200, int(raw["normseite"][k]))
                    if isinstance(raw.get("export_defaults"), dict):
                        settings.export_defaults = normalize_export_defaults(
                            raw["export_defaults"], partial=False
                        )
                    if isinstance(raw.get("recent_glyphs"), list):
                        settings.recent_glyphs = [str(g) for g in raw["recent_glyphs"] if str(g)][:24]
                    if isinstance(raw.get("recent_files"), list):
                        settings.recent_files = [str(p) for p in raw["recent_files"] if str(p).strip()][:5]
                    if isinstance(raw.get("recent_projects"), list):
                        settings.recent_projects = [str(p) for p in raw["recent_projects"] if str(p).strip()][:5]
                    if isinstance(raw.get("disabled_plugins"), list):
                        settings.disabled_plugins = [str(p) for p in raw["disabled_plugins"] if str(p)]
                    if isinstance(raw.get("pinned_plugins"), list):
                        settings.pinned_plugins = [str(p) for p in raw["pinned_plugins"] if str(p)][:4]
            except (OSError, ValueError, TypeError):
                pass

        if settings.auto_detect_missing_tools(verify_existing=False) or not target.exists() or migrated:
            settings.save(target)
        return settings

    def save(self, path: Path | None = None) -> None:
        target = path or DEFAULT_SETTINGS_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
