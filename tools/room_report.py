#!/usr/bin/env python3
"""What the telemetry says about each room.

    python3 tools/room_report.py multisplit-telemetry.jsonl
    python3 tools/room_report.py telemetry.jsonl --since 2026-12-01 --room office
    python3 tools/room_report.py telemetry.jsonl --json

For whoever runs the system, not for the people in the rooms: one line per
room on how well it was kept, what that took, and how well it holds heat.
It reads the file and writes nothing.

What it reports, per room:

* **In band** -- the share of the time the room was inside the comfort band
  it had been asked for, give or take ``--tolerance``.
* **Heating** -- the share of the time its unit was heating. Between two
  rooms asked for the same thing in the same weather, the one that needs
  more of this is the one that loses more.
* **Warm-up** -- degrees per hour gained while heating. Low for the weather
  means an undersized unit, a leaky room, or a unit being held back because
  another room on the same outdoor unit is working harder.
* **Cool-down** -- degrees per hour lost while the unit is off and the
  window shut, and the same thing divided by how much warmer than outdoors
  the room was. The second is the one to compare rooms with: the weather has
  been divided out. Its reciprocal, the time constant, is how many hours the
  room takes to lose about two thirds of its lead over outdoors. This is the
  same arithmetic as the ``Cool-down rate`` sensor (``core/cooldown.py``),
  without the fading, since a report already has a start and an end.
* **Past target** -- the share of heating time spent above the top of what
  was asked for: heat the room did not need.
* **Unserved** -- time the room wanted something its outdoor unit was not
  doing, because another room had the mode.
* **Window** -- time its window or door sensor read open.

**How time is counted.** The file holds a record when something changed and
a heartbeat otherwise, so each record is taken to hold until the next one.
A gap longer than ``--max-gap`` is not counted at all: across it the
recorder was off, or Home Assistant was.

**What the unit was doing** comes from each record's ``unit`` -- the state
the unit was observed in -- which records have carried since 0.8.6. Older
records only have what the plan wanted, which is what happened only if the
plan was being applied; for older records written in shadow mode the unit's
state is unknown and that time is left out of everything that depends on it.

**What it cannot see.** Energy: nothing here knows what a degree cost. Sun
through a window, which reads as a room that holds heat well. And a room
read through its indoor unit's own sensor reads warm while heating and for
a few minutes after, which flatters every figure it has -- the report marks
those rooms.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "multisplit"))

from core.cooldown import CoolDown  # noqa: E402

OFF, HEAT, COOL = "off", "heat", "cool"


def read(path: Path) -> list[dict]:
    records = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"  skipped malformed line {number}", file=sys.stderr)
    return records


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
            if trusted and intent and intent[1] is not None and measured > intent[1] + tolerance:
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


def analyse(
    records: list[dict],
    *,
    max_gap: timedelta,
    tolerance: float,
    since: datetime | None = None,
    until: datetime | None = None,
    only_room: str | None = None,
) -> list[dict]:
    """One summary per room, in the order the rooms first appear."""
    timed = sorted(
        ((at, record) for record in records if (at := when(record)) is not None),
        key=lambda pair: pair[0],
    )
    timed = [
        (at, record)
        for at, record in timed
        if (since is None or at >= since) and (until is None or at < until)
    ]

    rooms: dict[str, Room] = {}
    for index, (at, record) in enumerate(timed):
        following_at, following = timed[index + 1] if index + 1 < len(timed) else (None, None)
        gap = following_at - at if following_at else None
        counted = gap is not None and timedelta(0) < gap <= max_gap

        for key, room in (record.get("rooms") or {}).items():
            if only_room and key != only_room:
                continue
            entry = rooms.setdefault(key, Room(key))

            # The cool-down estimate takes every record as a sample, and
            # decides for itself which pairs of them make a stretch.
            measured = room.get("measured")
            entry.cooldown.observe(
                at,
                measured if not room.get("stale") else None,
                record.get("outdoor"),
                resting=unit_state(record, room) == OFF and not room.get("window"),
                max_gap=max_gap,
                half_life=timedelta(0),
            )
            if counted:
                entry.add(
                    record,
                    room,
                    (following.get("rooms") or {}).get(key),
                    gap.total_seconds() / 3600.0,
                    tolerance,
                )

    return [room.summary() for room in rooms.values()]


# --------------------------------------------------------------------------
# Printing
# --------------------------------------------------------------------------

COLUMNS = (
    ("room", "room", "{}"),
    ("hours", "hours", "{:.0f}"),
    ("in_band_percent", "in band", "{:.0f}%"),
    ("heating_percent", "heating", "{:.0f}%"),
    ("warm_up_per_hour", "warm-up", "{:+.2f}°/h"),
    ("cool_down_per_hour", "cool-down", "{:.2f}°/h"),
    ("cool_down_per_degree", "per ° above", "{:.3f}"),
    ("time_constant_hours", "holds for", "{:.0f} h"),
    ("past_target_percent", "past target", "{:.0f}%"),
    ("unserved_hours", "unserved", "{:.1f} h"),
    ("window_hours", "window", "{:.1f} h"),
)


def render(summaries: list[dict], min_hours: float) -> str:
    rows = [[title for _, title, _ in COLUMNS]]
    for summary in summaries:
        thin = summary["resting_hours"] < min_hours
        row = []
        for key, _, shape in COLUMNS:
            value = summary.get(key)
            cooldown = key in ("cool_down_per_hour", "cool_down_per_degree", "time_constant_hours")
            if value is None or (cooldown and thin):
                row.append("–")
            else:
                row.append(shape.format(value))
        rows.append(row)

    widths = [max(len(row[index]) for row in rows) for index in range(len(COLUMNS))]
    lines = []
    for number, row in enumerate(rows):
        cells = [
            cell.ljust(width) if index == 0 else cell.rjust(width)
            for index, (cell, width) in enumerate(zip(row, widths))
        ]
        lines.append("  ".join(cells).rstrip())
        if number == 0:
            lines.append("  ".join("-" * width for width in widths))
    return "\n".join(lines)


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


def _date(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="See the top of this file for what each column means.",
    )
    parser.add_argument("telemetry", type=Path, help="the .jsonl file")
    parser.add_argument("--room", help="restrict to one room")
    parser.add_argument("--since", type=_date, help="from this date or time (UTC unless it says)")
    parser.add_argument("--until", type=_date, help="up to, not including, this date or time")
    parser.add_argument(
        "--max-gap", type=float, default=30.0, metavar="MINUTES",
        help="a gap between records longer than this is not counted (default: 30)",
    )
    parser.add_argument(
        "--tolerance", type=float, default=0.5, metavar="DEGREES",
        help="how far outside its band a room may be and still count as in it (default: 0.5)",
    )
    parser.add_argument(
        "--min-hours", type=float, default=6.0, metavar="HOURS",
        help="resting time needed before a cool-down figure is shown (default: 6)",
    )
    parser.add_argument("--json", action="store_true", help="print the figures as JSON")
    args = parser.parse_args(argv)

    records = read(args.telemetry)
    summaries = analyse(
        records,
        max_gap=timedelta(minutes=args.max_gap),
        tolerance=args.tolerance,
        since=args.since,
        until=args.until,
        only_room=args.room,
    )
    if not summaries:
        print("No rooms in that file and range.", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summaries, indent=2))
        return 0

    times = [at for record in records if (at := when(record)) is not None]
    if times:
        print(f"{len(records)} records, {min(times):%Y-%m-%d %H:%M} to {max(times):%Y-%m-%d %H:%M}")
        print()
    print(render(summaries, args.min_hours))
    remarks = notes(summaries, args.min_hours)
    if remarks:
        print()
        for remark in remarks:
            print(f"* {remark}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
