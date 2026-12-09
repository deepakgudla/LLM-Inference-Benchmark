"""Guards against the dashboard, data source and exporter drifting apart."""

import json
import re
from pathlib import Path

from prometheus_client import generate_latest

from qwen_benchmarks.exporter import create_app, recorder
from qwen_benchmarks.exporter.config import Settings

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = (ROOT / "grafana/dashboards/qwen_inference.json").read_text(encoding="utf-8")


def test_dashboard_uses_provisioned_datasource():
    datasources = (ROOT / "grafana/datasources.yml").read_text(encoding="utf-8")
    uid = re.search(r"uid: (\S+)", datasources).group(1)
    names = set()

    def walk(node):
        if isinstance(node, dict):
            if "datasource" in node:
                names.add(node["datasource"]["name"])
            node = list(node.values())
        if isinstance(node, list):
            for child in node:
                walk(child)

    walk(json.loads(DASHBOARD))
    assert names - {"-- Grafana --"} == {uid}


def test_dashboard_metrics_exist():
    create_app(Settings())
    labels = {"model": "m", "quantization": "F16", "concurrency": "1"}
    recorder.record_observation(
        {
            "labels": labels,
            "ttft_ms": 1.0,
            "tpot_ms": 1.0,
            "e2e_ms": 1.0,
            "prompt_tokens": 1,
            "completion_tokens": 1,
            "itl_ms": [1.0],
            "gpu_energy_joules": 1.0,
        },
        Settings(),
    )
    recorder.record_failure(labels, "other")
    exposed = generate_latest().decode()

    for name in set(re.findall(r"llm_[a-z0-9_]+", DASHBOARD)):
        assert re.search(rf"^{name}[ {{]", exposed, re.MULTILINE), name
