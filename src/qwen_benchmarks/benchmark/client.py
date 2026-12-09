"""One streaming inference request against llama-server, with its measurements."""

import json
import statistics
import time

import requests

from qwen_benchmarks.benchmark.config import Endpoints
from qwen_benchmarks.benchmark.publisher import (
    report_failed_request,
    send_metrics_to_prometheus,
)
from qwen_benchmarks.benchmark.sampler import GPUSampler
from qwen_benchmarks.benchmark.stats import percentile


def benchmark_request(
    prompt,
    max_tokens,
    temperature,
    tariff,
    metadata,
    endpoints: Endpoints,
    gpu_sampler=None,
    publish_metrics=True,
):
    # Pass False for concurrent requests: one sampler is shared by the whole
    # concurrent wave, avoiding one nvidia-smi polling thread per HTTP client.
    owns_gpu_sampler = gpu_sampler is None
    if owns_gpu_sampler:
        gpu_sampler = GPUSampler()
        gpu_sampler.start()

    chunk_times = []
    output_parts = []
    prompt_token_count = 0
    completion_token_count = 0
    server_timings = {}

    payload = {
        "model": metadata["model"],
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer no-key",
    }

    start = time.perf_counter()
    first_chunk_time = None
    last_chunk_time = None

    try:
        with requests.post(
            f"{endpoints.server}/v1/chat/completions",
            json=payload,
            headers=headers,
            stream=True,
            timeout=(30, 600),
        ) as response:
            response.raise_for_status()

            for raw_line in response.iter_lines():
                if not raw_line:
                    continue

                line = raw_line.decode("utf-8")
                if not line.startswith("data: "):
                    continue

                data = line[6:]
                if data == "[DONE]":
                    break

                chunk = json.loads(data)

                usage = chunk.get("usage")
                if usage:
                    prompt_token_count = usage.get("prompt_tokens", 0)
                    completion_token_count = usage.get("completion_tokens", 0)

                if chunk.get("timings"):
                    server_timings = chunk["timings"]

                choices = chunk.get("choices", [])
                if not choices:
                    continue

                delta = choices[0].get("delta", {})
                text = delta.get("content") or delta.get("reasoning_content") or ""

                if text:
                    now = time.perf_counter()
                    if first_chunk_time is None:
                        first_chunk_time = now
                    chunk_times.append(now)
                    last_chunk_time = now
                    output_parts.append(text)

        end = time.perf_counter()

    except Exception as exc:
        if owns_gpu_sampler:
            gpu_sampler.stop()
        report_failed_request(metadata, exc, endpoints.exporter)
        raise

    if owns_gpu_sampler:
        gpu_sampler.stop()

    e2e_seconds = end - start

    if first_chunk_time is not None:
        ttft_seconds = first_chunk_time - start
        generation_seconds = last_chunk_time - first_chunk_time
    else:
        ttft_seconds = 0.0
        generation_seconds = 0.0

    # Chunk inter-arrival is not necessarily token-level ITL.
    itls_ms = [
        (chunk_times[index] - chunk_times[index - 1]) * 1000 for index in range(1, len(chunk_times))
    ]
    chunk_tpot_ms = statistics.mean(itls_ms) if itls_ms else 0.0

    # Keep server-reported TPOT and client chunk timing separately.
    server_tpot_ms = server_timings.get("predicted_per_token_ms", 0) or 0
    tpot_ms = server_tpot_ms or chunk_tpot_ms

    output_tps = (
        (completion_token_count - 1) / generation_seconds
        if completion_token_count > 1 and generation_seconds > 0
        else 0.0
    )

    gpu_stats = gpu_sampler.summary() if owns_gpu_sampler else {}
    energy_joules = gpu_stats.get("gpu_energy_joules", 0.0)
    energy_kwh = gpu_stats.get("gpu_energy_kwh", 0.0)
    energy_cost = energy_kwh * tariff
    cost_per_million = (
        energy_cost * 1_000_000 / completion_token_count if completion_token_count else 0.0
    )

    result = {
        "prompt": prompt,
        "model": metadata["model"],
        "quantization": metadata["quantization"],
        "concurrency": int(metadata["concurrency"]),
        "context_size": metadata["context_size"],
        "batch_size": metadata["batch_size"],
        "ubatch_size": metadata["ubatch_size"],
        "kv_cache_type": metadata["kv_cache_type"],
        "flash_attention": metadata["flash_attention"],
        "prompt_tokens": prompt_token_count,
        "completion_tokens": completion_token_count,
        "TTFT_ms": round(ttft_seconds * 1000, 3),
        "TPOT_ms": round(tpot_ms, 3),
        "E2E_ms": round(e2e_seconds * 1000, 3),
        "ITL_p50_ms": round(percentile(itls_ms, 50), 3),
        "ITL_p95_ms": round(percentile(itls_ms, 95), 3),
        "ITL_p99_ms": round(percentile(itls_ms, 99), 3),
        "chunk_TPOT_ms": round(chunk_tpot_ms, 3),
        "itl_values_ms": [round(value, 3) for value in itls_ms],
        "output_tokens_per_second": round(output_tps, 3),
        "server_prompt_tokens_per_second": server_timings.get("prompt_per_second", 0),
        "server_generation_tokens_per_second": server_timings.get("predicted_per_second", 0),
        "gpu_avg_util_percent": round(gpu_stats.get("gpu_util_avg", 0), 2),
        "gpu_avg_memory_mb": round(gpu_stats.get("gpu_memory_avg_mb", 0), 2),
        "gpu_peak_memory_mb": round(gpu_stats.get("gpu_memory_peak_mb", 0), 2),
        "gpu_avg_power_w": round(gpu_stats.get("gpu_power_avg_w", 0), 2),
        "gpu_energy_joules": round(energy_joules, 4),
        "gpu_energy_kwh": energy_kwh,
        "gpu_energy_attribution": "per_request_window",
        "gpu_sample_count": gpu_stats.get("gpu_sample_count", 0),
        "estimated_cost_per_1m_output_tokens": round(cost_per_million, 4),
        "server_timings": server_timings,
        "output": "".join(output_parts),
        "status": "success",
    }

    if publish_metrics:
        send_metrics_to_prometheus(result, endpoints.exporter)

    return result
