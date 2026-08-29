# 电子产业链游戏前端开发说明

> 本文档面向负责前端实现的 Agent。后端接口以当前仓库代码为准，前端不要根据旧版地图 Demo 自行猜测经营流程。

> 当前实现状态：沉浸式地图主场景版本已落地。本文档既是实现说明，也是后续迭代和验收的契约。

> 当前产品开发基线：玩家创建企业名称、企业模板、90 天目标、结构化结算、合同履约和季度结局页面均已接入；后续工作以真实玩家试玩、合同策略反馈和数值平衡为主。首次访问不会无提示自动打开数据库中的最近一局。

## 0. 当前改版方向（2026-08-26）

前端采用“沉浸式产业园区 HUD”呈现，而不是数据看板与地图并排：

- 地图是主场景，占据绝大多数视觉空间；
- 顶部只常驻少量关键指标：日期、经营状态、现金、现金跑道、主产品价格、成品库存和订单积压；
- 顶部同时显示季度进度，例如 `季度 1 / 90`；现金跑道是财务指标，不等于场景剩余天数；
- 新建 Demo 游戏的初始现金跑道约为一个季度（90 天）；现金跑道按正常开工成本、固定成本和利息估算，不把超大的闲置现金误显示成数万天；
- 经营计划默认收起，点击“经营计划”后从右侧打开；
- 点击地图企业打开详情抽屉；
- AI 决策、现金流、趋势、事件和存档放入底部抽屉；
- 重要状态通过建筑颜色、生产队列、物流线和事件标记在地图中表达；
- 不使用外部图片热链。企业建筑使用本地化的 Kenney CC0 工业 GLB，地图环境使用本地化的 Kenney 等距 PNG/Three.js 几何体；实时状态仍由 Three.js 场景和可访问 DOM 层绑定。

### 0.1 技术栈

| 层 | 技术 | 约束 |
|---|---|---|
| 页面 | HTML5 语义结构 | 保持单页入口，使用 `button`/`dialog` 语义 |
| 游戏地图 | Three.js 0.185.1 CANVAS + OrthographicCamera + GLTFLoader | 只负责地图、建筑、道路、交易线和点击热区；不复制后端结算规则 |
| 构建 | Vite 6 + TypeScript 5.x | `frontend/src/main.ts` 为入口，产物输出到 `frontend/dist` |
| 页面交互 | 原生 JavaScript ES Modules | HUD、表单、抽屉和弹窗保持 DOM 实现，不引入 React/Vue/状态管理框架 |
| 样式 | 原生 CSS、Grid、Flex、CSS Variables | 适配 375/768/1024/1440px，支持 reduced motion |
| 数据图表 | 本地 ECharts 6.1 | 只用于趋势等次级信息，避免 CDN 阻塞页面启动，图表按需初始化/刷新 |
| 实时更新 | WebSocket | 只接收后端状态通知，经营计划仍走 REST |
| 后端 | FastAPI REST | 使用当前文档第 4 节接口，不在前端复制结算规则 |

设计系统源文件：[`design-system/default/MASTER.md`](./design-system/default/MASTER.md)。本次实现以“地图主场景 + 轻量 HUD + 按需浮层”为唯一页面层级，后续不要重新引入固定右侧数据看板。

### 0.2 设计系统

- 背景：深夜蓝黑 `#0b1020`，避免纯黑；
- 面板：`#151f38` / `#1a2542`，透明度用于层级而不是大量阴影；
- 主强调色：电光蓝 `#4ea1ff`；
- 正向色：青绿色 `#35d0ba`；
- 警告色：琥珀 `#f0b34d`；
- 危险色：红色 `#ef6461`；
- 圆角：面板 14px，浮层 18px，按钮 10px；
- 动效：150～300ms 的 transform/opacity/border 过渡，地图物流线使用低频动画；
- 字体：系统无衬线字体，数字使用 `tabular-nums`。

不要把所有指标做成常驻卡片，也不要用大面积渐变、3D 阴影或装饰性图片抢地图焦点。

### 0.3 地图视觉实现

地图采用轻量 2.5D 园区，而不是静态背景图：

- 分区地块使用等距菱形网格、倾斜平台、投影和浅色边缘模拟高差；
- 企业建筑使用屋顶、正面/侧面墙体、仓库门、烟囱、窗户和状态灯组合；
- 道路使用带方向标记、层次阴影和运输车辆的园区道路；
- 地图空间固定为“左上游—中游—右下游”的三级分区，每个分区使用三行位置槽；桌面和移动端只改变槽位比例，不改变产业链阅读顺序；
- 河道、桥梁、太阳能板、货场、冷却塔、信号塔、树丛和终端需求港作为环境资产；
- 企业状态、策略和玩家身份通过颜色、状态灯和标识实时绑定；
- 企业名称必须在默认缩放下可读：名称使用跟随建筑投影位置的屏幕空间 DOM 名称牌，普通企业保持较大的单行字号，玩家企业再提高字号并使用蓝色高亮；份额、积压、产品和现金等细节只在点击后的详情抽屉展示；
- 物流交易线位于建筑下方，方向箭头、货运车和粒子持续移动，建筑仍然可点击；
- 有真实成交时，选中企业相关线路高亮，其余成交线路淡化；没有成交时只显示低透明度的产业链示意。地图图例必须区分“实际交易”和“园区车流”，不能让装饰车流被误认为订单结果；
- 工厂烟雾、状态灯和水面波纹作为低频环境动画，让地图在没有推进日期时也保持运行感；
- 车辆本地坐标的 `+X` 方向固定为车头，起点到终点的路线向量计算旋转角；因此车辆从右向左时，车头灯在左、尾灯在右，不允许用固定朝向绘制所有车辆；
- 所有地图装饰都应使用 `pointer-events: none`，避免挡住企业按钮；
- 不使用外部图片热链。若未来制作像素/插画素材，必须先本地化并保留可访问文本层，不能替代实时状态元素；当前版本优先使用可缩放的 Three.js 几何体和本地 Kenney CC0 模型。模型来源与许可记录在 `frontend/public/models/LICENSE-KENNEY.txt`。

### 0.4 参考来源与取舍

本轮参考了公开的 [Clash of Clans 官方页面](https://supercell.com/en/games/clashofclans/) 和 [Hay Day 官方页面](https://supercell.com/en/games/hayday/) 的空间表达方式：固定等距视角、分区地块、清晰道路、建筑底座和持续环境动效。本项目只借鉴交互与构图原则，不复制商业素材，也不热链第三方图片。

落到本项目的规则是：三列代表产业链阶段，三行代表可读的运输走廊；真实交易线叠加在主路之上；车辆按路线向量旋转；企业状态仍由后端数据决定。这样既有经营模拟的清晰度，也保留 2.5D 小镇地图的观感。

### 0.5 前端目录与地图生命周期

```text
frontend/
  src/main.ts              Vite 入口，导入 CSS 并启动页面逻辑
  src/three-map.ts         Three.js 等距地图场景、GLB 建筑和交通动画
  js/main.js               页面状态机、API 调用和抽屉交互
  js/network.js            地图渲染适配器，保持 main.js 的渲染接口
  css/main.css             HUD、抽屉、响应式布局和可访问性样式
  public/favicon.svg       本地网站图标
```

`main.js` 会在页面壳层启动后动态加载 `network.js`；地图 chunk 到达后只创建一次 Three.js 渲染器和场景。之后由 `render(state, options)` 更新地图状态；无游戏时通过 `showEmptyState()` 控制独立的空状态覆盖层。不要在 Three.js 初始化后对 `#network-chart` 再执行 `innerHTML = ...` 或替换子节点，否则会删除 Canvas、可访问热区和地图实例。

地图上沿的 HUD 安全带按响应式断点预留：大桌面 136px、窄桌面 168px、平板 228px、手机 282px。调整 HUD 内容时必须同步验证 `.world-hud` 的底部不超过 `#network-chart` 的顶部，不能只凭视觉估计。

Three.js 使用正交相机和世界坐标绘制，再根据 `window.devicePixelRatio`（当前上限 1.5）设置物理像素画布；因此高分屏应检查 `canvas.width / CSS 宽度 >= 1.45`，不能只检查 CSS 尺寸。运输车、物流粒子、烟雾、状态灯和水面波纹由 `requestAnimationFrame` 驱动，但实际 WebGL 绘制在桌面约 45fps、移动端约 30fps 封顶，避免高 DPI 下无意义地满帧消耗。

地图布局的回归条件：三列企业中心不能互换，三行顺序不能交叉，终端市场必须位于下游侧；名称牌必须随相机缩放重新投影且九家企业不能全部重叠；车辆回归条件：至少一条从右向左的测试交通线上能看到车头朝左，且连续采样画面发生变化。

性能与生命周期约束：页面主入口只保留轻量壳层，地图和趋势图分别按需加载；点击企业只允许更新选中环、名称牌和线路透明度，不允许重新执行整张地图 `draw()`；同一个 `GameState` 重复渲染时，地图渲染器必须复用已有 Three.js 场景。建筑模型只加载 `COMPANY_BUILDINGS` 实际使用的资源，趋势图在抽屉打开且容器有尺寸后再懒加载；静态阴影只在地图重建或尺寸变化时更新，普通帧不重复生成阴影贴图；用户开启 `prefers-reduced-motion` 时停止地图动画循环更新。

地图路径约束：真实交易不能直接用企业坐标连成一条斜线。交易线路必须经过企业出入口、所属横向运输走廊、列间连接路和买方出入口；这样车辆不会穿过建筑，路线也能和道路交通保持同一空间语义。车辆模型的本地 `+X` 是车头，当前回归属性应能读到 `trafficDirections=right,left,right,right` 和对应的 `trafficHeadings=0,-3.142,0,0`。同时发生的交易只允许使用小幅车道偏移，不能为了显示而改变后端交易数量。

地图资源约束：`frontend/public/models/` 中的工业建筑模型来自 Kenney City Kit Industrial，使用 CC0；模型可以被克隆和缩放，但不能在运行时修改原始缓存对象。未来替换成像素素材时，素材必须本地化、保留许可证，并通过独立的 DOM/键盘热区保证企业仍可访问。趋势图抽屉首次处于隐藏状态，ECharts 必须在容器有尺寸后再初始化，避免零尺寸警告。

开发/部署顺序：

```bash
cd frontend
npm install
npm run build
cd ..
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

FastAPI 启动时如果发现 `frontend/dist`，优先服务构建产物；修改 TypeScript、地图代码或 CSS 后需要重新构建并重启 FastAPI。前端独立调试可运行 `npm run dev`，Vite 已配置 `/api` 和 `/ws` 代理到 `127.0.0.1:8000`。

## 1. 当前范围

本阶段前端要实现一个“玩家企业经营 + AI 产业链反馈”的 Demo，不需要接入 LLM，也不需要实现新闻编辑或复杂事件编辑器。

玩家只控制一家企业，其他企业由后端 AI 控制。玩家每个游戏日提交一份经营计划，计划可以同时包含三个部门的决策：

1. **生产运营**：产量、开工和库存；
2. **供应链与市场**：采购、报价和销售；
3. **研发与资金**：研发、扩产、贷款、还款和现金安全线。

本次前端开发需要保留现有园区地图的视觉资产，但必须新增经营计划流程。旧版“直接点击推进一天”的流程已经不适用：没有提交经营计划时，后端会返回 `409 plan required`。

## 2. 开发目标

前端必须让玩家完成以下闭环：

```text
读取游戏状态
  → 观察现金、库存、订单、价格和 AI 状态
  → 编辑三个部门的经营计划
  → 校验计划并查看错误/警告/预测
  → 提交计划
  → 推进一天
  → 展示生产、到货、销售、现金流、AI 决策和事件反馈
  → 进入下一天
```

验证计划不会推进时间；提交计划也不会推进时间；只有调用 `/api/game/{game_id}/step` 才会结算并进入下一天。

## 3. 数量、金额和 Decimal 处理

后端 JSON 中的 `Decimal` 通常以字符串返回，例如：

```json
{
  "cash": "60000000000.00",
  "capacity": "2200000.00",
  "inventory": "380000.00"
}
```

新建游戏使用现实展示单位：

| 产品 | `quantity_unit` | 示例 |
|---|---|---|
| 硅片 | 片 | `1200000` 片 |
| 特种气体 | 千克 | `500000` 千克 |
| 制造设备 | 台 | `20` 台 |
| 成熟制程芯片 | 颗 | `2200000` 颗 |
| 封装芯片 | 颗 | `1600000` 颗 |

金额为人民币元。前端应根据产品的 `quantity_unit` 显示单位，不要把所有数字都显示成“件”。

建议使用一个统一格式化函数：

```js
function decimalNumber(value) {
  return Number(value || 0);
}

function formatMoney(value) {
  return `¥${decimalNumber(value).toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
  })}`;
}

function formatQuantity(value, unit = "个") {
  return `${decimalNumber(value).toLocaleString("zh-CN", {
    maximumFractionDigits: 4,
  })} ${unit}`;
}
```

60,000,000,000 仍然低于 JavaScript 安全整数上限，但不要对所有金额做整数运算；显示可以使用 `Number`，提交时应保留字符串或表单原始值。

## 4. 后端 API 基础约定

API 前缀：`/api`

所有请求失败时，先读取 HTTP 状态码，再读取 JSON 的 `detail` 或响应字段。不要把错误响应直接当成 `GameState` 渲染。

### 4.1 新建游戏

创建页先调用模板接口，再提交玩家名称和模板：

```http
GET /api/game/templates
```

返回 9 个企业模板预览，模板包含阶段、策略、主产品、产能、库存、启动资金、负债、固定成本和约 90 天现金跑道。模板名称是经营角色名称，不是玩家企业名称。

```http
POST /api/game/new
Content-Type: application/json
```

推荐请求体：

```json
{
  "player_company_name": "星河芯源",
  "company_template_id": "MID_A",
  "scenario_id": "quarterly_v1"
}
```

旧版 `player_company_id` 仍兼容，但新页面应优先使用 `company_template_id`。玩家名称长度为 2～20 个字符，不能为空、包含控制字符或与其他 AI 企业重名。

创建响应额外返回：

```json
{
  "game_id": "uuid",
  "current_day": 1,
  "player_company_id": "MID_A",
  "player_company_name": "星河芯源",
  "company_template_id": "MID_A",
  "scenario": {
    "scenario_id": "quarterly_v1",
    "name": "季度经营：90 天",
    "current_day": 1,
    "total_days": 90,
    "remaining_days": 90,
    "status": "running",
    "objectives": []
  }
}
```

创建成功后，状态中的玩家企业显示名称、地图名称牌、日报、交易和存档都应使用 `player_company_name`；`company_id` 仍然是稳定的模板/槽位 ID，不能被显示名称替换。

兼容说明：旧调用只传 `player_company_id` 或空请求体时仍可创建默认企业，但会沿用模板的旧名称；新前端和新存档必须传 `player_company_name` 与 `company_template_id`。无效模板、场景或名称返回 `400`。

### 4.2 读取完整游戏状态

```http
GET /api/game/{game_id}/state
```

核心响应结构：

```json
{
  "game_id": "uuid",
  "current_day": 1,
  "player_company_id": "MID_A",
  "player_company_name": "星河芯源",
  "company_template_id": "MID_A",
  "scenario": {
    "scenario_id": "quarterly_v1",
    "current_day": 1,
    "total_days": 90,
    "remaining_days": 90,
    "status": "running",
    "objectives": [
      {"objective_id": "survive", "name": "存活到第 90 天", "weight": 40, "target": 90, "current": 1, "progress": "0.0111", "completed": false, "unit": "天"}
    ]
  },
  "player_plan_status": "required",
  "market": {},
  "companies": [],
  "transactions": [],
  "events": [],
  "daily_report": "...",
  "settlement": null,
  "quarter_result": null,
  "contract_offers": [],
  "pending_plan": null,
  "products": [],
  "warnings": []
}
```

`player_plan_status` 的含义：

| 值 | 含义 |
|---|---|
| `required` | 当前天还没有提交玩家计划 |
| `submitted` | 已提交计划，可以推进一天 |
| `completed` | 第 90 天已经结算，显示季度结果，不能继续推进 |
| `game_over` | 玩家企业已经破产，不能继续推进 |
| `not_required` | 兼容状态，通常不用于新游戏 |

#### MarketState 重点字段

```json
{
  "day": 1,
  "chip_demand": "6000000",
  "chip_demand_trend": "0.08",
  "chip_spot_price": "30.00",
  "chip_contract_price": "28.20",
  "wafer_demand": "920",
  "wafer_spot_price": "2100",
  "equipment_lead_time": 18,
  "equipment_price_index": "1.05",
  "policy_support_level": "0.55",
  "tech_restriction_level": "0.28",
  "geopolitical_tension": "0.31",
  "product_prices": {
    "wafer": "2100",
    "specialty_gas": "800",
    "equipment": "20000000",
    "chip_28nm": "30",
    "packaged_chip": "44"
  },
  "external_demand": {
    "packaged_chip": "6000000"
  }
}
```

#### CompanyState 重点字段

前端公司面板至少展示：

```json
{
  "company_id": "MID_A",
  "name": "中芯国际",
  "tier": "midstream",
  "strategy": "conservative",
  "player_controlled": true,
  "primary_product_id": "chip_28nm",
  "cash": "60000000000.00",
  "debt": "15000000000.00",
  "capacity": "2200000.00",
  "capacity_utilization": "0.72",
  "inventory": "380000.00",
  "input_inventory": {"wafer": "5500.0000"},
  "finished_inventory": {"chip_28nm": "380000.00"},
  "order_backlog": "400000.00",
  "production_queue": [],
  "inbound_shipments": [],
  "active_orders": [],
  "rd_projects": [],
  "capex_projects": [],
  "finance_ledger": [],
  "cash_runway": "1000000.00",
  "status": "running",
  "bankruptcy_reason": "",
  "last_plan_summary": "..."
}
```

`finished_inventory` 是实际可销售库存；`production_queue` 中的产品尚未完成，不能直接当作当天库存；`inbound_shipments` 中的采购尚未到货，不能直接拿来生产。

`contract_offers` 和 `CompanyState.contracts` 使用同一套合同对象：

```json
{
  "contract_id": "CONTRACT-1-MID_A-chip_28nm",
  "seller_id": "MID_A",
  "buyer_id": "DOWN_A",
  "product_id": "chip_28nm",
  "quantity": "352000.00",
  "unit_price": "29.40",
  "offer_day": 1,
  "delivery_start_day": 2,
  "due_day": 4,
  "minimum_delivery_ratio": "0.80",
  "penalty_rate": "0.08",
  "delivered_quantity": "0",
  "status": "offered"
}
```

新机会通常为 `offered`；执行中的合同为 `active` 或 `partial`；结算后可能变为 `completed`、`breached` 或 `cancelled`。前端只提交合同动作，不自行改变合同状态。

### 4.3 校验玩家计划

```http
POST /api/game/{game_id}/plan/validate
Content-Type: application/json
```

请求体：

```json
{
  "production_plan": [
    {"product_id": "chip_28nm", "quantity": "800000"}
  ],
  "purchase_orders": [
    {
      "supplier_id": "UPSTREAM_A",
      "product_id": "wafer",
      "quantity": "250",
      "max_price": "2200"
    }
  ],
  "sales_plan": [
    {
      "product_id": "chip_28nm",
      "segment": "internal",
      "quantity": "300000",
      "unit_price": "30"
    }
  ],
  "contract_actions": [],
  "rd_budget": "30000000",
  "capex_budget": "50000000",
  "marketing_spend": "0",
  "loan_request": "0",
  "loan_repay": "10000000",
  "cash_reserve_target": "5000000000",
  "reasoning": "保留现金，优先保障成熟制程订单。",
  "confidence": "0.75"
}
```

`company_id` 和 `day` 可以不传。后端会自动填充当前玩家企业和下一天。

响应：

```json
{
  "valid": true,
  "errors": [],
  "warnings": [
    "研发预算会在项目完成前持续占用现金，短期不一定增加收入。"
  ],
  "forecast": {
    "requested_production": "800000.00",
    "forecast_inventory": "1180000.00",
    "cash_after_plan": "59900000000.00",
    "cash_runway_days": "500000.00"
  }
}
```

校验失败时 `valid=false`，优先展示 `errors`；`warnings` 可以让玩家确认后继续。

### 4.4 提交玩家计划

```http
POST /api/game/{game_id}/plan
Content-Type: application/json
```

请求体与 `/plan/validate` 完全相同。响应也是 `PlanValidationResponse`。

提交成功后：

- 不会推进时间；
- `player_plan_status` 变为 `submitted`；
- 再次提交会覆盖之前尚未结算的计划；
- 只有最后一次提交的计划会被 `/step` 执行。

### 4.5 推进一天

```http
POST /api/game/{game_id}/step
```

无请求体。成功后返回新的 `GameState`，`current_day` 增加 1。

后端结算顺序：

1. 读取玩家计划和 AI 计划；
2. 处理已完成生产和已到货采购；
3. 检查逾期订单；
4. 按玩家/AI 计划安排生产并消耗投入；
5. 撮合内部采购订单；
6. 用外部终端需求撮合封装芯片销售；
7. 结算研发、扩产、贷款、固定成本、利息和破产；
8. 更新价格、库存、市场份额和现金流；
9. 写入快照并清空待结算玩家计划。

错误状态：

- `404`：游戏不存在；
- `409` + `请先提交玩家企业经营计划`：没有待结算计划；
- `409` + `玩家企业已经破产，本局结束`：游戏结束；
- `409` + `季度场景已完成，不能推进到第 91 天`：季度结果已经生成，保留查看和读档能力。

成功响应中的 `settlement` 是本次推进的结构化结算摘要，前端必须直接使用后端值，不要在浏览器重新计算经济结果：

```json
{
  "day": 2,
  "opening_cash": "1983021678.90",
  "closing_cash": "1952672104.72",
  "cash_change": "-30349574.18",
  "cash_flow": [{"category": "固定成本", "amount": "-594000.00", "description": "固定成本"}],
  "opening_finished_inventory": {"chip_28nm": "380000.00"},
  "closing_finished_inventory": {"chip_28nm": "380000.00"},
  "production_started": {"chip_28nm": "2200000.00"},
  "production_completed": {},
  "input_arrivals": {},
  "input_consumed": {"wafer": "550.0000", "specialty_gas": "110.0000"},
  "sales": {},
  "contract_delivered": {},
  "contract_breaches": {},
  "contract_penalty": "0.00",
  "ai_reactions": [],
  "warnings": [],
  "reconciliation": {"cash_flow_total": "-30349574.18", "cash_difference": "-30349574.18", "cash_balance_error": "0.00"}
}
```

结算区至少展示“现金流桥、库存流转、合同履约/缺口、AI 竞争反应”。`reconciliation.cash_balance_error` 用于显示对账状态；金额差异小于 0.01 元可以显示“现金已对账”。

`quarter_result` 在第 90 天或玩家破产后出现，包含 `status`（`victory`、`completed` 或 `bankrupt`）、目标、评分、累计收入/利润、期末现金/负债、履约率、市场份额、技术等级、关键决策和风险。结果页出现时必须禁用经营计划和推进按钮。

### 4.6 AI 决策

```http
GET /api/game/{game_id}/decisions
```

响应：

```json
{
  "decisions": [
    {
      "day": 2,
      "company_id": "DOWN_A",
      "intent": {
        "production_plan": [],
        "purchase_orders": [],
        "sales_plan": []
      },
      "reasoning": "conservative策略：依据库存天数、订单和现金跑道调整产量与报价。",
      "confidence": "0.65"
    }
  ]
}
```

### 4.7 玩家现金流

```http
GET /api/game/{game_id}/ledger
```

响应：

```json
{
  "company_id": "MID_A",
  "entries": [
    {
      "day": 2,
      "category": "生产成本",
      "amount": "-10800000.00",
      "cash_after": "59989200000.00",
      "description": "生产 chip_28nm 800000"
    }
  ]
}
```

金额为负表示支出，正数表示收入或贷款到账。

### 4.8 趋势历史

```http
GET /api/game/{game_id}/history
```

当前响应仍是兼容版趋势结构：

```json
{
  "days": [1, 2, 3],
  "chip_spot_price": [30, 29.5, 28.8],
  "chip_demand": [6000000, 6000000, 6020000],
  "leader_cash": [60000000000, 59980000000, 59950000000]
}
```

库存天数、订单和研发趋势暂时从当前 `state.companies` 读取；如果需要完整历史曲线，后端后续会扩展该接口。

### 4.9 存档

```http
GET /api/game/latest
GET /api/saves
POST /api/game/{game_id}/save
POST /api/saves/{slot_id}/load
DELETE /api/saves/{slot_id}
```

现有存档接口可以继续使用。读取存档后要重新绑定 WebSocket，并重新读取完整状态。

读档会回滚保存日之后的未来分支，但保留保存日前的市场趋势、交易和 AI 决策历史；保存时的 `pending_plan`、`settlement`、`scenario`、`quarter_result`、玩家名称和公司状态必须恢复。读取第 90 天存档后仍然显示季度结果，并拒绝第 91 天推进。

### 4.10 WebSocket

```text
ws(s)://当前域名/ws/game/{game_id}
```

每次 `/step` 或读档后，后端会推送：

```json
{
  "type": "day_end",
  "game_id": "uuid",
  "current_day": 2,
  "player_company_id": "MID_A",
  "market": {},
  "companies": [],
  "transactions": [],
  "events": [],
  "warnings": []
}
```

WebSocket 是状态更新通知，不要把它当作玩家计划提交通道。玩家计划仍然使用 REST API。

## 5. 页面结构建议

### 5.1 顶部状态区

至少显示：

- 当前日期；
- 玩家企业名称和产业链阶段；
- 现金、负债、现金跑道；
- 主产品价格；
- 主产品库存和库存天数；
- 订单积压；
- 企业状态：运行中、预警、破产。

### 5.2 经营计划区

建议使用三个 Tab 或三个折叠卡片：

#### 生产运营

- 主产品名称和数量单位；
- 当前产能；
- 当前开工率；
- 计划产量输入框/滑块；
- 当前成品库存；
- 投入品库存；
- 生产完成日期预览；
- 良率和预计合格产出。

#### 供应链与市场

- 供应商选择；
- 采购产品、数量、最高采购价；
- 当前在途订单；
- 当前成品库存；
- 销售市场/segment；
- 销售数量和报价；
- 预计销售率；
- 预计订单满足率。

#### 研发与资金

- 研发预算；
- 当前研发项目进度和预计完成日；
- 扩产预算；
- 当前扩产项目进度和预计新增产能；
- 贷款申请；
- 贷款还款；
- 现金安全线；
- 现金流预测。

合同操作已经是当前 Demo 的可用闭环，不得再标记为“规划中”。`GameState.contract_offers` 是当前玩家可处理的新机会；玩家在经营计划中可以选择 `accept` 或 `reject`。`CompanyState.contracts` 中状态为 `active`/`partial` 的合同是执行中义务，面板应显示剩余数量、交付截止日、最低交付比例和违约金，并允许提交 `cancel`。合同接受或取消都在下一次 `/step` 结算时生效；合同交付由后端优先于普通现货销售，部分交付和到期缺口由 `settlement.contract_delivered`、`contract_breaches` 和 `contract_penalty` 反馈。

### 5.3 结算结果区

推进一天后，应优先展示：

- 本日生产完成/新增生产队列；
- 到货采购和付款；
- 售出数量与未售库存；
- 订单欠交与逾期；
- AI 企业的主要变化；
- 现金流变化；
- 价格变化原因；
- 下一天的风险提示。

建议把 `warnings` 和 `daily_report` 放在结果区顶部，不要藏在事件抽屉里。

## 6. 前端状态机

建议状态：

```text
EMPTY
  → LOADING
  → PLAN_REQUIRED
  → PLAN_EDITING
  → PLAN_VALIDATING
  → PLAN_SUBMITTED
  → SETTLING
  → DAY_RESULT
  → PLAN_REQUIRED
```

如果 `player_plan_status=game_over`，进入 `GAME_OVER`；如果 `player_plan_status=completed`，进入 `GAME_COMPLETE`。两者都禁用计划和推进按钮，但保留查看、存档和历史功能。

按钮规则：

- `PLAN_REQUIRED`：允许编辑和校验，禁止推进；
- `PLAN_EDITING`：允许校验和提交；
- `PLAN_SUBMITTED`：允许重新编辑/覆盖计划，也允许推进；
- `SETTLING`：禁用所有提交按钮，防止重复请求；
- `DAY_RESULT`：展示结果后进入下一次计划编辑；
- `GAME_OVER`：禁用提交和推进。
- `GAME_COMPLETE`：展示季度结果，禁用经营计划、校验、提交和推进。

## 7. 必须处理的错误和边界

1. 计划校验失败时，不要清空用户表单；
2. `/plan` 成功后不要立即增加日期；
3. `/step` 请求期间防止重复点击；
4. `/step` 返回 `409` 时显示“请先提交计划”，不要把错误 JSON 当成状态渲染；
5. 破产后保留最后一天的交易、现金流和破产原因；
6. 未完成生产不能立即加入成品库存；
7. 在途采购不能立即加入投入品库存；
8. `finished_inventory` 才是可销售库存；
9. 合同机会和执行中合同必须区分：只有提交并推进后，合同才会进入 `CompanyState.contracts` 的真实状态；不能把机会直接显示成已履约；
10. 旧存档可能经过单位迁移，始终显示后端返回的实际值和 `quantity_unit`。

## 8. 当前后端限制

以下功能不应由前端自行补逻辑：

- 销售合同生成、履约、最低交付和违约金；
- 事件持续时间；
- LLM 决策；
- 多产品客户细分；
- 季度目标评分和结局状态；
- 完整历史库存/订单曲线。

如果前端需要这些能力，应先在界面上标记为“规划中”，不要伪造成功状态。

## 9. 验收清单

- [x] 可以选择玩家企业并读取真实数量级状态；
- [x] 空计划推进会显示计划必填错误（按钮禁用 + 后端 409 兜底）；
- [x] 三个部门可以编辑同一份计划；
- [x] 校验失败保留表单并显示错误；
- [x] 提交计划后日期不变；
- [x] 推进后日期增加一天；
- [x] 推进后显示生产队列和在途采购；
- [x] 至少展示一次 AI 决策理由；
- [x] 至少展示一条现金流明细；
- [x] 下游销售结果能显示卖出数量和剩余库存；
- [x] 合同机会可以接受/拒绝，执行中合同可提交取消，结算显示履约和违约字段；
- [x] 破产后按钮正确禁用；
- [x] 90 天季度回归不会因旧接口或重复点击崩溃，季度结束后计划和推进按钮禁用；
- [x] 存档/读档后玩家企业、单位、季度结果、历史趋势和待提交计划状态正确恢复。

## 10. 参考文件

- [后端接口路由](./backend/api/routes.py)
- [后端数据模型](./backend/database/models.py)
- [每日结算服务](./backend/game_service.py)
- [供应链结算引擎](./backend/engine/supply_chain_engine.py)
- [产品目录](./backend/engine/product_catalog.py)
- [项目进程记录](./PROJECT_PROGRESS.md)
