const BUILDING_LAYOUT = {
  UPSTREAM_A: { x: 15, y: 27, type: "upstream", zone: "硅片材料区", size: "medium", plot: "plot-a" },
  UPSTREAM_B: { x: 31, y: 22, type: "upstream", zone: "设备制造区", size: "large", plot: "plot-b" },
  UPSTREAM_C: { x: 22, y: 48, type: "upstream", zone: "特气与光刻胶区", size: "small", plot: "plot-c" },
  MID_A: { x: 47, y: 38, type: "midstream", zone: "先进晶圆主厂", size: "large", plot: "plot-d" },
  MID_B: { x: 57, y: 57, type: "midstream", zone: "特色工艺园区", size: "medium", plot: "plot-e" },
  MID_C: { x: 69, y: 31, type: "midstream", zone: "芯片设计中心", size: "medium", plot: "plot-f" },
  DOWN_A: { x: 76, y: 61, type: "downstream", zone: "先进封装区", size: "medium", plot: "plot-g" },
  DOWN_B: { x: 64, y: 78, type: "downstream", zone: "量产封测区", size: "small", plot: "plot-h" },
  DOWN_C: { x: 86, y: 76, type: "downstream", zone: "分销与模组区", size: "medium", plot: "plot-i" },
};

const TRADE_LIMIT = 10;

export function createNetworkChart(element, onClick) {
  return {
    render(state, options = {}) {
      const selectedCompanyId = options.selectedCompanyId;
      const companyEvents = options.companyEvents || {};
      const products = options.products || [];
      const unitOf = (productId) => products.find((p) => p.product_id === productId)?.quantity_unit || "个";
      element.innerHTML = "";

      const scene = document.createElement("div");
      scene.className = "town-scene-inner";
      scene.innerHTML = renderSceneDecorations(state);

      const buildingsLayer = document.createElement("div");
      buildingsLayer.className = "buildings-layer";

      state.companies.forEach((company) => {
        const layout = BUILDING_LAYOUT[company.company_id];
        if (!layout) return;

        const classes = [
          "company-building",
          `building-${layout.type}`,
          `building-${layout.size}`,
          `strategy-${company.strategy}`,
          selectedCompanyId === company.company_id ? "selected" : "",
          company.player_controlled ? "player" : "",
          company.status === "bankrupt" ? "bankrupt" : "",
        ].join(" ");

        const building = document.createElement("button");
        building.type = "button";
        building.className = classes;
        building.style.left = `${layout.x}%`;
        building.style.top = `${layout.y}%`;
        building.dataset.companyId = company.company_id;
        building.setAttribute("aria-label", `${company.name}，${company.status === "bankrupt" ? "已破产" : company.status === "distressed" ? "经营预警" : "运行中"}`);
        building.innerHTML = renderBuilding(company, layout, companyEvents[company.company_id], unitOf);
        building.addEventListener("click", () => onClick?.({ company }));
        buildingsLayer.appendChild(building);
      });

      scene.appendChild(buildingsLayer);
      scene.appendChild(renderTradeLayer(state.transactions));
      element.appendChild(scene);
    },
    resize() {},
  };
}

function renderSceneDecorations(state) {
  const terminalDemand = state.market?.external_demand?.packaged_chip || state.market?.chip_demand || 0;
  return `
    <div class="district-platform district-platform-upstream"></div>
    <div class="district-platform district-platform-midstream"></div>
    <div class="district-platform district-platform-downstream"></div>

    <div class="district-sign district-upstream">上游材料与设备园</div>
    <div class="district-sign district-midstream">中游晶圆制造园</div>
    <div class="district-sign district-downstream">下游封测与物流园</div>

    <div class="lane lane-upstream"></div>
    <div class="lane lane-midstream"></div>
    <div class="lane lane-downstream"></div>
    <div class="lane lane-link-a"></div>
    <div class="lane lane-link-b"></div>
    <div class="lane lane-link-c"></div>

    <div class="pond pond-a"></div>
    <div class="greenbelt greenbelt-a"></div>
    <div class="greenbelt greenbelt-b"></div>

    <div class="tree-cluster trees-a"></div>
    <div class="tree-cluster trees-b"></div>
    <div class="tree-cluster trees-c"></div>

    <div class="crate-stack crates-a"></div>
    <div class="crate-stack crates-b"></div>
    <div class="crate-stack crates-c"></div>

    <div class="truck truck-a"></div>
    <div class="truck truck-b"></div>

    <div class="lamp-post lamp-a"></div>
    <div class="lamp-post lamp-b"></div>
    <div class="lamp-post lamp-c"></div>

    <div class="demand-terminal">
      <span class="terminal-kicker">EXTERNAL MARKET</span>
      <strong>终端需求港</strong>
      <small>${compact(terminalDemand)} 颗 / 日</small>
    </div>
  `;
}

function renderBuilding(company, layout, event, unitOf) {
  const eventBubble = event
    ? `
      <div class="event-bubble">
        <strong>${escapeText(event.title)}</strong>
        <span>${escapeText(event.description)}</span>
      </div>
    `
    : "";

  const playerFlag = company.player_controlled ? '<span class="player-flag">我的企业</span>' : "";
  const unit = unitOf(company.primary_product_id);
  const signalCls = company.status === "bankrupt" ? "bankrupt" : company.status === "distressed" ? "distressed" : "";

  return `
    ${eventBubble}
    ${playerFlag}
    <span class="campus-pad ${layout.plot}"></span>
    <span class="campus-lane"></span>
    <span class="building-shadow"></span>
    <span class="building-base"></span>
    <span class="building-body"></span>
    <span class="building-wing"></span>
    <span class="building-roof"></span>
    <span class="building-roof building-roof-secondary"></span>
    <span class="building-tower"></span>
    <span class="building-warehouse"></span>
    <span class="building-signal ${signalCls}"></span>
    <span class="building-smoke"></span>
    <span class="building-windows"></span>
    <span class="building-nameplate">
      <strong>${escapeText(company.name)}</strong>
      <small>${layout.zone}</small>
    </span>
    <span class="building-badges">
      <span>份额 ${percent(company.market_share)}</span>
      <span>积压 ${compact(company.order_backlog)}${unit}</span>
    </span>
  `;
}

function renderTradeLayer(transactions) {
  const layer = document.createElement("div");
  layer.className = "trade-layer";
  (transactions || []).slice(0, TRADE_LIMIT).forEach((transaction, index) => {
    const source = BUILDING_LAYOUT[transaction.seller_id];
    const target = BUILDING_LAYOUT[transaction.buyer_id];
    if (!source || !target) return;

    const x1 = source.x + 2;
    const y1 = source.y + 10;
    const x2 = target.x + 2;
    const y2 = target.y + 10;
    const dx = x2 - x1;
    const dy = y2 - y1;
    const length = Math.sqrt(dx * dx + dy * dy);
    const angle = (Math.atan2(dy, dx) * 180) / Math.PI;

    const flow = document.createElement("div");
    flow.className = "trade-flow";
    flow.style.left = `${x1}%`;
    flow.style.top = `${y1}%`;
    flow.style.width = `${length}%`;
    flow.style.transform = `rotate(${angle}deg)`;
    flow.style.animationDelay = `${index * 0.25}s`;
    layer.appendChild(flow);
  });
  return layer;
}

function percent(value) {
  return `${Math.round(Number(value || 0) * 100)}%`;
}

function compact(value) {
  const num = Number(value || 0);
  if (Math.abs(num) >= 1e8) return `${(num / 1e8).toFixed(1)}亿`;
  if (Math.abs(num) >= 1e4) return `${(num / 1e4).toFixed(0)}万`;
  return num.toLocaleString("zh-CN", { maximumFractionDigits: 0 });
}

function escapeText(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}
