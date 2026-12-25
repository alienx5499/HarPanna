# The test sets

All pages come from documents that CBSE has published, or from the public benchmark TABME++. No PDF is in this
repository: `documents.json` in each folder has the address, size and SHA-256 of every file.

| Folder | What it holds | Used for |
|---|---|---|
| `page-numbers` | 60 pages from 3 books of 2018 | reading the small printed page number |
| `answer-books` | 16 books of 2018, 128 planted faults | building the rules |
| `unseen-2017` | 16 books of 2017, 547 pages, 128 planted faults | final test |
| `unseen-2019` | 18 books of 2019, 590 pages, turned upright, 144 planted faults | second final test |
| `unseen-hindi-2017`, `unseen-hindi-2019` | 8 Hindi books, 171 pages, 64 planted faults | the same test in Hindi |
| `unseen-2017-no-numbers` | 2 English books, 34 pages | books whose printed numbers cannot be read in the scan |
| `sideways-pages` | 617 written pages of 2019, as published | noticing a page that lies on its side |
| `page-streams` | 600 page pairs from TABME++ | finding the first page of a new document |

## The order of work

1. I built the rules on the 2018 books only, then froze them.
2. The labels, the planted faults and the hash of every picture of the unseen sets were fixed before a model was
   asked about any of these pages.
3. Each unseen set was run once with each reader. The answers are in `answers/`, so `pagereader check` and
   `pagereader evaluate` print the tables without a GPU.

## Where the labels come from

Claude looked at an enlarged picture of every page and wrote down the printed number and the kind of page: written,
graph, map, booklet cover or empty. A number that could not be read is `null`. Neither Patram nor OCR was used for
the labels, so the reader under test never marks its own work.

`pages.json` also lists the faults that the published PDF already had, under `real_faults`. 13 of the 44 unseen books
have at least one. This says how the PDF on the website was put together. It does not say how the book was scanned for
marking.

## Planted faults

Each book is used once as published and eight more times with one fault: two missing pages, a page repeated next to
itself, a page repeated later, two pages from another student's book in the same subject with the same printed number,
one blurred page and one page upside down. `pagereader plant` chooses the pages from a fixed seed: 2018, 2017 or 2019.
No fault is planted within three places of a real one.

21 of the 22 books of 2019 are published with their pages lying on their side. `turns` in `documents.json` has the
degrees that bring each page upright. `sideways-pages` keeps the pages as they were published.
