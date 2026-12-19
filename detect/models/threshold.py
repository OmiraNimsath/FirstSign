"""Fixed two-sided limits fitted once on a training series."""

import pandas as pd


def standardized_distance(
    values: pd.Series, center: float | pd.Series, spread: float | pd.Series
) -> pd.Series:
    """Measure distance in standard deviations, including flat histories."""
    distance = (values - center).abs()
    # A departure from a constant reference exceeds every finite limit.
    # An unchanged reading scores zero. Missing history stays unscored.
    return (distance / spread).mask((distance == 0) & (spread == 0), 0.0)


def fixed_scores(training: pd.Series, readings: pd.Series) -> pd.Series:
    """A cutoff k corresponds to fixed training mean +/- k standard deviations."""
    if training.count() < 2:
        raise ValueError("Fixed limits need at least two training readings")
    return standardized_distance(readings, training.mean(), training.std(ddof=0))
