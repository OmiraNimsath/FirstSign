"""Read NAB CloudWatch observations and their separate evaluation windows."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

STEP = pd.Timedelta(minutes=5)


@dataclass
class Series:
    name: str
    values: pd.Series
    windows: list[tuple[pd.Timestamp, pd.Timestamp]]

    @property
    def gaps(self) -> np.ndarray:
        """Row positions immediately following a gap in the five-minute cadence."""
        return np.flatnonzero(self.values.index.diff() > STEP)


def read_series(path: Path, labels: dict) -> Series:
    """Preserve original row order and keep repeated timestamps for inspection."""
    key = f"realAWSCloudwatch/{path.name}"
    if key not in labels:
        raise ValueError(f"Missing NAB labels for {key}")

    frame = pd.read_csv(path, usecols=["timestamp", "value"])
    times = pd.DatetimeIndex(pd.to_datetime(frame["timestamp"]))
    values = pd.to_numeric(frame["value"]).to_numpy(dtype=float)
    if len(times) == 0 or times.hasnans or not times.is_monotonic_increasing:
        raise ValueError(f"Expected chronological timestamps in {key}")
    if not np.isfinite(values).all():
        raise ValueError(f"Non-finite reading in {key}")

    windows = []
    for left, right in labels[key]:
        start, end = pd.Timestamp(left), pd.Timestamp(right)
        if not times[0] <= start <= end <= times[-1]:
            raise ValueError(f"Invalid anomaly window in {key}: {left} to {right}")
        windows.append((start, end))
    return Series(path.stem, pd.Series(values, index=times), windows)
