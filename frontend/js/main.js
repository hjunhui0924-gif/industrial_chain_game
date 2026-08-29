import { api, ApiError } from "./api.js";
import { store, UiStatus, setUiStatus, syncStatusFromState, playerCompany } from "./store.js";
import { initPlanForm, renderPlanForm, readPlanFromForm, renderValidation, clearValidation } from "./plan.js";
import {
  renderMarketSummary,
  renderPlayerHeader,
  renderPlayerMetrics,
  renderDayResult,
  renderQuarterResult,
  renderDecisions,
  renderLedger,
  renderEvents,
  renderSaves,
  renderCompanyDrawer,
} from "./render.js";
import { connectGameSocket } from "./websocket.js";
import { strategyLabel, escapeHtml, formatMoneyCompact, formatQuantityCompact } from "./format.js";

const STORAGE_KEY = "chip-game:last-game-id";

// ---------- 新建游戏可选企业（与后端种子数据一致） ----------
const COMPANY_CHOICES = [
  { id: "UPSTREAM_A", name: "材料保供型", tier: "upstream", strategy: "conservative", product: "硅片", desc: "上游材料角色，优先稳定供货和现金安全。" },
  { id: "UPSTREAM_B", name: "设备研发型", tier: "upstream", strategy: "rd_focused", product: "制造设备", desc: "设备周期较长，用研发换取长期竞争力。" },
  { id: "UPSTREAM_C", name: "材料抢单型", tier: "upstream", strategy: "aggressive", product: "特种气体", desc: "通过价格和交期争取订单，波动更大。" },
  { id: "MID_A", name: "成熟制程龙头型", tier: "midstream", strategy: "conservative", product: "成熟制程芯片", desc: "产能和客户基础较强，适合第一次体验。" },
  { id: "MID_B", name: "特色工艺稳健型", tier: "midstream", strategy: "conservative", product: "成熟制程芯片", desc: "订单较稳定，需要谨慎安排库存和扩产。" },
  { id: "MID_C", name: "研发追赶型", tier: "midstream", strategy: "rd_focused", product: "成熟制程芯片", desc: "前期研发投入较高，争取长期技术溢价。" },
  { id: "DOWN_A", name: "封测保供型", tier: "downstream", strategy: "conservative", product: "封装芯片", desc: "优先保障交付和客户关系，适合稳健经营。" },
  { id: "DOWN_B", name: "封测抢量型", tier: "downstream", strategy: "aggressive", product: "封装芯片", desc: "积极报价争取订单，库存和现金波动更明显。" },
  { id: "DOWN_C", name: "模组研发型", tier: "downstream", strategy: "rd_focused", product: "封装芯片", desc: "面向高附加值需求，研发换取产品竞争力。" },
];

let planFormKey = null; // `${gameId}:${day}`，避免刷新时覆盖用户正在编辑的表单
let pickedCompanyId = null;
let templatePreviews = [];
let templatePreviewsPromise = null;
let toastTimer = null;

// ---------- DOM ----------
const $ = (id) => document.getElementById(id);
const dayBadge = $("day-badge");
const planStatusBadge = $("plan-status-badge");
const validateBtn = $("validate-plan");
const submitBtn = $("submit-plan");
const stepBtn = $("step-game");
const saveBtn = $("save-game");
const newGameBtn = $("new-game");
const modal = $("new-game-modal");
const companyPicker = $("company-picker");
const confirmNewGameBtn = $("confirm-new-game");
const playerCompanyNameInput = $("player-company-name");
const playerCompanyNameError = $("player-company-name-error");
const templatePreview = $("template-preview");
const companyDrawer = $("company-drawer");
const opsDrawer = $("ops-panel");
const bottomDrawer = $("bottom-drawer");

// Keep the application shell and REST flow available while the heavier
// Three.js map chunk is fetched. The map is still started immediately after
// bootstrap, but it no longer blocks the first DOM paint on the full renderer
// bundle. These no-op methods also let state loading finish if the map chunk
// is still in flight.
let networkChart = {
  render() {},
  selectCompany() {},
  showEmptyState() {},
  resize() {},
  destroy() {},
};
let networkChartReady = null;
let networkChartLoaded = false;

const handleCompanyClick = ({ company }) => {
  store.selectedCompanyId = company.company_id;
  closeOpsDrawer();
  closeBottomDrawer();
  openCompanyDrawer();
  renderCompanyDrawer(company);
  // Selection is a presentation-only change. Let the map update its ring,
  // route focus and DOM nameplates in place instead of rebuilding the entire
  // Three.js scene and reloading all transient geometry.
  networkChart.selectCompany(company.company_id);
};

function ensureNetworkChart() {
  if (networkChartReady) return networkChartReady;
  networkChartReady = import("./network.js")
    .then(({ createNetworkChart }) => {
      networkChart = createNetworkChart($("network-chart"), handleCompanyClick);
      networkChartLoaded = true;
      if (store.gameState) renderMap();
      else networkChart.showEmptyState();
      return networkChart;
    })
    .catch((error) => {
      // Keep the rest of the game usable enough to show an actionable error;
      // a broken map asset should not become an unhandled promise rejection.
      console.error("产业园区地图加载失败", error);
      const host = $("network-chart");
      host.innerHTML = '<div class="scene-empty">地图资源加载失败，请刷新页面重试。</div>';
      return networkChart;
    });
  return networkChartReady;
}

let trendChart = { render() {}, resize() {} };
let trendChartPromise = null;

async function ensureTrendChart() {
  if (!trendChartPromise) {
    trendChartPromise = import("./charts.js").then(({ createTrendChart }) => {
      trendChart = createTrendChart($("trend-chart"));
      return trendChart;
    });
  }
  return trendChartPromise;
}

window.addEventListener("resize", () => trendChart.resize());

// ---------- Toast ----------
function toast(message, isError = false) {
  const el = $("toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => el.classList.add("hidden"), 3200);
}

// ---------- 状态机 → 按钮 ----------
function syncButtons() {
  const status = store.uiStatus;
  const hasGame = Boolean(store.gameId && store.gameState);
  const canEdit = [UiStatus.PLAN_REQUIRED, UiStatus.PLAN_EDITING, UiStatus.PLAN_SUBMITTED, UiStatus.DAY_RESULT].includes(status);
  $("open-plan-drawer").disabled = !hasGame || [UiStatus.GAME_OVER, UiStatus.GAME_COMPLETE].includes(status);
  validateBtn.disabled = !canEdit;
  submitBtn.disabled = !canEdit;
  stepBtn.disabled = status !== UiStatus.PLAN_SUBMITTED;
  saveBtn.disabled = !hasGame;

  validateBtn.textContent = status === UiStatus.PLAN_VALIDATING ? "校验中…" : "校验计划";
  stepBtn.textContent = status === UiStatus.SETTLING ? "结算中…" : "推进一天";

  if (!hasGame) {
    dayBadge.textContent = "第 - 天";
    $("quarter-badge").textContent = "季度 - / 90";
    planStatusBadge.textContent = "未开始";
    planStatusBadge.className = "plan-status-badge";
    return;
  }
  dayBadge.textContent = `第 ${store.gameState.current_day} 天`;
  const scenario = store.gameState.scenario || { current_day: store.gameState.current_day, total_days: 90 };
  $("quarter-badge").textContent = `季度 ${scenario.current_day || store.gameState.current_day} / ${scenario.total_days || 90}`;
  const planStatus = store.gameState.player_plan_status;
  const labelMap = {
    required: "待提交计划",
    submitted: "计划已提交",
    game_over: "游戏结束",
    completed: "季度已完成",
    not_required: "进行中",
  };
  planStatusBadge.textContent = labelMap[planStatus] || planStatus;
  planStatusBadge.className = `plan-status-badge ${planStatus}`;
}

// ---------- 渲染 ----------
function renderAll({ rebuildPlanForm = false } = {}) {
  const gs = store.gameState;
  renderMarketSummary();
  renderPlayerHeader();
  renderPlayerMetrics();
  renderEvents();
  renderMap();
  renderQuarterResult(gs?.quarter_result || null);
  if (gs) {
    const key = `${gs.game_id}:${gs.current_day}`;
    if (rebuildPlanForm || key !== planFormKey) {
      planFormKey = key;
      clearValidation();
      renderPlanForm();
    }
  }
  syncButtons();
}

function renderMap() {
  const gs = store.gameState;
  if (!gs) return;
  if (!networkChartLoaded) {
    void ensureNetworkChart();
    return;
  }
  networkChart.render(gs, {
    selectedCompanyId: store.selectedCompanyId,
    companyEvents: buildCompanyEvents(gs.events || []),
    products: gs.products || [],
  });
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

function renderEmptyState() {
  planFormKey = null;
  networkChart.showEmptyState();
  renderMarketSummary();
  renderPlayerHeader();
  renderPlayerMetrics();
  renderEvents();
  renderDayResult(null, null);
  renderQuarterResult(null);
  clearValidation();
  renderPlanForm();
  syncButtons();
}

// ---------- 数据加载 ----------
async function refreshState() {
  store.gameState = await api.getState(store.gameId);
  syncStatusFromState();
}

async function refreshHistory() {
  try {
    const payload = await api.getHistory(store.gameId);
    store.history = {
      days: payload.days || [],
      chipSpotPrice: payload.chip_spot_price || [],
      chipDemand: payload.chip_demand || [],
      leaderCash: payload.leader_cash || [],
    };
  } catch {
    store.history = { days: [], chipSpotPrice: [], chipDemand: [], leaderCash: [] };
  }
}

async function refreshDecisions() {
  try {
    const payload = await api.getDecisions(store.gameId);
    store.decisions = payload.decisions || [];
  } catch {
    store.decisions = [];
  }
  renderDecisions();
}

async function refreshLedger() {
  try {
    store.ledger = await api.getLedger(store.gameId);
  } catch {
    store.ledger = null;
  }
  renderLedger();
}

async function refreshSaves() {
  try {
    const payload = await api.listSaves();
    store.saves = payload.saves || [];
  } catch {
    store.saves = [];
  }
  renderSaves();
}

// ---------- WebSocket ----------
function bindSocket() {
  if (store.socket) {
    try {
      store.socket.close();
    } catch {
      // ignore
    }
    store.socket = null;
  }
  store.socket = connectGameSocket(window.location.origin, store.gameId, async (message) => {
    if (message.type !== "day_end") return;
    if ([UiStatus.SETTLING, UiStatus.PLAN_VALIDATING].includes(store.uiStatus)) return;
    try {
      await refreshState();
      await refreshHistory();
      renderAll();
    } catch {
      // 状态可能已被本地操作更新，忽略推送失败
    }
  });
}

// ---------- 游戏生命周期 ----------
async function enterGame(gameId) {
  store.gameId = gameId;
  window.localStorage.setItem(STORAGE_KEY, gameId);
  setUiStatus(UiStatus.LOADING);
  syncButtons();
  await refreshState();
  await Promise.all([refreshHistory(), refreshDecisions(), refreshLedger()]);
  store.selectedCompanyId = store.gameState.player_company_id;
  bindSocket();
  renderDayResult(null, null);
  renderAll({ rebuildPlanForm: true });
  if (store.uiStatus === UiStatus.GAME_OVER) {
    toast("本局已结束：玩家企业破产。可查看历史数据或读取存档。");
  }
}

async function createGame() {
  const playerCompanyName = playerCompanyNameInput.value.trim();
  if (!pickedCompanyId || playerCompanyName.length < 2 || playerCompanyName.length > 20) {
    syncCreateForm();
    return;
  }
  try {
    const payload = await api.createGame({
      companyTemplateId: pickedCompanyId,
      playerCompanyName,
      scenarioId: "quarterly_v1",
    });
    closeModal();
    await enterGame(payload.game_id);
    toast(`游戏已创建，你正在经营 ${playerCompany()?.name || payload.player_company_id}。`);
  } catch (error) {
    toast(error instanceof ApiError ? error.detail : "创建游戏失败。", true);
  }
}

async function stepGame() {
  if (store.uiStatus !== UiStatus.PLAN_SUBMITTED) return;
  setUiStatus(UiStatus.SETTLING);
  syncButtons();
  store.previousState = store.gameState;
  try {
    const newState = await api.step(store.gameId);
    store.gameState = newState;
    syncStatusFromState();
    // Keep terminal states terminal. In particular, the 90th-day response
    // already carries `player_plan_status = completed`; changing it to
    // DAY_RESULT here would briefly re-enable plan controls until the next
    // reload and let the player reopen a finished quarter.
    if (![UiStatus.GAME_OVER, UiStatus.GAME_COMPLETE].includes(store.uiStatus)) {
      setUiStatus(UiStatus.DAY_RESULT);
    }
    await Promise.all([refreshHistory(), refreshDecisions(), refreshLedger()]);
    renderAll();
    renderDayResult(store.previousState, newState);
    renderQuarterResult(newState.quarter_result);
    openOpsDrawer();
    // A new settlement is the player's next decision context. Reset the
    // drawer to its summary instead of leaving it scrolled near the submit
    // buttons from the previous plan.
    opsDrawer.scrollTop = 0;
    if (newState.player_plan_status === "game_over") {
      const player = newState.companies.find((c) => c.company_id === newState.player_company_id);
      toast(`企业破产：${player?.bankruptcy_reason || "资金链断裂"}`, true);
    }
  } catch (error) {
    syncStatusFromState();
    if (error instanceof ApiError && error.status === 409) {
      toast(error.detail || "请先提交计划。", true);
    } else {
      toast(error instanceof ApiError ? error.detail : "推进失败。", true);
    }
    syncButtons();
  }
}

async function validatePlan() {
  const plan = readPlanFromForm();
  const prevStatus = store.uiStatus;
  setUiStatus(UiStatus.PLAN_VALIDATING);
  syncButtons();
  try {
    const result = await api.validatePlan(store.gameId, plan);
    setUiStatus(UiStatus.PLAN_EDITING);
    renderValidation(result);
    if (!result.valid) {
      toast("计划未通过校验，请根据错误提示调整。", true);
    }
  } catch (error) {
    setUiStatus(prevStatus === UiStatus.PLAN_VALIDATING ? UiStatus.PLAN_EDITING : prevStatus);
    toast(error instanceof ApiError ? error.detail : "校验请求失败。", true);
  }
  syncButtons();
}

async function submitPlan() {
  const plan = readPlanFromForm();
  setUiStatus(UiStatus.PLAN_VALIDATING);
  syncButtons();
  try {
    const result = await api.submitPlan(store.gameId, plan);
    if (!result.valid) {
      setUiStatus(UiStatus.PLAN_EDITING);
      renderValidation(result);
      toast("提交被拒绝，请修正错误。", true);
    } else {
      // 重新读取状态，让 pending_plan 与 player_plan_status 与后端保持一致（不推进日期）
      await refreshState();
      setUiStatus(UiStatus.PLAN_SUBMITTED);
      renderValidation(result, { submitted: true });
      toast("计划已提交，可以推进一天。");
    }
  } catch (error) {
    setUiStatus(UiStatus.PLAN_EDITING);
    toast(error instanceof ApiError ? error.detail : "提交失败。", true);
  }
  syncButtons();
}

async function saveCurrentGame() {
  try {
    await api.saveGame(store.gameId, `${playerCompany()?.name || "企业"}·第${store.gameState.current_day}天存档`);
    await refreshSaves();
    toast("存档已保存。");
    setBottomPanel("saves");
  } catch (error) {
    toast(error instanceof ApiError ? error.detail : "保存失败。", true);
  }
}

async function loadSave(slotId) {
  try {
    const payload = await api.loadSave(slotId);
    await enterGame(payload.game_id);
    toast("存档已读取。");
  } catch (error) {
    toast(error instanceof ApiError ? error.detail : "读取存档失败。", true);
  }
}

async function deleteSave(slotId) {
  if (!window.confirm("确定删除这个存档吗？删除后无法恢复。")) return;
  try {
    await api.deleteSave(slotId);
    await refreshSaves();
    toast("存档已删除。");
  } catch (error) {
    toast(error instanceof ApiError ? error.detail : "删除失败。", true);
  }
}

// ---------- 新建游戏弹窗 ----------
function openModal() {
  pickedCompanyId = null;
  playerCompanyNameInput.value = "";
  playerCompanyNameError.textContent = "";
  confirmNewGameBtn.disabled = true;
  templatePreview.className = "template-preview panel-empty";
  templatePreview.textContent = "请选择一个企业模板，查看启动资金和季度起点。";
  const tiers = [
    { key: "upstream", label: "上游 · 材料与设备" },
    { key: "midstream", label: "中游 · 晶圆制造" },
    { key: "downstream", label: "下游 · 封装测试" },
  ];
  companyPicker.innerHTML = tiers
    .map((tier) => {
      const cards = COMPANY_CHOICES.filter((c) => c.tier === tier.key)
        .map(
          (c) => `
          <button type="button" class="picker-card" data-company-id="${c.id}">
            <strong>${escapeHtml(c.name)}</strong>
            <small>${c.id} · ${strategyLabel(c.strategy)} · 主产品：${escapeHtml(c.product)}</small>
            <small>${escapeHtml(c.desc)}</small>
          </button>
        `,
        )
        .join("");
      return `<p class="picker-tier-title">${tier.label}</p><div class="picker-grid">${cards}</div>`;
    })
    .join("");
  modal.classList.remove("hidden");
  void loadTemplatePreviews();
}

function syncCreateForm() {
  const rawName = playerCompanyNameInput.value;
  const name = rawName.trim();
  let error = "";
  if (rawName && name.length < 2) error = "企业名称至少需要 2 个字符。";
  else if (name.length > 20) error = "企业名称不能超过 20 个字符。";
  else if ([...name].some((character) => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127)) error = "企业名称不能包含控制字符。";
  playerCompanyNameError.textContent = error;
  confirmNewGameBtn.disabled = !pickedCompanyId || !name || Boolean(error);
}

async function loadTemplatePreviews() {
  if (!templatePreviewsPromise) {
    templatePreviewsPromise = api.getTemplates()
      .then((payload) => {
        templatePreviews = payload.templates || [];
        renderTemplatePreview();
        return templatePreviews;
      })
      .catch(() => {
        templatePreviews = [];
        renderTemplatePreview();
        return templatePreviews;
      });
  }
  await templatePreviewsPromise;
}

function renderTemplatePreview() {
  if (!pickedCompanyId) return;
  const preview = templatePreviews.find((item) => item.template_id === pickedCompanyId);
  const choice = COMPANY_CHOICES.find((item) => item.id === pickedCompanyId);
  if (!preview) {
    templatePreview.className = "template-preview panel-empty";
    templatePreview.textContent = choice ? `${choice.name}：${choice.desc}` : "模板信息加载中。";
    return;
  }
  templatePreview.className = "template-preview";
  templatePreview.innerHTML = `
    <div class="template-preview-head">
      <strong>${escapeHtml(preview.template_name)}</strong>
      <span>${escapeHtml(preview.primary_product_name)} · ${escapeHtml(preview.quantity_unit)}</span>
    </div>
    <p>${escapeHtml(preview.description)}</p>
    <div class="template-preview-stats">
      <span>启动资金 <b>${formatMoneyCompact(preview.cash)}</b></span>
      <span>负债 <b>${formatMoneyCompact(preview.debt)}</b></span>
      <span>产能 <b>${formatQuantityCompact(preview.capacity, preview.quantity_unit)}/天</b></span>
      <span>现金跑道 <b>${Math.round(Number(preview.cash_runway))} 天</b></span>
    </div>
  `;
}

function closeModal() {
  modal.classList.add("hidden");
}

function openOpsDrawer() {
  if (!opsDrawer) return;
  closeCompanyDrawer();
  closeBottomDrawer();
  opsDrawer.classList.remove("collapsed");
  opsDrawer.setAttribute("aria-hidden", "false");
  opsDrawer.removeAttribute("inert");
  $("open-plan-drawer")?.setAttribute("aria-expanded", "true");
}

function closeOpsDrawer() {
  if (!opsDrawer) return;
  opsDrawer.classList.add("collapsed");
  opsDrawer.setAttribute("aria-hidden", "true");
  opsDrawer.setAttribute("inert", "");
  $("open-plan-drawer")?.setAttribute("aria-expanded", "false");
}

function openCompanyDrawer() {
  companyDrawer.classList.remove("collapsed");
  companyDrawer.setAttribute("aria-hidden", "false");
  companyDrawer.removeAttribute("inert");
}

function closeCompanyDrawer() {
  companyDrawer.classList.add("collapsed");
  companyDrawer.setAttribute("aria-hidden", "true");
  companyDrawer.setAttribute("inert", "");
}

function closeBottomDrawer() {
  store.activeBottomPanel = null;
  syncDrawer();
}

// ---------- 底部抽屉 ----------
const PANEL_LOADERS = {
  decisions: refreshDecisions,
  ledger: refreshLedger,
  trend: async () => {
    await refreshHistory();
    await renderTrend();
  },
};

function setBottomPanel(panel) {
  if (panel) {
    closeOpsDrawer();
    closeCompanyDrawer();
  }
  store.activeBottomPanel = store.activeBottomPanel === panel ? null : panel;
  syncDrawer();
  if (store.activeBottomPanel && store.gameId && PANEL_LOADERS[store.activeBottomPanel]) {
    PANEL_LOADERS[store.activeBottomPanel]();
  }
}

function syncDrawer() {
  const panel = store.activeBottomPanel;
  bottomDrawer.classList.toggle("collapsed", !panel);
  bottomDrawer.setAttribute("aria-hidden", String(!panel));
  if (panel) bottomDrawer.removeAttribute("inert");
  else bottomDrawer.setAttribute("inert", "");
  document.querySelectorAll(".bottom-panel").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".drawer-tab").forEach((el) => el.classList.toggle("active", el.dataset.panel === panel));
  if (panel) {
    document.getElementById(`${panel}-panel`)?.classList.add("active");
  }
  if (panel === "trend") {
    requestAnimationFrame(() => {
      void renderTrend();
      trendChart.resize();
    });
  }
}

async function renderTrend() {
  const el = $("trend-chart");
  if (!store.history.days.length) {
    el.innerHTML = '<div class="panel-empty">当前还没有趋势数据。</div>';
    return;
  }
  if (el.querySelector(".panel-empty")) el.innerHTML = "";
  await ensureTrendChart();
  if (store.activeBottomPanel !== "trend") return;
  trendChart.render(store.history);
}

// ---------- 事件绑定 ----------
newGameBtn.addEventListener("click", openModal);
$("open-plan-drawer").addEventListener("click", openOpsDrawer);
$("close-ops-drawer").addEventListener("click", closeOpsDrawer);
$("cancel-new-game").addEventListener("click", closeModal);
confirmNewGameBtn.addEventListener("click", createGame);
playerCompanyNameInput.addEventListener("input", syncCreateForm);
companyPicker.addEventListener("click", (event) => {
  const card = event.target.closest(".picker-card");
  if (!card) return;
  pickedCompanyId = card.dataset.companyId;
  companyPicker.querySelectorAll(".picker-card").forEach((el) => el.classList.toggle("selected", el === card));
  renderTemplatePreview();
  syncCreateForm();
});
modal.addEventListener("click", (event) => {
  if (event.target === modal) closeModal();
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!modal.classList.contains("hidden")) closeModal();
  else if (!opsDrawer.classList.contains("collapsed")) closeOpsDrawer();
  else if (!companyDrawer.classList.contains("collapsed")) closeCompanyDrawer();
});

validateBtn.addEventListener("click", validatePlan);
submitBtn.addEventListener("click", submitPlan);
stepBtn.addEventListener("click", stepGame);
saveBtn.addEventListener("click", saveCurrentGame);
$("refresh-saves").addEventListener("click", refreshSaves);

$("toggle-decisions").addEventListener("click", () => setBottomPanel("decisions"));
$("toggle-ledger").addEventListener("click", () => setBottomPanel("ledger"));
$("toggle-trend").addEventListener("click", () => setBottomPanel("trend"));
$("toggle-events").addEventListener("click", () => setBottomPanel("events"));
$("toggle-saves").addEventListener("click", () => setBottomPanel("saves"));
document.querySelectorAll(".drawer-tab").forEach((tab) => {
  tab.addEventListener("click", () => setBottomPanel(tab.dataset.panel));
});
$("close-bottom-drawer").addEventListener("click", () => {
  closeBottomDrawer();
});
$("close-company-drawer").addEventListener("click", closeCompanyDrawer);
$("save-list").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const slotId = Number(button.dataset.slotId);
  if (button.dataset.action === "load") loadSave(slotId);
  if (button.dataset.action === "delete") deleteSave(slotId);
});

// ---------- 启动 ----------
async function bootstrap() {
  initPlanForm(() => syncButtons());
  void ensureNetworkChart();
  renderEmptyState();
  await refreshSaves();

  const storedGameId = window.localStorage.getItem(STORAGE_KEY);
  if (storedGameId) {
    try {
      await enterGame(storedGameId);
      return;
    } catch {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  }
  // Do not silently open the most recent database game on a first visit. The
  // player must explicitly start a quarter or choose a save, otherwise an
  // old company's cash and day count look like unexplained initial state.
}

bootstrap();
