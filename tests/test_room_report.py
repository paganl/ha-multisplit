"""The per-room report, against telemetry with a known answer."""

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import room_report  # noqa: E402

START = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
STEP = timedelta(minutes=10)
GAP = timedelta(minutes=30)


def _record(at, outdoor=5.0, applied=True, **rooms) -> dict:
    return {"at": at.isoformat(), "outdoor": outdoor, "applied": applied, "rooms": rooms}


def _room(measured, unit="off", *, intent=(20.0, 22.0), with_unit=True, **more) -> dict:
    room = {
        "mode": None if unit == "off" else unit,
        "measured": measured,
        "stale": False,
        "source": "sensor.office",
        "intent": list(intent) if intent else None,
        "unserved_minutes": 0,
        "window": False,
        **more,
    }
    if with_unit:
        room["unit"] = unit
    return room


def _day(tau_office=40.0, tau_bedroom=20.0, **kwargs) -> list[dict]:
    """Six hours heating from 18 to 21, then twelve resting, in two rooms
    that differ only in how fast they lose heat."""
    records = []
    for index in range(6 * 6):
        heated = 18.0 + 3.0 * index / 36
        records.append(_record(
            START + index * STEP,
            office=_room(heated, "heat", **kwargs),
            bedroom=_room(heated, "heat", **kwargs),
        ))
    rest = START + timedelta(hours=6)
    for index in range(12 * 6 + 1):
        hours = index / 6
        records.append(_record(
            rest + index * STEP,
            office=_room(5 + 16 * math.exp(-hours / tau_office), **kwargs),
            bedroom=_room(5 + 16 * math.exp(-hours / tau_bedroom), **kwargs),
        ))
    return records


def _by_room(summaries) -> dict:
    return {summary["room"]: summary for summary in summaries}


def test_a_room_that_loses_heat_twice_as_fast_is_reported_so():
    rooms = _by_room(room_report.analyse(_day(), max_gap=GAP, tolerance=0.5))
    assert rooms["office"]["time_constant_hours"] == pytest.approx(40, rel=0.02)
    assert rooms["bedroom"]["time_constant_hours"] == pytest.approx(20, rel=0.02)
    assert rooms["bedroom"]["cool_down_per_degree"] == pytest.approx(
        2 * rooms["office"]["cool_down_per_degree"], rel=0.03
    )
    assert rooms["bedroom"]["cool_down_per_hour"] > rooms["office"]["cool_down_per_hour"]
    assert rooms["office"]["resting_hours"] == pytest.approx(12, abs=0.1)


def test_the_rest_of_the_line_adds_up():
    office = _by_room(room_report.analyse(_day(), max_gap=GAP, tolerance=0.5))["office"]
    assert office["hours"] == pytest.approx(18, abs=0.1)
    assert office["mean_outdoor"] == 5.0
    assert office["heating_percent"] == pytest.approx(100 * 6 / 18, abs=0.5)
    assert office["warm_up_per_hour"] == pytest.approx(0.5, abs=0.02)
    assert office["unit_known_percent"] == 100.0
    # Heated to 20, and still heating from 20.5 up to 21: the last five of
    # the thirty-six ten-minute stretches.
    assert office["past_target_percent"] == pytest.approx(100 * 5 / 36, abs=0.2)
    assert office["unserved_hours"] == 0
    assert office["window_hours"] == 0
    # Asked for 20-22: below it for most of the climb from 18, in it at the top
    # and until it has cooled back through 19.5.
    assert 30 < office["in_band_percent"] < 50
    assert office["measured_from"] == ["sensor.office"]


def test_time_across_a_gap_is_not_counted():
    records = _day()
    late = [
        {**record, "at": (datetime.fromisoformat(record["at"]) + timedelta(days=2)).isoformat()}
        for record in _day()
    ]
    office = _by_room(room_report.analyse(records + late, max_gap=GAP, tolerance=0.5))["office"]
    assert office["hours"] == pytest.approx(36, abs=0.2), "the two days, not the day between"
    assert office["time_constant_hours"] == pytest.approx(40, rel=0.02)


def test_an_open_window_is_not_the_room_cooling_down():
    records = _day()
    for record in records:
        record["rooms"]["office"]["window"] = True
    office = _by_room(room_report.analyse(records, max_gap=GAP, tolerance=0.5))["office"]
    assert office["resting_hours"] == 0
    assert office["cool_down_per_hour"] is None
    assert office["window_hours"] == pytest.approx(18, abs=0.1)


def test_older_shadow_mode_records_do_not_pretend_to_know_the_unit():
    """Before 0.8.6 a record held the plan and not the unit, and in shadow
    mode the plan is not what happened."""
    for record in (records := _day(with_unit=False)):
        record["applied"] = False
    office = _by_room(room_report.analyse(records, max_gap=GAP, tolerance=0.5))["office"]
    assert office["unit_known_percent"] == 0.0
    assert office["heating_percent"] is None
    assert office["cool_down_per_hour"] is None
    assert office["in_band_percent"] is not None, "comfort needs no unit state"

    # Applied, the plan is what happened, and the old records are usable.
    applied = _by_room(
        room_report.analyse(_day(with_unit=False), max_gap=GAP, tolerance=0.5)
    )["office"]
    assert applied["time_constant_hours"] == pytest.approx(40, rel=0.02)


def test_a_range_and_a_room_can_be_picked():
    summaries = room_report.analyse(
        _day(), max_gap=GAP, tolerance=0.5, only_room="bedroom",
        since=START + timedelta(hours=6),
    )
    assert [summary["room"] for summary in summaries] == ["bedroom"]
    assert summaries[0]["hours"] == pytest.approx(12, abs=0.1)
    assert summaries[0]["heating_percent"] == 0.0


def test_it_prints_a_table_and_says_what_it_left_out(tmp_path, capsys):
    path = tmp_path / "telemetry.jsonl"
    records = _day()
    for record in records:
        record["rooms"]["bedroom"]["source"] = "climate.bedroom (return air)"
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\nnot json\n", encoding="utf-8"
    )

    assert room_report.main([str(path)]) == 0
    out = capsys.readouterr()
    assert "skipped malformed line" in out.err
    lines = out.out.splitlines()
    assert any(line.startswith("room") and "cool-down" in line for line in lines)
    assert any(line.startswith("office") and "40 h" in line for line in lines)
    assert any("bedroom: read through the indoor unit's own sensor" in line for line in lines)

    # Too little resting time to say: the figure is withheld, with the reason.
    assert room_report.main([str(path), "--min-hours", "24", "--room", "office"]) == 0
    out = capsys.readouterr().out
    assert "under the 24 h asked for" in out
    assert "40 h" not in out

    assert room_report.main([str(path), "--json"]) == 0
    assert _by_room(json.loads(capsys.readouterr().out))["office"]["hours"] > 17


def test_an_empty_file_is_an_error(tmp_path, capsys):
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    assert room_report.main([str(path)]) == 1
    assert "No rooms" in capsys.readouterr().err


def test_fed_a_record_at_a_time_it_says_the_same(tmp_path):
    """The service reads the file through without holding it; the tool
    sorts it first. Same records, same answer."""
    from core.report import Report, withhold_thin

    records = _day()
    report = Report(max_gap=GAP, tolerance={"office": 0.5, "bedroom": 0.5})
    for record in records:
        report.feed(record)
    assert report.summaries() == room_report.analyse(records, max_gap=GAP, tolerance=0.5)
    assert report.records == len(records)
    assert (report.first, report.last) == (START, START + timedelta(hours=18))

    # A record out of order is passed over rather than counted backwards.
    report.feed(records[0])
    assert report.records == len(records)

    thin = _by_room(withhold_thin(report.summaries(), 24))["office"]
    assert thin["cool_down_per_hour"] is None and thin["time_constant_hours"] is None
    assert thin["resting_hours"] == pytest.approx(12, abs=0.1), "what stands behind it is still said"
    shown = _by_room(withhold_thin(report.summaries(), 6))["office"]
    assert shown["time_constant_hours"] == pytest.approx(40, rel=0.02)


def test_past_target_is_measured_against_what_it_was_heating_to():
    """Not against the top of the band, where cooling would start: a room
    being heated all but never gets there, and the figure was always zero."""
    records = [
        _record(START + index * STEP, office=_room(21.0 + index / 10, "heat", intent=(20.0, 26.0)))
        for index in range(13)
    ]
    office = _by_room(room_report.analyse(records, max_gap=GAP, tolerance=0.5))["office"]
    assert office["heating_percent"] == 100.0
    assert office["past_target_percent"] == 100.0
    assert office["in_band_percent"] == 100.0, "and it was inside its band throughout"

    # Within the tolerance of the target is not past it.
    close = [
        _record(START + index * STEP, office=_room(20.4, "heat", intent=(20.0, 26.0)))
        for index in range(13)
    ]
    assert _by_room(room_report.analyse(close, max_gap=GAP, tolerance=0.5))["office"][
        "past_target_percent"
    ] == 0.0
