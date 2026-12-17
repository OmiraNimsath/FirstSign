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

The Python package and CI checks are in place. The detectors and evaluation
code are still to come. No detection results are available yet.

## Development

Install [uv](https://docs.astral.sh/uv/), then run these commands from the
repository root. The project uses Python 3.12.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
```
