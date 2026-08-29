import { chromium } from "file:///C:/Users/Website/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs";

const baseUrl = "http://127.0.0.1:8000";
const browser = await chromium.launch({ headless: true, executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
const page = await context.newPage();
const errors = [];
const failures = [];
page.on("console", (message) => { if (["error", "warning"].includes(message.type())) errors.push(`${message.type()}: ${message.text()}`); });
page.on("pageerror", (error) => errors.push(`page: ${error}`));
page.on("response", (response) => { if (response.status() >= 400) failures.push(`${response.status()} ${response.url()}`); });
page.on("requestfailed", (request) => failures.push(`failed ${request.url()} ${request.failure()?.errorText || "unknown"}`));
await page.addInitScript(() => {
  if (!sessionStorage.getItem("verify-quarter-ui-reset")) {
    localStorage.clear();
    sessionStorage.setItem("verify-quarter-ui-reset", "1");
  }
});

await page.goto(baseUrl, { waitUntil: "domcontentloaded", timeout: 15000 });
await page.waitForSelector("#network-chart canvas", { timeout: 15000 });
await page.click("#new-game");
await page.waitForSelector("#new-game-modal:not(.hidden)", { timeout: 15000 });
await page.fill("#player-company-name", "季度界面企业");
await page.locator(".picker-card").filter({ hasText: "成熟制程龙头型" }).click();
await page.click("#confirm-new-game");
await page.waitForSelector(".map-accessible-hit", { timeout: 15000 });
await page.click("#open-plan-drawer");
await page.waitForSelector("#ops-panel:not(.collapsed)", { timeout: 15000 });

for (let expectedDay = 2; expectedDay <= 90; expectedDay += 1) {
  await page.fill("#production-quantity", "0");
  await page.click("#validate-plan");
  await page.waitForSelector("#validation-box:not(.hidden)", { timeout: 15000 });
  const valid = await page.evaluate(() => !document.querySelector("#validation-box")?.classList.contains("has-error"));
  if (!valid) throw new Error(`UI plan validation failed for day ${expectedDay}`);
  await page.click("#submit-plan");
  await page.waitForFunction(() => document.querySelector("#plan-status-badge")?.textContent.includes("计划已提交"), null, { timeout: 15000 });
  await page.click("#step-game");
  await page.waitForFunction((day) => document.querySelector("#day-badge")?.textContent.includes(`第 ${day} 天`), expectedDay, { timeout: 15000 });
}

await page.waitForSelector("#quarter-result:not(.hidden)", { timeout: 15000 });
const ui = await page.evaluate(() => ({
  day: document.querySelector("#day-badge")?.textContent,
  status: document.querySelector("#plan-status-badge")?.textContent,
  quarterTitle: document.querySelector("#quarter-result h2")?.textContent,
  openPlanDisabled: document.querySelector("#open-plan-drawer")?.disabled,
  validateDisabled: document.querySelector("#validate-plan")?.disabled,
  submitDisabled: document.querySelector("#submit-plan")?.disabled,
  stepDisabled: document.querySelector("#step-game")?.disabled,
  overflow: document.documentElement.scrollWidth > innerWidth,
}));
if (!ui.day?.includes("第 90 天") || ui.status !== "季度已完成" || !ui.quarterTitle?.includes("季度完成") || !ui.openPlanDisabled || !ui.validateDisabled || !ui.submitDisabled || !ui.stepDisabled || ui.overflow) {
  throw new Error(`immediate quarter terminal UI invalid: ${JSON.stringify(ui)}`);
}
await page.screenshot({ path: "work/verify-quarter-ui-desktop.png", fullPage: true });
if (errors.length || failures.length) throw new Error(JSON.stringify({ errors, failures }));
console.log(JSON.stringify({ ui, errors, failures }, null, 2));
await context.close();
await browser.close();
