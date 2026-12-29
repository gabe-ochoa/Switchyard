// WebKit's Safari 27.1 iPhone Duo viewport matrix, with expanded and collapsed bars.
// https://webkit.org/blog/18486/webkit-features-for-safari-27-1/
const { webkit } = require("playwright");
const assert = require("node:assert/strict");
const sizes = [
  [382, 580, 618],
  [594, 368, 406],
  [669, 867, 902],
  [951, 585, 620],
  [385, 571, 609],
];
(async () => {
  const b = await webkit.launch();
  try {
    const p = await b.newPage({
      viewport: { width: 382, height: 580 },
      isMobile: true,
      hasTouch: true,
    });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.setDefaultTimeout(4000);
    const resize = async (width, height) => {
      await p.setViewportSize({ width, height });
      await p.waitForFunction(
        ([w, h]) => innerWidth === w && innerHeight === h,
        [width, height],
      );
      await p.evaluate(
        () =>
          new Promise((r) =>
            requestAnimationFrame(() => requestAnimationFrame(() => r())),
          ),
      );
    };
    const checkWidth = async () => {
      const clipped = await p.evaluate(() =>
        [
          document.documentElement,
          ...document.querySelectorAll(
            "dialog[open],.row,#filters,.foot,.providers,.actions,.board,.grid,header,nav,meter",
          ),
        ]
          .filter((el) => el.scrollWidth > el.clientWidth + 1)
          .map((el) => el.id || el.className || el.tagName),
      );
      assert.deepEqual(clipped, [], JSON.stringify(p.viewportSize()));
    };
    const snap = async (name) =>
      p.screenshot({ path: ".local/duo" + name + ".png" });
    await p.goto("http://127.0.0.1:8766");
    await p.waitForSelector(".row");
    for (const [width, height, large] of sizes) {
      await resize(width, height);
      await checkWidth();
      await snap(width);
      const rows = await p.evaluate(
        () =>
          [...document.querySelectorAll(".row")].filter(
            (r) =>
              r.getBoundingClientRect().bottom <=
              (getComputedStyle(document.querySelector("nav")).position ===
              "fixed"
                ? document.querySelector("nav").getBoundingClientRect().top
                : innerHeight),
          ).length,
      );
      assert.ok(rows >= 2);
      await p.locator(".row").first().tap();
      await p.waitForSelector("#lane");
      await checkWidth();
      await snap(width + "detail");
      assert.equal(
        await p.evaluate(() =>
          document.querySelector("#detail").matches(":modal"),
        ),
        width < 640,
      );
      assert.equal(
        await p.innerText("#ask"),
        width >= 640 ? "Ask list" : "Ask AI",
      );
      if (width >= 640) {
        const second = p.locator(".row").nth(1);
        const title = await second.locator(".title").textContent();
        await second.tap();
        await p.waitForFunction(
          (t) => document.querySelector("#detail h2").textContent === t,
          title,
        );
        assert.equal(await second.getAttribute("aria-current"), "true");
        assert.ok(
          (await second.boundingBox()).x + (await second.boundingBox()).width <=
            (await p.locator("#detail").boundingBox()).x,
        );
      }
      await resize(width, large);
      await p.tap("#latest");
      await p.waitForFunction(() => {
        const el = document.querySelector("#detail");
        return el.scrollHeight - el.clientHeight - el.scrollTop < 2;
      });
      await p.tap("#question");
      await p.tap('[data-family="Gemini"]');
      await checkWidth();
      await snap(width + "ask");
      await p.tap("#modal .close");
      await p.tap("#detail .close");
      await p.waitForSelector("#detail h2", { state: "detached" });
      await p.locator(".row").first().tap();
      await p.waitForSelector("#lane");
      await p.tap("#detail .close");
      await p.waitForSelector("#detail h2", { state: "detached" });
      for (const view of ["work", "pulls", "usage", "sessions"]) {
        await p.tap('[href="#' + view + '"]');
        await p.waitForSelector("nav a.on[href='#" + view + "']");
        await checkWidth();
      }
      console.log(width, height, large, rows, "rows");
    }
    await resize(382, 580);
    await p.tap("#filterButton");
    await p.selectOption("#source", "Claude");
    await p.tap("#filterButton");
    await p.locator(".row").first().tap();
    const title = await p.innerText("#detail h2");
    await resize(951, 585);
    await p.waitForSelector("#detail[open]:not(:modal)");
    await p.tap("#question");
    await p.tap('[data-family="Codex"]');
    await p.fill("textarea", "Draft survives resizing");
    for (const [width, height] of [
      [669, 867],
      [385, 571],
      [382, 580],
      [594, 368],
      [382, 305],
      [382, 580],
    ]) {
      await resize(width, height);
      await checkWidth();
      assert.equal(await p.inputValue("textarea"), "Draft survives resizing");
      assert.match(await p.inputValue("#model"), /^Codex\//);
      assert.equal(await p.inputValue("#source"), "Claude");
    }
    await p.tap("#modal .close");
    await p.waitForSelector("#detail:modal");
    assert.equal(await p.innerText("#detail h2"), title);
    await resize(669, 867);
    await p.waitForSelector("#detail[open]:not(:modal)");
    await p.tap('[href="#work"]');
    await p.waitForSelector("#detail", { state: "hidden" });
    await p.tap('[href="#sessions"]');
    await p.waitForSelector(".row");
    const first = p.locator(".row").first(),
      second = p.locator(".row").nth(1);
    const delayed = "**/api/session/" + (await first.getAttribute("data-open"));
    let release;
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    await p.route(
      delayed,
      async (r) => {
        await gate;
        await r.continue();
      },
      { times: 1 },
    );
    const pending = p.waitForRequest(delayed);
    await first.tap();
    await pending;
    await second.tap();
    await p.waitForSelector("#lane");
    const finished = p.waitForResponse(delayed);
    release();
    await (await finished).finished();
    await p.tap("#sync");
    await p.waitForSelector("#toast:not(:empty)");
    assert.equal(
      await p.innerText("#detail h2"),
      await second.locator(".title").textContent(),
    );
    await p.keyboard.press("Escape");
    await p.waitForSelector("#detail h2", { state: "detached" });
    await first.tap();
    await p.tap("#question");
    await p.fill("textarea", "Preserve on hash navigation");
    await p.evaluate(() => (location.hash = "usage"));
    await p.waitForSelector("meter");
    assert.equal(await p.inputValue("textarea"), "Preserve on hash navigation");
    await p.tap("#modal .close");
    await p.waitForSelector("#detail", { state: "hidden" });
    assert.deepEqual(errors, []);
    console.log("fold continuity ok");
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
