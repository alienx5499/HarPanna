# What the handwriting measure learned from

Patram is not asked whose handwriting a page has. The program measures it: how often a stroke of ink turns from
each direction into each other direction, and how wide the stroke is in each direction. `learn.py` found the 40
mixes of these that differ most between answer books and least between the pages of one book. They are in
`src/pagereader/adapters/hand_traits.npy`.

The teachers are the 120 answer books of 2017, 2018, 2019, 2024, 2025 and 2026 in the `books-*` and `hindi-*`
sets. The program is told only which pages belong to one book. It learns every page a second time from a copy that
looks scanned again, a little tilted, softer and lighter, so that a rescanned page keeps its writer. A page with a
known fault in the published PDF does not teach.

- `learn.py`: downloads the books and learns the traits again. It needs no GPU.

The traits have learned from the books they are tested on here, so these tests make the measure look better than
it will be on a new book. To judge it, learn without one year and replay that year. No book of 2022 or 2023 was
used, so those can test it.
