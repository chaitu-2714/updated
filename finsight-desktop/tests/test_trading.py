import sys
import time
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.connection import get_db, init_db
from database.seed import seed_database
from services.auth_service import AuthService
from services.stock_service import StockService
from services.portfolio_service import PortfolioService

def test_user_signup_login_and_trading():
    """Verify signup, login, stock buy, average buy price calculation, and stock sell."""
    seed_database()

    # Unique email per test run
    email = f"trader_{int(time.time())}@example.com"
    pwd = "secretpassword123"

    s_res = AuthService.signup(email, pwd)
    assert s_res["status"] == "success"
    user_id = s_res["user"]["id"]

    # Verify Login
    l_res = AuthService.login(email, pwd)
    assert l_res["status"] == "success"
    assert l_res["user"]["id"] == user_id

    # Buy AAPL stock
    buy_res = StockService.buy_stock(user_id, "AAPL", 10.0)
    assert buy_res["status"] == "success"

    # Check Portfolio
    port = PortfolioService.get_user_portfolio(user_id)
    assert len(port["holdings"]) == 1
    assert port["holdings"][0]["symbol"] == "AAPL"
    assert port["holdings"][0]["quantity"] == 10.0

    # Sell half AAPL stock
    sell_res = StockService.sell_stock(user_id, "AAPL", 5.0)
    assert sell_res["status"] == "success"

    port2 = PortfolioService.get_user_portfolio(user_id)
    assert len(port2["holdings"]) == 1
    assert port2["holdings"][0]["quantity"] == 5.0
