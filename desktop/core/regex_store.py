"""
Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).

Schlankes Standardbibliothek-Modul für persistente Such-/Ersetzungsmuster
(inkl. $1/$2-Gruppen), direkt wiederverwendbar in SchreibmaschinePY,
Kochmaschine, TaxoLang-Editor und Screenmaschine.

Standard-Ablage:
    get_user_data_dir() / "regex_patterns.json" (automatisch Portable-sicher)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REGEX_STORE_VERSION = 1
REGEX_STORE_FILENAME = "regex_patterns.json"
DEFAULT_MAX_HISTORY = 20

# Übersetzt $0, $1, $2 ... (und $$ -> $) in Pythons \g<...>-Syntax
_DOLLAR_GROUP_RE = re.compile(r"\$(\$|\d+)")


def translate_dollar_replacement(replacement: str) -> str:
    """Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \\1."""

    def _repl(match: re.Match[str]) -> str:
        token = match.group(1)
        if token == "$":
            return "$"
        return rf"\g<{token}>"

    return _DOLLAR_GROUP_RE.sub(_repl, replacement)


def default_regex_store_path() -> Path:
    """Liefert den Portable-sicheren Standardpfad für regex_patterns.json."""
    try:
        from core.settings import get_user_data_dir

        return get_user_data_dir() / REGEX_STORE_FILENAME
    except Exception:
        try:
            from core.settings import APP_NAME
        except Exception:
            APP_NAME = "KochmaschinePY"
        return Path.home() / ".config" / APP_NAME / REGEX_STORE_FILENAME


@dataclass(frozen=True)
class RegexHistoryEntry:
    """Ein automatisch gemerkter Such-/Ersetzungs-Eintrag im Verlauf."""

    find: str
    replace: str = ""
    regex: bool = False
    case_sensitive: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "find": self.find,
            "replace": self.replace,
            "regex": bool(self.regex),
            "case_sensitive": bool(self.case_sensitive),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> RegexHistoryEntry | None:
        if not isinstance(raw, dict):
            return None
        find = str(raw.get("find") or "")
        if not find:
            return None
        return cls(
            find=find,
            replace=str(raw.get("replace") or ""),
            regex=bool(raw.get("regex", False)),
            case_sensitive=bool(raw.get("case_sensitive", False)),
        )


@dataclass(frozen=True)
class RegexFavorite:
    """Ein benannter, dauerhaft gespeicherter Such-/Ersetzungs-Favorit."""

    name: str
    find: str
    replace: str = ""
    description: str = ""
    regex: bool = True
    case_sensitive: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "find": self.find,
            "replace": self.replace,
            "regex": bool(self.regex),
            "case_sensitive": bool(self.case_sensitive),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> RegexFavorite | None:
        if not isinstance(raw, dict):
            return None
        name = str(raw.get("name") or "").strip()
        find = str(raw.get("find") or "")
        if not name or not find:
            return None
        return cls(
            name=name,
            description=str(raw.get("description") or "").strip(),
            find=find,
            replace=str(raw.get("replace") or ""),
            regex=bool(raw.get("regex", True)),
            case_sensitive=bool(raw.get("case_sensitive", False)),
        )


class RegexPatternStore:
    """Verwaltet Suchverlauf (max. 20) und benannte Regex-Favoriten als JSON."""

    def __init__(
        self,
        path: Path | str | None = None,
        *,
        max_history: int = DEFAULT_MAX_HISTORY,
    ) -> None:
        self.path: Path = Path(path) if path is not None else default_regex_store_path()
        self.max_history: int = max(1, int(max_history))
        self.history: list[RegexHistoryEntry] = []
        self.favorites: list[RegexFavorite] = []
        self.load()

    def load(self) -> RegexPatternStore:
        """Lädt Verlauf und Favoriten fehlertolerant von der Platte."""
        self.history = []
        self.favorites = []
        if not self.path.is_file():
            return self
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self
        if not isinstance(raw, dict):
            return self

        raw_hist = raw.get("history")
        if isinstance(raw_hist, list):
            seen_hist: set[tuple[str, str, bool, bool]] = set()
            for item in raw_hist:
                entry = RegexHistoryEntry.from_dict(item)
                if entry is None:
                    continue
                key = (entry.find, entry.replace, entry.regex, entry.case_sensitive)
                if key not in seen_hist:
                    seen_hist.add(key)
                    self.history.append(entry)
                if len(self.history) >= self.max_history:
                    break

        raw_favs = raw.get("favorites")
        if isinstance(raw_favs, list):
            seen_names: set[str] = set()
            for item in raw_favs:
                fav = RegexFavorite.from_dict(item)
                if fav is None:
                    continue
                low = fav.name.lower()
                if low not in seen_names:
                    seen_names.add(low)
                    self.favorites.append(fav)

        return self

    def save(self) -> Path:
        """Schreibt den aktuellen Stand als menschenlesbares UTF-8-JSON."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": REGEX_STORE_VERSION,
            "history": [h.to_dict() for h in self.history[: self.max_history]],
            "favorites": [f.to_dict() for f in self.favorites],
        }
        self.path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return self.path

    # --- Verlauf (max. 20) ---

    def list_history(self) -> list[RegexHistoryEntry]:
        return list(self.history)

    def add_history(
        self,
        find: str,
        replace: str = "",
        *,
        regex: bool = False,
        case_sensitive: bool = False,
    ) -> RegexHistoryEntry | None:
        """Merkt ein Muster ganz oben im Verlauf (dublettenfrei, max. `max_history`)."""
        if not find:
            return None
        entry = RegexHistoryEntry(
            find=find,
            replace=replace,
            regex=bool(regex),
            case_sensitive=bool(case_sensitive),
        )
        self.history = [
            h
            for h in self.history
            if (h.find, h.replace, h.regex, h.case_sensitive)
            != (entry.find, entry.replace, entry.regex, entry.case_sensitive)
        ]
        self.history.insert(0, entry)
        self.history = self.history[: self.max_history]
        self.save()
        return entry

    def clear_history(self) -> None:
        self.history = []
        self.save()

    # --- Benannte Favoriten (CRUD) ---

    def list_favorites(self) -> list[RegexFavorite]:
        return list(self.favorites)

    def get_favorite(self, name: str) -> RegexFavorite | None:
        key = (name or "").strip().lower()
        if not key:
            return None
        for fav in self.favorites:
            if fav.name.lower() == key:
                return fav
        return None

    def upsert_favorite(
        self,
        name: str,
        find: str,
        replace: str = "",
        *,
        description: str = "",
        regex: bool = True,
        case_sensitive: bool = False,
    ) -> RegexFavorite:
        """Legt einen benannten Favoriten an oder aktualisiert einen bestehenden (Name case-insensitive)."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Favoritenname darf nicht leer sein.")
        if not find:
            raise ValueError("Suchmuster darf nicht leer sein.")

        fav = RegexFavorite(
            name=clean_name,
            description=(description or "").strip(),
            find=find,
            replace=replace,
            regex=bool(regex),
            case_sensitive=bool(case_sensitive),
        )
        key = clean_name.lower()
        for idx, existing in enumerate(self.favorites):
            if existing.name.lower() == key:
                self.favorites[idx] = fav
                self.save()
                return fav

        self.favorites.append(fav)
        self.save()
        return fav

    def delete_favorite(self, name: str) -> bool:
        """Löscht einen benannten Favoriten und gibt True zurück, falls er existierte."""
        key = (name or "").strip().lower()
        if not key:
            return False
        before = len(self.favorites)
        self.favorites = [f for f in self.favorites if f.name.lower() != key]
        if len(self.favorites) != before:
            self.save()
            return True
        return False
