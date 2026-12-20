"""Aktive Küchen-Ansätze (`batches.toml`) & Küchen-Radar-Ereignissammler (100 % Qt-frei, Spec 002).

Speichert Ansätze strikt getrennt von `pantry.toml`, damit `pantry.toml` zu 100 % kompatibel
zu CookCLI bleibt. Erst beim expliziten Abschluss-Schritt (`transfer_batch_to_pantry`) wird
ein fertiger Ansatz als regulärer Artikel in `pantry.toml` übernommen.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Sequence
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import tomli_w

from cooklang_core.menu import load_menu
from cooklang_core.models import (
    Batch,
    CalendarEvent,
    Milestone,
    PantryItem,
    SchedulePlan,
)
from cooklang_core.pantry import load_pantry, save_pantry
from cooklang_core.parser import format_quantity, parse_quantity

BATCHES_FILENAME = "batches.toml"


def _slugify(text: str) -> str:
    low = (text or "ansatz").strip().lower()
    replacements = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
    for src, dst in replacements.items():
        low = low.replace(src, dst)
    slug = re.sub(r"[^a-z0-9]+", "-", low).strip("-")
    return slug or "ansatz"


def _parse_iso_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_iso_datetime(raw: Any, *, all_day: bool) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=None)
    if isinstance(raw, date):
        return datetime.combine(raw, time(0, 0))
    text = str(raw).strip()
    if not text:
        return None
    try:
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            return datetime.combine(date.fromisoformat(text), time(0, 0))
        dt = datetime.fromisoformat(text)
        return datetime.combine(dt.date(), time(0, 0)) if all_day else dt.replace(tzinfo=None)
    except ValueError:
        return None


def parse_batches_toml(text: str) -> list[Batch]:
    """Parst eine `batches.toml`-Datei in eine Liste von `Batch`-Objekten."""
    raw = tomllib.loads((text or "").lstrip("\ufeff")) if (text or "").strip() else {}
    entries = raw.get("batches", [])
    if not isinstance(entries, list):
        return []

    out: list[Batch] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        batch_id = str(item.get("id", "")).strip()
        title = str(item.get("title", "")).strip() or batch_id or "Ansatz"
        recipe = str(item.get("recipe", "")).strip()
        if not batch_id:
            batch_id = _slugify(title)

        all_day_default = bool(item.get("all_day", True))
        milestones: list[Milestone] = []
        raw_ms = item.get("milestones", [])
        if isinstance(raw_ms, list):
            for m in raw_ms:
                if not isinstance(m, dict):
                    continue
                m_all_day = bool(m.get("all_day", all_day_default))
                dt = _parse_iso_datetime(m.get("at"), all_day=m_all_day)
                if dt is None:
                    continue
                rem_raw = m.get("reminder_minutes_before")
                rem = int(rem_raw) if isinstance(rem_raw, (int, float)) else None
                milestones.append(
                    Milestone(
                        title=str(m.get("title", "")).strip() or "Meilenstein",
                        at=dt,
                        all_day=m_all_day,
                        kind=str(m.get("kind", "step")).strip() or "step",
                        notes=str(m.get("notes", "")).strip(),
                        done=bool(m.get("done", False)),
                        reminder_minutes_before=rem,
                    )
                )

        out.append(
            Batch(
                id=batch_id,
                recipe=recipe,
                title=title,
                started=_parse_iso_date(item.get("started")),
                target_date=_parse_iso_date(item.get("target_date")),
                all_day=all_day_default,
                milestones=milestones,
                notes=str(item.get("notes", "")).strip(),
                status=str(item.get("status", "active")).strip() or "active",
            )
        )
    return out


def load_batches(path: Path | str) -> list[Batch]:
    """Lädt `batches.toml` (gibt eine leere Liste zurück, wenn die Datei noch nicht existiert)."""
    p = Path(path).resolve()
    if not p.is_file():
        return []
    return parse_batches_toml(p.read_text(encoding="utf-8"))


def dump_batches_toml(batches: Sequence[Batch]) -> str:
    """Serialisiert aktive/abgeschlossene Ansätze als menschenlesbares TOML."""
    if not batches:
        return ""
    payload_list: list[dict[str, Any]] = []
    for b in batches:
        entry: dict[str, Any] = {
            "id": b.id,
            "recipe": b.recipe,
            "title": b.title,
            "all_day": bool(b.all_day),
            "status": b.status or "active",
        }
        if b.started is not None:
            entry["started"] = b.started.isoformat()
        if b.target_date is not None:
            entry["target_date"] = b.target_date.isoformat()
        if b.notes:
            entry["notes"] = b.notes

        ms_list: list[dict[str, Any]] = []
        for m in b.milestones:
            m_dict: dict[str, Any] = {
                "title": m.title,
                "at": m.at.date().isoformat() if m.all_day else m.at.strftime("%Y-%m-%dT%H:%M"),
                "all_day": bool(m.all_day),
                "kind": m.kind or "step",
                "done": bool(m.done),
            }
            if m.notes:
                m_dict["notes"] = m.notes
            if m.reminder_minutes_before is not None:
                m_dict["reminder_minutes_before"] = int(m.reminder_minutes_before)
            ms_list.append(m_dict)
        if ms_list:
            entry["milestones"] = ms_list
        payload_list.append(entry)

    return tomli_w.dumps({"batches": payload_list})


def save_batches(batches: Sequence[Batch], path: Path | str) -> Path:
    """Speichert `batches.toml` als UTF-8."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump_batches_toml(batches), encoding="utf-8")
    return target


def create_batch_from_plan(
    plan: SchedulePlan,
    *,
    notes: str = "",
    batch_id: str = "",
    existing_ids: Sequence[str] = (),
) -> Batch:
    """Wandelt einen berechneten `SchedulePlan` in ein speicherbares `Batch`-Objekt um."""
    start_d = plan.start_at.date() if plan.start_at is not None else date.today()
    target_d = plan.finish_at.date() if plan.finish_at is not None else start_d

    if batch_id.strip():
        chosen_id = batch_id.strip()
    else:
        base = f"{start_d.isoformat()}-{_slugify(plan.recipe_title)}"
        chosen_id = base
        taken = set(existing_ids)
        suffix = 2
        while chosen_id in taken:
            chosen_id = f"{base}-{suffix}"
            suffix += 1

    return Batch(
        id=chosen_id,
        recipe=plan.recipe_ref or plan.recipe_title,
        title=plan.recipe_title,
        started=start_d,
        target_date=target_d,
        all_day=plan.all_day,
        milestones=list(plan.milestones),
        notes=(notes or "").strip(),
        status="active",
    )


def upsert_batch(batches_path: Path | str, batch: Batch) -> list[Batch]:
    """Fügt einen Ansatz in `batches.toml` ein oder aktualisiert ihn anhand seiner `id`."""
    p = Path(batches_path).resolve()
    batches = load_batches(p)
    replaced = False
    for idx, existing in enumerate(batches):
        if existing.id == batch.id:
            batches[idx] = batch
            replaced = True
            break
    if not replaced:
        batches.append(batch)
    save_batches(batches, p)
    return batches


def remove_batch(batches_path: Path | str, batch_id: str) -> list[Batch]:
    """Entfernt einen Ansatz anhand seiner `id` aus `batches.toml`."""
    p = Path(batches_path).resolve()
    batches = [b for b in load_batches(p) if b.id != batch_id]
    save_batches(batches, p)
    return batches


def transfer_batch_to_pantry(
    batch: Batch,
    pantry_path: Path | str,
    *,
    location: str = "pantry",
    quantity_text: str = "1",
    unit: str = "Ansatz",
    expire: date | None = None,
    bought: date | None = None,
    batches_path: Path | str | None = None,
) -> PantryItem:
    """Übernimmt einen fertigen Ansatz als regulären Vorrat in `pantry.toml` (CookCLI-kompatibel)."""
    p_path = Path(pantry_path).resolve()
    pantry = load_pantry(p_path)
    loc = (location or "pantry").strip() or "pantry"
    qty = parse_quantity(quantity_text)
    qty_str = format_quantity(qty) if qty is not None else (quantity_text or "").strip()

    item = PantryItem(
        name=batch.title,
        location=loc,
        quantity=qty,
        quantity_text=qty_str,
        unit=(unit or "").strip(),
        bought=bought or batch.target_date or date.today(),
        expire=expire,
    )

    items = pantry.locations.setdefault(loc, [])
    replaced = False
    for idx, existing in enumerate(items):
        if existing.name.lower() == item.name.lower():
            items[idx] = item
            replaced = True
            break
    if not replaced:
        items.append(item)

    save_pantry(pantry, p_path)
    batch.status = "transferred"
    if batches_path is not None:
        upsert_batch(batches_path, batch)
    return item


def collect_kitchen_events(
    recipes_dir: Path | str,
    *,
    include_menu: bool = True,
    include_pantry: bool = True,
    include_batches: bool = True,
) -> list[CalendarEvent]:
    """Sammelt alle Küchen-Radar-Termine aus `.menu`, `pantry.toml` (`expire`) und `batches.toml`."""
    root = Path(recipes_dir).resolve()
    if not root.is_dir():
        return []

    events: list[CalendarEvent] = []

    # 1. Geplante Gerichte aus `.menu`-Wochenplänen
    if include_menu:
        for menu_file in sorted(root.glob("*.menu")):
            try:
                plan = load_menu(menu_file, base_dir=root)
            except OSError:
                continue
            for day in plan.days:
                d = _parse_iso_date(day.date_iso)
                if d is None:
                    continue
                for entry in day.entries:
                    serv_txt = (
                        f" ({format_quantity(entry.servings)} Port.)"
                        if entry.servings is not None
                        else ""
                    )
                    events.append(
                        CalendarEvent(
                            event_date=d,
                            source="menu",
                            title=f"{entry.recipe_ref}{serv_txt}",
                            subtitle=menu_file.name,
                            all_day=True,
                            kind="meal",
                            ref_path=entry.resolved_path or menu_file,
                        )
                    )

    # 2. Ablaufdaten (`expire`) aus `pantry.toml`
    if include_pantry:
        pantry_file = root / "pantry.toml"
        if pantry_file.is_file():
            try:
                pantry = load_pantry(pantry_file)
            except (OSError, ValueError):
                pantry = None
            if pantry is not None:
                for item in pantry.all_items():
                    if item.expire is None:
                        continue
                    qty_part = f"{item.quantity_text} {item.unit}".strip()
                    sub = f"Vorrat ({item.location})"
                    if qty_part:
                        sub = f"{sub} · {qty_part}"
                    events.append(
                        CalendarEvent(
                            event_date=item.expire,
                            source="pantry",
                            title=f"Ablauf: {item.name}",
                            subtitle=sub,
                            all_day=True,
                            kind="expire",
                            ref_path=pantry_file,
                        )
                    )

    # 3. Meilensteine & Fertig-Daten aus aktiven Ansätzen in `batches.toml`
    if include_batches:
        batches_file = root / BATCHES_FILENAME
        if batches_file.is_file():
            try:
                batches = load_batches(batches_file)
            except (OSError, ValueError):
                batches = []
            for batch in batches:
                if batch.status == "archived":
                    continue
                recipe_path = (root / batch.recipe).resolve() if batch.recipe else None
                if recipe_path is not None and not recipe_path.is_file():
                    recipe_path = None
                if batch.milestones:
                    for ms in batch.milestones:
                        m_title = (
                            ms.title
                            if batch.title.lower() in ms.title.lower()
                            else f"{batch.title}: {ms.title}"
                        )
                        events.append(
                            CalendarEvent(
                                event_date=ms.at.date(),
                                source="batch",
                                title=m_title,
                                subtitle=ms.notes or f"Ansatz ({batch.status})",
                                at=ms.at,
                                all_day=ms.all_day,
                                kind=ms.kind,
                                ref_path=recipe_path,
                                batch_id=batch.id,
                                done=ms.done,
                            )
                        )
                elif batch.target_date is not None:
                    events.append(
                        CalendarEvent(
                            event_date=batch.target_date,
                            source="batch",
                            title=f"Fertig: {batch.title}",
                            subtitle=batch.notes or f"Ansatz ({batch.status})",
                            all_day=True,
                            kind="finish",
                            ref_path=recipe_path,
                            batch_id=batch.id,
                        )
                    )

    events.sort(
        key=lambda ev: (
            ev.event_date,
            0 if ev.all_day else 1,
            ev.at.time() if (ev.at is not None and not ev.all_day) else time(0, 0),
            ev.source,
            ev.title.lower(),
        )
    )
    return events
