import logging
from datetime import timedelta

from database.connection import get_db
from database.models import AgentLog, NewsEvent, Stock, StockHistory, Transaction

logger = logging.getLogger(__name__)


class TimelineService:
    """News -> agent reactions -> trades -> price impact timeline."""

    @staticmethod
    def _price_before(db, stock_id: int, moment):
        row = (
            db.query(StockHistory)
            .filter(StockHistory.stock_id == stock_id, StockHistory.timestamp <= moment)
            .order_by(StockHistory.timestamp.desc())
            .first()
        )
        return row.price if row else None

    @staticmethod
    def _price_after(db, stock_id: int, moment):
        row = (
            db.query(StockHistory)
            .filter(StockHistory.stock_id == stock_id, StockHistory.timestamp > moment)
            .order_by(StockHistory.timestamp.asc())
            .first()
        )
        if row:
            return row.price
        # nothing in the 10 minute window yet - use the most recent tick instead
        latest = (
            db.query(StockHistory)
            .filter(StockHistory.stock_id == stock_id)
            .order_by(StockHistory.timestamp.desc())
            .first()
        )
        return latest.price if latest else None

    @staticmethod
    def build(news_id: int) -> dict:
        with get_db() as db:
            news = db.query(NewsEvent).filter_by(id=news_id).first()
            if not news:
                return {"status": "fail", "message": "News event not found."}

            moment = news.created_at
            window_end = moment + timedelta(minutes=10) if moment else None

            reactions = db.query(AgentLog).filter_by(news_event_id=news.id).all()
            reaction_items = [
                {
                    "agent": r.agent.name if r.agent else f"Agent #{r.agent_id}",
                    "sentiment": r.market_sentiment,
                    "action": r.actions_taken,
                    "insight": r.insight,
                }
                for r in reactions
            ]

            txns = (
                db.query(Transaction)
                .filter(Transaction.timestamp >= moment, Transaction.timestamp <= window_end)
                .order_by(Transaction.timestamp.asc())
                .all()
            ) if moment else []

            trades = []
            symbols = set()
            for txn in txns:
                stock = txn.stock
                if not stock:
                    continue
                symbols.add(stock.symbol)
                trades.append(
                    {
                        "time": txn.timestamp.strftime("%H:%M:%S") if txn.timestamp else "",
                        "symbol": stock.symbol,
                        "type": txn.type.upper(),
                        "quantity": txn.quantity,
                        "price": round(txn.price, 2),
                        "who": (txn.agent.name if txn.agent else (txn.user.email if txn.user else "system")),
                    }
                )

            impact = []
            for symbol in sorted(symbols):
                stock = db.query(Stock).filter_by(symbol=symbol).first()
                if not stock:
                    continue
                before = TimelineService._price_before(db, stock.id, moment)
                after = TimelineService._price_after(db, stock.id, window_end or moment)
                if before and after:
                    impact.append(
                        {
                            "symbol": symbol,
                            "before": round(before, 2),
                            "after": round(after, 2),
                            "change_pct": round((after - before) / before * 100.0, 2),
                        }
                    )

            return {
                "status": "success",
                "news": {
                    "id": news.id,
                    "headline": news.headline,
                    "content": news.content,
                    "time": news.created_at.strftime("%Y-%m-%d %H:%M:%S") if news.created_at else "",
                },
                "reactions": reaction_items,
                "trades": trades,
                "impact": impact,
            }

    @staticmethod
    def recent(limit: int = 5) -> list:
        with get_db() as db:
            rows = db.query(NewsEvent).order_by(NewsEvent.created_at.desc()).limit(limit).all()
            return [{"id": r.id, "headline": r.headline, "time": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else ""} for r in rows]
