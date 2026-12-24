# Page streams: a slice of a public benchmark

A stream is a pile of scanned documents, one after the other. For two pages that follow each other, the task is to say if the second one belongs to the same document as the first.

This page was written on 25 December 2026, before any model answered one of these pairs. The wording of the question was not tried on any page of this benchmark.

## Source

The test split of [TABME++](https://huggingface.co/datasets/bevaya/TABMEpp), MIT licence, at version `46747c21eae9d2b0d138554aedf4af4980520711`. It has 6,237 pages of 2,238 documents from a public archive of the tobacco industry, put together by a script into 5,000 streams. `documents.json` holds the links and hashes. The paper is [Large Language Models for Page Stream Segmentation](https://arxiv.org/abs/2408.11981).

## The pairs

- The 5,000 streams hold 147,143 pairs of neighbours. `draw_pairs.py` takes 600 of them at random with seed 2026. Every pair has the same chance, so the slice keeps the mix of the benchmark.
- In 375 pairs the second page goes on with the same document. In 225 it starts a new one.
- The drawing code refuses a page of one plain colour, because there is nothing to read. That left out 2 pairs, and the next 2 took their place.
- A document can be in many streams, so a pair can come up more than once. It is then asked once and counted each time.
- The reader sees both whole pages in one picture with a red line between them. It gets no text from the benchmark's OCR.

## The score

The page-level F1 of the paper. A page that starts a new document is the positive class. An answer that is not a clear "no" counts as "goes on", which is the paper's rule for a broken answer.

The 95% interval is the Wilson interval of s = found / (found + missed + invented), turned into F1 by 2s / (1 + s).

Two things differ from the paper. This is a slice and not the whole split. The first page of a stream is left out, because it has no page before it. The paper's scores for whole documents and whole streams need complete streams, so they are not given here.

## Baselines without a model

- **page-shape** says "same document" when both pages have exactly the same shape. Pages of one document were often cropped alike, so the shape gives a lot away. On all 147,143 pairs this rule has an F1 of 0.710.
- **Calling every page new** has an F1 of 0.507 on all pairs.

## Published scores on the whole test split

From Table 4 of the paper. These models read the text from the benchmark's OCR.

| Model | Page-level F1 |
|---|---|
| Mistral-7B, trained for this task | 0.987 |
| GPT-4o, not trained for it, on 10% of the streams | 0.859 |
| XGBoost, trained for it | 0.831 |
| Mistral-7B, not trained for it | 0.575 |
| Phi-3-mini, not trained for it | 0.211 |

## Run it

`uv run pagereader evaluate data/page-streams` prints the scores from the recorded answers. It needs no pictures.

To draw the pictures again, run `uv run --with pyarrow==27.0.0 pagereader fetch data/page-streams`. It downloads 567 MB. The extra package reads the benchmark's parquet files and is needed only here.
