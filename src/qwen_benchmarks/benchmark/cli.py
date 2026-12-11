"""Command line interface for the HTTP benchmark."""

import argparse
from pathlib import Path

import requests

from qwen_benchmarks.benchmark.client import benchmark_request
from qwen_benchmarks.benchmark.config import (
    DEFAULT_EXPORTER,
    DEFAULT_PROMPTS,
    DEFAULT_SERVER,
    Endpoints,
)
from qwen_benchmarks.benchmark.results import save_results
from qwen_benchmarks.benchmark.runner import run_concurrent, run_sequential
from qwen_benchmarks.benchmark.server_info import get_server_info
from qwen_benchmarks.benchmark.workload import default_prompts, load_prompts
from qwen_benchmarks.constants import (
    ALLOWED_CONCURRENCY,
    ALLOWED_QUANTIZATIONS,
    DEFAULT_MODEL,
    DEFAULT_QUANTIZATION,
)


def parse_concurrency_levels(value):
    try:
        levels = [int(item.strip()) for item in value.split(",") if item.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "Concurrency levels must be comma-separated integers"
        ) from exc

    if not levels or any(level not in ALLOWED_CONCURRENCY for level in levels):
        raise argparse.ArgumentTypeError(
            f"Allowed concurrency levels: {', '.join(map(str, ALLOWED_CONCURRENCY))}"
        )

    # Preserve user-specified order while removing duplicates.
    return list(dict.fromkeys(levels))


def check_server(server):
    try:
        requests.get(f"{server}/health", timeout=3).raise_for_status()
    except requests.RequestException:
        # /health is not available in every llama-server build.
        requests.get(f"{server}/v1/models", timeout=5).raise_for_status()


def main():
    parser = argparse.ArgumentParser(
        description="Sequential and concurrent Qwen HTTP inference benchmark"
    )
    parser.add_argument("--mode", choices=("sequential", "concurrent", "both"), default="both")
    parser.add_argument(
        "--runs",
        type=int,
        default=5,
        help="Sequential repetitions per prompt and concurrent waves per level",
    )
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument(
        "--tariff",
        type=float,
        default=8.0,
        help="Electricity price in INR per kWh",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--quantization",
        choices=ALLOWED_QUANTIZATIONS,
        default=DEFAULT_QUANTIZATION,
    )
    parser.add_argument("--context-size", type=int, default=8192)
    parser.add_argument("--batch-size", type=int, default=2048)
    parser.add_argument("--ubatch-size", type=int, default=512)
    parser.add_argument("--kv-cache-type", choices=("q8_0", "f16"), default="q8_0")
    parser.add_argument("--flash-attention", choices=("on", "off"), default="on")
    parser.add_argument("--server", default=DEFAULT_SERVER)
    parser.add_argument("--exporter", default=DEFAULT_EXPORTER)
    parser.add_argument("--output-dir", default=".")
    parser.add_argument(
        "--concurrency-levels",
        type=parse_concurrency_levels,
        default=list(ALLOWED_CONCURRENCY),
        help="Comma-separated HTTP client counts (default: 1,2,4,8,16)",
    )
    parser.add_argument("--warmup-runs", type=int, default=1, help="Unrecorded requests first")
    parser.add_argument("--shuffle", action="store_true", help="Randomize request and wave order")
    parser.add_argument("--seed", type=int, default=0, help="Seed for --shuffle")
    parser.add_argument(
        "--prompts-file",
        type=Path,
        help='One prompt per line: text, or {"prompt": ..., "max_tokens": ...}',
    )
    parser.add_argument(
        "--prompt-mix",
        choices=("same", "mixed"),
        default="same",
        help="Whether clients in a wave send the same prompt or different ones",
    )
    parser.add_argument(
        "--server-command",
        help="llama-server command to record (detected automatically on Linux/WSL)",
    )
    args = parser.parse_args()

    if args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.max_tokens < 1 or args.context_size < 1:
        parser.error("--max-tokens and --context-size must be positive")
    if args.batch_size < 1 or args.ubatch_size < 1:
        parser.error("--batch-size and --ubatch-size must be positive")
    if args.tariff < 0:
        parser.error("--tariff cannot be negative")
    if args.warmup_runs < 0:
        parser.error("--warmup-runs cannot be negative")

    try:
        prompts = (
            load_prompts(args.prompts_file)
            if args.prompts_file
            else default_prompts(DEFAULT_PROMPTS)
        )
    except (OSError, ValueError) as exc:
        parser.error(f"Cannot read prompts: {exc}")

    endpoints = Endpoints(args.server.rstrip("/"), args.exporter.rstrip("/"))

    metadata = {
        "model": args.model,
        "quantization": args.quantization,
        "context_size": args.context_size,
        "batch_size": args.batch_size,
        "ubatch_size": args.ubatch_size,
        "kv_cache_type": args.kv_cache_type,
        "flash_attention": args.flash_attention,
    }

    print("Checking llama-server...")
    try:
        check_server(endpoints.server)
    except requests.RequestException as exc:
        parser.error(f"Cannot reach llama-server at {endpoints.server}: {exc}")

    server_info = get_server_info(endpoints.server, args.server_command)
    print(f"llama.cpp build: {server_info['llama_build'] or 'unknown'}")
    if not server_info["server_command"]:
        print("Server command not detected; pass --server-command to record it.")
    slots = server_info["server_total_slots"]
    if args.mode != "sequential" and slots and max(args.concurrency_levels) > slots:
        print(f"Note: the server has {slots} slots, so higher concurrency levels will queue.")

    if args.warmup_runs:
        print(f"\nRunning {args.warmup_runs} warm-up request(s) (not recorded)...")
    for number in range(args.warmup_runs):
        prompt = prompts[number % len(prompts)]
        try:
            benchmark_request(
                prompt.text,
                prompt.max_tokens or args.max_tokens,
                args.temperature,
                args.tariff,
                {**metadata, "concurrency": 1},
                endpoints,
                publish_metrics=False,
            )
        except Exception as exc:
            parser.exit(1, f"Warm-up request failed, nothing was measured: {exc}\n")

    run_info = {
        **server_info,
        "warmup_runs": args.warmup_runs,
        "shuffle": args.shuffle,
        "seed": args.seed,
        "prompt_mix": args.prompt_mix,
        "prompts": [prompt._asdict() for prompt in prompts],
        "run_status": "interrupted",
    }
    results = []
    output_dir = None

    # Whatever stops the run, rows collected so far are written to disk.
    try:
        if args.mode in ("sequential", "both"):
            run_sequential(prompts, args, metadata, results, endpoints)

        if args.mode in ("concurrent", "both"):
            run_concurrent(prompts, args, metadata, results, endpoints)

        run_info["run_status"] = "completed"
    except KeyboardInterrupt:
        print("\nInterrupted. Saving the results collected so far...")
    finally:
        output_dir = save_results(results, metadata, args, endpoints, run_info)
        succeeded = sum(result["status"] == "success" for result in results)
        print(f"\nRun {run_info['run_status']}.")
        print(f"Successful requests: {succeeded}, failed: {len(results) - succeeded}")
        print(f"Results directory: {output_dir}")

    if run_info["run_status"] == "interrupted":
        parser.exit(130)
    if not succeeded:
        parser.exit(1, "No request succeeded.\n")
