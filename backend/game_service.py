from __future__ import annotations

import json
from decimal import Decimal

from backend.config import DEMO_BALANCE_PROFILE
from backend.database.db import dump_json, get_connection
from backend.database.init_db import SAVE_SCHEMA_VERSION, SCENARIO_ID, SCENARIO_TOTAL_DAYS, get_latest_companies, get_latest_game_row, get_latest_market, load_event_pool, save_day_snapshot
from backend.database.models import CompanyPlan, GameState, QuarterObjective, QuarterResult, SaveSlotSummary, ScenarioState, SettlementCashFlow, SettlementSummary
from backend.engine.default_agent import build_default_plans
from backend.engine.event_engine import apply_daily_event
from backend.engine.product_catalog import build_contract_offers, initialize_companies, prepare_realistic_seed, product_payload
from backend.engine.supply_chain_engine import PlanValidation, run_supply_chain_day, validate_company_plan
from backend.utils import dumps, quantize_money, to_jsonable


class PlanRequiredError(Exception):
    pass


class GameOverError(Exception):
    pass


def _apply_player_identity(config: dict, companies, player_company_id: str) -> str:
    player = next((company for company in companies if company.company_id == player_company_id), None)
    if player is None:
        return ""
    player.player_controlled = True
    player.template_id = player.template_id or player.company_id
    configured_name = config.get("player_company_name")
    if isinstance(configured_name, str) and configured_name.strip():
        player.name = configured_name.strip()
    return player.name


def _scenario_objectives(config: dict, player=None) -> list[dict[str, object]]:
    configured = config.get("objectives")
    if isinstance(configured, list) and configured:
        return configured
    stage_goal = {
        "upstream": ("完成一次稳定保供", "至少完成一笔上游合同交付。"),
        "midstream": ("完成一次研发突破", "至少完成一个研发项目。"),
        "downstream": ("完成一次终端销售", "至少完成一笔外部终端销售。"),
    }.get(getattr(player, "tier", "midstream"), ("完成一次阶段专项目标", "完成一次阶段专项目标。"))
    return [
        {
            "objective_id": "survive",
            "name": f"存活到第 {SCENARIO_TOTAL_DAYS} 天",
            "description": "玩家企业不能破产。",
            "weight": 40,
            "target": SCENARIO_TOTAL_DAYS,
            "unit": "天",
        },
        {
            "objective_id": "profit",
            "name": "累计经营利润不为负",
            "description": "季度结束时累计经营利润达到 0。",
            "weight": 20,
            "target": "0",
            "unit": "元",
        },
        {
            "objective_id": "fulfillment",
            "name": "平均订单满足率达到 85%",
            "description": "按期交付客户承诺，减少延期和违约。",
            "weight": 20,
            "target": "0.85",
            "unit": "比例",
        },
        {
            "objective_id": "stage_goal",
            "name": stage_goal[0],
            "description": stage_goal[1],
            "weight": 20,
            "target": "1",
            "unit": "项",
        },
    ]


def _build_scenario(config: dict, current_day: int, player, objectives: list[QuarterObjective] | None = None, score: int = 0) -> ScenarioState:
    total_days = int(config.get("scenario_total_days") or SCENARIO_TOTAL_DAYS)
    scenario_id = str(config.get("scenario_id") or SCENARIO_ID)
    if player is not None and player.status == "bankrupt":
        status = "bankrupt"
        remaining_days = 0
    elif current_day >= total_days:
        status = "completed"
        remaining_days = 0
    else:
        status = "running"
        remaining_days = max(0, total_days - current_day + 1)
    return ScenarioState(
        scenario_id=scenario_id,
        name="季度经营：90 天",
        current_day=current_day,
        total_days=total_days,
        remaining_days=remaining_days,
        status=status,
        score=score,
        objectives=objectives or [QuarterObjective.model_validate(item) for item in _scenario_objectives(config, player)],
    )


def _decimal_or_zero(value) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")


def _objective_progress(value: Decimal, target: Decimal) -> Decimal:
    if target <= 0:
        return Decimal("1") if value >= target else Decimal("0")
    return max(Decimal("0"), min(Decimal("1"), value / target))


def _calculate_quarter_state(connection, game_id: str, config: dict, current_day: int, player, companies):
    if player is None:
        scenario = _build_scenario(config, current_day, player)
        return scenario, None
    total_days = int(config.get("scenario_total_days") or SCENARIO_TOTAL_DAYS)
    profit_rows = connection.execute(
        "SELECT profit_day, revenue_day FROM company_snapshots WHERE game_id = ? AND company_id = ?",
        (game_id, player.company_id),
    ).fetchall()
    cumulative_profit = sum((_decimal_or_zero(row["profit_day"]) for row in profit_rows), Decimal("0"))
    cumulative_revenue = sum((_decimal_or_zero(row["revenue_day"]) for row in profit_rows), Decimal("0"))
    external_sales_rows = connection.execute(
        "SELECT quantity FROM transactions WHERE game_id = ? AND seller_id = ? AND buyer_id = 'EXTERNAL_MARKET' AND status = 'completed'",
        (game_id, player.company_id),
    ).fetchall()
    external_sales = sum((_decimal_or_zero(row["quantity"]) for row in external_sales_rows), Decimal("0"))

    accepted_contracts = [contract for contract in player.contracts if contract.status not in {"offered", "rejected", "cancelled"}]
    contract_quantity = sum((contract.quantity for contract in accepted_contracts), Decimal("0"))
    contract_delivered = sum((contract.delivered_quantity for contract in accepted_contracts), Decimal("0"))
    fulfillment = contract_delivered / contract_quantity if contract_quantity > 0 else Decimal("1")
    stage_completed = (
        any(project.status == "completed" for project in player.rd_projects)
        if player.tier == "midstream"
        else external_sales > 0
        if player.tier == "downstream"
        else any(value > 0 for value in player.customer_relations.values()) and contract_delivered > 0
    )

    objective_values = {
        "survive": (Decimal(current_day if player.status != "bankrupt" else max(0, current_day - 1)), Decimal(total_days), "天"),
        "profit": (cumulative_profit, Decimal("0"), "元"),
        "fulfillment": (fulfillment, Decimal("0.85"), "比例"),
        "stage_goal": (Decimal("1") if stage_completed else Decimal("0"), Decimal("1"), "项"),
    }
    objectives: list[QuarterObjective] = []
    for item in _scenario_objectives(config, player):
        current, target, unit = objective_values[item["objective_id"]]
        progress = Decimal(current_day) / Decimal(total_days) if item["objective_id"] == "survive" and target > 0 else _objective_progress(current, target)
        completed = current >= target if item["objective_id"] != "survive" else player.status != "bankrupt" and current_day >= total_days
        objective_payload = {
            **item,
            "current": current,
            "progress": progress,
            "completed": completed,
            "unit": item.get("unit", unit),
        }
        objectives.append(QuarterObjective(**objective_payload))
    score = int(round(sum(float(item.weight) * float(item.progress) for item in objectives)))
    scenario = _build_scenario(config, current_day, player, objectives, score)
    if scenario.status == "running":
        return scenario, None

    quarter_status = "bankrupt" if scenario.status == "bankrupt" else ("victory" if all(item.completed for item in objectives) else "completed")
    key_risks: list[str] = []
    if player.cash_runway < Decimal("30"):
        key_risks.append(f"现金跑道仅剩 {player.cash_runway} 天。")
    if player.order_backlog > 0:
        key_risks.append(f"期末仍有 {player.order_backlog} 的订单积压。")
    if any(contract.status == "breached" for contract in player.contracts):
        key_risks.append("至少有一份合同发生违约。")
    if player.status == "bankrupt":
        key_risks.append(player.bankruptcy_reason or "玩家企业资金链断裂。")
    key_decisions = [player.last_plan_summary] if player.last_plan_summary else []
    if any(project.status == "completed" for project in player.rd_projects):
        key_decisions.append("完成研发项目，获得技术或良率提升。")
    if not key_decisions:
        key_decisions.append("完成了季度经营计划循环。")
    result = QuarterResult(
        scenario_id=scenario.scenario_id,
        status=quarter_status,
        current_day=current_day,
        total_days=total_days,
        score=score,
        objectives=objectives,
        metrics={
            "cumulative_revenue": cumulative_revenue,
            "cumulative_profit": cumulative_profit,
            "closing_cash": player.cash,
            "closing_debt": player.debt,
            "average_contract_fulfillment": fulfillment,
            "external_sales": external_sales,
            "market_share": player.market_share,
            "tech_level": player.tech_level,
        },
        key_decisions=key_decisions[:3],
        key_risks=key_risks[:3],
    )
    return scenario, result


def _company_snapshot(company) -> dict[str, object]:
    return {
        "cash": company.cash,
        "finished_inventory": dict(company.finished_inventory),
        "input_inventory": dict(company.input_inventory),
        "production_queue": len(company.production_queue),
        "order_backlog": company.order_backlog,
        "status": company.status,
    }


def _amount_map(values: dict[str, Decimal]) -> dict[str, Decimal]:
    return {key: quantize_money(value) for key, value in values.items() if value}


def _player_sales_by_product(transactions, player_company_id: str) -> dict[str, Decimal]:
    sales: dict[str, Decimal] = {}
    for transaction in transactions:
        if transaction.seller_id != player_company_id:
            continue
        sales[transaction.product_type] = quantize_money(sales.get(transaction.product_type, Decimal("0")) + transaction.quantity)
    return sales


def _contract_offers_for(companies, market, day: int, player_company_id: str):
    player = next((company for company in companies if company.company_id == player_company_id), None)
    return build_contract_offers(companies, market, day, player)


def _validate_contract_actions(game_state: GameState, player, plan: CompanyPlan) -> list[str]:
    errors: list[str] = []
    offers = {offer.contract_id: offer for offer in _contract_offers_for(game_state.companies, game_state.market, game_state.current_day, player.company_id)}
    contracts = {contract.contract_id: contract for contract in player.contracts if contract.status in {"active", "partial"}}
    for action in plan.contract_actions:
        if action.action in {"accept", "reject"} and action.contract_id not in offers:
            errors.append(f"合同 {action.contract_id} 不是当前可用的合同机会。")
        elif action.action == "accept" and action.contract_id in contracts:
            errors.append(f"合同 {action.contract_id} 已经在执行中。")
        elif action.action == "cancel" and action.contract_id not in contracts:
            errors.append(f"合同 {action.contract_id} 不存在可取消的执行中状态。")
    return errors


def _apply_contract_actions(player, plan: CompanyPlan, companies, market, day: int) -> list[str]:
    offers = {offer.contract_id: offer for offer in build_contract_offers(companies, market, day - 1, player)}
    active = {contract.contract_id: contract for contract in player.contracts if contract.status in {"active", "partial"}}
    warnings: list[str] = []
    for action in plan.contract_actions:
        if action.action == "accept":
            offer = offers.get(action.contract_id)
            if offer is None or action.contract_id in active:
                continue
            accepted = offer.model_copy(deep=True)
            accepted.status = "active"
            accepted.accepted_day = day
            player.contracts.append(accepted)
            warnings.append(f"已接受合同 {accepted.contract_id}：{accepted.quantity} {accepted.product_id}，第 {accepted.due_day} 天前交付。")
        elif action.action == "reject":
            if action.contract_id in offers:
                warnings.append(f"已拒绝合同 {action.contract_id}，不会产生交付义务。")
        elif action.action == "cancel":
            contract = active.get(action.contract_id)
            if contract is not None:
                contract.status = "cancelled"
                warnings.append(f"已取消合同 {contract.contract_id}，后续不再自动交付。")
    return warnings


def _build_settlement_summary(
    day: int,
    player_company_id: str,
    before: dict[str, object],
    player,
    result,
    plans_by_company: dict[str, CompanyPlan],
    companies,
) -> SettlementSummary:
    ledger = [
        SettlementCashFlow(category=entry.category, amount=entry.amount, description=entry.description)
        for entry in player.finance_ledger
        if entry.day == day
    ]
    ledger_total = quantize_money(sum((entry.amount for entry in ledger), Decimal("0")))
    cash_change = quantize_money(player.cash - before["cash"])
    production_started = _amount_map(result.production_started_by_company.get(player_company_id, {}))
    production_completed = _amount_map(result.production_completed_by_company.get(player_company_id, {}))
    input_arrivals = _amount_map(result.input_arrivals_by_company.get(player_company_id, {}))
    input_consumed = _amount_map(result.input_consumed_by_company.get(player_company_id, {}))
    sales = _player_sales_by_product(result.transactions, player_company_id)
    contract_delivered = _amount_map(result.contract_delivered_by_company.get(player_company_id, {}))
    contract_breaches = _amount_map(result.contract_breaches_by_company.get(player_company_id, {}))

    ai_reactions: list[dict[str, object]] = []
    company_map = {company.company_id: company for company in companies}
    for company_id, plan in plans_by_company.items():
        if company_id == player_company_id:
            continue
        company = company_map.get(company_id)
        if company is None:
            continue
        actions: list[str] = []
        production_quantity = quantize_money(sum((item.quantity for item in plan.production_plan), Decimal("0")))
        sales_quantity = quantize_money(sum((item.quantity for item in plan.sales_plan), Decimal("0")))
        if production_quantity > 0:
            actions.append(f"排产 {production_quantity}")
        if sales_quantity > 0:
            actions.append(f"报价销售 {sales_quantity}")
        if plan.purchase_orders:
            actions.append(f"采购 {len(plan.purchase_orders)} 笔")
        if plan.rd_budget > 0:
            actions.append("保持研发投入")
        if plan.capex_budget > 0:
            actions.append("推进扩产")
        if actions:
            ai_reactions.append(
                {
                    "company_id": company_id,
                    "company_name": company.name,
                    "strategy": company.strategy,
                    "actions": actions,
                    "reasoning": plan.reasoning,
                    "confidence": plan.confidence,
                }
            )

    return SettlementSummary(
        day=day,
        opening_cash=before["cash"],
        closing_cash=player.cash,
        cash_change=cash_change,
        cash_flow=ledger,
        opening_finished_inventory=before["finished_inventory"],
        closing_finished_inventory=dict(player.finished_inventory),
        production_started=production_started,
        production_completed=production_completed,
        input_arrivals=input_arrivals,
        input_consumed=input_consumed,
        sales=sales,
        contract_delivered=contract_delivered,
        contract_breaches=contract_breaches,
        contract_penalty=quantize_money(result.contract_penalty_by_company.get(player_company_id, Decimal("0"))),
        ai_reactions=ai_reactions,
        warnings=list(result.warnings),
        reconciliation={
            "cash_flow_total": ledger_total,
            "cash_difference": cash_change,
            "cash_balance_error": quantize_money(cash_change - ledger_total),
        },
    )


def _config_from_row(row) -> dict:
    try:
        return json.loads(row["config_json"] or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}


def _player_company_id(config: dict, companies) -> str:
    configured = config.get("player_company_id")
    if configured and any(company.company_id == configured for company in companies):
        return configured
    return companies[0].company_id if companies else ""


def _save_config(connection, game_id: str, config: dict) -> None:
    connection.execute("UPDATE game_instances SET config_json = ? WHERE game_id = ?", (dump_json(config), game_id))


def create_daily_report(game_state: GameState) -> str:
    top_companies = sorted(game_state.companies, key=lambda company: company.market_share, reverse=True)[:3]
    leaders = "、".join(company.name for company in top_companies)
    player = next((company for company in game_state.companies if company.company_id == game_state.player_company_id), None)
    player_summary = ""
    if player is not None:
        player_summary = f" 玩家企业现金{player.cash}，现金跑道约{player.cash_runway}天，状态{player.status}。"
    return f"第{game_state.current_day}天，芯片现货价为{game_state.market.chip_spot_price}，市场需求{game_state.market.chip_demand}。领先企业：{leaders}。{player_summary}"


def get_game_state(game_id: str) -> GameState:
    with get_connection() as connection:
        instance_row = get_latest_game_row(connection, game_id)
        config = _config_from_row(instance_row)
        market = get_latest_market(connection, game_id)
        companies = get_latest_companies(connection, game_id)
        player_company_id = _player_company_id(config, companies)
        needs_unit_migration = config.get("unit_system") != "real" and (
            any(not company.primary_product_id for company in companies)
            or any(company.cash < Decimal("1000000000") or company.capacity < Decimal("10000") for company in companies)
        )
        if needs_unit_migration:
            prepare_realistic_seed(companies, market, player_company_id)
        else:
            initialize_companies(companies, player_company_id)
        player_company_name = _apply_player_identity(config, companies, player_company_id)
        transactions_rows = connection.execute(
            "SELECT seller_id, buyer_id, product_type, quantity, unit_price, currency, total_value, transaction_type, status FROM transactions WHERE game_id = ? AND day = ? ORDER BY id",
            (game_id, instance_row["current_day"]),
        ).fetchall()
        event_rows = connection.execute(
            "SELECT event_id, event_type, source, title, description, effects_json, duration_days, affected_companies FROM game_events WHERE game_id = ? AND day = ? ORDER BY id",
            (game_id, instance_row["current_day"]),
        ).fetchall()
        player_company = next((company for company in companies if company.company_id == player_company_id), None)
        if isinstance(config.get("quarter_result"), dict):
            quarter_result = QuarterResult.model_validate(config["quarter_result"])
            scenario = _build_scenario(config, instance_row["current_day"], player_company, quarter_result.objectives, quarter_result.score)
        else:
            scenario, quarter_result = _calculate_quarter_state(
                connection,
                game_id,
                config,
                instance_row["current_day"],
                player_company,
                companies,
            )

    transactions = [
        {
            "seller_id": row["seller_id"],
            "buyer_id": row["buyer_id"],
            "product_type": row["product_type"],
            "quantity": row["quantity"],
            "unit_price": row["unit_price"],
            "currency": row["currency"],
            "total_value": row["total_value"],
            "transaction_type": row["transaction_type"],
            "status": row["status"],
        }
        for row in transactions_rows
    ]
    events = [
        {
            "event_id": row["event_id"],
            "event_type": row["event_type"],
            "source": row["source"],
            "title": row["title"],
            "description": row["description"],
            "effects": json.loads(row["effects_json"]),
            "duration_days": row["duration_days"],
            "affected_companies": json.loads(row["affected_companies"] or "[]"),
        }
        for row in event_rows
    ]
    pending_plan = None
    if config.get("pending_plan"):
        pending_plan = CompanyPlan.model_validate(config["pending_plan"])
    settlement = None
    if isinstance(config.get("last_settlement"), dict):
        settlement = SettlementSummary.model_validate(config["last_settlement"])
    if scenario.status == "bankrupt":
        player_plan_status = "game_over"
    elif scenario.status == "completed":
        player_plan_status = "completed"
    else:
        player_plan_status = "submitted" if pending_plan else "required"
    game_state = GameState(
        game_id=game_id,
        current_day=instance_row["current_day"],
        market=market,
        companies=companies,
        transactions=transactions,
        events=events,
        player_company_id=player_company_id,
        player_company_name=player_company_name,
        company_template_id=str(config.get("company_template_id") or player_company_id),
        scenario=scenario,
        settlement=settlement,
        quarter_result=quarter_result,
        contract_offers=_contract_offers_for(companies, market, instance_row["current_day"], player_company_id) if scenario.status == "running" else [],
        player_plan_status=player_plan_status,
        pending_plan=pending_plan,
        products=product_payload(),
    )
    game_state.daily_report = create_daily_report(game_state)
    return game_state


def step_game(game_id: str, forced_event_id: str | None = None) -> GameState:
    with get_connection() as connection:
        instance_row = get_latest_game_row(connection, game_id)
        config = _config_from_row(instance_row)
        total_days = int(config.get("scenario_total_days") or SCENARIO_TOTAL_DAYS)
        if int(instance_row["current_day"]) >= total_days:
            raise GameOverError(f"季度场景已完成，不能推进到第 {total_days + 1} 天。")
        next_day = int(instance_row["current_day"]) + 1
        market = get_latest_market(connection, game_id)
        companies = get_latest_companies(connection, game_id)
        player_company_id = _player_company_id(config, companies)
        needs_unit_migration = config.get("unit_system") != "real" and (
            any(not company.primary_product_id for company in companies)
            or any(company.cash < Decimal("1000000000") or company.capacity < Decimal("10000") for company in companies)
        )
        if needs_unit_migration:
            prepare_realistic_seed(companies, market, player_company_id)
        else:
            initialize_companies(companies, player_company_id)
        _apply_player_identity(config, companies, player_company_id)
        player_company = next((company for company in companies if company.company_id == player_company_id), None)
        if player_company is not None and player_company.status == "bankrupt":
            raise GameOverError("玩家企业已经破产，本局结束。")
        player_before = _company_snapshot(player_company) if player_company is not None else {
            "cash": Decimal("0"),
            "finished_inventory": {},
            "input_inventory": {},
            "production_queue": 0,
            "order_backlog": Decimal("0"),
            "status": "running",
        }
        pending_plan_payload = config.get("pending_plan")
        if not pending_plan_payload:
            raise PlanRequiredError("请先提交玩家企业经营计划。")
        player_plan = CompanyPlan.model_validate(pending_plan_payload)
        player_plan.company_id = player_company_id
        player_plan.day = next_day
        market.day = next_day

        plans = build_default_plans(companies, market, next_day)
        plans_by_company = {plan.company_id: plan for plan in plans}
        plans_by_company[player_company_id] = player_plan

        event_pool = load_event_pool()
        event_result = apply_daily_event(companies, market, event_pool, forced_event_id=forced_event_id)
        contract_warnings = _apply_contract_actions(player_company, player_plan, companies, market, next_day)
        market_result = run_supply_chain_day(companies, market, list(plans_by_company.values()), next_day)
        market_result.warnings[0:0] = contract_warnings
        settlement = _build_settlement_summary(
            day=next_day,
            player_company_id=player_company_id,
            before=player_before,
            player=player_company,
            result=market_result,
            plans_by_company=plans_by_company,
            companies=companies,
        )

        for plan in plans_by_company.values():
            connection.execute(
                "INSERT INTO agent_decisions (game_id, day, company_id, intent_json, reasoning, confidence, tokens_used, latency_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (game_id, next_day, plan.company_id, dumps(plan), plan.reasoning, str(plan.confidence), 0, 0),
            )

        for transaction in market_result.transactions:
            connection.execute(
                "INSERT INTO transactions (game_id, day, seller_id, buyer_id, product_type, quantity, unit_price, currency, total_value, transaction_type, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    game_id,
                    next_day,
                    transaction.seller_id,
                    transaction.buyer_id,
                    transaction.product_type,
                    str(transaction.quantity),
                    str(transaction.unit_price),
                    transaction.currency,
                    str(transaction.total_value),
                    transaction.transaction_type,
                    transaction.status,
                ),
            )

        events = []
        if event_result.event:
            events.append(event_result.event)
            connection.execute(
                "INSERT INTO game_events (game_id, day, event_id, event_type, source, title, description, effects_json, duration_days, affected_companies) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    game_id,
                    next_day,
                    event_result.event["event_id"],
                    event_result.event["event_type"],
                    event_result.event["source"],
                    event_result.event["title"],
                    event_result.event["description"],
                    dump_json(event_result.event["effects"]),
                    event_result.event["duration_days"],
                    dump_json(event_result.event["affected_companies"]),
                ),
            )

        revenue_map = {key: str(quantize_money(value)) for key, value in market_result.revenue_day.items()}
        profit_map = {key: str(quantize_money(value)) for key, value in market_result.profit_day.items()}
        save_day_snapshot(connection, game_id, next_day, market, companies, revenue_map, profit_map)
        config["pending_plan"] = None
        config["player_company_id"] = player_company_id
        config["player_company_name"] = player_company.name if player_company is not None else config.get("player_company_name", "")
        config["company_template_id"] = str(config.get("company_template_id") or player_company_id)
        config["scenario_id"] = str(config.get("scenario_id") or SCENARIO_ID)
        config["scenario_total_days"] = total_days
        config["unit_system"] = "real"
        config["last_settlement"] = to_jsonable(settlement.model_dump())
        reached_scenario_end = next_day >= total_days
        new_status = "ended" if reached_scenario_end or any(company.company_id == player_company_id and company.status == "bankrupt" for company in companies) else "running"
        connection.execute("UPDATE game_instances SET current_day = ?, status = ?, config_json = ? WHERE game_id = ?", (next_day, new_status, dump_json(config), game_id))

    game_state = get_game_state(game_id)
    if game_state.quarter_result is not None:
        with get_connection() as connection:
            instance_row = get_latest_game_row(connection, game_id)
            persisted_config = _config_from_row(instance_row)
            persisted_config["quarter_result"] = to_jsonable(game_state.quarter_result.model_dump())
            _save_config(connection, game_id, persisted_config)
    game_state.events = events
    game_state.transactions = market_result.transactions
    game_state.warnings = market_result.warnings
    game_state.daily_report = create_daily_report(game_state)
    return game_state


def get_player_plan_validation(game_id: str, plan: CompanyPlan) -> PlanValidation:
    game_state = get_game_state(game_id)
    player = next((company for company in game_state.companies if company.company_id == game_state.player_company_id), None)
    if player is None:
        raise KeyError(game_id)
    plan.company_id = player.company_id
    plan.day = game_state.current_day + 1
    validation = validate_company_plan(player, plan, game_state.market)
    validation.errors.extend(_validate_contract_actions(game_state, player, plan))
    if plan.contract_actions:
        validation.warnings.append("合同将在本次推进时生效；系统会先安排合同交付，再处理普通现货销售。")
    validation.valid = not validation.errors
    return validation


def submit_player_plan(game_id: str, plan: CompanyPlan) -> PlanValidation:
    validation = get_player_plan_validation(game_id, plan)
    if not validation.valid:
        return validation
    with get_connection() as connection:
        instance_row = get_latest_game_row(connection, game_id)
        config = _config_from_row(instance_row)
        config["pending_plan"] = to_jsonable(plan.model_dump())
        _save_config(connection, game_id, config)
    return validation


def get_agent_decisions(game_id: str) -> list[dict]:
    with get_connection() as connection:
        get_latest_game_row(connection, game_id)
        rows = connection.execute(
            "SELECT day, company_id, intent_json, reasoning, confidence FROM agent_decisions WHERE game_id = ? ORDER BY day DESC, company_id ASC",
            (game_id,),
        ).fetchall()
    return [
        {
            "day": row["day"],
            "company_id": row["company_id"],
            "intent": json.loads(row["intent_json"]),
            "reasoning": row["reasoning"],
            "confidence": row["confidence"],
        }
        for row in rows
    ]


def get_player_ledger(game_id: str) -> dict:
    game_state = get_game_state(game_id)
    player = next((company for company in game_state.companies if company.company_id == game_state.player_company_id), None)
    if player is None:
        raise KeyError(game_id)
    return {"company_id": player.company_id, "entries": player.finance_ledger}


def list_saves() -> list[SaveSlotSummary]:
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT slot_id, game_id, save_name, saved_at, day, thumbnail_json FROM save_slots ORDER BY saved_at DESC, slot_id DESC"
        ).fetchall()

    saves = []
    for row in rows:
        thumbnail = json.loads(row["thumbnail_json"] or "{}")
        saves.append(
            SaveSlotSummary(
                slot_id=row["slot_id"],
                game_id=row["game_id"],
                save_name=row["save_name"],
                saved_at=row["saved_at"],
                day=row["day"],
                leader_name=thumbnail.get("leader_name", ""),
                chip_price=str(thumbnail.get("chip_price", "0")),
            )
        )
    return saves


def save_game(game_id: str, save_name: str) -> SaveSlotSummary:
    game_state = get_game_state(game_id)
    leader = sorted(game_state.companies, key=lambda company: company.market_share, reverse=True)[0] if game_state.companies else None
    thumbnail = {
        "leader_name": leader.name if leader else "",
        "chip_price": str(game_state.market.chip_spot_price),
    }
    full_state = to_jsonable(game_state.model_dump())

    with get_connection() as connection:
        get_latest_game_row(connection, game_id)
        cursor = connection.execute(
            "INSERT INTO save_slots (game_id, save_name, day, thumbnail_json, full_state_json) VALUES (?, ?, ?, ?, ?)",
            (game_id, save_name.strip() or "快速存档", game_state.current_day, dump_json(thumbnail), dump_json(full_state)),
        )
        row = connection.execute(
            "SELECT slot_id, game_id, save_name, saved_at, day, thumbnail_json FROM save_slots WHERE slot_id = ?",
            (cursor.lastrowid,),
        ).fetchone()

    thumbnail = json.loads(row["thumbnail_json"] or "{}")
    return SaveSlotSummary(
        slot_id=row["slot_id"],
        game_id=row["game_id"],
        save_name=row["save_name"],
        saved_at=row["saved_at"],
        day=row["day"],
        leader_name=thumbnail.get("leader_name", ""),
        chip_price=str(thumbnail.get("chip_price", "0")),
    )


def load_game(slot_id: int) -> GameState:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT game_id, full_state_json FROM save_slots WHERE slot_id = ?",
            (slot_id,),
        ).fetchone()
        if row is None:
            raise KeyError(slot_id)
        payload = json.loads(row["full_state_json"])
        game_state = GameState.model_validate(payload)

        # A save is a time-travel point, not a request to erase the earlier
        # history. Remove the saved day and any later branch, then reinsert
        # the exact saved snapshot/current-day records. This keeps trend
        # charts and historical decisions available after loading while also
        # preventing snapshots from a newer branch from winning the lookup.
        connection.execute("DELETE FROM transactions WHERE game_id = ? AND day >= ?", (game_state.game_id, game_state.current_day))
        connection.execute("DELETE FROM game_events WHERE game_id = ? AND day >= ?", (game_state.game_id, game_state.current_day))
        connection.execute("DELETE FROM company_snapshots WHERE game_id = ? AND day >= ?", (game_state.game_id, game_state.current_day))
        connection.execute("DELETE FROM market_snapshots WHERE game_id = ? AND day >= ?", (game_state.game_id, game_state.current_day))
        # Agent decisions are not duplicated in GameState; keep decisions for
        # the saved day and only discard the later branch.
        connection.execute("DELETE FROM agent_decisions WHERE game_id = ? AND day > ?", (game_state.game_id, game_state.current_day))

        revenue_day_map = {company.company_id: "0" for company in game_state.companies}
        profit_day_map = {company.company_id: "0" for company in game_state.companies}
        save_day_snapshot(connection, game_state.game_id, game_state.current_day, game_state.market, game_state.companies, revenue_day_map, profit_day_map)

        for transaction in game_state.transactions:
            connection.execute(
                "INSERT INTO transactions (game_id, day, seller_id, buyer_id, product_type, quantity, unit_price, currency, total_value, transaction_type, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    game_state.game_id,
                    game_state.current_day,
                    transaction.seller_id,
                    transaction.buyer_id,
                    transaction.product_type,
                    str(transaction.quantity),
                    str(transaction.unit_price),
                    transaction.currency,
                    str(transaction.total_value),
                    transaction.transaction_type,
                    transaction.status,
                ),
            )

        for event in game_state.events:
            connection.execute(
                "INSERT INTO game_events (game_id, day, event_id, event_type, source, title, description, effects_json, duration_days, affected_companies) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    game_state.game_id,
                    game_state.current_day,
                    event["event_id"],
                    event.get("event_type", event.get("category", "market")),
                    event.get("source", "save_slot"),
                    event["title"],
                    event["description"],
                    dump_json(event.get("effects", {})),
                    event.get("duration_days", 1),
                    dump_json(event.get("affected_companies", [])),
                ),
            )

        pending_plan = to_jsonable(game_state.pending_plan.model_dump()) if game_state.pending_plan else None
        load_status = "ended" if game_state.player_plan_status in {"game_over", "completed"} else "running"
        last_settlement = to_jsonable(game_state.settlement.model_dump()) if game_state.settlement else None
        connection.execute(
            "UPDATE game_instances SET current_day = ?, status = ?, config_json = ? WHERE game_id = ?",
            (
                game_state.current_day,
                load_status,
                dump_json({
                    "source": "save_slot",
                    "player_company_id": game_state.player_company_id,
                    "player_company_name": game_state.player_company_name,
                    "company_template_id": game_state.company_template_id or game_state.player_company_id,
                    "scenario_id": game_state.scenario.scenario_id,
                    "scenario_total_days": game_state.scenario.total_days,
                    "pending_plan": pending_plan,
                    "last_settlement": last_settlement,
                    "quarter_result": to_jsonable(game_state.quarter_result.model_dump()) if game_state.quarter_result else None,
                    "unit_system": "real",
                    "balance_profile": DEMO_BALANCE_PROFILE,
                    "save_schema_version": SAVE_SCHEMA_VERSION,
                }),
                game_state.game_id,
            ),
        )

    game_state.daily_report = create_daily_report(game_state)
    return game_state




def get_latest_game_id() -> str | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT game_id FROM game_instances ORDER BY created_at DESC, rowid DESC LIMIT 1"
        ).fetchone()
    return row["game_id"] if row else None


def get_trend_history(game_id: str) -> dict[str, list[float] | list[int]]:
    with get_connection() as connection:
        get_latest_game_row(connection, game_id)
        market_rows = connection.execute(
            "SELECT day, chip_spot_price, chip_demand FROM market_snapshots WHERE game_id = ? ORDER BY day ASC, id ASC",
            (game_id,),
        ).fetchall()
        company_rows = connection.execute(
            "SELECT day, company_id, cash, market_share FROM company_snapshots WHERE game_id = ? ORDER BY day ASC, company_id ASC",
            (game_id,),
        ).fetchall()

    leader_cash_by_day: dict[int, float] = {}
    current_best_share: dict[int, Decimal] = {}
    for row in company_rows:
        day = int(row["day"])
        share = Decimal(str(row["market_share"]))
        if day not in current_best_share or share > current_best_share[day]:
            current_best_share[day] = share
            leader_cash_by_day[day] = float(Decimal(str(row["cash"])))



def get_trend_history(game_id: str) -> dict[str, list[float] | list[int]]:
    with get_connection() as connection:
        get_latest_game_row(connection, game_id)
        market_rows = connection.execute(
            "SELECT day, chip_spot_price, chip_demand FROM market_snapshots WHERE game_id = ? ORDER BY day ASC, id ASC",
            (game_id,),
        ).fetchall()
        company_rows = connection.execute(
            "SELECT day, company_id, cash, market_share FROM company_snapshots WHERE game_id = ? ORDER BY day ASC, company_id ASC",
            (game_id,),
        ).fetchall()

    leader_cash_by_day: dict[int, float] = {}
    current_best_share: dict[int, Decimal] = {}
    for row in company_rows:
        day = int(row["day"])
        share = Decimal(str(row["market_share"]))
        if day not in current_best_share or share > current_best_share[day]:
            current_best_share[day] = share
            leader_cash_by_day[day] = float(Decimal(str(row["cash"])))

    return {
        "days": [int(row["day"]) for row in market_rows],
        "chip_spot_price": [float(Decimal(str(row["chip_spot_price"]))) for row in market_rows],
        "chip_demand": [float(Decimal(str(row["chip_demand"]))) for row in market_rows],
        "leader_cash": [leader_cash_by_day.get(int(row["day"]), 0.0) for row in market_rows],
    }


def delete_save(slot_id: int) -> None:
    with get_connection() as connection:
        cursor = connection.execute("DELETE FROM save_slots WHERE slot_id = ?", (slot_id,))
        if cursor.rowcount == 0:
            raise KeyError(slot_id)
