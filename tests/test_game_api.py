import json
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
    assert 89 <= float(player_seed["cash_runway"]) <= 91
    assert float(player_seed["cash"]) < 60000000000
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
    stepped_payload = stepped.json()
    assert stepped_payload["current_day"] == 2
    assert stepped_payload["player_plan_status"] == "required"
    assert stepped_payload["products"]
    settlement = stepped_payload["settlement"]
    assert settlement["day"] == 2
    assert settlement["production_started"]["chip_28nm"] == "20.00"
    assert settlement["reconciliation"]["cash_balance_error"] == "0.00"
    assert settlement["cash_flow"]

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


def test_new_game_accepts_player_name_and_exposes_quarter_scenario(client: TestClient):
    created = client.post(
        "/api/game/new",
        json={
            "company_template_id": "MID_A",
            "player_company_name": "星河芯源",
            "scenario_id": "quarterly_v1",
        },
    )

    assert created.status_code == 200
    payload = created.json()
    assert payload["player_company_name"] == "星河芯源"
    assert payload["scenario"]["total_days"] == 90
    assert payload["scenario"]["remaining_days"] == 90

    state = client.get(f"/api/game/{payload['game_id']}/state")
    assert state.status_code == 200
    state_payload = state.json()
    player = next(company for company in state_payload["companies"] if company["company_id"] == "MID_A")
    assert player["name"] == "星河芯源"
    assert player["template_id"] == "MID_A"
    assert state_payload["player_company_name"] == "星河芯源"
    assert state_payload["scenario"]["scenario_id"] == "quarterly_v1"

    saved = client.post(f"/api/game/{payload['game_id']}/save", json={"save_name": "星河芯源·开局"})
    assert saved.status_code == 200
    loaded = client.post(f"/api/saves/{saved.json()['slot']['slot_id']}/load")
    assert loaded.status_code == 200
    assert loaded.json()["player_company_name"] == "星河芯源"
    loaded_player = next(company for company in loaded.json()["companies"] if company["company_id"] == "MID_A")
    assert loaded_player["name"] == "星河芯源"


def test_new_game_rejects_invalid_or_duplicate_player_names_and_lists_templates(client: TestClient):
    templates = client.get("/api/game/templates")
    assert templates.status_code == 200
    assert len(templates.json()["templates"]) == 9
    assert all("template_name" in item and "cash_runway" in item for item in templates.json()["templates"])

    for invalid_name in ["", "A", " "]:
        response = client.post(
            "/api/game/new",
            json={"company_template_id": "MID_A", "player_company_name": invalid_name},
        )
        assert response.status_code == 400

    duplicate = client.post(
        "/api/game/new",
        json={"company_template_id": "MID_A", "player_company_name": "华虹半导体"},
    )
    assert duplicate.status_code == 400


def test_step_requires_a_player_plan(client: TestClient):
    created = client.post("/api/game/new", json={"player_company_id": "MID_A"})
    game_id = created.json()["game_id"]

    response = client.post(f"/api/game/{game_id}/step")

    assert response.status_code == 409
    assert "经营计划" in response.json()["detail"]


def test_quarter_ends_after_day_90_and_cannot_advance_to_day_91(client: TestClient):
    created = client.post(
        "/api/game/new",
        json={"company_template_id": "MID_A", "player_company_name": "季度验证企业"},
    )
    assert created.status_code == 200
    game_id = created.json()["game_id"]
    empty_plan = {
        "production_plan": [],
        "purchase_orders": [],
        "sales_plan": [],
        "contract_actions": [],
        "rd_budget": "0",
        "capex_budget": "0",
        "marketing_spend": "0",
        "loan_request": "0",
        "loan_repay": "0",
        "cash_reserve_target": "0",
        "reasoning": "季度边界测试。",
        "confidence": "0.75",
    }

    for expected_day in range(2, 91):
        submitted = client.post(f"/api/game/{game_id}/plan", json=empty_plan)
        assert submitted.status_code == 200
        assert submitted.json()["valid"] is True
        stepped = client.post(f"/api/game/{game_id}/step")
        assert stepped.status_code == 200
        assert stepped.json()["current_day"] == expected_day

    final_state = client.get(f"/api/game/{game_id}/state")
    assert final_state.status_code == 200
    assert final_state.json()["scenario"]["status"] == "completed"
    assert final_state.json()["scenario"]["remaining_days"] == 0
    assert final_state.json()["player_plan_status"] == "completed"
    assert final_state.json()["quarter_result"]["current_day"] == 90
    assert final_state.json()["quarter_result"]["status"] == "completed"
    assert len(final_state.json()["quarter_result"]["objectives"]) == 4

    after_end = client.post(f"/api/game/{game_id}/step")
    assert after_end.status_code == 409
    assert "第 91 天" in after_end.json()["detail"]


def test_contract_offer_can_be_accepted_and_creates_a_real_delivery_obligation(client: TestClient):
    created = client.post(
        "/api/game/new",
        json={"company_template_id": "MID_A", "player_company_name": "合同验证企业"},
    )
    assert created.status_code == 200
    game_id = created.json()["game_id"]
    initial = client.get(f"/api/game/{game_id}/state").json()
    assert len(initial["contract_offers"]) == 1
    offer = initial["contract_offers"][0]
    assert offer["seller_id"] == "MID_A"
    assert offer["buyer_id"] == "DOWN_A"
    assert offer["status"] == "offered"

    plan = {
        "contract_actions": [{"action": "accept", "contract_id": offer["contract_id"]}],
        "production_plan": [],
        "purchase_orders": [],
        "sales_plan": [],
        "rd_budget": "0",
        "capex_budget": "0",
        "marketing_spend": "0",
        "loan_request": "0",
        "loan_repay": "0",
        "cash_reserve_target": "0",
        "reasoning": "先接受稳定订单，再安排产能。",
        "confidence": "0.75",
    }
    validation = client.post(f"/api/game/{game_id}/plan/validate", json=plan)
    assert validation.status_code == 200
    assert validation.json()["valid"] is True
    submitted = client.post(f"/api/game/{game_id}/plan", json=plan)
    assert submitted.status_code == 200
    stepped = client.post(f"/api/game/{game_id}/step")
    assert stepped.status_code == 200
    payload = stepped.json()
    player = next(company for company in payload["companies"] if company["company_id"] == "MID_A")
    contract = next(contract for contract in player["contracts"] if contract["contract_id"] == offer["contract_id"])
    assert contract["status"] in {"active", "partial", "completed"}
    assert payload["settlement"]["contract_delivered"]
    assert any(tx["transaction_type"] == "contract" for tx in payload["transactions"])


def test_loading_save_restores_pending_plan_quarter_state_and_history(client: TestClient):
    created = client.post(
        "/api/game/new",
        json={"company_template_id": "MID_A", "player_company_name": "存档恢复企业"},
    )
    assert created.status_code == 200
    game_id = created.json()["game_id"]
    empty_plan = {
        "production_plan": [],
        "purchase_orders": [],
        "sales_plan": [],
        "contract_actions": [],
        "rd_budget": "0",
        "capex_budget": "0",
        "marketing_spend": "0",
        "loan_request": "0",
        "loan_repay": "0",
        "cash_reserve_target": "0",
        "reasoning": "存档恢复测试。",
        "confidence": "0.75",
    }

    first_submit = client.post(f"/api/game/{game_id}/plan", json=empty_plan)
    assert first_submit.status_code == 200
    first_step = client.post(f"/api/game/{game_id}/step")
    assert first_step.status_code == 200
    assert first_step.json()["current_day"] == 2

    pending_submit = client.post(f"/api/game/{game_id}/plan", json=empty_plan)
    assert pending_submit.status_code == 200
    saved_state = client.get(f"/api/game/{game_id}/state").json()
    assert saved_state["player_plan_status"] == "submitted"
    assert saved_state["pending_plan"] is not None
    assert saved_state["settlement"]["day"] == 2

    saved = client.post(f"/api/game/{game_id}/save", json={"save_name": "存档恢复测试"})
    assert saved.status_code == 200
    slot_id = saved.json()["slot"]["slot_id"]

    second_step = client.post(f"/api/game/{game_id}/step")
    assert second_step.status_code == 200
    assert second_step.json()["current_day"] == 3
    assert client.get(f"/api/game/{game_id}/history").json()["days"] == [1, 2, 3]

    loaded = client.post(f"/api/saves/{slot_id}/load")
    assert loaded.status_code == 200
    loaded_payload = loaded.json()
    assert loaded_payload["current_day"] == 2
    assert loaded_payload["player_company_name"] == "存档恢复企业"
    assert loaded_payload["scenario"]["status"] == "running"
    assert loaded_payload["player_plan_status"] == "submitted"
    assert loaded_payload["pending_plan"] is not None
    assert loaded_payload["settlement"]["day"] == 2

    restored_state = client.get(f"/api/game/{game_id}/state").json()
    assert restored_state["current_day"] == 2
    assert restored_state["player_plan_status"] == "submitted"
    assert client.get(f"/api/game/{game_id}/history").json()["days"] == [1, 2]
    assert len(client.get(f"/api/game/{game_id}/decisions").json()["decisions"]) == 9

    resumed = client.post(f"/api/game/{game_id}/step")
    assert resumed.status_code == 200
    assert resumed.json()["current_day"] == 3


def test_contract_can_be_cancelled_before_delivery_and_stops_future_delivery(client: TestClient):
    created = client.post(
        "/api/game/new",
        json={"company_template_id": "MID_A", "player_company_name": "合同取消企业"},
    )
    assert created.status_code == 200
    game_id = created.json()["game_id"]
    initial = client.get(f"/api/game/{game_id}/state").json()
    offer = initial["contract_offers"][0]

    # Make the fixture represent a player with no finished stock, so the
    # accepted contract remains active and the cancellation path is reachable
    # without inventing a public cheat or a new API just for the test.
    with database.get_connection() as connection:
        row = connection.execute(
            "SELECT id, state_json FROM company_snapshots WHERE game_id = ? AND day = 1 AND company_id = ?",
            (game_id, "MID_A"),
        ).fetchone()
        state = json.loads(row["state_json"])
        state["inventory"] = "0"
        state["finished_inventory"] = {"chip_28nm": "0"}
        connection.execute("UPDATE company_snapshots SET state_json = ?, inventory = ? WHERE id = ?", (json.dumps(state), "0", row["id"]))

    accept_plan = {
        "contract_actions": [{"action": "accept", "contract_id": offer["contract_id"]}],
        "production_plan": [],
        "purchase_orders": [],
        "sales_plan": [],
        "reasoning": "先观察合同交付压力。",
    }
    assert client.post(f"/api/game/{game_id}/plan", json=accept_plan).json()["valid"] is True
    accepted = client.post(f"/api/game/{game_id}/step")
    assert accepted.status_code == 200
    active = next(item for item in accepted.json()["companies"] if item["company_id"] == "MID_A")["contracts"][0]
    assert active["status"] == "active"
    assert accepted.json()["settlement"]["contract_delivered"] == {}

    cancel_plan = {
        "contract_actions": [{"action": "cancel", "contract_id": offer["contract_id"]}],
        "production_plan": [],
        "purchase_orders": [],
        "sales_plan": [],
        "reasoning": "库存不足，及时取消以避免继续承担交付义务。",
    }
    validation = client.post(f"/api/game/{game_id}/plan/validate", json=cancel_plan)
    assert validation.status_code == 200
    assert validation.json()["valid"] is True
    cancelled = client.post(f"/api/game/{game_id}/plan", json=cancel_plan)
    assert cancelled.json()["valid"] is True
    next_day = client.post(f"/api/game/{game_id}/step")
    assert next_day.status_code == 200
    cancelled_contract = next(item for item in next_day.json()["companies"] if item["company_id"] == "MID_A")["contracts"][0]
    assert cancelled_contract["status"] == "cancelled"
    assert next_day.json()["settlement"]["contract_delivered"] == {}
    assert not any(item["transaction_type"] == "contract" for item in next_day.json()["transactions"])
