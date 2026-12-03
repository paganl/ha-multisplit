"""How fast a room loses heat when nothing is heating it.

The one figure about a room that needs no power meter. While a room's unit
is off the room drifts towards the temperature outside, and how fast it does
so is a property of the room: its insulation, its glazing, the door somebody
leaves open. A room that cools twice as fast as its neighbours costs twice as
much to keep warm, whatever the heat pump is doing.

Two figures come out of it:

* ``rate`` -- degrees per hour, as observed. What somebody standing in the
  room would notice. It depends on the weather: the same room cools faster
  on a cold night than a mild one.
* ``per_degree`` -- that rate divided by how much warmer the room was than
  outdoors. This is the one to compare rooms with, or one room with itself
  across a season, because the weather has been divided out. Its reciprocal
  is the room's time constant: how many hours it would take to lose about
  two thirds of its lead over the outdoor temperature.

Both are ratios of sums rather than averages of ratios -- total degrees lost
over total hours, total degrees lost over total degree-hours of difference --
so a sensor that reports in half-degree steps does not distort them: the
steps telescope, and only the first and last reading of a stretch matter.

Pure: no Home Assistant, no clock, no I/O. Whether a sample counts as
*resting* is the caller's judgement, because only the caller can see the
unit; everything after that is arithmetic. The same class serves the live
sensor and ``tools/room_report.py``, so the two cannot disagree about what
the figure means.

**What it cannot see.** Sun through a window warms a resting room and reads
as a slower loss; a room read through its indoor unit's own sensor reads
warm for a few minutes after the unit stops and so appears to drop faster.
Neither is corrected for. Compare like with like, over days rather than
hours.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class CoolDown:
    """A running estimate for one room.

    ``drop``, ``exposure`` and ``hours`` are sums that fade with a half-life,
    so the figure follows the season instead of averaging over all of it.
    ``previous_*`` is the last resting sample, the start of the stretch the
    next sample will close; it is cleared whenever the room stops resting.
    """

    drop: float = 0.0
    """Degrees lost while resting."""
    exposure: float = 0.0
    """Degree-hours of indoor-above-outdoor difference over the same time."""
    hours: float = 0.0
    """Hours of resting those two were measured over."""
    as_of: datetime | None = None
    """When the sums were last faded."""
    previous_at: datetime | None = None
    previous_temperature: float | None = None
    previous_outdoor: float | None = None

    def observe(
        self,
        at: datetime,
        temperature: float | None,
        outdoor: float | None,
        resting: bool,
        *,
        max_gap: timedelta,
        half_life: timedelta,
    ) -> None:
        """Take one sample.

        ``resting`` is true when nothing is heating or cooling the room and
        nothing else disqualifies the reading -- the caller decides. Two
        consecutive resting samples no further apart than ``max_gap`` make a
        stretch; anything else ends one.
        """
        self._fade(at, half_life)

        usable = resting and temperature is not None and outdoor is not None
        if not usable:
            self._forget_previous()
            return

        if (
            self.previous_at is not None
            and self.previous_temperature is not None
            and self.previous_outdoor is not None
        ):
            elapsed = at - self.previous_at
            if timedelta(0) < elapsed <= max_gap:
                span = elapsed.total_seconds() / 3600.0
                difference = (
                    (self.previous_temperature - self.previous_outdoor)
                    + (temperature - outdoor)
                ) / 2.0
                # Only while the room is the warmer of the two. Otherwise it
                # is not cooling down towards outdoors, it is warming up
                # towards it, which is a different question.
                if difference > 0:
                    self.drop += self.previous_temperature - temperature
                    self.exposure += difference * span
                    self.hours += span

        self.previous_at = at
        self.previous_temperature = temperature
        self.previous_outdoor = outdoor

    def _fade(self, at: datetime, half_life: timedelta) -> None:
        if self.as_of is not None and half_life > timedelta(0):
            elapsed = (at - self.as_of).total_seconds()
            if elapsed > 0:
                keep = 0.5 ** (elapsed / half_life.total_seconds())
                self.drop *= keep
                self.exposure *= keep
                self.hours *= keep
        if self.as_of is None or at > self.as_of:
            self.as_of = at

    def _forget_previous(self) -> None:
        self.previous_at = None
        self.previous_temperature = None
        self.previous_outdoor = None

    # -- the figures -------------------------------------------------------

    def enough(self, min_hours: float) -> bool:
        """Whether there is enough resting time behind the figures to show."""
        return self.hours > 0 and self.hours >= min_hours

    @property
    def rate(self) -> float | None:
        """Degrees per hour lost while resting, as observed."""
        return self.drop / self.hours if self.hours > 0 else None

    @property
    def mean_difference(self) -> float | None:
        """How much warmer than outdoors the room was, on average, meanwhile."""
        return self.exposure / self.hours if self.hours > 0 else None

    @property
    def per_degree(self) -> float | None:
        """Degrees per hour lost for each degree the room is above outdoors."""
        return self.drop / self.exposure if self.exposure > 0 else None

    @property
    def time_constant_hours(self) -> float | None:
        """Hours to lose about two thirds of the lead over outdoors.

        None when the room is not losing heat on balance -- a negative or
        zero loss has no time constant, it has a sunny window.
        """
        per_degree = self.per_degree
        return 1.0 / per_degree if per_degree and per_degree > 0 else None

    # -- keeping it across a restart ---------------------------------------

    def as_dict(self) -> dict:
        """The sums, and nothing else: a stretch does not span a restart."""
        return {
            "drop": round(self.drop, 6),
            "exposure": round(self.exposure, 6),
            "hours": round(self.hours, 6),
            "as_of": self.as_of.isoformat() if self.as_of else None,
        }

    @classmethod
    def from_dict(cls, raw: object) -> CoolDown:
        """Whatever was stored, or an empty estimate if it cannot be read."""
        if not isinstance(raw, dict):
            return cls()
        try:
            drop = float(raw.get("drop", 0.0))
            exposure = float(raw.get("exposure", 0.0))
            hours = float(raw.get("hours", 0.0))
            as_of = raw.get("as_of")
            when = datetime.fromisoformat(as_of) if isinstance(as_of, str) else None
        except (TypeError, ValueError):
            return cls()
        if not all(value == value for value in (drop, exposure, hours)):  # NaN
            return cls()
        if exposure < 0 or hours < 0:
            return cls()
        return cls(drop=drop, exposure=exposure, hours=hours, as_of=when)
