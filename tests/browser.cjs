const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict");
(async () => {
  for (const [name, engine, width, height] of [
    ["phone", webkit, 390, 844],
    ["desktop", chromium, 1390, 890],
    ["small", webkit, 320, 680],
  ]) {
    const browser = await engine.launch();
    try {
      const p = await browser.newPage({
        viewport: { width, height },
        isMobile: width < 700,
        hasTouch: width < 700,
      });
      const errors = [];
      p.on("pageerror", (e) => errors.push(e.message));
      p.setDefaultTimeout(4500);
      await p.goto("http://127.0.0.1:8766");
      await p.waitForSelector(".row");
      const snap = async (n) =>
        p.screenshot({ path: ".local/" + name + n + ".png" });
      await snap("");
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth),
        width,
      );
      await p.locator(".row").first().click();
      await p.waitForSelector("#lane");
      await snap("detail");
      assert.ok(await p.isVisible("#detail:modal"));
      assert.equal(await p.isVisible("#filterButton"), width < 700);
      const title = await p.innerText("#detail h2");
      await p.click("#detail .close");
      await p.waitForSelector("#detail h2", { state: "detached" });
      await p.locator(".row").first().click();
      assert.equal(await p.innerText("#detail h2"), title);
      await p.selectOption("#lane", "Doing");
      await p.waitForFunction(
        () =>
          document.querySelector("#lane")?.value === "Doing" &&
          !document.querySelector("#lane").disabled,
      );
      await p.click("#question");
      const family =
        name === "phone" ? "Gemini" : name === "desktop" ? "Codex" : "Claude";
      await p.click('[data-family="' + family + '"]');
      assert.match(
        await p.inputValue("#model"),
        new RegExp("^" + family + "/"),
      );
      assert.equal(await p.innerText("#send"), "Send to " + family);
      await snap("chooser");
      await p.evaluate(() => sessionStorage.setItem("last", "previous"));
      await p.route(
        "**/api/ask",
        (r) =>
          r.fulfill({ status: 409, json: { error: "Busy", rejected: true } }),
        { times: 1 },
      );
      await p.fill("textarea", "Try this");
      await p.click("#send");
      await p.waitForSelector("#send:enabled");
      assert.equal(await p.innerText(".errorText"), "Busy");
      assert.equal(await p.isEnabled("#model"), true);
      assert.equal(
        await p.evaluate(() => sessionStorage.getItem("last")),
        "previous",
      );
      await p.fill("textarea", "What is ready?");
      await p.click("#send");
      await p.waitForSelector("#answer .bubble");
      assert.match(await p.innerText("#answer"), /Demo answer/);
      assert.match(await p.innerText("#answer"), new RegExp(family));
      await p.click("#modal .close");
      await p.click("#detail .close");
      await p.click('[href="#work"]');
      await p.waitForSelector(".lane");
      await p.waitForFunction(
        () => !document.querySelector("#toast").textContent,
      );
      await snap("board");
      await p.click('[href="#pulls"]');
      await p.waitForSelector(".pr");
      await p.click('[href="#usage"]');
      await p.waitForSelector("meter");
      await snap("usage");
      await p.click('[href="#sessions"]');
      if (await p.isVisible("#filterButton")) await p.click("#filterButton");
      await p.selectOption("#source", "Gemini");
      assert.equal(await p.locator(".row").count(), 1);
      await p.fill("#search", "webhook");
      assert.equal(await p.locator(".row").count(), 1);
      assert.deepEqual(errors, []);
      console.log(name, "ok");
    } finally {
      await browser.close();
    }
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
