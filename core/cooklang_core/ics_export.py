"""Abhängigkeitsfreier RFC-5545-iCalendar-Export (`.ics`) für Termine & Ansätze (Spec 002)."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cooklang_core.models import Batch, Milestone, SchedulePlan

PRODID = "-//Kochmaschine//Terminplaner//DE"


def escape_ics_text(text: str) -> str:
    """Escaped Textwerte gemäß RFC 5545 §3.3.11 (`\\`, `;`, `,`, Zeilenumbrüche)."""
    s = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("\\", "\\\\")
    s = s.replace(";", "\\;")
    s = s.replace(",", "\\,")
    s = s.replace("\n", "\\n")
    return s


def fold_ics_line(line: str, *, max_octets: int = 75) -> str:
    """Faltet eine iCalendar-Zeile exakt auf max. 75 UTF-8-Oktette (RFC 5545 §3.1)."""
    if len(line.encode("utf-8")) <= max_octets:
        return line

    chunks: list[str] = []
    current = ""
    limit = max_octets

    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        if len(current.encode("utf-8")) + ch_bytes > limit:
            chunks.append(current)
            current = " " + ch
            limit = max_octets
        else:
            current += ch
    if current:
        chunks.append(current)
    return "\r\n".join(chunks)


def _format_trigger_duration(minutes_before: int) -> str:
    """Formatiert eine Vorlauf-Erinnerung als negative RFC-5545-Dauer (`-P1D`, `-PT12H`, `-PT15M`)."""
    mins = max(1, int(minutes_before))
    if mins % 1440 == 0:
        return f"-P{mins // 1440}D"
    if mins % 60 == 0:
        return f"-PT{mins // 60}H"
    return f"-PT{mins}M"


def _build_uid(seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
    return f"{digest}@kochmaschine.local"


def _format_utc_stamp(dt: datetime | None) -> str:
    if dt is None:
        utc_dt = datetime.now(UTC)
    elif dt.tzinfo is None:
        utc_dt = dt.replace(tzinfo=UTC)
    else:
        utc_dt = dt.astimezone(UTC)
    return utc_dt.strftime("%Y%m%dT%H%M%SZ")


def _build_summary(recipe_title: str, milestone: Milestone) -> str:
    r_title = (recipe_title or "").strip()
    m_title = (milestone.title or "").strip()
    if not r_title:
        return m_title or "Kochmaschine-Termin"
    if r_title.lower() in m_title.lower():
        return m_title
    return f"{r_title} — {m_title}"


def render_milestones_ics(
    title: str,
    milestones: Sequence[Milestone],
    *,
    recipe_ref: str = "",
    dtstamp: datetime | None = None,
) -> str:
    """Erzeugt eine vollständige, RFC-5545-konforme `.ics`-Datei mit CRLF & 75-Oktett-Folding."""
    stamp = _format_utc_stamp(dtstamp)
    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_ics_text(title or 'Kochmaschine')}",
    ]

    for idx, ms in enumerate(milestones):
        summary = _build_summary(title, ms)
        uid_seed = f"{title}|{recipe_ref}|{idx}|{ms.kind}|{ms.at.isoformat()}|{ms.title}"
        uid = _build_uid(uid_seed)

        desc_parts: list[str] = []
        if ms.notes:
            desc_parts.append(ms.notes)
        if recipe_ref:
            desc_parts.append(f"Rezept: {recipe_ref}")
        description = "\n".join(desc_parts)

        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{uid}")
        lines.append(f"DTSTAMP:{stamp}")

        if ms.all_day:
            start_d = ms.at.date()
            end_d = start_d + timedelta(days=1)
            lines.append(f"DTSTART;VALUE=DATE:{start_d.strftime('%Y%m%d')}")
            lines.append(f"DTEND;VALUE=DATE:{end_d.strftime('%Y%m%d')}")
        else:
            start_dt = ms.at.replace(tzinfo=None, second=0, microsecond=0)
            # Sinnvolle Blocklänge für Uhrzeit-Termine (15 Min. Standard-Impuls)
            end_dt = start_dt + timedelta(minutes=15)
            lines.append(f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}")
            lines.append(f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}")

        lines.append(f"SUMMARY:{escape_ics_text(summary)}")
        if description:
            lines.append(f"DESCRIPTION:{escape_ics_text(description)}")
        lines.append("CATEGORIES:Kochmaschine")

        rem = ms.reminder_minutes_before
        if rem is None:
            rem = (12 * 60) if ms.all_day else 15
        if rem > 0:
            lines.append("BEGIN:VALARM")
            lines.append("ACTION:DISPLAY")
            lines.append(f"DESCRIPTION:{escape_ics_text(f'Erinnerung: {summary}')}")
            lines.append(f"TRIGGER:{_format_trigger_duration(rem)}")
            lines.append("END:VALARM")

        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    folded = [fold_ics_line(ln) for ln in lines]
    return "\r\n".join(folded) + "\r\n"


def render_plan_ics(plan: SchedulePlan, *, dtstamp: datetime | None = None) -> str:
    """Rendert einen `SchedulePlan` als RFC-5545-konformen `.ics`-Text."""
    return render_milestones_ics(
        plan.recipe_title,
        plan.milestones,
        recipe_ref=plan.recipe_ref,
        dtstamp=dtstamp,
    )


def render_batch_ics(batch: Batch, *, dtstamp: datetime | None = None) -> str:
    """Rendert einen aktiven `Batch` als RFC-5545-konformen `.ics`-Text."""
    return render_milestones_ics(
        batch.title,
        batch.milestones,
        recipe_ref=batch.recipe,
        dtstamp=dtstamp,
    )


def export_plan_ics(
    plan: SchedulePlan,
    output_path: Path | str,
    *,
    dtstamp: datetime | None = None,
) -> Path:
    """Schreibt einen `SchedulePlan` als UTF-8-`.ics`-Datei (mit CRLF) auf die Platte."""
    target = Path(output_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    content = render_plan_ics(plan, dtstamp=dtstamp)
    target.write_bytes(content.encode("utf-8"))
    return target
