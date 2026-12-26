"""The language model of patram_mlx.py for several prompts at once. That file, in the model folder, takes one.

Shorter prompts are filled up at the left, and nothing looks at the filling.
"""

from typing import Any, NamedTuple

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from patram_mlx import PatramMLX, update_kv_cache


class State(NamedTuple):
    """What the model keeps between two tokens."""

    layers: list[Any]
    gaps: mx.array
    """How much each prompt was filled up."""
    length: int


class Together(PatramMLX):  # type: ignore[misc]
    def start(self, prompts: list[dict[str, mx.array]]) -> tuple[mx.array, State]:
        """The logits of the first token of each answer. The prompts come from mlx_inputs."""
        longest = max(prompt["ids"].shape[1] for prompt in prompts)
        gaps = mx.array([longest - prompt["ids"].shape[1] for prompt in prompts])
        ids, visual = (
            _filled_up([prompt[key] for prompt in prompts], longest) for key in ("ids", "token_types")
        )
        x, visual = self._with_pages(self.embed(ids), ids, prompts), visual.astype(mx.bool_)

        place = mx.arange(longest)
        earlier = place[None, :] <= place[:, None]
        pages = (
            visual[:, :, None] & visual[:, None, :]
        )  # the parts of a picture see each other, also later ones
        mask = (earlier | pages) & (place >= gaps[:, None])[:, None, :]
        mask = mask | (
            place[None, :] == place[:, None]
        )  # without anything to look at, the filling becomes NaN
        positions = mx.maximum(place - gaps[:, None], 0)
        logits, layers = self._through(x, positions, mask[:, None], [None] * self._depth)
        return logits, State(layers, gaps, longest)

    def go_on(self, tokens: list[int], state: State) -> tuple[mx.array, State]:
        """The logits after one more token of each answer."""
        length = state.length + 1
        mask = (mx.arange(length) >= state.gaps[:, None])[:, None, None, :]
        positions = (state.length - state.gaps)[:, None]
        logits, layers = self._through(self.embed(mx.array(tokens)[:, None]), positions, mask, state.layers)
        return logits, State(layers, state.gaps, length)

    @property
    def _depth(self) -> int:
        return int(self.config["text_config"]["num_hidden_layers"])

    def _with_pages(self, x: mx.array, ids: mx.array, prompts: list[dict[str, mx.array]]) -> mx.array:
        """Lays what the model sees in the pictures into the places the prompts keep for it."""
        pooling, patches = [], 0
        for prompt in prompts:
            own = prompt["pooling"]
            pooling.append(mx.where(own >= 0, own + patches, own))
            patches += prompt["pixels"].shape[0] * prompt["pixels"].shape[1]
        pixels = mx.concatenate([prompt["pixels"] for prompt in prompts])
        seen = self.visual_features(pixels, mx.concatenate(pooling))
        rows, places = np.where(np.asarray(ids) == self.config["image_patch_token_id"])
        if len(rows) != seen.shape[0]:
            raise ValueError(f"{len(rows)} places for pictures but {seen.shape[0]} parts of pictures")
        return x.at[mx.array(rows), mx.array(places)].add(seen.astype(x.dtype))

    def _through(
        self, x: mx.array, positions: mx.array, mask: mx.array, before: list[Any]
    ) -> tuple[mx.array, list[Any]]:
        """All layers of the language model, as in patram_mlx.py. Only the last place gets logits."""
        c = self.config["text_config"]
        heads, shared, size = c["num_attention_heads"], c["num_key_value_heads"], c["head_dim"]
        turns = {kind: self._turns(positions, kind, x.dtype) for kind in self.rope}
        rows, places = x.shape[:2]
        after = []

        def split(z: mx.array, count: int) -> mx.array:
            return z.reshape(rows, places, count, size)

        for i in range(self._depth):
            p = f"model.language_model.layers.{i}"
            a = f"{p}.self_attn"
            q, k, v = mx.split(
                self.linear(x, f"{a}.qkv_proj"), [heads * size, (heads + shared) * size], axis=-1
            )
            if c["use_qk_norm"] and not c["qk_norm_per_head"]:
                q, k = self.norm(q, f"{a}.q_norm"), self.norm(k, f"{a}.k_norm")
            q, k, v = split(q, heads), split(k, shared), split(v, shared)
            if c["use_qk_norm"] and c["qk_norm_per_head"]:
                q, k = self.norm(q, f"{a}.q_norm"), self.norm(k, f"{a}.k_norm")
            q, k, v = (z.transpose(0, 2, 1, 3) for z in (q, k, v))
            only = c.get("rope_scaling_layers")
            scaled = c.get("rope_scaling") and (only is None or i in only)
            cos, sin = turns["yarn" if scaled else "default"]
            q, k = _turned(q, cos, sin), _turned(k, cos, sin)
            k, v, state = update_kv_cache(k, v, before[i])
            after.append(state)
            z = mx.fast.scaled_dot_product_attention(q, k, v, scale=size**-0.5, mask=mask)
            z = z.transpose(0, 2, 1, 3).reshape(rows, places, -1)
            x = x + self.norm(self.linear(z, f"{a}.o_proj"), f"{p}.post_attn_norm")
            up, gate = mx.split(self.linear(x, f"{p}.mlp.up_gate_proj"), 2, axis=-1)
            x = x + self.norm(self.linear(nn.silu(gate) * up, f"{p}.mlp.down_proj"), f"{p}.post_mlp_norm")
            mx.async_eval(x, k, v)
        logits = self.linear(self.norm(x[:, -1:], "model.language_model.norm"), "lm_head")
        return logits[:, 0], after

    def _turns(self, positions: mx.array, kind: str, dtype: mx.Dtype) -> tuple[mx.array, mx.array]:
        speed, scale = self.rope[kind]
        angle = positions[..., None].astype(mx.float32) * speed
        angle = mx.concatenate([angle, angle], axis=-1)[:, None]
        return (mx.cos(angle) * scale).astype(dtype), (mx.sin(angle) * scale).astype(dtype)


def _filled_up(rows: list[mx.array], longest: int) -> mx.array:
    return mx.concatenate([mx.pad(row, ((0, 0), (longest - row.shape[1], 0))) for row in rows])


def _turned(x: mx.array, cos: mx.array, sin: mx.array) -> mx.array:
    a, b = mx.split(x, 2, axis=-1)
    return x * cos + mx.concatenate([-b, a], axis=-1) * sin
