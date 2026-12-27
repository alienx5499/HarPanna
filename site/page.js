// The replay of the check, the slider and the copy button. Without this script the page shows the end of the replay.
const check = document.querySelector("#check");
const stage = check.querySelector(".stage");
const frame = check.querySelector(".frame");
const now = check.querySelector(".now");
const told = check.querySelector("[role=status]");
const slider = check.querySelector(".slide input");
const button = check.querySelector("[data-check]");
const places = [...check.querySelectorAll(".pages li")];
const papers = [...check.querySelectorAll(".paper")];
const stop = places.findIndex((place) => place.classList.contains("held"));
const still = matchMedia("(prefers-reduced-motion: reduce)");
const read = (place) => place.querySelector(".read").textContent;
let run = 0;

function slideTo(share) {
  slider.value = share * 100;
  stage.style.setProperty("--slide", share);
}

/** Lays small pictures of two pages in a row over the two large ones. Without a place it takes them away again. */
function show(index) {
  papers.forEach((paper, side) => {
    paper.querySelector(".passing")?.remove();
    const place = places[index - 1 + side];
    paper.style.visibility = index === undefined || place ? "" : "hidden";
    if (!place) return;
    const passing = place.querySelector("img").cloneNode();
    passing.className = "passing";
    paper.append(passing);
  });
}

function point(place) {
  const picture = place.querySelector("img");
  for (const [name, value] of [["x", place.offsetLeft - 4], ["y", place.offsetTop - 4], ["w", picture.offsetWidth + 8], ["h", place.offsetHeight + 8]])
    frame.style.setProperty(`--${name}`, `${value}px`);
}

function wait() {
  check.classList.add("waiting");
  check.classList.remove("moving");
  places.forEach((place) => place.classList.remove("seen"));
  slideTo(0);
  show(0);
  now.textContent = `${places.length} scans, not checked yet`;
}

function finish() {
  run += 1;
  check.classList.remove("waiting", "moving");
  show();
  slideTo(1);
  now.textContent = `Stopped at page ${stop + 1}`;
  told.textContent = check.querySelector(".verdict").textContent;
  button.textContent = "Check it again";
}

const pause = (milliseconds) => new Promise((done) => setTimeout(done, milliseconds));

async function replay() {
  wait();
  const mine = (run += 1);
  check.classList.add("moving");
  button.textContent = "Skip";
  for (let index = 0; index <= stop; index += 1) {
    point(places[index]);
    show(index);
    await pause(index < 3 ? 420 : 300);
    if (mine !== run) return;
    places[index].classList.add("seen");
    now.textContent = read(places[index]);
    await pause(120);
    if (mine !== run) return;
  }
  now.textContent = `${read(places[stop])} again`;
  show();
  check.classList.remove("waiting");
  await pause(1100);
  const start = performance.now();
  for (let share = 0; share < 1; ) {
    await new Promise(requestAnimationFrame);
    if (mine !== run) return;
    share = Math.min(1, (performance.now() - start) / 1600);
    slideTo(share * share * (3 - 2 * share));
  }
  finish();
}

slider.addEventListener("input", () => slideTo(slider.value / 100));
button.addEventListener("click", () => {
  if (check.classList.contains("moving")) return finish();
  if (stage.getBoundingClientRect().top < 0) check.scrollIntoView();
  replay();
});
if (still.matches) {
  finish();
  button.hidden = true;
} else {
  wait();
  new IntersectionObserver((seen, watcher) => {
    if (!seen.some((each) => each.isIntersecting)) return;
    watcher.disconnect();
    if (run === 0) replay();
  }, { rootMargin: "0px 0px -30% 0px" }).observe(check.querySelector(".desk"));
}

const copy = document.querySelector("[data-copy]");
copy.addEventListener("click", async () => {
  const command = document.querySelector(".command code");
  try {
    await navigator.clipboard.writeText(command.textContent);
    copy.textContent = "Copied";
  } catch {
    getSelection().selectAllChildren(command);
    copy.textContent = "Selected";
  }
  setTimeout(() => (copy.textContent = "Copy"), 2000);
});

document.querySelector(".menu nav").addEventListener("click", ({ target }) => target.closest("a") && (target.closest("details").open = false));

// Once the page itself is there, fetch the pictures further down too, so that none of them comes late.
addEventListener("load", () => {
  if (navigator.connection?.saveData) return;
  for (const picture of document.querySelectorAll("img[loading=lazy]")) picture.loading = "eager";
});
