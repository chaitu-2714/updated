import logging

from config import MAX_STOCK_WEIGHT
from database.connection import get_db
from database.models import PortfolioItem, Stock, User
from services.portfolio_service import PortfolioService

logger = logging.getLogger(__name__)


class RiskService:
    """Portfolio risk analytics + per-stock concentration limits."""

    @staticmethod
    def analyze_user_portfolio(user_id: int) -> dict:
        portfolio = PortfolioService.get_user_portfolio(user_id)
        holdings = portfolio.get("holdings", [])
        balance = portfolio.get("balance", 0.0)
        invested = portfolio.get("total_portfolio_value", 0.0)
        net_worth = portfolio.get("total_net_worth", 0.0) or 1.0

        with get_db() as db:
            sectors = {}
            for item in holdings:
                stock = db.query(Stock).filter_by(id=item["stock_id"]).first()
                sector = stock.sector if stock else "Unknown"
                sectors[sector] = sectors.get(sector, 0.0) + item["current_value"]

        weights = [h["current_value"] / net_worth for h in holdings]
        hhi = sum(w * w for w in weights)
        top_weight = max(weights) if weights else 0.0
        sector_exposure = {
            name: round(value / net_worth * 100.0, 1) for name, value in sorted(sectors.items(), key=lambda kv: -kv[1])
        }
        cash_pct = round(balance / net_worth * 100.0, 1)

        # 0 (very safe) .. 100 (very concentrated / risky)
        score = min(100.0, round(hhi * 180.0 + top_weight * 40.0, 1))
        if score < 25:
            label = "Low risk - well diversified"
        elif score < 55:
            label = "Moderate risk"
        elif score < 75:
            label = "Concentrated - watch position sizing"
        else:
            label = "High concentration risk"

        breaches = [
            {"symbol": h["symbol"], "weight": round(h["current_value"] / net_worth * 100.0, 1)}
            for h in holdings
            if net_worth > 0 and h["current_value"] / net_worth > MAX_STOCK_WEIGHT
        ]

        return {
            "holdings": [
                {
                    "symbol": h["symbol"],
                    "value": h["current_value"],
                    "weight": round(h["current_value"] / net_worth * 100.0, 1),
                    "pnl_percent": h["pnl_percent"],
                }
                for h in holdings
            ],
            "invested": round(invested, 2),
            "cash": round(balance, 2),
            "cash_percent": cash_pct,
            "net_worth": round(net_worth, 2),
            "sector_exposure": sector_exposure,
            "hhi": round(hhi, 4),
            "top_holding_percent": round(top_weight * 100.0, 1),
            "risk_score": score,
            "risk_label": label,
            "max_stock_weight_percent": round(MAX_STOCK_WEIGHT * 100.0, 1),
            "limit_breaches": breaches,
        }

    @staticmethod
    def check_trade(user_id: int, symbol: str, quantity: float, price: float) -> dict:
        """Block a buy that would break the per-stock concentration limit."""
        portfolio = PortfolioService.get_user_portfolio(user_id)
        net_worth = portfolio.get("total_net_worth", 0.0) or 1.0
        existing = next((h for h in portfolio.get("holdings", []) if h["symbol"] == symbol), None)
        existing_value = existing["current_value"] if existing else 0.0
        trade_value = quantity * price
        projected = (existing_value + trade_value) / (net_worth + trade_value)

        if trade_value > portfolio.get("balance", 0.0):
            return {"allowed": False, "message": "Not enough cash for this trade."}
        if projected > MAX_STOCK_WEIGHT:
            return {
                "allowed": False,
                "message": (
                    f"Risk limit: {symbol} would be {projected * 100:.1f}% of your net worth "
                    f"(limit {MAX_STOCK_WEIGHT * 100:.0f}%). Reduce the quantity."
                ),
            }
        return {"allowed": True, "message": "Trade within risk limits."}
