#!/usr/bin/env node
// skimmable render check: does the emphasis actually show up in a browser?
//
//   node render_check.cjs PAGE.html [--out DIR] [--base URL]
//   --base injects <base href=URL> so pages whose CSS uses site-relative paths (e.g. Wikipedia) render styled.
//
// Needs Playwright (npm i -g playwright && npx playwright install chromium).
// For light, dark, and (if the page has a theme switch) OS-light + page-dark, it reports
// how many key sentences render a gradient wash and whether numbers differ from body text,
// and screenshots the densest stretch of key sentences. Exit 1 when key sentences exist
// but none of them shows a wash.
const path = require("path");
const fs = require("fs");
const { execSync } = require("child_process");

function loadPlaywright() {
  const tries = [() => require("playwright"), () => require(path.join(execSync("npm root -g").toString().trim(), "playwright"))];
  for (const t of tries) { try { return t(); } catch (e) {} }
  console.error("Playwright not found: npm i -g playwright && npx playwright install chromium");
  process.exit(2);
}

(async () => {
  const args = process.argv.slice(2);
  const page = args[0];
  if (!page) { console.error("usage: node render_check.cjs PAGE.html [--out DIR]"); process.exit(2); }
  const baseIdx = args.indexOf("--base");
  const base = baseIdx >= 0 ? args[baseIdx + 1] : null;
  const outIdx = args.indexOf("--out");
  const out = outIdx >= 0 ? args[outIdx + 1] : path.dirname(path.resolve(page));
  fs.mkdirSync(out, { recursive: true });
  const pw = loadPlaywright();
  const browser = await pw.chromium.launch({ args: ["--disable-features=MacAppCodeSignClone"] });
  let url = "file://" + path.resolve(page);
  if (base) {
    const tmp = path.join(out, ".render_check_base.html");
    fs.writeFileSync(tmp, fs.readFileSync(page, "utf8").replace(/<head([^>]*)>/i, `<head$1><base href="${base}">`));
    url = "file://" + tmp;
  }
  const modes = [["light", null], ["dark", null], ["light", "dark"]];
  let failed = false;
  for (const [os, forced] of modes) {
    const p = await browser.newPage({ viewport: { width: 1280, height: 900 }, colorScheme: os });
    await p.goto(url);
    await p.waitForTimeout(300);
    if (forced) {
      const hasSwitch = await p.evaluate(() => {
        const rx = /data-theme|dataset\.theme|data-color-mode|data-bs-theme|skin-theme-clientpref|classList\.(?:add|toggle)\(\s*['"](?:dark|theme-dark)/;
        const attrs = [document.documentElement, document.body].map((e) => [...e.attributes].map((a) => a.name + "=" + a.value).join(" ")).join(" ");
        return rx.test(attrs) || [...document.scripts].some((s) => rx.test(s.textContent));
      });
      if (!hasSwitch) { await p.close(); continue; }
      await p.evaluate((t) => {
        const r = document.documentElement;
        r.setAttribute("data-theme", t); r.setAttribute("data-color-mode", t); r.setAttribute("data-bs-theme", t);
        r.classList.add("dark", "skin-theme-clientpref-night"); r.classList.remove("skin-theme-clientpref-day");
      }, forced);
      await p.waitForTimeout(200);
    }
    const r = await p.evaluate(() => {
      const kps = [...document.querySelectorAll('[data-re="kp"]')];
      const nums = [...document.querySelectorAll('[data-re="n"]')];
      const washed = kps.filter((k) => getComputedStyle(k).backgroundImage.includes("gradient")).length;
      let numDistinct = 0;
      for (const n of nums) {
        const host = n.closest("p, li, td, div, font, body");
        if (host && getComputedStyle(n).color !== getComputedStyle(host).color) numDistinct++;
      }
      let best = null, bestCount = -1;
      for (const k of kps) {
        const y = k.getBoundingClientRect().top + scrollY;
        const c = kps.filter((o) => Math.abs(o.getBoundingClientRect().top + scrollY - y - 300) < 400).length;
        if (c > bestCount) { bestCount = c; best = y; }
      }
      return { kp: kps.length, washed, nums: nums.length, numDistinct, y: best };
    });
    const tag = forced ? `os-${os}-page-${forced}` : os;
    const shot = path.join(out, `render-${tag}.png`);
    if (r.y !== null) {
      await p.screenshot({ path: shot, fullPage: true, clip: { x: 0, y: Math.max(0, r.y - 40), width: 1280, height: 760 } });
    }
    console.log(`${tag}: key sentences ${r.washed}/${r.kp} washed; numbers ${r.numDistinct}/${r.nums} coloured apart from text` + (r.y !== null ? `; ${shot}` : ""));
    if (r.kp > 0 && r.washed === 0) failed = true;
    await p.close();
  }
  await browser.close();
  if (base) fs.rmSync(path.join(out, ".render_check_base.html"), { force: true });
  if (failed) { console.log("FAIL key sentences render without the wash — check CSS specificity or that the CSS block was injected"); process.exit(1); }
})();
