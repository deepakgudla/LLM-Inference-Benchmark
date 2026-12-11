"""Facts about the running llama-server, for experiment metadata."""

import shlex
from pathlib import Path
from urllib.parse import urlsplit

import requests

SECRET_FLAGS = {"--api-key", "--hf-token", "-hft"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "::1"}


def redact(argv: list[str]) -> list[str]:
    """Hide credential values before a command line is written to disk."""
    cleaned = []
    hide_next = False
    for argument in argv:
        flag, separator, _ = argument.partition("=")
        if hide_next:
            cleaned.append("REDACTED")
            hide_next = False
        elif flag in SECRET_FLAGS and separator:
            cleaned.append(f"{flag}=REDACTED")
        else:
            cleaned.append(argument)
            hide_next = argument in SECRET_FLAGS
    return cleaned


def _port_of(argv: list[str]) -> str:
    for index, argument in enumerate(argv):
        if argument == "--port" and index + 1 < len(argv):
            return argv[index + 1]
        if argument.startswith("--port="):
            return argument.partition("=")[2]
    return "8080"


def find_server_command(server_url: str, proc: Path = Path("/proc")) -> str | None:
    """Find the local llama-server process listening on the URL's port (Linux only)."""
    url = urlsplit(server_url)
    if url.hostname not in LOCAL_HOSTS:
        return None

    matches = []
    for cmdline in proc.glob("[0-9]*/cmdline"):
        try:
            argv = cmdline.read_bytes().decode(errors="replace").split("\0")
        except OSError:
            continue
        argv = [argument for argument in argv if argument]
        # The binary may be run directly or through an interpreter.
        is_server = any(Path(argument).name == "llama-server" for argument in argv[:2])
        if is_server and _port_of(argv) == str(url.port or 80):
            matches.append(shlex.join(redact(argv)))

    return matches[0] if len(matches) == 1 else None


def get_server_info(server_url: str, command: str | None = None) -> dict:
    """Build and runtime details. Anything unavailable is None."""
    try:
        response = requests.get(f"{server_url}/props", timeout=5)
        response.raise_for_status()
        props = response.json()
        if not isinstance(props, dict):
            props = {}
    except (requests.RequestException, ValueError):
        props = {}

    if command:
        command = shlex.join(redact(shlex.split(command)))

    settings = props.get("default_generation_settings") or {}
    return {
        "llama_build": props.get("build_info"),
        "server_model_path": props.get("model_path"),
        "server_total_slots": props.get("total_slots"),
        "server_context_per_slot": settings.get("n_ctx"),
        "server_command": command or find_server_command(server_url),
    }
