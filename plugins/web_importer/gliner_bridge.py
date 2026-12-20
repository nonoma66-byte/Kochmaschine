"""Optionale GLiNER-Brücke mit geteilter Modell-Suchkette, Lazy Loading & Auto-Unload (Spec 004).

100 % Qt-frei und frei von harten ML-Abhängigkeiten:
- Basis-Setup bleibt schlank; ohne GLiNER-Modell oder Runtime fällt die Brücke sauber auf
  `backend="none"` zurück (leere Ergebnisliste ohne Fehler).
- Suchkette (Priorität):
  1. Expliziter Pfad aus den Plugin-Einstellungen (`custom_model_dir`)
  2. Gemeinsamer Ökosystem-Ordner (`%LOCALAPPDATA%\\Maschine\\models\\gliner\\` bzw.
     `$XDG_DATA_HOME/maschine/models/gliner/` / `~/.local/share/maschine/models/gliner/`)
  3. Lesender Fallback auf `SchreibmaschinePY` (`plugin_data/text_core/models/t2_ner`,
     `models/gliner`, Nachbar-Checkout) sowie lokalen HuggingFace-Cache (`models--*gliner*`).
- Striktes Lazy Loading: Modell/Sidecar werden erst bei `predict_entities(...)` gestartet.
- Automatisches Entladen nach Inaktivität über einen Daemon-`threading.Timer`.
"""

from __future__ import annotations

import gc
import importlib.util
import json
import os
import queue
import subprocess
import threading
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cooklang_core.importer import EntitySpan

RECIPE_GLINER_LABELS: tuple[str, ...] = (
    "Zutat",
    "Menge",
    "Einheit",
    "Küchengerät",
    "Zeitangabe",
    "Temperatur",
)

_SUBPROCESS_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_SIDECAR_EXE_NAME = "text-core-sidecar.exe" if os.name == "nt" else "text-core-sidecar"
_ONNX_MODEL_CANDIDATES = (
    "model_int8.onnx",
    "model_quantized.onnx",
    "model.onnx",
    "onnx/model_int8.onnx",
    "onnx/model_quantized.onnx",
    "onnx/model.onnx",
)
_PYTORCH_WEIGHT_CANDIDATES = ("pytorch_model.bin", "model.safetensors")


@dataclass(frozen=True)
class GLiNERDiscovery:
    """Ergebnis der lokalen GLiNER-Modell- und Runtime-Erkennung."""

    available: bool
    model_dir: Path | None
    source: str
    backend: str  # "sidecar" | "python" | "none"
    sidecar_path: Path | None = None
    reason: str = ""


def _has_nonempty_file(folder: Path, candidates: Sequence[str]) -> bool:
    for rel in candidates:
        p = folder / rel
        try:
            if p.is_file() and p.stat().st_size > 0:
                return True
        except OSError:
            continue
    return False


def _detect_model_layout(path: Path) -> str:
    """Erkennt `'onnx'`, `'pytorch'` oder `''` für einen potenziellen GLiNER-Modellordner."""
    if not path.is_dir():
        return ""
    has_config = _has_nonempty_file(path, ("gliner_config.json", "config.json"))
    has_tokenizer = _has_nonempty_file(path, ("tokenizer.json", "tokenizer.model", "spm.model"))
    if has_config and has_tokenizer and _has_nonempty_file(path, _ONNX_MODEL_CANDIDATES):
        return "onnx"
    if _has_nonempty_file(path, ("gliner_config.json",)) and _has_nonempty_file(
        path, _PYTORCH_WEIGHT_CANDIDATES
    ):
        return "pytorch"
    return ""


def is_valid_gliner_model_dir(path: Path) -> bool:
    """True, wenn `path` ein lesbares ONNX- oder PyTorch-GLiNER-Modellverzeichnis ist."""
    return bool(_detect_model_layout(Path(path)))


def _expand_model_candidates(root: Path, label: str) -> list[tuple[Path, str]]:
    """Erweitert einen Suchordner um typische Unterstrukturen (`t2_ner`, HF-`snapshots/*`)."""
    items: list[tuple[Path, str]] = []
    if not root.exists():
        return items
    items.append((root, label))
    for sub in ("t2_ner", "gliner", "gliner_multi-v2.1"):
        cand = root / sub
        if cand.is_dir():
            items.append((cand, f"{label}/{sub}"))
    return items


def _find_huggingface_gliner_dirs(hf_hub_dir: Path) -> list[tuple[Path, str]]:
    results: list[tuple[Path, str]] = []
    if not hf_hub_dir.is_dir():
        return results
    try:
        entries = sorted(hf_hub_dir.iterdir())
    except OSError:
        return results
    for repo_dir in entries:
        if not repo_dir.is_dir():
            continue
        low = repo_dir.name.lower()
        if not (low.startswith("models--") and "gliner" in low):
            continue
        snap_dir = repo_dir / "snapshots"
        if not snap_dir.is_dir():
            continue
        try:
            snaps = sorted(
                (p for p in snap_dir.iterdir() if p.is_dir()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            continue
        for snap in snaps:
            results.append((snap, f"huggingface:{repo_dir.name}"))
    return results


def _shared_ecosystem_roots() -> list[tuple[Path, str]]:
    roots: list[tuple[Path, str]] = []
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            roots.append((Path(local_app) / "Maschine" / "models" / "gliner", "maschine-shared"))
    else:
        xdg = os.environ.get("XDG_DATA_HOME", "").strip()
        base = Path(xdg) if xdg else Path.home() / ".local" / "share"
        roots.append((base / "maschine" / "models" / "gliner", "maschine-shared"))
    return roots


def _schreibmaschine_roots() -> list[tuple[Path, str]]:
    roots: list[tuple[Path, str]] = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "").strip()
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if appdata:
            ap = Path(appdata)
            roots.append((ap / "SchreibmaschinePY" / "plugin_data" / "text_core" / "models" / "t2_ner", "schreibmaschine-text-core"))
            roots.append((ap / "SchreibmaschinePY" / "models" / "gliner", "schreibmaschine-models"))
        if local_app:
            lp = Path(local_app)
            roots.append((lp / "SchreibmaschinePY" / "models" / "gliner", "schreibmaschine-local"))
    else:
        xdg_cfg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        cfg_base = Path(xdg_cfg) if xdg_cfg else Path.home() / ".config"
        roots.append((cfg_base / "SchreibmaschinePY" / "plugin_data" / "text_core" / "models" / "t2_ner", "schreibmaschine-text-core"))
        xdg_data = os.environ.get("XDG_DATA_HOME", "").strip()
        data_base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"
        roots.append((data_base / "SchreibmaschinePY" / "models" / "gliner", "schreibmaschine-local"))

    # Nachbar-Checkout (Entwickler-Umgebung)
    repo_parent = Path(__file__).resolve().parents[3]
    sibling_sm = repo_parent / "Schreibmaschine"
    if sibling_sm.is_dir():
        roots.append((sibling_sm / "plugin_data" / "text_core" / "models" / "t2_ner", "schreibmaschine-sibling"))
        roots.append((sibling_sm / "models" / "gliner", "schreibmaschine-sibling"))
    return roots


def _hf_hub_roots() -> list[Path]:
    roots: list[Path] = []
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        roots.append(Path(hf_home) / "hub")
    hf_hub_cache = os.environ.get("HUGGINGFACE_HUB_CACHE", "").strip()
    if hf_hub_cache:
        roots.append(Path(hf_hub_cache))
    roots.append(Path.home() / ".cache" / "huggingface" / "hub")
    return roots


def _find_sidecar_executable(
    custom_sidecar_path: str = "",
    *,
    extra_roots: Iterable[Path] = (),
) -> Path | None:
    candidates: list[Path] = []
    if custom_sidecar_path.strip():
        candidates.append(Path(custom_sidecar_path.strip()))

    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        appdata = os.environ.get("APPDATA", "").strip()
        if local_app:
            candidates.append(Path(local_app) / "Maschine" / "bin" / _SIDECAR_EXE_NAME)
        if appdata:
            candidates.append(
                Path(appdata) / "SchreibmaschinePY" / "plugin_data" / "text_core" / "bin" / _SIDECAR_EXE_NAME
            )
    else:
        xdg = os.environ.get("XDG_DATA_HOME", "").strip()
        data_base = Path(xdg) if xdg else Path.home() / ".local" / "share"
        candidates.append(data_base / "maschine" / "bin" / _SIDECAR_EXE_NAME)
        xdg_cfg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        cfg_base = Path(xdg_cfg) if xdg_cfg else Path.home() / ".config"
        candidates.append(
            cfg_base / "SchreibmaschinePY" / "plugin_data" / "text_core" / "bin" / _SIDECAR_EXE_NAME
        )

    for root in extra_roots:
        r = Path(root)
        candidates.append(r / _SIDECAR_EXE_NAME)
        candidates.append(r / "bin" / _SIDECAR_EXE_NAME)

    repo_parent = Path(__file__).resolve().parents[3]
    for profile in ("release", "debug"):
        candidates.append(
            repo_parent / "Schreibmaschine" / "rust" / "text-core" / "target" / profile / _SIDECAR_EXE_NAME
        )

    for cand in candidates:
        try:
            if cand.is_file():
                return cand.resolve()
        except OSError:
            continue
    return None


def _python_gliner_installed() -> bool:
    try:
        return importlib.util.find_spec("gliner") is not None
    except (ImportError, ValueError):
        return False


def discover_gliner_model(
    *,
    custom_model_dir: str = "",
    custom_sidecar_path: str = "",
    extra_search_roots: Iterable[Path] = (),
) -> GLiNERDiscovery:
    """Sucht ohne Nebenwirkungen nach einem lokal installierten, geteilten GLiNER-Modell."""
    candidates: list[tuple[Path, str]] = []

    # 1. Expliziter Pfad aus Plugin-Einstellungen
    if custom_model_dir.strip():
        candidates.extend(_expand_model_candidates(Path(custom_model_dir.strip()), "custom"))

    # 2. Gemeinsamer Ökosystem-Ordner
    for root, label in _shared_ecosystem_roots():
        candidates.extend(_expand_model_candidates(root, label))

    # Optionale zusätzliche Suchpfade (z. B. für Tests / Benutzer-Hooks)
    for extra in extra_search_roots:
        candidates.extend(_expand_model_candidates(Path(extra), "extra"))

    # 3. SchreibmaschinePY & lokaler HuggingFace-Cache (lesender Fallback)
    for root, label in _schreibmaschine_roots():
        candidates.extend(_expand_model_candidates(root, label))
    for hf_hub in _hf_hub_roots():
        candidates.extend(_find_huggingface_gliner_dirs(hf_hub))

    sidecar = _find_sidecar_executable(custom_sidecar_path, extra_roots=extra_search_roots)
    has_py_gliner = _python_gliner_installed()

    seen: set[Path] = set()
    found_onnx_without_sidecar: tuple[Path, str] | None = None
    found_pt_without_pkg: tuple[Path, str] | None = None

    for cand, source in candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)

        layout = _detect_model_layout(resolved)
        if not layout:
            continue
        if layout == "onnx":
            if sidecar is not None:
                return GLiNERDiscovery(
                    available=True,
                    model_dir=resolved,
                    source=source,
                    backend="sidecar",
                    sidecar_path=sidecar,
                    reason=f"ONNX-Modell erkannt ({source}) mit geteiltem Sidecar.",
                )
            if found_onnx_without_sidecar is None:
                found_onnx_without_sidecar = (resolved, source)
        elif layout == "pytorch":
            if has_py_gliner:
                return GLiNERDiscovery(
                    available=True,
                    model_dir=resolved,
                    source=source,
                    backend="python",
                    reason=f"PyTorch-Modell erkannt ({source}) mit Python-Paket `gliner`.",
                )
            if found_pt_without_pkg is None:
                found_pt_without_pkg = (resolved, source)

    if found_onnx_without_sidecar is not None:
        mdir, src = found_onnx_without_sidecar
        return GLiNERDiscovery(
            available=False,
            model_dir=mdir,
            source=src,
            backend="none",
            reason=(
                f"ONNX-Modell gefunden ({mdir.name}), aber `text-core-sidecar` fehlt. "
                "Es wird im Regel-Modus gearbeitet."
            ),
        )
    if found_pt_without_pkg is not None:
        mdir, src = found_pt_without_pkg
        return GLiNERDiscovery(
            available=False,
            model_dir=mdir,
            source=src,
            backend="none",
            reason=(
                f"GLiNER-Modell gefunden ({mdir.name}), aber Python-Paket `gliner` ist nicht installiert. "
                "Es wird im Regel-Modus gearbeitet."
            ),
        )

    return GLiNERDiscovery(
        available=False,
        model_dir=None,
        source="",
        backend="none",
        reason="Kein lokales GLiNER-Modell gefunden — Regel-Modus aktiv.",
    )


class GLiNERBridge:
    """Lazy-Loading-Brücke zu einem geteilten GLiNER-Sidecar oder lokalem Python-`gliner`.

    Lädt niemals beim `__init__`; entlädt Modell und Sidecar automatisch nach Inaktivität.
    """

    def __init__(
        self,
        *,
        custom_model_dir: str = "",
        custom_sidecar_path: str = "",
        idle_unload_seconds: float = 180.0,
        extra_search_roots: Iterable[Path] = (),
    ) -> None:
        self.custom_model_dir = custom_model_dir
        self.custom_sidecar_path = custom_sidecar_path
        self.idle_unload_seconds = max(0.0, float(idle_unload_seconds))
        self.extra_search_roots = tuple(Path(p) for p in extra_search_roots)

        self._lock = threading.RLock()
        self._discovery_cache: GLiNERDiscovery | None = None
        self._proc: subprocess.Popen[str] | None = None
        self._stdout_queue: queue.Queue[str | None] = queue.Queue()
        self._req_id = 0
        self._py_model: Any = None
        self._unload_timer: threading.Timer | None = None

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            sidecar_alive = self._proc is not None and self._proc.poll() is None
            return sidecar_alive or (self._py_model is not None)

    def discover(self, *, force_refresh: bool = False) -> GLiNERDiscovery:
        with self._lock:
            if self._discovery_cache is None or force_refresh:
                self._discovery_cache = discover_gliner_model(
                    custom_model_dir=self.custom_model_dir,
                    custom_sidecar_path=self.custom_sidecar_path,
                    extra_search_roots=self.extra_search_roots,
                )
            return self._discovery_cache

    def configure(
        self,
        *,
        custom_model_dir: str = "",
        custom_sidecar_path: str = "",
        idle_unload_seconds: float | None = None,
    ) -> GLiNERDiscovery:
        with self._lock:
            self.unload()
            self.custom_model_dir = custom_model_dir
            self.custom_sidecar_path = custom_sidecar_path
            if idle_unload_seconds is not None:
                self.idle_unload_seconds = max(0.0, float(idle_unload_seconds))
            return self.discover(force_refresh=True)

    def _schedule_idle_unload(self) -> None:
        if self._unload_timer is not None:
            self._unload_timer.cancel()
            self._unload_timer = None
        if self.idle_unload_seconds <= 0:
            return
        timer = threading.Timer(self.idle_unload_seconds, self.unload)
        timer.daemon = True
        self._unload_timer = timer
        timer.start()

    def _ensure_sidecar_started(self, exe_path: Path) -> bool:
        if self._proc is not None and self._proc.poll() is None:
            return True
        self._stdout_queue = queue.Queue()
        try:
            proc = subprocess.Popen(
                [str(exe_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=_SUBPROCESS_FLAGS,
            )
        except OSError:
            return False

        self._proc = proc
        q = self._stdout_queue

        def _drain() -> None:
            if proc.stdout is None:
                q.put(None)
                return
            try:
                for line in proc.stdout:
                    q.put(line)
            except (OSError, ValueError):
                pass
            finally:
                q.put(None)

        t = threading.Thread(target=_drain, name="gliner-bridge-stdout", daemon=True)
        t.start()
        return True

    def _sidecar_request(
        self,
        exe_path: Path,
        cmd: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float = 60.0,
    ) -> dict[str, Any]:
        if not self._ensure_sidecar_started(exe_path):
            raise RuntimeError("Sidecar konnte nicht gestartet werden.")
        assert self._proc is not None and self._proc.stdin is not None

        self._req_id += 1
        req_id = self._req_id
        msg: dict[str, Any] = {"id": req_id, "cmd": cmd}
        if payload:
            msg.update(payload)

        self._proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self._proc.stdin.flush()

        deadline = time.monotonic() + max(0.5, timeout)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Zeitüberschreitung bei Sidecar-Befehl '{cmd}'.")
            try:
                raw_line = self._stdout_queue.get(timeout=remaining)
            except queue.Empty as exc:
                raise TimeoutError(f"Zeitüberschreitung bei Sidecar-Befehl '{cmd}'.") from exc
            if raw_line is None:
                raise RuntimeError(f"Sidecar wurde unerwartet beendet ({cmd}).")
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                data = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if data.get("id") != req_id:
                continue
            if not data.get("ok", False):
                raise RuntimeError(str(data.get("error") or f"Sidecar-Fehler bei '{cmd}'"))
            return dict(data.get("result") or {})

    def predict_entities(
        self,
        text: str,
        labels: Sequence[str] = RECIPE_GLINER_LABELS,
        *,
        threshold: float = 0.45,
        timeout: float = 60.0,
    ) -> list[EntitySpan]:
        """Extrahiert Zero-Shot-Entitäten (lazy); liefert ohne GLiNER immer `[]`."""
        if not text or not text.strip():
            return []
        eff_labels = [lbl.strip() for lbl in labels if lbl and lbl.strip()]
        if not eff_labels:
            return []

        with self._lock:
            disc = self.discover()
            if not disc.available or disc.model_dir is None:
                return []

            spans: list[EntitySpan] = []
            try:
                if disc.backend == "sidecar" and disc.sidecar_path is not None:
                    res = self._sidecar_request(
                        disc.sidecar_path,
                        "ner",
                        {
                            "model_dir": str(disc.model_dir),
                            "text": text,
                            "labels": eff_labels,
                            "threshold": float(threshold),
                        },
                        timeout=timeout,
                    )
                    for ent in res.get("entities") or []:
                        s = int(ent.get("start", -1))
                        e = int(ent.get("end", -1))
                        if s < 0 or e <= s or e > len(text):
                            continue
                        spans.append(
                            EntitySpan(
                                start=s,
                                end=e,
                                text=str(ent.get("text") or text[s:e]),
                                label=str(ent.get("label") or ""),
                                score=float(ent.get("score", 0.0)),
                            )
                        )
                elif disc.backend == "python":
                    if self._py_model is None:
                        from gliner import GLiNER  # type: ignore[import-not-found]

                        self._py_model = GLiNER.from_pretrained(
                            str(disc.model_dir),
                            local_files_only=True,
                        )
                    raw_ents = self._py_model.predict_entities(
                        text, eff_labels, threshold=float(threshold)
                    )
                    for ent in raw_ents or []:
                        s = int(ent.get("start", -1))
                        e = int(ent.get("end", -1))
                        if s < 0 or e <= s or e > len(text):
                            continue
                        spans.append(
                            EntitySpan(
                                start=s,
                                end=e,
                                text=str(ent.get("text") or text[s:e]),
                                label=str(ent.get("label") or ""),
                                score=float(ent.get("score", 0.0)),
                            )
                        )
            except (ImportError, OSError, RuntimeError, TimeoutError, ValueError):
                # Graceful Fallback: bei Sidecar-/Modell-Fehler sauber entladen und `[]` liefern
                self.unload()
                return []

            self._schedule_idle_unload()
            return spans

    def unload(self) -> None:
        """Entlädt Modell und beendet den Sidecar-Prozess sicher."""
        with self._lock:
            if self._unload_timer is not None:
                self._unload_timer.cancel()
                self._unload_timer = None

            proc = self._proc
            self._proc = None
            if proc is not None:
                try:
                    if proc.poll() is None and proc.stdin is not None:
                        self._req_id += 1
                        proc.stdin.write(json.dumps({"id": self._req_id, "cmd": "unload_models"}) + "\n")
                        self._req_id += 1
                        proc.stdin.write(json.dumps({"id": self._req_id, "cmd": "shutdown"}) + "\n")
                        proc.stdin.flush()
                        proc.stdin.close()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                except OSError:
                    pass

            if self._py_model is not None:
                self._py_model = None
                gc.collect()


__all__ = [
    "RECIPE_GLINER_LABELS",
    "GLiNERBridge",
    "GLiNERDiscovery",
    "discover_gliner_model",
    "is_valid_gliner_model_dir",
]
