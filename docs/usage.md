# Benchmark and chart usage

- [qwen-bench](#qwen-bench)
- [Options](#options)
- [Modes](#modes)
- [Warm-up](#warm-up)
- [How many requests will run](#how-many-requests-will-run)
- [Failures](#failures)
- [qwen-charts](#qwen-charts)

Engine benchmarks are described in [engine.md](engine.md).

## qwen-bench

```bash
qwen-bench [options]
python -m qwen_benchmarks.benchmark [options]    # equivalent
```

## Options

| Option | Default | Description |
|---|---|---|
| `--mode` | `both` | `sequential`, `concurrent` or `both` |
| `--runs` | `5` | Sequential repetitions per prompt, and concurrent waves per level |
| `--max-tokens` | `256` | Maximum generated tokens per request |
| `--temperature` | `0.0` | Sampling temperature |
| `--tariff` | `8.0` | Electricity price, INR per kWh |
| `--model` | `qwen3.5-4b` | Model label, also sent in the request body |
| `--quantization` | `Q4_K_M` | Label: `Q4_K_M`, `Q5_K_M`, `Q8_0` or `F16` |
| `--context-size` | `8192` | Label only |
| `--batch-size` | `2048` | Label only |
| `--ubatch-size` | `512` | Label only |
| `--kv-cache-type` | `q8_0` | Label only: `q8_0` or `f16` |
| `--flash-attention` | `on` | Label only: `on` or `off` |
| `--server` | `http://127.0.0.1:8080` | `llama-server` base URL |
| `--exporter` | `http://127.0.0.1:8000` | Exporter base URL |
| `--output-dir` | `.` | Parent of the timestamped run directory |
| `--concurrency-levels` | `1,2,4,8,16` | Comma-separated subset of these values |
| `--warmup-runs` | `1` | Unrecorded requests before measuring; `0` disables |
| `--shuffle` | off | Randomize sequential request order and concurrent wave order |
| `--seed` | `0` | Seed for `--shuffle`, so an order can be repeated |
| `--prompts-file` | built-in set | Your own prompts (see below) |
| `--prompt-mix` | `same` | `same`: a wave sends one prompt. `mixed`: clients send different prompts |
| `--server-command` | detected | `llama-server` command to record in the metadata |

`--runs`, `--max-tokens`, `--context-size`, `--batch-size` and `--ubatch-size` must be positive.
`--tariff` cannot be negative.

**"Label only" options do not configure the server.** To test another configuration:

1. Stop `llama-server` and start it with the new model or flags.
2. Wait until it is ready.
3. Run `qwen-bench` with labels that match.
4. Keep the server command with the results.

Examples:

```bash
qwen-bench --mode concurrent --runs 3 --concurrency-levels 1,2,4,8 --output-dir results
qwen-bench --server http://127.0.0.1:8080 --exporter http://127.0.0.1:8000
qwen-bench --quantization Q8_0 --output-dir results    # server must be running Q8_0
```

## Modes

The prompt set (in `benchmark/config.py`):

1. Explain CUDA parallel programming in 200 words.
2. Write a Go program implementing a binary search tree.
3. Explain the difference between prefill and decode in LLM inference.

**Sequential:** one request at a time. Every prompt runs `--runs` times. This is the baseline.

**Concurrent:** for each level, `--runs` waves. All clients in a wave send the same prompt, and
waves rotate through the prompts. With fewer than 3 runs, not every prompt is used.

**Both:** sequential, then concurrent.

## Warm-up

`--warmup-runs` requests (default 1) run before measurement, rotating through the prompts.
Successful warm-ups are not published or saved. They reduce first-request effects but do not
guarantee a steady state.

## Realistic request mixes

A prompt file has one prompt per line, as plain text or JSON with its own length limit:

```text
Explain TCP slow start.
{"prompt": "Name three sorting algorithms.", "max_tokens": 32}
{"prompt": "Write a detailed guide to Git rebasing.", "max_tokens": 512}
```

```bash
qwen-bench --prompts-file prompts.jsonl --prompt-mix mixed --shuffle --seed 7 \
  --warmup-runs 3 --output-dir results
```

Each line is one prompt, so multi-line prompts need the JSON form with `\n`.
In `mixed` waves with more clients than prompts, prompts repeat.

## How many requests will run

With the 3 built-in prompts and 1 warm-up (a prompt file changes the 3 to its prompt count):

$$
\text{requests} = 1 + 3 \times runs + runs \times \sum \text{levels}
$$

The first term is the warm-up. The second applies to sequential mode, the third to concurrent
mode. The defaults give 1 + 15 + 155 = **171** requests.

## Failures

| Where it fails | What happens |
|---|---|
| Server check | The command exits with an error |
| Warm-up | The command exits; nothing was measured yet |
| A measured request | It is reported, saved with `status=failed`, and the run continues |
| Ctrl+C | Rows collected so far are saved with `run_status=interrupted` (exit code 130) |
| Every request | Results are saved, exit code 1 |
| Exporter unreachable | A warning is printed and the benchmark continues |

Ctrl+C during a concurrent wave waits for that wave's requests and does not keep its successes.
A killed process (`kill -9`, power loss) saves nothing.

## qwen-charts

```bash
qwen-charts                                          # latest run under ./results
qwen-charts results/benchmark_results_<timestamp>    # a specific run
qwen-charts path/to/benchmark_results.csv --out-dir my_charts
```

| File | Content, by concurrency |
|---|---|
| `throughput.png` | Mean output tokens per second per wave |
| `latency.png` | p50 and p95 of TTFT, TPOT and E2E |
| `gpu.png` | Mean utilization, peak memory, mean power |
| `energy.png` | Joules per output token |
| `summary.csv` | The numbers behind the charts |

Charts use the concurrent rows. A sequential-only run uses its sequential rows and per-request
throughput. Failed requests are counted in `summary.csv`, not averaged. With few runs, p95 is close to the maximum, so use `--runs 5` or more.

### Compare runs

```bash
qwen-charts results/benchmark_results_<a> results/benchmark_results_<b> --labels Q4_K_M,Q8_0
```

Two to six runs are overlaid in `results/comparison/comparison.png`, with the numbers in
`comparison.csv`. A warning appears if the runs used different prompts, token limits,
temperature, mode or prompt mix.