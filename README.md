# Qwen LLM Inference Benchmark

Benchmarks Qwen inference on `llama.cpp`, samples GPU use and energy, and publishes the results
to Prometheus and Grafana. Intended for local, single-GPU experiments.

```text
qwen-bench ──HTTP──> llama-server :8080
     │
     └──results──> qwen-exporter :8000 <──scrape── Prometheus :9090 <── Grafana :3000
```

## Quick start

Needs Python 3.10+, an NVIDIA GPU with `nvidia-smi`, and a running `llama-server`
(see [setup](docs/setup.md)).

```bash
python3 -m venv .venv && source .venv/bin/activate
make install
make monitoring-up                 # Prometheus + Grafana (Docker)
qwen-exporter                      # in its own terminal
qwen-bench --runs 1 --max-tokens 64 --concurrency-levels 1,2 --output-dir results
```

| Command | Purpose |
|---|---|
| `qwen-bench` | Sequential and concurrent HTTP benchmark |
| `qwen-exporter` | Prometheus exporter |
| `qwen-charts` | Charts from the latest benchmark run |
| `qwen-doctor` | Check GPU, server, exporter, Prometheus and Grafana |
| `qwen-engine-bench` | `llama.cpp` engine benchmarks, writes `REPORT.md` |
| `make test` / `make lint` | Tests and lint |

## Project layout

```text
├── src/qwen_benchmarks/
│   ├── constants.py        shared limits and defaults
│   ├── gpu.py              nvidia-smi reading
│   ├── make_charts.py      charts and run comparison
│   ├── doctor.py           live stack check
│   ├── benchmark/          HTTP benchmark
│   │   ├── cli.py          arguments and orchestration
│   │   ├── client.py       one streaming request
│   │   ├── runner.py       sequential and concurrent workloads
│   │   ├── sampler.py      GPU sampling per request or wave
│   │   ├── publisher.py    sends results to the exporter
│   │   ├── workload.py     prompts and request order
│   │   ├── server_info.py  llama.cpp build and command
│   │   ├── results.py      CSV and JSON output
│   │   ├── stats.py        percentile
│   │   └── config.py       URLs and prompts
│   ├── exporter/           Flask exporter
│   │   ├── app.py          application factory
│   │   ├── routes.py       endpoints
│   │   ├── validation.py   payload checks
│   │   ├── recorder.py     metric updates and goodput
│   │   ├── metrics.py      metric definitions
│   │   ├── gpu_monitor.py  background GPU sampling
│   │   └── config.py       environment settings
│   └── engine/             engine benchmarks
│       ├── cli.py          runs the steps, writes the report
│       ├── steps.py        quantize, llama-bench, batched-bench
│       ├── ttft.py         time to first token
│       ├── memory.py       GPU memory per model
│       ├── report.py       Markdown rendering
│       ├── system.py       GPU, server and port helpers
│       └── config.py       models and thresholds
├── tests/
├── grafana/                datasources.yml, dashboards.yml, dashboards/
├── prometheus/             prometheus.yml
├── docker/                 Dockerfile, docker-compose.yml
└── docs/
```

## Documentation

| Document | Contents |
|---|---|
| [Architecture](docs/architecture.md) | Goals, data flow, code map, design decisions |
| [Setup](docs/setup.md) | Requirements, install, model server, running |
| [Usage](docs/usage.md) | `qwen-bench` and `qwen-charts` |
| [Results](docs/results.md) | Output files and every field |
| [Metrics](docs/metrics.md) | Definitions, formulas, Prometheus metrics |
| [Exporter](docs/exporter.md) | Settings and HTTP API |
| [Monitoring](docs/monitoring.md) | Prometheus, Grafana, PromQL |
| [Engine benchmarks](docs/engine.md) | `qwen-engine-bench` |
| [Experiments](docs/experiments.md) | How to run comparisons |
| [Limitations](docs/limitations.md) | What the numbers do and do not mean |
| [Troubleshooting](docs/troubleshooting.md) | Common problems |
| [Development](docs/development.md) | Tests, lint, common changes |
| [History](docs/history.md) | Earlier experiments |
| [Roadmap](docs/roadmap.md) | Status and next steps |

## License

No license has been specified. Add a `LICENSE` file before publishing the repository.
Record the model's license separately if you redistribute weights or derived artifacts.