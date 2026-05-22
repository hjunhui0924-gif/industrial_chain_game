from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from backend.config import DB_PATH

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS game_instances (
    game_id TEXT PRIMARY KEY,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    current_day INTEGER DEFAULT 1,
    game_speed TEXT DEFAULT 'manual',
    status TEXT DEFAULT 'running',
    seed INTEGER,
    config_json TEXT
);

CREATE TABLE IF NOT EXISTS company_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    day INTEGER NOT NULL,
    company_id TEXT NOT NULL,
    cash TEXT NOT NULL,
    debt TEXT NOT NULL,
    revenue_day TEXT NOT NULL,
    profit_day TEXT NOT NULL,
    credit_rating TEXT NOT NULL,
    capacity TEXT NOT NULL,
    capacity_utilization TEXT NOT NULL,
    inventory TEXT NOT NULL,
    production_volume TEXT NOT NULL,
    production_cost TEXT NOT NULL,
    yield_rate TEXT NOT NULL,
    tech_level INTEGER NOT NULL,
    rd_progress TEXT NOT NULL,
    patent_count INTEGER NOT NULL,
    market_share TEXT NOT NULL,
    brand_reputation TEXT NOT NULL,
    order_backlog TEXT NOT NULL,
    state_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snapshot_lookup ON company_snapshots(game_id, day, company_id);

CREATE TABLE IF NOT EXISTS market_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    day INTEGER NOT NULL,
    chip_demand TEXT,
    chip_spot_price TEXT,
    wafer_spot_price TEXT,
    equipment_lead_time INTEGER,
    equipment_price_index TEXT,
    usd_cny_rate TEXT DEFAULT '7.2',
    policy_support_level TEXT,
    tech_restriction_level TEXT,
    geopolitical_tension TEXT,
    state_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    day INTEGER NOT NULL,
    seller_id TEXT NOT NULL,
    buyer_id TEXT NOT NULL,
    product_type TEXT NOT NULL,
    quantity TEXT NOT NULL,
    unit_price TEXT NOT NULL,
    currency TEXT NOT NULL,
    total_value TEXT NOT NULL,
    transaction_type TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    day INTEGER NOT NULL,
    company_id TEXT NOT NULL,
    intent_json TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    confidence TEXT NOT NULL,
    tokens_used INTEGER,
    latency_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_decision_lookup ON agent_decisions(game_id, day, company_id);

CREATE TABLE IF NOT EXISTS game_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    day INTEGER NOT NULL,
    event_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    raw_news_text TEXT,
    relevance_score TEXT,
    absurdity_score TEXT,
    replaced_by TEXT,
    affected_companies TEXT,
    effects_json TEXT NOT NULL,
    duration_days INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT 1
);

CREATE TABLE IF NOT EXISTS save_slots (
    slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    save_name TEXT NOT NULL,
    saved_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    day INTEGER NOT NULL,
    thumbnail_json TEXT,
    full_state_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS company_relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT NOT NULL,
    day INTEGER NOT NULL,
    company_a TEXT NOT NULL,
    company_b TEXT NOT NULL,
    trust_score TEXT NOT NULL DEFAULT '0.5',
    trade_volume_ttm TEXT DEFAULT '0',
    relation_type TEXT DEFAULT 'trade'
);
"""


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection() -> sqlite3.Connection:
    _ensure_parent(DB_PATH)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


async def init_database() -> None:
    with get_connection() as connection:
        connection.executescript(SCHEMA_SQL)


def dump_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)
