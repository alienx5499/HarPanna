"""The official weights on an NVIDIA GPU, or on a Mac GPU with enough memory."""

import sys
from typing import Any

from serve import Ask, end_tokens, serve


def load() -> Ask:
    import torch
    from PIL import Image
    from transformers import AutoModelForImageTextToText, AutoProcessor

    folder, device = sys.argv[1], "cuda" if torch.cuda.is_available() else "mps"
    local = {"trust_remote_code": True, "local_files_only": True}
    processor = AutoProcessor.from_pretrained(folder, **local)
    model = AutoModelForImageTextToText.from_pretrained(folder, dtype=torch.bfloat16, **local)
    model = model.to(device).eval()
    processor.image_processor.max_crops = int(sys.argv[2])
    tokenizer, ends = processor.tokenizer, end_tokens(folder)

    def ask(
        picture: str, question: str, limit: int, given: str | None
    ) -> tuple[str, list[tuple[str, float]], bool]:
        content = [{"type": "image"}, {"type": "text", "text": question}]
        chat = [{"role": "user", "content": content}]
        prompt = tokenizer.apply_chat_template(chat, tokenize=False, add_generation_prompt=True)
        inputs = processor(text=prompt, images=[Image.open(picture).convert("RGB")], return_tensors="pt")
        inputs = {
            k: v.to(device, torch.bfloat16 if v.is_floating_point() else None) for k, v in inputs.items()
        }
        start = inputs["input_ids"].shape[1]
        settings: dict[str, Any] = {"max_new_tokens": limit}
        if given:
            forced = tokenizer.encode(given, add_special_tokens=False)
            settings = {
                "max_new_tokens": len(forced),
                "prefix_allowed_tokens_fn": lambda _, ids: [forced[len(ids) - start]],
            }
        with torch.inference_mode():
            # The logits are the model's own; the scores would be the ones after forcing.
            out = model.generate(
                **inputs, **settings, do_sample=False, output_logits=True, return_dict_in_generate=True
            )
        ids = out.sequences[0, start:].tolist()
        stopped = bool(given) or ids[-1] in ends
        if stopped and not given:
            ids.pop()
        tokens = [
            (tokenizer.decode([token]), round(torch.softmax(logits[0].float(), -1)[token].item(), 4))
            for token, logits in zip(ids, out.logits, strict=False)  # the end token has logits but no id here
        ]
        return tokenizer.decode(ids, skip_special_tokens=True).strip(), tokens, stopped

    return ask


serve(load)
