import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import MAX_STOCK_WEIGHT
from database.connection import get_db
from database.models import AgentDecisionAudit, Stock, StockHistory
from database.seed import seed_database
from services.agent_service import AgentService
from services.audit_service import AuditService
from services.automation_service import AlertService, OrderService
from services.backtest_service import BacktestService
from services.debate_service import DebateService
from services.risk_service import RiskService
from services.scenario_service import ScenarioService
from services.stock_service import StockService
from services.timeline_service import TimelineService


@pytest.fixture(scope="module")
def demo_user():
    seed_database()
    from services.auth_service import AuthService

    email = f"unique_{int(time.time())}@example.com"
    AuthService.signup(email, "secretpassword123")
    login = AuthService.login(email, "secretpassword123")
    user = login["user"]
    # make sure the user owns AAPL for the sell-side order tests
    StockService.buy_stock(user["id"], "AAPL", 20)

    # clear leftovers from earlier runs so "nothing fires" assertions stay stable
    from database.models import PriceAlert, PriceOrder

    with get_db() as db:
        db.query(PriceOrder).filter_by(user_id=user["id"], status="ACTIVE").update({"status": "CANCELLED"})
        db.query(PriceAlert).filter_by(user_id=user["id"], status="ACTIVE").update({"status": "CANCELLED"})
        db.commit()
    return user


def test_stop_loss_order_triggers_on_tick(demo_user):
    price = StockService.get_stock_by_symbol("AAPL")["price"]
    res = OrderService.create_order(demo_user["id"], "AAPL", "STOP_LOSS", round(price * 1.05, 2), 5)
    assert res["status"] == "success"
    order_id = res["order_id"]

    # price above the stop -> this order must not fire (other users' orders may)
    above = OrderService.evaluate_tick("AAPL", round(price * 1.10, 2))
    assert not any(e["order_id"] == order_id for e in above)

    # price at/below the stop -> order fires and sells
    events = OrderService.evaluate_tick("AAPL", round(price * 0.9, 2))
    assert any(e["order_id"] == order_id and e["status"] == "TRIGGERED" for e in events)

    orders = {o["id"]: o for o in OrderService.list_orders(demo_user["id"])}
    assert orders[order_id]["status"] == "TRIGGERED"


def test_take_profit_and_limit_buy(demo_user):
    price = StockService.get_stock_by_symbol("AAPL")["price"]

    tp = OrderService.create_order(demo_user["id"], "AAPL", "TAKE_PROFIT", round(price * 1.5, 2), 2)
    assert tp["status"] == "success"
    assert not any(e["order_id"] == tp["order_id"] for e in OrderService.evaluate_tick("AAPL", round(price * 1.4, 2)))
    fired = OrderService.evaluate_tick("AAPL", round(price * 1.6, 2))
    assert any(e["order_id"] == tp["order_id"] for e in fired)

    limit = OrderService.create_order(demo_user["id"], "MSFT", "LIMIT_BUY", 1.0, 1)
    assert limit["status"] == "success"
    fired = OrderService.evaluate_tick("MSFT", 0.9)
    assert any(e["order_id"] == limit["order_id"] and e["status"] == "TRIGGERED" for e in fired)


def test_order_validation_and_cancel(demo_user):
    bad = OrderService.create_order(demo_user["id"], "AAPL", "STOP_LOSS", 10, -1)
    assert bad["status"] == "fail"

    missing = OrderService.create_order(demo_user["id"], "NOPE123", "STOP_LOSS", 10, 1)
    assert missing["status"] == "fail"

    price = StockService.get_stock_by_symbol("AAPL")["price"]
    res = OrderService.create_order(demo_user["id"], "AAPL", "TAKE_PROFIT", round(price * 3, 2), 1)
    assert OrderService.cancel_order(res["order_id"], demo_user["id"])["status"] == "success"


def test_price_alert_fires_once(demo_user):
    price = StockService.get_stock_by_symbol("AAPL")["price"]
    res = AlertService.create_alert(demo_user["id"], "AAPL", "BELOW", round(price * 0.5, 2))
    assert res["status"] == "success"

    assert AlertService.evaluate_tick("AAPL", round(price * 0.8, 2)) == []
    fired = AlertService.evaluate_tick("AAPL", round(price * 0.4, 2))
    assert any(f["alert_id"] == res["alert_id"] for f in fired)
    # alert must not fire twice
    assert AlertService.evaluate_tick("AAPL", round(price * 0.3, 2)) == []


def test_audit_trail_and_provider_health():
    from database.models import Agent

    with get_db() as db:
        agent = db.query(Agent).first()
        agent_id = agent.id if agent else None

    if agent_id is None:
        res = AgentService.create_agent(f"Audit Bot {int(time.time()*1000)}", "test", "gemini-2.5-pro")
        agent_id = res["data"]["id"]

    AuditService.log_decision(
        agent_id, "gemini", "gemini-2.5-pro",
        {"decision": "BUY", "symbol": "AAPL", "quantity": 2, "reasoning": "unit test", "emotion": "Optimistic"},
        123.4,
    )
    AuditService.log_decision(agent_id, "fallback", "rule-based", {"decision": "HOLD"}, 1.0, success=True)

    rows = AuditService.recent(agent_id=agent_id, limit=5)
    assert rows and rows[0]["provider"] in ("gemini", "fallback")

    health = AuditService.provider_health()
    assert any(item["provider"] in ("gemini", "fallback") for item in health)
    assert all(0 <= item["success_rate"] <= 100 for item in health)


def test_debate_returns_three_turns():
    result = DebateService.run("AAPL")
    assert result["status"] == "success"
    roles = [turn["role"] for turn in result["turns"]]
    assert roles == ["Bull", "Bear", "Judge"]
    assert all(turn["text"] for turn in result["turns"])


def test_backtest_on_synthetic_history():
    symbol = f"BT{int(time.time())}"
    with get_db() as db:
        stock = Stock(symbol=symbol, name="Backtest Corp", sector="Technology", price=100.0, volatility=0.02)
        db.add(stock)
        db.flush()
        price = 100.0
        for i in range(120):
            price = price * (1.01 if i % 12 < 6 else 0.995)
            db.add(StockHistory(stock_id=stock.id, price=round(price, 2), volume=1000, timestamp=datetime.utcnow() + timedelta(seconds=i)))
        db.commit()

    result = BacktestService.run(symbol, "SMA_CROSS", 10000)
    assert result["status"] == "success"
    assert len(result["equity_curve"]) == result["points"] >= 100
    assert "benchmark_return" in result

    short = BacktestService.run("AAPL", "SMA_CROSS") if len(BacktestService._history("AAPL")) < 25 else result
    assert short["status"] in ("success", "fail")


def test_risk_analysis_and_limit(demo_user):
    data = RiskService.analyze_user_portfolio(demo_user["id"])
    assert data["net_worth"] > 0
    assert 0 <= data["risk_score"] <= 100
    assert "sector_exposure" in data

    price = StockService.get_stock_by_symbol("AAPL")["price"]
    blocked = RiskService.check_trade(demo_user["id"], "AAPL", 100000, price)
    assert blocked["allowed"] is False


def test_agent_dna_generates_persona():
    name = f"DNA Bot {int(time.time()*1000)}"
    res = AgentService.create_agent(name, "", "ollama/llama3", risk_appetite=0.9, patience=3, style="momentum")
    assert res["status"] == "success"
    data = res["data"]
    assert data["risk_appetite"] == pytest.approx(0.9)
    assert data["style"] == "momentum"
    assert "aggressive" in data["persona"].lower()


def test_agent_risk_limit_blocks_concentrated_buy():
    name = f"Risk Bot {int(time.time()*1000)}"
    res = AgentService.create_agent(name, "test", "gemini-2.5-pro")
    agent_id = res["data"]["id"]
    price = StockService.get_stock_by_symbol("AAPL")["price"]
    qty = (100000.0 * (MAX_STOCK_WEIGHT + 0.2)) / price
    blocked = AgentService.agent_buy_stock(agent_id, "AAPL", qty)
    assert blocked["status"] == "fail"
    assert "Risk limit" in blocked["message"]


def test_scenario_moves_prices_and_restores():
    with get_db() as db:
        snapshot = {s.symbol: s.price for s in db.query(Stock).all()}
        tech = db.query(Stock).filter_by(sector="Technology").first()
        tech_symbol, original = tech.symbol, tech.price

    try:
        result = ScenarioService.run("market_crash")
        assert result["status"] == "success"
        assert result["moved_count"] > 0

        moved = StockService.get_stock_by_symbol(tech_symbol)["price"]
        assert moved < original
    finally:
        # restore every price so later tests see a normal book
        with get_db() as db:
            for symbol, price in snapshot.items():
                stock = db.query(Stock).filter_by(symbol=symbol).first()
                if stock:
                    stock.price = price
            db.commit()


def test_timeline_builds_for_latest_news():
    from services.agent_orchestrator import AgentOrchestrator

    AgentOrchestrator.trigger_news_event("Unit test headline", "Unit test content for the timeline.")
    events = TimelineService.recent(limit=1)
    assert events
    data = TimelineService.build(events[0]["id"])
    assert data["status"] == "success"
    assert data["news"]["headline"]
