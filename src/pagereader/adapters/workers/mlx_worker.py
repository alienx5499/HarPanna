"""The 4-bit copy on a Mac GPU. Its folder brings the model code, patram_mlx.py."""

import os
import sys

from serve import Ask, Told, end_tokens, given_tokens, serve


def load() -> Ask:
    folder = sys.argv[1]
    sys.path.insert(0, folder)
    os.environ.setdefault("PATRAM_MLX_CACHE_MB", "4096")  # the same answers, a whole page 14% faster
    import mlx.core as mx
    from mlx_together import Together
    from patram_mlx import load_processor, mlx_inputs, prepare

    model, processor, ends = Together(folder), load_processor(folder), end_tokens(folder)
    decode = processor.tokenizer.decode

    def ask(pictures: list[str], question: str, limit: int, given: str | None) -> list[Told]:
        forced = given_tokens(processor.tokenizer, given)
        logits, state = model.start([mlx_inputs(prepare(processor, question, [each])) for each in pictures])
        ids: list[list[int]] = [[] for _ in pictures]
        tokens: list[list[tuple[str, float]]] = [[] for _ in pictures]
        stopped, said = [bool(given)] * len(pictures), [0]
        for step in range(len(forced) or limit):
            if step:
                logits, state = model.go_on(said, state)
            sure = mx.softmax(logits.astype(mx.float32), axis=-1)
            said = forced[step : step + 1] * len(pictures) or mx.argmax(sure, axis=-1).tolist()
            for n, token in enumerate(said):
                stopped[n] = stopped[n] or token in ends
                if forced or not stopped[n]:
                    ids[n].append(token)
                    tokens[n].append((decode([token]), round(sure[n, token].item(), 4)))
            if all(stopped) and not forced:
                break
        texts = [decode(each, skip_special_tokens=True).strip() for each in ids]
        return list(zip(texts, tokens, stopped, strict=True))

    return ask


serve(load)
