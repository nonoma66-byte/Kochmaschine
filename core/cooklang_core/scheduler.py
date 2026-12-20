"""Qt-freier Vorwärts-/Rückwärts-Terminrechner für Kurz- & Langzeitrezepte (Spec 002)."""

from __future__ import annotations

import calendar
import re
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from cooklang_core.models import Milestone, Recipe, SchedulePhase, SchedulePlan

UNIT_LABELS_DE: dict[str, tuple[str, str]] = {
    "s": ("Sekunde", "Sekunden"),
    "min": ("Minute", "Minuten"),
    "h": ("Stunde", "Stunden"),
    "d": ("Tag", "Tage"),
    "w": ("Woche", "Wochen"),
    "mo": ("Monat", "Monate"),
    "y": ("Jahr", "Jahre"),
}

UNIT_ALIASES: dict[str, str] = {
    "s": "s",
    "sek": "s",
    "sec": "s",
    "sekunde": "s",
    "sekunden": "s",
    "second": "s",
    "seconds": "s",
    "min": "min",
    "m": "min",
    "minute": "min",
    "minuten": "min",
    "mins": "min",
    "minutes": "min",
    "h": "h",
    "hr": "h",
    "hrs": "h",
    "std": "h",
    "stunde": "h",
    "stunden": "h",
    "hour": "h",
    "hours": "h",
    "d": "d",
    "tag": "d",
    "tage": "d",
    "tagen": "d",
    "day": "d",
    "days": "d",
    "w": "w",
    "wo": "w",
    "woche": "w",
    "wochen": "w",
    "week": "w",
    "weeks": "w",
    "mo": "mo",
    "mon": "mo",
    "monat": "mo",
    "monate": "mo",
    "monaten": "mo",
    "month": "mo",
    "months": "mo",
    "y": "y",
    "j": "y",
    "jahr": "y",
    "jahre": "y",
    "jahren": "y",
    "year": "y",
    "years": "y",
}

_ALL_UNIT_PATTERN = (
    r"Sekunden?|Sek\.?|seconds?|secs?|s|"
    r"Minuten?|Min\.?|minutes?|mins?|m|"
    r"Stunden?|Std\.?|hours?|hrs?|h|"
    r"Tagen?|Tag|days?|d|"
    r"Wochen?|Wo\.?|weeks?|w|"
    r"Monaten?|Mon\.?|months?|mo|"
    r"Jahren?|Jahr|years?|y"
)

_LONG_TERM_UNIT_PATTERN = (
    r"Tagen?|Tag|days?|d|"
    r"Wochen?|Wo\.?|weeks?|w|"
    r"Monaten?|Mon\.?|months?|mo|"
    r"Jahren?|Jahr|years?|y"
)

_RE_ANY_DURATION = re.compile(
    rf"(?<![A-Za-zÄÖÜäöüß])"
    rf"(?P<num1>\d+(?:[.,]\d+)?)"
    rf"(?:\s*[-–]\s*(?P<num2>\d+(?:[.,]\d+)?))?"
    rf"\s*(?P<unit>{_ALL_UNIT_PATTERN})\b\.?",
    re.IGNORECASE,
)

_RE_LONG_TERM_DURATION = re.compile(
    rf"(?:(?P<label>[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß0-9 /&-]{1,40}?)\s*\(\s*)?"
    rf"(?<![A-Za-zÄÖÜäöüß])"
    rf"(?P<num1>\d+(?:[.,]\d+)?)"
    rf"(?:\s*[-–]\s*(?P<num2>\d+(?:[.,]\d+)?))?"
    rf"\s*(?P<unit>{_LONG_TERM_UNIT_PATTERN})(?![A-Za-zÄÖÜäöüß])",
    re.IGNORECASE,
)

_RE_OVERNIGHT = re.compile(r"\b(?:über|ueber)\s+nacht\b", re.IGNORECASE)


def normalize_schedule_unit(raw_unit: str) -> str:
    """Normalisiert deutsche/englische Zeiteinheiten auf `s|min|h|d|w|mo|y`."""
    cleaned = (raw_unit or "").strip().rstrip(".").lower()
    return UNIT_ALIASES.get(cleaned, "")


def format_phase_duration_german(amount: float, unit: str) -> str:
    """Formatiert eine Etappendauer benutzerfreundlich auf Deutsch (z. B. `8 Wochen`, `45 Minuten`)."""
    canon = normalize_schedule_unit(unit) or unit
    singular, plural = UNIT_LABELS_DE.get(canon, (canon, canon))
    if abs(amount - round(amount)) < 1e-9:
        num_txt = str(round(amount))
        word = singular if abs(amount - 1.0) < 1e-9 else plural
    else:
        num_txt = f"{amount:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        word = plural
    return f"{num_txt} {word}".strip()


def _parse_float_token(raw: str) -> float | None:
    try:
        return float(raw.strip().replace(",", "."))
    except ValueError:
        return None


def _phase_approx_minutes(amount: float, unit: str) -> float:
    canon = normalize_schedule_unit(unit)
    factors = {
        "s": 1.0 / 60.0,
        "min": 1.0,
        "h": 60.0,
        "d": 1440.0,
        "w": 7.0 * 1440.0,
        "mo": 30.0 * 1440.0,
        "y": 365.0 * 1440.0,
    }
    return max(0.0, float(amount)) * factors.get(canon, 0.0)


def parse_duration_text(text: str) -> tuple[float, str] | None:
    """Parst eine Zeitangabe wie `8 Wochen`, `1 Std. 30 Min.`, `45 min`, `6-8 Wochen` oder `über Nacht`."""
    raw = (text or "").strip()
    if not raw:
        return None

    if _RE_OVERNIGHT.search(raw):
        return (12.0, "h")

    matches: list[tuple[float, str]] = []
    for m in _RE_ANY_DURATION.finditer(raw):
        unit = normalize_schedule_unit(m.group("unit"))
        if not unit:
            continue
        # Bei Bereichen wie "6-8 Wochen" konservativ die Obergrenze nehmen
        val_str = m.group("num2") or m.group("num1")
        val = _parse_float_token(val_str)
        if val is None or val <= 0:
            continue
        matches.append((val, unit))

    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]

    # Zusammengesetzte Angaben (z. B. "1 Std. 30 Min." oder "2 Tage 12 Stunden") summieren
    units = [u for _, u in matches]
    if all(u in ("s", "min", "h") for u in units):
        total_min = sum(_phase_approx_minutes(a, u) for a, u in matches)
        if total_min >= 60 and abs(total_min % 60) < 1e-6:
            return (total_min / 60.0, "h")
        return (round(total_min, 2), "min")

    if all(u in ("d", "w") for u in units):
        total_days = sum(a * (7.0 if u == "w" else 1.0) for a, u in matches)
        if total_days >= 7 and abs(total_days % 7) < 1e-6:
            return (total_days / 7.0, "w")
        return (round(total_days, 2), "d")

    # Gemischt (z. B. "1 Monat 2 Wochen"): in Tage umrechnen
    total_days = sum(_phase_approx_minutes(a, u) / 1440.0 for a, u in matches)
    return (round(total_days, 2), "d")


def _add_calendar_months(dt: datetime, months: int) -> datetime:
    """Verschiebt ein `datetime` um ganzzahlige Kalendermonate (mit Monatsende-Klemmung)."""
    total_months = (dt.year * 12 + (dt.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    max_day = calendar.monthrange(year, month)[1]
    return dt.replace(year=year, month=month, day=min(dt.day, max_day))


def shift_datetime(dt: datetime, amount: float, unit: str, *, direction: int = 1) -> datetime:
    """Verschiebt `dt` exakt vorwärts (`direction=+1`) oder rückwärts (`direction=-1`)."""
    sign = 1 if direction >= 0 else -1
    qty = max(0.0, float(amount))
    canon = normalize_schedule_unit(unit)

    if canon == "s":
        return dt + timedelta(seconds=sign * qty)
    if canon == "min":
        return dt + timedelta(minutes=sign * qty)
    if canon == "h":
        return dt + timedelta(hours=sign * qty)
    if canon == "d":
        return dt + timedelta(days=sign * qty)
    if canon == "w":
        return dt + timedelta(weeks=sign * qty)
    if canon == "mo":
        whole = int(qty)
        frac = qty - whole
        shifted = _add_calendar_months(dt, sign * whole) if whole else dt
        if frac > 1e-9:
            shifted = shifted + timedelta(days=sign * round(frac * 30.0))
        return shifted
    if canon == "y":
        whole = int(qty)
        frac = qty - whole
        shifted = _add_calendar_months(dt, sign * whole * 12) if whole else dt
        if frac > 1e-9:
            shifted = shifted + timedelta(days=sign * round(frac * 365.0))
        return shifted
    return dt


def is_long_term_schedule(phases: Sequence[SchedulePhase]) -> bool:
    """Prüft, ob ein Ablauf ganztägig (Mehrtages-/Langzeitprojekt) geplant werden sollte."""
    if not phases:
        return False
    for phase in phases:
        if normalize_schedule_unit(phase.unit) in ("d", "w", "mo", "y"):
            return True
    total_minutes = sum(_phase_approx_minutes(p.amount, p.unit) for p in phases)
    return total_minutes >= 24.0 * 60.0


def extract_metadata_phases(recipe: Recipe) -> list[SchedulePhase]:
    """Basis-Fallback: Erzeugt Etappen aus `prep time`, `cook time` und `rest time`."""
    phases: list[SchedulePhase] = []
    for label, raw_val in (
        ("Vorbereitung", recipe.prep_time),
        ("Zubereitung / Garen", recipe.cook_time),
        ("Ruhe- / Reifezeit", recipe.rest_time),
    ):
        parsed = parse_duration_text(raw_val)
        if parsed is not None:
            amount, unit = parsed
            phases.append(SchedulePhase(title=label, amount=amount, unit=unit, source="metadata"))
    return phases


def _clean_phase_title(section_name: str, timer_or_label: str, fallback_index: int) -> str:
    sec = (section_name or "").strip()
    lbl = (timer_or_label or "").strip(" :,-–()")
    if lbl and sec and lbl.lower() != sec.lower():
        if lbl.lower() in sec.lower():
            return sec
        return f"{sec}: {lbl}"
    if lbl:
        return lbl
    if sec:
        return sec
    return f"Etappe {fallback_index}"


def extract_recipe_phases(recipe: Recipe) -> list[SchedulePhase]:
    """Extrahiert Zeit-Etappen aus Rezept-Sektionen (Timer + Langzeit-Text) mit Metadaten-Fallback."""
    phases: list[SchedulePhase] = []

    for sec in recipe.sections:
        sec_name = (sec.name or "").strip()
        for step in sec.steps:
            if step.is_note:
                # `> Hinweis:`-Blöcke (z. B. "Hält sich 6 Monate") sind keine Herstellungs-Etappen
                continue
            step_plain = step.plain_text()
            for tok in step.tokens:
                if tok.type == "timer":
                    unit = normalize_schedule_unit(tok.unit)
                    qty = tok.quantity
                    if qty is None and tok.quantity_text:
                        qty = _parse_float_token(tok.quantity_text)
                    if not unit or qty is None or qty <= 0:
                        continue
                    # 48 h / 72 h sauber als Tage darstellen
                    if unit == "h" and qty >= 24 and abs(qty % 24) < 1e-6:
                        qty = qty / 24.0
                        unit = "d"
                    title = _clean_phase_title(sec_name, tok.name, len(phases) + 1)
                    phases.append(
                        SchedulePhase(
                            title=title,
                            amount=float(qty),
                            unit=unit,
                            notes=step_plain[:160],
                            source="timer",
                        )
                    )
                elif tok.type == "text":
                    raw_text = tok.value or ""
                    found_any_long = False
                    for m in _RE_LONG_TERM_DURATION.finditer(raw_text):
                        unit = normalize_schedule_unit(m.group("unit"))
                        if not unit:
                            continue
                        val_str = m.group("num2") or m.group("num1")
                        qty = _parse_float_token(val_str)
                        if qty is None or qty <= 0:
                            continue
                        found_any_long = True
                        lbl = (m.group("label") or "").strip()
                        # Nur kurze explizite Bezeichner (z. B. aus "Mazeration (8 w)") übernehmen
                        if lbl and len(lbl.split()) > 4:
                            lbl = ""
                        title = _clean_phase_title(sec_name, lbl, len(phases) + 1)
                        phases.append(
                            SchedulePhase(
                                title=title,
                                amount=float(qty),
                                unit=unit,
                                notes=step_plain[:160],
                                source="text",
                            )
                        )
                    if not found_any_long and _RE_OVERNIGHT.search(raw_text):
                        title = _clean_phase_title(sec_name, "Über Nacht ruhen", len(phases) + 1)
                        phases.append(
                            SchedulePhase(
                                title=title,
                                amount=12.0,
                                unit="h",
                                notes=step_plain[:160],
                                source="text",
                            )
                        )

    if phases:
        return phases
    return extract_metadata_phases(recipe)


def _normalize_anchor(anchor: datetime | date | None, *, all_day: bool, now_ref: datetime) -> datetime:
    if anchor is None:
        base = now_ref
    elif isinstance(anchor, datetime):
        base = anchor.replace(tzinfo=None)
    else:
        base = datetime.combine(anchor, time(0, 0) if all_day else now_ref.time().replace(second=0, microsecond=0))

    if all_day:
        return datetime.combine(base.date(), time(0, 0))
    return base.replace(second=0, microsecond=0)


def _format_dt_de(dt: datetime, *, all_day: bool) -> str:
    if all_day:
        return dt.strftime("%d.%m.%Y")
    return dt.strftime("%d.%m.%Y %H:%M")


def build_schedule_plan(
    recipe_or_title: Recipe | str,
    *,
    phases: Sequence[SchedulePhase] | None = None,
    mode: str = "forward",
    anchor: datetime | date | None = None,
    shopping_lead_days: int = 3,
    all_day: bool | None = None,
    now: datetime | None = None,
    recipe_ref: str = "",
    reminder_minutes_before: int | None = None,
) -> SchedulePlan:
    """Berechnet einen Vorwärts- oder Rückwärts-Terminplan inkl. Meilensteinen & Warnungen."""
    if isinstance(recipe_or_title, Recipe):
        title = recipe_or_title.title or "Rezept"
        eff_phases = list(phases) if phases is not None else extract_recipe_phases(recipe_or_title)
        eff_ref = recipe_ref or (recipe_or_title.path.name if recipe_or_title.path else "")
    else:
        title = (recipe_or_title or "Rezept").strip() or "Rezept"
        eff_phases = list(phases or [])
        eff_ref = recipe_ref

    eff_mode = "backward" if str(mode).strip().lower() == "backward" else "forward"
    eff_all_day = is_long_term_schedule(eff_phases) if all_day is None else bool(all_day)
    lead_days = max(0, int(shopping_lead_days))
    now_ref = (now or datetime.now()).replace(tzinfo=None, second=0, microsecond=0)
    anchor_dt = _normalize_anchor(anchor, all_day=eff_all_day, now_ref=now_ref)

    default_rem = (12 * 60) if eff_all_day else 15
    step_rem = default_rem if reminder_minutes_before is None else max(0, int(reminder_minutes_before))

    milestones: list[Milestone] = []

    if not eff_phases:
        start_at = anchor_dt
        finish_at = anchor_dt
        if lead_days > 0:
            shop_dt = datetime.combine(start_at.date() - timedelta(days=lead_days), time(0, 0))
            milestones.append(
                Milestone(
                    title="Einkauf & Zutaten besorgen",
                    at=shop_dt,
                    all_day=True,
                    kind="shopping",
                    notes=f"Zutaten für {title} rechtzeitig besorgen ({lead_days} Tage Vorlauf).",
                    reminder_minutes_before=12 * 60,
                )
            )
        milestones.append(
            Milestone(
                title=f"Zubereitung: {title}",
                at=start_at,
                all_day=eff_all_day,
                kind="finish",
                reminder_minutes_before=step_rem,
            )
        )
    else:
        # Zeitpunkte für den Beginn jeder Etappe + das Fertig-Datum berechnen
        phase_starts: list[datetime] = []
        if eff_mode == "forward":
            cursor = anchor_dt
            for phase in eff_phases:
                phase_starts.append(cursor)
                cursor = shift_datetime(cursor, phase.amount, phase.unit, direction=+1)
            start_at = phase_starts[0]
            finish_at = cursor
        else:
            # Bei Ganztages-Projekten ab 23:59:59 rückwärts rechnen, damit kurze Vorbereitungszeiten
            # (< 24 h, z. B. 15 min) am selben Kalendertag bleiben (symmetrisch zu 00:00 vorwärts).
            cursor = (
                datetime.combine(anchor_dt.date(), time(23, 59, 59))
                if eff_all_day
                else anchor_dt
            )
            reversed_starts: list[datetime] = []
            for phase in reversed(eff_phases):
                cursor = shift_datetime(cursor, phase.amount, phase.unit, direction=-1)
                reversed_starts.append(cursor)
            phase_starts = list(reversed(reversed_starts))
            start_at = phase_starts[0]
            finish_at = anchor_dt

        if eff_all_day:
            phase_starts = [datetime.combine(dt.date(), time(0, 0)) for dt in phase_starts]
            start_at = phase_starts[0]
            finish_at = datetime.combine(finish_at.date(), time(0, 0))

        if lead_days > 0:
            shop_dt = datetime.combine(start_at.date() - timedelta(days=lead_days), time(0, 0))
            milestones.append(
                Milestone(
                    title="Einkauf & Zutaten besorgen",
                    at=shop_dt,
                    all_day=True,
                    kind="shopping",
                    notes=f"Zutaten für {title} besorgen ({lead_days} Tage vor Start).",
                    reminder_minutes_before=12 * 60,
                )
            )

        for idx, (phase, p_start) in enumerate(zip(eff_phases, phase_starts, strict=True)):
            dur_str = format_phase_duration_german(phase.amount, phase.unit)
            m_title = f"Start: {phase.title}" if idx == 0 else phase.title
            note_parts = [f"Dauer: {dur_str}"]
            if phase.notes:
                note_parts.append(phase.notes)
            milestones.append(
                Milestone(
                    title=m_title,
                    at=p_start,
                    all_day=eff_all_day,
                    kind="start" if idx == 0 else "step",
                    notes=" — ".join(note_parts),
                    reminder_minutes_before=step_rem,
                )
            )

        milestones.append(
            Milestone(
                title=f"Fertig: {title}",
                at=finish_at,
                all_day=eff_all_day,
                kind="finish",
                notes=f"{title} ist bereit.",
                reminder_minutes_before=step_rem,
            )
        )

    # Vergangenheits-Check bei Rückwärts-Planung
    starts_in_past = False
    past_warning = ""
    alternative_finish_at: datetime | None = None

    if eff_mode == "backward" and start_at is not None:
        in_past = (start_at.date() < now_ref.date()) if eff_all_day else (start_at < now_ref)
        if in_past:
            starts_in_past = True
            alt_cursor = datetime.combine(now_ref.date(), time(0, 0)) if eff_all_day else now_ref
            for phase in eff_phases:
                alt_cursor = shift_datetime(alt_cursor, phase.amount, phase.unit, direction=+1)
            if eff_all_day:
                alt_cursor = datetime.combine(alt_cursor.date(), time(0, 0))
            alternative_finish_at = alt_cursor
            start_disp = _format_dt_de(start_at, all_day=eff_all_day)
            alt_disp = _format_dt_de(alternative_finish_at, all_day=eff_all_day)
            start_label = "heute" if eff_all_day else "jetzt"
            past_warning = (
                f"Achtung: Der berechnete Start ({start_disp}) liegt in der Vergangenheit. "
                f"Bei Start {start_label} wäre das Projekt am {alt_disp} fertig."
            )

    return SchedulePlan(
        recipe_title=title,
        recipe_ref=eff_ref,
        mode=eff_mode,
        all_day=eff_all_day,
        phases=eff_phases,
        start_at=start_at,
        finish_at=finish_at,
        milestones=milestones,
        shopping_lead_days=lead_days,
        starts_in_past=starts_in_past,
        past_warning=past_warning,
        alternative_finish_at=alternative_finish_at,
    )
