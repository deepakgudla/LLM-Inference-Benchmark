"""Benchmark steps that run the llama.cpp command line tools."""

import os
import subprocess

from qwen_benchmarks.engine.config import MODELS, model_path


def quantize_all(model_dir, force=False):
    bf16 = model_path(model_dir, "BF16")
    if not os.path.exists(bf16):
        raise SystemExit(f"missing {bf16}")
    for name in ("F16", "Q8_0", "Q4_K_M"):
        out = model_path(model_dir, name)
        if os.path.exists(out) and not force:
            continue
        print(f"[quantize] {name}")
        subprocess.run(["llama-quantize", bf16, out, name], check=True)


def run_llama_bench(model_dir, out_json, force=False):
    if os.path.exists(out_json) and not force:
        print(f"[bench]      reuse {out_json}")
        return
    print("[bench]      llama-bench")
    cmd = ["llama-bench"]
    for name in MODELS:
        cmd += ["-m", model_path(model_dir, name)]
    cmd += ["-ngl", "99", "-p", "32,128,512,2048", "-n", "128", "-r", "5", "-o", "json"]
    with open(out_json, "w", encoding="utf-8") as f:
        subprocess.run(cmd, stdout=f, check=True)


def _has_flag(tool, needle):
    try:
        out = subprocess.check_output(
            [tool, "--help"], text=True, stderr=subprocess.STDOUT, timeout=10
        )
        return needle in out
    except Exception:
        return False


def run_batched_bench(model_dir, out_md, force=False):
    if os.path.exists(out_md) and not force:
        print(f"[batched]    reuse {out_md}")
        return
    print(f"[batched]    llama-batched-bench -> {os.path.basename(out_md)}")
    model = model_path(model_dir, "Q4_K_M")
    cmd = [
        "llama-batched-bench",
        "-m",
        model,
        "-ngl",
        "99",
        "-c",
        "24576",
        "-b",
        "2048",
        "-ub",
        "512",
        "-npp",
        "256",
        "-ntg",
        "128",
        "-npl",
        "1,2,4,8,12,16,24,32,48,64",
    ]
    if _has_flag("llama-batched-bench", "md"):
        cmd += ["-o", "md"]
    with open(out_md, "w", encoding="utf-8") as f:
        subprocess.run(cmd, stdout=f, check=True)
