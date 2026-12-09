# Architecture

- [Goals](#goals)
- [Scope](#scope)
- [System overview](#system-overview)
- [Life of a benchmark request](#life-of-a-benchmark-request)
- [Two GPU sampling paths](#two-gpu-sampling-paths)
- [Code map](#code-map)
- [Design decisions](#design-decisions)

## Goals

The project brings together four parts of inference engineering:

1. **Inference serving:** run a local Qwen model through `llama.cpp`'s `llama-server`.
2. **Performance benchmarking:** measure streaming latency, token throughput and the effect of
   simultaneous HTTP clients.
3. **GPU observability:** sample utilization, VRAM and power with `nvidia-smi`, and estimate energy.
4. **Metrics and dashboards:** publish observations to a Flask exporter, scrape them with
   Prometheus and view them in Grafana.

Questions it is meant to answer:

- How quickly does the model produce its first output?
- How much time does generation take per token?
- How does end-to-end latency change under concurrent requests?
- Does aggregate output throughput improve as concurrency rises?
- How much VRAM is used by each workload?
- What happens to GPU utilization and power under load?
- Can results be kept as structured CSV and JSON?

## Scope

Local, single-GPU experimentation. The HTTP benchmark uses the OpenAI-compatible streaming
chat completions API of a running `llama-server`. It is not a distributed load-testing framework
and does not measure isolated per-request GPU power.

## System overview

```text
                      qwen-bench
                          |
                          |  HTTP streaming  POST /v1/chat/completions
                          v
                  llama-server :8080  (Qwen 3.5 4B GGUF)
                          |
                          v
                   NVIDIA GPU / CUDA
                          |
                     nvidia-smi
                  /                 \
     qwen-bench sampler         qwen-exporter sampler
     (per request or wave)      (continuous)
             |                         |
             | POST /observe           |
             | POST /failure           |
             v                         v
                 qwen-exporter :8000
                          ^
                          |  GET /metrics (scrape)
                   Prometheus :9090
                          ^
                          |  PromQL
                    Grafana :3000
```

| Component | Responsibility |
|---|---|
| `llama-server` | Serves the GGUF model and performs inference |
| `qwen-bench` | Runs sequential and concurrent HTTP workloads, saves results |
| `qwen-exporter` | Validates observations and exposes Prometheus metrics |
| `qwen-charts` | Draws charts from a saved run |
| `qwen-engine-bench` | Runs `llama.cpp` tools directly and writes a report |
| Prometheus | Scrapes and stores exporter metrics |
| Grafana | Shows latency, throughput, failures and GPU telemetry |
| `nvidia-smi` | Source of GPU readings |

`qwen-engine-bench` is independent of the rest: it starts its own servers and does not publish to
Prometheus.

## Life of a benchmark request

1. `benchmark/cli.py` checks the server (`/health`, then `/v1/models`) and sends one warm-up request.
2. `benchmark/runner.py` schedules requests one at a time or in simultaneous waves.
3. `benchmark/client.py` streams the response and timestamps every non-empty chunk.
4. `benchmark/sampler.py` samples the GPU for the same window.
5. `benchmark/publisher.py` posts the measurements to `/observe`, or the error type to `/failure`.
6. `exporter/validation.py` checks the payload and `exporter/recorder.py` updates the metrics.
7. After all requests, `benchmark/results.py` writes JSON and CSV.

If the exporter is not running, the benchmark prints a warning and still saves its files.

## Two GPU sampling paths

| | Benchmark sampler | Exporter sampler |
|---|---|---|
| Window | One sequential request, or one concurrent wave | The whole life of the process |
| Interval | 250 ms | 1 s (`GPU_SAMPLE_INTERVAL`) |
| Output | Result files | Gauges and an energy counter |

These are different measurement windows. Do not treat their numbers as interchangeable.

## Code map

All code is under `src/qwen_benchmarks/`.

| Module | Contents |
|---|---|
| `constants.py` | Allowed concurrency levels, quantizations, failure reasons, default labels |
| `gpu.py` | `read_gpu()`: one validated `nvidia-smi` reading |
| `make_charts.py` | Summary table, charts and run comparison |
| `doctor.py` | Live check of the whole stack |
| `benchmark/workload.py` | Prompt files, request order, wave prompt mix |
| `benchmark/server_info.py` | Build details and server command |
| `benchmark/cli.py` | Arguments, server check, warm-up, orchestration |
| `benchmark/config.py` | Default URLs and the prompt set |
| `benchmark/client.py` | One streaming request and its derived measurements |
| `benchmark/runner.py` | `run_sequential`, `run_concurrent` |
| `benchmark/sampler.py` | `GPUSampler` and energy integration |
| `benchmark/publisher.py` | Posts to the exporter, classifies failures |
| `benchmark/results.py` | Writes the run directory |
| `benchmark/stats.py` | Interpolated percentile |
| `exporter/app.py` | `create_app()` factory |
| `exporter/config.py` | `Settings` from environment variables |
| `exporter/routes.py` | HTTP endpoints |
| `exporter/validation.py` | Payload validation |
| `exporter/recorder.py` | Metric updates and goodput rule |
| `exporter/metrics.py` | Metric definitions and histogram buckets |
| `exporter/gpu_monitor.py` | Background sampling thread |
| `engine/cli.py` | Runs the steps and assembles `REPORT.md` |
| `engine/config.py` | Model list, prompt sizes, ports, thresholds |
| `engine/steps.py` | `llama-quantize`, `llama-bench`, `llama-batched-bench` |
| `engine/ttft.py` | TTFT per model and prompt size |
| `engine/memory.py` | GPU memory with a model loaded |
| `engine/report.py` | Markdown sections |
| `engine/system.py` | GPU queries, server lookup, health check, GPU logger |

## Design decisions

- **Bounded labels.** Quantization, concurrency and failure reason come from fixed sets, and model
  names are length and character checked. Error messages are never used as labels. This limits
  Prometheus time-series growth. Model names are not a fixed set, so avoid generating them.
- **Server timing preferred for TPOT**, with chunk timing as a fallback and kept separately.
- **One GPU sampler per wave**, not per client, so concurrency does not add `nvidia-smi` processes
  for every request.
- **Publish concurrent results after the wave**, once the shared energy figure is known.