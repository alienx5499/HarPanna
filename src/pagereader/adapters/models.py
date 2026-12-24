import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Self

from ..domain.answers import Answer, Question, Token
from ..domain.errors import CannotContinue
from .pictures import PictureFolder

# The model folders bring their own code, so they run without a network where the system can block it.
NO_NETWORK = ("sandbox-exec", "-p", "(version 1)(allow default)(deny network*)")


@dataclass(frozen=True)
class Model:
    identity: str
    worker: str
    config_sha256: str
    most_crops: int = 24
    """Into how many squares a picture is cut at most. 24 is the model's own setting."""


MODELS = {
    "patram-4bit": Model(
        "marutichintan/Patram1.5-7B-mlx-4bit@9e18547c423aee9832f3c183c054848e1b052dc0",
        "mlx_worker.py",
        "596ca73753e551d3390f2ef5c35b7639204835ddaa4b403ed060d38f91416cbc",
    ),
    "patram-official": Model(
        "bharatgenai/Patram1.5-7B@02bef1fe7f87ee19288aacca852a7314567e3d96",
        "official_worker.py",
        "d4191f063236fd7d951b92af58b087cf6a2e544b32cb2696713a99847678b002",
    ),
    # The official weights in the MLX code of the 4-bit copy. Its folder links to the files of patram-official
    # and to patram_mlx.py and patram_paths.py of patram-4bit.
    "patram-official-mlx": Model(
        "bharatgenai/Patram1.5-7B@02bef1fe7f87ee19288aacca852a7314567e3d96 in MLX",
        "mlx_worker.py",
        "d4191f063236fd7d951b92af58b087cf6a2e544b32cb2696713a99847678b002",
    ),
}
# The same models with fewer crops, so they see smaller writing. Another setting is another reader with its
# own answers.
# Their folders are links: ln -s patram-4bit local/models/patram-4bit-12-crops
MODELS |= {
    f"{name}-12-crops": replace(model, identity=f"{model.identity}, at most 12 crops", most_crops=12)
    for name, model in MODELS.items()
}


class ModelReader:
    """A model in its own process. It is loaded once and answers until the block ends."""

    def __init__(
        self, identity: str, command: Sequence[str], pictures: PictureFolder, runtime: Path = Path()
    ):
        self.identity = identity
        self._command = command
        self._pictures = pictures
        self._runtime = str(runtime.absolute())

    def __enter__(self) -> Self:
        environment = os.environ | {
            "HF_HOME": self._runtime,
            "HF_HUB_OFFLINE": "1",
            "PATRAM_RUNTIME_DIR": self._runtime,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self._process = subprocess.Popen(
            self._command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env=environment,
            start_new_session=True,  # Ctrl-C stops this program, which then lets the model finish its answer.
        )
        return self

    def __exit__(self, *_: object) -> None:
        self._process.communicate()

    def ask(self, picture: str, question: Question) -> Answer:
        request = {
            "picture": str(self._pictures.file(picture)),
            "question": question.text,
            "limit": question.limit,
            "given": question.given,
        }
        reply = json.loads(self._exchange(json.dumps(request)))
        if "error" in reply:
            raise CannotContinue(f"{self.identity} failed on {request['picture']}: {reply['error']}")
        tokens = tuple(Token(text, probability) for text, probability in reply["tokens"])
        return Answer(reply["text"], tokens, reply["seconds"], reply["stopped"])

    def _exchange(self, line: str) -> str:
        assert self._process.stdin and self._process.stdout
        try:
            print(line, file=self._process.stdin, flush=True)
            reply = self._process.stdout.readline()
        except BrokenPipeError:
            reply = ""
        if not reply:
            raise CannotContinue(f"The process of {self.identity} stopped. Its own message is above.")
        return reply


def open_model(model: Model, folder: Path, pictures: PictureFolder) -> ModelReader:
    config = folder / "config.json"
    if not config.exists():
        name, revision = model.identity.split("@")
        raise CannotContinue(
            f"{folder} has no model. Run: hf download {name} --revision {revision} --local-dir {folder}"
        )
    # shortcut: only the config is checked, not the gigabytes of weights; hash those if copies get edited.
    if sha256(config.read_bytes()).hexdigest() != model.config_sha256:
        raise CannotContinue(f"{folder} holds another model than {model.identity}.")
    worker = Path(__file__).parent / "workers" / model.worker
    command = [sys.executable, str(worker), str(folder.absolute()), str(model.most_crops)]
    blocked = [*NO_NETWORK, *command] if sys.platform == "darwin" else command
    return ModelReader(model.identity, blocked, pictures, folder.parent / "runtime")
