"""Chronological validation and shared cutoff selection for NAB baselines."""

from dataclasses import dataclass

import pandas as pd

from detect.evaluate import Evaluation, evaluate
from detect.models.threshold import fixed_scores
from detect.models.zscore import rolling_scores
from detect.nab import STEP, Series

# A disabled detector is the fallback if no finite cutoff meets the budget.
CUTOFFS = [i / 4 for i in range(6, 41)] + [12, 16, 24, 32, float("inf")]


@dataclass
class Validation:
    training: pd.Series
    readings: pd.Series
    windows: list[tuple[pd.Timestamp, pd.Timestamp]]
    scored: pd.DatetimeIndex


def split_validation(series: Series, *, clean: bool) -> Validation:
    """Keep duplicate timestamps together and reserve the final fifth for testing."""
    values = series.values.groupby(level=0, sort=False).mean()
    start, stop = len(values) * 3 // 5, len(values) * 4 // 5
    training = values.iloc[:start].copy()
    readings = values.iloc[start:stop]
    if len(training) < 2 or readings.empty:
        raise ValueError(f"Too few readings to split {series.name}")
    first, last = readings.index[0], readings.index[-1]
    scored = readings.index
    windows = []
    for left, right in series.windows:
        if clean and left < first:
            training.loc[left:right] = float("nan")
        if first <= left <= right <= last:
            windows.append((left, right))
        elif left <= last and right >= first:
            # Partial incidents cannot provide an unbiased first-hit delay.
            # Retain their readings as history but omit them from the metrics.
            scored = scored[(scored < left) | (scored > right)]
    if scored.empty:
        raise ValueError(f"No complete validation span for {series.name}")
    return Validation(training, readings, windows, scored)


@dataclass(frozen=True)
class Result:
    cutoff: float
    metrics: Evaluation


def compare(parts: list[Validation], *, rolling: bool, budget: float = 2.0) -> Result:
    """Pool counts across series, never joining alarm runs across machines."""
    if not parts or not budget >= 0:
        raise ValueError("Expected validation data and a nonnegative alarm budget")
    scores = []
    for part in parts:
        if rolling:
            score = rolling_scores(
                part.training,
                part.readings,
                window=pd.Timedelta(hours=1),
                min_samples=6,
            )
        else:
            score = fixed_scores(part.training, part.readings)
        scores.append(score.loc[part.scored])

    def measure(cutoff: float) -> Result:
        results = [
            evaluate(score > cutoff, part.windows, step=STEP)
            for score, part in zip(scores, parts, strict=True)
        ]
        return Result(cutoff, Evaluation.pool(results))

    # Alarm counts need not be monotonic. Raising the cutoff can split a run.
    candidates = (measure(k) for k in CUTOFFS)
    return max(
        (r for r in candidates if r.metrics.false_alarms_per_day <= budget),
        key=lambda r: (r.metrics.incidents_caught, -r.metrics.false_alarms, -r.cutoff),
    )
