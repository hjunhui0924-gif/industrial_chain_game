import { store, UiStatus, setUiStatus, playerCompany, productById, productCatalog, productName, productUnit, companyName } from "./store.js";
import { decimalNumber, formatMoney, formatMoneyCompact, formatQuantity, formatPercent, escapeHtml } from "./format.js";

let onFormChange = () => {};
let suppressDirty = false;

const FORECAST_LABELS = {
  requested_production: "计划产量",
  forecast_inventory: "预计结算后库存",
  cash_after_plan: "预计结算后现金",
  cash_runway_days: "预计现金跑道（天）",
};

export function initPlanForm(changeHandler) {
  onFormChange = changeHandler;
  document.querySelectorAll(".plan-tab").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.tab));
  });
}

export function switchTab(tabName) {
  document.querySelectorAll(".plan-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === tabName);
  });
  document.querySelectorAll(".plan-tab-page").forEach((page) => {
    page.classList.toggle("active", page.id === `plan-tab-${tabName}`);
  });
}

function markDirty() {
  if (suppressDirty) return;
  store.lastValidation = null;
  if (store.uiStatus === UiStatus.PLAN_REQUIRED || store.uiStatus === UiStatus.PLAN_SUBMITTED) {
    setUiStatus(UiStatus.PLAN_EDITING);
  } else if (store.uiStatus === UiStatus.DAY_RESULT) {
    setUiStatus(UiStatus.PLAN_EDITING);
  }
  onFormChange();
}

function bindDirty(root) {
  root.querySelectorAll("input, select, textarea").forEach((el) => {
    el.addEventListener("input", markDirty);
    el.addEventListener("change", markDirty);
  });
}

/** 我的主产品配方中，属于产品目录的投入品（原料如 raw_silicon 无法采购，过滤掉） */
function purchasableInputs(company) {
  const spec = productById(company.primary_product_id);
  if (!spec) return [];
  const catalogIds = new Set(productCatalog().map((p) => p.product_id));
  return Object.keys(spec.recipe || {}).filter((id) => catalogIds.has(id));
}

/** 可以作为供应商的企业：主产品等于我要采购的产品，且不是我 */
function suppliersFor(productId) {
  const me = playerCompany();
  return (store.gameState?.companies || []).filter(
    (c) => c.company_id !== me?.company_id && c.primary_product_id === productId && c.status !== "bankrupt",
  );
}

export function renderPlanForm() {
  const company = playerCompany();
  const market = store.gameState?.market;
  const productionPage = document.getElementById("plan-tab-production");
  const supplyPage = document.getElementById("plan-tab-supply");
  const financePage = document.getElementById("plan-tab-finance");
  const dayLabel = document.getElementById("plan-day-label");

  if (!company || !market) {
    productionPage.innerHTML = '<div class="panel-empty">新建游戏后即可制定经营计划。</div>';
    supplyPage.innerHTML = "";
    financePage.innerHTML = "";
    dayLabel.textContent = "";
    return;
  }

  dayLabel.textContent = `为第 ${store.gameState.current_day + 1} 天制定`;
  const spec = productById(company.primary_product_id) || {};
  const unit = spec.quantity_unit || "个";
  const productionDays = spec.production_days || 1;
  const finishedQty = company.finished_inventory?.[company.primary_product_id] || "0";
  const inputInventory = company.input_inventory || {};
  const marketPrice = market.product_prices?.[company.primary_product_id] || spec.base_price || "0";

  // ---------- 生产运营 ----------
  const inputRows = Object.entries(inputInventory)
    .map(([pid, qty]) => `<span>${escapeHtml(productName(pid))}：<b>${formatQuantity(qty, productUnit(pid))}</b></span>`)
    .join("");
  const queueRows = (company.production_queue || [])
    .map(
      (batch) =>
        `<span>${escapeHtml(productName(batch.product_id))} ${formatQuantity(batch.planned_quantity, productUnit(batch.product_id))}，第 ${batch.completion_day} 天完成</span>`,
    )
    .join("");

  productionPage.innerHTML = `
    <div class="info-strip">
      <span>主产品：<b>${escapeHtml(spec.name || company.primary_product_id)}</b>（${unit}）</span>
      <span>当前产能：<b>${formatQuantity(company.capacity, unit)}/天</b></span>
      <span>开工率：<b>${formatPercent(company.capacity_utilization)}</b></span>
      <span>良率：<b>${formatPercent(company.yield_rate)}</b></span>
      <span>成品库存：<b>${formatQuantity(finishedQty, unit)}</b></span>
      <span>生产周期：<b>${productionDays} 天</b></span>
      ${inputRows}
    </div>
    <div class="field-row">
      <label for="production-quantity">计划产量（${unit}）</label>
       <input id="production-quantity" name="production_quantity" type="number" inputmode="decimal" min="0" step="any" placeholder="0" aria-label="计划产量" autocomplete="off" />
      <div class="field-hint" id="production-hint"></div>
    </div>
    <div class="info-strip" id="production-queue-strip">
      <span>在产队列：${queueRows || "<b>空</b>"}</span>
    </div>
  `;

  const qtyInput = productionPage.querySelector("#production-quantity");
  const hint = productionPage.querySelector("#production-hint");
  const updateHint = () => {
    const qty = decimalNumber(qtyInput.value);
    if (qty <= 0) {
      hint.textContent = "不安排生产时，仍需承担每日固定成本。";
      return;
    }
    const expected = qty * decimalNumber(company.yield_rate);
    const finishDay = store.gameState.current_day + productionDays;
    const overCapacity = qty > decimalNumber(company.capacity);
    hint.textContent =
      `预计第 ${finishDay} 天完成，合格产出约 ${expected.toLocaleString("zh-CN", { maximumFractionDigits: 2 })} ${unit}` +
      (overCapacity ? "；已超过当前产能，结算时可能被压缩。" : "。");
  };
  qtyInput.addEventListener("input", updateHint);

  // ---------- 供应链与市场 ----------
  const inputs = purchasableInputs(company);
  const shipmentRows = (company.inbound_shipments || [])
    .filter((s) => s.status === "in_transit")
    .map(
      (s) =>
        `<span>${escapeHtml(productName(s.product_id))} ${formatQuantity(s.quantity, productUnit(s.product_id))}，第 ${s.arrive_day} 天到货</span>`,
    )
    .join("");
  const externalProducts = Object.keys(market.external_demand || {});
  const contractOffers = store.gameState.contract_offers || [];
  const activeContracts = (company.contracts || []).filter((contract) => ["active", "partial"].includes(contract.status));
  const activeContractRows = activeContracts.map((contract) => {
    const remaining = Math.max(0, decimalNumber(contract.quantity) - decimalNumber(contract.delivered_quantity));
    return `
      <div class="contract-opportunity contract-active">
        <div class="contract-opportunity-copy">
          <strong>执行中 · ${escapeHtml(companyName(contract.buyer_id))}</strong>
          <small>${escapeHtml(productName(contract.product_id))} 已交付 ${formatQuantity(contract.delivered_quantity, productUnit(contract.product_id))}，剩余 ${formatQuantity(remaining, productUnit(contract.product_id))}</small>
          <small>第 ${contract.due_day} 天前交付 · 最低 ${Math.round(decimalNumber(contract.minimum_delivery_ratio) * 100)}% · 违约金 ${Math.round(decimalNumber(contract.penalty_rate) * 100)}%</small>
        </div>
        <select class="contract-action active-contract-action" data-contract-id="${escapeHtml(contract.contract_id)}" aria-label="处理执行中合同 ${escapeHtml(companyName(contract.buyer_id))}">
          <option value="">继续执行</option>
          <option value="cancel">取消合同</option>
        </select>
      </div>
    `;
  }).join("");

  supplyPage.innerHTML = `
    <div class="drawer-section-title">采购订单（原料到货有交付周期，在途货物不能立即投产）</div>
    <div class="dynamic-list" id="purchase-list"></div>
    <button type="button" class="btn btn-ghost btn-sm row-add" id="add-purchase">+ 添加采购</button>
    <div class="info-strip">
      <span>在途采购：${shipmentRows || "<b>无</b>"}</span>
    </div>
    <div class="drawer-section-title">销售计划（成品库存可售：<b>${formatQuantity(finishedQty, unit)}</b>）</div>
    <div class="dynamic-list" id="sales-list"></div>
    <button type="button" class="btn btn-ghost btn-sm row-add" id="add-sale">+ 添加销售</button>
    <div class="field-hint">
      内部市场卖给产业链内其他企业；外部终端仅接受：${externalProducts.map((pid) => escapeHtml(productName(pid))).join("、") || "无"}。
    </div>
    <div class="drawer-section-title">合同机会（接受后形成真实交付义务）</div>
    <div class="contract-opportunity-list" id="contract-opportunity-list">
      ${contractOffers.length ? contractOffers.map((contract) => `
        <div class="contract-opportunity">
          <div class="contract-opportunity-copy">
            <strong>${escapeHtml(companyName(contract.buyer_id))}</strong>
            <small>${escapeHtml(productName(contract.product_id))} ${formatQuantity(contract.quantity, productUnit(contract.product_id))} · ${formatMoney(contract.unit_price)}/单位</small>
            <small>第 ${contract.due_day} 天前交付 · 最低 ${Math.round(decimalNumber(contract.minimum_delivery_ratio) * 100)}% · 违约金 ${Math.round(decimalNumber(contract.penalty_rate) * 100)}%</small>
          </div>
          <select class="contract-action" data-contract-id="${escapeHtml(contract.contract_id)}" aria-label="处理合同 ${escapeHtml(companyName(contract.buyer_id))}">
            <option value="">暂不处理</option>
            <option value="accept">接受合同</option>
            <option value="reject">拒绝合同</option>
          </select>
        </div>
      `).join("") : '<div class="contract-empty">今天没有新的合同机会。</div>'}
    </div>
    <div class="drawer-section-title">执行中合同（可在本日计划中取消）</div>
    <div class="contract-opportunity-list contract-active-list">
      ${activeContractRows || '<div class="contract-empty">当前没有执行中的合同。</div>'}
    </div>
    <div class="field-hint">继续执行会在有成品时优先交付；取消后不再自动交付，已交付部分不会回滚。</div>
  `;

  const purchaseList = supplyPage.querySelector("#purchase-list");
  const salesList = supplyPage.querySelector("#sales-list");

  const addPurchaseRow = (data = {}) => {
    const row = document.createElement("div");
    row.className = "dynamic-row";
    const productOptions = inputs
      .map((pid) => `<option value="${pid}" ${data.product_id === pid ? "selected" : ""}>${escapeHtml(productName(pid))}（${productUnit(pid)}）</option>`)
      .join("");
    row.innerHTML = `
       <select class="purchase-product" aria-label="采购产品">${productOptions || '<option value="">无可采购原料</option>'}</select>
       <select class="purchase-supplier" aria-label="采购供应商"></select>
       <input class="purchase-quantity" name="purchase_quantity" type="number" inputmode="decimal" min="0" step="any" placeholder="数量" value="${data.quantity ?? ""}" aria-label="采购数量" autocomplete="off" />
       <input class="purchase-max-price" name="purchase_max_price" type="number" inputmode="decimal" min="0" step="any" placeholder="最高单价（元）" value="${data.max_price ?? ""}" aria-label="最高采购单价" autocomplete="off" />
       <button type="button" class="row-remove" title="删除" aria-label="删除采购订单">×</button>
    `;
    const productSelect = row.querySelector(".purchase-product");
    const supplierSelect = row.querySelector(".purchase-supplier");
    const refreshSuppliers = () => {
      const pid = productSelect.value;
      const options = ['<option value="">自动匹配（价低优先）</option>'].concat(
        suppliersFor(pid).map(
          (c) => `<option value="${c.company_id}" ${data.supplier_id === c.company_id ? "selected" : ""}>${escapeHtml(c.name)}</option>`,
        ),
      );
      supplierSelect.innerHTML = options.join("");
    };
    productSelect.addEventListener("change", () => {
      refreshSuppliers();
      markDirty();
    });
    refreshSuppliers();
    row.querySelector(".row-remove").addEventListener("click", () => {
      row.remove();
      markDirty();
    });
    purchaseList.appendChild(row);
    bindDirty(row);
  };

  const addSalesRow = (data = {}) => {
    const row = document.createElement("div");
    row.className = "dynamic-row sales-row";
    const sellable = [...new Set([company.primary_product_id, ...Object.keys(company.finished_inventory || {})])];
    const productOptions = sellable
      .map((pid) => `<option value="${pid}" ${data.product_id === pid ? "selected" : ""}>${escapeHtml(productName(pid))}</option>`)
      .join("");
    const canSellExternally = externalProducts.includes(company.primary_product_id);
    const defaultSegment = data.segment === "external" && canSellExternally ? "external" : "internal";
    row.innerHTML = `
       <select class="sale-product" aria-label="销售产品">${productOptions}</select>
       <select class="sale-segment" aria-label="销售市场">
         <option value="internal" ${defaultSegment === "internal" ? "selected" : ""}>产业链内部</option>
         ${canSellExternally ? `<option value="external" ${defaultSegment === "external" ? "selected" : ""}>外部终端</option>` : ""}
       </select>
       <input class="sale-quantity" name="sale_quantity" type="number" inputmode="decimal" min="0" step="any" placeholder="数量" value="${data.quantity ?? ""}" aria-label="销售数量" autocomplete="off" />
       <input class="sale-price" name="sale_price" type="number" inputmode="decimal" min="0" step="any" placeholder="报价（元）" value="${data.unit_price ?? ""}" aria-label="销售报价" autocomplete="off" />
       <button type="button" class="row-remove" title="删除" aria-label="删除销售计划">×</button>
    `;
    row.querySelector(".row-remove").addEventListener("click", () => {
      row.remove();
      markDirty();
    });
    salesList.appendChild(row);
    bindDirty(row);
  };

  supplyPage.querySelector("#add-purchase").addEventListener("click", () => {
    addPurchaseRow();
    markDirty();
  });
  supplyPage.querySelector("#add-sale").addEventListener("click", () => {
    addSalesRow();
    markDirty();
  });

  // ---------- 研发与资金 ----------
  const rdRows = (company.rd_projects || [])
    .map(
      (p) =>
        `<span>${escapeHtml(productName(p.product_id))}：进度 ${formatPercent(p.progress)}，已投入 ${formatMoneyCompact(p.spent_budget)} / ${formatMoneyCompact(p.target_budget)}，预计第 ${p.expected_completion_day} 天完成</span>`,
    )
    .join("");
  const capexRows = (company.capex_projects || [])
    .map(
      (p) =>
        `<span>新增产能 ${formatQuantity(p.capacity_increase, unit)}：进度 ${formatPercent(p.progress)}，预计第 ${p.expected_completion_day} 天完成</span>`,
    )
    .join("");

  financePage.innerHTML = `
    <div class="field-row">
      <label for="rd-budget">研发预算（元）</label>
      <input id="rd-budget" name="rd_budget" type="number" inputmode="decimal" min="0" step="any" placeholder="0" autocomplete="off" />
      <div class="field-hint">研发预算在项目完成前持续占用现金。</div>
    </div>
    <div class="info-strip"><span>研发项目：${rdRows || "<b>暂无</b>"}</span></div>
    <div class="field-row">
      <label for="capex-budget">扩产预算（元）</label>
      <input id="capex-budget" name="capex_budget" type="number" inputmode="decimal" min="0" step="any" placeholder="0" autocomplete="off" />
    </div>
    <div class="info-strip"><span>扩产项目：${capexRows || "<b>暂无</b>"}</span></div>
    <div class="field-row">
      <label for="loan-request">贷款申请（元）</label>
      <input id="loan-request" name="loan_request" type="number" inputmode="decimal" min="0" step="any" placeholder="0" autocomplete="off" />
    </div>
    <div class="field-row">
      <label for="loan-repay">贷款还款（元）</label>
      <input id="loan-repay" name="loan_repay" type="number" inputmode="decimal" min="0" step="any" placeholder="0" autocomplete="off" />
      <div class="field-hint">当前负债 ${formatMoney(company.debt)}，每日固定成本 ${formatMoneyCompact(company.fixed_cost_daily)}。</div>
    </div>
    <div class="field-row">
      <label for="cash-reserve">现金安全线（元）</label>
      <input id="cash-reserve" name="cash_reserve_target" type="number" inputmode="decimal" min="0" step="any" placeholder="0" autocomplete="off" />
      <div class="field-hint">低于安全线时系统会在日报中预警。</div>
    </div>
  `;

  bindDirty(productionPage);
  bindDirty(supplyPage);
  bindDirty(financePage);
  document.getElementById("plan-reasoning").oninput = markDirty;

  // 预填：优先使用已提交未结算的计划，其次给默认值
  const pending = store.gameState.pending_plan;
  if (pending) {
    prefillPlan(pending);
  } else {
    prefillPlan(defaultPlan(company, market, spec));
  }
  updateHint();
}

function defaultPlan(company, market, spec) {
  const marketPrice = market.product_prices?.[company.primary_product_id] || spec?.base_price || "0";
  const finishedQty = company.finished_inventory?.[company.primary_product_id] || "0";
  const externalProducts = Object.keys(market.external_demand || {});
  return {
    production_plan: [{ product_id: company.primary_product_id, quantity: String(decimalNumber(company.capacity)) }],
    purchase_orders: [],
    sales_plan: [
      {
        product_id: company.primary_product_id,
        segment: externalProducts.includes(company.primary_product_id) ? "external" : "internal",
        quantity: String(decimalNumber(finishedQty)),
        unit_price: String(decimalNumber(marketPrice)),
      },
    ],
    rd_budget: "0",
    capex_budget: "0",
    loan_request: "0",
    loan_repay: "0",
    cash_reserve_target: String(decimalNumber(company.fixed_cost_daily) * 30),
    reasoning: "",
  };
}

export function prefillPlan(plan) {
  suppressDirty = true;
  try {
  const productionPage = document.getElementById("plan-tab-production");
  const supplyPage = document.getElementById("plan-tab-supply");
  const financePage = document.getElementById("plan-tab-finance");
  if (!productionPage || !supplyPage || !financePage) return;

  const production = plan.production_plan?.[0];
  const qtyInput = productionPage.querySelector("#production-quantity");
  if (qtyInput) {
    qtyInput.value = production ? String(decimalNumber(production.quantity)) : "";
    qtyInput.dispatchEvent(new Event("input"));
  }

  (plan.purchase_orders || []).forEach((po) => {
    const addBtn = supplyPage.querySelector("#add-purchase");
    if (addBtn) {
      addBtn.click();
      const row = supplyPage.querySelector("#purchase-list").lastElementChild;
      if (row) {
        row.querySelector(".purchase-product").value = po.product_id || po.product || "";
        row.querySelector(".purchase-product").dispatchEvent(new Event("change"));
        row.querySelector(".purchase-supplier").value = po.supplier_id || "";
        row.querySelector(".purchase-quantity").value = String(decimalNumber(po.quantity));
        row.querySelector(".purchase-max-price").value = po.max_price ? String(decimalNumber(po.max_price)) : "";
      }
    }
  });

  (plan.sales_plan || []).forEach((sale) => {
    const addBtn = supplyPage.querySelector("#add-sale");
    if (addBtn) {
      addBtn.click();
      const row = supplyPage.querySelector("#sales-list").lastElementChild;
      if (row) {
        row.querySelector(".sale-product").value = sale.product_id || "";
        row.querySelector(".sale-segment").value = sale.segment || "internal";
        row.querySelector(".sale-quantity").value = String(decimalNumber(sale.quantity));
        row.querySelector(".sale-price").value = sale.unit_price ? String(decimalNumber(sale.unit_price)) : "";
      }
    }
  });

  (plan.contract_actions || []).forEach((action) => {
    const select = supplyPage.querySelector(`.contract-action[data-contract-id="${CSS.escape(action.contract_id)}"]`);
    if (select) select.value = action.action;
  });

  const setVal = (id, value) => {
    const el = financePage.querySelector(`#${id}`);
    if (el) el.value = value ? String(decimalNumber(value)) : "";
  };
  setVal("rd-budget", plan.rd_budget);
  setVal("capex-budget", plan.capex_budget);
  setVal("loan-request", plan.loan_request);
  setVal("loan-repay", plan.loan_repay);
  setVal("cash-reserve", plan.cash_reserve_target);
  document.getElementById("plan-reasoning").value = plan.reasoning || "";
  } finally {
    suppressDirty = false;
  }
}

export function readPlanFromForm() {
  const productionPage = document.getElementById("plan-tab-production");
  const supplyPage = document.getElementById("plan-tab-supply");
  const financePage = document.getElementById("plan-tab-finance");
  const company = playerCompany();

  const productionQty = productionPage.querySelector("#production-quantity")?.value || "0";
  const productionPlan =
    company && decimalNumber(productionQty) > 0
      ? [{ product_id: company.primary_product_id, quantity: productionQty }]
      : [];

  const purchaseOrders = [...supplyPage.querySelectorAll("#purchase-list .dynamic-row")]
    .map((row) => ({
      supplier_id: row.querySelector(".purchase-supplier").value,
      product_id: row.querySelector(".purchase-product").value,
      quantity: row.querySelector(".purchase-quantity").value || "0",
      max_price: row.querySelector(".purchase-max-price").value || "0",
    }))
    .filter((po) => po.product_id && decimalNumber(po.quantity) > 0);

  const salesPlan = [...supplyPage.querySelectorAll("#sales-list .dynamic-row")]
    .map((row) => ({
      product_id: row.querySelector(".sale-product").value,
      segment: row.querySelector(".sale-segment").value,
      quantity: row.querySelector(".sale-quantity").value || "0",
      unit_price: row.querySelector(".sale-price").value || "0",
    }))
    .filter((sale) => sale.product_id && decimalNumber(sale.quantity) > 0);

  const contractActions = [...supplyPage.querySelectorAll(".contract-action")]
    .map((select) => ({ action: select.value, contract_id: select.dataset.contractId }))
    .filter((action) => action.action && action.contract_id);

  const val = (id) => financePage.querySelector(`#${id}`)?.value || "0";

  return {
    production_plan: productionPlan,
    purchase_orders: purchaseOrders,
    sales_plan: salesPlan,
    contract_actions: contractActions,
    rd_budget: val("rd-budget"),
    capex_budget: val("capex-budget"),
    marketing_spend: "0",
    loan_request: val("loan-request"),
    loan_repay: val("loan-repay"),
    cash_reserve_target: val("cash-reserve"),
    reasoning: document.getElementById("plan-reasoning").value || "",
    confidence: "0.75",
  };
}

export function renderValidation(result, { submitted = false } = {}) {
  store.lastValidation = result;
  const box = document.getElementById("validation-box");
  box.classList.remove("hidden", "has-error", "has-warning", "is-ok");

  const errors = result.errors || [];
  const warnings = result.warnings || [];
  const forecast = result.forecast || {};

  let cls = "is-ok";
  let title = submitted ? "计划已提交，可以推进一天。" : "校验通过，可以提交计划。";
  if (errors.length) {
    cls = "has-error";
    title = "计划未通过校验，请修正后再提交。";
  } else if (warnings.length) {
    cls = "has-warning";
    title = submitted ? "计划已提交（有警告）。" : "校验通过，但请注意以下警告。";
  }
  box.classList.add(cls);

  const errorHtml = errors.length
    ? `<ul class="validation-errors">${errors.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}</ul>`
    : "";
  const warningHtml = warnings.length
    ? `<ul class="validation-warnings">${warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>`
    : "";
  const forecastEntries = Object.entries(FORECAST_LABELS)
    .filter(([key]) => forecast[key] !== undefined)
    .map(([key, label]) => {
      const raw = forecast[key];
      const text = key.startsWith("cash") || key === "cash_after_plan" ? formatMoneyCompact(raw) : decimalNumber(raw).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
      return `<span>${label}：<b>${text}</b></span>`;
    });
  const forecastHtml = forecastEntries.length ? `<div class="validation-forecast">${forecastEntries.join("")}</div>` : "";

  box.innerHTML = `<div class="validation-title">${escapeHtml(title)}</div>${errorHtml}${warningHtml}${forecastHtml}`;
}

export function clearValidation() {
  store.lastValidation = null;
  const box = document.getElementById("validation-box");
  box.classList.add("hidden");
  box.innerHTML = "";
}
