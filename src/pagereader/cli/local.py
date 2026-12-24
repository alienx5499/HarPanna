"""The folder for everything that must not go into the repository: documents, pictures, models and screens."""

from pathlib import Path

from ..adapters.pictures import PictureFolder

LOCAL = Path("local")
DOCUMENTS = LOCAL / "documents"
PICTURES = PictureFolder(LOCAL / "pictures")


def write_screen(name: str, html: str) -> None:
    # Only the last part of the name, so no page picture can end up outside the local folder.
    file = LOCAL / f"{Path(name).name}.html"
    file.parent.mkdir(exist_ok=True)
    file.write_text(html, encoding="utf-8")
    print(file)
