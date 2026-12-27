// First come small pictures. The logo waits for them, until four seconds after the page was opened, and its two lines show how many are there.
// Then it moves to its spot at the top, and the best picture for this screen takes the place of each small one.
// When all of them are there at once, as on a second visit, the logo does not show.
(async () => {
  const loader = document.querySelector(".loader");
  const mark = loader.querySelector("svg");
  const page = document.documentElement;
  const first = document.querySelector(".hero img");
  const line = navigator.connection;
  const isSparing = Boolean(line?.saveData || line?.effectiveType?.endsWith("2g"));
  const pictures = [...document.images].filter((picture) => !isSparing || picture === first);
  const pause = (milliseconds) => new Promise((done) => setTimeout(done, milliseconds));

  /** Changes a small picture for the best one, once that is there. On a phone some have a picture of their own. */
  async function sharpen(picture) {
    if (isSparing || !picture.dataset.best || picture.currentSrc !== picture.src) return;
    const best = Object.assign(new Image(), {
      fetchPriority: "low",
      sizes: picture.sizes,
      srcset: picture.dataset.best,
    });
    await best.decode().then(
      () => (picture.srcset = picture.dataset.best),
      () => {},
    );
  }

  function arrived(picture) {
    if (picture.complete) return Promise.resolve();
    return new Promise((done) =>
      ["load", "error"].forEach((end) => picture.addEventListener(end, done, { once: true })),
    );
  }

  async function moveToTop() {
    const leaning = getComputedStyle(mark).transform;
    mark.style.animation = "none";
    const from = mark.getBoundingClientRect();
    const to = document.querySelector(".name svg").getBoundingClientRect();
    const isSeen = to.bottom > 0;
    const size = to.height / from.height;
    const [x, y] = getComputedStyle(mark).transformOrigin.split(" ").map(parseFloat);
    const move = `translate(${to.left + x * size - from.left - x}px, ${to.top + y * size - from.top - y}px) scale(${size})`;
    if (isSeen) page.classList.add("landing");
    loader.animate(
      { opacity: [1, 0] },
      { duration: 450, delay: 150, fill: "both", pseudoElement: "::before" },
    );
    await mark.animate(
      isSeen ? { transform: [leaning, move] } : { transform: [leaning, leaning], opacity: [1, 0] },
      { duration: 700, easing: "cubic-bezier(.6, 0, .2, 1)", fill: "forwards" },
    ).finished;
    page.classList.remove("landing");
  }

  for (const picture of pictures) picture.loading = "eager";
  const all = pictures.map(arrived);
  const opening = first.decode().catch(() => {});
  const isThere = Promise.all([opening, document.fonts.ready, ...all]).then(() => true);
  if (await Promise.race([isThere, pause(250)])) {
    await Promise.race([sharpen(first), pause(150)]);
    await loader.animate({ opacity: [1, 0] }, { duration: 200, fill: "forwards" }).finished;
  } else {
    loader.classList.add("shown");
    const parts = mark
      .getAnimations({ subtree: true })
      .filter((each) => each.effect.getComputedTiming().iterations === 1);
    const isDrawn = Promise.all(parts.map((each) => each.finished));
    let count = 0;
    for (const each of all)
      each
        .then(() => {
          count += 1;
          return isDrawn;
        })
        .then(() => loader.style.setProperty("--done", count / all.length));
    await Promise.race([isThere, pause(4000 - performance.now())]);
    await isDrawn;
    loader.style.setProperty("--done", 1);
    await pause(300);
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) await moveToTop();
  }
  loader.remove();
  await Promise.all(all);
  await sharpen(first);
  await Promise.all(pictures.map(sharpen));
})();
