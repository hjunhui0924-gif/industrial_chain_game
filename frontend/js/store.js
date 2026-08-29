export const UiStatus = {
  EMPTY: "EMPTY",
  LOADING: "LOADING",
  PLAN_REQUIRED: "PLAN_REQUIRED",
  PLAN_EDITING: "PLAN_EDITING",
  PLAN_VALIDATING: "PLAN_VALIDATING",
  PLAN_SUBMITTED: "PLAN_SUBMITTED",
  SETTLING: "SETTLING",
  DAY_RESULT: "DAY_RESULT",
  GAME_COMPLETE: "GAME_COMPLETE",
  GAME_OVER: "GAME_OVER",
};

export const store = {
  uiStatus: UiStatus.EMPTY,
  gameId: null,
  gameState: null,
  history: { days: [], chipSpotPrice: [], chipDemand: [], leaderCash: [] },
  decisions: [],
  ledger: null,
  saves: [],
  selectedCompanyId: null,
  activeBottomPanel: null,
  lastValidation: null,
  socket: null,
  // 记录推进前一天的状态，用于结算对比
  previousState: null,
};

export function setUiStatus(next) {
  store.uiStatus = next;
}

export function playerCompany() {
  if (!store.gameState) return null;
  return (
    store.gameState.companies.find((c) => c.company_id === store.gameState.player_company_id) || null
  );
}

export function productCatalog() {
  return store.gameState?.products || [];
}

export function productById(productId) {
  return productCatalog().find((p) => p.product_id === productId) || null;
}

export function productName(productId) {
  return productById(productId)?.name || productId;
}

export function productUnit(productId) {
  return productById(productId)?.quantity_unit || "个";
}

export function companyById(companyId) {
  return store.gameState?.companies.find((c) => c.company_id === companyId) || null;
}

export function companyName(companyId) {
  if (companyId === "EXTERNAL_MARKET") return "终端市场";
  return companyById(companyId)?.name || companyId;
}

export function syncStatusFromState() {
  if (!store.gameState) {
    setUiStatus(UiStatus.EMPTY);
    return;
  }
  const planStatus = store.gameState.player_plan_status;
  if (planStatus === "game_over") {
    setUiStatus(UiStatus.GAME_OVER);
  } else if (planStatus === "completed") {
    setUiStatus(UiStatus.GAME_COMPLETE);
  } else if (planStatus === "submitted") {
    setUiStatus(UiStatus.PLAN_SUBMITTED);
  } else {
    setUiStatus(UiStatus.PLAN_REQUIRED);
  }
}
