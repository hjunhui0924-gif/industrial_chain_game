"""Run a deterministic 90-day autopilot smoke check for every player template."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.database.init_db import load_initial_companies, load_initial_market
from backend.engine.default_agent import build_default_plans
from backend.engine.product_catalog import prepare_realistic_seed
from backend.engine.supply_chain_engine import run_supply_chain_day


def main() -> None:
    rows = []
    for player_id in ("UPSTREAM_A", "UPSTREAM_B", "UPSTREAM_C", "MID_A", "MID_B", "MID_C", "DOWN_A", "DOWN_B", "DOWN_C"):
        companies = load_initial_companies()
        market = load_initial_market()
        prepare_realistic_seed(companies, market, player_id)
        player = next(company for company in companies if company.company_id == player_id)
        profit = Decimal("0")
        transaction_days = 0
        transactions = 0
        external_sales = Decimal("0")
        for day in range(2, 91):
            market.day = day
            result = run_supply_chain_day(companies, market, build_default_plans(companies, market, day), day)
            profit += result.profit_day[player_id]
            transaction_days += bool(result.transactions)
            transactions += len(result.transactions)
            external_sales += result.sales_quantity_by_company.get(player_id, Decimal("0")) if player.tier == "downstream" else Decimal("0")
        rows.append(
            {
                "player_id": player_id,
                "status": player.status,
                "cash_runway": str(player.cash_runway),
                "cumulative_profit": str(profit.quantize(Decimal("0.01"))),
                "transaction_days": transaction_days,
                "transactions": transactions,
                "external_sales": str(external_sales.quantize(Decimal("0.01"))),
            }
        )
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
