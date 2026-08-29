from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
FRONTEND_DIR = ROOT_DIR / "frontend"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"
DB_PATH = DATA_DIR / "game.db"
DEFAULT_GAME_SPEED = "manual"
DEFAULT_STATUS = "running"
DEFAULT_USD_CNY_RATE = Decimal("7.2")
DEFAULT_POLICY_SUPPORT = Decimal("0.50")
DEFAULT_TECH_RESTRICTION = Decimal("0.20")
DEFAULT_GEOPOLITICAL_TENSION = Decimal("0.25")
INITIAL_RELATION_TRUST = Decimal("0.50")
SUBSIDY_INTERVAL_DAYS = 10
BASE_LOAN_RATE_DAILY = Decimal("0.000095")
# A new demo company should have one quarter of normal operating cash, not
# thousands of idle days. This keeps bankruptcy possible while leaving room
# for the player to recover through sales, financing, or production cuts.
DEMO_INITIAL_CASH_RUNWAY_DAYS = Decimal("90")
DEMO_BALANCE_PROFILE = "quarterly_v1"
