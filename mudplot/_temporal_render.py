"""Tick tools of mudplot's own: fitted category names and calendar ticks.

Calendar ticks use canonical 1970-day coordinates, without epoch mutation.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, cast

import matplotlib.dates as dates
import matplotlib.ticker as ticker
import numpy as np

from ._temporal import temporal_timezone

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _canonical_datetime(value, zone):
    """The F02 day clock at its supported precision, never native epoch rounding."""
    try:
        return (_EPOCH + timedelta(days=float(value))).astimezone(zone)
    except (ValueError, OverflowError) as error:
        raise ValueError("temporal view exceeds supported calendar range") from error


class _CalendarLocator(ticker.Locator):
    def __init__(self, zone, inner=None):
        super().__init__()
        self.inner = dates.AutoDateLocator(tz=zone) if inner is None else inner
        self.shift = float(dates.date2num(_EPOCH))
        self._n12_unit = "auto"
        self._n12_interval = 1

    def set_axis(self, axis):
        super().set_axis(axis)
        self.inner.set_axis(axis)

    def __call__(self):
        if self.axis is None:
            raise ValueError("temporal locator has no bound axis")
        return self.tick_values(*self.axis.get_view_interval())

    def tick_values(self, vmin, vmax):
        try:
            low = _canonical_datetime(vmin, self.inner.tz)
            high = _canonical_datetime(vmax, self.inner.tz)
        except (ValueError, OverflowError) as error:
            raise ValueError(
                "temporal view exceeds supported calendar range"
            ) from error
        # AutoDateLocator takes datetimes despite the inherited float-only stub.
        return np.asarray(cast(Any, self.inner).tick_values(low, high)) - self.shift

    def nonsingular(self, vmin, vmax):
        low, high = self.inner.nonsingular(vmin + self.shift, vmax + self.shift)
        return low - self.shift, high - self.shift


# Tick caps to try in turn once the densest automatic choice does not fit.
_CAPS = (None, 8, 6, 5, 4, 3, 2)
# Matplotlib's intervals without the uneven ones. The long ones at the end, which
# amount to one tick per next larger unit, let the lowest caps find a match.
_INTERVALS = {
    dates.YEARLY: [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000],
    dates.MONTHLY: [1, 2, 3, 6, 12, 24],
    dates.DAILY: [1, 2, 5, 10, 15, 31],
    dates.HOURLY: [1, 2, 3, 6, 12, 24, 48],
    dates.MINUTELY: [1, 5, 10, 15, 30, 60, 120],
    dates.SECONDLY: [1, 5, 10, 15, 30, 60, 120],
}
# Days of the month for each daily interval. None falls just before the 1st,
# which Matplotlib's own "every second day" puts right next to the 31st.
_MONTH_DAYS = {
    1: range(1, 32),
    2: range(1, 30, 2),
    5: (1, 5, 10, 15, 20, 25),
    10: (1, 10, 20),
    15: (1, 15),
    31: (1,),
}


class _RoundLocator(dates.AutoDateLocator):
    """Matplotlib's automatic calendar ticks at round days of the month."""

    def __init__(self, zone):
        super().__init__(tz=zone)
        self.intervald.update(_INTERVALS)
        self.intervald[dates.MICROSECONDLY].append(2_000_000)

    def get_locator(self, dmin, dmax):
        native: Any = super().get_locator(dmin, dmax)
        state: Any = self
        if state._freq != dates.DAILY:
            return native
        days = abs((dmax - dmin).days)
        cap = state.maxticks[dates.DAILY] - 1
        interval = next(
            (n for n in _INTERVALS[dates.DAILY] if days <= n * cap), max(_MONTH_DAYS)
        )
        locator = dates.DayLocator(bymonthday=list(_MONTH_DAYS[interval]), tz=self.tz)
        locator.set_axis(self.axis)
        return locator


class AutomaticCalendarLocator(_CalendarLocator):
    """Calendar ticks that can be thinned until their labels fit."""

    coarsest = len(_CAPS) - 1

    def __init__(self, zone):
        super().__init__(zone, _RoundLocator(zone))
        self.step = 0

    def thin(self, step):
        """Use the ``step``-th cap on the number of ticks; 0 is the densest."""
        self.step = step
        cap = _CAPS[step]
        if cap is not None:
            self.inner.minticks = min(3, cap)
            self.inner.maxticks = dict.fromkeys(self.inner.maxticks, cap)


def level_first_lines(labels):
    """Give one-line labels beside taller ones a blank second line.

    Matplotlib starts a single line higher than the first of several, which
    shows as an uneven row under an axis.
    """
    if not any("\n" in label for label in labels):
        return labels
    return [label if "\n" in label or not label else f"{label}\n " for label in labels]


class CategoryFormatter(ticker.Formatter):
    """Category names as drawn, over the formatter that owns the real names."""

    def __init__(self, inner):
        self.inner = inner
        self.lines = {}
        self.rotation = 0

    def set_axis(self, axis):
        super().set_axis(axis)
        self.inner.set_axis(axis)

    def set_locs(self, locs):
        self.inner.set_locs(locs)

    def __call__(self, value, pos=None):
        return self.inner(value, pos)

    def format_ticks(self, values):
        names = [self.lines.get(t, t) or "" for t in self.inner.format_ticks(values)]
        below = cast(Any, self.axis).axis_name == "x"
        return level_first_lines(names) if below else names


class AutomaticCalendarFormatter(ticker.Formatter):
    """Short labels that state the month, day or year only where it changes.

    The first visible label carries what the others leave out on a second line:
    it stays with its tick, clear of the axis name and any legend. Beside a y
    axis it joins the first line, so that the tick keeps pointing at its label.
    """

    def __init__(self, zone):
        self.zone = zone

    def __call__(self, value, pos=None):
        moment = _canonical_datetime(value, self.zone)
        return moment.isoformat(sep=" ", timespec="auto")

    def format_data_short(self, value):
        return self(value)

    def format_ticks(self, values):
        moments = [_canonical_datetime(value, self.zone) for value in values]
        visible = [self._visible(value) for value in values]
        label = _label_style([m for m, v in zip(moments, visible, strict=True) if v])
        beside = cast(Any, self.axis).axis_name == "y"
        previous = None
        labels = []
        for moment, shown in zip(moments, visible, strict=True):
            head, context = label(moment, previous)
            if shown and context:
                head = (
                    _beside_label(moment, head, context, label is _day_label)
                    if beside
                    else f"{head}\n{context}"
                )
            labels.append(head)
            if shown:
                previous = moment
        return labels if beside else level_first_lines(labels)

    def _visible(self, value):
        low, high = sorted(cast(Any, self.axis).get_view_interval())
        slack = 1e-10 * (high - low)
        return low - slack <= value <= high + slack


def _label_style(moments):
    """The label function for the finest calendar unit in which ticks differ.

    A lone tick states its whole date.
    """
    clocks = {(m.hour, m.minute, m.second, m.microsecond) for m in moments}
    if clocks - {(0, 0, 0, 0)} or len(moments) == 1:
        if any(m.microsecond for m in moments):
            return _fraction_label
        seconds = any(m.second for m in moments)
        return lambda m, before: _clock_label(m, before, seconds)
    if len({m.day for m in moments}) > 1:
        return _day_label
    if len({m.month for m in moments}) > 1:
        return _month_label
    return lambda m, before: (str(m.year), "")


def _month_label(moment, before):
    if moment.month == 1:
        return str(moment.year), ""
    new_year = before is None or before.year != moment.year
    return f"{moment:%b}", str(moment.year) if new_year else ""


def _day_label(moment, before):
    new_year = before is None or before.year != moment.year
    if moment.day == 1:
        return f"{moment:%b}", str(moment.year) if new_year else ""
    return str(moment.day), f"{moment:%b} {moment.year}" if new_year else ""


def _clock_label(moment, before, seconds):
    day = f"{moment:%b} {moment.day}"
    new_year = before is None or before.year != moment.year
    if (moment.hour, moment.minute, moment.second) == (0, 0, 0):
        return day, str(moment.year) if new_year else ""
    clock = f"{moment:%H:%M:%S}" if seconds else f"{moment:%H:%M}"
    if before is not None and before.date() == moment.date():
        return clock, ""
    return clock, f"{day}, {moment.year}" if new_year else day


def _fraction_label(moment, before):
    fraction = f"{moment:%S.%f}".rstrip("0").rstrip(".")
    minute = moment.replace(second=0, microsecond=0)
    if before is not None and minute == before.replace(second=0, microsecond=0):
        return fraction, ""
    return fraction, f"{moment:%b} {moment.day}, {moment.year} {moment:%H:%M}"


def _beside_label(moment, head, context, counts_days: bool):
    if not head[0].isdigit():
        return f"{head}{', ' if head[-1].isdigit() else ' '}{context}"
    if counts_days:
        return f"{moment:%b} {moment.day}, {moment.year}"
    # Too wide for one line; the blank line keeps the time at its tick.
    return f"\n{head}\n{context}"


def apply_temporal_axis(axis, config):
    zone = temporal_timezone(config.timezone) or UTC
    axis.set_major_locator(AutomaticCalendarLocator(zone))
    axis.set_major_formatter(AutomaticCalendarFormatter(zone))
