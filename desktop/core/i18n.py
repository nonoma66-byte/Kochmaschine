from __future__ import annotations

import json
from pathlib import Path

from core.settings import get_app_base_dir

I18N_DIR = get_app_base_dir() / "assets" / "i18n"


class I18nManager:
    """Schlanke JSON-Übersetzungsverwaltung mit automatischem Fallback auf Deutsch."""

    def __init__(self, i18n_dir: Path | None = None, language: str = "de"):
        self.i18n_dir = i18n_dir or I18N_DIR
        self._catalogs: dict[str, dict[str, str]] = {}
        self._meta: dict[str, str] = {}
        self.language = "de"
        self.reload()
        self.set_language(language)

    def reload(self) -> None:
        self._catalogs.clear()
        self._meta.clear()
        if not self.i18n_dir.exists():
            return
        for json_file in sorted(self.i18n_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    continue
                code = json_file.stem.lower()
                meta = data.get("_meta", {})
                display_name = (
                    str(meta.get("name"))
                    if isinstance(meta, dict) and meta.get("name")
                    else code.upper()
                )
                self._meta[code] = display_name
                self._catalogs[code] = {
                    str(k): str(v) for k, v in data.items() if k != "_meta"
                }
            except (OSError, ValueError):
                continue

    def available_languages(self) -> list[tuple[str, str]]:
        """Gibt [(code, anzeigename), ...] zurück."""
        if not self._meta:
            return [("de", "Deutsch"), ("en", "English")]
        return sorted(self._meta.items(), key=lambda item: item[0])

    def set_language(self, language: str) -> None:
        code = (language or "de").strip().lower()
        if code in self._catalogs:
            self.language = code
        elif "de" in self._catalogs:
            self.language = "de"
        else:
            self.language = code

    def tr(self, key: str, **kwargs) -> str:
        text = (
            self._catalogs.get(self.language, {}).get(key)
            or self._catalogs.get("de", {}).get(key)
            or key
        )
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, ValueError):
                return text
        return text


_manager = I18nManager()


def init_i18n(language: str = "de") -> I18nManager:
    _manager.reload()
    _manager.set_language(language)
    return _manager


def set_language(language: str) -> None:
    _manager.set_language(language)


def available_languages() -> list[tuple[str, str]]:
    return _manager.available_languages()


def tr(key: str, **kwargs) -> str:
    return _manager.tr(key, **kwargs)