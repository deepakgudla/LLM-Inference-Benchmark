"""What to send and in which order."""

import json
import random
from pathlib import Path
from typing import NamedTuple


class Prompt(NamedTuple):
    id: int
    text: str
    max_tokens: int | None = None  # None means the --max-tokens value


def default_prompts(texts: list[str]) -> list[Prompt]:
    return [Prompt(number, text) for number, text in enumerate(texts, start=1)]


def load_prompts(path: Path) -> list[Prompt]:
    """Read a prompt file.

    Each non-blank line is plain text, or a JSON object such as
    {"prompt": "Summarize TCP.", "max_tokens": 64}.
    """
    prompts = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        text, max_tokens = line, None
        if line.startswith("{"):
            try:
                item = json.loads(line)
                text, max_tokens = item["prompt"], item.get("max_tokens")
            except (json.JSONDecodeError, KeyError) as exc:
                raise ValueError(f"{path}:{line_number}: expected a 'prompt' field") from exc
        if not isinstance(text, str) or not text:
            raise ValueError(f"{path}:{line_number}: prompt must be non-empty text")
        if max_tokens is not None and (type(max_tokens) is not int or max_tokens < 1):
            raise ValueError(f"{path}:{line_number}: max_tokens must be a positive integer")
        prompts.append(Prompt(len(prompts) + 1, text, max_tokens))

    if not prompts:
        raise ValueError(f"{path} has no prompts")
    return prompts


def sequential_jobs(prompts, runs, rng: random.Random | None = None):
    """(prompt, run number) pairs, shuffled when a random generator is given."""
    jobs = [(prompt, run) for prompt in prompts for run in range(1, runs + 1)]
    if rng:
        rng.shuffle(jobs)
    return jobs


def concurrent_waves(levels, runs, rng: random.Random | None = None):
    """(concurrency, wave number) pairs, shuffled when a random generator is given."""
    waves = [(level, wave) for level in levels for wave in range(1, runs + 1)]
    if rng:
        rng.shuffle(waves)
    return waves


def wave_prompts(prompts, concurrency, wave, mix):
    """The prompt each client in a wave sends.

    "same": every client sends one prompt, rotating by wave.
    "mixed": neighbouring clients send different prompts.
    """
    first = wave - 1
    if mix == "mixed":
        return [prompts[(first + client) % len(prompts)] for client in range(concurrency)]
    return [prompts[first % len(prompts)]] * concurrency
