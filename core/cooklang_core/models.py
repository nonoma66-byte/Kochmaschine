"""Datenmodelle für `cooklang-core` (100 % Qt-frei, reine Python-Dataclasses)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any


@dataclass
class ParseDiagnostic:
    """Strukturierte Diagnose aus `cooklang-rs` (`cook2json`), Vorverarbeitung oder Hausregel-Linter."""

    severity: str  # "error" | "warning"
    line: int = 1
    col: int = 1
    message: str = ""
    snippet: str = ""
    source: str = "parser"  # "parser" | "normalizer" | "linter"
    section: str = "body"  # "header" | "body"
    field_name: str = ""
    fixable: bool = False


@dataclass
class Nutrition:
    """Flache Nährwerte pro Portion gemäß Hausstandard (CONSTITUTION §3)."""

    calories: str = ""
    protein: str = ""
    carbohydrate: str = ""
    fat: str = ""

    def is_empty(self) -> bool:
        return not any((self.calories, self.protein, self.carbohydrate, self.fat))

    def to_dict(self) -> dict[str, str]:
        out: dict[str, str] = {}
        if self.calories:
            out["calories"] = self.calories
        if self.protein:
            out["protein"] = self.protein
        if self.carbohydrate:
            out["carbohydrate"] = self.carbohydrate
        if self.fat:
            out["fat"] = self.fat
        return out


@dataclass
class Ingredient:
    """Eine geparste (und ggf. skalierte) Zutat aus einem Cooklang-Rezept."""

    name: str
    quantity: float | None = None
    quantity_text: str = ""
    unit: str = ""
    note: str = ""
    fixed: bool = False


@dataclass
class Cookware:
    """Ein geparstes Küchenutensil (`#Topf{}`)."""

    name: str
    quantity: float | None = None
    quantity_text: str = ""
    note: str = ""


@dataclass
class Timer:
    """Ein geparster Küchentimer (`~Köcheln{20%min}`)."""

    name: str = ""
    quantity: float | None = None
    quantity_text: str = ""
    unit: str = ""


@dataclass
class StepToken:
    """Einzelnes Token innerhalb eines Zubereitungsschritts oder Hinweises."""

    type: str  # "text" | "ingredient" | "cookware" | "timer" | "note"
    value: str = ""
    name: str = ""
    quantity: float | None = None
    quantity_text: str = ""
    unit: str = ""
    note: str = ""
    fixed: bool = False


@dataclass
class Step:
    """Ein Zubereitungsschritt oder ein `>`-Hinweisblock."""

    tokens: list[StepToken] = field(default_factory=list)
    is_note: bool = False

    def plain_text(self) -> str:
        """Rendert den Schritt als kompakten Klartext."""
        parts: list[str] = []
        for tok in self.tokens:
            if tok.type in ("text", "note"):
                parts.append(tok.value)
            elif tok.type == "ingredient":
                qty_unit = " ".join(p for p in (tok.quantity_text, tok.unit) if p).strip()
                if qty_unit:
                    parts.append(f"{tok.name} ({qty_unit})")
                else:
                    parts.append(tok.name)
            elif tok.type == "cookware":
                parts.append(tok.name)
            elif tok.type == "timer":
                dur = " ".join(p for p in (tok.quantity_text, tok.unit) if p).strip()
                parts.append(f"{tok.name} ({dur})" if (tok.name and dur) else (dur or tok.name))
        return "".join(parts).strip()


@dataclass
class Section:
    """Eine Cooklang-Sektion (`== Vorbereitung ==`)."""

    name: str = ""
    steps: list[Step] = field(default_factory=list)


@dataclass
class Recipe:
    """Vollständiges, UI-unabhängiges Rezeptmodell aus `cooklang-rs`."""

    title: str
    path: Path | None = None
    author: str = ""
    source: str = ""
    servings: float | None = None
    base_servings: float | None = None
    yield_text: str = ""
    prep_time: str = ""
    cook_time: str = ""
    rest_time: str = ""
    course: str = ""
    tags: list[str] = field(default_factory=list)
    nutrition: Nutrition = field(default_factory=Nutrition)
    metadata: dict[str, Any] = field(default_factory=dict)
    ingredients: list[Ingredient] = field(default_factory=list)
    cookware: list[Cookware] = field(default_factory=list)
    timers: list[Timer] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    diagnostics: list[ParseDiagnostic] = field(default_factory=list)
    long_term_hints: list[str] = field(default_factory=list)
    scale_factor: float = 1.0


@dataclass
class RecipeMedia:
    """Zugeordnete Bilddateien einer `.cook`-Datei (`Rezeptname.jpg`, `Rezeptname.1.jpg`, …)."""

    cover: Path | None = None
    step_images: dict[int, Path] = field(default_factory=dict)

    def all_paths(self) -> list[Path]:
        paths: list[Path] = []
        if self.cover is not None:
            paths.append(self.cover)
        for idx in sorted(self.step_images):
            paths.append(self.step_images[idx])
        return paths


@dataclass
class MenuEntry:
    """Ein geplantes Rezept innerhalb eines Wochenplan-Tages."""

    recipe_ref: str
    servings: float | None = None
    resolved_path: Path | None = None


@dataclass
class MenuDay:
    """Eine Tages-Sektion in einer `.menu`-Datei (z. B. `== Montag (2026-12-07) ==`)."""

    heading: str
    date_iso: str = ""
    entries: list[MenuEntry] = field(default_factory=list)


@dataclass
class MenuPlan:
    """Geparste `.menu`-Wochenplandatei."""

    days: list[MenuDay] = field(default_factory=list)
    path: Path | None = None


@dataclass
class ShoppingItem:
    """Aggregierter Eintrag auf der Einkaufsliste („Wagenkunde“)."""

    name: str
    quantity: float | None = None
    quantity_text: str = ""
    unit: str = ""
    aisle: str = "Sonstiges"
    checked: bool = False
    in_pantry: bool = False
    sources: list[str] = field(default_factory=list)


@dataclass
class PantryItem:
    """Ein Eintrag in `pantry.toml` unter einem Lagerort (`fridge`, `freezer`, `pantry`, `spices`, …)."""

    name: str
    location: str
    quantity: float | None = None
    quantity_text: str = ""
    unit: str = ""
    bought: date | None = None
    expire: date | None = None
    low: float | None = None
    low_unit: str = ""
    low_text: str = ""
    raw_extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Pantry:
    """Vollständiger Bestand einer `pantry.toml`-Datei."""

    locations: dict[str, list[PantryItem]] = field(default_factory=dict)
    path: Path | None = None

    def all_items(self) -> list[PantryItem]:
        out: list[PantryItem] = []
        for items in self.locations.values():
            out.extend(items)
        return out


@dataclass
class PantryMatchResult:
    """Ergebnis des Abgleichs eines Rezepts gegen die Vorratskammer."""

    recipe_title: str
    available: list[Ingredient] = field(default_factory=list)
    missing: list[Ingredient] = field(default_factory=list)

    @property
    def coverage_ratio(self) -> float:
        total = len(self.available) + len(self.missing)
        if total == 0:
            return 1.0
        return len(self.available) / total


@dataclass
class SchedulePhase:
    """Eine editierbare Zeit-Etappe eines Rezepts für den Vorwärts-/Rückwärts-Terminrechner."""

    title: str
    amount: float
    unit: str  # "s" | "min" | "h" | "d" | "w" | "mo" | "y"
    notes: str = ""
    source: str = "manual"  # "timer" | "text" | "metadata" | "manual"


@dataclass
class Milestone:
    """Ein konkret berechneter Termin-Meilenstein (für Kalender, `batches.toml` & `.ics`)."""

    title: str
    at: datetime
    all_day: bool = False
    kind: str = "step"  # "shopping" | "start" | "step" | "finish"
    notes: str = ""
    done: bool = False
    reminder_minutes_before: int | None = None


@dataclass
class SchedulePlan:
    """Vollständiges Ergebnis einer Vorwärts- oder Rückwärts-Terminberechnung."""

    recipe_title: str
    recipe_ref: str = ""
    mode: str = "forward"  # "forward" | "backward"
    all_day: bool = False
    phases: list[SchedulePhase] = field(default_factory=list)
    start_at: datetime | None = None
    finish_at: datetime | None = None
    milestones: list[Milestone] = field(default_factory=list)
    shopping_lead_days: int = 3
    starts_in_past: bool = False
    past_warning: str = ""
    alternative_finish_at: datetime | None = None


@dataclass
class Batch:
    """Ein aktiver oder abgeschlossener Küchen-Ansatz in `Rezepte/batches.toml`."""

    id: str
    recipe: str
    title: str
    started: date | None = None
    target_date: date | None = None
    all_day: bool = True
    milestones: list[Milestone] = field(default_factory=list)
    notes: str = ""
    status: str = "active"  # "active" | "ready" | "transferred" | "archived"


@dataclass
class CalendarEvent:
    """Vereinheitlichter Termin im Küchen-Radar aus `.menu`, `pantry.toml` oder `batches.toml`."""

    event_date: date
    source: str  # "menu" | "pantry" | "batch"
    title: str
    subtitle: str = ""
    at: datetime | None = None
    all_day: bool = True
    kind: str = ""
    ref_path: Path | None = None
    batch_id: str = ""
    done: bool = False
