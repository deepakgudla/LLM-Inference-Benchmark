"""Time to first token, measured against a llama-server started per model."""

import http.client
import json
import os
import random
import statistics
import subprocess
import time

from qwen_benchmarks.engine.config import MODELS, REPEATS, SIZES, TTFT_PORT, model_path
from qwen_benchmarks.engine.system import cool_down, healthy, port_in_use


def request_once(prompt_ids, port=TTFT_PORT):
    body = json.dumps(
        {
            "prompt": prompt_ids,
            "n_predict": 8,
            "stream": True,
            "cache_prompt": False,
            "ignore_eos": True,
            "temperature": 0,
        }
    ).encode()
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
    connection.connect()
    start = time.perf_counter()
    connection.request(
        "POST", "/completion", body=body, headers={"Content-Type": "application/json"}
    )
    response = connection.getresponse()
    if response.status != 200:
        raise RuntimeError(f"HTTP {response.status}: {response.read()[:300]}")
    first, timings = None, None
    while True:
        line = response.readline()
        if not line:
            break
        if not line.startswith(b"data: "):
            continue
        if first is None:
            first = time.perf_counter() - start
        event = json.loads(line[6:])
        if event.get("stop"):
            timings = event.get("timings")
            break
    connection.close()
    return first * 1000, timings


def run_ttft(model_dir, server, out_json, log_dir, force=False):
    if os.path.exists(out_json) and not force:
        print(f"[ttft]       reuse {out_json}")
        return
    if port_in_use(TTFT_PORT):
        raise RuntimeError(f"port {TTFT_PORT} already in use")
    rng = random.Random(1)
    prompts = {
        size: [[rng.randrange(1000, 100000) for _ in range(size)] for _ in range(REPEATS + 1)]
        for size in SIZES
    }
    results = []
    for name in MODELS:
        cool_down()
        log_path = os.path.join(log_dir, f"ttft-server-{name}.log")
        print(f"[ttft]       {name}")
        with open(log_path, "w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [
                    server,
                    "-m",
                    model_path(model_dir, name),
                    "-ngl",
                    "99",
                    "-c",
                    "4096",
                    "-np",
                    "1",
                    "-ub",
                    "512",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(TTFT_PORT),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(600):
                    if process.poll() is not None:
                        raise RuntimeError(f"server exited early, see {log_path}")
                    if healthy(TTFT_PORT):
                        break
                    time.sleep(0.5)
                else:
                    raise RuntimeError("server did not become ready")
                for size in SIZES:
                    request_once(prompts[size][0])  # warm-up, not counted
                    ttft, server_ms, processed = [], [], set()
                    for prompt in prompts[size][1:]:
                        first_ms, timings = request_once(prompt)
                        ttft.append(first_ms)
                        server_ms.append(timings["prompt_ms"])
                        processed.add((timings["prompt_n"], timings.get("cache_n", 0)))
                    row = {
                        "model": name,
                        "prompt_tokens": size,
                        "ttft_ms": statistics.mean(ttft),
                        "ttft_sd": statistics.stdev(ttft),
                        "server_prompt_ms": statistics.mean(server_ms),
                        "processed_and_cached": sorted(processed),
                        "all_ttft_ms": ttft,
                    }
                    results.append(row)
                    print(
                        f"   {name:7s} {size:5d} tok | "
                        f"TTFT {row['ttft_ms']:8.1f} +/- {row['ttft_sd']:6.1f} ms | "
                        f"server {row['server_prompt_ms']:8.1f} ms",
                        flush=True,
                    )
            finally:
                process.terminate()
                process.wait(timeout=60)
    with open(out_json, "w", encoding="utf-8") as out:
        json.dump(results, out, indent=2)
