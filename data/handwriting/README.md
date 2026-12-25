# What the handwriting measure learned from

Patram is not asked whose handwriting a page has. The program measures it: how often a stroke of ink turns from
each direction into each other direction. `learn.py` found the 40 mixes of these turns that differ most between
answer books and least between the pages of one book. They are in `src/pagereader/adapters/hand_traits.npy`.

The teachers are 98 answer books that CBSE published: the building books of 2017 to 2019 and the 40 books of 2022 and
2023 in `documents.json`. The program is told only which pages belong to one book. It learns every page a second time
from a copy that looks scanned again, a little tilted, softer and lighter, so that a rescanned page keeps its writer.

- `documents.json`: where each of the 40 PDFs comes from, with its hash. `turns` has the degrees that bring the pages
  upright. The PDFs are not in this repository.
- `learn.py`: downloads the books and learns the traits again. It needs no GPU.

No book of 2024, 2025 or 2026 was used to learn the traits.
