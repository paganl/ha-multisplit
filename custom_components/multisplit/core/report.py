"""What the telemetry says about each room.

For whoever runs the system, not for the people in the rooms: one summary
per room on how well it was kept, what that took, and how well it holds
heat. Behind both the ``multisplit.room_report`` service and
``tools/room_report.py``, so the two cannot disagree.

What a summary holds:

* ``in_band_percent`` -- the share of the time the room was inside the
  comfort band it had been asked for, give or take a tolerance.
* ``heating_percent`` -- the share of the time its unit was heating. Between
  two rooms asked for the same thing in the same weather, the one that needs
  more of this is the one that loses more.
* ``warm_up_per_hour`` -- degrees per hour gained while heating.
* ``cool_down_per_hour``, ``cool_down_per_degree``, ``time_constant_hours``
  -- how fast the room loses heat while its unit is off and its window shut;
  see ``core.cooldown``, which does the arithmetic. ``resting_hours`` is how
  much time stands behind them.
* ``past_target_percent`` -- the share of heating time spent with the room
  already above the temperature it was being heated to, by more than the
  tolerance: heat the room did not need. Some is by design -- a unit is run
  a little past its target so that it can then rest -- so this is a figure
  to compare between rooms, not one that should be zero.
* ``unserved_hours`` -- time the room wanted something its outdoor unit was
  not doing, because another room had the mode.
* ``window_hours`` -- time its window or door sensor read open.

**How time is counted.** The file holds a record when something changed and
a heartbeat otherwise, so each record is taken to hold until the next one.
A gap longer than ``max_gap`` is not counted at all: across it the recorder
was off, or Home Assistant was.

**What the unit was doing** comes from each record's ``unit`` -- the state
the unit was observed in -- which records have carried since 0.8.6. Older
records only have what the plan wanted, which is what happened only if the
plan was being applied; for older records written in shadow mode the unit's
state is unknown and that time is left out of everything that depends on it.

**What it cannot see.** Energy: nothing here knows what a degree cost. Sun
through a window, which reads as a room that holds heat well. And a room
read through its indoor unit's own sensor reads warm while heating and for
a few minutes after, which flatters every figure it has.

Pure: no Home Assistant, no clock, no I/O. Records are plain dicts.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta, timezone

from .cooldown import CoolDown

OFF, HEAT, COOL = "off", "heat", "cool"


def when(record: dict) -> datetime | None:
    try:
        at = datetime.fromisoformat(record["at"])
    except (KeyError, TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def unit_state(record: dict, room: dict) -> str | None:
    """What the room's unit was doing, or None when the record cannot say."""
    if "unit" in room:
        return room["unit"]
    if not record.get("applied"):
        # Before 0.8.6, in shadow mode: the plan is all there is, and the
        # plan is not what happened.
        return None
    return room.get("mode") or OFF


class Room:
    """Everything added up for one room."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.hours = 0.0
        self.judged = 0.0  # hours with both a band and a reading
        self.in_band = 0.0
        self.known = 0.0  # hours the unit's state was known
        self.heating = 0.0
        self.cooling = 0.0
        self.resting = 0.0
        self.warmed = 0.0  # degrees gained while heating
        self.warming = 0.0  # hours that was measured over
        self.past_target = 0.0
        self.unserved = 0.0
        self.window = 0.0
        self.outdoor_sum = 0.0
        self.outdoor_hours = 0.0
        self.cooldown = CoolDown()
        self.sources: set[str] = set()

    def add(self, record: dict, room: dict, following: dict | None, span: float,
            tolerance: float) -> None:
        """One stretch: `room` held for `span` hours, then became `following`."""
        self.hours += span
        measured = room.get("measured")
        trusted = measured is not None and not room.get("stale")
        intent = room.get("intent")
        unit = unit_state(record, room)
        if room.get("source"):
            self.sources.add(str(room["source"]))

        outdoor = record.get("outdoor")
        if outdoor is not None:
            self.outdoor_sum += outdoor * span
            self.outdoor_hours += span

        if trusted and intent and intent[0] is not None and intent[1] is not None:
            self.judged += span
            if intent[0] - tolerance <= measured <= intent[1] + tolerance:
                self.in_band += span

        if room.get("window"):
            self.window += span
        if (room.get("unserved_minutes") or 0) > 0:
            self.unserved += span

        if unit is None:
            return
        self.known += span
        if unit == HEAT:
            self.heating += span
            after = (following or {}).get("measured")
            if trusted and after is not None and not (following or {}).get("stale"):
                self.warmed += after - measured
                self.warming += span
            # Past the temperature it was heating *to* -- the bottom of the
            # band, which is the heating target. Not the top: that is where
            # cooling would start, and a room being heated all but never
            # gets there, so measured against it this was always zero.
            if trusted and intent and intent[0] is not None and measured > intent[0] + tolerance:
                self.past_target += span
        elif unit == COOL:
            self.cooling += span
        elif unit == OFF:
            self.resting += span

    def summary(self) -> dict:
        def share(part: float, whole: float) -> float | None:
            return round(100.0 * part / whole, 1) if whole > 0 else None

        def rounded(value: float | None, digits: int) -> float | None:
            return None if value is None else round(value, digits)

        return {
            "room": self.key,
            "hours": round(self.hours, 1),
            "mean_outdoor": rounded(
                self.outdoor_sum / self.outdoor_hours if self.outdoor_hours else None, 1
            ),
            "in_band_percent": share(self.in_band, self.judged),
            "unit_known_percent": share(self.known, self.hours),
            "heating_percent": share(self.heating, self.known),
            "warm_up_per_hour": rounded(
                self.warmed / self.warming if self.warming > 0 else None, 2
            ),
            "cool_down_per_hour": rounded(self.cooldown.rate, 2),
            "cool_down_per_degree": rounded(self.cooldown.per_degree, 4),
            "time_constant_hours": rounded(self.cooldown.time_constant_hours, 1),
            "resting_hours": round(self.cooldown.hours, 1),
            "past_target_percent": share(self.past_target, self.heating),
            "unserved_hours": round(self.unserved, 1),
            "window_hours": round(self.window, 1),
            "measured_from": sorted(self.sources),
        }


class Report:
    """Records in, one summary per room out.

    Fed one record at a time, in the order they were written, so a file of
    any size can be read through without being held in memory: only the
    previous record is kept.
    """

    def __init__(
        self,
        *,
        max_gap: timedelta,
        tolerance: float | Mapping[str, float],
        since: datetime | None = None,
        until: datetime | None = None,
        only_room: str | None = None,
    ) -> None:
        self._max_gap = max_gap
        self._tolerance = tolerance
        self._since = since
        self._until = until
        self._only_room = only_room
        self._rooms: dict[str, Room] = {}
        self._previous: tuple[datetime, dict] | None = None
        self.records = 0
        self.first: datetime | None = None
        self.last: datetime | None = None

    def _tolerance_for(self, room: str) -> float:
        if isinstance(self._tolerance, Mapping):
            return float(self._tolerance.get(room, 0.0))
        return float(self._tolerance)

    def feed(self, record: dict) -> None:
        """Take the next record. Ones outside the range, or with no readable
        time, or older than the one before, are passed over."""
        at = when(record)
        if at is None:
            return
        if (self._since is not None and at < self._since) or (
            self._until is not None and at >= self._until
        ):
            return
        if self._previous is not None and at < self._previous[0]:
            return

        self.records += 1
        self.first = self.first or at
        self.last = at

        if self._previous is not None:
            before_at, before = self._previous
            gap = at - before_at
            if timedelta(0) < gap <= self._max_gap:
                for key, room in (before.get("rooms") or {}).items():
                    if self._only_room and key != self._only_room:
                        continue
                    self._rooms.setdefault(key, Room(key)).add(
                        before,
                        room,
                        (record.get("rooms") or {}).get(key),
                        gap.total_seconds() / 3600.0,
                        self._tolerance_for(key),
                    )

        # The cool-down estimate takes every record as a sample, and decides
        # for itself which pairs of them make a stretch.
        for key, room in (record.get("rooms") or {}).items():
            if self._only_room and key != self._only_room:
                continue
            measured = room.get("measured")
            self._rooms.setdefault(key, Room(key)).cooldown.observe(
                at,
                measured if not room.get("stale") else None,
                record.get("outdoor"),
                resting=unit_state(record, room) == OFF and not room.get("window"),
                max_gap=self._max_gap,
                half_life=timedelta(0),
            )
        self._previous = (at, record)

    def summaries(self) -> list[dict]:
        """One per room, in the order the rooms first appeared."""
        return [room.summary() for room in self._rooms.values()]


def analyse(
    records: Iterable[dict],
    *,
    max_gap: timedelta,
    tolerance: float | Mapping[str, float],
    since: datetime | None = None,
    until: datetime | None = None,
    only_room: str | None = None,
) -> list[dict]:
    """One summary per room, from records in any order."""
    report = Report(
        max_gap=max_gap, tolerance=tolerance, since=since, until=until, only_room=only_room
    )
    timed = [(at, record) for record in records if (at := when(record)) is not None]
    for _, record in sorted(timed, key=lambda pair: pair[0]):
        report.feed(record)
    return report.summaries()


COOL_DOWN_FIGURES = ("cool_down_per_hour", "cool_down_per_degree", "time_constant_hours")


def withhold_thin(summaries: list[dict], min_hours: float) -> list[dict]:
    """The same summaries, with cool-down figures blanked where too little
    resting time stands behind them to be worth acting on."""
    out = []
    for summary in summaries:
        if summary["resting_hours"] < min_hours:
            summary = {**summary, **{key: None for key in COOL_DOWN_FIGURES}}
        out.append(summary)
    return out


def notes(summaries: list[dict], min_hours: float) -> list[str]:
    out = []
    for summary in summaries:
        room = summary["room"]
        known = summary["unit_known_percent"]
        if known is not None and known < 99.5:
            out.append(
                f"{room}: the unit's state is known for only {known:.0f}% of the time "
                "(older records written in shadow mode); heating, warm-up, cool-down "
                "and past-target cover that part alone."
            )
        if 0 < summary["resting_hours"] < min_hours:
            out.append(
                f"{room}: only {summary['resting_hours']:.1f} h with the unit off and the "
                f"window shut, under the {min_hours:g} h asked for, so no cool-down "
                "figure is shown."
            )
        if summary["resting_hours"] == 0:
            out.append(f"{room}: its unit was never seen off, so there is no cool-down figure.")
        if any("return air" in source for source in summary["measured_from"]):
            out.append(
                f"{room}: read through the indoor unit's own sensor for some or all of "
                "this, which reads warm while heating. Its figures flatter it."
            )
    return out
