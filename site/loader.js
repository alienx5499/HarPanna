// The logo draws itself and waits for the first picture and the letters, for four seconds at most. Then it moves to its spot at the top.
(async () => {
  const loader = document.querySelector(".loader");
  const mark = loader.querySelector("svg");
  const spot = document.querySelector(".name svg");
  const page = document.documentElement;
  const drawn = mark.getAnimations({ subtree: true }).filter((each) => each.effect.getComputedTiming().iterations !== Infinity);
  const ready = [...drawn.map((each) => each.finished), document.fonts.ready, document.querySelector(".hero img").decode().catch(() => {})];
  await Promise.race([Promise.all(ready), new Promise((done) => setTimeout(done, 4000))]);

  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const leaning = getComputedStyle(mark).transform;
    mark.style.animation = "none";
    const from = mark.getBoundingClientRect();
    const to = spot.getBoundingClientRect();
    const seen = to.bottom > 0;
    const size = to.height / from.height;
    const [x, y] = getComputedStyle(mark).transformOrigin.split(" ").map(parseFloat);
    const move = `translate(${to.left + x * size - from.left - x}px, ${to.top + y * size - from.top - y}px) scale(${size})`;
    const timing = { duration: 700, easing: "cubic-bezier(.6, 0, .2, 1)", fill: "forwards" };
    if (seen) page.classList.add("landing");
    loader.animate({ opacity: [1, 0] }, { duration: 450, delay: 150, fill: "both", pseudoElement: "::before" });
    await mark.animate(seen ? { transform: [leaning, move] } : { transform: [leaning, leaning], opacity: [1, 0] }, timing).finished;
  }
  page.classList.remove("landing");
  loader.remove();
})();
