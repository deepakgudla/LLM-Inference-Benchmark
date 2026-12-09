"""Continuous GPU sampling that feeds the GPU gauges and the energy counter."""

import threading
import time

from qwen_benchmarks.exporter import metrics
from qwen_benchmarks.gpu import read_gpu


def monitor_gpu(interval: float) -> None:
    """Sample the GPU forever. Intended to run in a daemon thread."""
    previous_time = None
    previous_power = None

    while True:
        now = time.monotonic()

        try:
            reading = read_gpu(timeout=3)

            metrics.gpu_utilization.set(reading.utilization_percent)
            metrics.gpu_memory.set(reading.memory_mb)
            metrics.gpu_power.set(reading.power_w)
            metrics.gpu_sampler_up.set(1)

            if previous_time is not None:
                elapsed = now - previous_time
                average_power = (previous_power + reading.power_w) / 2
                if elapsed > 0:
                    metrics.gpu_energy_total.inc(average_power * elapsed)

            previous_time = now
            previous_power = reading.power_w

        except Exception as exc:
            metrics.gpu_sampler_up.set(0)
            print(f"GPU sampler error: {exc}")

        time.sleep(interval)


def start_gpu_monitor(interval: float) -> threading.Thread:
    thread = threading.Thread(target=monitor_gpu, args=(interval,), daemon=True)
    thread.start()
    return thread
