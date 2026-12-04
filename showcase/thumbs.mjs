// Refresh the preview images in showcase/assets/thumbs/ (samples index cards and the home-page walkthrough band).
// Run after the sample pages change:   (cd showcase && python3 -m http.server 8765) &   node showcase/thumbs.mjs
// Needs Playwright with Chromium. Each image is a screenshot of a committed sample page or slide, so nothing in it is drawn by hand.
import { createRequire } from "module";
import { fileURLToPath } from "url";
import path from "path";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const HERE = path.dirname(fileURLToPath(import.meta.url));
const BASE = process.env.SHOWCASE_URL || "http://localhost:8765/";
const OUT = path.join(HERE, "assets/thumbs/");
const W = 1280, H = 800;   // 16:10, shown at 640x400

const pages = [
  ["digest", "samples/digest.html", "#actions"],
  ["board", "samples/board-page.html", null],
  ["drafts", "samples/drafts.html", ".mail"],
  ["brief", "samples/brief/2026/11/week-of-16-november.html", null],
  ["decks", "samples/deck_files/decks/001TR00020000DUMMY-review-1.png", "img"],
  ["meeting-deck", "samples/meeting_deck_files/decks/001TR00020000DUMMY-meeting-success-plan-1.png", "img"],
  ["leave-behind", "samples/leave_behind_files/decks/SW-011-leave-behind-1.png", "img"],
];

const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 0.5, colorScheme: "light" });
for (const [name, url, sel] of pages) {
  await p.goto(BASE + url); await p.waitForTimeout(600);
  if (sel === "img") {
    await p.evaluate(([w, h]) => { document.body.style.cssText = "margin:0;background:#fff"; const i = document.querySelector("img");
      i.style.cssText = `width:${w}px;height:${h}px;object-fit:cover;object-position:top;margin:0;position:static`; }, [W, H]);
    await p.waitForTimeout(300);
  } else if (sel) {
    await p.addStyleTag({ content: ".site-head{display:none!important}" });
    await p.evaluate((s) => { const e = document.querySelector(s); if (e) window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 16); }, sel);
    await p.waitForTimeout(300);
  }
  await p.screenshot({ path: OUT + name + ".jpg", type: "jpeg", quality: 80 });
}
const t = await b.newPage({ viewport: { width: 1280, height: 900 }, colorScheme: "light" });
await t.goto(BASE + "tour.html#step-2"); await t.waitForTimeout(800);
await t.click("#pick2"); await t.waitForTimeout(400);
const app = await t.$(".app"); const box = await app.boundingBox();
await t.screenshot({ path: OUT + "tour.jpg", type: "jpeg", quality: 82, clip: { x: box.x, y: box.y, width: box.width, height: box.width * 10 / 16 } });
await b.close();
console.log("thumbnails written to", OUT);
