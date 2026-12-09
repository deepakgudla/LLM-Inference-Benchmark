"""Flask application that receives benchmark results and exposes Prometheus metrics."""

from qwen_benchmarks.exporter.app import create_app

__all__ = ["create_app"]
