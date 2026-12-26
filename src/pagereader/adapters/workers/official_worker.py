"""The official weights on an NVIDIA GPU, or on a Mac GPU with enough memory."""

import sys
from typing import Any

from serve import Ask, Told, end_tokens, given_tokens, serve


def load() -> Ask:
    import torch
    from PIL import Image
    from transformers import AutoModelForImageTextToText, AutoProcessor

    folder, device = sys.argv[1], "cuda" if torch.cuda.is_available() else "mps"
    local = {"trust_remote_code": True, "local_files_only": True}
    processor = AutoProcessor.from_pretrained(folder, **local)
    model = AutoModelForImageTextToText.from_pretrained(folder, dtype=torch.bfloat16, **local)
    model = model.to(device).eval()
    tokenizer, ends = processor.tokenizer, end_tokens(folder)
    tokenizer.padding_side = "left"  # all answers start at the same place

    def ask(pictures: list[str], question: str, limit: int, given: str | None) -> list[Told]:
        content = [{"type": "image"}, {"type": "text", "text": question}]
        chat = [{"role": "user", "content": content}]
        prompt = tokenizer.apply_chat_template(chat, tokenize=False, add_generation_prompt=True)
        images = [Image.open(each).convert("RGB") for each in pictures]
        inputs = processor(text=[prompt] * len(images), images=images, return_tensors="pt", padding=True)
        inputs = {
            k: v.to(device, torch.bfloat16 if v.is_floating_point() else None) for k, v in inputs.items()
        }
        start = inputs["input_ids"].shape[1]
        settings: dict[str, Any] = {"max_new_tokens": limit}
        if forced := given_tokens(tokenizer, given):
            settings = {
                "max_new_tokens": len(forced),
                "prefix_allowed_tokens_fn": lambda _, ids: [forced[len(ids) - start]],
            }
        with torch.inference_mode():
            # The logits are the model's own; the scores would be the ones after forcing.
            out = model.generate(
                **inputs, **settings, do_sample=False, output_logits=True, return_dict_in_generate=True
            )

        def told(n: int) -> Told:
            ids = out.sequences[n].tolist()[start:]
            end = next((place for place, token in enumerate(ids) if token in ends), None)
            if end is not None and not given:
                ids = ids[:end]
            tokens = [
                (tokenizer.decode([token]), round(torch.softmax(logits[n].float(), -1)[token].item(), 4))
                for token, logits in zip(
                    ids, out.logits, strict=False
                )  # after its end an answer has only logits
            ]
            return (
                tokenizer.decode(ids, skip_special_tokens=True).strip(),
                tokens,
                bool(given) or end is not None,
            )

        return [told(n) for n in range(len(images))]

    return ask


serve(load)
