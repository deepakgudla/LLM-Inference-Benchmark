"""Queries about the GPU, the llama.cpp install and local ports, plus GPU logging."""

import http.client
import os
import subprocess
import threading
import time
from shutil import which

from qwen_benchmarks.engine.config import COOL_TO_C


def gpu_temperature():
    output = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], text=True
    )
    first = output.strip().splitlines()[0] if output.strip() else "0"
    return int(float(first))


def gpu_name():
    try:
        return (
            subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True
            )
            .strip()
            .splitlines()[0]
        )
    except Exception:
        return "unknown GPU"


def llama_version(server="llama-server"):
    try:
        out = subprocess.check_output(
            [server, "--version"], text=True, stderr=subprocess.STDOUT, timeout=10
        )
        for line in out.splitlines():
            if line.strip():
                return line.strip()
    except Exception:
        pass
    return "unknown llama.cpp"


def resolve_server(server):
    if os.sep in server or (os.altsep and os.altsep in server):
        path = os.path.abspath(server)
        if not os.path.isfile(path):
            raise SystemExit(f"{path!r} is not a regular file")
        if not os.access(path, os.X_OK):
            raise SystemExit(f"{path!r} is not executable")
        return path
    found = which(server)
    if found is None:
        raise SystemExit(f"cannot find {server!r} on PATH; pass --server /path/to/llama-server")
    return found


def cool_down():
    for _ in range(60):
        if gpu_temperature() <= COOL_TO_C:
            break
        time.sleep(5)
    print(
        f"   starting at {gpu_temperature()} C, clock time {time.strftime('%H:%M:%S')}", flush=True
    )


def healthy(port, timeout=2):
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        connection.request("GET", "/health")
        return connection.getresponse().status == 200
    except OSError:
        return False


def port_in_use(port):
    return healthy(port)


class GpuLogger:
    """Background nvidia-smi sampler -> csv file."""

    FIELDS = "memory.used,temperature.gpu,clocks.sm,power.draw"

    def __init__(self, path, interval_s=0.5):
        self.path = path
        self.interval = interval_s
        self._stop = threading.Event()
        self._thread = None

    def _run(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(f"timestamp_epoch,{self.FIELDS}\n")
            while not self._stop.is_set():
                try:
                    out = (
                        subprocess.check_output(
                            [
                                "nvidia-smi",
                                "--query-gpu=" + self.FIELDS,
                                "--format=csv,noheader,nounits",
                            ],
                            text=True,
                            timeout=5,
                        )
                        .strip()
                        .splitlines()[0]
                    )
                    f.write(f"{time.time():.3f},{out}\n")
                    f.flush()
                except Exception:
                    pass
                self._stop.wait(self.interval)

    def __enter__(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
