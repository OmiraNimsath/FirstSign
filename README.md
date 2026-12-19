# FirstSign

Can service metrics reveal an upstream outage before users start seeing errors?

In [Kalaguna's outage drill](https://github.com/OmiraNimsath/Kalaguna/blob/develop/docs/drills/upstream-outage.md),
the API served its first stale response three seconds after the upstream
went down. The first HTTP 503 came just over three minutes later. The SLO
ticket fired about six minutes after the outage began.

FirstSign aims to detect a failure like this within **one to two minutes**
and measure how many false alarms that costs per day. The comparison will
cover fixed thresholds, rolling z-scores, Isolation Forest and forecasting
on public datasets and controlled Kalaguna drills.

## Status

On [NAB validation data](reports/nab-baselines.md), fixed limits caught five
of seven labelled incidents. Rolling z-scores caught four. Both met the
pooled false-alarm budget. The final test period remains unscored.

## Development

Install [uv](https://docs.astral.sh/uv/), then run these commands from the
repository root. The project uses Python 3.12.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
```

## AWS CloudWatch data

Download the CloudWatch subset of the
[Numenta Anomaly Benchmark (NAB)](https://github.com/numenta/NAB/tree/ea702d75cc2258d9d7dd35ca8e5e2539d71f3140).

```sh
uv run --locked python data/download_nab.py
```

The script checks each file against [recorded SHA-256 hashes](data/nab.sha256).
Run it again to replace missing or corrupted files. Verified files are reused.
Git ignores the downloaded files under `data/nab/`. CI uses synthetic data
and does not download NAB.

- `data/nab/data/realAWSCloudwatch/` contains 17 separate time series.
- `data/nab/labels/combined_windows.json` covers the full benchmark. Look up
  each CSV by `realAWSCloudwatch/<filename>` to find its anomaly windows.
  The 17 series have 30 windows in total.

Most readings are five minutes apart. Some series have gaps, and
`ec2_disk_write_bytes_1ef3de.csv` and `ec2_network_in_5abac7.csv` contain
duplicate timestamps. The downloader preserves the original rows. Measuring
the one-to-two-minute warning goal will require the finer-grained Kalaguna
drills.

### Explore the labelled series

After downloading the data, run this command from the repository root.

```sh
uv run --locked python -m data.plot_nab
```

Open `reports/nab/README.md` in Markdown preview to see the summary table,
17 charts and the exact start and end of each labelled window. The report
is generated locally and ignored by Git.

Orange bands show the intervals NAB labelled as anomalous. These windows
can span hours. Their start times are approximate, so use the charts to
explore patterns before comparing detection delays. The plots keep repeated
timestamps and break the line wherever readings are more than five minutes
apart.

## Compare the baselines

After downloading NAB, regenerate the [validation table](reports/nab-baselines.md).

```sh
uv run --locked python -m data.compare_nab
```

The comparison averages readings that share a timestamp, then splits each
series in chronological order. Training uses the first 60% of timestamps,
validation the next 20%, and the last 20% stays reserved for testing.
Two label windows cross a split boundary. The evaluator skips their partial
validation intervals so a cut-off window cannot distort the delay or count
as normal time. Seven complete windows remain.

Both methods flag a reading when its absolute distance from the reference
mean exceeds the cutoff times the population standard deviation.

- **Fixed limits** use each series' training mean and standard deviation
  throughout validation.
- **Rolling z-scores** use the preceding hour, excluding the current reading.
  With fewer than six previous samples in that hour the detector stays quiet.
  For a constant reference, any change exceeds every finite cutoff.

Raw training uses all readings. Clean training masks labelled training
intervals to measure how much contaminated history matters. Both versions
use the same validation observations. For rolling scores, cleaning can only
affect the first hour of validation.

Each method and training variant gets one cutoff across all 17 series.
Candidates run from 1.5 to 10 in steps of 0.25, then 12, 16, 24 and 32.
The search also includes a disabled detector. It maximizes incidents caught
within two false alarms per observed series-day, breaking ties by fewer
false alarms and then the lower cutoff. A series-day means one day of
observations from one metric. The pooled budget can hide a noisy individual
series.

The same seven windows inform both cutoff selection and the table, so the
results are preliminary. Median delays also cover different sets of caught
incidents. A lower median alone does not establish an earlier warning.

## Score a detector

Use [`evaluate`](detect/evaluate.py) on one chronological series at a time.
Provide a boolean flag for each observed timestamp, including times when the
detector stayed quiet. The example below uses synthetic 30-second readings.

```python
import pandas as pd

from detect.evaluate import evaluate

step = pd.Timedelta(seconds=30)
times = pd.date_range("2026-12-01", periods=6, freq=step)
flags = pd.Series([True, True, False, False, True, False], index=times)
windows = [(times[3], times[5])]
result = evaluate(flags, windows, step=step)

assert result.incidents_caught == result.incidents_total == 1
assert result.median_delay_minutes == 0.5
assert result.false_alarms == 1
```

- **Incidents.** Windows include both endpoints and must be ordered, disjoint
  and inside the scored span. A single flag inside a window catches it.
  A window without observations counts as a miss.
- **Delay.** Measure from the labelled start to the first flag in minutes.
  Each miss has a delay of `None`. Median and worst delay cover caught
  incidents only and are `None` if all were missed.
- **False alarms.** Each consecutive run of flags outside the windows counts
  once. A quiet reading, an in-window reading or a gap longer than one step
  ends the run. Divide by observed days, including time during incidents.
- **Coverage.** Each timestamp contributes the shorter of one step or the
  time until the next reading. The last contributes one step. Repeated
  timestamps count once and any positive flag at that time wins.
- **Point metrics.** Precision and recall count distinct timestamps. A zero
  denominator gives `None`.
