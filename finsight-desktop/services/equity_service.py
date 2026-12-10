import logging
from datetime import datetime, timedelta

from database.connection import get_db
from database.models import EquitySnapshot
from services.portfolio_service import PortfolioService

logger = logging.getLogger(__name__)

MIN_SECONDS_BETWEEN_SNAPSHOTS = 60


class EquityService:
    """Records net worth over time so the app can draw an equity curve."""

    @staticmethod
    def snapshot(user_id: int, force: bool = False) -> dict | None:
        portfolio = PortfolioService.get_user_portfolio(user_id)
        if not portfolio:
            return None

        with get_db() as db:
            last = (
                db.query(EquitySnapshot)
                .filter_by(user_id=user_id)
                .order_by(EquitySnapshot.created_at.desc())
                .first()
            )
            if not force and last and last.created_at and (datetime.utcnow() - last.created_at) < timedelta(
                seconds=MIN_SECONDS_BETWEEN_SNAPSHOTS
            ):
                return None

            row = EquitySnapshot(
                user_id=user_id,
                net_worth=portfolio["total_net_worth"],
                cash=portfolio["balance"],
                holdings_value=portfolio["total_portfolio_value"],
            )
            db.add(row)
            db.commit()
            return {
                "net_worth": row.net_worth,
                "cash": row.cash,
                "holdings_value": row.holdings_value,
                "created_at": row.created_at,
            }

    @staticmethod
    def history(user_id: int, limit: int = 300) -> list:
        with get_db() as db:
            rows = (
                db.query(EquitySnapshot)
                .filter_by(user_id=user_id)
                .order_by(EquitySnapshot.created_at.asc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "net_worth": round(r.net_worth, 2),
                    "cash": round(r.cash, 2),
                    "holdings_value": round(r.holdings_value, 2),
                    "time": r.created_at.strftime("%H:%M:%S") if r.created_at else "",
                    "date": r.created_at.strftime("%Y-%m-%d") if r.created_at else "",
                }
                for r in rows
            ]

    @staticmethod
    def drawdown(user_id: int) -> dict:
        history = EquityService.history(user_id)
        if not history:
            return {"max_drawdown": 0.0, "peak": 0.0, "current": 0.0}
        peak = history[0]["net_worth"]
        max_dd = 0.0
        for point in history:
            peak = max(peak, point["net_worth"])
            if peak > 0:
                max_dd = max(max_dd, (peak - point["net_worth"]) / peak * 100.0)
        return {
            "max_drawdown": round(max_dd, 2),
            "peak": round(peak, 2),
            "current": history[-1]["net_worth"],
        }
