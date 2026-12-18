"""Generate an offline visual report from the pinned NAB CloudWatch files."""

import json
from pathlib import Path

import matplotlib.dates as mdates
import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import EngFormatter, MaxNLocator

from data.download_nab import DESTINATION, LABELS, MANIFEST, read_manifest
from detect.nab import Series, read_series

TITLES = {
    "ec2_cpu_utilization": "EC2 CPU utilization",
    "ec2_disk_write_bytes": "EC2 disk write bytes",
    "ec2_network_in": "EC2 inbound traffic",
    "elb_request_count": "ELB request count",
    "grok_asg_anomaly": "Grok Auto Scaling group",
    "iio_us-east-1": "Inbound traffic in us-east-1",
    "rds_cpu_utilization": "RDS CPU utilization",
}


def chart(series: Series) -> Figure:
    fig = Figure(figsize=(12, 4.2), dpi=125)
    ax = fig.add_axes((0.075, 0.18, 0.895, 0.55))
    values = series.values
    times = values.index
    ink, muted = "#152e43", "#486075"
    title = next(
        (title for key, title in TITLES.items() if series.name.startswith(key)),
        series.name,
    )
    fig.text(0.075, 0.9, title, fontsize=17, weight="bold", color=ink)
    fig.text(
        0.075,
        0.815,
        f"{times[0]:%d %b %Y} – {times[-1]:%d %b %Y}     /     "
        f"Readings  {len(values):,}     /     Gaps  {len(series.gaps)}     /     "
        f"Repeats  {times.duplicated().sum()}",
        fontsize=10,
        color=muted,
    )
    count = len(series.windows)
    fig.text(
        0.97,
        0.9,
        f"{count} labelled window{'s' if count != 1 else ''}",
        ha="right",
        fontsize=11,
        weight="bold",
        color="#993b12",
        bbox={"facecolor": "#ffead3", "edgecolor": "none", "pad": 5},
    )

    for start, end in series.windows:
        ax.axvspan(start, end, color="#ffead3", lw=0, zorder=0)
        ax.plot(
            [start, end],
            [1, 1],
            transform=ax.get_xaxis_transform(),
            color="#d86722",
            lw=3,
            solid_capstyle="butt",
            clip_on=False,
        )

    # Split by position so no samples are discarded or joined across a gap.
    for rows in np.split(np.arange(len(values)), series.gaps):
        ax.plot(
            times[rows],
            values.iloc[rows],
            color="#08657c",
            lw=0.85,
            marker="." if len(rows) == 1 else None,
        )

    ax.set_xlim(times[0], times[-1])
    locator = mdates.AutoDateLocator(minticks=3, maxticks=10)
    ax.xaxis.set_major_locator(locator)
    if (times[-1] - times[0]).days >= 3:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    else:
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    if values.abs().max() >= 1000:
        ax.yaxis.set_major_formatter(EngFormatter(sep=""))
    ax.grid(axis="y", color="#dbe3ea", lw=0.65)
    ax.spines[:].set_visible(False)
    ax.tick_params(colors=muted, labelsize=9, length=0, pad=8)
    fig.text(
        0.075,
        0.025,
        "FirstSign   /   NAB   /   AWS CloudWatch",
        color=muted,
        fontsize=9,
    )
    fig.text(0.97, 0.025, f"{series.name}.csv", color=muted, fontsize=9, ha="right")
    return fig


def report(series: list[Series], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    lines = [
        "# NAB CloudWatch series",
        "",
        (
            f"{len(series)} series · {sum(len(s.values) for s in series):,} readings · "
            f"{sum(len(s.windows) for s in series)} labelled windows"
        ),
        "",
        (
            "Orange bands mark NAB labels. Lines break when readings are more than "
            "five minutes apart. Repeat counts exclude the first reading at each timestamp."
        ),
        "",
        "| Series | Readings | Windows | Gaps | Repeats |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for item in series:
        lines.append(
            f"| [{item.name}]({item.name}.png) | {len(item.values):,} | "
            f"{len(item.windows)} | {len(item.gaps)} | {item.values.index.duplicated().sum()} |"
        )
    for item in series:
        chart(item).savefig(output / f"{item.name}.png")
        lines.extend(
            ["", f"## {item.name}", "", f"![{item.name}]({item.name}.png)", ""]
        )
        if not item.windows:
            lines.append("No labelled anomaly windows.")
        for start, end in item.windows:
            lines.append(f"- {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M}")
    (output / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    output = Path("reports/nab")
    try:
        labels = json.loads((DESTINATION / LABELS).read_bytes())
        series = [
            read_series(DESTINATION / name, labels)
            for name in read_manifest(MANIFEST)
            if name.endswith(".csv")
        ]
    except FileNotFoundError as exc:
        raise SystemExit(
            f"Missing {exc.filename}. Run uv run --locked python data/download_nab.py first."
        ) from exc
    report(series, output)
    print(f"Wrote {len(series)} charts and {output / 'README.md'}")


if __name__ == "__main__":
    main()
