# The test sets

All pages come from documents that CBSE has published, or from the public benchmark TABME++. No PDF is in this
repository: `documents.json` in each folder has the address, size and SHA-256 of every file. Where the address is a ZIP
file, the hash is that of the one PDF inside.

| Folder | What it holds | Used for |
|---|---|---|
| `books-2018` | 16 answer books, 454 pages | building the rules |
| `books-2017`, `hindi-2017` | 16 and 4 books, 630 pages | first test, then building |
| `books-2019`, `hindi-2019` | 18 and 4 books, 678 pages, turned upright | first test, then building |
| `no-numbers-2017` | 2 English books, 34 pages, whose printed numbers cannot be read in the scan | as above |
| `books-2025`, `hindi-2025` | 17 and 4 books, 599 pages | second test, then building |
| `books-2026`, `hindi-2026` | 18 and 4 books, 723 pages | **third and final test** |
| `page-numbers-2018` | 60 pages from 3 books | choosing how to ask for the small printed page number |
| `page-numbers-2017-2019` | 996 pages | reading that number on pages that were unseen then |
| `sideways-2019` | 617 written pages as published | noticing a page that lies on its side |
| `page-streams` | 600 page pairs from TABME++ | finding the first page of a new document |
| `handwriting` | 59 books of 2022 to 2024 | learning what differs between two hands |

## Where the labels come from

Claude looked at an enlarged picture of every page and wrote down the printed number and the kind of page: written,
graph, map, booklet cover or empty. A number that could not be read is `null`. Neither Patram nor OCR was used for
the labels, so the reader under test never marks its own work.

`pages.json` also lists the faults that the published PDF already had, under `real_faults`. This says how the PDF on
the website was put together. It does not say how the book was scanned for marking.

## Planted faults

Each book is used once as published and ten more times with one fault: two missing pages, a page repeated next to
itself, a page repeated later, two pages from another student's book with the same printed number, one blurred page,
one page upside down and twice two neighbouring pages in the wrong order. The other student's book is from the same
group of subjects, for example psychology for political science, because CBSE publishes one book for each subject.
`pagereader plant` chooses the pages from a fixed seed, which is the year of the books. No fault is planted within
three places of a real one.

21 of the 22 books of 2019 are published with their pages lying on their side. `turns` in `documents.json` has the
degrees that bring each page upright. `sideways-2019` keeps the pages as they were published.
