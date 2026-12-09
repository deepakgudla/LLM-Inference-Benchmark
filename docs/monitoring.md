# Monitoring: Prometheus and Grafana

- [With Docker](#with-docker)
- [Without Docker](#without-docker)
- [Prometheus](#prometheus)
- [Grafana](#grafana)
- [Dashboard panels](#dashboard-panels)
- [Reading the dashboard](#reading-the-dashboard)
- [PromQL examples](#promql-examples)

## Check the whole stack

```bash
qwen-doctor            # GPU, server, exporter, Prometheus metrics and labels, Grafana
qwen-doctor --smoke    # run a short real benchmark first
```

`--smoke` adds its requests to your metrics. Failure and goodput metrics show `WARN` until such an
event has happened.

| Option | Default |
|---|---|
| `--server` | `http://127.0.0.1:8080` |
| `--exporter` | `http://127.0.0.1:8000` |
| `--prometheus` | `http://127.0.0.1:9090` |
| `--grafana` | `http://127.0.0.1:3000` |
| `--skip-grafana` | off |

For a changed Grafana login set `GRAFANA_USER` and `GRAFANA_PASSWORD`.

## With Docker

For Linux, or Docker Engine inside WSL2. The services use host networking.

```bash
make monitoring-up
make monitoring-down
```

This starts Prometheus on :9090 and Grafana on :3000 (first login `admin` / `admin`; change it).
The data source and dashboard are provisioned automatically. Data is kept in Docker volumes.
Run `qwen-exporter` separately.

To run the exporter in Docker too (needs the NVIDIA Container Toolkit):

```bash
docker compose -f docker/docker-compose.yml --profile exporter up -d --build
```

## Without Docker

- Start Prometheus with `--config.file=prometheus/prometheus.yml`.
- Copy `grafana/datasources.yml` to `/etc/grafana/provisioning/datasources/`.
- Copy `grafana/dashboards.yml` to `/etc/grafana/provisioning/dashboards/`.
- Copy `grafana/dashboards/*.json` to `/var/lib/grafana/dashboards/`.
- Restart Grafana.

If you already have a Prometheus data source with UID `eg49k5mxzbq4gb`, skip `datasources.yml`.

## Prometheus

`prometheus/prometheus.yml` scrapes the exporter every 5 seconds:

```yaml
scrape_configs:
  - job_name: qwen-inference-exporter
    static_configs:
      - targets: ["127.0.0.1:8000"]
```

If Prometheus runs in a container without host networking, `127.0.0.1` is the container itself;
use an address that reaches the exporter.

The file should have only one `global` and one `scrape_configs` key. Validate with:

```bash
promtool check config prometheus/prometheus.yml
```

Check the target at <http://127.0.0.1:9090/targets>.

Optionally, scrape `llama-server`'s own metrics (needs `--metrics`) by adding under
`scrape_configs`:

```yaml
  - job_name: llama-server
    static_configs:
      - targets: ["127.0.0.1:8080"]
```

The bundled dashboard does not use them.

## Grafana

The dashboard (`grafana/dashboards/qwen_inference.json`) uses the v2 schema, so use Grafana 13 or
later. It finds its data source by UID `eg49k5mxzbq4gb`, set in `grafana/datasources.yml`.
It shows the last 15 minutes and refreshes every 5 seconds.

Edits made in the Grafana UI do not change the file in the repository. Export the dashboard and
replace the JSON to keep them.

## Dashboard panels

| Panel | Shows |
|---|---|
| TTFT p95, TPOT p95, E2E latency p95 | Current p95 over 5 minutes |
| Goodput requests / sec | Rate of requests meeting the SLOs |
| Goodput percentage | Goodput divided by completed requests |
| TTFT percentiles, TPOT percentiles | p50, p95, p99 over time |
| E2E latency p95 trend | p95 over time |
| Chunk inter-arrival p95 | p95 chunk interval |
| Prompt tokens / sec, Completion tokens / sec | Token rates over 1 minute |
| GPU utilization, GPU memory used, GPU power | Latest exporter readings |
| GPU energy (cumulative) | Energy since the exporter started |
| Last request GPU energy | Latest request or wave share |
| Completed requests, Failed requests | Totals since the exporter started |
| TTFT, TPOT, E2E p95 by concurrency and quantization | One line per combination |
| Completion tokens/sec by concurrency and quantization | Throughput comparison |
| Goodput % by concurrency and quantization | SLO attainment comparison |
| Failures by concurrency and reason | Totals by failure type |

The first set of latency and goodput panels combines everything. The "by concurrency and
quantization" panels separate them. To compare quantizations, run each one with the server
loaded accordingly and a matching `--quantization` label.

## Reading the dashboard

- How do latency distributions change with concurrency?
- Does GPU utilization stay high as clients increase?
- Does VRAM approach the device limit?
- Does power rise with aggregate throughput?
- Do failures appear at higher concurrency?
- Does goodput rise, level off or fall?

## PromQL examples

```promql
# request rate
sum by (model, quantization, concurrency) (rate(llm_requests_completed_total[5m]))

# average TTFT by concurrency
sum by (concurrency) (rate(llm_ttft_seconds_sum[5m]))
  / sum by (concurrency) (rate(llm_ttft_seconds_count[5m]))

# p95 TTFT by concurrency
histogram_quantile(0.95, sum by (le, concurrency) (rate(llm_ttft_seconds_bucket[5m])))

# p95 E2E latency by concurrency
histogram_quantile(0.95, sum by (le, concurrency) (rate(llm_e2e_latency_seconds_bucket[5m])))

# completion token rate
sum by (concurrency) (rate(llm_completion_tokens_total[5m]))

# failure rate, and by reason
sum by (concurrency) (rate(llm_requests_failed_total[5m]))
sum by (concurrency, reason) (rate(llm_request_failures_by_reason_total[5m]))

# GPU
llm_gpu_utilization_percent
llm_gpu_memory_used_mb
llm_gpu_power_watts

# energy per output token (latest value per label set)
llm_gpu_energy_per_output_token_joules
```

These return data only after the exporter is scraped and has received observations.