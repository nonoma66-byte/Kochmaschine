"""Qt-freie Warenkunde-Wissensschicht für `plugins/taxolang_warenkunde` (Spec 003).

Kapselt:
- Asynchron-geeigneten `~Name` / `~Synonym` / Botanik-Index über `taxolang_engine` (3-Stufen-Fallback)
- Hover-Kurzprofile, `&Konflikt`-Prüfung und `&Ersatz`-Vorschläge
- Nährwert-Assistent (`nutrition_per_100g` + Einheiten-Umrechnung + transparente Auslassungsliste)
- 3-Modi-Tausch-Helfer (Im Rezept ersetzen / Als Variante speichern / Sitzungsbasiert)
- Apotheker-Etiketten-Lookup (inkl. `.spice.jpg`) & bebildertes Djot-Glossar (SchreibmaschinePY)
"""

from __future__ import annotations

import copy
import html
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

try:
    from core import taxolang_engine as _taxo_engine
except ImportError:  # pragma: no cover - isolierter Testlauf ohne desktop auf sys.path
    _taxo_engine = None


_IMAGE_EXTS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp")
_RE_NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
_RE_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)


def normalize_lookup_key(text: str) -> str:
    """Normalisiert Zutaten-, Synonym- und botanische Namen für robustes Matching."""
    cleaned = " ".join((text or "").strip().lower().split())
    cleaned = cleaned.strip(".,;:!?()[]{}\"'")
    return cleaned


def _key_variants(key: str) -> list[str]:
    base = normalize_lookup_key(key)
    if not base:
        return []
    out = [base]
    # Einfache deutsche Singular/Plural-Heuristik für typische Gewürz-/Zutatennamen
    if len(base) > 4 and base.endswith("en"):
        out.append(base[:-2])
        out.append(base[:-1])
    elif len(base) > 3 and base.endswith(("n", "s", "e")):
        out.append(base[:-1])
    return list(dict.fromkeys(k for k in out if k))


def _parse_first_float(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    m = _RE_NUM.search(str(raw))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", "."))
    except ValueError:
        return None


def _find_semantic_image(taxo_path: Path, suffix: str) -> Path | None:
    stem = taxo_path.stem
    parent = taxo_path.parent
    for ext in _IMAGE_EXTS:
        cand = parent / f"{stem}.{suffix}{ext}"
        if cand.is_file():
            return cand.resolve()
    return None


def _extract_plain_nodes(nodes: Sequence[dict[str, Any]]) -> str:
    parts: list[str] = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = n.get("type", "")
        if ntype == "text":
            parts.append(str(n.get("text", "")))
        elif ntype == "alias":
            parts.append(str(n.get("label", "")))
        elif ntype == "entity_ref":
            parts.append(str(n.get("label") or n.get("target") or ""))
        elif ntype == "attribute":
            val = str(n.get("value", ""))
            unit = str(n.get("unit", ""))
            parts.append(f"{val} {unit}".strip())
        elif ntype == "relation":
            parts.append(str(n.get("target", "")))
    return "".join(parts).strip()


@dataclass
class WarenkundeEntry:
    """Strukturierter Warenkunde-Eintrag aus einer geparsten `.taxo`-Datei."""

    card_id: str
    path: Path
    title: str
    kind: str = "botanical"
    botanical: str = ""
    genus: str = ""
    epithet: str = ""
    author: str = ""
    family: str = ""
    origin: str = ""
    aliases: list[tuple[str, str]] = field(default_factory=list)
    traits: dict[str, list[str]] = field(default_factory=dict)
    relations: dict[str, list[str]] = field(default_factory=dict)
    recipe_hints: list[str] = field(default_factory=list)
    nutrition_per_100g: dict[str, float] = field(default_factory=dict)
    media_meta: dict[str, Any] = field(default_factory=dict)
    spice_image: Path | None = None
    default_image: Path | None = None
    label_image: Path | None = None

    def botanical_display(self) -> str:
        """Formatiert `genus + epithet + author` oder fällt auf `botanical` zurück."""
        parts = [p for p in (self.genus, self.epithet, self.author) if p]
        if parts:
            return " ".join(parts)
        return self.botanical

    def primary_part(self) -> str:
        vals = self.traits.get("Pflanzenteil") or self.traits.get("pflanzenteil") or []
        return vals[0] if vals else ""

    def best_label_image(self) -> Path | None:
        return self.spice_image or self.label_image or self.default_image

    def to_label_dict(self) -> dict[str, str]:
        """Kompatibel zu `PrintDialog`'s `warenkunde_service.lookup(name)` (inkl. optionalem `.spice.jpg`)."""
        img = self.best_label_image()
        return {
            "title": self.title,
            "botanical": self.botanical_display(),
            "family": self.family,
            "part": self.primary_part(),
            "image_path": str(img) if img is not None else "",
        }


def entry_from_parsed_taxo(doc: dict[str, Any], *, path: Path) -> WarenkundeEntry:
    """Wandelt ein TaxoLang-v0.2.0-JSON-Dokument in ein `WarenkundeEntry` um."""
    meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
    sections = doc.get("sections") if isinstance(doc.get("sections"), list) else []

    aliases: list[tuple[str, str]] = []
    traits: dict[str, list[str]] = {}
    relations: dict[str, list[str]] = {}
    recipe_hints: list[str] = []

    for sec in sections:
        if not isinstance(sec, dict):
            continue
        for block in sec.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            nodes = block.get("nodes") or []
            if block.get("type") == "note":
                plain = _extract_plain_nodes(nodes)
                if plain:
                    if plain.lower().startswith("rezepthinweis:"):
                        recipe_hints.append(plain.split(":", 1)[1].strip())
                    else:
                        recipe_hints.append(plain)
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                ntype = node.get("type", "")
                if ntype == "alias":
                    lbl = str(node.get("label", "")).strip()
                    kind = str(node.get("kind", "de")).strip() or "de"
                    if lbl:
                        aliases.append((lbl, kind))
                elif ntype == "attribute":
                    key = str(node.get("key", "")).strip()
                    val = str(node.get("value", "")).strip()
                    unit = str(node.get("unit", "")).strip()
                    disp = f"{val} {unit}".strip() if unit else val
                    if key and disp:
                        traits.setdefault(key, []).append(disp)
                elif ntype == "relation":
                    rtype = str(node.get("relation_type", "")).strip()
                    target = str(node.get("target", "")).strip()
                    if rtype and target:
                        bucket = relations.setdefault(rtype, [])
                        if target not in bucket:
                            bucket.append(target)

    # Titel-Bestimmung: bevorzugt ~Name{de}, dann meta.title, dann Dateiname
    de_aliases = [lbl for lbl, q in aliases if q.lower() == "de"]
    title = (
        de_aliases[0]
        if de_aliases
        else str(meta.get("title") or "").strip()
        or (aliases[0][0] if aliases else path.stem.replace("_", " "))
    )

    nut_raw = meta.get("nutrition_per_100g")
    nutrition: dict[str, float] = {}
    if isinstance(nut_raw, dict):
        for k in ("calories", "protein", "carbohydrate", "fat", "fiber", "salt"):
            val = _parse_first_float(nut_raw.get(k))
            if val is not None:
                nutrition[k] = val

    return WarenkundeEntry(
        card_id=path.stem,
        path=path.resolve(),
        title=title,
        kind=str(meta.get("kind") or "botanical").strip(),
        botanical=str(meta.get("botanical") or "").strip(),
        genus=str(meta.get("genus") or "").strip(),
        epithet=str(meta.get("epithet") or "").strip(),
        author=str(meta.get("author") or "").strip(),
        family=str(meta.get("family") or "").strip(),
        origin=str(meta.get("origin") or "").strip(),
        aliases=aliases,
        traits=traits,
        relations=relations,
        recipe_hints=recipe_hints,
        nutrition_per_100g=nutrition,
        media_meta=dict(meta.get("media") or {}) if isinstance(meta.get("media"), dict) else {},
        spice_image=_find_semantic_image(path, "spice"),
        default_image=_find_semantic_image(path, "default"),
        label_image=_find_semantic_image(path, "label"),
    )


class WarenkundeIndex:
    """In-Memory-Suchindex über alle `.taxo`-Warenkunde-Dateien eines Ordners."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir: Path | None = root_dir.resolve() if root_dir else None
        self.entries: list[WarenkundeEntry] = []
        self._by_key: dict[str, WarenkundeEntry] = {}
        self._by_path: dict[Path, WarenkundeEntry] = {}

    def add_entry(self, entry: WarenkundeEntry) -> None:
        self.entries.append(entry)
        self._by_path[entry.path.resolve()] = entry

        exact_keys: list[str] = [
            entry.title,
            entry.card_id,
            entry.card_id.replace("_", " "),
            entry.botanical,
            entry.botanical_display(),
            f"{entry.genus} {entry.epithet}".strip(),
        ]
        exact_keys.extend(lbl for lbl, _q in entry.aliases)

        for raw_k in exact_keys:
            nk = normalize_lookup_key(raw_k)
            if nk:
                self._by_key.setdefault(nk, entry)
        for raw_k in exact_keys:
            for variant in _key_variants(raw_k):
                self._by_key.setdefault(variant, entry)

    @classmethod
    def load_directory(
        cls,
        folder: Path | str,
        *,
        profile_spec: str | Path | None = None,
    ) -> WarenkundeIndex:
        """Lädt und indiziert alle `.taxo`-Dateien im angegebenen Ordner (Thread-sicher)."""
        root = Path(folder).resolve()
        idx = cls(root_dir=root)
        if not root.is_dir():
            return idx

        taxo_files = sorted(root.rglob("*.taxo"))
        if not taxo_files:
            return idx

        parsed_by_path: dict[Path, dict[str, Any]] = {}
        if _taxo_engine is not None:
            for tf in taxo_files:
                try:
                    doc = _taxo_engine.parse_file(
                        tf,
                        profile_spec=profile_spec,
                        allow_python_fallback=True,
                    )
                    parsed_by_path[tf.resolve()] = doc
                except (OSError, RuntimeError, ValueError, TypeError):
                    try:
                        parsed_by_path[tf.resolve()] = _taxo_engine.parse_taxo_text_pure_python(
                            tf.read_text(encoding="utf-8", errors="replace"),
                            path=tf,
                        )
                    except OSError:
                        continue
        else:
            for tf in taxo_files:
                try:
                    parsed_by_path[tf.resolve()] = _fallback_parse_taxo(
                        tf.read_text(encoding="utf-8", errors="replace"), path=tf
                    )
                except OSError:
                    continue

        for tf in taxo_files:
            doc = parsed_by_path.get(tf.resolve())
            if doc is not None:
                idx.add_entry(entry_from_parsed_taxo(doc, path=tf))
        return idx

    def find_entry(self, name: str) -> WarenkundeEntry | None:
        raw = (name or "").strip()
        if not raw:
            return None
        nk = normalize_lookup_key(raw)
        if nk in self._by_key:
            return self._by_key[nk]
        for variant in _key_variants(raw):
            if variant in self._by_key:
                return self._by_key[variant]
        return None

    def lookup(self, name: str) -> dict[str, str]:
        """Liefert Etiketten- & Kurzdaten für `PrintDialog` (`botanical`, `family`, `part`, `image_path`)."""
        entry = self.find_entry(name)
        return entry.to_label_dict() if entry is not None else {}

    def find_substitutes(self, ingredient_name: str) -> list[dict[str, str]]:
        """Liefert alle `&Ersatz`-Alternativen für eine Zutat (aufgelöst auf deutsche Namen, falls bekannt)."""
        entry = self.find_entry(ingredient_name)
        if entry is None:
            return []
        out: list[dict[str, str]] = []
        seen: set[str] = set()
        for target in entry.relations.get("Ersatz", []):
            resolved = self.find_entry(target)
            disp_name = resolved.title if resolved is not None else target
            key = normalize_lookup_key(disp_name)
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "name": disp_name,
                    "raw_target": target,
                    "source_title": entry.title,
                    "botanical": resolved.botanical_display() if resolved else "",
                }
            )
        return out

    def find_conflicts(self, ingredient_names: Sequence[str]) -> list[tuple[str, str, str]]:
        """Prüft alle Zutatenpaare eines Rezepts auf `&Konflikt`-Beziehungen."""
        resolved: list[tuple[str, WarenkundeEntry | None]] = [
            (name, self.find_entry(name)) for name in ingredient_names if (name or "").strip()
        ]
        hits: list[tuple[str, str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()

        for i, (name_a, entry_a) in enumerate(resolved):
            if entry_a is None:
                continue
            conflicts_a = entry_a.relations.get("Konflikt", [])
            if not conflicts_a:
                continue
            conflict_keys: set[str] = set()
            conflict_entries: set[Path] = set()
            for tgt in conflicts_a:
                conflict_keys.update(_key_variants(tgt))
                tgt_entry = self.find_entry(tgt)
                if tgt_entry is not None:
                    conflict_entries.add(tgt_entry.path)

            for j, (name_b, entry_b) in enumerate(resolved):
                if i == j:
                    continue
                matched = (entry_b is not None and entry_b.path in conflict_entries) or any(
                    v in conflict_keys for v in _key_variants(name_b)
                )
                if matched:
                    pair = tuple(sorted((normalize_lookup_key(name_a), normalize_lookup_key(name_b))))
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        hits.append(
                            (
                                name_a,
                                name_b,
                                f"„{entry_a.title}“ steht laut Warenkunde im &Konflikt mit „{name_b}“.",
                            )
                        )
        return hits

    def render_hover_html(self, ingredient_name: str) -> str | None:
        """Erzeugt ein kompaktes Hover-Kurzprofil (HTML) für `register_hover_provider`."""
        entry = self.find_entry(ingredient_name)
        if entry is None:
            return None

        esc = html.escape
        lines: list[str] = []
        bot = entry.botanical_display()
        header = f"<b>{esc(entry.title)}</b>"
        if bot:
            header += f" <i>({esc(bot)})</i>"
        if entry.family:
            header += f" · <span style='opacity:0.8;'>{esc(entry.family)}</span>"
        lines.append(header)

        for trait_key, label in (
            ("Aroma", "Aroma"),
            ("Geschmack", "Geschmack"),
            ("Rauchpunkt", "Rauchpunkt"),
            ("Pflanzenteil", "Teil"),
            ("Dosierung", "Dosierung"),
        ):
            vals = entry.traits.get(trait_key)
            if vals:
                lines.append(f"<b>{label}:</b> {esc(', '.join(vals))}")

        for rel_key, label in (
            ("Bestandteil", "Bestandteile"),
            ("Harmoniert", "Harmoniert"),
            ("Ersatz", "Ersatz"),
            ("Konflikt", "Konflikt"),
        ):
            vals = entry.relations.get(rel_key)
            if vals:
                resolved_names = []
                for v in vals[:5]:
                    r = self.find_entry(v)
                    resolved_names.append(r.title if r is not None else v)
                suffix = " …" if len(vals) > 5 else ""
                lines.append(f"<b>{label}:</b> {esc(', '.join(resolved_names))}{suffix}")

        lines.append("<span style='opacity:0.7;font-size:10.5px;'>Strg+Klick öffnet Warenkunde-Zettel</span>")
        return "<br>".join(lines)


def build_new_taxo_card_text(name: str, *, kind: str = "botanical") -> str:
    """Erzeugt eine vorbefüllte `.taxo`-Vorlage für eine neu anzulegende Zutat."""
    clean = (name or "Neue Zutat").strip()
    return (
        f"---\n"
        f"kind: {kind}\n"
        f"lang: de\n"
        f"---\n\n"
        f"== Charakter & Verwendung ==\n"
        f"~{clean}{{de}} — #Aroma{{}}.\n\n"
        f"== Küche & Kombinatorik ==\n"
        f"Harmoniert mit &Harmoniert{{}}.\n\n"
        f"> Rezepthinweis: \n"
    )


# ----------------------------------------------------------------------
# Nährwert-Assistent (Spec 003 §4)
# ----------------------------------------------------------------------
@dataclass
class NutritionEstimate:
    """Ergebnis des Warenkunde-Nährwert-Assistenten pro Portion."""

    per_serving: dict[str, str]
    servings: float
    included: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)


_UNIT_TO_GRAMS: dict[str, float] = {
    "g": 1.0,
    "gr": 1.0,
    "gramm": 1.0,
    "kg": 1000.0,
    "kilogramm": 1000.0,
    "mg": 0.001,
    "ml": 1.0,
    "l": 1000.0,
    "liter": 1000.0,
    "el": 15.0,
    "esslöffel": 15.0,
    "tl": 5.0,
    "teelöffel": 5.0,
    "prise": 0.5,
    "prisen": 0.5,
    "tasse": 240.0,
    "cup": 240.0,
}

_OIL_UNIT_TO_GRAMS: dict[str, float] = {
    "ml": 0.92,
    "l": 920.0,
    "liter": 920.0,
    "el": 13.5,
    "esslöffel": 13.5,
    "tl": 4.5,
    "teelöffel": 4.5,
}


def convert_to_grams(quantity: float | None, unit: str, *, entry_kind: str = "") -> float | None:
    """Rechnet Masse-/Volumeneinheiten + Standard-Küchenmaße (EL/TL/Prise) in Gramm um."""
    if quantity is None or quantity <= 0:
        return None
    u = (unit or "").strip().rstrip(".").lower()
    if not u:
        return None
    if entry_kind.lower() == "oil" and u in _OIL_UNIT_TO_GRAMS:
        return float(quantity) * _OIL_UNIT_TO_GRAMS[u]
    factor = _UNIT_TO_GRAMS.get(u)
    if factor is None:
        return None
    return float(quantity) * factor


def calculate_recipe_nutrition(
    ingredients: Iterable[Any],
    *,
    servings: float | None,
    index: WarenkundeIndex,
) -> NutritionEstimate:
    """Berechnet flache Nährwerte pro Portion aus `nutrition_per_100g` aller gematchten Zutaten."""
    div = float(servings) if (servings is not None and servings > 0) else 1.0
    totals = {"calories": 0.0, "protein": 0.0, "carbohydrate": 0.0, "fat": 0.0}
    included: list[str] = []
    skipped: list[tuple[str, str]] = []

    for ing in ingredients:
        name = ing.get("name", "") if isinstance(ing, dict) else getattr(ing, "name", "")
        qty = ing.get("quantity") if isinstance(ing, dict) else getattr(ing, "quantity", None)
        unit = ing.get("unit", "") if isinstance(ing, dict) else getattr(ing, "unit", "")
        clean_name = str(name or "").strip()
        if not clean_name:
            continue

        entry = index.find_entry(clean_name)
        if entry is None:
            skipped.append((clean_name, "Kein Warenkunde-Eintrag (.taxo)"))
            continue
        if not entry.nutrition_per_100g:
            skipped.append((clean_name, "Keine nutrition_per_100g-Angaben im Zettel"))
            continue
        if qty is None or qty <= 0:
            skipped.append((clean_name, "Keine numerische Menge angegeben"))
            continue

        grams = convert_to_grams(float(qty), str(unit or ""), entry_kind=entry.kind)
        if grams is None:
            u_disp = str(unit or "(ohne Einheit)")
            skipped.append((clean_name, f"Einheit „{u_disp}“ nicht automatisch in Gramm umrechenbar"))
            continue

        factor = grams / 100.0
        for key in totals:
            totals[key] += entry.nutrition_per_100g.get(key, 0.0) * factor
        included.append(f"{clean_name} ({grams:g} g)")

    per_serving: dict[str, str] = {}
    if included:
        per_serving["calories"] = f"{round(totals['calories'] / div)} kcal"
        per_serving["protein"] = f"{round(totals['protein'] / div, 1):g} g"
        per_serving["carbohydrate"] = f"{round(totals['carbohydrate'] / div, 1):g} g"
        per_serving["fat"] = f"{round(totals['fat'] / div, 1):g} g"

    return NutritionEstimate(
        per_serving=per_serving,
        servings=div,
        included=included,
        skipped=skipped,
    )


# ----------------------------------------------------------------------
# 3-Modi-&Ersatz-Tausch (Spec 003 §3)
# ----------------------------------------------------------------------
_RE_COOK_ING_SPAN = re.compile(
    r"@(?P<name>[A-Za-zÄÖÜäöüß0-9_./\-]+(?:[ \t]+[A-Za-zÄÖÜäöüß0-9_./\-]+)*)"
    r"(?P<braces>\{[^{}\r\n]*\})?"
    r"(?P<note>\([^()\r\n]*\))?"
)


def replace_ingredient_in_cook_source(source: str, old_name: str, new_name: str) -> tuple[str, int]:
    """Modus 1: Ersetzt alle Vorkommen von `@old_name` im Cooklang-Quelltext (CONSTITUTION-konform)."""
    old_key = normalize_lookup_key(old_name)
    target = (new_name or "").strip().lstrip("@")
    if not old_key or not target:
        return source, 0

    # Nur Body ersetzen, Frontmatter unverändert lassen
    m_fm = _RE_FRONTMATTER.match(source)
    fm_prefix = source[: m_fm.end()] if m_fm else ""
    body = source[m_fm.end() :] if m_fm else source

    count = 0
    needs_braces = (" " in target) or any(ch in target for ch in ("-", "/", "."))

    def _sub(match: re.Match[str]) -> str:
        nonlocal count
        raw_name = match.group("name").strip()
        braces = match.group("braces") or ""
        note = match.group("note") or ""
        # Ohne `{}` zählt bei Cooklang nur das erste Wort als Zutat
        eff_name = raw_name if braces else raw_name.split()[0]
        trailing = "" if braces else raw_name[len(eff_name) :]
        if normalize_lookup_key(eff_name) != old_key:
            return match.group(0)
        count += 1
        new_braces = braces or ("{}" if needs_braces else "")
        return f"@{target}{new_braces}{note}{trailing}"

    replaced_body = _RE_COOK_ING_SPAN.sub(_sub, body)
    return fm_prefix + replaced_body, count


def create_variant_recipe_source(
    source: str,
    old_name: str,
    new_name: str,
    *,
    variant_label: str = "Variante",
    extra_tag: str = "",
) -> tuple[str, int]:
    """Modus 2: Erzeugt den Quelltext einer Rezept-Variante inkl. aktualisiertem Titel & einzeiligem `tags:`."""
    replaced, count = replace_ingredient_in_cook_source(source, old_name, new_name)
    m_fm = _RE_FRONTMATTER.match(replaced)
    if not m_fm:
        return replaced, count

    try:
        meta = yaml.safe_load(m_fm.group(1))
    except yaml.YAMLError:
        return replaced, count
    if not isinstance(meta, dict):
        return replaced, count

    meta = dict(meta)
    clean_lbl = (variant_label or "Variante").strip()
    old_title = str(meta.get("title") or "").strip()
    if old_title and f"({clean_lbl})" not in old_title:
        meta["title"] = f"{old_title} ({clean_lbl})"

    tag_add = (extra_tag or "").strip().lower()
    if tag_add:
        existing_tags_raw = meta.get("tags", "")
        if isinstance(existing_tags_raw, list):
            tags = [str(t).strip() for t in existing_tags_raw if str(t).strip()]
        else:
            tags = [t.strip() for t in str(existing_tags_raw or "").split(",") if t.strip()]
        if not any(t.lower() == tag_add for t in tags):
            tags.append(tag_add)
        meta["tags"] = ", ".join(tags)

    fm_lines = ["---"]
    for k, v in meta.items():
        if isinstance(v, (dict, list)):
            dumped = yaml.safe_dump({k: v}, allow_unicode=True, sort_keys=False).strip()
            fm_lines.append(dumped)
        else:
            fm_lines.append(f"{k}: {v}")
    fm_lines.append("---")
    body = replaced[m_fm.end() :]
    return "\n".join(fm_lines) + "\n" + body, count


def save_variant_recipe_file(
    original_path: Path,
    source: str,
    old_name: str,
    new_name: str,
    *,
    variant_label: str = "vegan",
    extra_tag: str = "",
) -> tuple[Path, int]:
    """Speichert eine neue Rezept-Variante (z. B. `Rezeptname (vegan).cook`), ohne das Original anzutasten."""
    clean_lbl = re.sub(r'[\\/:*?"<>|]+', "", (variant_label or "Variante").strip()) or "Variante"
    tag = extra_tag.strip() or clean_lbl.lower()
    new_source, count = create_variant_recipe_source(
        source,
        old_name,
        new_name,
        variant_label=clean_lbl,
        extra_tag=tag,
    )
    base_stem = f"{original_path.stem} ({clean_lbl})"
    target = original_path.with_name(f"{base_stem}{original_path.suffix}")
    idx = 2
    while target.exists():
        target = original_path.with_name(f"{base_stem} {idx}{original_path.suffix}")
        idx += 1
    target.write_text(new_source, encoding="utf-8")
    return target, count


def apply_substitutions_to_recipe(recipe: Any, substitutions: dict[str, str]) -> Any:
    """Modus 3: Wendet sitzungsbasierte `&Ersatz`-Tausche in-memory auf eine Kopie von `Recipe` an."""
    if not substitutions or recipe is None:
        return recipe
    norm_map = {
        normalize_lookup_key(k): v.strip()
        for k, v in substitutions.items()
        if normalize_lookup_key(k) and (v or "").strip()
    }
    if not norm_map:
        return recipe

    cloned = copy.deepcopy(recipe)
    for ing in getattr(cloned, "ingredients", []):
        k = normalize_lookup_key(getattr(ing, "name", ""))
        if k in norm_map:
            ing.name = norm_map[k]
    for sec in getattr(cloned, "sections", []):
        for step in getattr(sec, "steps", []):
            for tok in getattr(step, "tokens", []):
                if getattr(tok, "type", "") == "ingredient":
                    k = normalize_lookup_key(getattr(tok, "name", ""))
                    if k in norm_map:
                        tok.name = norm_map[k]
    return cloned


# ----------------------------------------------------------------------
# Bebildertes Buch-Glossar (SchreibmaschinePY & Kochmaschine)
# ----------------------------------------------------------------------
def render_warenkunde_glossary_djot(
    index: WarenkundeIndex,
    *,
    include_media: bool = True,
    title: str = "Warenkunde-Glossar",
) -> str:
    """Exportiert den Warenkunde-Index als bebildertes Djot-Glossar inkl. `media:`-Bildnachweisen."""
    lines: list[str] = [f"# {title}", ""]
    for entry in sorted(index.entries, key=lambda e: e.title.lower()):
        bot = entry.botanical_display()
        heading = f"## {entry.title}" + (f" (*{bot}*)" if bot else "")
        lines.append(heading)
        lines.append("")

        meta_bits: list[str] = []
        if entry.family:
            meta_bits.append(f"Familie: {entry.family}")
        if entry.origin:
            meta_bits.append(f"Herkunft: {entry.origin}")
        if entry.primary_part():
            meta_bits.append(f"Pflanzenteil: {entry.primary_part()}")
        if meta_bits:
            lines.append(" · ".join(meta_bits))
            lines.append("")

        if include_media:
            img = entry.default_image or entry.spice_image
            if img is not None:
                media_info = entry.media_meta.get("default") or entry.media_meta.get("spice") or {}
                credit_parts = []
                if isinstance(media_info, dict):
                    if media_info.get("author"):
                        credit_parts.append(f"Foto: {media_info['author']}")
                    if media_info.get("license"):
                        credit_parts.append(str(media_info["license"]))
                caption = f"{entry.title} ({', '.join(credit_parts)})" if credit_parts else entry.title
                lines.append(f"![{caption}]({img.name})")
                lines.append("")

        for tkey in ("Aroma", "Geschmack", "Rauchpunkt", "Lagerung", "Dosierung"):
            vals = entry.traits.get(tkey)
            if vals:
                lines.append(f"- **{tkey}:** {', '.join(vals)}")
        for rkey in ("Bestandteil", "Harmoniert", "Ersatz", "Konflikt"):
            vals = entry.relations.get(rkey)
            if vals:
                resolved = [
                    (index.find_entry(v).title if index.find_entry(v) else v) for v in vals
                ]
                lines.append(f"- **{rkey}:** {', '.join(resolved)}")
        if entry.recipe_hints:
            lines.append("")
            for hint in entry.recipe_hints:
                lines.append(f"> Rezepthinweis: {hint}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _fallback_parse_taxo(raw_text: str, *, path: Path) -> dict[str, Any]:
    """Minimaler Fallback, falls `core.taxolang_engine` im isolierten Kontext nicht importierbar ist."""
    text = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n")
    meta: dict[str, Any] = {}
    body = text
    m = _RE_FRONTMATTER.match(text)
    if m:
        try:
            loaded = yaml.safe_load(m.group(1))
            if isinstance(loaded, dict):
                meta = dict(loaded)
        except yaml.YAMLError:
            pass
        body = text[m.end() :]
    nodes: list[dict[str, Any]] = []
    for mm in re.finditer(
        r"~([^{}\r\n]+?)\{([^{}]*)\}|#([A-Za-zÄÖÜäöüß0-9_\-]+)\{([^{}]*)\}|&([A-Za-zÄÖÜäöüß0-9_\-]+)\{([^{}]*)\}",
        body,
    ):
        if mm.group(1):
            nodes.append({"type": "alias", "label": mm.group(1).strip(), "kind": mm.group(2).strip()})
        elif mm.group(3):
            raw_v = mm.group(4).strip()
            if "%" in raw_v:
                v, u = raw_v.split("%", 1)
                nodes.append({"type": "attribute", "key": mm.group(3), "value": v.strip(), "unit": u.strip()})
            else:
                nodes.append({"type": "attribute", "key": mm.group(3), "value": raw_v})
        elif mm.group(5):
            nodes.append({"type": "relation", "relation_type": mm.group(5), "target": mm.group(6).strip()})
    blocks: list[dict[str, Any]] = [{"type": "paragraph", "nodes": nodes}]
    for ln in body.splitlines():
        st = ln.strip()
        if st.startswith(">"):
            blocks.append({"type": "note", "nodes": [{"type": "text", "text": st[1:].strip()}]})
    return {"meta": meta, "sections": [{"title": "", "blocks": blocks}], "path": str(path.resolve())}
