"""The real worker processes and their real loops, with stand-ins for the GPU libraries and the models."""

import sys
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from pagereader.adapters.models import MODELS, Model, ModelReader, open_model
from pagereader.adapters.pictures import PictureFolder
from pagereader.domain.answers import Question, Token
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Picture

GPU_LIBRARY = """
float32 = float
array = list
class Row(list):
    def __getitem__(self, key): return self if isinstance(key, tuple) else Number(list.__getitem__(self, key))
    def astype(self, kind): return self
class Number(float):
    def item(self): return float(self)
def softmax(row): return row
def argmax(row): return max(range(len(row)), key=row.__getitem__)
"""
# Token 0 ends the answer. After the prompt "4" is likeliest, after "4" it is "2", after that the end.
MODEL = """
import time
from types import SimpleNamespace
from mlx.core import Row
print("a library that prints must not break the protocol", flush=True)
class Tokenizer:
    def decode(self, ids, skip_special_tokens=False): return "".join(map(str, ids))
    def encode(self, text, add_special_tokens): return [int(digit) for digit in text]
class Processor:
    tokenizer = Tokenizer()
    image_processor = SimpleNamespace()
class PatramMLX:
    def __init__(self, folder): self.after = {None: (4, 0.75), 4: (2, 0.5), 2: (0, 0.9)}
    def linear(self, places, name): return places
    def forward(self, ids, cache):
        token, sure = self.after.get(ids[0][0], (9, 0.6))
        return self.linear(Row([sure if n == token else 0.125 for n in range(10)]), "lm_head"), cache
def load_processor(folder): return Processor()
def prepare(processor, question, pictures):
    if question == "crash": raise ValueError("no such page")
    if question == "crops": raise ValueError(f"cut into {processor.image_processor.max_crops}")
    open(pictures[0]).close()
    time.sleep(0.002)
    return {}
def mlx_inputs(inputs): return {"ids": [[None]]}
"""
# The same model behind the other library. Its one prompt token is 8.
TORCH = """
from contextlib import nullcontext as inference_mode
bfloat16 = "bfloat16"
class cuda:
    def is_available(): return False
class Tensor(list):
    shape = (1, 1)
    def is_floating_point(self): return False
    def to(self, device, kind): return self
    def float(self): return self
    def tolist(self): return list(self)
    def item(self): return list.__getitem__(self, 0)
    def __getitem__(self, key):
        if isinstance(key, tuple): return Tensor(list.__getitem__(self, key[1]))
        return Tensor([list.__getitem__(self, key)])
def softmax(row, axis): return row
"""
TRANSFORMERS = """
import time
from types import SimpleNamespace
from torch import Tensor
print("a library that prints must not break the protocol", flush=True)
class Tokenizer:
    def decode(self, ids, skip_special_tokens=False): return "".join(map(str, ids))
    def encode(self, text, add_special_tokens): return [int(digit) for digit in text]
    def apply_chat_template(self, chat, **_): return chat[0]["content"][1]["text"]
class Processor:
    tokenizer = Tokenizer()
    image_processor = SimpleNamespace()
    def __call__(self, text, images, return_tensors):
        if text == "crash": raise ValueError("no such page")
        if text == "crops": raise ValueError(f"cut into {self.image_processor.max_crops}")
        time.sleep(0.002)
        return {"input_ids": Tensor([8])}
class Model:
    after = {8: (4, 0.75), 4: (2, 0.5), 2: (0, 0.9)}
    def to(self, device): return self
    def eval(self): return self
    def generate(self, input_ids, max_new_tokens, prefix_allowed_tokens_fn=None, **_):
        ids, logits = list(input_ids), []
        while len(logits) < max_new_tokens and ids[-1] != 0:
            token, sure = self.after.get(ids[-1], (9, 0.6))
            logits.append([Tensor(sure if n == token else 0.125 for n in range(10))])
            ids.append(prefix_allowed_tokens_fn(0, ids)[0] if prefix_allowed_tokens_fn else token)
        return SimpleNamespace(sequences=Tensor(ids), logits=logits)
class AutoProcessor:
    def from_pretrained(folder, **_): return Processor()
class AutoModelForImageTextToText:
    def from_pretrained(folder, **_): return Model()
"""
STAND_INS = {
    "mlx_worker.py": {"mlx/core.py": GPU_LIBRARY, "patram_mlx.py": MODEL},
    "official_worker.py": {"torch.py": TORCH, "transformers.py": TRANSFORMERS},
}


@pytest.fixture(params=STAND_INS)
def reader(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ModelReader]:
    folder, page = tmp_path / "models" / "stand-in", BytesIO()
    for name, code in STAND_INS[request.param].items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(code)
    monkeypatch.setenv("PYTHONPATH", str(folder))
    (folder / "config.json").write_text("{}")
    (folder / "generation_config.json").write_text('{"eos_token_id": [0]}')
    pictures = PictureFolder(tmp_path / "pictures")
    Image.new("L", (2, 2)).save(page, "PNG")
    pictures.keep(Picture("p", page.getvalue(), ""))
    model = Model("test@1", request.param, sha256(b"{}").hexdigest(), most_crops=12)
    with open_model(model, folder, pictures) as opened:
        yield opened


def test_an_answer_carries_its_tokens_time_and_end(reader: ModelReader) -> None:
    answer = reader.ask("p", Question("Which page?", 12))
    assert (answer.text, answer.tokens, answer.stopped) == ("42", (Token("4", 0.75), Token("2", 0.5)), True)
    assert 0 < answer.seconds < 5


def test_an_answer_can_run_into_its_limit(reader: ModelReader) -> None:
    answer = reader.ask("p", Question("Which page?", 1))
    assert (answer.text, answer.stopped) == ("4", False)


def test_a_given_answer_is_scored_token_by_token(reader: ModelReader) -> None:
    answer = reader.ask("p", Question("Which page?", 1, given="43"))
    assert answer.tokens == (Token("4", 0.75), Token("3", 0.125))


def test_a_failed_question_says_why_and_the_reader_goes_on(reader: ModelReader) -> None:
    with pytest.raises(CannotContinue, match="no such page"):
        reader.ask("p", Question("crash", 12))
    assert reader.ask("p", Question("Which page?", 12)).text == "42"


def test_the_number_of_crops_reaches_the_model_code(reader: ModelReader) -> None:
    with pytest.raises(CannotContinue, match="cut into 12"):
        reader.ask("p", Question("crops", 12))


def test_fewer_crops_are_another_reader() -> None:
    assert MODELS["patram-4bit"].most_crops == 24
    assert len({model.identity for model in MODELS.values()}) == len(MODELS)


def test_a_model_that_dies_is_a_loud_error(tmp_path: Path) -> None:
    pictures = PictureFolder(tmp_path)
    pictures.keep(Picture("p", b"", ""))
    with (
        ModelReader("test@1", [sys.executable, "-c", "raise SystemExit(3)"], pictures) as broken,
        pytest.raises(CannotContinue, match="stopped"),
    ):
        broken.ask("p", Question("Which page?", 12))


def test_a_missing_or_different_model_is_refused(tmp_path: Path) -> None:
    model = MODELS["patram-official"]
    with pytest.raises(CannotContinue, match="hf download"):
        open_model(model, tmp_path, PictureFolder(tmp_path))
    (tmp_path / "config.json").write_text("{}")
    with pytest.raises(CannotContinue, match="another model"):
        open_model(model, tmp_path, PictureFolder(tmp_path))
