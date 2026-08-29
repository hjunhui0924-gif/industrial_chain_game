import { store, playerCompany, productName, productUnit, productById, companyName } from "./store.js";
import {
  decimalNumber,
  formatMoney,
  formatMoneyCompact,
  formatQuantity,
  formatQuantityCompact,
  formatPercent,
  formatSignedMoney,
  tierLabel,
  strategyLabel,
  statusLabel,
  escapeHtml,
} from "./format.js";

function metricCard(label, value, sub = "", cls = "") {
  return `
    <div class="metric">
      <div class="metric-label">${escapeHtml(label)}</div>
      <div class="metric-value ${cls}" title="${escapeHtml(String(value))}">${value}</div>
      ${sub ? `<div class="metric-sub">${escapeHtml(sub)}</div>` : ""}
    </div>
  `;
}

function quantityMapRows(values, empty = "无") {
  const entries = Object.entries(values || {}).filter(([, value]) => decimalNumber(value) !== 0);
  if (!entries.length) return `<span class="settlement-empty">${empty}</span>`;
  return entries
    .map(([productId, quantity]) => `<span>${escapeHtml(productName(productId))} <b>${formatQuantityCompact(quantity, productUnit(productId))}</b></span>`)
    .join("");
}

function renderSettlementSummary(settlement) {
  if (!settlement) return "";
  const cashRows = (settlement.cash_flow || []).length
    ? settlement.cash_flow
        .map((entry) => {
          const amount = decimalNumber(entry.amount);
          return `<div class="settlement-cash-row"><span>${escapeHtml(entry.category)}<small>${escapeHtml(entry.description || "")}</small></span><b class="${amount >= 0 ? "in" : "out"}">${formatSignedMoney(amount)}</b></div>`;
        })
        .join("")
    : '<div class="settlement-empty">本日没有现金流明细。</div>';
  const reconciliationError = decimalNumber(settlement.reconciliation?.cash_balance_error);
  const reconciliation = Math.abs(reconciliationError) < 0.01
    ? '<span class="settlement-reconciled">现金已对账</span>'
    : `<span class="settlement-unreconciled">现金差额 ${formatSignedMoney(reconciliationError)}</span>`;
  const aiRows = (settlement.ai_reactions || [])
    .slice(0, 4)
    .map((reaction) => `
      <div class="settlement-ai-row">
        <div class="settlement-ai-head"><b>${escapeHtml(reaction.company_name || reaction.company_id)}</b><small>${escapeHtml(reaction.strategy || "AI")}</small></div>
        <div class="settlement-ai-actions">${(reaction.actions || []).map((action) => `<span>${escapeHtml(action)}</span>`).join("")}</div>
        <p>${escapeHtml(reaction.reasoning || "暂无决策说明")}</p>
      </div>
    `)
    .join("");
  return `
    <div class="settlement-summary" aria-label="结构化结算摘要">
      <section class="settlement-card settlement-cash-card">
        <div class="settlement-card-head"><h3>现金流桥</h3>${reconciliation}</div>
        <div class="settlement-cash-total"><span>期初 ${formatMoneyCompact(settlement.opening_cash)}</span><strong>${formatSignedMoney(settlement.cash_change)}</strong><span>期末 ${formatMoneyCompact(settlement.closing_cash)}</span></div>
        <div class="settlement-cash-list">${cashRows}</div>
      </section>
      <section class="settlement-card">
        <div class="settlement-card-head"><h3>库存流转</h3><small>按产品核对</small></div>
        <div class="settlement-flow-grid">
          <div><span>期初成品</span><div>${quantityMapRows(settlement.opening_finished_inventory)}</div></div>
          <div><span>生产完成</span><div>${quantityMapRows(settlement.production_completed)}</div></div>
          <div><span>当日销售</span><div>${quantityMapRows(settlement.sales)}</div></div>
          <div><span>期末成品</span><div>${quantityMapRows(settlement.closing_finished_inventory)}</div></div>
        </div>
        <div class="settlement-input-flow"><span>投入品到货</span><div>${quantityMapRows(settlement.input_arrivals)}</div><span>投入品消耗</span><div>${quantityMapRows(settlement.input_consumed)}</div></div>
        <div class="settlement-contract-flow"><span>合同交付</span><div>${quantityMapRows(settlement.contract_delivered)}</div><span>合同缺口</span><div>${quantityMapRows(settlement.contract_breaches)}</div>${decimalNumber(settlement.contract_penalty) > 0 ? `<span>违约金</span><div class="settlement-contract-penalty">${formatMoneyCompact(settlement.contract_penalty)}</div>` : ""}</div>
      </section>
      <section class="settlement-card settlement-ai-card">
        <div class="settlement-card-head"><h3>AI 竞争反应</h3><small>本日公开动作</small></div>
        <div class="settlement-ai-list">${aiRows || '<div class="settlement-empty">本日没有可展示的 AI 动作。</div>'}</div>
      </section>
    </div>
  `;
}

function quarterMetric(label, value) {
  return `<div class="quarter-metric"><span>${escapeHtml(label)}</span><b>${escapeHtml(String(value))}</b></div>`;
}

function objectiveValue(objective) {
  const current = decimalNumber(objective.current);
  if (objective.unit === "比例") return formatPercent(current);
  if (objective.unit === "元") return formatMoneyCompact(objective.current);
  if (objective.unit === "天") return `${Math.round(current)} 天`;
  return `${formatQuantityCompact(current, objective.unit || "项")}`;
}

export function renderQuarterResult(result) {
  const el = document.getElementById("quarter-result");
  if (!el) return;
  if (!result) {
    el.classList.add("hidden");
    el.innerHTML = "";
    return;
  }
  el.classList.remove("hidden");
  const isBankrupt = result.status === "bankrupt";
  const title = isBankrupt ? "季度提前结束：企业破产" : result.status === "victory" ? "季度完成：经营成功" : "季度完成：目标未全部达成";
  const subtitle = isBankrupt ? "现金链或到期义务未能维持，下面是这局最重要的复盘信息。" : "90 天经营周期已经结束，下面是你的目标完成情况。";
  const objectiveRows = (result.objectives || [])
    .map((objective) => `
      <div class="quarter-objective ${objective.completed ? "completed" : "incomplete"}">
        <div class="quarter-objective-head"><span>${objective.completed ? "✓" : "○"} ${escapeHtml(objective.name)}</span><b>${objectiveValue(objective)}</b></div>
        <div class="quarter-progress"><i style="width:${Math.round(decimalNumber(objective.progress) * 100)}%"></i></div>
        <small>${escapeHtml(objective.description || "")}</small>
      </div>
    `)
    .join("");
  const metrics = result.metrics || {};
  const decisions = (result.key_decisions || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>暂无关键决策记录。</li>";
  const risks = (result.key_risks || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>暂无额外风险记录。</li>";
  el.innerHTML = `
    <div class="quarter-result-head">
      <div><p class="eyebrow">QUARTER REVIEW</p><h2>${title}</h2><p>${subtitle}</p></div>
      <div class="quarter-score"><span>季度评分</span><strong>${result.score}</strong><small>/ 100</small></div>
    </div>
    <div class="quarter-metrics">
      ${quarterMetric("累计收入", formatMoneyCompact(metrics.cumulative_revenue))}
      ${quarterMetric("累计利润", formatMoneyCompact(metrics.cumulative_profit))}
      ${quarterMetric("期末现金", formatMoneyCompact(metrics.closing_cash))}
      ${quarterMetric("期末负债", formatMoneyCompact(metrics.closing_debt))}
      ${quarterMetric("合同履约", formatPercent(metrics.average_contract_fulfillment))}
      ${quarterMetric("市场份额", formatPercent(metrics.market_share))}
    </div>
    <div class="quarter-objectives"><h3>目标完成情况</h3>${objectiveRows}</div>
    <div class="quarter-review-columns">
      <div><h3>做得好的地方</h3><ul>${decisions}</ul></div>
      <div><h3>下季度要注意</h3><ul>${risks}</ul></div>
    </div>
  `;
}

export function renderMarketSummary() {
  const el = document.getElementById("market-summary");
  const market = store.gameState?.market;
  const player = playerCompany();
  if (!market) {
    el.innerHTML = [
      metricCard("主产品价格", "-"),
      metricCard("终端需求", "-"),
      metricCard("市场信号", "-"),
    ].join("");
    return;
  }
  const trend = decimalNumber(market.chip_demand_trend);
  const trendCls = trend > 0 ? "up" : trend < 0 ? "down" : "";
  const trendText = trend > 0 ? `+${(trend * 100).toFixed(1)}%` : `${(trend * 100).toFixed(1)}%`;
  const primaryProduct = productById(player?.primary_product_id);
  const primaryProductId = player?.primary_product_id || "chip_28nm";
  const primaryPrice = market.product_prices?.[primaryProductId] || market.chip_spot_price;
  const primaryLabel = primaryProduct ? `${primaryProduct.name}价格` : "主产品价格";
  el.innerHTML = [
    metricCard(primaryLabel, formatMoney(primaryPrice), `芯片基准价 ${formatMoney(market.chip_spot_price)}`),
    metricCard("终端需求", formatQuantityCompact(market.chip_demand, "颗"), `趋势 ${trendText}`, trendCls),
    metricCard("产业环境", `${formatPercent(market.policy_support_level)} 政策`, `技术限制 ${formatPercent(market.tech_restriction_level)}`),
  ].join("");
}

export function renderPlayerHeader() {
  const el = document.getElementById("player-header");
  const company = playerCompany();
  if (!company) {
    el.innerHTML = '<div class="player-header-empty">点击「新建游戏」选择一家企业开始经营。</div>';
    return;
  }
  const product = productById(company.primary_product_id);
  const bankruptcyNote =
    company.status === "bankrupt"
      ? `<div class="bankruptcy-note">破产原因：${escapeHtml(company.bankruptcy_reason || "资金链断裂")}</div>`
      : "";
  el.innerHTML = `
    <div class="player-title">
      <h2>${escapeHtml(company.name)}</h2>
      <span class="tag status-${company.status}">${statusLabel(company.status)}</span>
    </div>
    <div class="player-tags">
      <span class="tag">${tierLabel(company.tier)}</span>
      <span class="tag">${strategyLabel(company.strategy)}</span>
      <span class="tag">主产品：${escapeHtml(product?.name || company.primary_product_id)}</span>
      <span class="tag">信用评级 ${formatPercent(company.credit_rating)}</span>
    </div>
    ${bankruptcyNote}
  `;
}

export function renderPlayerMetrics() {
  const el = document.getElementById("player-metrics");
  const company = playerCompany();
  if (!company) {
    el.innerHTML = "";
    return;
  }
  const finishedQty = company.finished_inventory?.[company.primary_product_id] || "0";
  const runway = decimalNumber(company.cash_runway);
  const runwayCls = runway < 30 ? "up" : "";
  el.innerHTML = [
    metricCard("现金", formatMoneyCompact(company.cash), formatMoney(company.cash)),
    metricCard("现金跑道", `${runway.toLocaleString("zh-CN", { maximumFractionDigits: 0 })} 天`, "", runwayCls),
    metricCard("成品库存", formatQuantityCompact(finishedQty, productUnit(company.primary_product_id)), `良率 ${formatPercent(company.yield_rate)}`),
    metricCard("订单积压", formatQuantityCompact(company.order_backlog, productUnit(company.primary_product_id)), `产能 ${formatQuantityCompact(company.capacity, productUnit(company.primary_product_id))}/天`),
  ].join("");
}

/** 推进一天后的结算反馈 */
export function renderDayResult(prevState, newState) {
  const el = document.getElementById("day-result");
  if (!newState) {
    el.classList.add("hidden");
    el.innerHTML = "";
    return;
  }
  el.classList.remove("hidden");

  const player = newState.companies.find((c) => c.company_id === newState.player_company_id);
  const warnings = newState.warnings || [];
  const playerWarnings = player ? warnings.filter((warning) => warning.includes(player.name) || warning.includes(newState.player_company_id)) : [];
  const visibleWarnings = [...new Set([...playerWarnings, ...warnings])].slice(0, 4);
  const hiddenWarningCount = Math.max(0, warnings.length - visibleWarnings.length);
  const warningHtml = visibleWarnings.length
    ? `<div class="result-warnings">${visibleWarnings.map((w) => `<div class="result-warning"><span class="warning-mark" aria-hidden="true">!</span>${escapeHtml(w)}</div>`).join("")}${hiddenWarningCount ? `<div class="result-warning-summary">另有 ${hiddenWarningCount} 条产业链提示已折叠显示。</div>` : ""}</div>`
    : "";

  const prevPlayer = prevState?.companies.find((c) => c.company_id === newState.player_company_id);
  const unit = player ? productUnit(player.primary_product_id) : "个";

  const gridItems = [];
  if (player && prevPlayer) {
    const cashDiff = decimalNumber(player.cash) - decimalNumber(prevPlayer.cash);
    const finished = decimalNumber(player.finished_inventory?.[player.primary_product_id]);
    const prevFinished = decimalNumber(prevPlayer.finished_inventory?.[player.primary_product_id]);
    gridItems.push(`<span>现金变化：<b>${formatSignedMoney(cashDiff)}</b></span>`);
    gridItems.push(`<span>库存变化：<b>${(finished - prevFinished).toLocaleString("zh-CN", { maximumFractionDigits: 2, signDisplay: "always" })} ${unit}</b></span>`);
    gridItems.push(`<span>订单积压：<b>${formatQuantityCompact(player.order_backlog, unit)}</b></span>`);
    gridItems.push(`<span>状态：<b>${statusLabel(player.status)}</b></span>`);
  }
  if (player?.production_queue?.length) {
    gridItems.push(
      `<span>在产队列：<b>${player.production_queue.map((b) => `${formatQuantityCompact(b.planned_quantity, productUnit(b.product_id))}（第${b.completion_day}天）`).join("、")}</b></span>`,
    );
  }
  if (player?.inbound_shipments?.filter((s) => s.status === "in_transit").length) {
    const transit = player.inbound_shipments.filter((s) => s.status === "in_transit");
    gridItems.push(
      `<span>在途采购：<b>${transit.map((s) => `${productName(s.product_id)} ${formatQuantityCompact(s.quantity, productUnit(s.product_id))}（第${s.arrive_day}天到）`).join("、")}</b></span>`,
    );
  }
  if (player && prevPlayer) {
    const sold = (newState.transactions || []).filter((tx) => tx.seller_id === newState.player_company_id);
    const bought = (newState.transactions || []).filter((tx) => tx.buyer_id === newState.player_company_id);
    const soldQty = sold.reduce((sum, tx) => sum + decimalNumber(tx.quantity), 0);
    const boughtQty = bought.reduce((sum, tx) => sum + decimalNumber(tx.quantity), 0);
    if (soldQty > 0) gridItems.push(`<span>当日售出：<b>${formatQuantityCompact(soldQty, unit)}</b></span>`);
    if (boughtQty > 0) gridItems.push(`<span>当日采购到付：<b>${formatQuantityCompact(boughtQty, unit)}</b></span>`);
    const finished = decimalNumber(player.finished_inventory?.[player.primary_product_id]);
    if (soldQty > 0 || finished > 0) gridItems.push(`<span>剩余可售库存：<b>${formatQuantityCompact(finished, unit)}</b></span>`);
  }

  const txList = (newState.transactions || [])
    .slice(0, 12)
    .map(
      (tx) => `
      <div class="tx-item">
        <span><b>${escapeHtml(companyName(tx.seller_id))}</b> → <b>${escapeHtml(companyName(tx.buyer_id))}</b>
        · ${escapeHtml(productName(tx.product_type))} ${formatQuantityCompact(tx.quantity, productUnit(tx.product_type))} @ ${formatMoney(tx.unit_price)}</span>
        <span>${formatMoneyCompact(tx.total_value)}</span>
      </div>`,
    )
    .join("");

  el.innerHTML = `
    <h2>第 ${newState.current_day} 天结算结果</h2>
    <p class="result-report">${escapeHtml(newState.daily_report || "")}</p>
    ${renderSettlementSummary(newState.settlement)}
    ${warningHtml}
    <div class="result-grid">${gridItems.join("")}</div>
    ${txList ? `<div class="drawer-section-title">当日成交</div><div class="tx-list">${txList}</div>` : ""}
  `;
}

export function renderDecisions() {
  const el = document.getElementById("decisions-list");
  const aiDecisions = store.decisions.filter((d) => d.company_id !== store.gameState?.player_company_id);
  if (!aiDecisions.length) {
    el.innerHTML = '<div class="panel-empty">暂无 AI 决策记录，推进一天后再看。</div>';
    return;
  }
  el.innerHTML = aiDecisions
    .map((d) => {
      const intent = d.intent || {};
      const bits = [];
      const production = Array.isArray(intent.production_plan) ? intent.production_plan : [];
      const sales = Array.isArray(intent.sales_plan) ? intent.sales_plan : [];
      production.forEach((p) => {
        if (decimalNumber(p.quantity) > 0) {
          bits.push(`计划产量 ${formatQuantityCompact(p.quantity, productUnit(p.product_id))}`);
        }
      });
      sales.forEach((s) => {
        if (decimalNumber(s.quantity) > 0) {
          bits.push(`销售 ${formatQuantityCompact(s.quantity, productUnit(s.product_id))} @ ${formatMoney(s.unit_price)}`);
        }
      });
      const purchases = Array.isArray(intent.purchase_orders) ? intent.purchase_orders : [];
      if (purchases.length) {
        bits.push(`采购 ${purchases.length} 笔`);
      }
      if (decimalNumber(intent.rd_budget) > 0) bits.push(`研发 ${formatMoneyCompact(intent.rd_budget)}`);
      if (decimalNumber(intent.capex_budget) > 0) bits.push(`扩产 ${formatMoneyCompact(intent.capex_budget)}`);
      return `
        <div class="decision-item">
          <div class="decision-head">
            <span>${escapeHtml(companyName(d.company_id))}</span>
            <small>第 ${d.day} 天 · 置信度 ${formatPercent(d.confidence)}</small>
          </div>
          <div class="decision-reason">${escapeHtml(d.reasoning || "无理由说明")}</div>
          ${bits.length ? `<div class="decision-intent">${bits.join(" · ")}</div>` : ""}
        </div>
      `;
    })
    .join("");
}

export function renderLedger() {
  const el = document.getElementById("ledger-table");
  const entries = store.ledger?.entries || [];
  if (!entries.length) {
    el.innerHTML = '<div class="panel-empty">暂无现金流记录，推进一天后再看。</div>';
    return;
  }
  const rows = [...entries]
    .sort((a, b) => b.day - a.day)
    .map((entry) => {
      const amount = decimalNumber(entry.amount);
      const cls = amount >= 0 ? "in" : "out";
      return `
        <tr>
          <td>第 ${entry.day} 天</td>
          <td>${escapeHtml(entry.category)}</td>
          <td class="ledger-amount ${cls}">${formatSignedMoney(amount)}</td>
          <td>${formatMoneyCompact(entry.cash_after)}</td>
          <td>${escapeHtml(entry.description || "")}</td>
        </tr>
      `;
    })
    .join("");
  el.innerHTML = `
    <table>
      <thead>
        <tr><th>日期</th><th>类别</th><th>金额</th><th>结余</th><th>说明</th></tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

export function renderEvents() {
  const el = document.getElementById("event-log");
  const events = store.gameState?.events || [];
  el.innerHTML = events.length
    ? events
        .map(
          (event) => `
          <li>
            <strong>${escapeHtml(event.title)}</strong>
            <div>${escapeHtml(event.description)}</div>
            <small>${event.affected_companies?.length ? `影响公司：${event.affected_companies.map((id) => escapeHtml(companyName(id))).join("、")}` : "影响范围：市场整体"}</small>
          </li>
        `,
        )
        .join("")
    : '<li><div>今日暂无事件。</div></li>';
}

export function renderSaves() {
  const el = document.getElementById("save-list");
  el.innerHTML = store.saves.length
    ? store.saves
        .map(
          (save) => `
          <li class="save-item">
            <div class="save-item-main">
              <strong>${escapeHtml(save.save_name)}</strong>
              <small>第 ${save.day} 天 · ${escapeHtml(save.saved_at || "")} · 现货价 ${escapeHtml(save.chip_price)}</small>
            </div>
            <div class="save-item-actions">
              <button class="btn btn-ghost btn-sm" data-action="load" data-slot-id="${save.slot_id}">读取</button>
              <button class="btn btn-ghost btn-sm btn-danger" data-action="delete" data-slot-id="${save.slot_id}">删除</button>
            </div>
          </li>
        `,
        )
        .join("")
    : '<li class="save-item-empty">暂无存档</li>';
}

export function renderCompanyDrawer(company) {
  const el = document.getElementById("company-detail");
  if (!company) {
    el.textContent = "点击园区建筑查看公司详情。";
    return;
  }
  const unit = productUnit(company.primary_product_id);
  const finished = Object.entries(company.finished_inventory || {})
    .map(([pid, qty]) => `<li>${escapeHtml(productName(pid))}：${formatQuantity(qty, productUnit(pid))}</li>`)
    .join("");
  const inputs = Object.entries(company.input_inventory || {})
    .map(([pid, qty]) => `<li>${escapeHtml(productName(pid))}：${formatQuantity(qty, productUnit(pid))}</li>`)
    .join("");
  const queue = (company.production_queue || [])
    .map((b) => `<li>${escapeHtml(productName(b.product_id))} ${formatQuantityCompact(b.planned_quantity, productUnit(b.product_id))}，第 ${b.completion_day} 天完成</li>`)
    .join("");
  const playerTag = company.player_controlled ? '<span class="tag status-running">玩家企业</span>' : "";
  el.innerHTML = `
    <div class="company-card">
      <div>
        <strong>${escapeHtml(company.name)}</strong>
        <div class="player-tags" style="margin-top:6px">
          <span class="tag">${tierLabel(company.tier)}</span>
          <span class="tag">${strategyLabel(company.strategy)}</span>
          <span class="tag status-${company.status}">${statusLabel(company.status)}</span>
          ${playerTag}
        </div>
      </div>
      <div class="detail-grid">
        <div>现金<b>${formatMoneyCompact(company.cash)}</b></div>
        <div>负债<b>${formatMoneyCompact(company.debt)}</b></div>
        <div>产能<b>${formatQuantityCompact(company.capacity, unit)}</b></div>
        <div>开工率<b>${formatPercent(company.capacity_utilization)}</b></div>
        <div>市场份额<b>${formatPercent(company.market_share)}</b></div>
        <div>订单积压<b>${formatQuantityCompact(company.order_backlog, unit)}</b></div>
        <div>技术等级<b>${company.tech_level}</b></div>
        <div>信用评级<b>${formatPercent(company.credit_rating)}</b></div>
      </div>
      <div class="drawer-section-title">成品库存</div>
      <ul class="mini-list">${finished || "<li>无</li>"}</ul>
      <div class="drawer-section-title">投入品库存</div>
      <ul class="mini-list">${inputs || "<li>无</li>"}</ul>
      <div class="drawer-section-title">在产队列</div>
      <ul class="mini-list">${queue || "<li>空</li>"}</ul>
      ${company.last_plan_summary ? `<div class="drawer-section-title">上日计划</div><ul class="mini-list"><li>${escapeHtml(company.last_plan_summary)}</li></ul>` : ""}
    </div>
  `;
}
