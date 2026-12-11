"""Sequential and concurrent workloads. A failed request becomes a row; the run continues."""

import concurrent.futures
import random
import time

from qwen_benchmarks.benchmark.client import benchmark_request
from qwen_benchmarks.benchmark.publisher import failure_reason, send_metrics_to_prometheus
from qwen_benchmarks.benchmark.sampler import GPUSampler
from qwen_benchmarks.benchmark.workload import concurrent_waves, sequential_jobs, wave_prompts


def _request_columns(prompt, args):
    return {"prompt_id": prompt.id, "request_max_tokens": prompt.max_tokens or args.max_tokens}


def failed_row(prompt, args, metadata, exc, mode, wave_id=""):
    return {
        "prompt": prompt.text,
        **metadata,
        **_request_columns(prompt, args),
        "status": "failed",
        "error_type": failure_reason(exc),
        "error_message": str(exc)[:300],
        "benchmark_mode": mode,
        "wave_id": wave_id,
    }


def run_sequential(prompts, args, metadata, results, endpoints):
    print("\n========== SEQUENTIAL BASELINE ==========")

    rng = random.Random(args.seed) if args.shuffle else None
    jobs = sequential_jobs(prompts, args.runs, rng)
    request_metadata = {**metadata, "concurrency": 1}

    for number, (prompt, run) in enumerate(jobs, start=1):
        print(f"\n[sequential] {number}/{len(jobs)}: prompt {prompt.id}, run {run}/{args.runs}")

        try:
            result = benchmark_request(
                prompt.text,
                prompt.max_tokens or args.max_tokens,
                args.temperature,
                args.tariff,
                request_metadata,
                endpoints,
            )
        except Exception as exc:
            print(f"Request failed: {exc}")
            results.append(failed_row(prompt, args, request_metadata, exc, "sequential"))
            continue

        result.update(
            {
                **_request_columns(prompt, args),
                "error_type": "",
                "error_message": "",
                "benchmark_mode": "sequential",
                "wave_id": "",
                "wave_duration_ms": 0.0,
                "wave_output_tokens_per_second": 0.0,
            }
        )
        results.append(result)

        print(
            f"TTFT={result['TTFT_ms']:.1f} ms | "
            f"TPOT={result['TPOT_ms']:.2f} ms | "
            f"E2E={result['E2E_ms']:.1f} ms | "
            f"output={result['output_tokens_per_second']:.1f} tok/s"
        )


def run_concurrent(prompts, args, metadata, results, endpoints):
    print("\n========== CONCURRENT HTTP LOAD TEST ==========")

    rng = random.Random(args.seed) if args.shuffle else None
    for concurrency, wave in concurrent_waves(args.concurrency_levels, args.runs, rng):
        wave_id = f"c{concurrency}-w{wave}"
        wave_metadata = {**metadata, "concurrency": concurrency}
        clients = wave_prompts(prompts, concurrency, wave, args.prompt_mix)

        print(
            f"\n[concurrent] concurrency={concurrency}, wave={wave}/{args.runs}, "
            f"prompts={sorted({prompt.id for prompt in clients})}"
        )

        # One GPU sampler per wave. Per-request GPU energy cannot be
        # isolated with a shared board-level power sensor, so wave energy
        # is apportioned equally across successful requests as an estimate.
        gpu = GPUSampler()
        gpu.start()
        wave_start = time.perf_counter()

        wave_results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = {
                executor.submit(
                    benchmark_request,
                    prompt.text,
                    prompt.max_tokens or args.max_tokens,
                    args.temperature,
                    args.tariff,
                    wave_metadata,
                    endpoints,
                    gpu_sampler=False,  # one sampler is shared by the wave
                    publish_metrics=False,  # publish after wave stats are applied
                ): prompt
                for prompt in clients
            }

            for future in concurrent.futures.as_completed(futures):
                prompt = futures[future]
                try:
                    result = future.result()
                    result.update(
                        {
                            **_request_columns(prompt, args),
                            "error_type": "",
                            "error_message": "",
                        }
                    )
                    wave_results.append(result)
                except Exception as exc:
                    print(f"Concurrent request failed: {exc}")
                    results.append(
                        failed_row(prompt, args, wave_metadata, exc, "concurrent", wave_id)
                    )

        wave_end = time.perf_counter()
        gpu.stop()
        gpu_stats = gpu.summary()

        wave_duration = max(wave_end - wave_start, 1e-9)
        successful_tokens = sum(item["completion_tokens"] for item in wave_results)
        wave_tps = successful_tokens / wave_duration
        energy_per_request = (
            gpu_stats["gpu_energy_joules"] / len(wave_results) if wave_results else 0.0
        )

        for result in wave_results:
            result.update(
                {
                    "gpu_avg_util_percent": round(gpu_stats["gpu_util_avg"], 2),
                    "gpu_avg_memory_mb": round(gpu_stats["gpu_memory_avg_mb"], 2),
                    "gpu_peak_memory_mb": round(gpu_stats["gpu_memory_peak_mb"], 2),
                    "gpu_avg_power_w": round(gpu_stats["gpu_power_avg_w"], 2),
                    "gpu_energy_joules": round(energy_per_request, 4),
                    "gpu_energy_kwh": energy_per_request / 3_600_000,
                    "gpu_energy_attribution": "shared_wave_equal_share",
                    "gpu_sample_count": gpu_stats["gpu_sample_count"],
                    "estimated_cost_per_1m_output_tokens": round(
                        (
                            (energy_per_request / 3_600_000)
                            * args.tariff
                            * 1_000_000
                            / result["completion_tokens"]
                        )
                        if result["completion_tokens"]
                        else 0,
                        4,
                    ),
                    "benchmark_mode": "concurrent",
                    "wave_id": wave_id,
                    "wave_duration_ms": round(wave_duration * 1000, 3),
                    "wave_output_tokens_per_second": round(wave_tps, 3),
                }
            )
            send_metrics_to_prometheus(result, endpoints.exporter)
            results.append(result)

        print(
            f"Completed {len(wave_results)}/{concurrency} requests | "
            f"wave throughput={wave_tps:.1f} output tok/s | "
            f"GPU util={gpu_stats['gpu_util_avg']:.1f}% | "
            f"GPU peak memory={gpu_stats['gpu_memory_peak_mb']:.0f} MB"
        )
