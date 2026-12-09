"""Sends benchmark results and failures to the exporter."""

import json

import requests


def failure_reason(exc):
    if isinstance(exc, requests.Timeout):
        return "timeout"
    if isinstance(exc, requests.ConnectionError):
        return "connection_error"
    if isinstance(exc, requests.HTTPError):
        return "http_error"
    if isinstance(exc, (json.JSONDecodeError, ValueError)):
        return "invalid_response"
    return "other"


def send_metrics_to_prometheus(result, exporter_url):
    payload = {
        "ttft_ms": result["TTFT_ms"],
        "tpot_ms": result["TPOT_ms"],
        "e2e_ms": result["E2E_ms"],
        "prompt_tokens": result["prompt_tokens"],
        "completion_tokens": result["completion_tokens"],
        "itl_ms": result["itl_values_ms"],
        "gpu_energy_joules": result["gpu_energy_joules"],
        "model": result["model"],
        "quantization": result["quantization"],
        "concurrency": str(result["concurrency"]),
    }

    try:
        response = requests.post(
            f"{exporter_url}/observe",
            json=payload,
            timeout=3,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"Prometheus exporter unavailable: {exc}")


def report_failed_request(metadata, exc, exporter_url):
    payload = {
        "model": metadata["model"],
        "quantization": metadata["quantization"],
        "concurrency": str(metadata["concurrency"]),
        "reason": failure_reason(exc),
    }

    try:
        response = requests.post(
            f"{exporter_url}/failure",
            json=payload,
            timeout=3,
        )
        response.raise_for_status()
    except requests.RequestException as report_exc:
        print(f"Could not report failed request: {report_exc}")
