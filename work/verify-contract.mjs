import { chromium } from "file:///C:/Users/Website/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs";

const baseUrl = "http://127.0.0.1:8000";
const browser = await chromium.launch({ headless: true, executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const errors = [];
const failures = [];

async function resetPage(page) {
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("verify-contract-reset")) {
      localStorage.clear();
      sessionStorage.setItem("verify-contract-reset", "1");
    }
  });
  await page.goto(baseUrl, { waitUntil: "domcontentloaded", timeout: 15000 });
  await page.waitForSelector("#network-chart canvas", { timeout: 15000 });
}

async function exerciseContract(page, name) {
  await resetPage(page);
  await page.click("#new-game");
  await page.waitForSelector("#new-game-modal:not(.hidden)", { timeout: 15000 });
  await page.fill("#player-company-name", name);
  await page.locator(".picker-card").filter({ hasText: "成熟制程龙头型" }).click();
  await page.click("#confirm-new-game");
  await page.waitForSelector(".map-accessible-hit", { timeout: 15000 });
  await page.click("#open-plan-drawer");
  await page.waitForSelector("#ops-panel:not(.collapsed)", { timeout: 15000 });
  await page.click('.plan-tab[data-tab="supply"]');

  const offer = page.locator(".contract-opportunity").first();
  await offer.waitFor({ state: "visible", timeout: 15000 });
  const action = offer.locator("select.contract-action");
  const contractId = await action.getAttribute("data-contract-id");
  await action.selectOption("accept");
  await page.click("#validate-plan");
  await page.waitForSelector("#validation-box:not(.hidden)", { timeout: 15000 });
  if (!(await page.locator("#validation-box").textContent()).includes("校验通过")) {
    throw new Error("contract acceptance plan did not validate");
  }
  await page.click("#submit-plan");
  await page.waitForFunction(() => document.querySelector("#plan-status-badge")?.textContent.includes("计划已提交"), null, { timeout: 15000 });
  await page.click("#step-game");
  await page.waitForFunction(() => document.querySelector("#day-badge")?.textContent.includes("第 2 天"), null, { timeout: 15000 });
  await page.waitForSelector(".settlement-summary", { timeout: 15000 });

  const result = await page.evaluate(async (expectedContractId) => {
    const gameId = localStorage.getItem("chip-game:last-game-id");
    const state = await (await fetch(`/api/game/${gameId}/state`)).json();
    const player = state.companies.find((company) => company.player_controlled);
    const contract = player?.contracts.find((item) => item.contract_id === expectedContractId);
    const actionOptions = [...document.querySelectorAll(".contract-action option")].map((option) => option.value);
    return {
      gameId,
      day: state.current_day,
      contractId: expectedContractId,
      contractStatus: contract?.status,
      delivered: state.settlement?.contract_delivered || {},
      transactionTypes: (state.transactions || []).map((item) => item.transaction_type),
      actionOptions,
      mobileOverflow: document.documentElement.scrollWidth > innerWidth,
    };
  }, contractId);
  if (result.day !== 2 || !result.contractStatus || !["active", "partial", "completed"].includes(result.contractStatus)) {
    throw new Error(`contract did not become a real obligation: ${JSON.stringify(result)}`);
  }
  if (!Object.keys(result.delivered).length || !result.transactionTypes.includes("contract")) {
    throw new Error(`contract delivery was not recorded: ${JSON.stringify(result)}`);
  }
  if (!result.actionOptions.includes("accept") || !result.actionOptions.includes("reject")) {
    throw new Error(`contract controls missing: ${JSON.stringify(result)}`);
  }
  return result;
}

const desktopContext = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
const desktopPage = await desktopContext.newPage();
desktopPage.on("console", (message) => { if (["error", "warning"].includes(message.type())) errors.push(`desktop ${message.type()}: ${message.text()}`); });
desktopPage.on("pageerror", (error) => errors.push(`desktop page: ${error}`));
desktopPage.on("response", (response) => { if (response.status() >= 400) failures.push(`desktop ${response.status()} ${response.url()}`); });
const desktop = await exerciseContract(desktopPage, "合同桌面企业");
await desktopPage.screenshot({ path: "work/verify-contract-desktop.png", fullPage: true });

const mobileContext = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
const mobilePage = await mobileContext.newPage();
mobilePage.on("console", (message) => { if (["error", "warning"].includes(message.type())) errors.push(`mobile ${message.type()}: ${message.text()}`); });
mobilePage.on("pageerror", (error) => errors.push(`mobile page: ${error}`));
mobilePage.on("response", (response) => { if (response.status() >= 400) failures.push(`mobile ${response.status()} ${response.url()}`); });
const mobile = await exerciseContract(mobilePage, "合同移动企业");
await mobilePage.screenshot({ path: "work/verify-contract-mobile.png", fullPage: true });

if (errors.length || failures.length) throw new Error(JSON.stringify({ errors, failures }));
console.log(JSON.stringify({ desktop, mobile, errors, failures }, null, 2));
await mobileContext.close();
await desktopContext.close();
await browser.close();
