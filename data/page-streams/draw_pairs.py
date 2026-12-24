"""How cases.jsonl was made. Run it after `fetch`, from the project folder, to get the same file again:

uv run python data/page-streams/draw_pairs.py
"""

from collections import Counter, defaultdict
from functools import partial
from pathlib import Path
from random import Random

from pagereader.adapters.case_files import load_documents
from pagereader.adapters.documents import download
from pagereader.adapters.json_lines import write_each
from pagereader.adapters.pictures import draw
from pagereader.application.preparation import attempt_all
from pagereader.domain.cases import Case
from pagereader.domain.errors import CannotContinue
from pagereader.domain.page_streams import pairs

SEED, COUNT = 2026, 600
SET, DOCUMENTS = Path(__file__).parent, Path("local/documents")


def main() -> None:
    attempt_all(load_documents(SET), partial(download, folder=DOCUMENTS))
    streams: dict[str, list[str]] = defaultdict(list)
    for line in (DOCUMENTS / "test_folders.txt").read_text(encoding="utf-8").splitlines():
        document, stream = line.split()
        streams[stream].append(document)
    lengths = Counter(file.stem.partition("-")[0] for file in DOCUMENTS.glob("*-*.pdf"))
    cases = pairs(streams, dict(lengths))  # not a Counter, so a document without pages stops the run
    chosen: list[Case] = []
    for case in Random(SEED).sample(cases, len(cases)):
        try:
            draw(case.regions, DOCUMENTS)
        except CannotContinue as blank:
            print(f"left out: {blank}")
            continue
        chosen.append(case)
        if len(chosen) == COUNT:
            break
    write_each(SET / "cases.jsonl", map(_entry, chosen))
    print(f"{COUNT} of {len(cases)} pairs: {dict(Counter(case.group for case in chosen))}")


def _entry(case: Case) -> dict[str, object]:
    return {
        "id": case.id,
        "group": case.group,
        "regions": [[region.document, region.page, region.band] for region in case.regions],
        "question": case.question.text,
        "limit": case.question.limit,
        "truth": case.truth,
        "source": case.source,
    }


if __name__ == "__main__":
    main()
