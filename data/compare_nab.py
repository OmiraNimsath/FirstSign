"""Reproduce the NAB validation table without evaluating the held-out test split."""

import hashlib
import json
from pathlib import Path

from data.download_nab import DESTINATION, LABELS, MANIFEST, read_manifest
from detect.baselines import compare, split_validation
from detect.nab import Series, read_series


def load_cloudwatch() -> list[Series]:
    files = read_manifest(MANIFEST)
    for name, expected in files.items():
        path = DESTINATION / name
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise SystemExit(
                f"Run uv run --locked python data/download_nab.py to restore {name}"
            )
    labels = json.loads((DESTINATION / LABELS).read_bytes())
    return [
        read_series(DESTINATION / name, labels)
        for name in files
        if name.endswith(".csv")
    ]


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def report(series: list[Series]) -> str:
    rows = []
    for clean in (False, True):
        parts = [split_validation(item, clean=clean) for item in series]
        for rolling in (False, True):
            result = compare(parts, rolling=rolling)
            metrics = result.metrics
            method = "Rolling z-score" if rolling else "Fixed limits"
            history = "Clean" if clean else "Raw"
            cutoff = "Off" if result.cutoff == float("inf") else f"{result.cutoff:g}"
            delay = "—"
            if metrics.incidents_caught:
                delay = f"{metrics.median_delay_minutes:g} / {metrics.worst_delay_minutes:g}"
            rows.append(
                f"| {method} | {history} | {cutoff} | {metrics.incidents_caught}/{metrics.incidents_total} "
                f"| {metrics.false_alarms} | {metrics.false_alarms_per_day:.3f} | {delay} "
                f"| {percent(metrics.point_precision)} | {percent(metrics.point_recall)} |"
            )

    return "\n".join(
        [
            "# NAB CloudWatch validation results",
            "",
            f"Across {len(series)} series, the scored intervals cover {metrics.observed_days:.2f} series-days.",
            "The cutoffs were chosen on these same intervals. Final test performance is unknown.",
            "",
            "| Method | Training | Cutoff | Caught | False alarms | Per series-day | Median / worst delay (min) | Point precision | Point recall |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            *rows,
            "",
            "Delays start at the beginning of each NAB label window and include only detected windows.",
            "A dash indicates an undefined metric. Broad labels and five-minute sampling limit timing accuracy.",
            "",
            "See the [validation method](../README.md#compare-the-baselines) for the split and cutoff rules.",
            "",
        ]
    )


if __name__ == "__main__":
    output = Path("reports/nab-baselines.md")
    table = report(load_cloudwatch())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(table, encoding="utf-8")
    print(table)
