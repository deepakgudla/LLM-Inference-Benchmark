# Setup and running

- [Known environment](#known-environment)
- [Requirements](#requirements)
- [Install](#install)
- [Model server](#model-server)
- [Run the system](#run-the-system)
- [Monitor the GPU](#monitor-the-gpu)

## Known environment

| Item | Value |
|---|---|
| OS | Ubuntu 22.04 under WSL2 |
| Python | 3.12 virtual environment |
| Runtime | `llama.cpp` / `llama-server` |
| Model | Qwen 3.5 4B, GGUF |
| GPU | NVIDIA GeForce RTX 4060 Laptop, 8 GB |
| Monitoring | Prometheus, Grafana |

An 8 GB GPU has a limited VRAM budget. Raise concurrency gradually.

## Requirements

- NVIDIA driver visible inside WSL2, with `nvidia-smi` working in Ubuntu.
- CUDA-enabled `llama.cpp` build.
- A GGUF model that `llama-server` can load.
- Python 3.10 or later.
- For dashboards: Prometheus and Grafana 13 or later, or Docker.

Check each:

```bash
nvidia-smi
nvcc --version      # if the CUDA toolkit is installed
python3 --version
```

## Install

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
make install
```

`make install` installs the pinned versions in `requirements.lock`, then the project in editable
mode with development tools and matplotlib. Without `make`:

```bash
pip install -r requirements.lock
pip install -e ".[dev]"
```

In each new terminal, run `source .venv/bin/activate`. No `PYTHONPATH` setting is needed.

## Model server

The configuration used for the Q4_K_M experiments:

```bash
cd ~/programs/llama.cpp
./build/bin/llama-server \
    -hf ggml-org/Qwen3.5-4B-GGUF:Q4_K_M \
    -ngl 99 \
    -c 8192 \
    --jinja \
    --flash-attn on \
    --cache-type-k q8_0 \
    --cache-type-v q8_0 \
    --metrics \
    --host 127.0.0.1 \
    --port 8080
```

| Flag | Effect |
|---|---|
| `-hf` | Download and load the model from Hugging Face (use `-m` for a local file) |
| `-ngl 99` | Offload as many layers as possible to the GPU |
| `-c 8192` | Context size in tokens |
| `--jinja` | Use the model's chat template |
| `--flash-attn on` | Enable Flash Attention where supported |
| `--cache-type-k`, `--cache-type-v` | Quantize the KV cache |
| `--metrics` | Enable the server's own metrics endpoint |
| `--host 127.0.0.1` | Accept local connections only |
| `--port 8080` | The port `qwen-bench` uses by default |

The real model, quantization, context and cache settings come from this command, **not** from
`qwen-bench` flags.

Verify the server:

```bash
curl -i http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/v1/models    # if /health is not available
```

## Run the system

| Service | Default URL |
|---|---|
| `llama-server` | `http://127.0.0.1:8080` |
| Exporter | `http://127.0.0.1:8000` (metrics at `/metrics`) |
| Prometheus | `http://127.0.0.1:9090` |
| Grafana | `http://127.0.0.1:3000` |

**Terminal 1:** the model server, as above. Wait until it reports ready.

**Terminal 2:** the exporter.

```bash
qwen-exporter
curl -s http://127.0.0.1:8000/health
```

**Terminal 3:** monitoring (optional, see [monitoring](monitoring.md)), then benchmarks.

```bash
make monitoring-up

# smoke test
qwen-bench --runs 1 --max-tokens 64 --concurrency-levels 1,2 --output-dir results

# initial experiment
qwen-bench --runs 2 --max-tokens 128 --concurrency-levels 1,2,4 --output-dir results

# fuller run
qwen-bench --runs 5 --max-tokens 256 --concurrency-levels 1,2,4,8,16 --output-dir results

qwen-charts
qwen-doctor
```

## Monitor the GPU

```bash
watch -n 1 nvidia-smi

nvidia-smi \
  --query-gpu=utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu \
  --format=csv
```