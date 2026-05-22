import { createTrendChart } from "./charts.js";
import { createNetworkChart } from "./network.js";
import { connectGameSocket } from "./websocket.js";

const STORAGE_KEY = "chip-game:last-game-id";
const API_ORIGIN = window.location.origin;

const state = {
  gameId: null,
  gameState: null,
  socket: null,
  selectedCompanyId: null,
  companyEvents: {},
  activeBottomPanel: null,
  saves: [],
  history: {
    days: [],
    chipSpotPrice: [],
    chipDemand: [],
    leaderCash: [],
  },
  autoTimer: null,
};

const summaryElement = document.getElementById("summary");
const reportElement = document.getElementById("daily-report");
const companyDetailElement = document.getElementById("company-detail");
const companyDrawer = document.getElementById("company-drawer");
const bottomDrawer = document.getElementById("bottom-drawer");
const eventsPanel = document.getElementById("events-panel");
const trendPanel = document.getElementById("trend-panel");
const savesPanel = document.getElementById("saves-panel");
const eventLogList = document.getElementById("event-log");
const saveListElement = document.getElementById("save-list");
const eventsTab = document.getElementById("events-tab");
const trendTab = document.getElementById("trend-tab");
const savesTab = document.getElementById("saves-tab");
const newButton = document.getElementById("new-game");
const stepButton = document.getElementById("step-game");
const autoButton = document.getElementById("auto-play");
const pauseButton = document.getElementById("pause-play");
const saveButton = document.getElementById("save-game");
const refreshSavesButton = document.getElementById("refresh-saves");
const toggleEventsButton = document.getElementById("toggle-events");
const toggleTrendButton = document.getElementById("toggle-trend");
const toggleSavesButton = document.getElementById("toggle-saves");
const closeCompanyDrawerButton = document.getElementById("close-company-drawer");
const closeBottomDrawerButton = document.getElementById("close-bottom-drawer");
const trendChartElement = document.getElementById("trend-chart");

const networkChart = createNetworkChart(document.getElementById("network-chart"), handleCompanyClick);
const trendChart = createTrendChart(trendChartElement);
window.addEventListener("resize", () => {
  networkChart.resize();
  trendChart.resize();
});

newButton.addEventListener("click", createGame);
stepButton.addEventListener("click", stepGame);
autoButton.addEventListener("click", startAutoPlay);
pauseButton.addEventListener("click", stopAutoPlay);
saveButton.addEventListener("click", saveCurrentGame);
refreshSavesButton.addEventListener("click", refreshSaves);
toggleEventsButton.addEventListener("click", () => setBottomPanel("events"));
toggleTrendButton.addEventListener("click", () => setBottomPanel("trend"));
toggleSavesButton.addEventListener("click", () => setBottomPanel("saves"));
eventsTab.addEventListener("click", () => setBottomPanel("events"));
trendTab.addEventListener("click", () => setBottomPanel("trend"));
savesTab.addEventListener("click", () => setBottomPanel("saves"));
closeCompanyDrawerButton.addEventListener("click", closeCompanyDrawer);
closeBottomDrawerButton.addEventListener("click", closeBottomDrawer);
saveListElement.addEventListener("click", handleSaveListClick);

bootstrap();

function apiUrl(path) {
  return `${API_ORIGIN}${path}`;
}

async function bootstrap() {
  syncActionButtons();
  renderEmptyState();
  await refreshSaves();
  await resumeLatestGame();
}

async function resumeLatestGame() {
  const storedGameId = window.localStorage.getItem(STORAGE_KEY);
  if (storedGameId) {
    const restored = await restoreGame(storedGameId);
    if (restored) return;
  }

  const response = await fetch(apiUrl("/api/game/latest"));
  const payload = await response.json();
  if (payload.game_id) {
    await restoreGame(payload.game_id);
  }
}

async function restoreGame(gameId) {
  try {
    state.gameId = gameId;
    window.localStorage.setItem(STORAGE_KEY, gameId);
    await refreshState();
    await refreshHistory();
    bindSocket();
    syncActionButtons();
    render();
    return true;
  } catch {
    state.gameId = null;
    state.gameState = null;
    state.history = emptyHistory();
    window.localStorage.removeItem(STORAGE_KEY);
    syncActionButtons();
    renderEmptyState();
    return false;
  }
}

async function createGame() {
  try {
    const response = await fetch(apiUrl("/api/game/new"), { method: "POST" });
    if (!response.ok) {
      throw new Error("failed to create game");
    }
    const payload = await response.json();
    state.gameId = payload.game_id;
    state.gameState = null;
    state.history = emptyHistory();
    state.selectedCompanyId = null;
    state.companyEvents = {};
    window.localStorage.setItem(STORAGE_KEY, state.gameId);
    await refreshState();
    await refreshHistory();
    syncActionButtons();
    render();
    bindSocket();
  } catch (error) {
    console.error("create game failed", error);
  }
}

async function refreshState() {
  if (!state.gameId) return;
  const response = await fetch(apiUrl(`/api/game/${state.gameId}/state`));
  if (!response.ok) {
    throw new Error("failed to fetch game state");
  }
  state.gameState = await response.json();
  syncDerivedState();
}

async function refreshHistory() {
  if (!state.gameId) {
    state.history = emptyHistory();
    return;
  }
  const response = await fetch(apiUrl(`/api/game/${state.gameId}/history`));
  if (!response.ok) {
    throw new Error("failed to fetch history");
  }
  const payload = await response.json();
  state.history = {
    days: payload.days || [],
    chipSpotPrice: payload.chip_spot_price || [],
    chipDemand: payload.chip_demand || [],
    leaderCash: payload.leader_cash || [],
  };
}

async function stepGame() {
  if (!state.gameId) return;
  const response = await fetch(apiUrl(`/api/game/${state.gameId}/step`), { method: "POST" });
  state.gameState = await response.json();
  syncDerivedState();
  pushHistory(state.gameState);
  render();
}

async function saveCurrentGame() {
  if (!state.gameId) return;
  const saveName = `第${state.gameState?.current_day || 1}天存档`;
  await fetch(apiUrl(`/api/game/${state.gameId}/save`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ save_name: saveName }),
  });
  await refreshSaves();
  setBottomPanel("saves");
}

async function refreshSaves() {
  const response = await fetch(apiUrl("/api/saves"));
  const payload = await response.json();
  state.saves = payload.saves || [];
  renderSaveList();
}

async function loadSave(slotId) {
  const response = await fetch(apiUrl(`/api/saves/${slotId}/load`), { method: "POST" });
  const gameState = await response.json();
  state.gameId = gameState.game_id;
  state.gameState = gameState;
  state.selectedCompanyId = null;
  state.companyEvents = {};
  window.localStorage.setItem(STORAGE_KEY, state.gameId);
  await refreshHistory();
  syncDerivedState();
  bindSocket();
  syncActionButtons();
  render();
}

async function deleteSave(slotId) {
  await fetch(apiUrl(`/api/saves/${slotId}`), { method: "DELETE" });
  await refreshSaves();
}

function bindSocket() {
  if (!state.gameId) return;
  if (state.socket) {
    state.socket.onopen = null;
    state.socket.onmessage = null;
    state.socket.onerror = null;
    state.socket.onclose = null;
    try {
      state.socket.close();
    } catch {
    }
    state.socket = null;
  }
  state.socket = connectGameSocket(API_ORIGIN, state.gameId, async (message) => {
    if (message.type === "day_end") {
      await refreshState();
      await refreshHistory();
      render();
    }
  });
}

function syncDerivedState() {
  const companies = state.gameState?.companies || [];
  state.companyEvents = buildCompanyEvents(state.gameState?.events || []);
  if (!state.selectedCompanyId && companies.length) {
    state.selectedCompanyId = companies[0].company_id;
  }
  if (state.selectedCompanyId && !companies.some((company) => company.company_id === state.selectedCompanyId)) {
    state.selectedCompanyId = companies[0]?.company_id || null;
  }
}

function startAutoPlay() {
  stopAutoPlay();
  state.autoTimer = window.setInterval(stepGame, 2500);
}

function stopAutoPlay() {
  if (state.autoTimer) {
    window.clearInterval(state.autoTimer);
    state.autoTimer = null;
  }
}

function pushHistory(gameState) {
  const day = gameState.current_day;
  if (state.history.days.at(-1) === day) return;
  state.history.days.push(day);
  state.history.chipSpotPrice.push(Number(gameState.market.chip_spot_price));
  state.history.chipDemand.push(Number(gameState.market.chip_demand));
  const leader = [...gameState.companies].sort((a, b) => Number(b.market_share) - Number(a.market_share))[0];
  state.history.leaderCash.push(Number(leader?.cash || 0));
  if (state.history.days.length > 30) {
    for (const key of Object.keys(state.history)) {
      state.history[key].shift();
    }
  }
}

function render() {
  if (!state.gameState) {
    renderEmptyState();
    return;
  }
  const { market, companies, events, daily_report: dailyReport } = state.gameState;
  summaryElement.innerHTML = [
    metricCard("第几天", state.gameState.current_day),
    metricCard("芯片现货价", market.chip_spot_price),
    metricCard("芯片需求", market.chip_demand),
    metricCard("政策支持", percentValue(market.policy_support_level)),
  ].join("");
  reportElement.textContent = dailyReport || "等待日报生成。";
  eventLogList.innerHTML = events.length
    ? events
        .map(
          (event) => `
            <li>
              <strong>${event.title}</strong>
              <div>${event.description}</div>
              <small>${event.affected_companies?.length ? `影响公司：${event.affected_companies.join("、")}` : "影响范围：市场整体"}</small>
            </li>
          `,
        )
        .join("")
    : "<li>暂无事件</li>";

  const selectedCompany = companies.find((company) => company.company_id === state.selectedCompanyId) || companies[0];
  if (selectedCompany) {
    renderCompany(selectedCompany);
  }
  networkChart.render(state.gameState, {
    selectedCompanyId: state.selectedCompanyId,
    companyEvents: state.companyEvents,
  });
  renderTrendState();
  syncActionButtons();
  syncDrawerState();
}

function renderEmptyState() {
  summaryElement.innerHTML = [
    metricCard("第几天", "-"),
    metricCard("芯片现货价", "-"),
    metricCard("芯片需求", "-"),
    metricCard("政策支持", "-"),
  ].join("");
  reportElement.textContent = "请先新建游戏或从存档列表读取进度。";
  eventLogList.innerHTML = "<li>暂无事件</li>";
  companyDetailElement.textContent = "点击园区建筑查看公司详情。";
  trendChartElement.innerHTML = '<div class="panel-empty">请先进入一个游戏，再查看市场趋势。</div>';
  syncActionButtons();
  syncDrawerState();
}

function renderTrendState() {
  if (!state.history.days.length) {
    trendChartElement.innerHTML = '<div class="panel-empty">当前还没有趋势数据。</div>';
    return;
  }
  trendChartElement.innerHTML = "";
  trendChart.resize();
  trendChart.render(state.history);
}

function renderSaveList() {
  saveListElement.innerHTML = state.saves.length
    ? state.saves
        .map(
          (save) => `
            <li class="save-item">
              <div class="save-item-main">
                <strong>${save.save_name}</strong>
                <small>第${save.day}天 · 龙头 ${save.leader_name || "暂无"} · 现货价 ${save.chip_price}</small>
              </div>
              <div class="save-item-actions">
                <button class="tool-button" data-action="load" data-slot-id="${save.slot_id}">读取</button>
                <button class="tool-button" data-action="delete" data-slot-id="${save.slot_id}">删除</button>
              </div>
            </li>
          `,
        )
        .join("")
    : '<li class="save-item-empty">暂无存档</li>';
}

async function handleSaveListClick(event) {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const slotId = Number(button.dataset.slotId);
  if (button.dataset.action === "load") {
    await loadSave(slotId);
  }
  if (button.dataset.action === "delete") {
    await deleteSave(slotId);
  }
}

function handleCompanyClick(node) {
  state.selectedCompanyId = node.company.company_id;
  renderCompany(node.company);
  openCompanyDrawer();
  networkChart.render(state.gameState, {
    selectedCompanyId: state.selectedCompanyId,
    companyEvents: state.companyEvents,
  });
}

function renderCompany(company) {
  companyDetailElement.dataset.companyId = company.company_id;
  const activeEvent = state.companyEvents[company.company_id];
  companyDetailElement.innerHTML = `
    <div class="company-card">
      <strong>${company.name}</strong>
      <div>${company.company_id} · ${tierLabel(company.tier)} · ${strategyLabel(company.strategy)}</div>
      <div class="detail-grid">
        <div>现金<br /><b>${company.cash}</b></div>
        <div>负债<br /><b>${company.debt}</b></div>
        <div>市场份额<br /><b>${percentValue(company.market_share)}</b></div>
        <div>技术等级<br /><b>${company.tech_level}</b></div>
        <div>库存<br /><b>${company.inventory}</b></div>
        <div>订单积压<br /><b>${company.order_backlog}</b></div>
      </div>
      <div>记忆摘要：${company.memory_summary || "暂无"}</div>
      <div>当前事件：${activeEvent ? `${activeEvent.title}：${activeEvent.description}` : "暂无"}</div>
    </div>
  `;
}

function buildCompanyEvents(events) {
  const mapping = {};
  events.forEach((event) => {
    (event.affected_companies || []).forEach((companyId) => {
      mapping[companyId] = event;
    });
  });
  return mapping;
}

function setBottomPanel(panel) {
  state.activeBottomPanel = state.activeBottomPanel === panel ? null : panel;
  syncDrawerState();
}

function closeBottomDrawer() {
  state.activeBottomPanel = null;
  syncDrawerState();
}

function openCompanyDrawer() {
  companyDrawer.classList.remove("collapsed");
}

function closeCompanyDrawer() {
  companyDrawer.classList.add("collapsed");
}

function syncDrawerState() {
  const showBottom = Boolean(state.activeBottomPanel);
  bottomDrawer.classList.toggle("collapsed", !showBottom);
  eventsPanel.classList.toggle("active", state.activeBottomPanel === "events");
  trendPanel.classList.toggle("active", state.activeBottomPanel === "trend");
  savesPanel.classList.toggle("active", state.activeBottomPanel === "saves");
  eventsTab.classList.toggle("active", state.activeBottomPanel === "events");
  trendTab.classList.toggle("active", state.activeBottomPanel === "trend");
  savesTab.classList.toggle("active", state.activeBottomPanel === "saves");
  if (state.activeBottomPanel === "trend") {
    requestAnimationFrame(() => {
      renderTrendState();
      trendChart.resize();
    });
  }
}

function syncActionButtons() {
  const enabled = Boolean(state.gameId && state.gameState);
  stepButton.disabled = !enabled;
  autoButton.disabled = !enabled;
  pauseButton.disabled = !enabled;
  saveButton.disabled = !enabled;
}

function emptyHistory() {
  return { days: [], chipSpotPrice: [], chipDemand: [], leaderCash: [] };
}

function metricCard(label, value) {
  return `
    <div class="metric">
      <div class="metric-label">${label}</div>
      <div class="metric-value">${value}</div>
    </div>
  `;
}

function percentValue(value) {
  return `${Math.round(Number(value || 0) * 100)}%`;
}

function tierLabel(tier) {
  return {
    upstream: "上游",
    midstream: "中游",
    downstream: "下游",
    foreign: "外资",
  }[tier] || tier;
}

function strategyLabel(strategy) {
  return {
    conservative: "稳健型",
    aggressive: "激进型",
    rd_focused: "研发型",
  }[strategy] || strategy;
}
