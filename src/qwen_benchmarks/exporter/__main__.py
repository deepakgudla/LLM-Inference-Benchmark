"""Entry point: `qwen-exporter` or `python -m qwen_benchmarks.exporter`."""

from qwen_benchmarks.constants import ALLOWED_CONCURRENCY
from qwen_benchmarks.exporter.app import create_app
from qwen_benchmarks.exporter.config import Settings
from qwen_benchmarks.exporter.gpu_monitor import start_gpu_monitor


def main() -> None:
    settings = Settings.from_env()
    if settings.gpu_sample_interval <= 0:
        raise SystemExit("GPU_SAMPLE_INTERVAL must be greater than zero")

    start_gpu_monitor(settings.gpu_sample_interval)

    print(f"Starting exporter on port {settings.port}")
    print(
        f"Goodput SLO: TTFT <= {settings.max_ttft_ms} ms, "
        f"TPOT <= {settings.max_tpot_ms} ms, E2E <= {settings.max_e2e_ms} ms"
    )
    levels = sorted(str(level) for level in ALLOWED_CONCURRENCY)
    print(f"Accepted concurrency labels: {', '.join(levels)}")

    create_app(settings).run(host="0.0.0.0", port=settings.port, threaded=True)


if __name__ == "__main__":
    main()
