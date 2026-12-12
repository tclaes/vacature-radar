"""Bepalen welk tijdvak een run moet verwerken."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from .config import Config, Slot
from .state import State


@dataclass(frozen=True)
class Selection:
    slot: Slot | None
    reason: str


def slot_for_hour(config: Config, hour: int) -> Slot:
    for slot in config.settings.slots:
        if slot.start_hour <= hour <= slot.end_hour:
            return slot
    return config.settings.slots[0] if hour < config.settings.slots[0].start_hour else config.settings.slots[-1]


def select_slot(
    state: State,
    config: Config,
    now: datetime,
    *,
    requested: int | None = None,
    force: bool = False,
) -> Selection:
    """Kiest het eerste nog niet verwerkte tijdvak dat al begonnen is."""
    day = now.date().isoformat()
    by_id = {slot.id: slot for slot in config.settings.slots}

    if requested is not None:
        if requested not in by_id:
            return Selection(None, f"Onbekend tijdvak {requested}")
        slot = by_id[requested]
        if not force and state.slot_done(day, slot.id):
            return Selection(None, f"Tijdvak {slot.id} ({slot.label}) is vandaag al verwerkt")
        return Selection(slot, f"Tijdvak {slot.id} ({slot.label}) handmatig gekozen")

    if force:
        slot = slot_for_hour(config, now.hour)
        return Selection(slot, f"Tijdvak {slot.id} ({slot.label}) geforceerd")

    for slot in config.settings.slots:
        if now.hour >= slot.start_hour and not state.slot_done(day, slot.id):
            return Selection(slot, f"Tijdvak {slot.id} ({slot.label}) wordt ingehaald")
    return Selection(None, "Alle tijdvakken van vandaag zijn al verwerkt")
