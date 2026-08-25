from __future__ import annotations

import json
from decimal import Decimal

from backend.database.db import dump_json, get_connection
from backend.database.init_db import get_latest_companies, get_latest_game_row, get_latest_market, load_event_pool, save_day_snapshot
from backend.database.models import CompanyPlan, GameState, SaveSlotSummary
from backend.engine.default_agent import build_default_plans
from backend.engine.event_engine import apply_daily_event
from backend.engine.product_catalog import initialize_companies, prepare_realistic_seed, product_payload
from backend.engine.supply_chain_engine import PlanValidation, run_supply_chain_day, validate_company_plan
from backend.utils import dumps, quantize_money, to_jsonable


class PlanRequiredError(Exception):
    pass


class GameOverError(Exception):
    pass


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
        player_summary = f" 玩家企业现金{player.cash}，库存天数约{player.cash_runway}，状态{player.status}。"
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
        transactions_rows = connection.execute(
            "SELECT seller_id, buyer_id, product_type, quantity, unit_price, currency, total_value, transaction_type, status FROM transactions WHERE game_id = ? AND day = ? ORDER BY id",
            (game_id, instance_row["current_day"]),
        ).fetchall()
        event_rows = connection.execute(
            "SELECT event_id, event_type, source, title, description, effects_json, duration_days, affected_companies FROM game_events WHERE game_id = ? AND day = ? ORDER BY id",
            (game_id, instance_row["current_day"]),
        ).fetchall()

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
    player_company = next((company for company in companies if company.company_id == player_company_id), None)
    player_plan_status = "game_over" if player_company and player_company.status == "bankrupt" else ("submitted" if pending_plan else "required")
    game_state = GameState(
        game_id=game_id,
        current_day=instance_row["current_day"],
        market=market,
        companies=companies,
        transactions=transactions,
        events=events,
        player_company_id=player_company_id,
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
        player_company = next((company for company in companies if company.company_id == player_company_id), None)
        if player_company is not None and player_company.status == "bankrupt":
            raise GameOverError("玩家企业已经破产，本局结束。")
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
        market_result = run_supply_chain_day(companies, market, list(plans_by_company.values()), next_day)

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
        config["unit_system"] = "real"
        new_status = "ended" if any(company.company_id == player_company_id and company.status == "bankrupt" for company in companies) else "running"
        connection.execute("UPDATE game_instances SET current_day = ?, status = ?, config_json = ? WHERE game_id = ?", (next_day, new_status, dump_json(config), game_id))

    game_state = get_game_state(game_id)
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
    return validate_company_plan(player, plan, game_state.market)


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

        connection.execute("DELETE FROM transactions WHERE game_id = ?", (game_state.game_id,))
        connection.execute("DELETE FROM game_events WHERE game_id = ?", (game_state.game_id,))
        connection.execute("DELETE FROM company_snapshots WHERE game_id = ?", (game_state.game_id,))
        connection.execute("DELETE FROM market_snapshots WHERE game_id = ?", (game_state.game_id,))
        connection.execute("DELETE FROM agent_decisions WHERE game_id = ?", (game_state.game_id,))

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
        load_status = "ended" if game_state.player_plan_status == "game_over" else "running"
        connection.execute(
            "UPDATE game_instances SET current_day = ?, status = ?, config_json = ? WHERE game_id = ?",
            (
                game_state.current_day,
                load_status,
                dump_json({"source": "save_slot", "player_company_id": game_state.player_company_id, "pending_plan": pending_plan, "unit_system": "real"}),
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
