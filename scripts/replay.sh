#!/bin/sh
# Replays every recorded answer and writes one result table per test set into the folder given (default: results).
# Needs no GPU, no model and no download of the books.
set -eu
cd "$(dirname "$0")/.."
out=${1:-results}
mkdir -p "$out"

# The answers were recorded on an Apple M5 Max. 6.25 dollars an hour is the AWS price of the nearest Mac, an M4 Max.
for set in data/books-* data/hindi-* data/no-numbers-*; do
  uv run --locked pagereader check "$set" --price-per-hour 6.25 > "$out/$(basename "$set").txt"
done
for set in data/page-* data/sideways-*; do
  uv run --locked pagereader evaluate "$set" --price-per-hour 6.25 > "$out/$(basename "$set").txt"
done
