<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg"><img src="docs/logo.svg" alt="Har Panna logo: a sheet of paper held by two red pegs" width="120"></picture></p>

<h1 align="center">Har Panna</h1>

<p align="center"><b>Every page counts.</b> Har Panna checks a scanned exam answer book before a teacher marks it.</p>

<p align="center"><a href="https://github.com/alienx5499/HarPanna/actions/workflows/ci.yml"><img src="https://github.com/alienx5499/HarPanna/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/licence-Apache_2.0-24398a?style=flat-square" alt="Apache 2.0 licence"></a></p>

![Answer book pages hang on a washing line in front of a school. Between two red pegs one page is missing, and a person stands in the gap](docs/hero.png)

If a page is missing, repeated, unreadable, in the wrong order or from another student's book, Har Panna says "Hold this book", shows the page and gives the reason. If it finds none of these, it says "This book can go to a marker."

I built it for the person at a scanning centre who sends books on to markers. Patram, BharatGen's document model, reads the pages. Plain code compares the pages and the handwriting, and fixed rules in [`domain/checks.py`](src/pagereader/domain/checks.py) decide. This is my entry for the Patram Innovision Hackathon, Track 4, Built for Bharat.

In 2026 CBSE scanned more than 98 lakh Class 12 answer books. About 68,000 were scanned again for quality, and a little over 13,000 were still not readable enough ([Free Press Journal, from PTI, 30 May 2026](https://www.freepressjournal.in/education/cbse-on-screen-marking-system-hit-by-20-answer-sheet-mix-ups-scanning-errors-iits-review-digital-evaluation-process)).

- **Web page with a real check:** https://harpanna.0xprabal.com
- **Video (2:58), with captions:** https://youtu.be/oVK-Pc4uJ9M
- **Write-up, two pages:** [WRITE_UP.pdf](WRITE_UP.pdf)

https://github.com/user-attachments/assets/94c1f0cb-6071-43b7-98d2-2667d94f2cba

| What is judged | In short | Proof |
|---|---|---|
| Evaluation quality, 25 points | Five tests on 144 books that the program had never seen, 1,356 planted faults, a baseline that looks only at page numbers, and the public benchmark TABME++ | [Whole books](#whole-books), [benchmark](#public-benchmark), [limits](#limits) |
| Results, 25 points | **314 of 400 planted faults caught (78.5%)** in the last test, unseen books of 2022 and 2023, with the 4-bit copy, 305 with the official weights. Page numbers alone catch 100 and 95. 16 of 38 good books were wrongly held. After the fix that this test led to, so not blind any more: 373 and 374 of 400, and 8 of 38 held | [Test 5](#what-test-5-taught-me), [make it again](#whole-books) |
| Use of Patram, 20 points | Without Patram 80 of 400 are left. It reads the printed number, says if a page can be read, is asked again in doubt, and an unsure answer never counts | [What Patram does](#what-patram-finds-and-what-plain-code-finds) |
| Problem and impact, 15 points | CBSE scanned about 68,000 answer books again in 2026. Teachers I asked said that a check before marking would help | [Teachers](#what-teachers-said) |
| Demo and documentation, 15 points | A web page with a real check, a video, two pages of write-up, and one script that works out the tables without a GPU | [Run it](#run-it) |
| Speed and cost | 27.9 pages a minute on an Apple M5 Max with the 4-bit copy, 11 GB of memory, $3.73 for 1,000 pages | [Speed](#speed) |

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/built-with-dark.png"><img src="docs/built-with-light.png" alt="Built with Patram by BharatGen, Hugging Face, PyTorch, Python, NumPy, MLX, Jinja, uv, pytest and GitHub" width="860"></picture></p>

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/every-fault-dark.svg"><img src="docs/charts/every-fault.svg" alt="One small page for each planted fault of the last test, by kind of fault. Filled pages were found, red outlines were missed" width="860"></picture></p>

## Run it

You need [uv](https://docs.astral.sh/uv/). It gets Python 3.15 itself.

```sh
git clone https://github.com/alienx5499/HarPanna
cd HarPanna
uv sync
uv run pagereader check data/books-2023    # one part of the final test
scripts/replay.sh                          # every test set, one table each in results/
```

These commands replay recorded answers. They need no GPU, no model and no download of the books. [GitHub does the same after every push](.github/workflows/ci.yml): it works the tables out again, shows them in the summary of the run and compares them with [`results/`](results).

To see the screen for one book, download CBSE's PDFs first. The second line writes an HTML file under `local/`.

```sh
uv run pagereader fetch data/books-2018
uv run pagereader show data/books-2018 12-029_geography
```

To check one new scanned PDF on a Mac with Apple Silicon:

```sh
uv run --extra mlx pagereader check-book FILE.pdf
```

In a terminal it opens these screens, built with Textual and Rich. They show each page as soon as Patram has read it, then the answer and the pages to look at. Anywhere else, for example in a script, it prints the answer as text. Both ways write the same as an HTML page under `local/`. The model has to be there first, see [Run the model yourself](#run-the-model-yourself).

![The terminal says Hold this book, 3 of 33 pages to look at. Page 14 is repeated, pages 26 and 28 are blurred or not the right way up. Page 13 and page 14 are shown beside each other and are the same](docs/terminal-result.png)

![All 33 pages of the book in the terminal, pages 14, 26 and 28 marked in red. Page 7 is shown large, with its printed number 7, sharp and the right way up, handwriting 0.8 times the usual distance](docs/terminal-pages.png)

This is a Hindi book of the 2026 exam as CBSE published it. I covered the square codes on its pages before the run, and a punched number in these pictures. The recorded answers for the uncovered file also flag page 32, an empty sheet on its side: there the 4-bit copy said "graph", and with the code covered it said "empty". The run took 123 seconds from the command to the answer, 11 of them to load the model.

## What teachers said

I showed a book that Har Panna had stopped to a small group of teachers and asked what they thought. Most of them said that pages do get missed or repeated in scans, and that they then lose time going through the answer book by hand. All of them said a check like this before marking would help. A false alarm is fine with them. Most added that they would rather look at a page twice than miss a student's answer, but it must not happen often. Some also asked that the teacher has the last word. That is how it works: the program gives no marks, and a person decides about each book it holds.

## What I measured

### Whole books

CBSE publishes scanned answer books as model answers. A script plants ten faults in copies of each book, so the right answer for every scan is known: two missing pages, two repeated ones, two pages from another student with the same printed number, one blurred page, one page upside down and two pairs of pages in the wrong order. In test 1 there were eight per book: I added the wrong order after it.

I tested five times, each time on books the program had never seen, with rules that were frozen before the first score. That is what I mean by a blind test. In test 2 I still changed rules during the first 15 minutes of answers. The rules from before the first answer catch 192 and 193 of 210, the frozen ones 192 and 194:

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/blind-tests-dark.svg"><img src="docs/charts/blind-tests.svg" alt="Share of planted faults found in each blind test with its 95% range, beside what page numbers alone find" width="860"></picture></p>

| Test | Books | Planted faults caught, 4-bit | Official weights | Page numbers alone |
|---|---|---|---|---|
| 1: exams of 2017 and 2019 | 42 books, 1,308 pages | 234 of 336 | 238 of 336 | 112 of 336 |
| 2: exams of 2025 | 21 books, 599 pages | 192 of 210 | 194 of 210 | 119 and 118 of 210 |
| 3: exams of 2026 | 22 books, 723 pages | 197 of 220 | 197 of 220 | 125 and 127 of 220 |
| 4: exams of 2024 | 19 books, 469 pages | 164 of 190 | 162 of 190 | 66 and 64 of 190 |
| **5: exams of 2022 and 2023** | 40 books, 829 pages | **314 of 400** | **305 of 400** | 100 and 95 of 400 |

After each test I looked at its mistakes and improved the program. The commands above run it as it is today, after all these changes, so they print higher numbers than this table, and for test 1 they also count the two pairs of pages in the wrong order. "Page numbers alone" is the baseline: it takes the numbers that Patram read and looks only for gaps and doubles.

The frozen rules of every test are in the history. `git log --oneline --grep 'rules were not built on'` lists five commits, one for each test, and `src/` at that commit holds the rules frozen for it. These lines make the blind numbers of test 5 again for the 4-bit copy, 129, 22, 130 and 33 caught faults, together 314:

```sh
git checkout ':/record what the small model says about 2022 and 2023'
for set in books-2022 hindi-2022 books-2023 hindi-2023; do uv run pagereader check data/$set; done
git checkout main
```

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/against-page-numbers-dark.svg"><img src="docs/charts/against-page-numbers.svg" alt="Faults found by kind: Har Panna beside page numbers alone" width="860"></picture></p>

The books of 2022 and 2023 by kind of fault:

| | 4-bit | Official weights | Page numbers alone, 4-bit |
|---|---|---|---|
| Page missing | 60 of 80 | 56 of 80 | 53 of 80 |
| Page repeated | 72 of 80 | 70 of 80 | 39 of 80 |
| Page unreadable | 66 of 80 | 64 of 80 | 1 of 80 |
| Pages in the wrong order | 47 of 80 | 47 of 80 | 6 of 80 |
| Page from another student | 69 of 80 | 68 of 80 | 1 of 80 |
| Good books wrongly held | 16 of 38 | 17 of 38 | 18 of 38 |

Two published books of 2022 have real faults, four in all: in each one page is there twice and another is gone. The program found all four. Page numbers alone found none of them in the blind test.

### What Patram finds and what plain code finds

This is the same blind test with the 4-bit copy, 80 planted faults of each kind. Where two ways found the same fault, both count.

| Planted fault | Printed numbers, read by Patram | Look of the page, judged by Patram | Comparing pages, plain code | Handwriting, plain code | Missed |
|---|---|---|---|---|---|
| Page missing | 60 | 0 | 0 | 0 | 20 |
| Page repeated | 28 | 0 | 72 | 0 | 8 |
| Page from another student | 8 | 0 | 0 | 63 | 11 |
| Page unreadable | 24 | 38 | 0 | 4 | 14 |
| Pages in the wrong order | 47 | 0 | 0 | 0 | 33 |

An unreadable page counts under the printed numbers when it was upside down and Patram found its number after a half turn. With one way left out, the same frozen rules give this:

| Left out | Planted faults caught | Good books wrongly held |
|---|---|---|
| nothing | 314 of 400 | 16 of 38 |
| the look of the page, from Patram | 277 of 400 | 21 of 38 |
| comparing pages | 266 of 400 | 15 of 38 |
| the handwriting | 251 of 400 | 14 of 38 |
| the printed numbers, from Patram | 130 of 400 | 1 of 38 |
| everything from Patram | 80 of 400, all of them repeated pages | 1 of 38 |

`signals.sh` in the evidence file that I handed in with this entry works out both tables. Without the numbers the handwriting finds nothing either, because the program compares handwriting only on pages whose number was read or can be worked out from the pages around them.

### What test 5 taught me

The two exams of test 5 came out far apart:

| Exam | Planted faults caught, 4-bit | Good books wrongly held |
|---|---|---|
| 2023, unseen | 163 of 180 (90.6%) | 5 of 18 |
| 2022, unseen | 151 of 220 (68.6%) | 11 of 20 |
| 2022 again, after the fix | 210 of 220 (95.5%) | 3 of 20 |

Every scanned page of 2022 has two numbers typed onto the PDF later, a running number and a file number, and Patram read those instead of the book's own page number. Now the program takes short typed text off a scan before Patram sees it. No page of any other exam changed. With the official weights the 2022 books give the same numbers after the fix: 210 of 220 faults, 3 of 20 good books held.

The last row is not a blind test, because I found the cause in these same books. The planted faults are the same. I changed one rule after the test, and it makes no difference here: the frozen rules give the same numbers on the new readings.

### The good books it still holds

After the fix the program still holds 8 of the 38 good books of 2022 and 2023, the same eight with both copies of Patram.

- Four are held for the handwriting on one page: a page of drawings, a drawn advertisement, a table of sums, and a page written with more slant than the rest.
- In two the empty back of the cover was not scanned and Patram did not read the next two page numbers. The program sees a jump from 1 to 5 and says that pages are missing.
- In one, pages full of dense writing look alike in the small copy that the program compares, and their numbers were not read.
- In one a world map lies upside down in the file that CBSE published. I had not marked that as a fault, so it counts against the program.

### Telling another student's handwriting

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/handwriting-dark.svg"><img src="docs/charts/handwriting.svg" alt="Two curves: pages of the book itself lie close together, pages of another student lie further away, with the limit between them" width="860"></picture></p>

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/handwriting-limits-dark.svg"><img src="docs/charts/handwriting-limits.svg" alt="Share of another student's pages found against the share of good pages flagged by mistake, at every limit" width="860"></picture></p>

I measured this on 3,192 written pages of 120 books. Each year was scored with weights learned from the other years only.

### Reading the printed page number

| Pages | Reader | Right | 95% interval |
|---|---|---|---|
| 996 pages of 2017 and 2019, unseen then | Patram, 4-bit copy | 961 (96.5%) | 95.2% to 97.5% |
| | Patram, official weights | 959 (96.3%) | 94.9% to 97.3% |
| 136 of them from Hindi books | both | 134 (98.5%) | 94.8% to 99.6% |
| 60 pages of 2018, used to choose the question | Patram, both copies | 59 | 91.1% to 99.7% |
| | Tesseract 5.5.4 on both top corners | 23 | 27.1% to 51.0% |

### Public benchmark

600 page pairs from TABME++ ([MIT](https://huggingface.co/datasets/bevaya/TABMEpp)): does the second page belong to the same document as the first? The score is the F1 of finding the first page of a new document.

| Reader | F1 | 95% interval |
|---|---|---|
| Patram, official weights | 0.852 | 0.811 to 0.885 |
| Patram, 4-bit copy | 0.804 | 0.757 to 0.844 |
| Rule: a new page size means a new document | 0.743 | |
| Rule: every page starts a new document | 0.545 | |

### Speed

I measured both copies on 27 December 2026 on an Apple M5 Max with 36 GB: 64 pages, eight from each of eight exams from 2017 to 2026, two questions about each page, every page twice, with all other apps closed. Asking about several pages at once changed none of the answers.

One page at a time, seconds for one answer:

| | p50 | p75 | p90 | p95 | p99 | Pages a minute | 1,000 pages | Memory |
|---|---|---|---|---|---|---|---|---|
| Patram, 4-bit copy | 0.98 | 1.43 | 1.77 | 1.81 | 1.87 | 27.9 | $3.73 | 11 GB |
| Patram, official weights | 0.93 | 1.45 | 1.76 | 1.80 | 1.85 | 28.1 | $3.71 | 18 GB |

p50 means that half of all answers came within this time, p95 that 95% did. The price takes $6.25 an hour, what AWS asks for `mac-m4max.metal`, the nearest Mac it rents, with a minimum of 24 hours ([price list](https://instances.vantage.sh/aws/ec2/mac-m4max.metal)). I found no price for an M5 Max.

Several pages at once, where p50 is the time until all pages asked together are answered:

| Pages at once | 4-bit: pages a minute | p50 | 1,000 pages | Memory | Official: pages a minute | p50 | 1,000 pages | Memory |
|---|---|---|---|---|---|---|---|---|
| 1 | 27.9 | 0.98 s | $3.73 | 11 GB | 28.1 | 0.93 s | $3.71 | 18 GB |
| 2 | 27.4 | 2.00 s | $3.80 | 12 GB | 28.2 | 2.40 s | $3.70 | 21 GB |
| 4 | 25.8 | 4.25 s | $4.03 | 15 GB | 27.5 | 3.98 s | $3.79 | 26 GB |
| 8 | 24.9 | 8.72 s | $4.19 | 21 GB | does not fit in 36 GB | | | |

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/pages-together-dark.svg"><img src="docs/charts/pages-together.svg" alt="Pages a minute and seconds until half of the answers are there, for 1, 2, 4 and 8 pages at once, both copies of Patram" width="860"></picture></p>

Several pages at once are not faster on this Mac, and each answer takes longer, so the program asks about one page at a time. I had no smaller machine to measure. Two copies of the 4-bit model side by side read 28.3 pages a minute and three 26.4, against 27.6 for one in the same run.

Whole books are a little slower. This is every question the program asked about the 509 pages of the English books of 2025, one after another:

| Seconds for one answer | p50 | p75 | p90 | p95 | p99 | Pages a minute | 1,000 pages |
|---|---|---|---|---|---|---|---|
| Patram, 4-bit copy | 1.48 | 1.51 | 1.59 | 1.78 | 1.98 | 25.3 | $4.12 |
| Patram, official weights | 1.40 | 1.45 | 1.48 | 1.77 | 1.91 | 26.7 | $3.90 |

The two measurements differ because this one holds the extra questions that the program asks in doubt, and because it is another run with other pages.

### What the 4-bit copy costs

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/two-copies-dark.svg"><img src="docs/charts/two-copies.svg" alt="The 4-bit copy beside the official weights: faults found, speed, cost and memory" width="860"></picture></p>

Very little here. Over the five tests it caught 1,101 of 1,356 planted faults and the official weights 1,096. In the fifth test that was 314 against 305 of 400. After the fix it is 373 against 374, and each wrongly holds 8 of 38 good books. On the public benchmark it scores 0.804 against 0.852. It saves memory and disk, not time: 11 GB of memory against 18 GB, and files of 4.55 GB against 15.52 GB.

## How it works

![Four pictures in a row: the scan comes in, Patram reads a page, a ruler compares two pages, and one page is held by a red peg](docs/how-it-works.png)

1. Text that a program typed onto the scan later, such as an archive number, is taken off.
2. Patram reads the printed page number in the top strip of each page.
3. Patram says if a teacher can read the whole page. Plain code measures how sharp the scan is, so a sharp map or an almost empty page is not called blurred.
4. Where these leave a doubt, Patram is asked once more. If a page looks unreadable: is it a map, a graph sheet, writing or empty? If no number was found: is there one when the page is turned upside down?
5. Plain code compares a small copy of the ink of every page with all others in the book. A page that is there twice stands out, also when it was scanned a second time.
6. Plain code measures the handwriting: 40 numbers for each page that differ between writers and stay alike within one book. I learned which 40 from 120 books of 2017 to 2019 and 2024 to 2026. A page is compared with the pages of its book that are most like it. At 1.6 times the usual distance it is flagged as another student's.
7. The rules put this together. A graph sheet is one picture but counts as four printed pages. An extra booklet starts again at 1. One misread number does not mean that a page is gone. An unused page that lies the wrong way up is no reason to hold a book.

A yes or no from Patram counts only at a probability of 0.6 or more. Below that it means "could not tell", and that never proves a page good or bad.

The code has four layers, `domain`, `application`, `adapters` and `cli`, and a check in the tests keeps the rules free of files, models and packages.

### What I tried and left out

- **"Does the writing carry on from the page before?"** and **"Does a new answer start here?"** With the 4-bit copy they changed nothing on the 2018 books: 111 of 128 planted faults with them and without. With the official weights they wrongly held 9 of 13 good books instead of 5.
- **"Did the same person write both pages?"** The 4-bit copy said yes to all 160 pictures I showed it, also where the second page came from another student. That is why plain code measures the handwriting.
- **A closer picture of the page number.** It would have put right at most 30 of 118 numbers that were misread or missed. Most of the others are cut off or faded in the scan.

## Run the model yourself

Apple Silicon, 4-bit copy:

```sh
uv run --extra mlx hf download marutichintan/Patram1.5-7B-mlx-4bit --revision 9e18547c423aee9832f3c183c054848e1b052dc0 --local-dir local/models/patram-4bit
uv run pagereader fetch data/books-2024
uv run --extra mlx pagereader check data/books-2024 --live --reader patram-4bit
```

Official weights, on an NVIDIA GPU or a Mac with enough memory. The model page asks you to accept access terms, so run `uv run --extra official hf auth login` first.

```sh
uv run --extra official hf download bharatgenai/Patram1.5-7B --revision 02bef1fe7f87ee19288aacca852a7314567e3d96 --local-dir local/models/patram-official
uv run pagereader fetch data/books-2024
uv run --extra official pagereader check data/books-2024 --live --reader patram-official
```

`--live` asks only for answers that are not recorded yet, so a stopped run continues. To ask everything again, move the file in `data/books-2024/answers/` away.

The model folders carry their own Python code, which runs when the model loads. On macOS the model process has no network access. On other systems it is not blocked.

## Data, labels and privacy

[`data/README.md`](data/README.md) lists every test set and what it was used for. Claude read the labels from enlarged pictures of the pages, so neither Patram nor OCR marks its own work.

The test sets hold links, file hashes, labels and recorded answers, not answer book pages. `fetch` downloads those from CBSE. A few pages can be seen in the pictures of this repo and on the web page, with the square codes covered. CBSE's [site policy](https://www.cbse.gov.in/cbsenew/documents/WEBSITE_POLICY_U.pdf) allows reproduction with credit. The screen covers names, roll numbers and signatures in the picture itself.

## Limits

- A scan that lost its last pages can pass.
- Pages in the wrong order are the weakest kind: 47 of 80 found in test 5, and 70 of 80 after the fix.
- A page from another student passes if the handwriting is close to that of the book. Six of 80 still do after the fix. Their pages are 0.85 to 1.48 times as far away as usual, and the limit is 1.6.
- Good books are held too often: 16 of 38 in test 5, and 8 of 38 after the fix ([why](#the-good-books-it-still-holds)).
- CBSE's books come from different scanners, so a planted page from another book often has paper of another colour. The program does not use that. In a centre with one scanner it would not help.
- Planted repeats are exact copies. A page scanned twice for real is harder to find.
- CBSE published these books as model answers, so I expect an average book to be harder to read.
- The screen for a new PDF shows the pages as they were scanned, names included. It stays on your computer, under `local/`.

## Licence

[Apache 2.0](LICENSE) for the code. The books belong to CBSE, Patram to BharatGen.
