"""Score timestamped detector flags against labelled incident windows."""

from collections.abc import Iterable
from dataclasses import dataclass
from statistics import median

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Evaluation:
    """One delay per incident in input order. None denotes a missed incident."""

    delays_minutes: tuple[float | None, ...]
    false_alarms: int
    observed_days: float
    point_precision: float | None
    point_recall: float | None

    @property
    def incidents_total(self) -> int:
        return len(self.delays_minutes)

    @property
    def incidents_caught(self) -> int:
        return self.incidents_total - self.delays_minutes.count(None)

    @property
    def false_alarms_per_day(self) -> float:
        return self.false_alarms / self.observed_days

    @property
    def median_delay_minutes(self) -> float | None:
        hits = [delay for delay in self.delays_minutes if delay is not None]
        return median(hits) if hits else None

    @property
    def worst_delay_minutes(self) -> float | None:
        return max((d for d in self.delays_minutes if d is not None), default=None)


def evaluate(
    flags: pd.Series,
    windows: Iterable[tuple[pd.Timestamp, pd.Timestamp]],
    *,
    step: pd.Timedelta,
) -> Evaluation:
    """Evaluate one series at its native sampling interval.

    Supply a boolean for every observed timestamp, including negative predictions.
    Windows must be chronological, inclusive, disjoint and within the scored span.
    A window without observations counts as a miss.
    """
    if not isinstance(step, pd.Timedelta) or step <= pd.Timedelta(0):
        raise ValueError("step must be a positive pandas Timedelta")
    if not isinstance(flags.index, pd.DatetimeIndex):
        raise TypeError("flags must have a DatetimeIndex")
    if flags.empty or flags.index.hasnans or not flags.index.is_monotonic_increasing:
        raise ValueError("Expected non-empty, chronological timestamps without NaT")
    if not pd.api.types.is_bool_dtype(flags) or flags.isna().any():
        raise ValueError("Expected boolean flags without missing values")

    if flags.index.has_duplicates:
        flags = flags.groupby(level=0, sort=False).any()
    times = flags.index
    predicted = flags.to_numpy(dtype=bool)
    labelled = np.zeros(len(times), dtype=bool)
    delays = []
    previous_end = None
    for start, end in windows:
        if not times[0] <= start <= end <= times[-1]:
            raise ValueError("Incident window is reversed or outside the scored span")
        if previous_end is not None and start <= previous_end:
            raise ValueError("Incident windows must be ordered and disjoint")
        previous_end = end

        left = times.searchsorted(start, side="left")
        right = times.searchsorted(end, side="right")
        labelled[left:right] = True
        hits = np.flatnonzero(predicted[left:right])
        if hits.size:
            first = times[left + hits[0]]
            delays.append((first - start) / pd.Timedelta(minutes=1))
        else:
            delays.append(None)

    # Each timestamp contributes at most one step, including the last sample.
    intervals = times[1:] - times[:-1]
    covered = intervals.where(intervals <= step, step).sum() + step
    outside = predicted & ~labelled
    starts = outside.copy()
    starts[1:] &= ~outside[:-1] | (intervals > step)

    true_positives = np.count_nonzero(predicted & labelled)
    flagged_points = np.count_nonzero(predicted)
    labelled_points = np.count_nonzero(labelled)
    return Evaluation(
        delays_minutes=tuple(delays),
        false_alarms=int(np.count_nonzero(starts)),
        observed_days=covered / pd.Timedelta(days=1),
        point_precision=true_positives / flagged_points if flagged_points else None,
        point_recall=true_positives / labelled_points if labelled_points else None,
    )
