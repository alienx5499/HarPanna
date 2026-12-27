// node shoot.mjs           pictures of the page in shots/, and a check of the page in the browser
// node shoot.mjs books     pictures of books/*.html in shots/, wide and on a phone, scenes.py makes the windows from them
// node shoot.mjs still     the last scene as shots/courtyard.png, scenes.py makes the picture for browsers without scripts from it
// node shoot.mjs films     the replay of the check and the last scene as films in shots/, needs ffmpeg
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// A hidden copy of the Chrome on your desk keeps you from opening it, so this needs a separate one, such as chrome-headless-shell.
const chrome = process.env.CHROME;
if (!chrome) throw new Error("Set CHROME to the path of a chrome-headless-shell.");
const here = import.meta.dirname;
mkdirSync(join(here, "shots"), { recursive: true });
const run = spawn(chrome, [
  "--headless=new",
  "--remote-debugging-port=0",
  "--no-first-run",
  `--user-data-dir=${mkdtempSync(join(tmpdir(), "shoot-"))}`,
  "about:blank",
]);
process.on("exit", () => run.kill());
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => process.exit(1));
const socket = await new Promise((found) => {
  let said = "";
  run.stderr.on("data", (text) => {
    said += text;
    const address = said.match(/ws:\/\/\S+/);
    if (address) found(new WebSocket(address[0]));
  });
});
await new Promise((open) => socket.addEventListener("open", open));
const waiting = new Map(),
  seen = [];
let last = 0;
socket.addEventListener("message", ({ data }) => {
  const message = JSON.parse(data);
  if (waiting.has(message.id)) {
    waiting.get(message.id)(message);
    waiting.delete(message.id);
  } else seen.push(message);
});
const send = (method, params = {}, sessionId) =>
  new Promise((done, fail) => {
    waiting.set(++last, ({ result, error }) =>
      error ? fail(new Error(`${method}: ${error.message}`)) : done(result),
    );
    socket.send(JSON.stringify({ id: last, method, params, sessionId }));
  });
const { targetId } = await send("Target.createTarget", { url: "about:blank" });
const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
const tab = (method, params) => send(method, params, sessionId);
const ask = async (expression) =>
  (await tab("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.value;
for (const domain of ["Page", "Runtime", "Network", "Log"]) await tab(`${domain}.enable`);

async function open(file, width, height, motion, sharp = width < 600 ? 2 : 1) {
  await tab("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: sharp,
    mobile: width < 600,
  });
  await tab("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: motion }] });
  await tab("Page.navigate", { url: `file://${join(here, file)}` });
  await ask(
    "new Promise(r => { const go = () => setTimeout(r, 300); document.readyState === 'complete' ? go() : addEventListener('load', go) })",
  );
}

/** Scrolls to a part of the page, lets it run by itself, and keeps a picture every 100 milliseconds. */
async function film(name, part, seconds) {
  const frames = mkdtempSync(join(tmpdir(), "film-"));
  await open("index.html", 1440, 900, "no-preference");
  await ask(
    `document.documentElement.style.scrollBehavior = 'auto'; document.querySelector('${part}').scrollIntoView()`,
  );
  for (let frame = 0, start = Date.now(); Date.now() - start < seconds * 1000; frame += 1) {
    const { data } = await tab("Page.captureScreenshot", { format: "jpeg", quality: 90 });
    writeFileSync(join(frames, `${String(frame).padStart(3, "0")}.jpg`), Buffer.from(data, "base64"));
    await new Promise((next) => setTimeout(next, Math.max(0, start + (frame + 1) * 100 - Date.now())));
  }
  const made = spawnSync("ffmpeg", [
    "-y",
    "-v",
    "error",
    "-framerate",
    "10",
    "-i",
    join(frames, "%03d.jpg"),
    "-c:v",
    "libx264",
    "-crf",
    "20",
    "-pix_fmt",
    "yuv420p",
    "-threads",
    "2",
    join(here, `shots/${name}.mp4`),
  ]);
  console.log(`shots/${name}.mp4`, made.status === 0 ? "fine" : String(made.error ?? made.stderr));
}

/** view is "whole", "top" or "bottom". The last scene is drawn when a reader comes near, so every picture starts down there. */
async function shoot(file, width, height, out, view) {
  await open(file, width, height, "reduce", view === "whole" || width < 600 ? undefined : 1.5);
  await ask(
    "Promise.all([document.fonts.ready, ...[...document.images].map(i => { i.loading = 'eager'; return i.decode().catch(() => {}) })]).then(() => 1)",
  );
  const go = (top) =>
    ask(`scrollTo({ top: ${top}, behavior: "instant" }), new Promise((r) => setTimeout(r, 900))`);
  await go(1e6);
  if (view !== "bottom") await go(0);
  const problems = await ask(`(() => {
    const wide = document.documentElement.scrollWidth - innerWidth;
    const cut = [...document.querySelectorAll("a, button, summary, h1, h2, h3, p, b, td")].filter(e => !e.closest(".unseen, pre, .swipe") && e.checkVisibility() && (e.getBoundingClientRect().right > innerWidth + 1 || e.getBoundingClientRect().left < -1)).map(e => e.textContent.trim().slice(0, 20));
    const broken = [...document.images].filter(i => !i.naturalWidth).map(i => i.src);
    return [...(wide > 0 ? ["wider than the window by " + wide] : []), ...cut.map(c => "cut at the side: " + c), ...broken.map(b => "broken picture " + b)];
  })()`);
  const tall = view === "whole" ? await ask("document.documentElement.scrollHeight") : height,
    y = view === "bottom" ? await ask("scrollY") : 0;
  // Chrome repeats the top of a picture that is taller than 16384 pixels.
  const scale = Math.min(1, 16000 / (tall * (width < 600 ? 2 : 1)));
  const { data } = await tab("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: view === "whole",
    clip: { x: 0, y, width, height: tall, scale },
  });
  writeFileSync(join(here, out), Buffer.from(data, "base64"));
  console.log(out, `${width} x ${tall}`, problems.length ? problems : "fine");
}

if (process.argv[2] === "books") {
  for (const book of readdirSync(join(here, "books")).filter((name) => name.endsWith(".html"))) {
    const name = `screen-${book.replace(".html", "")}.png`;
    await shoot(`books/${book}`, 1280, 800, `shots/${name}`, "top");
    await shoot(`books/${book}`, 360, 480, `shots/phone-${name}`, "top");
  }
} else if (process.argv[2] === "films") {
  await film("check", "#check", 11);
  await film("closing", ".foot", 16);
} else if (process.argv[2] === "still") {
  await open("index.html", 1920, 1080, "reduce");
  const place = await ask(`(async () => {
    document.head.insertAdjacentHTML("beforeend", "<style>html { scroll-behavior: auto } .closing h2 { display: none } .yard > img { mask: none !important }</style>");
    const yard = document.querySelector(".yard");
    yard.scrollIntoView();
    await new Promise((ready) => setTimeout(ready, 1500));
    const { x, y, width, height } = yard.getBoundingClientRect();
    return { x, y: y + scrollY, width, height, scale: 1 };
  })()`);
  const { data } = await tab("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: true,
    clip: place,
  });
  writeFileSync(join(here, "shots/courtyard.png"), Buffer.from(data, "base64"));
} else {
  for (const width of [360, 390, 768, 1440, 1920])
    await shoot("index.html", width, 900, `shots/${width}.png`, "whole");
  await shoot("index.html", 1440, 900, "shots/hero-1440.png", "top");
  await shoot("index.html", 1440, 900, "shots/footer-1440.png", "bottom");
}
const outside = seen
  .filter(
    (m) => m.method === "Network.requestWillBeSent" && !/^(file|data|about):/.test(m.params.request.url),
  )
  .map((m) => m.params.request.url);
const errors = seen
  .filter(
    (m) =>
      m.method === "Runtime.exceptionThrown" ||
      (m.method === "Log.entryAdded" && m.params.entry.level === "error"),
  )
  .map((m) => m.params.exceptionDetails?.text ?? m.params.entry.text);
console.log(
  "requests to the outside:",
  outside.length ? outside : "none",
  "| errors:",
  errors.length ? errors : "none",
);
socket.close();
process.exit();
