// The last scene: the missing page comes in on the wind, two red pegs close on it, and the person walks away.
// Everything is drawn from the time alone, in pixels of the courtyard, 1920 wide. With reduced motion only the end is drawn.
const yard = document.querySelector(".yard");
const canvas = yard.querySelector("canvas");
const pen = canvas.getContext("2d");
const parts = JSON.parse(yard.dataset.layers);
const quiet = matchMedia("(prefers-reduced-motion: reduce)");
const sheet = new Image();
const LANDS = 2.3,
  BITES = [2.55, 2.85],
  LEAVES = 3.9,
  PACE = 1.75; // Seconds, and steps in a second.
// The moment that stands still for readers who ask for less motion. A narrow window shows only the middle of the courtyard.
const end = () => (canvas.clientWidth > innerWidth ? 6.6 : 9.2);
const gusts = [
  [0, 14],
  [LANDS, 13],
];
const between = (low, value, high) => Math.min(high, Math.max(low, value));
const smooth = (share) => share * share * (3 - 2 * share);

function lay(name, x, y, wide, tall) {
  pen.drawImage(sheet, ...parts[name].from, x, y, wide, tall);
}

/** A light wind runs along the line. A gust is a time and a strength, it passes from left to right and dies out. */
function wind(time, place) {
  const steady = 5 * Math.sin(time * 1.7 - place * 0.75) + 2.5 * Math.sin(time * 3.9 - place * 1.3 + 1);
  return gusts.reduce((push, [start, strength]) => {
    const since = time - start - place * 0.07;
    return since < 0 ? push : push + strength * Math.exp(-since * 1.6) * Math.sin(since * 5.5);
  }, steady);
}

// Where a page is cut into strips. Its upper edge stays straight under the pegs, below it every strip leans a little more.
const CUTS = [0, ...Array.from({ length: 9 }, (_, cut) => 0.08 + (0.92 * cut) / 8)];

/** A page hangs from its upper edge: the lower a part of it is, the further the wind pushes it. */
function hang(name, push, { x = 0, y = 0, turn = 0 } = {}) {
  const [left, top, wide, tall] = parts[name].at,
    [fromX, fromY, fromWide, fromTall] = parts[name].from;
  const bent = CUTS.map((cut) => {
    const low = Math.max(0, (cut - 0.08) / 0.92);
    return [push * low ** 1.5 - wide / 2, cut * tall - Math.abs(push) * low * low * 0.08];
  });
  pen.save();
  pen.translate(left + wide / 2 + x, top + y);
  pen.rotate(turn);
  const straight = pen.getTransform();
  for (let strip = 0; strip < CUTS.length - 1; strip += 1) {
    const [atX, atY] = bent[strip],
      [nextX, nextY] = bent[strip + 1],
      high = nextY - atY;
    // A strip reaches a little below its end, so that no seam shows. The next one covers that.
    const from = CUTS[strip] * fromTall,
      end = Math.min(fromTall, CUTS[strip + 1] * fromTall + 1);
    pen.setTransform(straight);
    pen.transform(1, 0, (nextX - atX) / high, 1, atX, atY);
    pen.drawImage(
      sheet,
      fromX,
      fromY + from,
      fromWide,
      end - from,
      0,
      0,
      wide,
      ((end - from) * high) / (CUTS[strip + 1] * fromTall - from),
    );
  }
  pen.restore();
}

function missingPage(time) {
  const share = between(0, (time - LANDS + 1.7) / 1.7, 1),
    far = 1 - share;
  if (share === 0) return;
  const swing = Math.sin(share * 9.2 + 0.9),
    held = between(0, (time - BITES[0]) / 0.12, 1);
  const [x, y, wide, tall] = parts["day-shade"].at;
  pen.globalAlpha = share ** 3;
  lay("day-shade", x + 150 * far, y, wide, tall);
  pen.globalAlpha = 1;
  hang("day-6", wind(time, 5) * share - 46 * swing * far ** 0.6, {
    x: 700 * far ** 1.25 + 70 * swing * far,
    y: 5 * (1 - held) - 900 * far ** 1.25,
    turn: -0.2 * swing * far,
  });
}

/** A red peg sits on the bare line, opens when the page is near, and bites. */
function peg(name, time, bites) {
  const [x, y, wide, tall] = parts[name].at,
    opens = LANDS - 0.35;
  pen.save();
  if (time < opens || time >= bites) {
    const since = Math.max(0, time - bites);
    pen.translate(x + wide / 2, y + tall * 0.6);
    if (time >= bites) pen.rotate(0.22 * Math.exp(-since * 7) * Math.cos(since * 24));
    lay(name, -wide / 2, -tall * 0.6, wide, tall);
  } else {
    const up =
      30 * smooth(between(0, (time - opens) / 0.2, 1)) * (1 - between(0, (time - bites + 0.1) / 0.1, 1) ** 2);
    const [, , openWide, openTall] = parts["peg-red-open"].from,
      size = (tall * 1.03) / openTall;
    lay("peg-red-open", x + wide / 2 - tall * 0.31, y - up, openWide * size, openTall * size);
  }
  pen.restore();
}

// The person: the upper body is a picture, the legs are drawn. Sizes are in pixels of the picture of the person, FLOOR is
// where the shoes stand in it. A foot on the ground stays where it is until the body has passed it.
const SIZE = 0.565,
  GROUND = 868,
  FLOOR = 960,
  STEP = 149,
  THIGH = 78,
  SHIN = 75,
  DOWN = 0.58;
const MIDDLE = { "clerk-look": 226, "clerk-body": 1282, "clerk-carry": 921 };

function foot(steps, side, first) {
  const near = 2 * Math.round((steps - side) / 2) + side,
    past = steps - near;
  const stood = (step) => (step < first ? first - 0.14 : step);
  if (Math.abs(past) <= DOWN)
    return {
      at: stood(near),
      up: 0,
      tilt: 0.72 * Math.max(0, (past - 0.12) / 0.46) ** 1.5 - 0.36 * Math.max(0, (-past - 0.36) / 0.22),
    };
  const from = past > 0 ? near : near - 2,
    share = (steps - from - DOWN) / (2 - 2 * DOWN),
    start = stood(from);
  return {
    at: start + (from + 2 - start) * smooth(share),
    up: 16 * Math.sin(share * Math.PI),
    tilt: 0.72 * (1 - share) ** 2 - (0.36 * Math.max(0, share - 0.45)) / 0.55,
  };
}

function leg(hipX, hipY, { at, up, tilt }, far) {
  // The shoe turns about its tip when the heel lifts, and about its heel when the tip lifts.
  const tip = tilt > 0 ? 31 : -7,
    x = at * STEP + tip - tip * Math.cos(tilt) + 20 * Math.sin(tilt),
    y = -up - 2 - tip * Math.sin(tilt) - 20 * Math.cos(tilt);
  const reach = Math.min(THIGH + SHIN - 0.3, Math.hypot(x - hipX, y - hipY)),
    straight = Math.atan2(y - hipY, x - hipX);
  const thigh = straight - Math.acos((THIGH ** 2 + reach ** 2 - SHIN ** 2) / (2 * THIGH * reach));
  const kneeX = hipX + THIGH * Math.cos(thigh),
    kneeY = hipY + THIGH * Math.sin(thigh),
    shin = Math.atan2(y - kneeY, x - kneeX);
  pen.save();
  pen.translate(x, y);
  pen.rotate(tilt);
  lay("shoe", -19, -12, 56, 36);
  pen.restore();
  const beside = (fromX, fromY, angle, wide) => [
    fromX - Math.sin(angle) * wide,
    fromY + Math.cos(angle) * wide,
  ];
  const knee = (thigh + shin) / 2,
    cuff = [kneeX + Math.cos(shin) * (SHIN - 2), kneeY + Math.sin(shin) * (SHIN - 2)];
  const back = [beside(hipX, hipY, thigh, 20), beside(kneeX, kneeY, knee, 18), beside(...cuff, shin, 16.5)];
  const front = [
    beside(...cuff, shin, -16.5),
    beside(kneeX, kneeY, knee, -18),
    beside(hipX, hipY, thigh, -20),
  ];
  pen.beginPath();
  pen.moveTo(...back[0]);
  pen.arcTo(...back[1], ...back[2], 48);
  pen.lineTo(...back[2]);
  pen.lineTo(...front[0]);
  pen.arcTo(...front[1], ...front[2], 48);
  pen.lineTo(...front[2]);
  pen.closePath();
  pen.fillStyle = far ? "#0c1a33" : "#122447";
  pen.fill();
  pen.lineWidth = 1.6;
  pen.strokeStyle = "#0a1526";
  pen.stroke();
}

/** steps is how far the feet are. first is the step on which they start, a person who comes into the picture has none. */
function person(startX, steps, body, first = -Infinity) {
  const share = between(0, (steps + 1 - DOWN - first) / 1.02, 1);
  const moved =
    share < 1 ? first + 0.6 * (3 * share ** 2 - 2 * share ** 3) + 1.02 * (share ** 3 - share ** 2) : steps;
  const dip = share * 2.4 * (1 - Math.cos(2 * Math.PI * steps)),
    feet = [0, 1].map((side) => foot(steps, side, first));
  for (const each of feet) each.tilt *= share;
  const x = moved * STEP,
    hip = -160 + dip - 13 * (1 - share),
    [left, right] = feet.map(({ at }) => at * STEP).sort((a, b) => a - b);
  pen.save();
  pen.translate(startX, GROUND);
  pen.scale(SIZE, SIZE);
  pen.fillStyle = "#2b65a5b0";
  pen.beginPath();
  for (const [toX, toY] of [
    [right + 33, 0],
    [left - 10, -5],
    [left - 190, 7],
    [left - 145, 19],
  ])
    pen.lineTo(toX, toY);
  pen.fill();
  leg(x - 2, hip, feet[0], true);
  leg(x + 1, hip, feet[1], false);
  const [partX, partY, wide, tall] = parts[body].at;
  lay(body, x + partX - MIDDLE[body], partY - FLOOR + dip, wide, tall);
  pen.restore();
}

function draw(time) {
  const scale = canvas.width / 1920;
  pen.setTransform(scale, 0, 0, scale, 0, 0);
  pen.clearRect(0, 0, 1920, 900);
  for (const place of [2, 3, 4, 5, 7, 8, 9]) hang(`day-${place}`, wind(time, place - 1));
  missingPage(time);
  peg("day-peg-a", time, BITES[0]);
  peg("day-peg-b", time, BITES[1]);
  const away = (time - LEAVES) * PACE;
  if (away < 18) person(770, Math.max(DOWN - 1, away + DOWN - 1), "clerk-look", 0);
  // Every now and then the next bundle of answer books is carried through.
  const next = ((time - 24) % 40) * PACE;
  if (time > 24 && next < 30) person(-160, next, "clerk-carry");
}

let clock = 0,
  last = 0,
  running = false;
function tick(now) {
  if (!running) return;
  clock += Math.min(0.05, (now - last) / 1000);
  last = now;
  draw(clock);
  requestAnimationFrame(tick);
}

function fit() {
  canvas.width = Math.min(2560, Math.round(canvas.clientWidth * Math.min(2, devicePixelRatio)));
  canvas.height = Math.round((canvas.width * 900) / 1920);
  if (sheet.complete && !running) draw(quiet.matches ? end() : clock);
}

function watch() {
  new ResizeObserver(fit).observe(canvas);
  if (quiet.matches) return;
  new IntersectionObserver(
    ([{ isIntersecting, intersectionRatio }]) => {
      const starts = isIntersecting && (clock > 0 || intersectionRatio > 0.55);
      if (starts && !running)
        requestAnimationFrame((now) => {
          last = now;
          running = true;
          tick(now);
        });
      if (!isIntersecting) running = false;
    },
    { threshold: [0, 0.56] },
  ).observe(yard);
  yard.addEventListener("pointermove", ({ movementX }) => {
    const [start] = gusts.at(-1);
    if (clock - start > 1.4 && Math.abs(movementX) > 3)
      gusts.splice(0, gusts.length, [clock, between(-16, movementX * 1.5, 16)]);
  });
}

// The pictures are loaded when the reader comes near.
new IntersectionObserver(
  (seen, watcher) => {
    if (!seen.some((each) => each.isIntersecting)) return;
    watcher.disconnect();
    sheet.addEventListener("load", watch);
    sheet.src = yard.dataset.sheet;
  },
  { rootMargin: "800px" },
).observe(yard);
