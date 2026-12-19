"""Offline checks for the CloudWatch series and generated report."""

import matplotlib.dates as mdates
import pandas as pd
import pytest

from data.plot_nab import chart, report
from detect.nab import Series, read_series

KEY = "realAWSCloudwatch/sample.csv"


@pytest.fixture
def metric(tmp_path):
    path = tmp_path / "sample.csv"
    path.write_text(
        "timestamp,value\n"
        "2014-03-09 02:55:00,1\n"
        "2014-03-09 03:00:00,2\n"
        "2014-03-09 03:00:00,3\n"
        "2014-03-09 03:15:00,4\n",
        encoding="ascii",
    )
    return path


def test_plot_keeps_repeats_and_breaks_at_gap(metric):
    item = read_series(metric, {KEY: []})
    assert item.gaps.tolist() == [3]
    ax = chart(item).axes[0]
    assert [list(line.get_ydata()) for line in ax.lines] == [[1, 2, 3], [4]]
    assert not ax.patches


def test_window_uses_label_boundaries_even_between_readings(metric):
    bounds = ["2014-03-09 02:56:00.000000", "2014-03-09 03:03:00.000000"]
    item = read_series(metric, {KEY: [bounds], "other/sample.csv": []})
    (band,) = chart(item).axes[0].patches
    start, end = mdates.date2num(pd.to_datetime(bounds))
    assert band.get_x() == pytest.approx(start, rel=0, abs=1e-9)
    assert band.get_width() == pytest.approx(end - start)


def test_missing_label_key_is_not_an_empty_window_list(metric):
    with pytest.raises(ValueError, match="Missing NAB labels"):
        read_series(metric, {})


@pytest.mark.parametrize(
    "bounds",
    [
        ["2014-03-09 03:05", "2014-03-09 03:00"],
        ["2014-03-09 02:50", "2014-03-09 03:00"],
        ["2014-03-09 03:00", "2014-03-09 03:20"],
    ],
)
def test_rejects_reversed_or_out_of_range_windows(metric, bounds):
    with pytest.raises(ValueError, match="Invalid anomaly window"):
        read_series(metric, {KEY: [bounds]})


@pytest.mark.parametrize(
    ("last_row", "error"),
    [
        ("2014-03-09 02:30:00,5", "chronological"),
        ("2014-03-09 03:20:00,inf", "Non-finite"),
    ],
)
def test_rejects_invalid_observations(metric, last_row, error):
    with metric.open("a", encoding="ascii") as stream:
        stream.write(last_row + "\n")
    with pytest.raises(ValueError, match=error):
        read_series(metric, {KEY: []})


def test_short_series_has_distinct_date_ticks():
    times = pd.date_range("2013-10-09 16:25", periods=1243, freq="5min")
    item = Series("network", pd.Series(range(len(times)), index=times), [])
    ticks = [tick.get_text() for tick in chart(item).axes[0].get_xticklabels()]
    assert len(ticks) == len(set(ticks)) >= 3


def test_markdown_report_includes_summary_and_chart(metric, tmp_path):
    output = tmp_path / "reports"
    report([read_series(metric, {KEY: []})], output)
    text = (output / "README.md").read_text(encoding="utf-8")
    assert "| [sample](sample.png) | 4 | 0 | 1 | 1 |" in text
    assert "No labelled anomaly windows." in text
    assert (output / "sample.png").read_bytes().startswith(b"\x89PNG")
