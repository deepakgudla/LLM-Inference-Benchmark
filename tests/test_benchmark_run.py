"""Failed rows, partial results and workload options, without a real server."""

import csv
import json
import sys

import pytest
import requests

from qwen_benchmarks.benchmark import cli, runner
from qwen_benchmarks.benchmark.server_info import find_server_command, redact
from qwen_benchmarks.benchmark.workload import load_prompts, wave_prompts

INFO = {
    "llama_build": "b1",
    "server_model_path": "m.gguf",
    "server_total_slots": 4,
    "server_context_per_slot": 2048,
    "server_command": "llama-server --port 8080",
}


def ok_result(prompt, max_tokens, temperature, tariff, metadata, endpoints, **kwargs):
    return {
        "prompt": prompt,
        **metadata,
        "completion_tokens": 4,
        "TTFT_ms": 1.0,
        "TPOT_ms": 1.0,
        "E2E_ms": 2.0,
        "output_tokens_per_second": 9.0,
        "status": "success",
    }


def run_cli(monkeypatch, tmp_path, request, *options):
    monkeypatch.setattr(cli, "check_server", lambda server: None)
    monkeypatch.setattr(cli, "get_server_info", lambda server, command: INFO)
    monkeypatch.setattr(cli, "benchmark_request", ok_result)
    monkeypatch.setattr(runner, "benchmark_request", request)
    monkeypatch.setattr(runner, "send_metrics_to_prometheus", lambda *args: None)
    argv = ["qwen-bench", "--runs", "1", "--output-dir", str(tmp_path), *options]
    monkeypatch.setattr(sys, "argv", argv)
    cli.main()


def saved(tmp_path):
    [run] = tmp_path.glob("benchmark_results_*")
    with (run / "benchmark_results.csv").open() as file:
        rows = list(csv.DictReader(file))
    return rows, json.loads((run / "experiment_metadata.json").read_text())


def failing_on(word, error):
    def request(prompt, *args, **kwargs):
        if word in prompt:
            raise error
        return ok_result(prompt, *args, **kwargs)

    return request


def test_failed_requests_become_rows_and_the_run_continues(monkeypatch, tmp_path):
    request = failing_on("CUDA", requests.Timeout("slow"))
    run_cli(monkeypatch, tmp_path, request, "--concurrency-levels", "2")

    rows, metadata = saved(tmp_path)
    failed = [row for row in rows if row["status"] == "failed"]

    assert len(rows) == 5  # 3 sequential + one wave of 2
    assert len(failed) == 3
    assert {row["error_type"] for row in failed} == {"timeout"}
    assert metadata["run_status"] == "completed"
    assert metadata["llama_build"] == "b1"
    assert metadata["server_command"] == "llama-server --port 8080"


def test_interrupt_keeps_partial_results(monkeypatch, tmp_path):
    request = failing_on("binary search", KeyboardInterrupt())

    with pytest.raises(SystemExit) as stopped:
        run_cli(monkeypatch, tmp_path, request, "--mode", "sequential")

    rows, metadata = saved(tmp_path)
    assert stopped.value.code == 130
    assert len(rows) == 1
    assert metadata["run_status"] == "interrupted"


def test_prompt_file_and_mix(tmp_path):
    path = tmp_path / "prompts.jsonl"
    path.write_text('plain text\n\n{"prompt": "short", "max_tokens": 8}\n')
    first, second = load_prompts(path)

    assert (first.text, first.max_tokens) == ("plain text", None)
    assert (second.text, second.max_tokens) == ("short", 8)
    assert wave_prompts([first, second], 3, 1, "mixed") == [first, second, first]
    assert wave_prompts([first, second], 2, 2, "same") == [second, second]


def test_server_command_is_found_and_secrets_hidden(tmp_path):
    process = tmp_path / "42"
    process.mkdir()
    argv = ["/opt/llama-server", "--port", "8080", "--api-key", "s3cret"]
    (process / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")

    command = find_server_command("http://127.0.0.1:8080", proc=tmp_path)

    assert command == "/opt/llama-server --port 8080 --api-key REDACTED"
    assert redact(["--hf-token=abc"]) == ["--hf-token=REDACTED"]
