"""Benchmark defaults."""

from typing import NamedTuple

DEFAULT_SERVER = "http://127.0.0.1:8080"
DEFAULT_EXPORTER = "http://127.0.0.1:8000"

DEFAULT_PROMPTS = [
    "Explain CUDA parallel programming in 200 words.",
    "Write a Go program implementing a binary search tree.",
    "Explain the difference between prefill and decode in LLM inference.",
]


class Endpoints(NamedTuple):
    server: str = DEFAULT_SERVER
    exporter: str = DEFAULT_EXPORTER
