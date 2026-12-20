"""Qt-freier HTTP-Fetcher für Rezept-URLs & optionalen Titelbild-Download (Spec 004).

Nutzt ausschließlich die Python-Standardbibliothek (`urllib`) sowie `cooklang_core.media`
für EXIF-korrigierte, skalierte Ablage als `Rezeptname.jpg`.
"""

from __future__ import annotations

import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from cooklang_core.media import import_recipe_image

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; Kochmaschine/0.1; +https://github.com/nonoma66-byte/Kochmaschine)"
)
_RE_META_CHARSET = re.compile(
    rb"<meta[^>]+charset=[\"']?\s*([A-Za-z0-9._-]+)",
    re.IGNORECASE,
)


class FetchError(RuntimeError):
    """Fehler beim opt-in Netzwerkabruf eines Web-Rezepts oder Titelbildes."""


def _validate_http_url(url: str) -> str:
    clean = (url or "").strip()
    if not clean:
        raise FetchError("Bitte eine gültige http://- oder https://-URL eingeben.")
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise FetchError(
            f"Ungültige URL „{clean}“. Unterstützt werden ausschließlich http:// und https://."
        )
    return clean


def _read_limited(resp: Any, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise FetchError(f"Antwort überschreitet das Sicherheitslimit ({max_bytes // 1_000_000} MB).")
        chunks.append(chunk)
    return b"".join(chunks)


def _decode_html_bytes(raw: bytes, headers: Any) -> str:
    charset = ""
    if headers is not None and hasattr(headers, "get_content_charset"):
        charset = str(headers.get_content_charset() or "").strip()
    if not charset:
        m = _RE_META_CHARSET.search(raw[:4096])
        if m:
            charset = m.group(1).decode("ascii", errors="ignore").strip()
    for enc in (charset, "utf-8", "cp1252", "latin-1"):
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def _open_url(url: str, *, timeout: float, accept: str, opener: Any = None) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": accept,
            "Accept-Language": "de-DE,de;q=0.9,en;q=0.7",
        },
    )
    if opener is not None:
        return opener(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_url_html(
    url: str,
    *,
    timeout: float = 15.0,
    max_bytes: int = 5_000_000,
    opener: Any = None,
) -> tuple[str, str]:
    """Lädt eine Rezept-Webseite (opt-in) und liefert `(html_text, final_url)`."""
    clean_url = _validate_http_url(url)
    try:
        resp = _open_url(
            clean_url,
            timeout=timeout,
            accept="text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            opener=opener,
        )
        with resp:
            raw = _read_limited(resp, max_bytes)
            headers = getattr(resp, "headers", None)
            final_url = str(resp.geturl()) if hasattr(resp, "geturl") else clean_url
    except urllib.error.HTTPError as exc:
        if exc.code in {403, 429, 503}:
            raise FetchError(
                f"HTTP {exc.code} (Bot-Schutz oder Zugriff verweigert). "
                "Bitte den Seitenquelltext oder den Rezepttext im Tab „Zwischenablage / Freitext / HTML“ einfügen."
            ) from exc
        raise FetchError(f"HTTP-Fehler {exc.code} beim Laden von {clean_url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(
            f"Netzwerkfehler beim Laden von {clean_url}: {exc.reason}. "
            "Alternativ kannst du HTML oder Freitext offline im zweiten Tab einfügen."
        ) from exc
    except TimeoutError as exc:
        raise FetchError(f"Zeitüberschreitung beim Laden von {clean_url}.") from exc

    return _decode_html_bytes(raw, headers), final_url


def _guess_image_suffix(image_url: str, content_type: str) -> str:
    ct = (content_type or "").lower()
    if "png" in ct:
        return ".png"
    if "webp" in ct:
        return ".webp"
    if "jpeg" in ct or "jpg" in ct:
        return ".jpg"
    path = urllib.parse.urlparse(image_url).path.lower()
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        if path.endswith(ext):
            return ext
    return ".jpg"


def download_cover_image(
    image_url: str,
    target_cook_path: Path | str,
    *,
    timeout: float = 15.0,
    max_bytes: int = 15_000_000,
    max_size: int = 1600,
    opener: Any = None,
) -> Path:
    """Lädt ein Titelbild (opt-in) herunter und legt es skaliert als `Rezeptname.jpg` ab."""
    clean_url = _validate_http_url(image_url)
    try:
        resp = _open_url(
            clean_url,
            timeout=timeout,
            accept="image/jpeg,image/png,image/webp,image/*;q=0.8",
            opener=opener,
        )
        with resp:
            raw = _read_limited(resp, max_bytes)
            headers = getattr(resp, "headers", None)
            content_type = (
                str(headers.get_content_type())
                if headers is not None and hasattr(headers, "get_content_type")
                else ""
            )
    except urllib.error.HTTPError as exc:
        raise FetchError(f"Titelbild konnte nicht geladen werden (HTTP {exc.code}).") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"Netzwerkfehler beim Titelbild-Download: {exc.reason}") from exc
    except TimeoutError as exc:
        raise FetchError("Zeitüberschreitung beim Titelbild-Download.") from exc

    if not raw:
        raise FetchError("Titelbild-Antwort war leer.")

    suffix = _guess_image_suffix(clean_url, content_type)
    with tempfile.TemporaryDirectory(prefix="kochmaschine_img_") as tmp_dir:
        tmp_file = Path(tmp_dir) / f"cover{suffix}"
        tmp_file.write_bytes(raw)
        try:
            return import_recipe_image(tmp_file, target_cook_path, max_size=max_size)
        except Exception as exc:
            raise FetchError(f"Titelbild konnte nicht verarbeitet werden: {exc}") from exc


__all__ = [
    "DEFAULT_USER_AGENT",
    "FetchError",
    "download_cover_image",
    "fetch_url_html",
]
