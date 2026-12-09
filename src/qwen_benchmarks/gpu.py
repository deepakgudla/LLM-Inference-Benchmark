"""Single reading of GPU utilization, memory and power through nvidia-smi."""

import csv
import math
import subprocess
from typing import NamedTuple


class GpuReading(NamedTuple):
    utilization_percent: float
    memory_mb: float
    power_w: float


def read_gpu(timeout: float) -> GpuReading:
    """Return the current reading of the first GPU.

    Raises on a missing or failing nvidia-smi, or on unusable output.
    """
    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=utilization.gpu,memory.used,power.draw",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )

    rows = list(csv.reader(result.stdout.strip().splitlines()))
    if not rows or len(rows[0]) < 3:
        raise ValueError("Unexpected nvidia-smi output")

    values = [float(value.strip()) for value in rows[0][:3]]
    if not all(math.isfinite(value) and value >= 0 for value in values):
        raise ValueError("Invalid GPU measurement")

    return GpuReading(*values)
