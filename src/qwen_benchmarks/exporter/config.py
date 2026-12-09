"""Exporter settings, read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    port: int = 8000
    gpu_sample_interval: float = 1.0
    max_ttft_ms: float = 500.0
    max_tpot_ms: float = 30.0
    max_e2e_ms: float = 10000.0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            port=int(os.getenv("EXPORTER_PORT", cls.port)),
            gpu_sample_interval=float(os.getenv("GPU_SAMPLE_INTERVAL", cls.gpu_sample_interval)),
            max_ttft_ms=float(os.getenv("MAX_TTFT_MS", cls.max_ttft_ms)),
            max_tpot_ms=float(os.getenv("MAX_TPOT_MS", cls.max_tpot_ms)),
            max_e2e_ms=float(os.getenv("MAX_E2E_MS", cls.max_e2e_ms)),
        )
