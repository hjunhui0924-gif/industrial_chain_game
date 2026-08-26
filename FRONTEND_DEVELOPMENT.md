# 电子产业链游戏前端开发说明

> 本文档面向负责前端实现的 Agent。后端接口以当前仓库代码为准，前端不要根据旧版地图 Demo 自行猜测经营流程。

> 当前实现状态：沉浸式地图主场景版本已落地。本文档既是实现说明，也是后续迭代和验收的契约。

## 0. 当前改版方向（2026-08-26）

前端采用“沉浸式产业园区 HUD”呈现，而不是数据看板与地图并排：

- 地图是主场景，占据绝大多数视觉空间；
- 顶部只常驻少量关键指标：日期、经营状态、现金、现金跑道、主产品价格、成品库存和订单积压；
- 经营计划默认收起，点击“经营计划”后从右侧打开；
- 点击地图企业打开详情抽屉；
- AI 决策、现金流、趋势、事件和存档放入底部抽屉；
- 重要状态通过建筑颜色、生产队列、物流线和事件标记在地图中表达；
- 不使用外部图片热链。企业建筑使用 HTML/CSS 图形，避免图片与实时数据绑定困难，并保持移动端可缩放。

### 0.1 技术栈

| 层 | 技术 | 约束 |
|---|---|---|
| 页面 | HTML5 语义结构 | 保持单页入口，使用 `button`/`dialog` 语义 |
| 交互 | 原生 JavaScript ES Modules | 不引入 React、Vue、构建工具或状态管理框架 |
| 样式 | 原生 CSS、Grid、Flex、CSS Variables | 适配 375/768/1024/1440px，支持 reduced motion |
| 数据图表 | ECharts 5.x CDN | 只用于趋势等次级信息，图表按需初始化/刷新 |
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

```http
POST /api/game/new
Content-Type: application/json
```

请求体：

```json
{
  "player_company_id": "MID_A"
}
```

请求体可以为空；为空时后端默认选择 `MID_A`。

响应：

```json
{
  "game_id": "uuid",
  "current_day": 1,
  "player_company_id": "MID_A"
}
```

当前可选企业 ID 来自种子数据，例如：`UPSTREAM_A`、`UPSTREAM_B`、`UPSTREAM_C`、`MID_A`、`MID_B`、`MID_C`、`DOWN_A`、`DOWN_B`、`DOWN_C`。

无效企业返回 `400`。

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
  "player_plan_status": "required",
  "market": {},
  "companies": [],
  "transactions": [],
  "events": [],
  "daily_report": "...",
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
- `409` + `玩家企业已经破产，本局结束`：游戏结束。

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

`contract_actions` 暂时不要做成可用操作。后端当前会对它返回“Demo 暂未启用销售合同”的警告，销售合同功能尚未实现。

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

如果 `player_plan_status=game_over`，进入 `GAME_OVER`，禁用计划和推进按钮，但保留查看、存档和历史功能。

按钮规则：

- `PLAN_REQUIRED`：允许编辑和校验，禁止推进；
- `PLAN_EDITING`：允许校验和提交；
- `PLAN_SUBMITTED`：允许重新编辑/覆盖计划，也允许推进；
- `SETTLING`：禁用所有提交按钮，防止重复请求；
- `DAY_RESULT`：展示结果后进入下一次计划编辑；
- `GAME_OVER`：禁用提交和推进。

## 7. 必须处理的错误和边界

1. 计划校验失败时，不要清空用户表单；
2. `/plan` 成功后不要立即增加日期；
3. `/step` 请求期间防止重复点击；
4. `/step` 返回 `409` 时显示“请先提交计划”，不要把错误 JSON 当成状态渲染；
5. 破产后保留最后一天的交易、现金流和破产原因；
6. 未完成生产不能立即加入成品库存；
7. 在途采购不能立即加入投入品库存；
8. `finished_inventory` 才是可销售库存；
9. `contract_actions` 当前只是兼容字段，不能在前端显示为已生效合同；
10. 旧存档可能经过单位迁移，始终显示后端返回的实际值和 `quantity_unit`。

## 8. 当前后端限制

以下功能不应由前端自行补逻辑：

- 销售合同生成和履约；
- 事件持续时间；
- LLM 决策；
- 多产品客户细分；
- 30/60 天目标评分；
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
- [x] 破产后按钮正确禁用；
- [x] 30 天连续操作不会因旧接口或重复点击崩溃；
- [x] 存档/读档后玩家企业、单位和待提交计划状态正确恢复。

## 10. 参考文件

- [后端接口路由](./backend/api/routes.py)
- [后端数据模型](./backend/database/models.py)
- [每日结算服务](./backend/game_service.py)
- [供应链结算引擎](./backend/engine/supply_chain_engine.py)
- [产品目录](./backend/engine/product_catalog.py)
- [项目进程记录](./PROJECT_PROGRESS.md)
