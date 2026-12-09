# Historical GPU experiments

Early experiments produced `gpu_32_only.csv`, `gpu_32seq.csv`, `gpu_concurrency.csv`,
`gpu_concurrency_40_48.csv`, `prefill_q4_k_m.json` and `decode_q4_k_m.json`.
These files are not part of the source tree.

At high concurrency on the 8 GB RTX 4060 Laptop GPU, peak memory was reported at about 7.7 GB,
leaving very little free VRAM. Treat this as a warning about headroom, not a capacity result:
memory demand depends on model, context, KV cache, batch settings and server version.

CLI batch benchmarks (`llama-batched-bench`) are not equivalent to simultaneous HTTP clients
going through `llama-server`.
