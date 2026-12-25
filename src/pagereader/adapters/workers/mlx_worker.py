"""The 4-bit copy on a Mac GPU. Its folder brings the model code, patram_mlx.py."""

import os
import sys

from serve import Ask, end_tokens, serve


def load() -> Ask:
    folder = sys.argv[1]
    sys.path.insert(0, folder)
    os.environ.setdefault("PATRAM_MLX_CACHE_MB", "4096")  # the same answers, a whole page 14% faster
    import mlx.core as mx
    from patram_mlx import PatramMLX, load_processor, mlx_inputs, prepare

    model, processor, ends = PatramMLX(folder), load_processor(folder), end_tokens(folder)
    decode = processor.tokenizer.decode

    def ask(
        picture: str, question: str, limit: int, given: str | None
    ) -> tuple[str, list[tuple[str, float]], bool]:
        forced = processor.tokenizer.encode(given, add_special_tokens=False) if given else []
        inputs, cache = mlx_inputs(prepare(processor, question, [picture])), None
        ids: list[int] = []
        tokens: list[tuple[str, float]] = []
        stopped = bool(given)
        for step in range(len(forced) or limit):
            logits, cache = model.forward(**inputs, cache=cache)
            sure = mx.softmax(logits[0, -1].astype(mx.float32))
            token = forced[step] if forced else int(mx.argmax(sure))
            if token in ends and not forced:
                stopped = True
                break
            ids.append(token)
            tokens.append((decode([token]), round(sure[token].item(), 4)))
            inputs = {"ids": mx.array([[token]])}
        return decode(ids, skip_special_tokens=True).strip(), tokens, stopped

    return ask


serve(load)
