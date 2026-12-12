"""Bildzuordnung, EXIF-korrigierter Import & Umbenennung für `.cook`-Rezepte (100 % Qt-frei).

Konvention (CONSTITUTION.md §3):
- Titelbild: `Rezeptname.<ext>` im selben Ordner wie `Rezeptname.cook`
- Schrittbilder: `Rezeptname.<n>.<ext>` (z. B. `Linseneintopf.1.jpg`, `Linseneintopf.2.jpg`)
- Unterstützte Formate beim Lesen: `.jpg`, `.jpeg`, `.png`, `.webp`
- Normierte Ablage beim Import: `.jpg` (RGB, EXIF-orientiert, max. Kantenlänge konfigurierbar)
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageOps

from cooklang_core.models import RecipeMedia

SUPPORTED_IMAGE_EXTENSIONS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp")
_EXT_PRIORITY = {ext: idx for idx, ext in enumerate(SUPPORTED_IMAGE_EXTENSIONS)}


def find_recipe_images(cook_path: Path | str) -> RecipeMedia:
    """Sucht Titelbild (`Rezeptname.<ext>`) und Schrittbilder (`Rezeptname.<n>.<ext>`) neben der `.cook`-Datei."""
    p = Path(cook_path).resolve()
    folder = p.parent
    stem = p.stem
    if not folder.is_dir():
        return RecipeMedia()

    cover_candidates: list[Path] = []
    step_candidates: dict[int, list[Path]] = {}
    step_pattern = re.compile(rf"^{re.escape(stem)}\.(\d+)$", re.IGNORECASE)

    for child in folder.iterdir():
        if not child.is_file():
            continue
        ext = child.suffix.lower()
        if ext not in _EXT_PRIORITY:
            continue
        if child.stem.lower() == stem.lower():
            cover_candidates.append(child)
            continue
        m = step_pattern.match(child.stem)
        if m:
            step_num = int(m.group(1))
            if step_num >= 1:
                step_candidates.setdefault(step_num, []).append(child)

    def _pick_best(cands: list[Path]) -> Path:
        return min(cands, key=lambda c: (_EXT_PRIORITY.get(c.suffix.lower(), 99), c.name.lower()))

    cover = _pick_best(cover_candidates) if cover_candidates else None
    steps = {idx: _pick_best(cands) for idx, cands in sorted(step_candidates.items())}
    return RecipeMedia(cover=cover, step_images=steps)


def next_step_image_number(cook_path: Path | str) -> int:
    """Bestimmt die nächste freie Schrittbild-Nummer (`Rezeptname.<n>.jpg`)."""
    media = find_recipe_images(cook_path)
    return (max(media.step_images) + 1) if media.step_images else 1


def import_recipe_image(
    source_image: Path | str,
    cook_path: Path | str,
    *,
    step_number: int | None = None,
    max_size: int = 1600,
    quality: int = 88,
) -> Path:
    """Skaliert ein Foto (inkl. EXIF-Drehung) und speichert es normiert als `Rezeptname[.n].jpg`."""
    src = Path(source_image).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Quelldatei nicht gefunden: {src}")
    if step_number is not None and step_number < 1:
        raise ValueError("step_number muss >= 1 sein.")

    cook = Path(cook_path).resolve()
    cook.parent.mkdir(parents=True, exist_ok=True)
    target_name = f"{cook.stem}.{step_number}.jpg" if step_number is not None else f"{cook.stem}.jpg"
    target = cook.parent / target_name

    with Image.open(src) as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        if img.mode not in ("RGB", "L"):
            # Transparenz sauber auf hellem Hintergrund ausblenden
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            img = bg
        elif img.mode == "L":
            img = img.convert("RGB")

        if max_size > 0 and max(img.size) > max_size:
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)

        img.save(target, format="JPEG", quality=max(40, min(98, int(quality))), optimize=True)

    return target


def rename_recipe_media(old_cook_path: Path | str, new_cook_path: Path | str) -> list[tuple[Path, Path]]:
    """Verschiebt/benennt alle zugehörigen Bilder mit, wenn eine `.cook`-Datei verschoben/umbenannt wird."""
    old_cook = Path(old_cook_path).resolve()
    new_cook = Path(new_cook_path).resolve()
    media = find_recipe_images(old_cook)
    moved: list[tuple[Path, Path]] = []

    new_cook.parent.mkdir(parents=True, exist_ok=True)
    if media.cover is not None and media.cover.exists():
        dst = new_cook.parent / f"{new_cook.stem}{media.cover.suffix.lower()}"
        if dst != media.cover:
            media.cover.rename(dst)
            moved.append((media.cover, dst))

    for step_num, src in sorted(media.step_images.items()):
        if src.exists():
            dst = new_cook.parent / f"{new_cook.stem}.{step_num}{src.suffix.lower()}"
            if dst != src:
                src.rename(dst)
                moved.append((src, dst))

    return moved
