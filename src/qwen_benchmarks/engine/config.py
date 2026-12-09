"""Constants for the engine benchmarks."""

import os

MODELS = ["BF16", "F16", "Q8_0", "Q4_K_M"]
SIZES = [32, 128, 512, 2048]
REPEATS = 5
TTFT_PORT = 8177
MEM_PORT = 8080
COOL_TO_C = 65
UNSTABLE_SD = 0.15  # sd/mean above this -> "no reliable result"
OUTLIER_X = 1.25  # max above this * median -> footnote


def model_path(model_dir, name):
    return os.path.join(model_dir, f"Qwen3-1.7B-{name}.gguf")
