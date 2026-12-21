"""Calculo de horario da agenda diaria/semanal do push automatico."""

from __future__ import annotations

from datetime import datetime, time as dtime, timedelta

from .config import AutoSync


def parse_time(value: str) -> dtime:
    """'18:00' -> time(18, 0). Aceita '9:05' e '09:05'."""
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"horario invalido: {value!r} (use HH:MM)")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"horario fora do intervalo: {value!r}")
    return dtime(hour, minute)


def format_time(value: dtime) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def slot_id(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M")


def last_slot_before(auto: AutoSync, now: datetime) -> datetime | None:
    """Slot agendado mais recente que ja passou (<= now), ou None se nunca houve."""
    at = parse_time(auto.time)
    for offset in range(0, 8):
        day = now.date() - timedelta(days=offset)
        if day.weekday() not in auto.days:
            continue
        candidate = datetime.combine(day, at, tzinfo=now.tzinfo)
        if candidate <= now:
            return candidate
    return None


def next_run_after(auto: AutoSync, now: datetime) -> datetime | None:
    """Proximo slot agendado estritamente depois de now, ou None se a agenda esta desligada."""
    if not auto.enabled:
        return None
    at = parse_time(auto.time)
    for offset in range(0, 9):
        day = now.date() + timedelta(days=offset)
        if day.weekday() not in auto.days:
            continue
        candidate = datetime.combine(day, at, tzinfo=now.tzinfo)
        if candidate > now:
            return candidate
    return None


def is_due(auto: AutoSync, now: datetime) -> bool:
    """True quando a agenda esta ligada e existe um slot vencido ainda nao reivindicado."""
    if not auto.enabled:
        return False
    slot = last_slot_before(auto, now)
    if slot is None:
        return False
    return slot_id(slot) != auto.last_slot
