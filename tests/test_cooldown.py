"""How fast a room loses heat while nothing is heating it.

Pure arithmetic over samples, so it is tested here with invented rooms whose
answer is known: a room following Newton's law of cooling with a chosen time
constant has to come back out as that time constant.
"""

import math
from datetime import datetime, timedelta, timezone

import pytest

from core.cooldown import CoolDown

START = datetime(2026, 1, 10, 22, 0, tzinfo=timezone.utc)
GAP = timedelta(minutes=30)
NEVER = timedelta(0)  # no half-life: nothing fades, so the sums are exact


def _cooling(room: CoolDown, *, hours: float, start: float, outdoor: float, tau: float,
             step: timedelta = timedelta(minutes=1), at: datetime = START,
             quantum: float | None = None, half_life: timedelta = NEVER) -> datetime:
    """Let a room with time constant `tau` hours rest for `hours`."""
    steps = int(hours * 3600 / step.total_seconds())
    for index in range(steps + 1):
        elapsed = index * step.total_seconds() / 3600
        temperature = outdoor + (start - outdoor) * math.exp(-elapsed / tau)
        if quantum:
            temperature = round(temperature / quantum) * quantum
        room.observe(at + index * step, temperature, outdoor, True,
                     max_gap=GAP, half_life=half_life)
    return at + steps * step


def test_a_room_with_a_known_time_constant_is_measured_as_that():
    room = CoolDown()
    _cooling(room, hours=8, start=21, outdoor=3, tau=40)
    assert room.time_constant_hours == pytest.approx(40, rel=0.01)
    assert room.per_degree == pytest.approx(1 / 40, rel=0.01)
    assert room.hours == pytest.approx(8)
    # Eight hours at about a 16.4 degree lead, losing 1/40 of it an hour.
    assert room.rate == pytest.approx(0.41, abs=0.02)
    assert room.mean_difference == pytest.approx(16.4, abs=0.2)


def test_a_leakier_room_reads_faster_whatever_the_weather():
    """The observed rate depends on how cold it is outside; the per-degree
    figure does not, which is why it is the one to compare rooms with."""
    tight_mild, tight_cold, leaky_mild = CoolDown(), CoolDown(), CoolDown()
    _cooling(tight_mild, hours=6, start=21, outdoor=12, tau=40)
    _cooling(tight_cold, hours=6, start=21, outdoor=-3, tau=40)
    _cooling(leaky_mild, hours=6, start=21, outdoor=12, tau=20)

    assert tight_cold.rate > 2 * tight_mild.rate
    assert tight_cold.per_degree == pytest.approx(tight_mild.per_degree, rel=0.02)
    assert leaky_mild.per_degree == pytest.approx(2 * tight_mild.per_degree, rel=0.02)


def test_a_sensor_in_half_degree_steps_does_not_distort_it():
    """Sums of drops telescope, so only where a stretch starts and ends
    matters -- not how coarsely the steps between were reported."""
    room = CoolDown()
    _cooling(room, hours=10, start=21, outdoor=3, tau=40, quantum=0.5)
    assert room.time_constant_hours == pytest.approx(40, rel=0.08)


def test_time_spent_heating_is_not_counted():
    room = CoolDown()
    end = _cooling(room, hours=4, start=21, outdoor=3, tau=40)
    before = (room.drop, room.exposure, room.hours)

    # The unit runs for two hours and the room climbs back.
    for minute in range(1, 121):
        room.observe(end + timedelta(minutes=minute), 18 + minute / 40, 3, False,
                     max_gap=GAP, half_life=NEVER)
    assert (room.drop, room.exposure, room.hours) == before
    assert room.previous_at is None

    # And the climb is not then read as a negative drop when it rests again.
    _cooling(room, hours=4, start=21, outdoor=3, tau=40, at=end + timedelta(hours=2, minutes=1))
    assert room.time_constant_hours == pytest.approx(40, rel=0.01)
    assert room.hours == pytest.approx(8)


def test_a_gap_in_the_readings_ends_the_stretch():
    """Across a gap anything could have happened, a restart included."""
    room = CoolDown()
    room.observe(START, 21.0, 3.0, True, max_gap=GAP, half_life=NEVER)
    room.observe(START + timedelta(hours=3), 15.0, 3.0, True, max_gap=GAP, half_life=NEVER)
    assert room.hours == 0
    assert room.rate is None
    # The later reading starts the next stretch.
    room.observe(START + timedelta(hours=3, minutes=20), 14.9, 3.0, True,
                 max_gap=GAP, half_life=NEVER)
    assert room.hours == pytest.approx(1 / 3)


@pytest.mark.parametrize(("temperature", "outdoor"), [(None, 3.0), (21.0, None)])
def test_a_missing_reading_ends_the_stretch(temperature, outdoor):
    room = CoolDown()
    room.observe(START, 21.0, 3.0, True, max_gap=GAP, half_life=NEVER)
    room.observe(START + timedelta(minutes=5), temperature, outdoor, True,
                 max_gap=GAP, half_life=NEVER)
    assert room.previous_at is None
    assert room.hours == 0


def test_a_room_colder_than_outdoors_is_not_cooling_down():
    """In summer a resting room warms towards outdoors. That is a different
    question, and it must not be averaged into this one."""
    room = CoolDown()
    for minute in range(0, 181, 5):
        room.observe(START + timedelta(minutes=minute), 22 + minute / 180, 30.0, True,
                     max_gap=GAP, half_life=NEVER)
    assert room.hours == 0
    assert room.rate is None and room.per_degree is None


def test_a_room_warmed_by_the_sun_has_no_time_constant():
    room = CoolDown()
    for minute in range(0, 181, 5):
        room.observe(START + timedelta(minutes=minute), 20 + minute / 180, 5.0, True,
                     max_gap=GAP, half_life=NEVER)
    assert room.rate == pytest.approx(-1 / 3, rel=0.01)
    assert room.time_constant_hours is None


def test_old_observations_fade():
    """A draught that has been fixed stops being reported."""
    week = timedelta(days=7)
    room = CoolDown()
    end = _cooling(room, hours=8, start=21, outdoor=3, tau=20, half_life=week)
    assert room.time_constant_hours == pytest.approx(20, rel=0.02)

    # Four half-lives later the room is twice as good.
    _cooling(room, hours=8, start=21, outdoor=3, tau=40, at=end + 4 * week, half_life=week)
    assert room.time_constant_hours == pytest.approx(40, rel=0.08)
    # Eight new hours, barely faded, and a sixteenth of the eight old ones.
    assert 8.2 < room.hours < 8.5


def test_nothing_is_shown_until_there_is_enough_behind_it():
    room = CoolDown()
    assert not room.enough(0), "no observations is never enough"
    _cooling(room, hours=2, start=21, outdoor=3, tau=40)
    assert not room.enough(6)
    _cooling(room, hours=5, start=20, outdoor=3, tau=40, at=START + timedelta(hours=2, minutes=1))
    assert room.enough(6)


def test_it_survives_being_stored():
    room = CoolDown()
    _cooling(room, hours=8, start=21, outdoor=3, tau=40)
    restored = CoolDown.from_dict(room.as_dict())
    assert restored.time_constant_hours == pytest.approx(room.time_constant_hours)
    assert restored.hours == pytest.approx(room.hours)
    assert restored.as_of == room.as_of
    assert restored.previous_at is None, "a stretch does not span a restart"


@pytest.mark.parametrize(
    "stored",
    [None, "nonsense", [], {"drop": "x"}, {"hours": float("nan")}, {"hours": -1},
     {"exposure": -1}, {"as_of": "yesterday"}],
)
def test_something_unreadable_in_the_store_is_an_empty_estimate(stored):
    assert CoolDown.from_dict(stored) == CoolDown()
