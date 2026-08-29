# 电子产业链模拟游戏 — 产品与闭环设计文档 v3.0

> 玩家经营一家企业，AI 驱动其他上下游企业，通过数天延迟观察产业链的连锁反应

> 当前产品决策以 [PRD v4.1](./PRD.md) 为准；本文档保留较完整的领域模型、规则草案和技术参考。文中的历史审计结论不代表当前实现状态，当前进度以 [PROJECT_PROGRESS.md](./PROJECT_PROGRESS.md) 为准。

---

## 目录

1. [产品定位与闭环原则](#1-产品定位与闭环原则)
2. [领域模型与规则引擎](#2-领域模型与规则引擎)
3. [数据库表结构设计](#3-数据库表结构设计)
4. [阶段一：项目初始化](#4-阶段一项目初始化)
5. [阶段二：LangGraph 多智能体实现](#5-阶段二langgraph-多智能体实现)
6. [阶段三：前端页面开发](#6-阶段三前端页面开发)
7. [阶段四：进阶特性](#7-阶段四进阶特性)
8. [输出规范](#8-输出规范)
9. [第一性原理闭环验收](#9-第一性原理闭环验收)

---

## 1. 产品定位与闭环原则

### 1.1 产品定位

这是一个以中国电子产业链为背景的单企业经营模拟游戏。玩家选择并经营一家上游、中游或下游企业，拥有初始本金，负责生产、采购、销售、研发、扩产和融资；其他企业由 AI 经营并参与竞争。

玩家的目标不是控制整个行业，而是在信息不完整、反馈有延迟、竞争者会反应的市场中，让自己的企业持续经营并完成场景目标。玩家企业破产时本局结束。

当前 Demo 支持上游、中游和下游模板。中游适合第一次体验完整物料链，上游适合体验保供与设备周期，下游适合体验终端销售与库存去化。

### 1.2 核心回合

每个游戏日必须经过同一条可追踪的状态转换链：

```text
观察市场与企业状态
  → 玩家提交经营计划
  → AI 企业提交经营计划
  → 规则引擎校验资源、现金和产能约束
  → 采购、生产、运输、订单撮合与外部需求消费
  → 结算收入、成本、库存、负债和合同责任
  → 更新声誉、信用、技术、竞争关系和事件
  → 生成日报与下一回合可用信息
```

玩家当天的计划不一定当天产生完整结果。采购、生产、设备建设、客户交付和研发都可以有明确的交付周期，玩家必须根据未来几天预测，而不是只看当天价格。

### 1.3 第一性原理

产品闭环必须回答以下五个问题：

1. **价值从哪里来**：最终需求消耗下游产品，并把收入沿订单和交易链传回企业；不能只让企业彼此买卖而没有外部消费。
2. **物料如何流动**：每种产品有明确的投入、产出、单位、库存和买方；没有足够投入、产能或设备就不能凭空生产。
3. **钱如何流动**：采购、生产、研发、扩产、工资/固定成本、利息和违约金都要支出；交付完成或外部需求成交才产生对应收入。
4. **影响如何传播**：库存、订单、价格、交付周期和供应关系把玩家决策传给上下游；至少允许 1～5 天的延迟反馈。
5. **游戏如何结束**：玩家企业有可理解的现金跑道、信用和破产判定；同时每局有生存之外的目标，避免“只要不破产就行”。

任何新机制都必须能落到这五个问题中的至少一个，否则暂不加入 MVP。

### 1.4 设计哲学

**确定性原则**：市场结算由 Python 规则引擎执行，结果100%确定可复现，LLM 只输出“意向”，不参与数值计算。

**玩家决策原则**：玩家只管理一家玩家企业；其他企业由 AI 依据明确的现金、库存、订单、技术和风险偏好决策。

**闭环物料原则**：产品必须按“投入 → 生产 → 库存/运输 → 订单交付 → 终端需求 → 收入”的路径流动，禁止用一个通用的 `chip` 商品代替全部产业链。

**延迟反馈原则**：产能、研发、合同、交付和客户关系都允许跨日生效；日报必须同时展示已发生结果和未来风险。

**现实锚定原则**：公司属性、市场规模、技术代差、合同责任和融资约束参照真实产业逻辑，但数值只用于游戏模拟，不声称预测现实市场。

**新闻过滤原则**：真实新闻经 Agent 评估“可信度”与“相关度”后才影响游戏，荒谬新闻自动替换为同类事件。

**货币原则**：中国公司（含台湾公司）财务数据以人民币（¥）计；外国公司以美元（$）计；跨境交易按当日汇率换算（游戏内固定汇率 1 USD = 7.2 CNY）。

### 1.5 MVP 边界与完成定义

Demo 只设置三个玩家部门，部门不是纯 UI 分组，而是三类具有不同时间尺度和风险的经营决策：

| 部门 | 玩家控制 | 主要反馈 |
|---|---|---|
| 生产运营 | 产量、开工率、库存目标、良率和停产/减产 | 当日成本、未来库存、缺货和产能利用率 |
| 供应链与市场 | 供应商、采购量、报价、合同和客户交付优先级 | 采购成本、交付率、订单、价格和客户关系 |
| 研发与资金 | 研发预算、扩产预算、贷款/还款和现金安全线 | 技术进度、未来产能、利息、现金跑道和破产风险 |

人力、质量、营销、法务和董事会暂不作为独立部门；它们先通过良率、客户关系、固定成本、合同罚款和事件参数体现。

第一版必须完成以下闭环：

| 能力 | MVP 要求 | 当前代码状态 |
|---|---|---|
| 玩家经营计划 | 玩家能通过三个部门提交产量、报价、采购、合同、研发、扩产和融资计划 | 后端与前端已实现 |
| 分产品物料流 | 至少支持晶圆/芯片、封装产品和终端需求 | Demo 后端已实现，产品目录仍需外置和扩展 |
| 订单与交付 | 有合同/现货订单、交付周期、欠交和违约 | 采购订单、在途、到货、合同履约、最低交付和违约金已实现 |
| AI 企业 | 至少 3 种稳定且可解释的竞争策略 | 规则型基线已实现，LLM 和长期记忆待实现 |
| 研发与扩产 | 预算、项目周期、完成后的技术/产能变化 | Demo 后端已实现，参数仍需平衡 |
| 现金流与破产 | 支出、收入、信用、贷款和玩家企业破产终局 | 后端与前端结局反馈已实现 |
| 反馈面板 | 销售率、订单满足率、库存天数、现金跑道和 AI 决策 | 结构化结算、现金流桥、库存流转和 AI 反应已接入 |
| 场景目标 | 90 天目标、评分和结局 | 已实现，包含季度完成和第 91 天拦截 |

LLM 新闻、向量记忆、外资关联方和大规模事件池属于 MVP 之后的扩展，不得替代上述基础闭环。

---

## 2. 领域模型与规则引擎

### 2.0 产业链最小物料闭环

MVP 使用下面的简化产业链，而不是把所有交易都记成同一种芯片：

| 阶段 | 主要投入 | 主要产出 | 主要买方/需求来源 |
|---|---|---|---|
| 上游材料 | 原料、能源、设备 | 硅片、特种材料、设备服务 | 中游制造企业 |
| 中游制造 | 硅片、设备产能、能源 | 晶圆/芯片 | 下游封装和终端设计企业 |
| 下游封装 | 晶圆/芯片、封装材料、封测产能 | 可销售的封装芯片 | 外部终端需求 |
| 外部市场 | 终端需求、客户预算 | 消耗封装芯片 | 消费电子、汽车、工业、AI 等市场 |

设计型企业可以在后续版本中作为“客户/产品定义方”加入，但不能在 MVP 中既被当作制造厂又被当作下游买家。

每种产品至少要定义：`product_id`、生产投入、产出比例、生产周期、库存单位、现货价、合同价、质量要求和买方。

数量与金额约定：参考数据文件中的现金仍以“万元”、产能/库存/订单仍以“万单位”保存，创建新游戏时转换为实际展示单位。新游戏中现金使用人民币元，硅片使用片，芯片使用颗，特种气体使用千克，设备使用台；研发、贷款和现金流也使用人民币元。金额精度和物料数量精度分别处理。

### 2.1 产业链角色定义

#### 上游：材料与设备供应商

| 公司代号 | 原型参考 | 策略类型 | 初始资金(¥) | 主营产品 |
|---------|---------|---------|------------|---------|
| `UPSTREAM_A` | 中芯绿色(硅片) | 稳健型 | 80亿 | 8-12英寸硅片 |
| `UPSTREAM_B` | 北方华创(设备) | 研发型 | 120亿 | 刻蚀机/CVD设备 |
| `UPSTREAM_C` | 雅克科技(材料) | 激进型 | 45亿 | 特种气体/光刻胶 |

#### 中游：芯片设计与制造

| 公司代号 | 原型参考 | 策略类型 | 初始资金(¥) | 主营产品 |
|---------|---------|---------|------------|---------|
| `MID_A` | 中芯国际(制造) | 稳健型 | 600亿 | 28nm/14nm代工 |
| `MID_B` | 华虹半导体(制造) | 稳健型 | 180亿 | 特色工艺代工 |
| `MID_C` | 海思半导体(设计) | 研发型 | 350亿 | SoC/AI芯片设计 |

#### 下游：封测与分销

| 公司代号 | 原型参考 | 策略类型 | 初始资金(¥) | 主营产品 |
|---------|---------|---------|------------|---------|
| `DOWN_A` | 长电科技(封测) | 稳健型 | 90亿 | 先进封装 |
| `DOWN_B` | 华天科技(封测) | 激进型 | 55亿 | 传统封测 |
| `DOWN_C` | 韦尔股份(分销/设计) | 研发型 | 200亿 | CIS/模拟IC分销 |

#### 外资关联方（影响事件，不参与主要博弈）

| 公司代号 | 原型参考 | 货币 | 角色 |
|---------|---------|------|------|
| `FOREIGN_A` | ASML(荷兰) | $ USD | 光刻机供应，触发出口限制事件 |
| `FOREIGN_B` | 英伟达(美国) | $ USD | 下游需求方，影响AI芯片需求 |
| `FOREIGN_C` | 台积电(台湾) | ¥ CNY | 竞争对手，影响代工市场份额 |

> 外资关联方不受玩家直接控制，仅通过“市场信号”和“随机事件”影响游戏。

MVP 开局时玩家从上述企业中选择一家作为玩家企业，其余企业由 AI 控制。公司必须额外声明自己的主要产品、生产投入和主要买方；不能仅凭 `tier` 推断所有企业都生产或购买同一种商品。

特别是设计型企业（例如芯片设计公司）应作为产品定义方或订单需求方处理，不应与晶圆制造企业共用完全相同的产量和销售规则。

---

### 2.2 公司完整状态结构（CompanyState）

```python
@dataclass
class CompanyState:
    # === 基础标识 ===
    company_id: str          # e.g. "MID_A"
    name: str                # e.g. "中芯国际"
    tier: str                # "upstream" / "midstream" / "downstream"
    strategy: str            # "conservative" / "aggressive" / "rd_focused"
    currency: str            # "CNY" / "USD"

    # === 财务状态（单位：万元或万美元）===
    cash: float              # 可用现金
    debt: float              # 负债总额
    revenue_ttm: float       # 过去12期（天）收入滚动
    profit_ttm: float        # 过去12期利润滚动
    credit_rating: float     # 信用评级 0.0-1.0（影响贷款利率）

    # === 生产状态 ===
    capacity: float          # 产能上限（片/批次，单位：万片）
    capacity_utilization: float  # 当前产能利用率 0.0-1.0
    inventory: float         # 成品库存（万片/万颗）
    raw_material_stock: float    # 原材料库存（天）
    production_cost: float   # 单位生产成本（元/片）
    yield_rate: float        # 良率 0.0-1.0

    # === 技术状态 ===
    tech_level: int          # 技术等级 1-10（对应工艺节点）
    rd_investment: float     # 本期研发投入（万元）
    rd_progress: float       # 研发进度 0.0-1.0（满1.0则升级）
    patent_count: int        # 专利数量（影响技术授权收入）

    # === 市场状态 ===
    market_share: float      # 当前市场份额 0.0-1.0
    brand_reputation: float  # 品牌声誉 0.0-1.0
    customer_satisfaction: float  # 客户满意度 0.0-1.0
    order_backlog: float     # 订单积压量（万片）

    # === 策略参数（显式存储，不依赖LLM理解）===
    risk_appetite: float     # 风险偏好 0.0(保守)-1.0(激进)
    rd_priority: float       # 研发优先级 0.0-1.0
    expansion_drive: float   # 扩张冲动 0.0-1.0

    # === 关系网络 ===
    supplier_relations: dict  # {company_id: trust_score 0.0-1.0}
    customer_relations: dict  # {company_id: trust_score 0.0-1.0}

    # === 历史记忆索引 ===
    memory_summary: str      # 最近5天的决策摘要（注入LLM上下文）
```

#### 闭环必需的补充状态

上面的基础状态需要扩展为以下产品化状态，才能支持玩家经营：

- `input_inventory`: 按 `product_id` 分组的投入品库存；不能用一个 `raw_material_stock` 代表所有材料。
- `finished_inventory`: 按产品和质量等级分组的成品库存。
- `production_lines`: 产线、工艺、可生产产品、产能、良率和维护状态。
- `production_queue`: 已批准但尚未完成的生产批次及预计完成日。
- `active_orders`: 合同订单、现货订单、交付截止日、已交付量和违约责任。
- `rd_projects`: 正在进行的研发项目、预算、进度、预计完成日和失败风险。
- `capex_projects`: 设备/产线建设项目、投入、建设周期和上线后的新增产能。
- `fixed_cost_daily`: 工资、折旧、维护、管理等不随当日产量消失的固定成本。
- `status`: `running`、`distressed`、`bankrupt` 等经营状态。

这些字段是产品闭环的目标状态，不代表当前代码已经全部实现。

---

### 2.3 市场状态结构（MarketState）

```python
@dataclass
class MarketState:
    day: int

    # === 芯片市场 ===
    chip_demand: float          # 市场总需求（万颗）
    chip_demand_trend: float    # 需求趋势 -1.0 到 +1.0
    chip_spot_price: float      # 现货价格（元/颗）
    chip_contract_price: float  # 长协价格（相对现货折扣率）

    # === 硅片市场 ===
    wafer_demand: float
    wafer_spot_price: float     # 元/片（8英寸约¥800，12英寸约¥2000）

    # === 设备市场 ===
    equipment_lead_time: int    # 设备交货期（天）
    equipment_price_index: float  # 设备价格指数（基准=1.0）

    # === 宏观环境 ===
    usd_cny_rate: float         # 汇率（默认7.2）
    policy_support_level: float # 政策支持强度 0.0-1.0（影响补贴）
    tech_restriction_level: float  # 出口管制压力 0.0-1.0
    geopolitical_tension: float # 地缘政治紧张度 0.0-1.0

    # === 当日活跃事件 ===
    active_events: list[str]    # 当日生效的事件ID列表
```

市场状态还必须按产品和客户分段维护外部需求、需求预测、合同需求、现货需求、价格和供需缺口。`chip_demand` 只能作为汇总展示，不能作为所有产品的真实需求源。

---

### 2.4 Agent 决策意向结构（AgentIntent）

**注意**：这是 LLM 唯一的输出格式，必须严格 JSON，由 Python 验证后交规则引擎执行。

```python
@dataclass
class AgentIntent:
    company_id: str
    day: int

    # === 生产决策 ===
    production_volume: float     # 本期计划产量（0 到 capacity）
    capacity_utilization_target: float  # 目标产能利用率

    # === 采购决策（上游买原材料，中游买硅片/设备）===
    purchase_orders: list[dict]  # [{supplier_id, product, quantity, max_price}]

    # === 销售决策 ===
    sell_price: float            # 报价（元/颗或元/片）
    sell_quantity: float         # 愿意出售的量
    priority_customers: list[str]  # 优先供货的客户ID

    # === 投资决策 ===
    rd_spend: float              # 本期研发支出（万元）
    capex_spend: float           # 资本开支/扩产（万元）
    marketing_spend: float       # 市场推广支出

    # === 融资决策 ===
    loan_request: float          # 申请贷款金额（0=不贷）
    loan_repay: float            # 本期还款金额

    # === 决策理由（供日志显示）===
    reasoning: str               # 100字以内的决策摘要
    confidence: float            # 决策信心 0.0-1.0
```

当前仓库中的 `AgentIntent` 是旧版兼容结构，仍可作为默认策略的过渡格式；v3.0 的实现必须逐步迁移到包含 `product_id`、订单、合同和现金安全线的经营计划结构，详见 [2.8 玩家计划与 AI 决策](#28-玩家计划与-ai-决策)。

---

### 2.5 规则引擎：市场撮合算法

```
市场结算必须按产品、订单和时间顺序执行：

0. 计划校验
   - 产量不能超过有效产能；
   - 生产必须有足够的投入品、设备和能源；
   - 采购、研发、扩产和固定成本不能让企业产生不可解释的负现金；
   - 无法满足的计划要被拒绝或缩减，并记录原因。

1. 采购与生产排程
   - 先处理已到货的采购和已完成的生产批次；
   - 新采购进入在途队列，不可当天凭空使用；
   - 新生产消耗投入品，经过生产周期后才进入成品库存；
   - 良率决定合格产出，废品计入成本但不能正常销售。

2. 合同交付
   - 先按到期日处理合同订单；
   - 交付量不足时记录欠交、延期和违约金；
   - 合同价格、最低供货量和客户关系影响后续订单。

3. 现货撮合
   - 卖家按产品、质量、报价和交付能力排序；
   - 买家按报价、关系、质量要求和订单紧急度排序；
   - 成交价格由现货基准价、供需缺口、报价和合同关系共同决定；
   - 未售出产品留在对应产品库存，不得被其他产品或其他阶段自动消耗。

4. 外部需求消费
   - 下游产品必须由消费电子、汽车、工业、AI 等外部需求消耗；
   - 外部需求消费后才产生终端销售收入，防止下游永远只是买家；
   - 需求未满足时形成市场缺口、客户流失或下一期积压。

5. 财务结算
   - 收入、采购、生产、研发、扩产、固定成本、利息和违约金全部进入现金流；
   - 记录当日利润、现金变化、现金跑道、库存天数、销售率和订单满足率；
   - 付款失败会影响信用、供应关系和公司经营状态。

6. 竞争反馈
   - AI 企业只能看到其信息权限内的数据；
   - AI 根据玩家产量、报价、交付率和市场缺口调整下一日计划；
   - 交易结果和 AI 决策理由写入日报，形成下一轮可观察反馈。
```

核心指标定义：

- `销售率 = 已售数量 / 可售数量`，回答“我的货卖出去多少”；
- `订单满足率 = 按期交付数量 / 到期应交付数量`，回答“客户需求满足多少”；
- `库存天数 = 期末可售库存 / 预计日需求`，回答“库存还能撑多久”；
- `市场份额 = 指定产品与客户分段内的滚动销售额 / 该分段总销售额`，不能用单日全行业收入直接覆盖所有层级。

Demo 价格更新采用目标价平滑靠拢：供需比先映射到基础价的 0.65～1.35 倍，再以 20% 的速度向目标价移动，避免连续多日冲击造成不现实的指数级价格膨胀。

---

### 2.6 规则引擎：技术升级算法

```
研发不是当天花钱当天升级，而是一个有预算、周期和机会成本的项目：

tech_level 对应关系：
  1 = 180nm, 2 = 130nm, 3 = 90nm, 4 = 65nm, 5 = 45/40nm
  6 = 28nm,  7 = 14nm,  8 = 7nm,  9 = 5nm,  10 = 3nm

研发项目启动条件：
  1. 玩家或 AI 为项目分配研发预算；
  2. 企业有对应技术基础、研发人员和必要设备；
  3. 预算不能突破现金安全线，除非企业主动融资；
  4. 项目经过 5～30 天研发周期后才产生结果。

升级代价（¥万元，参考真实研发投入规模）：
  upgrade_cost = {
    1→2: 5000,   2→3: 8000,   3→4: 12000,
    4→5: 20000,  5→6: 50000,  6→7: 150000,
    7→8: 400000, 8→9: 800000, 9→10: 2000000
  }

rd_progress 每日增量：
  daily_progress = (rd_spend / rd_threshold[tech_level]) × yield_factor × policy_bonus
  yield_factor = 0.8 + 0.4×yield_rate（良率高则研发效率高）
  policy_bonus = 1.0 + 0.5×policy_support_level

项目完成后可以产生以下一种或多种结果：
  - 降低单位生产成本；
  - 提高良率和有效产出；
  - 解锁新的产品或客户市场；
  - 提高产品质量与售价上限；
  - 获得专利授权收入或供应关系优势。

技术等级对竞争力的影响：
  - 制造成本：production_cost × (1 - 0.08 × tech_level)
  - 产品溢价：sell_price_max × (1 + 0.12 × tech_level)
  - 市场准入：高端客户要求 tech_level >= 7
```

---

### 2.7 规则引擎：政策补贴与融资

```
政策补贴规则（参考"大基金"机制）：
  每10天结算一次政策补贴
  补贴资格：
    - 中游/上游企业
    - tech_level >= 5
    - rd_investment / revenue > 0.08（研发强度达标）
  补贴金额 = cash_flow × 0.15 × policy_support_level

贷款规则：
  基准利率 = 3.45%/年 → 换算为 0.0095%/天
  实际利率 = 基准利率 × (2 - credit_rating)
  最大贷款额 = cash × 3 × credit_rating
  信用评级更新：
    credit_rating = 0.4×(debt/equity < 2) + 0.3×按时还款 + 0.3×盈利能力

经营状态与破产：
  - cash runway < 5天 → 进入 distressed，供应商可能要求预付款；
  - 到期债务、工资、固定成本或关键采购连续无法支付 → 记录违约；
  - distressed 状态下仍无法获得贷款、投资或重组，且连续3天无法支付经营义务 → bankrupt；
  - 玩家企业 bankrupt → 本局结束；
  - AI 企业 bankrupt → 暂停其交易并由市场重新分配订单，不允许静默消失。

破产不是单纯的“现金小于0”，日报必须在破产前展示现金跑道、信用降级、供应商收紧和可能的补救方式。
```

### 2.8 玩家计划与 AI 决策

玩家与 AI 都提交同一种“经营计划”，但来源不同：

```json
{
  "production_plan": [{"product_id": "wafer_28nm", "quantity": 80}],
  "purchase_orders": [{"supplier_id": "UPSTREAM_A", "product_id": "wafer", "quantity": 90, "max_price": 2100}],
  "sales_plan": [{"segment": "consumer", "price": 14.2, "quantity": 70}],
  "contract_actions": [{"action": "accept", "contract_id": "CON_001"}],
  "rd_budget": 30000,
  "capex_budget": 50000,
  "loan_request": 0,
  "cash_reserve_target": 200000,
  "reasoning": "库存较低，先保障长期合同，再保留现金应对设备交付延迟。"
}
```

AI 决策流程：

1. 规则型基线根据库存天数、现金跑道、订单、价格和风险偏好生成合法计划；
2. LLM（可选）只调整战略目标和解释，不直接改写结算数字；
3. 规则引擎校验并裁剪非法计划；
4. 记录“AI 当时知道什么、做了什么、后来结果如何”，用于解释和长期策略。

第一版至少实现稳健型、激进型、研发型和投机型四种策略。AI 不应每一天完全随机，也不应所有企业使用同一套固定公式。

---

## 3. 数据库表结构设计

现有快照表继续保留，但闭环实现还必须补充以下事实记录：

- `products`：产品、投入配方、生产周期、单位、质量要求和基础价格；
- `orders`：合同/现货订单、数量、价格、交付日、已交付量、违约状态；
- `shipments`：在途货物、起运日、到达日、质量和损耗；
- `production_batches`：生产批次、投入、计划产量、合格产量、完成日和设备占用；
- `rd_projects`：研发项目、预算、进度、完成日和结果；
- `capex_projects`：设备/产线项目、预算、建设进度和上线产能；
- `company_finance_ledger`：每笔收入、采购、固定成本、研发、扩产、利息和违约金；
- `game_outcomes`：场景目标、玩家企业状态、破产原因和最终评分。

如果没有这些记录，系统只能保存“每天的结果”，无法解释订单为什么延期、现金为什么减少、AI 为什么改变策略，也无法可靠地复盘一局游戏。

```sql
-- 启用 sqlite-vec 扩展
-- SELECT load_extension('./vec0');

-- ================================================
-- 游戏实例表
-- ================================================
CREATE TABLE game_instances (
    game_id      TEXT PRIMARY KEY,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    current_day  INTEGER DEFAULT 1,
    game_speed   TEXT DEFAULT 'manual',  -- manual / auto_slow / auto_fast
    status       TEXT DEFAULT 'running', -- running / paused / ended
    seed         INTEGER,                -- 随机种子，用于复现
    config_json  TEXT                    -- 游戏配置快照（JSON）
);

-- ================================================
-- 公司状态表（每天快照）
-- ================================================
CREATE TABLE company_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id         TEXT NOT NULL,
    day             INTEGER NOT NULL,
    company_id      TEXT NOT NULL,
    -- 财务
    cash            REAL NOT NULL,
    debt            REAL NOT NULL,
    revenue_day     REAL NOT NULL,    -- 当天收入
    profit_day      REAL NOT NULL,    -- 当天利润
    credit_rating   REAL NOT NULL,
    -- 生产
    capacity        REAL NOT NULL,
    capacity_utilization REAL NOT NULL,
    inventory       REAL NOT NULL,
    production_volume    REAL NOT NULL,
    production_cost REAL NOT NULL,
    yield_rate      REAL NOT NULL,
    -- 技术
    tech_level      INTEGER NOT NULL,
    rd_progress     REAL NOT NULL,
    patent_count    INTEGER NOT NULL,
    -- 市场
    market_share    REAL NOT NULL,
    brand_reputation REAL NOT NULL,
    order_backlog   REAL NOT NULL,
    -- 原始状态JSON（完整CompanyState备份）
    state_json      TEXT NOT NULL,
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);
CREATE INDEX idx_snapshot_lookup ON company_snapshots(game_id, day, company_id);

-- ================================================
-- 市场状态表（每天快照）
-- ================================================
CREATE TABLE market_snapshots (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id               TEXT NOT NULL,
    day                   INTEGER NOT NULL,
    chip_demand           REAL,
    chip_spot_price       REAL,
    wafer_spot_price      REAL,
    equipment_lead_time   INTEGER,
    equipment_price_index REAL,
    usd_cny_rate          REAL DEFAULT 7.2,
    policy_support_level  REAL,
    tech_restriction_level REAL,
    geopolitical_tension  REAL,
    state_json            TEXT NOT NULL,
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);

-- ================================================
-- 交易记录表
-- ================================================
CREATE TABLE transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id         TEXT NOT NULL,
    day             INTEGER NOT NULL,
    seller_id       TEXT NOT NULL,
    buyer_id        TEXT NOT NULL,
    product_type    TEXT NOT NULL,   -- wafer / chip / equipment / material
    quantity        REAL NOT NULL,
    unit_price      REAL NOT NULL,
    currency        TEXT NOT NULL,   -- CNY / USD
    total_value     REAL NOT NULL,
    transaction_type TEXT NOT NULL,  -- spot / contract / emergency
    status          TEXT NOT NULL,   -- completed / partial / failed
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);

-- ================================================
-- Agent 决策记录表
-- ================================================
CREATE TABLE agent_decisions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id         TEXT NOT NULL,
    day             INTEGER NOT NULL,
    company_id      TEXT NOT NULL,
    intent_json     TEXT NOT NULL,   -- AgentIntent 完整JSON
    reasoning       TEXT NOT NULL,   -- 决策理由文本
    confidence      REAL NOT NULL,
    tokens_used     INTEGER,         -- LLM token消耗记录
    latency_ms      INTEGER,         -- 响应时间记录
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);
CREATE INDEX idx_decision_lookup ON agent_decisions(game_id, day, company_id);

-- ================================================
-- 事件日志表
-- ================================================
CREATE TABLE game_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id         TEXT NOT NULL,
    day             INTEGER NOT NULL,
    event_id        TEXT NOT NULL,   -- 事件模板ID
    event_type      TEXT NOT NULL,   -- policy / supply_shock / demand_shock / tech / geopolitical / news
    source          TEXT NOT NULL,   -- local_pool / news_api / player_trigger
    title           TEXT NOT NULL,
    description     TEXT NOT NULL,
    raw_news_text   TEXT,            -- 原始新闻文本（若来自新闻API）
    relevance_score REAL,            -- Agent评估的相关度 0.0-1.0
    absurdity_score REAL,            -- Agent评估的荒谬度 0.0-1.0（>0.7则替换）
    replaced_by     TEXT,            -- 若被替换，指向替换后的事件ID
    affected_companies TEXT,         -- JSON数组，受影响公司ID
    effects_json    TEXT NOT NULL,   -- {metric: delta} 格式的影响参数
    duration_days   INTEGER DEFAULT 1,
    is_active       BOOLEAN DEFAULT 1,
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);

-- ================================================
-- Agent 向量记忆表（sqlite-vec）
-- ================================================
CREATE VIRTUAL TABLE agent_memories USING vec0(
    embedding float[1536]  -- OpenAI text-embedding-3-small 维度
);

-- 记忆元数据表（与向量表关联）
CREATE TABLE agent_memory_meta (
    rowid           INTEGER PRIMARY KEY,  -- 与 agent_memories.rowid 对应
    game_id         TEXT NOT NULL,
    company_id      TEXT NOT NULL,
    day             INTEGER NOT NULL,
    memory_type     TEXT NOT NULL,  -- decision / event_response / market_observation
    content         TEXT NOT NULL,  -- 记忆的文本描述
    outcome         TEXT,           -- 该决策的后续结果（延迟填写）
    outcome_score   REAL,           -- 结果评分 -1.0(很差) 到 1.0(很好)
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);

-- ================================================
-- 存档表
-- ================================================
CREATE TABLE save_slots (
    slot_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id         TEXT NOT NULL,
    save_name       TEXT NOT NULL,
    saved_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    day             INTEGER NOT NULL,
    thumbnail_json  TEXT,           -- 存档时的关键指标快照（用于存档预览）
    full_state_json TEXT NOT NULL,  -- 完整游戏状态JSON
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);

-- ================================================
-- 关系网络表
-- ================================================
CREATE TABLE company_relations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id     TEXT NOT NULL,
    day         INTEGER NOT NULL,
    company_a   TEXT NOT NULL,
    company_b   TEXT NOT NULL,
    trust_score REAL NOT NULL DEFAULT 0.5,
    trade_volume_ttm REAL DEFAULT 0,   -- 近期交易量
    relation_type TEXT DEFAULT 'trade', -- trade / competitor / strategic
    FOREIGN KEY (game_id) REFERENCES game_instances(game_id)
);
```

---

## 4. 阶段一：项目初始化

### 4.1 项目目录结构

```
chip_simulation/
├── backend/
│   ├── main.py                  # FastAPI 入口
│   ├── config.py                # 游戏配置常量
│   ├── database/
│   │   ├── db.py                # SQLite 连接管理
│   │   ├── models.py            # Pydantic 模型
│   │   └── init_db.py           # 建表 + 初始数据注入
│   ├── engine/
│   │   ├── market_engine.py     # 市场撮合规则引擎
│   │   ├── tech_engine.py       # 技术升级引擎
│   │   ├── policy_engine.py     # 政策补贴/融资引擎
│   │   └── event_engine.py      # 事件触发引擎
│   ├── agents/
│   │   ├── graph.py             # LangGraph 状态图定义
│   │   ├── supervisor.py        # Supervisor Agent
│   │   ├── company_agent.py     # 通用公司 Agent（参数化角色）
│   │   ├── news_filter_agent.py # 新闻过滤 Agent
│   │   ├── prompts/
│   │   │   ├── supervisor.txt
│   │   │   ├── upstream.txt
│   │   │   ├── midstream.txt
│   │   │   ├── downstream.txt
│   │   │   └── news_filter.txt
│   │   └── memory.py            # 向量记忆读写
│   ├── api/
│   │   ├── routes.py            # REST 路由
│   │   └── websocket.py         # WebSocket 处理
│   └── events/
│       ├── event_pool.py        # 本地事件池（约100条）
│       └── news_adapter.py      # 新闻API接入 + Agent过滤
├── frontend/
│   ├── index.html
│   ├── css/
│   │   └── main.css
│   └── js/
│       ├── main.js              # 入口
│       ├── charts.js            # ECharts 图表
│       ├── network.js           # 产业链网络图
│       └── websocket.js         # WebSocket 客户端
├── data/
│   ├── initial_companies.json   # 9家公司初始状态
│   ├── initial_market.json      # 市场初始状态
│   └── event_pool.json          # 事件池（100条）
├── tests/
│   └── test_market_engine.py
├── requirements.txt
└── README.md
```

### 4.2 安装命令

```bash
pip install fastapi uvicorn[standard] langgraph langchain-openai \
            sqlite-vec pydantic python-dotenv aiohttp requests \
            numpy pytest

# 下载 sqlite-vec 扩展（Linux/macOS）
wget https://github.com/asg017/sqlite-vec/releases/latest/download/vec0.so
```

### 4.3 FastAPI 启动代码骨架

```python
# backend/main.py
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from database.db import init_database
from api.routes import router as api_router
from api.websocket import manager

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_database()
    yield

app = FastAPI(title="电子产业链模拟", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"])
app.include_router(api_router, prefix="/api")
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")

@app.websocket("/ws/game/{game_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str):
    await manager.connect(websocket, game_id)
    try:
        while True:
            data = await websocket.receive_json()
            # 客户端心跳/控制消息处理
    except WebSocketDisconnect:
        manager.disconnect(websocket, game_id)

# REST 路由骨架（在 api/routes.py 中实现）
# POST /api/game/new        - 新建游戏
# POST /api/game/{id}/step  - 推进一天
# POST /api/game/{id}/auto  - 切换自动播放
# POST /api/game/{id}/save  - 存档
# POST /api/game/{id}/load  - 读档
# POST /api/game/{id}/event - 玩家触发事件（观察者干预）
# GET  /api/game/{id}/state - 获取当前状态
# GET  /api/game/{id}/history/{company_id} - 获取公司历史
```

---

## 5. 阶段二：LangGraph 多智能体实现

本阶段只能在规则型 AI 和玩家经营计划闭环通过验收后开始。LLM 的职责是生成或修正高层策略意向、解释决策和生成日报；市场价格、库存、订单、现金和破产状态仍由确定性规则引擎负责。

### 5.1 LangGraph 状态图设计

```
游戏每日循环（DAY LOOP）：

[每日开始]
     ↓
[读取玩家企业状态、市场信号和到期订单]
     ↓
[玩家提交经营计划]
     ↓
[AI 企业生成并提交合法计划]
     ↓
[计划校验与资源锁定]
     ↓
[采购、生产、运输、合同交付、现货撮合和外部需求消费]
     ↓
[财务结算、研发/扩产进度、信用和破产检查]
     ↓
[写入决策、交易、现金流、订单和状态快照]
     ↓
[日报与 WebSocket 推送]
     ↓
[每日结束]
```

### 5.2 System Prompt 模板

---

#### Supervisor Agent Prompt

```
你是"中国芯片产业链"模拟游戏的市场协调者，负责：
1. 在每日循环开始时，向所有公司 Agent 广播当日市场状态摘要
2. 在所有 Agent 决策完成后，生成一份简洁的"产业日报"（200字以内）

你只负责协调和播报，不做任何具体商业决策，也不直接干预公司行为。

【当日市场数据】
{market_state_summary}

【今日活跃事件】
{active_events_list}

请生成一份"产业日报"，用新闻播报风格写出：
- 今日市场核心动向（价格、供需、技术动态）
- 值得关注的公司动态（若有重大决策）
- 对明日的市场展望

输出格式：
{
  "daily_report": "...",
  "market_sentiment": "optimistic/neutral/pessimistic",
  "key_risks": ["...", "..."]
}
```

---

#### 上游 Agent Prompt（材料/设备供应商）

```
你是 {company_name}，中国{company_desc}的代表性企业。

【你的角色定位】
你处于芯片产业链上游，主要客户是中游的芯片制造厂（{main_customers}）。
你的核心竞争力在于：{core_competence}
你的弱点在于：{main_weakness}

【当前公司状态】
- 可用资金：¥{cash}万元
- 当前负债：¥{debt}万元（信用评级：{credit_rating:.0%}）
- 产品库存：{inventory}万{unit}
- 产能利用率：{capacity_utilization:.0%}
- 当前技术等级：{tech_level}（对应{process_node}）
- 研发进度：{rd_progress:.0%}（升级需达100%，还需¥{rd_needed}万）
- 主要客户信任度：{customer_relations_summary}

【当日市场环境】
- {product_type}现货价：¥{spot_price}/片
- 市场总需求：{market_demand}万片
- 供需比：{supply_demand_ratio:.2f}（>1为供过于求）
- 今日活跃事件：{active_events}

【你的策略倾向】
- 风险偏好：{risk_appetite:.0%}（{risk_description}）
- 研发优先级：{rd_priority:.0%}
- 当前财务压力：{financial_pressure}

【历史决策参考】（来自长期记忆检索，最相似的3次历史场景）
{memory_context}

【决策指令】
基于以上信息，给出今日决策意向。注意：
1. 定价策略需考虑库存水平和客户关系
2. 研发投入需平衡现金流压力
3. 如果库存过高（>15天产量）应考虑降价促销
4. 如果某客户信任度低于0.3，应优先修复关系

严格按以下 JSON 格式输出，不要输出任何其他内容：
{
  "company_id": "{company_id}",
  "day": {day},
  "production_volume": <数字，万片，0到{max_capacity}>,
  "capacity_utilization_target": <0.0到1.0>,
  "purchase_orders": [
    {"supplier_id": "<ID>", "product": "<品名>", "quantity": <数量>, "max_price": <最高可接受价¥>}
  ],
  "sell_price": <报价¥/片>,
  "sell_quantity": <愿意出售量，万片>,
  "priority_customers": ["<company_id>"],
  "rd_spend": <本期研发支出，万元>,
  "capex_spend": <资本开支，万元>,
  "marketing_spend": <市场推广，万元>,
  "loan_request": <申请贷款，0=不贷，万元>,
  "loan_repay": <本期还款，万元>,
  "reasoning": "<决策理由，100字以内>",
  "confidence": <0.0到1.0>
}
```

---

#### 中游 Agent Prompt（芯片制造/设计）

```
你是 {company_name}，中国{company_desc}的代表性企业。

【你的角色定位】
你处于芯片产业链中游，是整个产业链的核心节点。
- 上游供应商：{upstream_suppliers}（你需要向他们采购）
- 下游客户：{downstream_customers}（他们向你采购芯片）
- 海外竞争压力：来自台积电（¥{tsmc_price}/片）和其他晶圆厂

【当前公司状态】
{full_company_state}

【上游今日报价】（上游 Agent 已完成决策）
{upstream_quotes_table}

【当日市场环境】
{market_state_full}

【技术代差分析】
你当前工艺节点：{process_node}
市场主流需求节点：{market_demanded_node}
技术代差：{tech_gap}代（每代代差导致{gap_cost}%的价格劣势）

【历史决策参考】
{memory_context}

【决策指令】
你需要同时做出：
1. 向上游采购决策（价格、数量、供应商选择）
2. 生产计划（产能分配、良率优化投入）
3. 向下游报价决策
4. 研发投入（追赶技术代差 vs 巩固现有节点）

关键考量：
- 与外资竞争时，价格不能高于台积电同等工艺报价的 110%，否则客户流失
- 出口管制事件期间（tech_restriction_level > 0.5），EUV 设备采购受阻，研发进度降速
- 政策补贴在 policy_support_level > 0.6 时可显著覆盖研发成本

严格按 AgentIntent JSON 格式输出，不要输出任何其他内容。
```

---

#### 下游 Agent Prompt（封测/分销）

```
你是 {company_name}，中国{company_desc}。

【你的角色定位】
你处于产业链下游，直接面向终端市场（消费电子、汽车、工业等）。
- 上游芯片供应商：{chip_suppliers}
- 最终市场：{end_markets}（需求弹性：{demand_elasticity}）

【当前公司状态】
{full_company_state}

【中游今日报价】
{midstream_quotes_table}

【终端市场需求信号】
- 消费电子需求：{consumer_demand_trend}
- 汽车/工业需求：{auto_industrial_trend}
- 海外订单：{overseas_demand}（美元计价，¥{usd_cny_rate}汇率）
- AI/算力需求（来自{ai_customer}等）：{ai_demand_trend}

【历史决策参考】
{memory_context}

【决策指令】
你的核心任务是在供需错配中寻找套利或稳健经营机会：
- 若供不应求：提前锁定中游长协，溢价出售给终端
- 若供过于求：压低采购价，建立库存优势
- 关注汇率变化对出口业务的影响

严格按 AgentIntent JSON 格式输出，不要输出任何其他内容。
```

---

### 5.3 新闻过滤 Agent Prompt

```
你是"产业链模拟游戏"的新闻编辑 AI，负责评估真实新闻是否适合作为游戏事件。

【评估标准】

1. 相关度（relevance_score 0.0-1.0）
   - 0.8-1.0：直接涉及半导体/芯片/电子材料/设备行业
   - 0.5-0.8：涉及科技/制造业，与芯片有间接关联
   - 0.0-0.5：与产业链基本无关

2. 荒谬度（absurdity_score 0.0-1.0）
   判断标准——以下情形荒谬度高：
   - 涉及战争、极端政治事件（游戏不适合模拟）
   - 涉及具体真实人物的负面新闻（避免影射）
   - 经济影响幅度极端（如"全球芯片产量减少99%"）
   - 事件背景与游戏世界观不符
   荒谬度 > 0.7 时，应生成替代事件

3. 替代事件生成规则
   若需替代，从同类事件模板中选择，保留新闻的"类型感"：
   - 供应冲击新闻 → 替换为"某材料供应紧张"事件
   - 政策新闻 → 替换为"行业补贴政策调整"事件
   - 技术突破新闻 → 替换为"某企业技术研发进展"事件
   - 需求变化新闻 → 替换为"终端市场需求波动"事件

【待评估新闻】
标题：{news_title}
内容：{news_content}
来源：{news_source}
发布时间：{news_time}

【已有游戏状态（供参考）】
当前游戏第 {day} 天
市场情绪：{market_sentiment}
近期活跃事件：{recent_events}

请输出 JSON（不要输出任何其他内容）：
{
  "relevance_score": <0.0-1.0>,
  "absurdity_score": <0.0-1.0>,
  "use_original": <true/false>,
  "evaluation_reason": "<50字以内的评估理由>",
  "game_event": {
    "event_type": "<policy/supply_shock/demand_shock/tech/geopolitical>",
    "title": "<游戏内事件标题，15字以内>",
    "description": "<游戏内事件描述，60字以内>",
    "affected_companies": ["<company_id>"],
    "effects": {
      "<metric_name>": <delta值，如 "chip_spot_price": 0.08 表示涨价8%>
    },
    "duration_days": <1-5>
  }
}
```

---

## 6. 阶段三：前端页面开发

### 6.1 技术要求

- 使用 ECharts 5.x（CDN 引入）
- WebSocket 实时接收后端推送
- 产业链网络图：展示玩家企业、AI 企业、产品流向和在途订单
- 玩家计划面板：三个部门分别展示产量/库存、采购/报价/合同、研发/扩产/贷款
- 计划校验：提交前提示投入不足、现金跑道过短、产能超限和合同违约风险
- 折线图：展示价格、库存天数、订单满足率、利润、现金跑道和技术进度
- 公司详情面板：点击节点查看 AI 决策、库存、订单、产能、现金和策略原因
- 日报与因果链：展示“今日发生了什么、为什么、预计何时影响玩家”
- 控制面板：下一步 / 自动播放 / 暂停 / 重置 / 存档读档
- 事件日志：区分本地事件、新闻事件、合同事件和玩家触发事件

### 6.2 WebSocket 消息格式

```json
// 后端 → 前端（每日结算后推送）
{
  "type": "day_end",
  "day": 15,
  "market": { "chip_spot_price": 12.5, "chip_demand": 1200 },
  "companies": [
    {
      "id": "MID_A",
      "name": "中芯国际",
      "cash": 5800000,
      "market_share": 0.38,
      "tech_level": 6,
      "decision_summary": "扩大28nm产能，维持价格竞争策略"
    }
  ],
  "transactions": [...],
  "events": [...],
  "daily_report": "今日芯片现货价上涨3.2%..."
}
```

### 6.3 玩家经营计划 API

```json
// 前端 → 后端（玩家提交下一日经营计划）
POST /api/game/{id}/plan
{
  "production_plan": [{"product_id": "wafer_28nm", "quantity": 80}],
  "purchase_orders": [{"supplier_id": "UPSTREAM_A", "product_id": "wafer", "quantity": 90, "max_price": 2100}],
  "sales_plan": [{"segment": "consumer", "price": 14.2, "quantity": 70}],
  "contract_actions": [{"action": "accept", "contract_id": "CON_001"}],
  "rd_budget": 30000,
  "capex_budget": 50000,
  "loan_request": 0,
  "cash_reserve_target": 200000
}

// 后端返回计划校验结果，不直接推进游戏
{
  "valid": true,
  "warnings": ["第5天现金跑道可能低于安全线"],
  "forecast": {"cash_after_settlement": 5200000, "inventory_days": 8.4}
}
```

`POST /api/game/{id}/step` 只负责执行已经确认的玩家计划、AI 计划和市场结算。原有 `/intervene` 接口保留给后续政策或事件模式，不再承担玩家日常经营。

已实现的观察接口：

- `GET /api/game/{id}/decisions`：读取各 AI 企业的经营计划和决策理由；
- `GET /api/game/{id}/ledger`：读取玩家企业现金流明细。

---

## 7. 阶段四：进阶特性

### 7.1 本地事件池（100条，分类）

事件池结构示例（存于 `data/event_pool.json`）：

```json
[
  {
    "event_id": "EVT_001",
    "category": "supply_shock",
    "subcategory": "material",
    "probability_base": 0.05,
    "title": "特种气体供应收紧",
    "description": "国内某主要特种气体厂商产能受限，光刻用氟化氩供应量下降约15%",
    "trigger_conditions": {
      "tech_restriction_level_min": 0.0,
      "market_day_min": 5
    },
    "effects": {
      "UPSTREAM_C.inventory": -0.15,
      "market.wafer_spot_price": 0.05,
      "affected_tiers": ["upstream", "midstream"]
    },
    "duration_days": 3,
    "news_template": "受[地区]供应链因素影响，芯片制造关键原材料[材料名]出现阶段性供应紧张..."
  },
  {
    "event_id": "EVT_010",
    "category": "policy",
    "title": "大基金三期追加投资",
    "description": "国家集成电路产业投资基金三期向多家中游制造企业追加战略投资",
    "effects": {
      "market.policy_support_level": 0.2,
      "MID_A.cash": 500000,
      "MID_B.cash": 200000
    },
    "duration_days": 1
  }
]
```

### 7.2 向量记忆检索（Agent 长期记忆）

```python
# agents/memory.py

async def store_decision_memory(company_id: str, day: int, 
                                 intent: AgentIntent, market_state: MarketState):
    """将决策场景向量化存储"""
    memory_text = f"""
    第{day}天，{company_id}决策：
    市场价格={market_state.chip_spot_price}，供需比={supply_demand_ratio}
    选择产量={intent.production_volume}，定价={intent.sell_price}
    研发投入={intent.rd_spend}万，理由：{intent.reasoning}
    """
    embedding = await get_embedding(memory_text)
    # 写入 sqlite-vec

async def retrieve_similar_memories(company_id: str, current_context: str, 
                                     top_k: int = 3) -> str:
    """检索相似历史场景，注入 Prompt"""
    query_embedding = await get_embedding(current_context)
    # sqlite-vec KNN 查询
    # 返回格式化的记忆摘要供 Prompt 使用
    
    results = []
    for memory in similar_memories:
        if memory.outcome_score is not None:
            outcome_desc = "效果良好" if memory.outcome_score > 0.3 else \
                           "效果一般" if memory.outcome_score > -0.3 else "效果较差"
            results.append(f"- 第{memory.day}天类似场景：{memory.content}→{outcome_desc}")
    return "\n".join(results) if results else "暂无相关历史记录"

async def update_memory_outcome(rowid: int, actual_profit_delta: float):
    """延迟更新决策结果（次日结算后回填）"""
    outcome_score = min(1.0, max(-1.0, actual_profit_delta / 10000))
    # 更新 agent_memory_meta.outcome_score
```

---

## 8. 输出规范

### 8.1 关键依赖安装

```bash
# 核心依赖
pip install fastapi==0.115.0 uvicorn[standard]==0.30.0
pip install langgraph==0.2.0 langchain-openai==0.2.0
pip install sqlite-vec==0.1.6
pip install pydantic==2.8.0 python-dotenv aiohttp

# 开发依赖
pip install pytest pytest-asyncio httpx
```

### 8.2 环境变量（.env）

```
# LLM 配置
OPENAI_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini        # 推荐：成本低，速度快
LLM_TEMPERATURE=0.7

# 新闻 API（阶段四）
NEWS_API_KEY=...              # NewsAPI.org
GNEWS_API_KEY=...             # gnews.io

# 游戏配置
GAME_DB_PATH=./data/game.db
AUTO_PLAY_INTERVAL_SEC=10     # 自动播放间隔
MAX_CONCURRENT_AGENTS=3       # 并发Agent数量

# 汇率（固定，可定期更新）
USD_CNY_RATE=7.2
```

### 8.3 编码约定

- 所有金额计算使用 `Decimal` 类型，避免浮点误差
- 所有 Agent LLM 调用包裹 `try/except`，失败时使用规则引擎的默认策略兜底
- 每轮 LLM 调用记录 token 消耗和延迟（`agent_decisions` 表），便于成本控制
- 数据库写入使用事务（`BEGIN/COMMIT`），确保每日状态原子性更新
- WebSocket 推送先推摘要（<2KB），用户点击详情时再通过 REST 拉取完整数据

---

## 9. 第一性原理闭环验收

### 9.1 必须成立的因果链

以下场景是实现前的最小验收用例：

```text
玩家企业是中游晶圆厂，初始有现金、产线、硅片库存和一份下游合同。

第1天：玩家把产量降低20%，同时不增加采购。
第2天：可交付库存下降，上游收到的采购订单减少，AI 上游企业降低报价或开工率。
第3天：玩家合同仍有交付义务；若库存不足，系统产生欠交、违约金和客户满意度下降。
第4天：下游库存下降，外部需求未被满足，现货价格和替代品需求发生变化。
第5天：竞争企业根据缺口提高产量、锁定供应商或抬高报价；玩家可以依据日报调整下一轮计划。
```

验收时必须能够回答：每个状态变化由哪一笔计划、订单、物料、事件或财务记录造成；如果不能回答，就说明链路仍然依赖不可解释的随机变化。

### 9.2 当前实现审计（2026-08-29）

| 第一性原理问题 | 当前实现检查 | 结论 |
|---|---|---|
| 玩家能否改变企业状态？ | 玩家可通过三个部门提交计划、校验并推进，前端经营抽屉已接入 | **成立** |
| 产品是否有真实投入和产出？ | Demo 产品目录、投入消耗、生产批次和良率已接入；产品目录还未外置 | **部分成立** |
| 是否存在最终需求消费？ | 封装芯片可由外部终端需求消费并产生收入 | **成立** |
| 订单是否有交付周期？ | 采购订单、在途货物、到货付款、欠交、逾期和最小销售合同履约已实现 | **成立，待平衡** |
| 玩家和 AI 的支出是否完整？ | 生产、采购、研发、扩产、营销、固定成本、利息和现金流明细已接入 | **成立，待平衡** |
| AI 是否根据竞争结果反应？ | 规则型 AI 会读取库存、订单、现金和价格；玩家行为影响下一轮状态，LLM 记忆未接入 | **部分成立** |
| 研发是否形成长期选择？ | Demo 研发项目有预算、进度、周期和完成效果；失败风险和多项目竞争未实现 | **部分成立** |
| 破产是否能结束游戏？ | 后端有现金跑道、连续未付款和玩家企业破产状态，前端会进入失败终态 | **成立** |
| 事件是否持续生效？ | 事件保存了 `duration_days`，但当前只在触发日应用一次 | **断裂** |
| 玩家能否理解结果？ | 日报、现金流桥、库存流转、合同履约、AI 动作和季度结果均可见 | **成立，待试玩优化** |

因此，当前仓库已经形成可测试的单企业季度 MVP 闭环：玩家身份、三部门经营、销售合同、每日结算、AI 反馈、季度目标和前端交互已经完成；事件持续时间、更多市场段、LLM 和参数平衡仍属于后续迭代。

### 9.3 后续迭代顺序

1. **真实试玩**：观察新玩家是否能理解模板、每日计划、延迟反馈和现金流桥。
2. **数值平衡**：比较九个模板在 90 天内的现金跑道、利润、履约率、交易量和破产原因。
3. **合同深度**：明确合同机会刷新、取消窗口、取消成本和客户关系反馈。
4. **市场与 AI**：加入消费电子、汽车电子、工业控制等市场段，以及更明显的 AI 反应时间线。
5. **持续事件**：让事件按持续天数生效并在到期时结算，补充更多可复盘新闻。
6. **扩展内容**：最后评估多产品、更多场景、LLM 解释、长期记忆和自由地图。

*文档版本：v3.0（历史领域设计） | 当前产品决策：[PRD v4.1](./PRD.md) | 实现状态审计截至2026-08-29 | 游戏内数据仅用于模拟，不构成投资建议*
