# 电子产业链模拟游戏

一个以中国电子产业链为背景的单企业经营模拟游戏。玩家经营一家企业，决定产量、采购、报价、合同、研发、扩产和融资；其他上下游与竞争公司由 AI 驱动。玩家的决策会通过库存、交付周期和价格变化，在数天内传导到整个产业链。

当前版本是可交付的 MVP Demo。实现状态以 [PRD.md](./PRD.md) 和 [PROJECT_PROGRESS.md](./PROJECT_PROGRESS.md) 为准，旧版领域模型与历史审计保留在 [chip_supply_chain_game_design.md](./chip_supply_chain_game_design.md) 中。

## 项目状态

> 当前项目仍在持续完善中，目标版本是“单企业经营 + AI 产业链博弈”，而不是单纯的产业观察面板。
>
> 已完成基础：规则引擎骨架、游戏状态推进、地图化前端、合同履约、季度结果、趋势/事件/存档面板、SQLite 持久化。
>
> 下一阶段：真实玩家试玩、不同企业模板的数值平衡、事件持续时间、市场细分和更多 AI 策略；LLM、多人联机和复杂部门系统不属于当前 MVP。

> 最近已完成：玩家可自定义企业名称、选择企业经营模板并查看约 90 天现金跑道；季度目标计算、合同履约、结构化结算和结局页面已经接入，下一步重点是试玩与数值平衡。

## 当前可用能力

- 基础产业链公司状态模拟
- 每日市场推进与事件触发
- 园区地图式前端展示
- 公司详情侧边栏
- 市场趋势与事件日志底部抽屉
- 本地 SQLite 数据存储
- 存档、读档、删除存档
- 合同机会、接受/拒绝/取消、优先履约、部分交付与违约金
- 90 天季度目标、评分、季度完成和破产结局
- WebSocket 推送日推进更新

## 游戏循环

每个经营日只能推进一次：

```text
观察市场与企业状态
  → 编辑经营计划
  → 校验资源、现金、产能和合同风险
  → 提交计划
  → AI 同步决策
  → 结算采购、生产、交付、销售、研发和资金
  → 查看现金流桥、库存流转、AI 反应和风险
  → 进入下一天
```

只有提交合法计划后才能推进。第 90 天结算后进入季度结果页；玩家企业破产则立即结束本局。

## 目标玩法

- 玩家企业经营（三部门：生产运营、供应链与市场、研发与资金）
- AI 企业决策与上下游反馈
- 分产品的物料流、订单、库存和交付周期
- 现金流、信用评级和玩家企业破产终局

Demo 新局采用季度现金压力：每家企业按自身正常开工烧钱率配置约 90 天现金跑道；扩大生产、研发、扩产或还贷都会缩短跑道，销售收入和融资可以恢复跑道。玩家创建时可以自定义企业名称，并选择一个经营模板；当前场景总时长为 90 天。

## 技术栈

- Backend: FastAPI, Uvicorn, Pydantic, SQLite
- Frontend: Three.js 0.185.1（OrthographicCamera + GLTFLoader）、Vite 6、TypeScript、HTML、CSS、Vanilla JavaScript、ECharts 6.1（本地打包）
- Runtime: Python 3.12+

## 本地运行

### 1. 安装依赖

```bash
pip install -r requirements.txt
cd frontend
npm install
npm run build
cd ..
```

### 2. 启动项目

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 3. 打开页面

浏览器访问：

```text
http://127.0.0.1:8000
```

## 项目结构

```text
backend/     FastAPI 接口、规则引擎、数据库逻辑
frontend/    页面、样式与前端交互脚本
data/        SQLite 数据文件目录（运行后生成）
```

## 数据与提交说明

项目运行后会在 `data/` 下生成本地数据库文件，该类运行产物不建议提交到 GitHub。

同时，仓库内可能会持续出现一些开发期调整，因此如果你看到部分交互或视觉效果仍在打磨，这是当前阶段的正常状态。

## 设计文档

项目最初实现参考了根目录下的设计文档：

- `PRD.md`：当前产品决策稿、游戏逻辑、玩家旅程审计和下一阶段待办
- `GAME_REFERENCE_RESEARCH.md`：开源经营模拟、生产链和等距地图参考调研及当前方案校验
- `chip_supply_chain_game_design.md`
- `FRONTEND_DEVELOPMENT.md`：前端 Agent 开发说明、后端接口契约和验收清单

## 测试与验收

```bash
python -m pytest -q
python work/check-balance.py
cd frontend
npm run build
cd ..
```

浏览器回归需要先启动 8000 端口服务：

```bash
node work/verify-map.mjs
node work/verify-settlement.mjs
node work/verify-contract.mjs
node work/verify-quarter.mjs
node work/verify-quarter-ui.mjs
```

回归覆盖桌面端和 390px 移动端的地图缩放、企业点击、车辆动画、合同交付、现金流对账、季度结局、存档恢复、横向溢出、控制台错误和失败请求。

## 产品闭环与下一步

1. 通过真实玩家试玩检验首局理解、计划填写和结算因果。
2. 对九个企业模板进行 90 天多局平衡，比较现金跑道、利润、履约率和破产原因。
3. 补充事件持续时间、市场细分、合同取消规则和更多可观察的 AI 反应。
4. 在确定性规则稳定后，再评估 LLM 解释、长期记忆和新闻系统。

## License

MIT License。详见根目录下的 `LICENSE` 文件。
