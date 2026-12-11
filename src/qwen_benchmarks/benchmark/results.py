"""Persists raw results and experiment metadata."""

import csv
import json
from datetime import datetime
from pathlib import Path


def save_results(results, metadata, args, endpoints, run_info=None):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output_dir) / f"benchmark_results_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    experiment = {
        "created_at": datetime.now().astimezone().isoformat(),
        "benchmark_mode": args.mode,
        "runs": args.runs,
        "concurrency_levels": args.concurrency_levels,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "electricity_tariff_inr_per_kwh": args.tariff,
        "server_url": endpoints.server,
        "exporter_url": endpoints.exporter,
        **metadata,
        **(run_info or {}),
    }

    (output_dir / "experiment_metadata.json").write_text(
        json.dumps(experiment, indent=2),
        encoding="utf-8",
    )

    json_results = [
        {key: value for key, value in result.items() if key != "itl_values_ms"}
        for result in results
    ]
    (output_dir / "benchmark_results.json").write_text(
        json.dumps(json_results, indent=2),
        encoding="utf-8",
    )

    excluded = {"output", "server_timings", "itl_values_ms"}
    # Successful rows go first when choosing columns, so a failure cannot reorder the header.
    ordered = sorted(results, key=lambda result: result.get("status") != "success")
    fieldnames = list(
        dict.fromkeys(key for result in ordered for key in result if key not in excluded)
    )

    with (output_dir / "benchmark_results.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            writer.writerow({key: value for key, value in result.items() if key not in excluded})

    return output_dir
