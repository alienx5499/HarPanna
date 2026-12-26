"""The model side of the protocol: one JSON question per line in, one JSON answer per line out.

Runs in its own process and imports nothing from the package, so a model can have its own environment.
"""

import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

type Told = tuple[str, list[tuple[str, float]], bool]
"""The text, each token with its probability, and whether the model ended by itself."""


class Ask(Protocol):
    def __call__(self, pictures: list[str], question: str, limit: int, given: str | None) -> list[Told]:
        """One answer for each picture. The question is the same for all, and they are asked at once."""


def serve(load: Callable[[], Ask]) -> None:
    replies = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # model libraries print to stdout, which would corrupt the replies
    ask = load()
    for line in sys.stdin:
        start = time.perf_counter()
        try:
            told = ask(**json.loads(line))
            reply: dict[str, Any] = {"told": told, "seconds": round(time.perf_counter() - start, 3)}
        except Exception as error:
            reply = {"error": f"{type(error).__name__}: {error}"}
        print(json.dumps(reply), file=replies, flush=True)


def given_tokens(tokenizer: Any, given: str | None) -> list[int]:
    """The given answer as the model reads it. Without one, the model answers by itself."""
    if not given:
        return []
    tokens: list[int] = tokenizer.encode(given, add_special_tokens=False)
    if not tokens:
        raise ValueError(f"the given answer {given!r} has no tokens for this model")
    return tokens


def end_tokens(folder: str) -> set[int]:
    ends = json.loads(Path(folder, "generation_config.json").read_text(encoding="utf-8"))["eos_token_id"]
    return set(ends if isinstance(ends, list) else [ends])
