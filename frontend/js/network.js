const BUILDING_LAYOUT = {
  UPSTREAM_A: { x: 14, y: 18, type: "upstream", zone: "硅片材料区", size: "medium", plot: "plot-a" },
  UPSTREAM_B: { x: 28, y: 14, type: "upstream", zone: "设备制造区", size: "large", plot: "plot-b" },
  UPSTREAM_C: { x: 20, y: 34, type: "upstream", zone: "特气与光刻胶区", size: "small", plot: "plot-c" },
  MID_A: { x: 47, y: 28, type: "midstream", zone: "先进晶圆主厂", size: "large", plot: "plot-d" },
  MID_B: { x: 58, y: 43, type: "midstream", zone: "特色工艺园区", size: "medium", plot: "plot-e" },
  MID_C: { x: 67, y: 24, type: "midstream", zone: "芯片设计中心", size: "medium", plot: "plot-f" },
  DOWN_A: { x: 74, y: 58, type: "downstream", zone: "先进封装区", size: "medium", plot: "plot-g" },
  DOWN_B: { x: 64, y: 72, type: "downstream", zone: "量产封测区", size: "small", plot: "plot-h" },
  DOWN_C: { x: 84, y: 70, type: "downstream", zone: "分销与模组区", size: "medium", plot: "plot-i" },
};

const TRADE_LIMIT = 10;

export function createNetworkChart(element, onClick) {
  return {
    render(state, options = {}) {
      const selectedCompanyId = options.selectedCompanyId;
      const companyEvents = options.companyEvents || {};
      element.innerHTML = "";

      const scene = document.createElement("div");
      scene.className = "town-scene-inner";
      scene.innerHTML = renderSceneDecorations();

      const buildingsLayer = document.createElement("div");
      buildingsLayer.className = "buildings-layer";

      state.companies.forEach((company) => {
        const layout = BUILDING_LAYOUT[company.company_id];
        if (!layout) return;

        const building = document.createElement("button");
        building.type = "button";
        building.className = `company-building building-${layout.type} building-${layout.size}${selectedCompanyId === company.company_id ? " selected" : ""}`;
        building.style.left = `${layout.x}%`;
        building.style.top = `${layout.y}%`;
        building.dataset.companyId = company.company_id;
        building.innerHTML = renderBuilding(company, layout, companyEvents[company.company_id]);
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

function renderSceneDecorations() {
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
  `;
}

function renderBuilding(company, layout, event) {
  const eventBubble = event
    ? `
      <div class="event-bubble">
        <strong>${event.title}</strong>
        <span>${event.description}</span>
      </div>
    `
    : "";

  return `
    ${eventBubble}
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
    <span class="building-signal"></span>
    <span class="building-smoke"></span>
    <span class="building-windows"></span>
    <span class="building-nameplate">
      <strong>${company.name}</strong>
      <small>${layout.zone}</small>
    </span>
    <span class="building-badges">
      <span>份额 ${percent(company.market_share)}</span>
      <span>订单 ${company.order_backlog}</span>
    </span>
  `;
}

function renderTradeLayer(transactions) {
  const layer = document.createElement("div");
  layer.className = "trade-layer";
  transactions.slice(0, TRADE_LIMIT).forEach((transaction, index) => {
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
    const angle = Math.atan2(dy, dx) * (180 / Math.PI);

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
