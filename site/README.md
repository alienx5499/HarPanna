# The web page

The page is at harpanna.0xprabal.com. `page.html` and `parts/` hold the text, `numbers.json` has every value in it. `build.py` puts them together as `index.html`, which opens from the file system and loads nothing from the web.

```sh
uv run build.py           # stops and lists what is missing
uv run build.py --draft   # marks the gaps in yellow instead
uv run test_build.py
node shoot.mjs            # the page at five widths in shots/, needs Chrome and Node 22 or newer
```

Both Python scripts need Python 3.15, because `recorded.py` takes the rules for a page number and its probability from `../src`.

## Putting it online

Vercel builds from GitHub with Root Directory `site` and runs no build step. So `index.html` is committed, and it has to be built again after every change. `.vercelignore` keeps the scripts and the parts of the page out.

## The film and the write-up

The page works without them. It shows the poster and says that the video is not there yet, and it has no write-up link. To add them, put the files here, run `uv run build.py` and commit `index.html` too.

| File | What |
|---|---|
| `video/har-panna.mp4` | the film, H.264 and AAC, 1920 x 1080, under 100 MB |
| `video/poster.webp` | one still, now a drawn one |
| `video/har-panna.vtt` | English captions, made from the narration lines and their times. Make them again if the film's cut changes |
| `write-up.pdf` | the write-up |

`video.length` in `numbers.json` is like "2:20". While it is empty, the page gives no length.

## The check

The numbers under the 33 pages come out of the recorded answers in `../data`. The build stops if Patram did not read the printed 13 on both pages, because the words of the page say so. Without the recorded answers a draft shows my labels and says it on the page.

## The result screens

`books/ready.html`, `books/swapped.html` and `books/held.html` are written by `books.py` from the recorded answers, with names and small square codes covered (`codes.json` has a box for every code). It needs CBSE's PDFs in `../local/documents`. After a change to them:

```sh
../.venv/bin/python -B books.py
node shoot.mjs books
../.venv/bin/python scenes.py
uv run build.py
```

The verdict and the reason beside each picture come out of the screen itself. The build stops if a screen shows uncovered names, or if its verdict is not the one that `held` in `numbers.json` says.

## Pictures

All pictures are AVIF, only the logos are not. The scripts run with `../.venv/bin/python`. `scenes.py` and `closing.py` read the drawings and the film's layers, which are not in this repository.

- `scenes.py` makes the web sizes of the drawn pictures, 960, 1920 and 3840 wide for the three large scenes.
- `pictures.py` cuts the pages out of CBSE's PDF and covers what the examiner wrote.
- `closing.py` packs the last scene from the layers of the film. `node shoot.mjs still` and then `scenes.py` make its picture for browsers without scripts.
- `node shoot.mjs films` records the check and the last scene as films in `shots/`, to look at the motion. It needs ffmpeg.

The logo is `../docs/logo.svg`, with one shape each for the sheet, its corner and the two pegs.

## Styles

`style.css` has the colours, the fonts and what several parts share. `scene.css`, `loader.css`, `check.css`, `sections.css`, `film.css`, `results.css` and `closing.css` each belong to the parts they are named after. `build.py` puts them all into `index.html`, so a browser loads one file. The page is light only.

Geist Serif, IBM Plex Sans and Noto Serif Devanagari are under the SIL Open Font License. Its notice is inside the font files.

Each picture, script and style sheet has a mark of its content in its address, like `?v=1a2b3c4d`. Browsers keep it for a year (`vercel.json`), and a changed file gets a new mark from `build.py`.
