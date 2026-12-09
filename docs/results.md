# Output files and field reference

Each run creates:

```text
<output-dir>/benchmark_results_YYYYMMDD_HHMMSS/
├── experiment_metadata.json
├── benchmark_results.json
├── benchmark_results.csv
└── charts/                    created by qwen-charts
```

## experiment_metadata.json

`created_at` (with time zone), `benchmark_mode`, `runs`, `concurrency_levels`, `max_tokens`,
`temperature`, `electricity_tariff_inr_per_kwh`, `server_url`, `exporter_url`, `model`,
`quantization`, `context_size`, `batch_size`, `ubatch_size`, `kv_cache_type`, `flash_attention`.

| Key | Meaning |
|---|---|
| `llama_build` | `llama.cpp` build, from the server's `/props` |
| `server_model_path`, `server_total_slots`, `server_context_per_slot` | Also from `/props` |
| `server_command` | Server command line; values of `--api-key` and `--hf-token` are replaced with `REDACTED` |
| `warmup_runs`, `shuffle`, `seed`, `prompt_mix`, `prompts` | Workload settings |
| `run_status` | `completed` or `interrupted` |

Unavailable server details are `null`. The command is detected only when `llama-server` runs on the
same Linux or WSL system; otherwise pass `--server-command`.

## JSON versus CSV

Both hold one record per measured request, successful or failed. The JSON also keeps `output` (the generated text) and
`server_timings` (the raw timing object). The CSV omits both. Neither keeps the raw list of chunk
intervals. Treat the JSON as sensitive if your prompts or outputs are.

## Fields

### Experiment

| Field | Meaning |
|---|---|
| `prompt` | Prompt text |
| `model`, `quantization` | Labels |
| `concurrency` | Clients in the wave (1 for sequential) |
| `context_size`, `batch_size`, `ubatch_size`, `kv_cache_type`, `flash_attention` | Labels |
| `benchmark_mode` | `sequential` or `concurrent` |
| `wave_id` | For example `c4-w2`; empty for sequential |
| `status` | `success` or `failed` |
| `error_type` | `timeout`, `connection_error`, `http_error`, `invalid_response` or `other` |
| `error_message` | First 300 characters of the error |
| `prompt_id` | Position of the prompt in the prompt set, from 1 |
| `request_max_tokens` | Token limit used for this request |

Failed rows have empty measurement columns. **Filter on `status == "success"` before averaging.**

### Tokens, latency, throughput

| Field | Unit | Meaning |
|---|---|---|
| `prompt_tokens`, `completion_tokens` | tokens | Server-reported usage |
| `TTFT_ms` | ms | Time to first output chunk |
| `TPOT_ms` | ms | Server time per token, else mean chunk interval |
| `chunk_TPOT_ms` | ms | Mean chunk interval |
| `E2E_ms` | ms | Whole request |
| `ITL_p50_ms`, `ITL_p95_ms`, `ITL_p99_ms` | ms | Chunk interval percentiles |
| `output_tokens_per_second` | tok/s | Client-observed |
| `server_prompt_tokens_per_second` | tok/s | Server-reported prefill speed |
| `server_generation_tokens_per_second` | tok/s | Server-reported decode speed |
| `wave_duration_ms` | ms | Wave wall time; 0 for sequential |
| `wave_output_tokens_per_second` | tok/s | Wave aggregate; 0 for sequential |

### GPU, energy, cost

| Field | Unit | Meaning |
|---|---|---|
| `gpu_avg_util_percent` | % | Mean utilization |
| `gpu_avg_memory_mb`, `gpu_peak_memory_mb` | MiB | As reported by `nvidia-smi` |
| `gpu_avg_power_w` | W | Mean power |
| `gpu_energy_joules`, `gpu_energy_kwh` | J, kWh | Estimated; an equal share in waves |
| `gpu_energy_attribution` | | `per_request_window` or `shared_wave_equal_share` |
| `gpu_sample_count` | | Samples in the window (the whole wave for concurrent) |
| `estimated_cost_per_1m_output_tokens` | INR | Electricity only |

In a concurrent wave, the GPU utilization, memory and power fields are wave values repeated on
every row. Count each `wave_id` once when averaging them.

## Reproducibility

Keep with each run: the result directory, the exact `llama-server` command, the model identifier
or path, the `qwen-bench` command, the GPU driver and `llama.cpp` versions, the exporter's SLO
thresholds and any GPU telemetry logs.

## Loading in pandas

pandas is not installed by this project.

```python
import pandas as pd

df = pd.read_csv("results/benchmark_results_<timestamp>/benchmark_results.csv")
concurrent = df[(df.benchmark_mode == "concurrent") & (df.status == "success")]
print(concurrent.groupby("concurrency")[["TTFT_ms", "TPOT_ms", "E2E_ms"]].median())
```