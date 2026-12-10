import logging
from database.connection import get_db
from database.models import User, PortfolioItem, Stock

logger = logging.getLogger(__name__)

class PortfolioService:
    @staticmethod
    def get_user_portfolio(user_id: int) -> dict:
        """
        Fetch portfolio details for a user:
        - balance: cash balance
        - holdings: list of {stock_id, symbol, name, logo_url, quantity, average_buy_price, current_price, current_value, pnl, pnl_percent}
        - total_portfolio_value: sum of current valuation of holdings
        - total_net_worth: balance + total_portfolio_value
        - total_pnl: sum of pnl across holdings
        """
        with get_db() as db:
            user = db.query(User).filter_by(id=user_id).first()
            if not user:
                return {
                    "balance": 0.0,
                    "holdings": [],
                    "total_portfolio_value": 0.0,
                    "total_net_worth": 0.0,
                    "total_pnl": 0.0
                }

            items = (
                db.query(PortfolioItem)
                .join(Stock, PortfolioItem.stock_id == Stock.id)
                .filter(PortfolioItem.user_id == user_id)
                .all()
            )

            holdings = []
            total_portfolio_value = 0.0
            total_cost_basis = 0.0

            for item in items:
                stock = item.stock
                qty = item.quantity
                avg_price = item.average_buy_price
                curr_price = stock.price if stock else 0.0

                curr_value = qty * curr_price
                cost_basis = qty * avg_price
                pnl = curr_value - cost_basis
                pnl_percent = ((curr_price - avg_price) / avg_price * 100.0) if avg_price > 0 else 0.0

                total_portfolio_value += curr_value
                total_cost_basis += cost_basis

                holdings.append({
                    "stock_id": stock.id,
                    "symbol": stock.symbol,
                    "name": stock.name,
                    "logo_url": stock.logo_url,
                    "quantity": qty,
                    "average_buy_price": round(avg_price, 2),
                    "current_price": round(curr_price, 2),
                    "current_value": round(curr_value, 2),
                    "pnl": round(pnl, 2),
                    "pnl_percent": round(pnl_percent, 2)
                })

            total_net_worth = user.balance + total_portfolio_value
            total_pnl = total_portfolio_value - total_cost_basis

            return {
                "balance": round(user.balance, 2),
                "holdings": holdings,
                "total_portfolio_value": round(total_portfolio_value, 2),
                "total_net_worth": round(total_net_worth, 2),
                "total_pnl": round(total_pnl, 2)
            }
