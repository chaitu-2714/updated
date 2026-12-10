import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import USD_INR_RATE
from database.connection import get_db
from database.models import Notification, Stock, Transaction
from database.seed import seed_database
from services.agent_service import AgentService
from services.auth_service import AuthService
from services.copy_trade_service import CopyTradeService
from services.equity_service import EquityService
from services.notification_service import NotificationService
from services.stock_service import StockService
from services.tax_service import TaxService
from services.tournament_service import TournamentService
from utils import money


@pytest.fixture(scope="module")
def user():
    seed_database()
    email = f"extras_{int(time.time())}@example.com"
    AuthService.signup(email, "secretpassword123")
    return AuthService.login(email, "secretpassword123")["user"]


def test_money_formatter_usd_and_inr():
    money.set_currency("USD")
    assert money.fmt(1234.5) == "$1,234.50"
    assert money.get_currency() == "USD"

    money.set_currency("INR")
    inr = money.fmt(100.0)
    assert inr.startswith("₹")
    assert money.to_display(100.0) == pytest.approx(100.0 * USD_INR_RATE)
    assert money._indian_group(1234567.89) == "12,34,567.89"
    money.set_currency("USD")


def test_notification_push_count_and_read(user):
    before = NotificationService.unread_count(user["id"])
    NotificationService.push("test", "Unit test notification", "hello", user_id=user["id"])
    assert NotificationService.unread_count(user["id"]) == before + 1

    rows = NotificationService.recent(user["id"], limit=5)
    assert rows and rows[0]["title"] == "Unit test notification"

    NotificationService.mark_all_read(user["id"])
    assert NotificationService.unread_count(user["id"]) == 0


def test_equity_snapshot_and_drawdown(user):
    StockService.buy_stock(user["id"], "AAPL", 3)
    snap = EquityService.snapshot(user["id"], force=True)
    assert snap is not None and snap["net_worth"] > 0

    EquityService.snapshot(user["id"], force=True)
    history = EquityService.history(user["id"])
    assert len(history) >= 2
    stats = EquityService.drawdown(user["id"])
    assert stats["max_drawdown"] >= 0


def test_copy_trade_mirrors_agent_buy(user):
    """A followed agent's buy is mirrored into the user's portfolio."""
    agent = AgentService.create_agent(
        f"CopySrc {int(time.time()*1000)}", "mirror test", "gemini-2.5-pro"
    )
    agent_id = agent["data"]["id"]

    res = CopyTradeService.follow(user["id"], agent_id, 20000)
    assert res["status"] == "success"

    followed = CopyTradeService.list_followed(user["id"])
    assert any(f["agent_id"] == agent_id and f["status"] == "ACTIVE" for f in followed)

    price = StockService.get_stock_by_symbol("MSFT")["price"]
    before = {h["symbol"]: h["quantity"] for h in __import__("services.portfolio_service", fromlist=["x"]).PortfolioService.get_user_portfolio(user["id"])["holdings"]}
    buy = AgentService.agent_buy_stock(agent_id, "MSFT", 2)
    assert buy["status"] == "success"

    after = {h["symbol"]: h["quantity"] for h in __import__("services.portfolio_service", fromlist=["x"]).PortfolioService.get_user_portfolio(user["id"])["holdings"]}
    assert after.get("MSFT", 0) > before.get("MSFT", 0)

    followed = {f["agent_id"]: f for f in CopyTradeService.list_followed(user["id"])}
    assert followed[agent_id]["mirrored_trades"] >= 1

    assert CopyTradeService.unfollow(user["id"], agent_id)["status"] == "success"


def test_copy_trade_mirrors_agent_sell(user):
    agent = AgentService.create_agent(
        f"CopySell {int(time.time()*1000)}", "mirror sell", "gemini-2.5-pro"
    )
    agent_id = agent["data"]["id"]
    CopyTradeService.follow(user["id"], agent_id, 20000)
    AgentService.agent_buy_stock(agent_id, "TSLA", 2)
    sell = AgentService.agent_sell_stock(agent_id, "TSLA", 1)
    assert sell["status"] == "success"
    followed = {f["agent_id"]: f for f in CopyTradeService.list_followed(user["id"])}
    assert followed[agent_id]["mirrored_trades"] >= 2


def test_tournament_standings_have_badges():
    data = TournamentService.standings()
    assert data["season"].count("-W") == 1
    assert data["standings"]
    assert any(row["badges"] for row in data["standings"])
    ranked = [row["rank"] for row in data["standings"]]
    assert ranked == list(range(1, len(ranked) + 1))


def test_fifo_tax_report_and_csv(user, tmp_path):
    """FIFO: buy 10@100, buy 10@200, sell 15@250 -> 10*(150) + 5*(50) = 1750."""
    with get_db() as db:
        stock = db.query(Stock).filter_by(symbol="FIFO_TEST").first()
        if not stock:
            stock = Stock(symbol="FIFO_TEST", name="FIFO Test", sector="Technology", price=250.0, volatility=0.02)
            db.add(stock)
            db.commit()
        stock_id = stock.id
        base = datetime.utcnow() - timedelta(days=10)
        db.add(Transaction(user_id=user["id"], stock_id=stock_id, type="buy", quantity=10, price=100.0, timestamp=base))
        db.add(Transaction(user_id=user["id"], stock_id=stock_id, type="buy", quantity=10, price=200.0, timestamp=base + timedelta(days=1)))
        db.add(Transaction(user_id=user["id"], stock_id=stock_id, type="sell", quantity=15, price=250.0, timestamp=base + timedelta(days=2)))
        db.commit()

    data = TaxService.realized_pnl(user["id"])
    fifo_rows = [r for r in data["rows"] if r["symbol"] == "FIFO_TEST"]
    assert fifo_rows, "FIFO sell should be reported"
    assert fifo_rows[0]["gain"] == pytest.approx(1750.0, rel=1e-6)
    assert fifo_rows[0]["bucket"] == "STCG"

    export = TaxService.export_csv(user["id"], tmp_path / "tax.csv")
    assert export["status"] == "success"
    assert (tmp_path / "tax.csv").exists()
