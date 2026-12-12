from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


class TypstError(RuntimeError):
    """Wird geworfen, wenn Typst nicht gefunden wird oder die Kompilierung fehlschlägt."""


@dataclass(frozen=True)
class TypstResult:
    output_pdf: Path
    warnings: str = ""


def render_typst(
    template: Path,
    output_pdf: Path,
    *,
    inputs: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    typst_bin: str | Path | None = None,
    root_dir: Path | None = None,
    font_paths: list[Path] | None = None,
    cwd: Path | None = None,
) -> TypstResult:
    """Kompiliert eine Typst-Vorlage in ein PDF.

    Unterstützt sowohl klassische Key-Value-Inputs (`inputs`) als auch
    strukturierte JSON-Daten (`data`), die Typst über `json(sys.inputs.data)`
    einlesen kann – sicher innerhalb von `--root`.
    """
    exe = str(typst_bin) if typst_bin else "typst"
    template = Path(template).resolve()
    output_pdf = Path(output_pdf).resolve()
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    root = Path(root_dir).resolve() if root_dir else template.parent
    merged_inputs: dict[str, str] = {
        str(k): str(v) for k, v in (inputs or {}).items()
    }

    temp_json: Path | None = None
    fallback_tmp: tempfile.TemporaryDirectory[str] | None = None
    compile_target = template

    try:
        if data is not None:
            payload = json.dumps(data, ensure_ascii=False)
            try:
                # Bevorzugt: JSON direkt im --root-Ordner ablegen (z. B. tmp_dir vom Exporter)
                fd, tmp_name = tempfile.mkstemp(
                    prefix="_typst_data_", suffix=".json", dir=str(root)
                )
                os.close(fd)
                temp_json = Path(tmp_name)
                temp_json.write_text(payload, encoding="utf-8")
                merged_inputs["data"] = f"/{temp_json.name}"
            except OSError:
                # Fallback, falls root_dir schreibgeschützt ist (z. B. Programme-Ordner)
                fallback_tmp = tempfile.TemporaryDirectory(prefix="schreibmaschine_typst_")
                tmp_root = Path(fallback_tmp.name)
                compile_target = tmp_root / template.name
                shutil.copy2(template, compile_target)
                data_file = tmp_root / "data.json"
                data_file.write_text(payload, encoding="utf-8")
                root = tmp_root
                merged_inputs["data"] = f"/{data_file.name}"

        cmd: list[str] = [exe, "compile", "--root", str(root)]
        for fp in (font_paths or []):
            cmd.extend(["--font-path", str(fp)])
        for key, val in merged_inputs.items():
            cmd.extend(["--input", f"{key}={val}"])
        cmd.extend([str(compile_target), str(output_pdf)])

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd or root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_SUBPROCESS_FLAGS,
            )
        except FileNotFoundError as exc:
            raise TypstError(
                f"Typst wurde nicht gefunden ({exe}). "
                "Bitte Pfad unter Einstellungen → Externe Programme prüfen."
            ) from exc

        stderr = proc.stderr.strip()
        if proc.returncode != 0:
            raise TypstError(stderr or f"Typst-Kompilierung fehlgeschlagen (Code {proc.returncode}).")

        return TypstResult(output_pdf=output_pdf, warnings=stderr)

    finally:
        if temp_json and temp_json.exists():
            try:
                temp_json.unlink()
            except OSError:
                pass
        if fallback_tmp is not None:
            fallback_tmp.cleanup()
          
