import { chromium } from "file:///C:/Users/Website/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs";

const baseUrl = "http://127.0.0.1:8000";
const browser = await chromium.launch({ headless: true, executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const errors = [];
const failedResponses = [];

async function createAndSettle(page, name) {
  await page.addInitScript(() => localStorage.clear());
  await page.goto(baseUrl, { waitUntil: "domcontentloaded", timeout: 15000 });
  await page.waitForSelector("#network-chart canvas", { timeout: 15000 });
  const firstVisit = await page.locator(".map-accessible-hit").count();
  if (firstVisit !== 0) throw new Error(`first visit unexpectedly opened a game: ${firstVisit}`);
  await page.click("#new-game");
  await page.waitForSelector("#new-game-modal:not(.hidden)", { timeout: 15000 });
  await page.fill("#player-company-name", name);
  await page.locator(".picker-card").filter({ hasText: "成熟制程龙头型" }).click();
  await page.waitForSelector("#template-preview:not(.panel-empty)", { timeout: 15000 });
  await page.click("#confirm-new-game");
  await page.waitForSelector(".map-nameplate", { timeout: 15000 });
  await page.click("#open-plan-drawer");
  await page.waitForSelector("#ops-panel:not(.collapsed)", { timeout: 15000 });
  await page.waitForTimeout(300);
  await page.click("#validate-plan");
  await page.waitForSelector("#validation-box:not(.hidden)", { timeout: 15000 });
  await page.click("#submit-plan");
  await page.waitForFunction(() => document.querySelector("#plan-status-badge")?.textContent.includes("计划已提交"), null, { timeout: 15000 });
  await page.click("#step-game");
  await page.waitForSelector("#day-result:not(.hidden)", { timeout: 15000 });
  await page.waitForSelector(".settlement-summary", { timeout: 15000 });
  await page.waitForTimeout(200);
  return page.evaluate(async () => {
    const gameId = localStorage.getItem("chip-game:last-game-id");
    const state = await (await fetch(`/api/game/${gameId}/state`)).json();
    const settlement = state.settlement;
    return {
      gameId,
      day: state.current_day,
      quarter: state.scenario,
      name: state.player_company_name,
      settlement: {
        day: settlement?.day,
        cashFlowRows: settlement?.cash_flow?.length || 0,
        cashError: settlement?.reconciliation?.cash_balance_error,
        productionStarted: settlement?.production_started || {},
        uiText: document.querySelector(".settlement-summary")?.textContent.replace(/\s+/g, " ").trim(),
      },
      uiWarnings: document.querySelectorAll("#day-result .result-warning").length,
      drawCount: Number(document.querySelector("#network-chart canvas")?.dataset.drawCount || 0),
      mapNames: [...document.querySelectorAll(".map-nameplate")].map((item) => item.textContent),
    };
  });
}

const desktop = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 2 });
const desktopPage = await desktop.newPage();
desktopPage.on("console", (message) => { if (["error", "warning"].includes(message.type())) errors.push(`desktop ${message.type()}: ${message.text()}`); });
desktopPage.on("pageerror", (error) => errors.push(`desktop page: ${error}`));
desktopPage.on("response", (response) => { if (response.status() >= 400) failedResponses.push(`desktop ${response.status()} ${response.url()}`); });
const desktopResult = await createAndSettle(desktopPage, "结算测试企业");
if (desktopResult.day !== 2) throw new Error(`settlement did not advance: ${JSON.stringify(desktopResult)}`);
if (desktopResult.name !== "结算测试企业" || !desktopResult.mapNames.includes("结算测试企业")) throw new Error(`player name missing: ${JSON.stringify(desktopResult)}`);
if (desktopResult.settlement.day !== 2 || desktopResult.settlement.cashFlowRows < 1) throw new Error(`settlement summary incomplete: ${JSON.stringify(desktopResult)}`);
if (desktopResult.settlement.cashError !== "0.00") throw new Error(`cash reconciliation failed: ${JSON.stringify(desktopResult)}`);
if (!desktopResult.settlement.uiText.includes("现金流桥") || !desktopResult.settlement.uiText.includes("库存流转") || !desktopResult.settlement.uiText.includes("AI 竞争反应")) throw new Error(`settlement UI incomplete: ${desktopResult.settlement.uiText}`);
if (desktopResult.uiWarnings > 5) throw new Error(`settlement warning list too long: ${desktopResult.uiWarnings}`);
await desktopPage.screenshot({ path: "work/verify-settlement-desktop.png", fullPage: true });

const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
const mobilePage = await mobile.newPage();
mobilePage.on("console", (message) => { if (["error", "warning"].includes(message.type())) errors.push(`mobile ${message.type()}: ${message.text()}`); });
mobilePage.on("pageerror", (error) => errors.push(`mobile page: ${error}`));
mobilePage.on("response", (response) => { if (response.status() >= 400) failedResponses.push(`mobile ${response.status()} ${response.url()}`); });
const mobileResult = await createAndSettle(mobilePage, "移动结算企业");
const mobileLayout = await mobilePage.evaluate(() => {
  const hud = document.querySelector(".world-hud").getBoundingClientRect();
  const map = document.querySelector("#network-chart").getBoundingClientRect();
  return { hudBottom: hud.bottom, mapTop: map.top, overflow: document.documentElement.scrollWidth > innerWidth, settlementBottom: document.querySelector(".settlement-summary")?.getBoundingClientRect().bottom };
});
if (mobileResult.day !== 2 || mobileResult.settlement.cashError !== "0.00") throw new Error(`mobile settlement failed: ${JSON.stringify(mobileResult)}`);
if (mobileLayout.hudBottom > mobileLayout.mapTop || mobileLayout.overflow) throw new Error(`mobile layout invalid: ${JSON.stringify(mobileLayout)}`);
await mobilePage.screenshot({ path: "work/verify-settlement-mobile.png", fullPage: true });

console.log(JSON.stringify({ desktop: desktopResult, mobile: { ...mobileResult, layout: mobileLayout }, errors, failedResponses }, null, 2));
await mobile.close();
await desktop.close();
await browser.close();
