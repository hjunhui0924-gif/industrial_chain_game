const API_PREFIX = "/api";

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `请求失败（HTTP ${status}）`);
    this.status = status;
    this.detail = detail || "";
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_PREFIX}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new ApiError(0, "无法连接服务器，请确认后端已启动。");
  }

  if (!response.ok) {
    let detail = "";
    try {
      const payload = await response.json();
      detail = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail ?? payload);
    } catch {
      detail = response.statusText;
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return null;
  }
  return response.json();
}

export const api = {
  createGame({ playerCompanyId, playerCompanyName, companyTemplateId, scenarioId = "quarterly_v1" } = {}) {
    const body = {
      ...(playerCompanyId ? { player_company_id: playerCompanyId } : {}),
      ...(playerCompanyName !== undefined ? { player_company_name: playerCompanyName } : {}),
      ...(companyTemplateId ? { company_template_id: companyTemplateId } : {}),
      scenario_id: scenarioId,
    };
    return request("/game/new", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  getTemplates() {
    return request("/game/templates");
  },
  getLatestGame() {
    return request("/game/latest");
  },
  getState(gameId) {
    return request(`/game/${gameId}/state`);
  },
  validatePlan(gameId, plan) {
    return request(`/game/${gameId}/plan/validate`, {
      method: "POST",
      body: JSON.stringify(plan),
    });
  },
  submitPlan(gameId, plan) {
    return request(`/game/${gameId}/plan`, {
      method: "POST",
      body: JSON.stringify(plan),
    });
  },
  step(gameId) {
    return request(`/game/${gameId}/step`, { method: "POST" });
  },
  getDecisions(gameId) {
    return request(`/game/${gameId}/decisions`);
  },
  getLedger(gameId) {
    return request(`/game/${gameId}/ledger`);
  },
  getHistory(gameId) {
    return request(`/game/${gameId}/history`);
  },
  listSaves() {
    return request("/saves");
  },
  saveGame(gameId, saveName) {
    return request(`/game/${gameId}/save`, {
      method: "POST",
      body: JSON.stringify({ save_name: saveName }),
    });
  },
  loadSave(slotId) {
    return request(`/saves/${slotId}/load`, { method: "POST" });
  },
  deleteSave(slotId) {
    return request(`/saves/${slotId}`, { method: "DELETE" });
  },
};
