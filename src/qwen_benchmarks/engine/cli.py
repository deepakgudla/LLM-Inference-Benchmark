"""Command line interface: runs all engine benchmark steps and writes REPORT.md."""

import argparse
import os
import time

from qwen_benchmarks.engine.config import MEM_PORT, model_path
from qwen_benchmarks.engine.memory import measure_memory
from qwen_benchmarks.engine.report import (
    render_batched_md,
    render_bench_md,
    render_gpu_summary_md,
    render_size_memory_md,
    render_ttft_md,
)
from qwen_benchmarks.engine.steps import quantize_all, run_batched_bench, run_llama_bench
from qwen_benchmarks.engine.system import GpuLogger, gpu_name, llama_version, resolve_server
from qwen_benchmarks.engine.ttft import run_ttft

DESCRIPTION = """End-to-end Qwen3-1.7B benchmark: prefill, decode, TTFT, multi-user,
memory, GPU log.

Usage:
    qwen-engine-bench [--model-dir DIR] [--server PATH] [--out-dir DIR]
                         [--gpu-name NAME] [--force]

Produces:
    REPORT.md                    full markdown report, in the same shape as
                                 the published Qwen3-1.7B write-up
    ttft_results.json            raw TTFT data (one row per model x prompt size)
    raw/bench.json               llama-bench JSON (prefill + decode)
    raw/batched-1.md, -2.md      llama-batched-bench (two runs)
    raw/mem-BF16.txt, -Q4_K_M.txt
    raw/gpu.csv                  nvidia-smi samples for the whole run
    raw/ttft-server-*.log        one llama-server log per TTFT model

Defaults:
    MODEL_DIR  = "."
    SERVER     = "llama-server" (found on PATH)
    OUT_DIR    = "."
"""


def main():
    ap = argparse.ArgumentParser(
        description=DESCRIPTION, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--model-dir", default=".")
    ap.add_argument("--server", default="llama-server")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--gpu-name", default=None)
    ap.add_argument("--force", action="store_true", help="redo steps whose outputs already exist")
    ap.add_argument("--skip-quantize", action="store_true")
    ap.add_argument("--skip-bench", action="store_true")
    ap.add_argument("--skip-ttft", action="store_true")
    ap.add_argument("--skip-batched", action="store_true")
    ap.add_argument("--skip-memory", action="store_true")
    args = ap.parse_args()

    model_dir = os.path.abspath(args.model_dir)
    out_dir = os.path.abspath(args.out_dir)
    raw_dir = os.path.join(out_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)

    server = resolve_server(args.server)
    gpu = args.gpu_name or gpu_name()
    ver = llama_version(server)
    print(f"GPU:    {gpu}")
    print(f"server: {server}")
    print(f"llama:  {ver}")

    bench_json = os.path.join(raw_dir, "bench.json")
    ttft_json = os.path.join(out_dir, "ttft_results.json")
    gpu_csv = os.path.join(raw_dir, "gpu.csv")

    mem_results = {}
    mem_paths = {name: os.path.join(raw_dir, f"mem-{name}.txt") for name in ("BF16", "Q4_K_M")}

    with GpuLogger(gpu_csv):
        if not args.skip_quantize:
            quantize_all(model_dir, force=args.force)
        if not args.skip_bench:
            run_llama_bench(model_dir, bench_json, force=args.force)
        if not args.skip_ttft:
            run_ttft(model_dir, server, ttft_json, raw_dir, force=args.force)
        if not args.skip_batched:
            run_batched_bench(model_dir, os.path.join(raw_dir, "batched-1.md"), force=args.force)
            run_batched_bench(model_dir, os.path.join(raw_dir, "batched-2.md"), force=args.force)
        if not args.skip_memory:
            for name, path in mem_paths.items():
                mem_results[name] = measure_memory(
                    model_path(model_dir, name),
                    server,
                    port=MEM_PORT,
                    cap=4096,
                    force=args.force,
                    out_path=path,
                    log_path=os.path.join(raw_dir, f"mem-{name}.log"),
                )

    # assemble
    parts = [
        f"# Qwen3-1.7B benchmarks: {gpu} ({time.strftime('%d %b %Y')})\n",
        f"**Setup:** {gpu}, llama.cpp `{ver}`, `-ngl 99`. "
        f"Speeds are in tokens/s; higher is better.\n",
    ]
    if os.path.exists(bench_json):
        parts.append(render_bench_md(bench_json))
    if os.path.exists(ttft_json):
        parts.append(render_ttft_md(ttft_json))
    if os.path.exists(os.path.join(raw_dir, "batched-1.md")):
        parts.append(
            render_batched_md(
                os.path.join(raw_dir, "batched-1.md"), os.path.join(raw_dir, "batched-2.md")
            )
        )
    if any(os.path.exists(p) for p in mem_paths.values()):
        parts.append(render_size_memory_md(model_dir, mem_results, cap=4096))
    gpu_md = render_gpu_summary_md(gpu_csv)
    if gpu_md:
        parts.append(gpu_md)

    report_path = os.path.join(out_dir, "REPORT.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(parts) + "\n")
    print(f"\nwrote {report_path}")
    print(f"raw files: {raw_dir}/")
