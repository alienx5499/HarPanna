"""The real worker processes and their real loops, with stand-ins for the GPU libraries and the models."""

import sys
import time
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from pagereader.adapters import models
from pagereader.adapters.models import MODELS, Model, ModelReader, open_model
from pagereader.adapters.pictures import PictureFolder
from pagereader.domain.answers import Question, Token
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Picture

GPU_LIBRARY = """
float32 = float
class Rows(list):
    def __getitem__(self, key):
        if isinstance(key, tuple): return Number(list.__getitem__(self, key[0])[key[1]])
        return list.__getitem__(self, key)
    def astype(self, kind): return self
    def tolist(self): return list(self)
class Number(float):
    def item(self): return float(self)
def softmax(rows, axis): return rows
def argmax(rows, axis): return Rows(max(range(len(row)), key=row.__getitem__) for row in rows)
"""
# Token 0 ends the answer. After the prompt "4" is likeliest, after "4" it is "2", after that the end.
# The picture "short" is as if "4" had been said already. An ended answer goes on until all have ended.
MODEL = """
import time
print("a library that prints must not break the protocol", flush=True)
class Tokenizer:
    def decode(self, ids, skip_special_tokens=False): return "".join(map(str, ids))
    def encode(self, text, add_special_tokens): return [int(digit) for digit in text.strip()]
class Processor: tokenizer = Tokenizer()
def load_processor(folder): return Processor()
def prepare(processor, question, pictures):
    if question == "crash": raise ValueError("no such page")
    open(pictures[0]).close()
    time.sleep(0.002)
    return 4 if "short" in pictures[0] else None
def mlx_inputs(inputs): return inputs
"""
TOGETHER = """
from mlx.core import Rows
class Together:
    def __init__(self, folder): self.after = {None: (4, 0.75), 4: (2, 0.5), 2: (0, 0.9)}
    def start(self, prompts): return self.go_on(prompts, None)
    def go_on(self, tokens, state):
        likely = [self.after.get(token, (9, 0.6)) for token in tokens]
        return Rows([sure if n == token else 0.125 for n in range(10)] for token, sure in likely), state
"""
# The same model behind the other library. Its one prompt token is 8.
TORCH = """
from contextlib import nullcontext as inference_mode
bfloat16 = "bfloat16"
class cuda:
    def is_available(): return False
class Tensor(list):
    @property
    def shape(self): return (len(self), len(list.__getitem__(self, 0)))
    def is_floating_point(self): return False
    def to(self, device, kind): return self
    def float(self): return self
    def tolist(self): return list(self)
    def item(self): return list.__getitem__(self, 0)
    def __getitem__(self, key):
        if isinstance(key, tuple): return Tensor(list.__getitem__(self, key[0])[key[1]])
        found = list.__getitem__(self, key)
        return Tensor(found if isinstance(found, list) else [found])
def softmax(row, axis): return row
"""
TRANSFORMERS = """
import time
from types import SimpleNamespace
from torch import Tensor
print("a library that prints must not break the protocol", flush=True)
class Tokenizer:
    def decode(self, ids, skip_special_tokens=False): return "".join(map(str, ids))
    def encode(self, text, add_special_tokens): return [int(digit) for digit in text.strip()]
    def apply_chat_template(self, chat, **_): return chat[0]["content"][1]["text"]
class Processor:
    tokenizer = Tokenizer()
    def __call__(self, text, images, return_tensors, padding):
        assert len(text) == len(images) and padding and self.tokenizer.padding_side == "left"
        if text[0] == "crash": raise ValueError("no such page")
        time.sleep(0.002)
        return {"input_ids": Tensor([4 if image.width == 3 else 8] for image in images)}
class Model:
    after = {8: (4, 0.75), 4: (2, 0.5), 2: (0, 0.9)}
    def to(self, device): return self
    def eval(self): return self
    def generate(self, input_ids, max_new_tokens, prefix_allowed_tokens_fn=None, **_):
        rows, logits = [list(row) for row in input_ids], []
        while len(logits) < max_new_tokens and any(0 not in row for row in rows):
            likely = [self.after.get(row[-1], (9, 0.6)) for row in rows]
            logits.append(Tensor([s if n == t else 0.125 for n in range(10)] for t, s in likely))
            for n, row in enumerate(rows):
                row.append(prefix_allowed_tokens_fn(n, row)[0] if prefix_allowed_tokens_fn else likely[n][0])
        return SimpleNamespace(sequences=Tensor(rows), logits=logits)
class AutoProcessor:
    def from_pretrained(folder, **_): return Processor()
class AutoModelForImageTextToText:
    def from_pretrained(folder, **_): return Model()
"""
STAND_INS = {
    "mlx_worker.py": {"mlx/core.py": GPU_LIBRARY, "patram_mlx.py": MODEL, "mlx_together.py": TOGETHER},
    "official_worker.py": {"torch.py": TORCH, "transformers.py": TRANSFORMERS},
}


@pytest.fixture(params=STAND_INS)
def reader(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ModelReader]:
    folder = tmp_path / "models" / "stand-in"
    for name, code in STAND_INS[request.param].items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(code)
    monkeypatch.setenv("PYTHONPATH", str(folder))
    (folder / "config.json").write_text("{}")
    (folder / "generation_config.json").write_text('{"eos_token_id": [0]}')
    pictures = PictureFolder(tmp_path / "pictures")
    for name, width in {"p": 2, "short": 3}.items():
        page = BytesIO()
        Image.new("L", (width, 2)).save(page, "PNG")
        pictures.keep(Picture(name, page.getvalue(), ""))
    model = Model("test@1", request.param, sha256(b"{}").hexdigest())
    with open_model(model, folder, pictures) as opened:
        yield opened


def test_an_answer_carries_its_tokens_time_and_end(reader: ModelReader) -> None:
    answer = reader.ask("p", Question("Which page?", 12))
    assert (answer.text, answer.tokens, answer.stopped) == ("42", (Token("4", 0.75), Token("2", 0.5)), True)
    assert 0 < answer.seconds < 5


def test_the_same_question_about_several_pictures_at_once(reader: ModelReader) -> None:
    question = Question("Which page?", 12)
    answers = reader.ask_about(["p", "short", "p"], question)
    assert [answer.text for answer in answers] == ["42", "2", "42"]
    assert [answer.tokens for answer in answers[:2]] == [
        (Token("4", 0.75), Token("2", 0.5)),
        (Token("2", 0.5),),
    ]
    assert all(answer.stopped for answer in answers)
    assert len({answer.seconds for answer in answers}) == 1


def test_at_the_limit_only_some_of_several_answers_may_have_ended(reader: ModelReader) -> None:
    answers = reader.ask_about(["p", "short"], Question("Which page?", 2))
    assert [(answer.text, answer.stopped) for answer in answers] == [("42", False), ("2", True)]


def test_an_answer_can_run_into_its_limit(reader: ModelReader) -> None:
    answer = reader.ask("p", Question("Which page?", 1))
    assert (answer.text, answer.stopped) == ("4", False)


def test_a_given_answer_is_scored_token_by_token(reader: ModelReader) -> None:
    answer = reader.ask("p", Question("Which page?", 1, given="43"))
    assert answer.tokens == (Token("4", 0.75), Token("3", 0.125))


def test_a_given_answer_that_is_no_token_for_the_model_is_refused(reader: ModelReader) -> None:
    with pytest.raises(CannotContinue, match="' ' has no tokens"):
        reader.ask("p", Question("Which page?", 12, given=" "))
    assert reader.ask("p", Question("Which page?", 12)).text == "42"


def test_a_failed_question_says_why_and_the_reader_goes_on(reader: ModelReader) -> None:
    with pytest.raises(CannotContinue, match="no such page"):
        reader.ask("p", Question("crash", 12))
    assert reader.ask("p", Question("Which page?", 12)).text == "42"


def test_a_model_that_dies_is_a_loud_error(tmp_path: Path) -> None:
    pictures = PictureFolder(tmp_path)
    pictures.keep(Picture("p", b"", ""))
    with (
        ModelReader("test@1", [sys.executable, "-c", "raise SystemExit(3)"], pictures) as broken,
        pytest.raises(CannotContinue, match="stopped"),
    ):
        broken.ask("p", Question("Which page?", 12))


def test_what_the_process_writes_can_go_to_a_file_instead_of_the_terminal(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code = "import sys; print('loading', file=sys.stderr)"
    with (
        (tmp_path / "messages").open("w+") as messages,
        ModelReader("test@1", [sys.executable, "-c", code], PictureFolder(tmp_path), messages=messages),
    ):
        pass
    assert (tmp_path / "messages").read_text() == "loading\n"
    assert capfd.readouterr().err == ""


def test_a_model_that_hangs_at_the_end_is_stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(models, "LAST_ANSWER", 0.1)
    start = time.monotonic()
    with ModelReader(
        "test@1", [sys.executable, "-c", "import time; time.sleep(60)"], PictureFolder(tmp_path)
    ):
        pass
    assert time.monotonic() - start < 10


def test_a_missing_or_different_model_is_refused(tmp_path: Path) -> None:
    model = MODELS["patram-official"]
    with pytest.raises(CannotContinue, match="hf download"):
        open_model(model, tmp_path, PictureFolder(tmp_path))
    (tmp_path / "config.json").write_text("{}")
    with pytest.raises(CannotContinue, match="a different model"):
        open_model(model, tmp_path, PictureFolder(tmp_path))
