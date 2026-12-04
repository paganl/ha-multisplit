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
* **Past target** -- the share of heating time spent with the room already
  above the temperature it was being heated to: heat it did not need. Some
  is by design, so compare rooms rather than expecting zero.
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

from core.report import analyse, notes, when  # noqa: E402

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
