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

The NAB download and visual report are ready. Detectors and incident-level
evaluation are still to come.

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
