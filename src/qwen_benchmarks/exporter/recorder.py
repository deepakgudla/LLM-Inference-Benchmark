"""Turns validated payloads into metric updates."""

from qwen_benchmarks.exporter import metrics
from qwen_benchmarks.exporter.config import Settings


def record_observation(observation: dict, settings: Settings) -> None:
    labels = observation["labels"]
    ttft_ms = observation["ttft_ms"]
    tpot_ms = observation["tpot_ms"]
    e2e_ms = observation["e2e_ms"]
    completion_count = observation["completion_tokens"]
    energy_joules = observation["gpu_energy_joules"]

    metrics.ttft.labels(**labels).observe(ttft_ms / 1000)
    metrics.tpot.labels(**labels).observe(tpot_ms / 1000)
    metrics.e2e_latency.labels(**labels).observe(e2e_ms / 1000)

    for value in observation["itl_ms"]:
        metrics.itl.labels(**labels).observe(value / 1000)

    metrics.prompt_tokens.labels(**labels).inc(observation["prompt_tokens"])
    metrics.completion_tokens.labels(**labels).inc(completion_count)
    metrics.requests_completed.labels(**labels).inc()
    metrics.last_request_gpu_energy.labels(**labels).set(energy_joules)

    per_token_energy = energy_joules / completion_count if completion_count else 0.0
    metrics.gpu_energy_per_output_token.labels(**labels).set(per_token_energy)

    if (
        ttft_ms <= settings.max_ttft_ms
        and tpot_ms <= settings.max_tpot_ms
        and e2e_ms <= settings.max_e2e_ms
    ):
        metrics.goodput_requests.labels(**labels).inc()


def record_failure(labels: dict, reason: str) -> None:
    metrics.requests_failed.labels(**labels).inc()
    metrics.failure_reasons.labels(**labels, reason=reason).inc()
