# The files of a set of books

- `documents.json`: where each PDF comes from, with its hash. The PDFs are not in this repository.
- `pages.json`: the printed number and the kind of every page, see [the test sets](../README.md).
- `scans.jsonl`: made by `uv run pagereader plant data/books-2018 --seed 2018`.
- `pictures.json`: written by `fetch`. The hash of every picture, and for a whole page a small copy of the ink and the
  40 numbers that describe the handwriting.
- `answers/`: what each reader said, so `uv run pagereader check data/books-2018` needs no GPU.
- `masks.json`: where names, roll numbers and signatures are covered on the screen of `pagereader show`.
