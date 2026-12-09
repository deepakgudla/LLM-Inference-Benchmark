# Metrics

## Definitions
| Metric | Meaning |
|---|---|
| TTFT | Request start to first non-empty output chunk |
| TPOT | Server-reported time per token; falls back to mean chunk interval |
| E2E | Request start to response complete |
| ITL p50/p95/p99 | Intervals between chunks, not guaranteed per token |
| Output throughput | (completion tokens - 1) / generation duration |
| Wave throughput | Successful completion tokens / wave duration |
| Energy | Sampled GPU power integrated over time (trapezoidal), in joules |
| Cost | Energy in kWh x tariff; electricity only |

## Prometheus metrics
Latency histograms (seconds): 

- `llm_ttft_seconds` 
- `llm_tpot_seconds`
- `llm_e2e_latency_seconds` 
- `llm_chunk_interarrival_seconds`.

Counters:

- `llm_requests_completed_total`
- `llm_requests_failed_total`
- `llm_request_failures_by_reason_total`
- `llm_goodput_requests_total`
- `llm_prompt_tokens_total` 
- `llm_completion_tokens_total` 
- `llm_gpu_energy_joules_total`.

Gauges: 

- `llm_gpu_utilization_percent`
- `llm_gpu_memory_used_mb` 
- `llm_gpu_power_watts`
- `llm_gpu_sampler_up` 
- `llm_gpu_energy_per_output_token_joules`
- `llm_last_request_gpu_energy_joules`