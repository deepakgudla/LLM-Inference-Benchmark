"""Prometheus metric definitions. Metric names are used by the Grafana dashboard."""

from prometheus_client import Counter, Gauge, Histogram

EXPERIMENT_LABELS = ("model", "quantization", "concurrency")


# Latency histograms (observations are in seconds)

ttft = Histogram(
    "llm_ttft_seconds",
    "Client-observed time to first output chunk",
    labelnames=EXPERIMENT_LABELS,
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10),
)

tpot = Histogram(
    "llm_tpot_seconds",
    "Per-output-token latency; server timing preferred, chunk timing fallback",
    labelnames=EXPERIMENT_LABELS,
    buckets=(0.005, 0.01, 0.015, 0.02, 0.03, 0.05, 0.1, 0.2, 0.5, 1),
)

e2e_latency = Histogram(
    "llm_e2e_latency_seconds",
    "End-to-end client-observed request latency",
    labelnames=EXPERIMENT_LABELS,
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 30, 60, 120),
)

itl = Histogram(
    "llm_chunk_interarrival_seconds",
    "Time between streamed text chunk arrivals; not token-level ITL",
    labelnames=EXPERIMENT_LABELS,
    buckets=(0.001, 0.005, 0.01, 0.02, 0.03, 0.05, 0.1, 0.2, 0.5, 1),
)


# Request and token counters

requests_completed = Counter(
    "llm_requests_completed_total",
    "Successfully completed benchmark requests",
    labelnames=EXPERIMENT_LABELS,
)

requests_failed = Counter(
    "llm_requests_failed_total",
    "Failed benchmark requests",
    labelnames=EXPERIMENT_LABELS,
)

failure_reasons = Counter(
    "llm_request_failures_by_reason_total",
    "Failed requests grouped by bounded failure category",
    labelnames=(*EXPERIMENT_LABELS, "reason"),
)

goodput_requests = Counter(
    "llm_goodput_requests_total",
    "Requests meeting all configured latency SLOs",
    labelnames=EXPERIMENT_LABELS,
)

prompt_tokens = Counter(
    "llm_prompt_tokens_total",
    "Total prompt tokens processed",
    labelnames=EXPERIMENT_LABELS,
)

completion_tokens = Counter(
    "llm_completion_tokens_total",
    "Total generated completion tokens",
    labelnames=EXPERIMENT_LABELS,
)


# GPU metrics

gpu_utilization = Gauge(
    "llm_gpu_utilization_percent",
    "GPU utilization percentage",
)

gpu_memory = Gauge(
    "llm_gpu_memory_used_mb",
    "GPU memory used in MB",
)

gpu_power = Gauge(
    "llm_gpu_power_watts",
    "GPU power draw in watts",
)

gpu_energy_total = Counter(
    "llm_gpu_energy_joules_total",
    "Estimated cumulative GPU energy from exporter sampling",
)

last_request_gpu_energy = Gauge(
    "llm_last_request_gpu_energy_joules",
    "Estimated GPU energy attributed to the latest request or wave share",
    labelnames=EXPERIMENT_LABELS,
)

gpu_energy_per_output_token = Gauge(
    "llm_gpu_energy_per_output_token_joules",
    "Estimated GPU energy per generated output token",
    labelnames=EXPERIMENT_LABELS,
)

gpu_sampler_up = Gauge(
    "llm_gpu_sampler_up",
    "Whether GPU sampling is working",
)
