"""Causal rolling z-scores for time-indexed metrics."""

import pandas as pd

from detect.models.threshold import standardized_distance


def rolling_scores(
    training: pd.Series,
    readings: pd.Series,
    *,
    window: pd.Timedelta,
    min_samples: int,
) -> pd.Series:
    """Score each observation against [time - window, time), ignoring missing history."""
    if min_samples < 2 or window <= pd.Timedelta(0):
        raise ValueError("Use a positive window and at least two samples")
    values = pd.concat([training, readings])
    times = values.index
    if not times.is_monotonic_increasing or times.has_duplicates:
        raise ValueError("Expected strictly increasing timestamps")
    prior = values.rolling(window, min_periods=min_samples, closed="left")
    scores = standardized_distance(values, prior.mean(), prior.std(ddof=0))
    return scores.loc[readings.index]
