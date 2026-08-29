from __future__ import annotations

import json
import uuid
from pathlib import Path

from backend.config import DATA_DIR, DEFAULT_GAME_SPEED, DEFAULT_STATUS, DEMO_BALANCE_PROFILE
from backend.database.db import dump_json, get_connection
from backend.database.models import CompanyState, GameEvent, MarketState
from backend.engine.product_catalog import prepare_realistic_seed
from backend.utils import dumps

INITIAL_COMPANIES_PATH = DATA_DIR / "initial_companies.json"
INITIAL_MARKET_PATH = DATA_DIR / "initial_market.json"
EVENT_POOL_PATH = DATA_DIR / "event_pool.json"


def load_initial_companies() -> list[CompanyState]:
    with INITIAL_COMPANIES_PATH.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    return [CompanyState.model_validate(item) for item in payload]


def load_initial_market() -> MarketState:
    with INITIAL_MARKET_PATH.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    return MarketState.model_validate(payload)


def load_event_pool() -> list[GameEvent]:
    with EVENT_POOL_PATH.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    return [GameEvent.model_validate(item) for item in payload]


def seed_reference_data() -> None:
    for path in (INITIAL_COMPANIES_PATH, INITIAL_MARKET_PATH, EVENT_POOL_PATH):
        if not Path(path).exists():
            raise FileNotFoundError(f"Missing required data file: {path}")


SCENARIO_ID = "quarterly_v1"
SCENARIO_TOTAL_DAYS = 90
SAVE_SCHEMA_VERSION = 2


def _validate_player_name(player_name: str, companies: list[CompanyState], selected_company_id: str) -> str:
    normalized = player_name.strip()
    if len(normalized) < 2 or len(normalized) > 20:
        raise ValueError("企业名称长度必须为 2 到 20 个字符。")
    if any(ord(character) < 32 or ord(character) == 127 for character in normalized):
        raise ValueError("企业名称不能包含控制字符。")
    existing_names = {
        company.name.casefold()
        for company in companies
        if company.company_id != selected_company_id
    }
    if normalized.casefold() in existing_names:
        raise ValueError("企业名称不能与其他企业重复。")
    return normalized


def create_game_instance(
    player_company_id: str | None = None,
    player_company_name: str | None = None,
    company_template_id: str | None = None,
    scenario_id: str = SCENARIO_ID,
) -> str:
    seed_reference_data()
    if scenario_id != SCENARIO_ID:
        raise ValueError(f"未知季度场景：{scenario_id}")
    game_id = str(uuid.uuid4())
    companies = load_initial_companies()
    market = load_initial_market()
    if player_company_id and company_template_id and player_company_id != company_template_id:
        raise ValueError("玩家企业 ID 与企业模板不一致。")
    selected_player_company_id = company_template_id or player_company_id or "MID_A"
    company_ids = {company.company_id for company in companies}
    if selected_player_company_id not in company_ids:
        raise ValueError(f"Unknown player company: {selected_player_company_id}")
    selected_company = next(company for company in companies if company.company_id == selected_player_company_id)
    selected_display_name = selected_company.name if player_company_name is None else _validate_player_name(player_company_name, companies, selected_player_company_id)
    prepare_realistic_seed(companies, market, selected_player_company_id)
    selected_company = next(company for company in companies if company.company_id == selected_player_company_id)
    selected_company.name = selected_display_name

    with get_connection() as connection:
        connection.execute(
            "INSERT INTO game_instances (game_id, current_day, game_speed, status, config_json) VALUES (?, ?, ?, ?, ?)",
            (
                game_id,
                market.day,
                DEFAULT_GAME_SPEED,
                DEFAULT_STATUS,
                dump_json({
                    "source": "initial_data",
                    "player_company_id": selected_player_company_id,
                    "player_company_name": selected_display_name,
                    "company_template_id": selected_player_company_id,
                    "scenario_id": scenario_id,
                    "scenario_total_days": SCENARIO_TOTAL_DAYS,
                    "pending_plan": None,
                    "unit_system": "real",
                    "balance_profile": DEMO_BALANCE_PROFILE,
                    "save_schema_version": SAVE_SCHEMA_VERSION,
                }),
            ),
        )
        save_day_snapshot(connection, game_id, market.day, market, companies, revenue_day_map={}, profit_day_map={})

    return game_id


def save_day_snapshot(connection, game_id: str, day: int, market: MarketState, companies: list[CompanyState], revenue_day_map: dict[str, str], profit_day_map: dict[str, str]) -> None:
    connection.execute(
        "INSERT INTO market_snapshots (game_id, day, chip_demand, chip_spot_price, wafer_spot_price, equipment_lead_time, equipment_price_index, usd_cny_rate, policy_support_level, tech_restriction_level, geopolitical_tension, state_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            game_id,
            day,
            str(market.chip_demand),
            str(market.chip_spot_price),
            str(market.wafer_spot_price),
            market.equipment_lead_time,
            str(market.equipment_price_index),
            str(market.usd_cny_rate),
            str(market.policy_support_level),
            str(market.tech_restriction_level),
            str(market.geopolitical_tension),
            dumps(market),
        ),
    )

    for company in companies:
        connection.execute(
            "INSERT INTO company_snapshots (game_id, day, company_id, cash, debt, revenue_day, profit_day, credit_rating, capacity, capacity_utilization, inventory, production_volume, production_cost, yield_rate, tech_level, rd_progress, patent_count, market_share, brand_reputation, order_backlog, state_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                game_id,
                day,
                company.company_id,
                str(company.cash),
                str(company.debt),
                revenue_day_map.get(company.company_id, "0"),
                profit_day_map.get(company.company_id, "0"),
                str(company.credit_rating),
                str(company.capacity),
                str(company.capacity_utilization),
                str(company.inventory),
                str(company.capacity * company.capacity_utilization),
                str(company.production_cost),
                str(company.yield_rate),
                company.tech_level,
                str(company.rd_progress),
                company.patent_count,
                str(company.market_share),
                str(company.brand_reputation),
                str(company.order_backlog),
                dumps(company),
            ),
        )


def get_latest_game_row(connection, game_id: str):
    row = connection.execute(
        "SELECT * FROM game_instances WHERE game_id = ?",
        (game_id,),
    ).fetchone()
    if row is None:
        raise KeyError(game_id)
    return row


def get_latest_market(connection, game_id: str) -> MarketState:
    row = connection.execute(
        "SELECT state_json FROM market_snapshots WHERE game_id = ? ORDER BY day DESC, id DESC LIMIT 1",
        (game_id,),
    ).fetchone()
    if row is None:
        raise KeyError(game_id)
    return MarketState.model_validate(json.loads(row["state_json"]))


def get_latest_companies(connection, game_id: str) -> list[CompanyState]:
    latest_day_row = connection.execute(
        "SELECT MAX(day) AS day FROM company_snapshots WHERE game_id = ?",
        (game_id,),
    ).fetchone()
    if latest_day_row is None or latest_day_row["day"] is None:
        raise KeyError(game_id)
    rows = connection.execute(
        "SELECT state_json FROM company_snapshots WHERE game_id = ? AND day = ? ORDER BY company_id",
        (game_id, latest_day_row["day"]),
    ).fetchall()
    return [CompanyState.model_validate(json.loads(row["state_json"])) for row in rows]
