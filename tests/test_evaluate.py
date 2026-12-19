"""Incident scoring on synthetic detector output with known outcomes."""

import pandas as pd
import pytest

from detect.evaluate import evaluate

STEP = pd.Timedelta(seconds=30)
START = pd.Timestamp("2026-12-01 00:00:00")


def timeline(*positions):
    return pd.DatetimeIndex([START + position * STEP for position in positions])


def test_incidents_use_first_hit_and_keep_misses_out_of_delay_statistics():
    times = timeline(*range(12))
    flags = pd.Series(False, index=times)
    flags.iloc[[0, 1, 2, 7]] = True
    windows = [(times[0], times[3]), (times[4], times[7]), (times[8], times[11])]
    result = evaluate(flags, windows, step=STEP)

    assert result.incidents_caught == 2
    assert result.incidents_total == 3
    assert result.delays_minutes == (0.0, 1.5, None)
    assert result.median_delay_minutes == 0.75
    assert result.worst_delay_minutes == 1.5
    assert result.false_alarms_per_day == 0
    assert result.point_precision == 1
    assert result.point_recall == pytest.approx(4 / 12)


def test_delay_starts_at_the_actual_fault_even_between_samples():
    flags = pd.Series([False, True, False], index=timeline(0, 1, 2))
    window = (START + pd.Timedelta(seconds=11), START + STEP)
    result = evaluate(flags, [window], step=STEP)
    assert result.delays_minutes == pytest.approx((19 / 60,))


def test_consecutive_false_flags_form_one_alarm_per_run():
    times = pd.date_range(START, periods=144, freq="5min")
    flags = pd.Series(False, index=times)
    flags.iloc[[0, 1, 2, 142, 143]] = True
    result = evaluate(flags, [], step=pd.Timedelta(minutes=5))
    assert result.incidents_total == result.incidents_caught == 0
    assert result.false_alarms == 2
    assert result.observed_days == 0.5
    assert result.false_alarms_per_day == 4
    assert result.point_precision == 0
    assert result.point_recall is None


def test_a_run_crossing_a_labelled_point_has_two_outside_segments():
    times = timeline(0, 1, 2, 3, 4)
    flags = pd.Series(True, index=times)
    result = evaluate(flags, [(times[2], times[2])], step=STEP)
    assert result.delays_minutes == (0,)
    assert result.false_alarms == 2
    assert result.point_precision == 0.2
    assert result.point_recall == 1


def test_repeated_times_count_once_and_any_flag_wins():
    flags = pd.Series([True, False, False, True], index=timeline(0, 0, 1, 1))
    result = evaluate(flags, [(START, START)], step=STEP)
    assert result.delays_minutes == (0,)
    assert result.point_precision == 0.5
    assert result.point_recall == 1
    assert result.false_alarms == 1
    assert result.observed_days == pytest.approx(1 / 1440)


def test_gap_separates_alarms_and_excludes_unobserved_time():
    flags = pd.Series(True, index=timeline(0, 1, 100, 101))
    result = evaluate(flags, [(START + 3 * STEP, START + 4 * STEP)], step=STEP)
    assert result.delays_minutes == (None,)
    assert result.false_alarms == 2
    assert result.observed_days == pytest.approx(2 / 1440)
    assert result.false_alarms_per_day == pytest.approx(1440)


def test_short_intervals_do_not_double_count_coverage():
    flags = pd.Series(True, index=timeline(0, 0.5, 1))
    result = evaluate(flags, [], step=STEP)
    assert result.observed_days == pytest.approx(1 / 1440)
    assert result.false_alarms == 1


def test_no_detections_leave_precision_and_delays_undefined():
    flags = pd.Series([False], index=timeline(0))
    result = evaluate(flags, [(START, START)], step=STEP)
    assert result.incidents_caught == 0
    assert result.median_delay_minutes is None
    assert result.worst_delay_minutes is None
    assert result.point_precision is None
    assert result.point_recall == 0


@pytest.mark.parametrize(
    "bounds",
    [
        [(2, 1)],
        [(-1, 1)],
        [(1, 4)],
        [(0, 1), (1, 2)],
        [(2, 3), (0, 1)],
    ],
)
def test_rejects_ambiguous_or_out_of_range_windows(bounds):
    flags = pd.Series(False, index=timeline(0, 1, 2, 3))
    windows = [(START + a * STEP, START + b * STEP) for a, b in bounds]
    with pytest.raises(ValueError, match="Incident"):
        evaluate(flags, windows, step=STEP)


@pytest.mark.parametrize("step", [pd.Timedelta(0), -STEP, pd.NaT])
def test_requires_positive_step(step):
    with pytest.raises(ValueError, match="positive"):
        evaluate(pd.Series([True], index=timeline(0)), [], step=step)


@pytest.mark.parametrize(
    "flags",
    [
        pd.Series([], dtype=bool, index=timeline()),
        pd.Series(True, index=timeline(1, 0)),
        pd.Series(True, index=pd.DatetimeIndex([pd.NaT])),
        pd.Series([0, 1], index=timeline(0, 1)),
        pd.Series([True, pd.NA], index=timeline(0, 1), dtype="boolean"),
    ],
)
def test_rejects_bad_flags(flags):
    with pytest.raises(ValueError):
        evaluate(flags, [], step=STEP)


def test_requires_timestamps_for_delay_and_coverage():
    with pytest.raises(TypeError, match="DatetimeIndex"):
        evaluate(pd.Series([True]), [], step=STEP)
