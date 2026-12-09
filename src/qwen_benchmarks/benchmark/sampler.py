"""GPU sampling over a measurement window (one request or one concurrent wave)."""

import statistics
import threading
import time

from qwen_benchmarks.gpu import read_gpu


class GPUSampler:
    """Samples GPU utilization, memory and power during a measurement window."""

    def __init__(self, interval=0.25):
        self.interval = interval
        self.samples = []
        self.running = False
        self.thread = None
        self.lock = threading.Lock()

    def sample(self):
        while self.running:
            try:
                reading = read_gpu(timeout=2)

                with self.lock:
                    self.samples.append(
                        {
                            "time": time.perf_counter(),
                            "util": reading.utilization_percent,
                            "memory_mb": reading.memory_mb,
                            "power_w": reading.power_w,
                        }
                    )

            except Exception as exc:
                print(f"GPU sampling error: {exc}")

            time.sleep(self.interval)

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()

    def summary(self):
        with self.lock:
            samples = list(self.samples)

        if not samples:
            return {
                "gpu_util_avg": 0.0,
                "gpu_memory_avg_mb": 0.0,
                "gpu_memory_peak_mb": 0.0,
                "gpu_power_avg_w": 0.0,
                "gpu_energy_joules": 0.0,
                "gpu_energy_kwh": 0.0,
                "gpu_sample_count": 0,
            }

        energy_joules = 0.0
        for previous, current in zip(samples, samples[1:], strict=False):
            elapsed = current["time"] - previous["time"]
            average_power = (previous["power_w"] + current["power_w"]) / 2
            if elapsed > 0:
                energy_joules += average_power * elapsed

        return {
            "gpu_util_avg": statistics.mean(item["util"] for item in samples),
            "gpu_memory_avg_mb": statistics.mean(item["memory_mb"] for item in samples),
            "gpu_memory_peak_mb": max(item["memory_mb"] for item in samples),
            "gpu_power_avg_w": statistics.mean(item["power_w"] for item in samples),
            "gpu_energy_joules": energy_joules,
            "gpu_energy_kwh": energy_joules / 3_600_000,
            "gpu_sample_count": len(samples),
        }
