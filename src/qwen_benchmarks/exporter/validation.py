"""Validation of incoming request payloads."""

import math
import re

from qwen_benchmarks.constants import (
    ALLOWED_CONCURRENCY,
    ALLOWED_QUANTIZATIONS,
    DEFAULT_MODEL,
    DEFAULT_QUANTIZATION,
    FAILURE_REASONS,
)

MODEL_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,48}$")
CONCURRENCY_LABELS = {str(level) for level in ALLOWED_CONCURRENCY}

LATENCY_FIELDS = ("ttft_ms", "tpot_ms", "e2e_ms")
TOKEN_FIELDS = ("prompt_tokens", "completion_tokens")


class ValidationError(ValueError):
    """Invalid client payload. `details` is merged into the JSON error response."""

    def __init__(self, message: str, **details):
        super().__init__(message)
        self.details = details


def valid_number(value) -> bool:
    try:
        number = float(value)
        return math.isfinite(number) and number >= 0
    except (TypeError, ValueError, OverflowError):
        return False


def valid_integer(value) -> bool:
    if isinstance(value, bool):
        return False
    try:
        number = int(value)
        return number >= 0 and str(number) == str(value)
    except (TypeError, ValueError, OverflowError):
        return False


def parse_labels(data: dict) -> dict:
    model = data.get("model", DEFAULT_MODEL)
    quantization = data.get("quantization", DEFAULT_QUANTIZATION)
    concurrency = str(data.get("concurrency", "1"))

    if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
        raise ValidationError("Invalid model label (1-48 letters, digits, '.', '_' or '-')")

    if quantization not in ALLOWED_QUANTIZATIONS:
        raise ValidationError(f"quantization must be one of {sorted(ALLOWED_QUANTIZATIONS)}")

    if concurrency not in CONCURRENCY_LABELS:
        raise ValidationError(f"concurrency must be one of {sorted(CONCURRENCY_LABELS)}")

    return {"model": model, "quantization": quantization, "concurrency": concurrency}


def parse_observation(data) -> dict:
    """Validate an /observe payload and convert its values to numbers."""
    if not isinstance(data, dict):
        raise ValidationError("Expected a JSON object")

    missing = [key for key in LATENCY_FIELDS + TOKEN_FIELDS if key not in data]
    if missing:
        raise ValidationError("Missing required fields", missing=missing)

    for key in LATENCY_FIELDS:
        if not valid_number(data[key]):
            raise ValidationError(f"Invalid {key}")

    for key in TOKEN_FIELDS:
        if not valid_integer(data[key]):
            raise ValidationError(f"Invalid {key}")

    labels = parse_labels(data)

    itl_values = data.get("itl_ms", [])
    if not isinstance(itl_values, list):
        raise ValidationError("itl_ms must be a list")
    if not all(valid_number(value) for value in itl_values):
        raise ValidationError("Invalid itl_ms values")

    energy = data.get("gpu_energy_joules", 0)
    if not valid_number(energy):
        raise ValidationError("Invalid gpu_energy_joules")

    return {
        "labels": labels,
        **{key: float(data[key]) for key in LATENCY_FIELDS},
        **{key: int(data[key]) for key in TOKEN_FIELDS},
        "itl_ms": [float(value) for value in itl_values],
        "gpu_energy_joules": float(energy),
    }


def parse_failure(data) -> tuple[dict, str]:
    """Validate a /failure payload and return (labels, reason)."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValidationError("Expected a JSON object")

    labels = parse_labels(data)

    reason = data.get("reason", "other")
    if reason not in FAILURE_REASONS:
        raise ValidationError(f"reason must be one of {sorted(FAILURE_REASONS)}")

    return labels, reason
