"""Check the running stack: GPU, llama-server, exporter, Prometheus and Grafana.

qwen-doctor                  check what is running
qwen-doctor --smoke          first run a short benchmark, then check
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time

import requests

from qwen_benchmarks.gpu import read_gpu

DATASOURCE_UID = "eg49k5mxzbq4gb"
DASHBOARD_TITLE = "Qwen LLM Inference Benchmark"
LABELS = {"model", "quantization", "concurrency"}

HISTOGRAMS = ("llm_ttft_seconds", "llm_tpot_seconds", "llm_e2e_latency_seconds")
HISTOGRAMS += ("llm_chunk_interarrival_seconds",)
REQUEST_METRICS = tuple(f"{name}_{part}" for name in HISTOGRAMS for part in ("bucket", "count"))
REQUEST_METRICS += tuple(f"{name}_sum" for name in HISTOGRAMS)
REQUEST_METRICS += (
    "llm_requests_completed_total",
    "llm_prompt_tokens_total",
    "llm_completion_tokens_total",
    "llm_last_request_gpu_energy_joules",
    "llm_gpu_energy_per_output_token_joules",
)
# These appear only once something has happened.
OPTIONAL_METRICS = (
    "llm_goodput_requests_total",
    "llm_requests_failed_total",
    "llm_request_failures_by_reason_total",
)
GPU_METRICS = (
    "llm_gpu_utilization_percent",
    "llm_gpu_memory_used_mb",
    "llm_gpu_power_watts",
    "llm_gpu_energy_joules_total",
    "llm_gpu_sampler_up",
)


class Report:
    def __init__(self):
        self.failures = 0

    def line(self, status, message):
        self.failures += status == "FAIL"
        print(f"[{status:4}] {message}")

    def check(self, name, test, hint):
        """Run `test`; it returns a detail string or raises."""
        try:
            self.line("OK", f"{name}: {test()}")
            return True
        except Exception as exc:
            self.line("FAIL", f"{name}: {exc}\n       -> {hint}")
            return False


def get_json(url, **kwargs):
    response = requests.get(url, timeout=5, **kwargs)
    response.raise_for_status()
    return response.json()


def check_gpu():
    reading = read_gpu(timeout=5)
    return f"{reading.memory_mb:.0f} MiB in use, {reading.power_w:.0f} W"


def check_exporter(url):
    health = get_json(f"{url}/health")
    if not health.get("gpu_sampler"):
        raise RuntimeError("running, but its GPU sampler is failing")
    return "healthy, GPU sampler working"


def check_target(url):
    targets = get_json(f"{url}/api/v1/targets")["data"]["activeTargets"]
    mine = [t for t in targets if t["labels"].get("job") == "qwen-inference-exporter"]
    if not mine:
        raise RuntimeError("no qwen-inference-exporter job")
    if mine[0]["health"] != "up":
        raise RuntimeError(f"target is {mine[0]['health']}: {mine[0].get('lastError')}")
    return "exporter target is up"


def check_metrics(report, url):
    def series(name):
        reply = get_json(f"{url}/api/v1/query", params={"query": name})
        return reply["data"]["result"]

    groups = (
        (GPU_METRICS, set(), "FAIL"),
        (REQUEST_METRICS, LABELS, "FAIL"),
        (OPTIONAL_METRICS, LABELS, "WARN"),
    )
    for names, labels, missing_status in groups:
        for name in names:
            found = series(name)
            if not found:
                report.line(missing_status, f"{name}: no data")
                continue
            lacking = labels - set(found[0]["metric"])
            if lacking:
                report.line("FAIL", f"{name}: missing labels {sorted(lacking)}")
            else:
                report.line("OK", f"{name}: {len(found)} series")


def check_grafana(report, url, auth):
    def datasource():
        base = f"{url}/api/datasources/uid/{DATASOURCE_UID}"
        get_json(base, auth=auth)
        return get_json(f"{base}/health", auth=auth).get("message", "healthy")

    def dashboard():
        found = get_json(f"{url}/api/search", params={"query": DASHBOARD_TITLE}, auth=auth)
        if not found:
            raise RuntimeError("not found")
        return "provisioned (open it and confirm the panels draw)"

    hint = "see docs/monitoring.md; set GRAFANA_USER and GRAFANA_PASSWORD if changed"
    report.check("Grafana data source", datasource, hint)
    report.check("Grafana dashboard", dashboard, hint)


def run_smoke(args):
    with tempfile.TemporaryDirectory() as directory:
        command = [sys.executable, "-m", "qwen_benchmarks.benchmark"]
        command += ["--runs", "2", "--max-tokens", "64", "--concurrency-levels", "1,2"]
        command += ["--server", args.server, "--exporter", args.exporter]
        command += ["--output-dir", directory]
        subprocess.run(command, check=True)
    return "short benchmark completed"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--smoke", action="store_true", help="run a short benchmark first")
    parser.add_argument("--server", default="http://127.0.0.1:8080")
    parser.add_argument("--exporter", default="http://127.0.0.1:8000")
    parser.add_argument("--prometheus", default="http://127.0.0.1:9090")
    parser.add_argument("--grafana", default="http://127.0.0.1:3000")
    parser.add_argument("--skip-grafana", action="store_true")
    args = parser.parse_args()
    auth = (os.getenv("GRAFANA_USER", "admin"), os.getenv("GRAFANA_PASSWORD", "grafana"))

    report = Report()
    report.check("GPU", check_gpu, "nvidia-smi must work in this terminal")
    server_up = report.check(
        "llama-server",
        lambda: get_json(f"{args.server}/health").get("status", "ok"),
        "start llama-server (docs/setup.md)",
    )
    exporter_up = report.check(
        "Exporter", lambda: check_exporter(args.exporter), "start qwen-exporter"
    )

    if args.smoke:
        if server_up and exporter_up:
            report.check("Smoke test", lambda: run_smoke(args), "read the benchmark output")
            print("Waiting for Prometheus to scrape...")
            time.sleep(12)
        else:
            report.line("FAIL", "Smoke test skipped: server and exporter must be running")

    if report.check("Prometheus", lambda: check_target(args.prometheus), "make monitoring-up"):
        check_metrics(report, args.prometheus)

    if not args.skip_grafana:
        check_grafana(report, args.grafana, auth)

    print(f"\n{report.failures} check(s) failed.")
    sys.exit(1 if report.failures else 0)


if __name__ == "__main__":
    main()
