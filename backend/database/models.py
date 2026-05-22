from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

Tier = Literal["upstream", "midstream", "downstream", "foreign"]
Strategy = Literal["conservative", "aggressive", "rd_focused"]
Currency = Literal["CNY", "USD"]


class PurchaseOrder(BaseModel):
    supplier_id: str
    product: str
    quantity: Decimal = Decimal("0")
    max_price: Decimal = Decimal("0")


class CompanyState(BaseModel):
    company_id: str
    name: str
    tier: Tier
    strategy: Strategy
    currency: Currency
    cash: Decimal
    debt: Decimal
    revenue_ttm: Decimal = Decimal("0")
    profit_ttm: Decimal = Decimal("0")
    credit_rating: Decimal = Decimal("0.5")
    capacity: Decimal
    capacity_utilization: Decimal = Decimal("0")
    inventory: Decimal = Decimal("0")
    raw_material_stock: Decimal = Decimal("0")
    production_cost: Decimal
    yield_rate: Decimal = Decimal("0.8")
    tech_level: int
    rd_investment: Decimal = Decimal("0")
    rd_progress: Decimal = Decimal("0")
    patent_count: int = 0
    market_share: Decimal = Decimal("0")
    brand_reputation: Decimal = Decimal("0.5")
    customer_satisfaction: Decimal = Decimal("0.5")
    order_backlog: Decimal = Decimal("0")
    risk_appetite: Decimal = Decimal("0.5")
    rd_priority: Decimal = Decimal("0.5")
    expansion_drive: Decimal = Decimal("0.5")
    supplier_relations: dict[str, Decimal] = Field(default_factory=dict)
    customer_relations: dict[str, Decimal] = Field(default_factory=dict)
    memory_summary: str = ""


class MarketState(BaseModel):
    day: int = 1
    chip_demand: Decimal
    chip_demand_trend: Decimal = Decimal("0")
    chip_spot_price: Decimal
    chip_contract_price: Decimal
    wafer_demand: Decimal
    wafer_spot_price: Decimal
    equipment_lead_time: int
    equipment_price_index: Decimal
    usd_cny_rate: Decimal
    policy_support_level: Decimal
    tech_restriction_level: Decimal
    geopolitical_tension: Decimal
    active_events: list[str] = Field(default_factory=list)


class AgentIntent(BaseModel):
    company_id: str
    day: int
    production_volume: Decimal = Decimal("0")
    capacity_utilization_target: Decimal = Decimal("0")
    purchase_orders: list[PurchaseOrder] = Field(default_factory=list)
    sell_price: Decimal = Decimal("0")
    sell_quantity: Decimal = Decimal("0")
    priority_customers: list[str] = Field(default_factory=list)
    rd_spend: Decimal = Decimal("0")
    capex_spend: Decimal = Decimal("0")
    marketing_spend: Decimal = Decimal("0")
    loan_request: Decimal = Decimal("0")
    loan_repay: Decimal = Decimal("0")
    reasoning: str = ""
    confidence: Decimal = Decimal("0.5")


class TransactionRecord(BaseModel):
    seller_id: str
    buyer_id: str
    product_type: str
    quantity: Decimal
    unit_price: Decimal
    currency: Currency
    total_value: Decimal
    transaction_type: str = "spot"
    status: str = "completed"


class GameEvent(BaseModel):
    event_id: str
    category: str
    title: str
    description: str
    effects: dict[str, Any] = Field(default_factory=dict)
    duration_days: int = 1
    probability_base: Decimal = Decimal("0.05")
    trigger_conditions: dict[str, Any] = Field(default_factory=dict)
    subcategory: str | None = None
    news_template: str | None = None
    affected_companies: list[str] = Field(default_factory=list)


class GameState(BaseModel):
    game_id: str
    current_day: int
    market: MarketState
    companies: list[CompanyState]
    transactions: list[TransactionRecord] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)
    daily_report: str = ""


class CreateGameResponse(BaseModel):
    game_id: str
    current_day: int


class InterveneRequest(BaseModel):
    action: str
    event_id: str
    target_company: str | None = None


class AutoPlayRequest(BaseModel):
    enabled: bool
    speed: str = "auto_slow"


class SaveGameRequest(BaseModel):
    save_name: str = "快速存档"


class SaveSlotSummary(BaseModel):
    slot_id: int
    game_id: str
    save_name: str
    saved_at: str
    day: int
    leader_name: str = ""
    chip_price: str = "0"


class SaveGameResponse(BaseModel):
    slot: SaveSlotSummary


class SaveSlotListResponse(BaseModel):
    saves: list[SaveSlotSummary] = Field(default_factory=list)


class TrendHistoryResponse(BaseModel):
    days: list[int] = Field(default_factory=list)
    chip_spot_price: list[float] = Field(default_factory=list)
    chip_demand: list[float] = Field(default_factory=list)
    leader_cash: list[float] = Field(default_factory=list)


class ResumeGameResponse(BaseModel):
    game_id: str | None = None
