"""Renders raw outputs into Markdown report sections."""

import csv
import json
import os
import statistics

from qwen_benchmarks.engine.config import MODELS, OUTLIER_X, UNSTABLE_SD, model_path


def file_size_gb(path):
    return os.path.getsize(path) / (1024**3)


def _short_model(fn):
    return os.path.splitext(os.path.basename(fn))[0].replace("Qwen3-1.7B-", "")


def render_bench_md(bench_json):
    rows = json.load(open(bench_json, encoding="utf-8"))
    models = list(dict.fromkeys(_short_model(r["model_filename"]) for r in rows))
    pp, tg = {}, {}
    for r in rows:
        m = _short_model(r["model_filename"])
        if r["test"] == "pp":
            pp[(m, r["n_prompt"])] = (r["avg_ts"], r["stddev_ts"])
        elif r["test"] == "tg":
            tg.setdefault(m, []).append((r["n_prompt"], r["n_gen"], r["avg_ts"], r["stddev_ts"]))

    def cell_pp(v):
        return f"{v[0]:.2f} ± {v[1]:.2f}" if v else "—"

    def cell_tg(model):
        cands = tg.get(model, [])
        if not cands:
            return "—"
        # canonical decode figure: largest -p context available (pp=512 if present)
        cands = sorted(cands, key=lambda t: t[0])
        pref = [c for c in cands if c[0] == 512]
        chosen = (pref or cands)[-1]
        return f"{chosen[2]:.2f} ± {chosen[3]:.2f}"

    out = []
    out.append("## Prefill, single user\n")
    out.append("| Prompt tokens | " + " | ".join(models) + " |")
    out.append("|---|" + "---|" * len(models))
    for s in sorted({k[1] for k in pp}):
        out.append(f"| {s} | " + " | ".join(cell_pp(pp.get((m, s))) for m in models) + " |")

    out.append("\n## Decode, single user (128 tokens)\n")
    out.append("| | " + " | ".join(models) + " |")
    out.append("|---|" + "---|" * len(models))
    out.append("| Tokens/s | " + " | ".join(cell_tg(m) for m in models) + " |")
    return "\n".join(out)


def render_ttft_md(ttft_json):
    rows = json.load(open(ttft_json, encoding="utf-8"))
    models = list(dict.fromkeys(r["model"] for r in rows))
    sizes = sorted({r["prompt_tokens"] for r in rows})
    grid = {(r["model"], r["prompt_tokens"]): r for r in rows}

    out = [
        "## Time to first token (TTFT), single user\n",
        "Milliseconds. **Lower is better.** Mean ± standard deviation of 5 requests.\n",
        "| Prompt tokens | " + " | ".join(models) + " |",
        "|---|" + "---|" * len(models),
    ]

    unstable, outliers = [], []
    for s in sizes:
        cells = []
        for m in models:
            r = grid.get((m, s))
            if r is None:
                cells.append("—")
                continue
            if r["ttft_sd"] / r["ttft_ms"] > UNSTABLE_SD:
                cells.append("no reliable result")
                unstable.append(
                    f"- **{m}, {s} tokens:** {r['ttft_ms']:.1f} ± "
                    f"{r['ttft_sd']:.1f} ms, raw "
                    f"{[f'{v:.0f}' for v in r['all_ttft_ms']]}"
                )
            else:
                med = statistics.median(r["all_ttft_ms"])
                mark = " †" if max(r["all_ttft_ms"]) > OUTLIER_X * med else ""
                if mark:
                    outliers.append(f"{m} @ {s}")
                cells.append(f"{r['ttft_ms']:.1f} ± {r['ttft_sd']:.1f}{mark}")
        out.append(f"| {s} | " + " | ".join(cells) + " |")

    if outliers:
        out.append("\n† Has an outlier request; see raw `all_ttft_ms` in `ttft_results.json`.")
    if unstable:
        out.append("\n**Unstable rows (kept out of the table):**\n" + "\n".join(unstable))
    return "\n".join(out)


def _parse_md_table(text):
    tables, current = [], []
    for line in text.splitlines():
        if line.strip().startswith("|"):
            current.append(line.rstrip())
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    if not tables:
        return None
    tables.sort(key=len, reverse=True)
    rows = tables[0]
    header = [c.strip() for c in rows[0].strip("|").split("|")]
    data = []
    for line in rows[2:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == len(header):
            data.append(cells)
    return header, data


def render_batched_md(path1, path2):
    out = [
        "## Multiple users: Q4_K_M\n",
        "`llama-batched-bench`: 256 prompt + 128 reply tokens per user, "
        "`-c 24576 -b 2048 -ub 512`. Each cell is **run 1 / run 2**.\n",
    ]
    try:
        t1 = _parse_md_table(open(path1, encoding="utf-8").read())
        t2 = _parse_md_table(open(path2, encoding="utf-8").read())
    except FileNotFoundError:
        out.append("*(batched-bench output missing)*")
        return "\n".join(out)
    if not t1 or not t2:
        out.append("*(could not parse batched-bench output; see raw/batched-*.md)*")
        return "\n".join(out)
    h1, d1 = t1
    h2, d2 = t2
    out.append("| " + " | ".join(h1) + " |")
    out.append("|" + "|".join(["---"] * len(h1)) + "|")
    for a, b in zip(d1, d2, strict=False):
        cells = [x if x == y else f"{x} / {y}" for x, y in zip(a, b, strict=False)]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def render_size_memory_md(model_dir, mem_results, cap=4096):
    out = [
        "## Size and memory\n",
        "| | " + " | ".join(MODELS) + " |",
        "|---|" + "---|" * len(MODELS),
    ]
    sizes = []
    for name in MODELS:
        path = model_path(model_dir, name)
        sizes.append(f"{file_size_gb(path):.2f}" if os.path.exists(path) else "—")
    out.append("| File size (GB) | " + " | ".join(sizes) + " |")

    def mem_cell(name):
        v = mem_results.get(name)
        if not v:
            return "not measured"
        used = v.split(",")[0].strip()
        return f"{used} MiB"

    out.append(
        f"| GPU memory in llama-server, `-c {cap}` (MiB) | "
        + " | ".join(mem_cell(m) for m in MODELS)
        + " |"
    )
    return "\n".join(out)


def render_gpu_summary_md(gpu_csv):
    if not os.path.exists(gpu_csv):
        return ""
    t_min, t_max, m_max = None, None, 0
    with open(gpu_csv, newline="", encoding="utf-8") as f:
        rdr = csv.reader(f)
        next(rdr, None)
        for row in rdr:
            try:
                temp = float(row[2])
                mem = int(float(row[1]))
            except (IndexError, ValueError):
                continue
            t_min = temp if t_min is None else min(t_min, temp)
            t_max = temp if t_max is None else max(t_max, temp)
            m_max = max(m_max, mem)
    if t_min is None:
        return ""
    return (
        f"## GPU during the run\n\n"
        f"- Peak GPU memory: {m_max} MiB\n"
        f"- Temperature: {t_min:.0f}–{t_max:.0f} °C\n"
        f"- Full samples: `raw/gpu.csv`\n"
    )
