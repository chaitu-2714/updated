import logging
from datetime import datetime

from database.connection import get_db
from database.models import Agent, CopyTrade, PortfolioItem, Stock
from services.notification_service import NotificationService
from services.stock_service import StockService

logger = logging.getLogger(__name__)


class CopyTradeService:
    """Mirror an AI agent's trades into a user's portfolio."""

    @staticmethod
    def follow(user_id: int, agent_id: int, max_per_trade: float = 5000.0) -> dict:
        try:
            max_per_trade = max(1.0, float(max_per_trade))
        except (TypeError, ValueError):
            return {"status": "fail", "message": "Max per trade must be a number."}

        with get_db() as db:
            agent = db.query(Agent).filter_by(id=agent_id).first()
            if not agent:
                return {"status": "fail", "message": "Agent not found."}
            existing = db.query(CopyTrade).filter_by(user_id=user_id, agent_id=agent_id).first()
            if existing:
                existing.status = "ACTIVE"
                existing.max_per_trade = max_per_trade
                db.commit()
                return {"status": "success", "message": f"Copy-trading '{agent.name}' re-enabled."}

            row = CopyTrade(user_id=user_id, agent_id=agent_id, max_per_trade=max_per_trade, status="ACTIVE")
            db.add(row)
            db.commit()
            name = agent.name

        NotificationService.push(
            "copy_trade",
            f"Copy-trading enabled: {name}",
            f"Up to ${max_per_trade:,.0f} per mirrored trade. Every buy/sell of this agent will be mirrored.",
            user_id=user_id,
        )
        return {"status": "success", "message": f"You now copy-trade '{name}' (max ${max_per_trade:,.0f} per trade)."}

    @staticmethod
    def unfollow(user_id: int, agent_id: int) -> dict:
        with get_db() as db:
            row = db.query(CopyTrade).filter_by(user_id=user_id, agent_id=agent_id).first()
            if not row:
                return {"status": "fail", "message": "You are not copy-trading this agent."}
            row.status = "PAUSED"
            db.commit()
        return {"status": "success", "message": "Copy-trading paused for this agent."}

    @staticmethod
    def list_followed(user_id: int) -> list:
        with get_db() as db:
            rows = db.query(CopyTrade).filter_by(user_id=user_id).all()
            return [
                {
                    "id": r.id,
                    "agent_id": r.agent_id,
                    "agent_name": r.agent.name if r.agent else f"Agent #{r.agent_id}",
                    "model": r.agent.model if r.agent else "-",
                    "status": r.status,
                    "max_per_trade": r.max_per_trade,
                    "mirrored_trades": r.mirrored_trades or 0,
                    "last_mirror_at": r.last_mirror_at.strftime("%Y-%m-%d %H:%M:%S") if r.last_mirror_at else "-",
                }
                for r in rows
            ]

    @staticmethod
    def mirror(agent_id: int, symbol: str, side: str, quantity: float, price: float) -> list:
        """Mirror one agent trade to every active follower."""
        side = (side or "").upper()
        results = []
        with get_db() as db:
            followers = db.query(CopyTrade).filter_by(agent_id=agent_id, status="ACTIVE").all()
            pending = [(f.user_id, f.id, f.max_per_trade) for f in followers]

        for user_id, copy_id, max_per_trade in pending:
            try:
                if side == "BUY":
                    budget = min(max_per_trade, quantity * price)
                    qty = int(budget // price) if price > 0 else 0
                    if qty <= 0:
                        results.append({"user_id": user_id, "status": "skipped", "message": "Budget too small"})
                        continue
                    res = StockService.buy_stock(user_id, symbol, float(qty))
                elif side == "SELL":
                    with get_db() as db:
                        stock = db.query(Stock).filter_by(symbol=symbol).first()
                        holding = (
                            db.query(PortfolioItem)
                            .filter_by(user_id=user_id, stock_id=stock.id)
                            .first()
                            if stock
                            else None
                        )
                        owned = holding.quantity if holding else 0.0
                    qty = min(quantity, owned)
                    if qty <= 0:
                        results.append({"user_id": user_id, "status": "skipped", "message": "Nothing to sell"})
                        continue
                    res = StockService.sell_stock(user_id, symbol, qty)
                else:
                    continue

                ok = res.get("status") == "success"
                results.append({"user_id": user_id, "status": "ok" if ok else "failed", "message": res.get("message", "")})
                if ok:
                    with get_db() as db:
                        row = db.query(CopyTrade).filter_by(id=copy_id).first()
                        if row:
                            row.mirrored_trades = (row.mirrored_trades or 0) + 1
                            row.last_mirror_at = datetime.utcnow()
                            db.commit()
                    NotificationService.push(
                        "copy_trade",
                        f"Copied {side} {qty:g} {symbol}",
                        res.get("message", ""),
                        user_id=user_id,
                    )
            except Exception as exc:  # noqa: BLE001 - one follower must not break others
                logger.error("Copy-trade mirror failed for user %s: %s", user_id, exc)
                results.append({"user_id": user_id, "status": "failed", "message": str(exc)})
        return results
