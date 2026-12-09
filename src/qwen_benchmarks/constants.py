"""Values shared by the benchmark client and the exporter."""

# Finite label values protect Prometheus from unbounded time-series growth.
ALLOWED_CONCURRENCY = (1, 2, 4, 8, 16)
ALLOWED_QUANTIZATIONS = ("Q4_K_M", "Q5_K_M", "Q8_0", "F16")
FAILURE_REASONS = ("http_error", "timeout", "connection_error", "invalid_response", "other")

DEFAULT_MODEL = "qwen3.5-4b"
DEFAULT_QUANTIZATION = "Q4_K_M"
