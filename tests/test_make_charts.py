"""Draw charts from a qwen-bench run.

Usage:
    qwen-charts                          latest run under ./results
    qwen-charts results/benchmark_results_20261208_062000
    qwen-charts path/to/benchmark_results.csv --out-dir my_charts
    qwen-charts RUN_A RUN_B --labels Q4_K_M,Q8_0     compare two to six runs

Writes PNG charts and summary.csv into <run directory>/charts/, or, when
comparing, into results/comparison/.
"""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")  # no display needed (WSL, SSH, CI)

import matplotlib.pyplot as plt  # noqa: E402

from qwen_benchmarks.benchmark.stats import percentile  # noqa: E402

RESULTS_FILE = "benchmark_results.csv"
BLUE = "#257de0"
ORANGE = "#f47230"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e5e5e5"
RUN_COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
RUN_MARKERS = ("o", "s", "^", "D", "v", "P")
COMPARED = (
    ("throughput_tok_s", "Output throughput", "Tokens per second"),
    ("ttft_p50_ms", "Time to first token (p50)", "Milliseconds"),
    ("tpot_p50_ms", "Time per output token (p50)", "Milliseconds"),
    ("e2e_p50_ms", "End-to-end latency (p50)", "Milliseconds"),
    ("energy_j_per_token", "Energy per output token", "Joules"),
    ("failed_requests", "Failed requests", "Count"),
)


def find_results_csv(path: Path) -> Path:
    """Accept a CSV file, a run directory, or a directory holding several runs."""
    if path.is_file():
        return path
    if (path / RESULTS_FILE).is_file():
        return path / RESULTS_FILE
    # Run directory names end in a timestamp, so the last one by name is the newest.
    runs = sorted(path.glob(f"benchmark_results_*/{RESULTS_FILE}"))
    if runs:
        return runs[-1]
    raise FileNotFoundError(f"No {RESULTS_FILE} found at {path}")


def load_rows(csv_path: Path) -> list[dict]:
    with csv_path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def summarize(rows: list[dict]) -> list[dict]:
    """One summary row per concurrency level.

    Concurrent rows are used when present, so that sequential requests are not
    mixed into the concurrency 1 figures.
    """
    concurrent = [row for row in rows if row["benchmark_mode"] == "concurrent"]
    everything = concurrent or rows
    # Older result files have no failed rows; a missing status means success.
    selected = [row for row in everything if row.get("status", "success") == "success"]
    failures = [row for row in everything if row.get("status", "success") != "success"]

    summary = []
    for level in sorted({int(row["concurrency"]) for row in selected}):
        group = [row for row in selected if int(row["concurrency"]) == level]

        # Wave-level values repeat on every request of a wave: count each wave once.
        waves = list({row["wave_id"] or index: row for index, row in enumerate(group)}.values())
        throughput_field = (
            "wave_output_tokens_per_second" if concurrent else "output_tokens_per_second"
        )

        def values(field, source):
            return [float(row[field]) for row in source]

        tokens = sum(values("completion_tokens", group))
        entry = {
            "concurrency": level,
            "requests": len(group),
            "failed_requests": sum(int(row["concurrency"]) == level for row in failures),
            "throughput_tok_s": mean(values(throughput_field, waves)),
            "gpu_util_percent": mean(values("gpu_avg_util_percent", waves)),
            "gpu_peak_memory_mb": max(values("gpu_peak_memory_mb", waves)),
            "gpu_power_w": mean(values("gpu_avg_power_w", waves)),
            "energy_j_per_token": (
                sum(values("gpu_energy_joules", group)) / tokens if tokens else 0.0
            ),
        }
        for name, field in (("ttft", "TTFT_ms"), ("tpot", "TPOT_ms"), ("e2e", "E2E_ms")):
            for p in (50, 95):
                entry[f"{name}_p{p}_ms"] = percentile(values(field, group), p)
        summary.append(entry)

    return summary


def _style(ax, title, ylabel):
    ax.set_title(title, loc="left", color=TEXT, fontsize=11)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.set_xlabel("Concurrent requests", color=MUTED)
    ax.tick_params(colors=MUTED, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)


def _bars(ax, summary, key, title, ylabel, fmt):
    labels = [str(row["concurrency"]) for row in summary]
    bars = ax.bar(labels, [row[key] for row in summary], color=BLUE, width=0.6)
    ax.bar_label(bars, fmt=fmt, padding=3, color=TEXT, fontsize=9)
    ax.margins(y=0.15)
    _style(ax, title, ylabel)


def _percentile_lines(ax, summary, metric, title):
    labels = [str(row["concurrency"]) for row in summary]
    p50 = [row[f"{metric}_p50_ms"] for row in summary]
    p95 = [row[f"{metric}_p95_ms"] for row in summary]
    for values, color, name in ((p50, BLUE, "p50"), (p95, ORANGE, "p95")):
        ax.plot(labels, values, color=color, linewidth=2, marker="o", markersize=7, label=name)

    # p95 is labeled up-left and p50 down-right, clear of each other and of rising lines.
    for x, (low, high) in enumerate(zip(p50, p95, strict=True)):
        for value, offset, ha, va in (
            (high, (-4, 6), "right", "bottom"),
            (low, (4, -6), "left", "top"),
        ):
            ax.annotate(
                f"{value:,.0f}" if value >= 100 else f"{value:.1f}",
                (x, value),
                xytext=offset,
                textcoords="offset points",
                ha=ha,
                va=va,
                color=TEXT,
                fontsize=8,
            )
    ax.margins(x=0.1)
    top = max(p95) or 1
    ax.set_ylim(-0.1 * top, 1.18 * top)
    ax.set_yticks([tick for tick in ax.get_yticks() if 0 <= tick <= 1.18 * top])
    ax.legend(frameon=False, labelcolor=TEXT)
    _style(ax, title, "Milliseconds (lower is better)")


def _save(figure, path):
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def make_charts(summary: list[dict], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []

    figure, ax = plt.subplots(figsize=(7, 4))
    _bars(ax, summary, "throughput_tok_s", "Output throughput", "Tokens per second", "%.1f")
    written.append(_save(figure, out_dir / "throughput.png"))

    figure, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    for ax, (metric, title) in zip(
        axes,
        (
            ("ttft", "Time to first token"),
            ("tpot", "Time per output token"),
            ("e2e", "End-to-end latency"),
        ),
        strict=True,
    ):
        _percentile_lines(ax, summary, metric, title)
    written.append(_save(figure, out_dir / "latency.png"))

    figure, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    _bars(axes[0], summary, "gpu_util_percent", "GPU utilization", "Percent", "%.0f")
    _bars(axes[1], summary, "gpu_peak_memory_mb", "Peak GPU memory", "MB", "%.0f")
    _bars(axes[2], summary, "gpu_power_w", "Average GPU power", "Watts", "%.0f")
    written.append(_save(figure, out_dir / "gpu.png"))

    figure, ax = plt.subplots(figsize=(7, 4))
    _bars(ax, summary, "energy_j_per_token", "GPU energy per output token", "Joules", "%.3f")
    written.append(_save(figure, out_dir / "energy.png"))

    table = out_dir / "summary.csv"
    with table.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(summary[0]))
        writer.writeheader()
        for row in summary:
            writer.writerow({key: round(value, 3) for key, value in row.items()})
    written.append(table)

    return written


def compare_runs(runs: list[tuple[str, list[dict]]], out_dir: Path) -> list[Path]:
    """Overlay the summaries of several runs. `runs` holds (label, summary) pairs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    levels = sorted({row["concurrency"] for _, summary in runs for row in summary})
    positions = [str(level) for level in levels]

    figure, axes = plt.subplots(2, 3, figsize=(15, 8.5))
    for ax, (key, title, ylabel) in zip(axes.flat, COMPARED, strict=True):
        for index, (label, summary) in enumerate(runs):
            by_level = {row["concurrency"]: row[key] for row in summary}
            ax.plot(
                positions,
                [by_level.get(level, float("nan")) for level in levels],
                color=RUN_COLORS[index],
                marker=RUN_MARKERS[index],
                linewidth=2,
                markersize=7,
                label=label,
            )
        top = ax.dataLim.y1
        ax.set_ylim(0, top * 1.15 if top > 0 else 1)
        _style(ax, title, ylabel)
    figure.legend(
        *axes.flat[0].get_legend_handles_labels(),
        loc="upper center",
        ncol=len(runs),
        frameon=False,
    )
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    chart = out_dir / "comparison.png"
    figure.savefig(chart, dpi=150)
    plt.close(figure)

    table = out_dir / "comparison.csv"
    with table.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["run", *runs[0][1][0]])
        writer.writeheader()
        for label, summary in runs:
            for row in summary:
                rounded = {key: round(value, 3) for key, value in row.items()}
                writer.writerow({"run": label, **rounded})

    return [chart, table]


def read_metadata(csv_path: Path) -> dict:
    path = csv_path.parent / "experiment_metadata.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def differing_settings(metadata: list[dict]) -> list[str]:
    """Workload settings that make runs hard to compare."""
    keys = ("max_tokens", "temperature", "benchmark_mode", "prompt_mix", "prompts")
    return [key for key in keys if len({json.dumps(item.get(key)) for item in metadata}) > 1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("results", nargs="*", default=[Path("results")], type=Path)
    parser.add_argument("--labels", help="Comma-separated names for compared runs")
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()

    if len(args.results) > len(RUN_COLORS):
        parser.error(f"Compare at most {len(RUN_COLORS)} runs at once")

    try:
        paths = [find_results_csv(path) for path in args.results]
    except FileNotFoundError as exc:
        parser.error(str(exc))

    summaries = []
    for csv_path in paths:
        print(f"Reading {csv_path}")
        summary = summarize(load_rows(csv_path))
        if not summary:
            parser.error(f"{csv_path} has no successful requests to chart")
        summaries.append(summary)

    if len(paths) == 1:
        written = make_charts(summaries[0], args.out_dir or paths[0].parent / "charts")
    else:
        metadata = [read_metadata(path) for path in paths]
        if args.labels:
            labels = [label.strip() for label in args.labels.split(",")]
            if len(labels) != len(paths):
                parser.error("--labels needs one name per run")
        else:
            labels = [
                f"{meta.get('quantization', '?')} {path.parent.name[-15:]}"
                for meta, path in zip(metadata, paths, strict=True)
            ]
        differences = differing_settings(metadata)
        if differences:
            print(f"Warning: runs differ in {', '.join(differences)}; compare with care.")
        runs = list(zip(labels, summaries, strict=True))
        written = compare_runs(runs, args.out_dir or Path("results/comparison"))

    for path in written:
        print(f"  wrote {path}")


if __name__ == "__main__":
    main()
