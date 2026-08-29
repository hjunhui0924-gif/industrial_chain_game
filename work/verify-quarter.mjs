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
await page.addInitScript(() => {
  if (!sessionStorage.getItem("verify-quarter-reset")) {
    localStorage.clear();
    sessionStorage.setItem("verify-quarter-reset", "1");
  }
});
await page.goto(baseUrl, { waitUntil: "domcontentloaded", timeout: 15000 });
await page.waitForSelector("#network-chart canvas", { timeout: 15000 });

const created = await page.evaluate(async () => {
  const response = await fetch("/api/game/new", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ player_company_name: "季度前端企业", company_template_id: "MID_A", scenario_id: "quarterly_v1" }),
  });
  return response.json();
});
// Finish the initial map asset load before reloading into the newly-created
// game. This keeps the test from treating an intentionally aborted texture
// request from the empty-state page as a product error.
await page.waitForFunction(() => document.querySelector("#network-chart canvas")?.dataset.modelCount === "9", null, { timeout: 15000 });
await page.evaluate((gameId) => localStorage.setItem("chip-game:last-game-id", gameId), created.game_id);
await page.reload({ waitUntil: "domcontentloaded" });
await page.waitForSelector(".map-nameplate", { timeout: 15000 });

const emptyPlan = {
  production_plan: [], purchase_orders: [], sales_plan: [], contract_actions: [],
  rd_budget: "0", capex_budget: "0", marketing_spend: "0", loan_request: "0",
  loan_repay: "0", cash_reserve_target: "0", reasoning: "季度结局回归。", confidence: "0.75",
};
const finalState = await page.evaluate(async ({ gameId, plan }) => {
  for (let day = 2; day <= 90; day += 1) {
    const submit = await fetch(`/api/game/${gameId}/plan`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(plan) });
    if (!submit.ok) throw new Error(`plan ${day} ${submit.status}`);
    const submitPayload = await submit.json();
    if (!submitPayload.valid) throw new Error(`invalid plan ${day}`);
    const step = await fetch(`/api/game/${gameId}/step`, { method: "POST" });
    if (!step.ok) throw new Error(`step ${day} ${step.status}`);
  }
  return (await fetch(`/api/game/${gameId}/state`)).json();
}, { gameId: created.game_id, plan: emptyPlan });

const restored = await (async (gameId) => {
  const saved = await fetch(`${baseUrl}/api/game/${gameId}/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ save_name: "季度完成恢复回归" }),
  });
  if (!saved.ok) throw new Error(`save completed quarter ${saved.status}`);
  const savePayload = await saved.json();
  const loaded = await fetch(`${baseUrl}/api/saves/${savePayload.slot.slot_id}/load`, { method: "POST" });
  if (!loaded.ok) throw new Error(`load completed quarter ${loaded.status}`);
  const loadedPayload = await loaded.json();
  const current = await (await fetch(`${baseUrl}/api/game/${gameId}/state`)).json();
  const history = await (await fetch(`${baseUrl}/api/game/${gameId}/history`)).json();
  const afterEnd = await fetch(`${baseUrl}/api/game/${gameId}/step`, { method: "POST" });
  return {
    loadedDay: loadedPayload.current_day,
    loadedScenario: loadedPayload.scenario,
    loadedQuarterResult: loadedPayload.quarter_result,
    loadedName: loadedPayload.player_company_name,
    loadedPlanStatus: loadedPayload.player_plan_status,
    currentDay: current.current_day,
    historyDays: history.days,
    afterEndStatus: afterEnd.status,
  };
})(created.game_id);

await page.reload({ waitUntil: "domcontentloaded" });
await page.waitForSelector("#quarter-result:not(.hidden)", { timeout: 15000 });
await page.waitForTimeout(400);
const ui = await page.evaluate(() => ({
  day: document.querySelector("#day-badge")?.textContent,
  quarter: document.querySelector("#quarter-badge")?.textContent,
  status: document.querySelector("#plan-status-badge")?.textContent,
  title: document.querySelector("#quarter-result h2")?.textContent,
  score: document.querySelector(".quarter-score strong")?.textContent,
  objectives: document.querySelectorAll(".quarter-objective").length,
  openPlanDisabled: document.querySelector("#open-plan-drawer")?.disabled,
  quarterText: document.querySelector("#quarter-result")?.textContent.replace(/\s+/g, " ").trim(),
  overflow: document.documentElement.scrollWidth > innerWidth,
}));
if (finalState.current_day !== 90 || finalState.scenario.status !== "completed") throw new Error(`API final state invalid: ${JSON.stringify(finalState.scenario)}`);
if (finalState.quarter_result?.current_day !== 90) throw new Error("quarter result missing");
if (restored.loadedDay !== 90 || restored.currentDay !== 90 || restored.loadedScenario?.status !== "completed" || restored.loadedQuarterResult?.current_day !== 90 || restored.loadedPlanStatus !== "completed" || restored.afterEndStatus !== 409 || restored.historyDays.length !== 90) {
  throw new Error(`completed save restore invalid: ${JSON.stringify(restored)}`);
}
if (ui.objectives !== 4 || !ui.title?.includes("季度完成") || !ui.openPlanDisabled || ui.overflow) throw new Error(`quarter UI invalid: ${JSON.stringify(ui)}`);
await page.screenshot({ path: "work/verify-quarter-desktop.png", fullPage: true });
console.log(JSON.stringify({ api: { day: finalState.current_day, scenario: finalState.scenario, resultStatus: finalState.quarter_result.status, score: finalState.quarter_result.score }, restored, ui, errors, failures }, null, 2));
await context.close();
await browser.close();
