import pytest
from prometheus_client import REGISTRY

from qwen_benchmarks.exporter import create_app
from qwen_benchmarks.exporter.config import Settings

OBSERVATION = {
    "ttft_ms": 100,
    "tpot_ms": 10,
    "e2e_ms": 1000,
    "prompt_tokens": 5,
    "completion_tokens": 20,
}


@pytest.fixture
def client():
    return create_app(Settings()).test_client()


def sample(name, model):
    labels = {"model": model, "quantization": "Q4_K_M", "concurrency": "1"}
    return REGISTRY.get_sample_value(name, labels) or 0


def test_rejects_bad_input(client):
    assert client.post("/observe", json={}).status_code == 400
    assert client.post("/failure", json={"concurrency": "3"}).status_code == 400
    assert client.post("/failure", json={"reason": "nope"}).status_code == 400


def test_records_observation_and_goodput(client):
    response = client.post("/observe", json={**OBSERVATION, "model": "fast"})

    assert response.status_code == 200
    assert sample("llm_requests_completed_total", "fast") == 1
    assert sample("llm_goodput_requests_total", "fast") == 1


def test_slow_request_is_not_goodput(client):
    client.post("/observe", json={**OBSERVATION, "model": "slow", "ttft_ms": 501})

    assert sample("llm_requests_completed_total", "slow") == 1
    assert sample("llm_goodput_requests_total", "slow") == 0


def test_health_and_metrics(client):
    assert client.get("/health").get_json()["status"] == "healthy"
    assert b"llm_ttft_seconds" in client.get("/metrics").data
