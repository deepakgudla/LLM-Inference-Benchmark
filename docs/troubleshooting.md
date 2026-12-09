# Troubleshooting

## `qwen-bench: command not found` or `No module named qwen_benchmarks`
Activate the environment and install:
```bash
source .venv/bin/activate
make install
```

## Cannot reach llama-server (connection refused)
The server is not running, or is on another port.
```bash
curl -i http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/v1/models
```
A `503` from `/health` usually means the model is still loading. Check `--server`.

## Cannot reach the exporter
```bash
curl -i http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/metrics
```
Confirm `qwen-exporter` is running and `--exporter` matches. "Address already in use" means
another process holds the port.

## `nvidia-smi` fails inside WSL
Fix the Windows NVIDIA driver or WSL GPU integration. HTTP timings still work, but GPU figures
will be zero or missing.

## Energy or sample count is zero
The request was too short for two samples, or `nvidia-smi` is failing. Raise `--max-tokens`.

## No data in Grafana
1. Is `qwen-exporter` running?
2. Does `/metrics` return text?
3. Is the target up at <http://127.0.0.1:9090/targets>?
4. Does Prometheus show the `llm_` metric names?
5. Is Grafana using the right data source, with UID `eg49k5mxzbq4gb`?
6. Does the time range cover your run?
7. Do any label filters match existing values?

`rate()` panels need a series to increase between scrapes. A label combination that receives its
observations all at once can show nothing until a later run adds more.

## Prometheus configuration fails to load
```bash
promtool check config prometheus/prometheus.yml
```
Look for duplicate `global` or `scrape_configs` keys and bad indentation.

## Failures or severe slowdown at high concurrency
```bash
watch -n 1 nvidia-smi
```
Lower concurrency and check VRAM, temperature and server logs. Larger contexts and KV caches need
more memory.

## qwen-charts finds no results
It looks under `./results` by default. Pass the run directory, or run it from the project root.

## Not sure what is broken
```bash
qwen-doctor
```
It checks each part and prints a hint for every failure.

## Check the code itself
```bash
make test
make lint
```
These do not prove that a live server, GPU or Prometheus works.