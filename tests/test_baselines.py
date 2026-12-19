"""Deterministic, offline checks for the NAB validation comparison."""

import math

import pandas as pd
import pytest

from data.compare_nab import report
from detect.baselines import compare, split_validation
from detect.evaluate import Evaluation, evaluate
from detect.models.threshold import fixed_scores
from detect.models.zscore import rolling_scores
from detect.nab import STEP, Series


def samples(values):
    index = pd.date_range("2026-12-01", periods=len(values), freq=STEP)
    return pd.Series(values, index=index, dtype=float)


def test_fixed_limits_use_only_the_training_population():
    history = samples([1, 3, 1, 3])
    assert fixed_scores(history, samples([2, 5, -1])).tolist() == [0, 3, 3]


def test_flat_reference_only_flags_departures():
    values = samples([2, 2, 2, 2, 8])
    expected = [0, math.inf]
    assert fixed_scores(values[:3], values[3:]).tolist() == expected
    scores = rolling_scores(values[:3], values[3:], window=3 * STEP, min_samples=2)
    assert scores.tolist() == expected


def test_rolling_reference_excludes_current_and_future_readings():
    values = samples([1, 3, 5, 1000])
    scores = rolling_scores(values[:2], values[2:], window=2 * STEP, min_samples=2)
    assert scores.tolist() == [3, 996]
    values.iloc[-1] = -1000
    changed = rolling_scores(values[:2], values[2:], window=2 * STEP, min_samples=2)
    assert changed.iloc[0] == scores.iloc[0]


def test_rolling_history_expires_over_gaps():
    values = samples(range(10))
    scores = rolling_scores(values[:3], values[7:], window=3 * STEP, min_samples=2)
    assert scores.isna().tolist() == [True, True, False]


def test_rolling_rejects_overlapping_series():
    values = samples(range(6))
    with pytest.raises(ValueError, match="strictly increasing"):
        rolling_scores(values[:3], values[2:], window=3 * STEP, min_samples=2)


def test_split_collapses_duplicates_and_preserves_holdout():
    values = samples(range(20))
    duplicate = values.iloc[[12]] + 2
    data = pd.concat([values, duplicate]).sort_index()
    part = split_validation(Series("a", data, []), clean=False)
    assert part.training.tolist() == list(range(12))
    assert part.readings.tolist() == [13, 13, 14, 15]
    assert part.scored.equals(values.index[12:16])


def test_clean_history_masks_only_training_and_omits_partial_window_scores():
    values = samples(range(30))
    t = values.index
    windows = [(t[17], t[18]), (t[20], t[21]), (t[23], t[25])]
    item = Series("a", values, windows)
    raw = split_validation(item, clean=False)
    clean = split_validation(item, clean=True)
    assert raw.training.iloc[-1] == 17
    assert pd.isna(clean.training.iloc[-1])
    assert clean.readings.equals(raw.readings)
    assert clean.readings.tolist() == list(range(18, 24))
    assert clean.windows == raw.windows == [windows[1]]
    assert clean.scored.equals(t[19:23])


def test_pool_weights_unequal_observation_periods_and_point_counts():
    short = samples([1, 1]).astype(bool)
    long = samples([1, 0, 0, 0]).astype(bool)
    result = Evaluation.pool(
        [
            evaluate(short, [], step=STEP),
            evaluate(long, [(long.index[0], long.index[1])], step=STEP),
        ]
    )
    assert result.false_alarms_per_day == pytest.approx(48)
    assert result.point_precision == pytest.approx(1 / 3)
    assert result.point_recall == 0.5


def test_cutoff_maximizes_hits_under_budget_and_breaks_ties_by_false_alarms():
    values = samples([-1, 1] * 30 + [0] * 40)
    values.iloc[[61, 63, 65]] = [2, 3, 5]
    windows = [(values.index[i], values.index[i]) for i in (63, 65)]
    part = split_validation(Series("a", values, windows), clean=False)
    result = compare([part], rolling=False)
    assert result.cutoff == 2
    assert result.metrics.false_alarms == 0
    assert result.metrics.incidents_caught == 2


def test_disabled_fallback_when_all_finite_cutoffs_exceed_budget():
    values = samples([0] * 12 + [10] * 8)
    part = split_validation(Series("flat", values, []), clean=False)
    result = compare([part], rolling=False, budget=0)
    assert math.isinf(result.cutoff)
    assert result.metrics.false_alarms == 0


def test_report_is_independent_of_test_values_and_labels():
    values = samples([-1, 1] * 50)
    values.iloc[65] = 100
    t = values.index
    windows = [(t[65], t[66])]
    before = report([Series("sample", values, windows)])
    values.iloc[80:] = 1000
    after = report([Series("sample", values, [*windows, (t[82], t[85])])])
    assert before == after
    assert before.count("| 1/1 |") == 4
