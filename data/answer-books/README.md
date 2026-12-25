# Answer books with planted faults

16 answer books that CBSE published for 2018, and 128 scans of them with one planted fault each: two missing
pages, two repeated pages, two pages from another student's book, one blurred page and one page upside down
per book.

- `documents.json`: where each PDF comes from, with its hash. The PDFs are not in this repository.
- `pages.json`: the printed number and the kind of every page, see [the test sets](../README.md).
- `scans.jsonl`: made by `uv run pagereader plant data/answer-books --seed 2018`.
- `pictures.json`: written by `fetch`. The hash of every picture, a small grey copy, and the shape of the ink.
- `answers/`: what each reader said, so `uv run pagereader check data/answer-books` needs no GPU.

The rules were built on these 16 books, so their table shows what the rules can do at best.
