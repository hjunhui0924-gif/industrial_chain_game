# 电子产业链模拟游戏 — 完整设计文档 v2.0

> 以中国芯片产业链为原型的多智能体经济模拟游戏

---

## 目录

1. [项目概述与设计哲学](#1-项目概述与设计哲学)
2. [阶段 0：数据结构与规则引擎](#2-阶段-0数据结构与规则引擎)
3. [数据库表结构设计](#3-数据库表结构设计)
4. [阶段一：项目初始化](#4-阶段一项目初始化)
5. [阶段二：LangGraph 多智能体实现](#5-阶段二langgraph-多智能体实现)
6. [阶段三：前端页面开发](#6-阶段三前端页面开发)
7. [阶段四：进阶特性](#7-阶段四进阶特性)
8. [输出规范](#8-输出规范)

---

## 1. 项目概述与设计哲学

### 1.1 背景

这是一个基于多智能体（Multi-Agent）的中国电子产业链经济模拟游戏。以真实的中国芯片产业公司为原型（华为海思、中芯国际、长江存储、华虹半导体等），还原上中下游的竞争博弈。用户作为"产业观察员"，可以观察并施加有限干预。

### 1.2 设计哲学

**确定性原则**：市场结算由 Python 规则引擎执行，结果100%确定可复现，LLM 只输出"意向"，不参与数值计算。

**现实锚定原则**：公司属性、市场规模、技术代差均参照真实产业数据，增强沉浸感。

**新闻过滤原则**：真实新闻经 Agent 评估"可信度"与"相关度"后才影响游戏，荒谬新闻自动替换为同类事件。

**货币原则**：中国公司（含台湾公司）财务数据以人民币（¥）计；外国公司以美元（$）计；跨境交易按当日汇率换算（游戏内固定汇率 1 USD = 7.2 CNY）。

---

## 2. 阶段 0：数据结构与规则引擎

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

> 外资关联方不受玩家直接控制，仅通过"市场信号"和"随机事件"影响游戏。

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

---

### 2.5 规则引擎：市场撮合算法

```
市场撮合规则（Python 确定性执行）：

1. 价格排序
   买家按出价从高到低排列；卖家按报价从低到高排列。

2. 供需撮合
   a. 如果总供给 >= 总需求：
      - 所有买家需求满足
      - 成交价 = 买家出价（或协商价）
      - 未售出库存转入卖家库存
   b. 如果总供给 < 总需求：
      - 按以下权重分配（避免价高者通吃）：
        分配比例 = 0.6×出价排名权重 + 0.4×关系信任权重
      - 未获满足的买家订单转为 backlog

3. 成交价格计算
   transaction_price = spot_price × (1 + premium_factor)
   premium_factor = 0.3×(demand/supply - 1) 当供不应求时
   premium_factor = -0.2×(supply/demand - 1) 当供过于求时（有下限 -0.3）

4. 关系更新
   成功交易：trust_score += 0.02
   违约/断供：trust_score -= 0.15
   信任分影响下一轮分配权重

5. 破产判定
   cash < 0 且 credit_rating < 0.3 且 loan_request 被拒绝 → 公司破产
   破产公司退出市场，市场份额重新分配
```

---

### 2.6 规则引擎：技术升级算法

```
技术升级规则：

tech_level 对应关系：
  1 = 180nm, 2 = 130nm, 3 = 90nm, 4 = 65nm, 5 = 45/40nm
  6 = 28nm,  7 = 14nm,  8 = 7nm,  9 = 5nm,  10 = 3nm

升级条件（同时满足）：
  1. rd_progress >= 1.0
  2. cash > upgrade_cost[tech_level]
  3. 已购入所需设备（equipment_requirement 满足）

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
```

---

## 3. 数据库表结构设计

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

### 5.1 LangGraph 状态图设计

```
游戏每日循环（DAY LOOP）：

[每日开始]
     ↓
[Supervisor: 广播市场状态]
     ↓
[并发执行 —— 上游Agent × 3]  ← 彼此独立，并发
     ↓（等待所有上游完成）
[并发执行 —— 中游Agent × 3]  ← 等上游报价后并发
     ↓（等待所有中游完成）
[并发执行 —— 下游Agent × 3]  ← 等中游报价后并发
     ↓
[市场结算引擎（Python，确定性）]
     ↓
[状态更新 → 写入数据库]
     ↓
[事件引擎：触发/检查随机事件]
     ↓
[Supervisor: 生成每日播报]
     ↓
[WebSocket 推送前端]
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
- 产业链网络图：ECharts `graph` 类型，展示9家公司节点 + 交易边
- 折线图：多系列，展示价格/库存/利润趋势（最近30天滑动窗口）
- 控制面板：下一步 / 自动播放(1x/2x/5x) / 暂停 / 重置 / 存档读档
- 公司详情面板：点击节点弹出详细指标 + 当日决策理由
- 事件日志：右侧滚动列表，区分来源（本地事件/真实新闻/玩家触发）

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

### 6.3 玩家干预 API

```json
// 前端 → 后端（玩家触发事件）
POST /api/game/{id}/intervene
{
  "action": "trigger_event",
  "event_id": "supply_crisis",   // 从预设事件列表选择
  "target_company": "UPSTREAM_B" // 可选，针对特定公司
}

// 可触发的预设干预事件
{
  "supply_crisis":     "触发原材料供应危机",
  "policy_boost":      "政府加大补贴力度",
  "tech_sanction":     "出口管制升级",
  "demand_surge":      "AI算力需求爆发",
  "market_crash":      "下游消费电子需求骤降",
  "company_inject":    "向指定公司注资¥50亿"
}
```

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

*文档版本：v2.0 | 参考产业数据截至2024年 | 游戏内数据仅用于模拟，不构成投资建议*
