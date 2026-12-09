"""GPU memory used by llama-server with a model loaded."""

import os
import subprocess
import time

from qwen_benchmarks.engine.config import MEM_PORT
from qwen_benchmarks.engine.system import healthy, port_in_use


def measure_memory(
    model_path, server, port=MEM_PORT, cap=4096, force=False, out_path=None, log_path=None
):
    if out_path and os.path.exists(out_path) and not force:
        print(f"[memory]     reuse {out_path}")
        with open(out_path, encoding="utf-8") as f:
            return f.read().strip()
    if port_in_use(port):
        raise RuntimeError(f"port {port} already in use; stop that server first")
    print(f"[memory]     {os.path.basename(model_path)} on :{port}")
    log_path = log_path or os.path.join(
        os.path.dirname(out_path or "."), f"mem-{os.path.basename(model_path)}.log"
    )
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [
                server,
                "-m",
                model_path,
                "-ngl",
                "99",
                "-c",
                str(cap),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(600):
                if proc.poll() is not None:
                    raise RuntimeError(f"server exited, see {log_path}")
                if healthy(port):
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError(f"server not ready, see {log_path}")
            time.sleep(2)
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used,memory.free",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
            )
            value = out.strip().splitlines()[0]
            if out_path:
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(value + "\n")
            return value
        finally:
            proc.terminate()
            proc.wait(timeout=60)
