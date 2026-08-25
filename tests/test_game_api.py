from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.database.db as database
from backend.main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "api.db")
    with TestClient(app) as test_client:
        yield test_client


def test_player_plan_api_validates_submits_and_advances_day(client: TestClient):
    created = client.post("/api/game/new", json={"player_company_id": "MID_A"})
    assert created.status_code == 200
    game_id = created.json()["game_id"]
    initial_state = client.get(f"/api/game/{game_id}/state")
    assert initial_state.status_code == 200
    initial_payload = initial_state.json()
    player_seed = next(company for company in initial_payload["companies"] if company["company_id"] == "MID_A")
    assert float(player_seed["cash"]) == 60000000000
    assert float(player_seed["capacity"]) == 2200000
    assert initial_payload["market"]["external_demand"]["packaged_chip"] == "6000000"

    plan = {
        "production_plan": [{"product_id": "chip_28nm", "quantity": "20"}],
        "sales_plan": [{"product_id": "chip_28nm", "segment": "internal", "quantity": "20", "unit_price": "30"}],
        "rd_budget": "1000",
        "capex_budget": "1000",
        "cash_reserve_target": "10000",
        "reasoning": "先维持交付，再保留研发和现金储备。",
    }

    validation = client.post(f"/api/game/{game_id}/plan/validate", json=plan)
    assert validation.status_code == 200
    assert validation.json()["valid"] is True

    submitted = client.post(f"/api/game/{game_id}/plan", json=plan)
    assert submitted.status_code == 200
    assert submitted.json()["valid"] is True

    stepped = client.post(f"/api/game/{game_id}/step")
    assert stepped.status_code == 200
    assert stepped.json()["current_day"] == 2
    assert stepped.json()["player_plan_status"] == "required"
    assert stepped.json()["products"]

    decisions = client.get(f"/api/game/{game_id}/decisions")
    ledger = client.get(f"/api/game/{game_id}/ledger")
    assert decisions.status_code == 200
    assert len(decisions.json()["decisions"]) == 9
    assert ledger.status_code == 200
    assert ledger.json()["entries"]

    saved = client.post(f"/api/game/{game_id}/save", json={"save_name": "竖切片测试"})
    assert saved.status_code == 200
    slot_id = saved.json()["slot"]["slot_id"]
    loaded = client.post(f"/api/saves/{slot_id}/load")
    assert loaded.status_code == 200
    assert loaded.json()["player_company_id"] == "MID_A"
    assert loaded.json()["companies"][0]["primary_product_id"]


def test_step_requires_a_player_plan(client: TestClient):
    created = client.post("/api/game/new", json={"player_company_id": "MID_A"})
    game_id = created.json()["game_id"]

    response = client.post(f"/api/game/{game_id}/step")

    assert response.status_code == 409
    assert "经营计划" in response.json()["detail"]
