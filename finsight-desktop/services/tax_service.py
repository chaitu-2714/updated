import csv
import logging
from datetime import datetime
from pathlib import Path

from database.connection import get_db
from database.models import Stock, Transaction

logger = logging.getLogger(__name__)

LONG_TERM_DAYS = 365


class TaxService:
    """FIFO realised profit/loss report with STCG / LTCG split."""

    @staticmethod
    def realized_pnl(user_id: int) -> dict:
        with get_db() as db:
            txns = (
                db.query(Transaction)
                .filter(Transaction.user_id == user_id)
                .order_by(Transaction.timestamp.asc())
                .all()
            )
            rows = []
            lots = {}  # stock_id -> list of {qty, price, time}
            realized_total = 0.0
            stcg = 0.0
            ltcg = 0.0

            for txn in txns:
                stock = db.query(Stock).filter_by(id=txn.stock_id).first()
                symbol = stock.symbol if stock else f"#{txn.stock_id}"
                when = txn.timestamp or datetime.utcnow()

                if txn.type == "buy":
                    lots.setdefault(txn.stock_id, []).append(
                        {"qty": txn.quantity, "price": txn.price, "time": when}
                    )
                    continue

                # sell -> consume FIFO lots
                remaining = txn.quantity
                cost_basis = 0.0
                holding_days_weighted = 0.0
                while remaining > 1e-9 and lots.get(txn.stock_id):
                    lot = lots[txn.stock_id][0]
                    take = min(remaining, lot["qty"])
                    cost_basis += take * lot["price"]
                    holding_days_weighted += take * max(0, (when - lot["time"]).days)
                    lot["qty"] -= take
                    remaining -= take
                    if lot["qty"] <= 1e-9:
                        lots[txn.stock_id].pop(0)

                matched = txn.quantity - remaining
                proceeds = matched * txn.price
                gain = proceeds - cost_basis
                avg_days = (holding_days_weighted / matched) if matched else 0
                bucket = "LTCG" if avg_days > LONG_TERM_DAYS else "STCG"

                realized_total += gain
                if bucket == "LTCG":
                    ltcg += gain
                else:
                    stcg += gain

                rows.append(
                    {
                        "date": when.strftime("%Y-%m-%d"),
                        "symbol": symbol,
                        "quantity": round(matched, 4),
                        "sell_price": round(txn.price, 2),
                        "cost_basis": round(cost_basis, 2),
                        "proceeds": round(proceeds, 2),
                        "gain": round(gain, 2),
                        "holding_days": int(avg_days),
                        "bucket": bucket,
                    }
                )

        return {
            "rows": rows,
            "summary": {
                "realized_total": round(realized_total, 2),
                "stcg": round(stcg, 2),
                "ltcg": round(ltcg, 2),
                "sells": len(rows),
                "wins": sum(1 for r in rows if r["gain"] > 0),
                "losses": sum(1 for r in rows if r["gain"] < 0),
            },
        }

    @staticmethod
    def export_csv(user_id: int, path) -> dict:
        data = TaxService.realized_pnl(user_id)
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        headers = ["date", "symbol", "quantity", "sell_price", "cost_basis", "proceeds", "gain", "holding_days", "bucket"]
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=headers)
            writer.writeheader()
            for row in data["rows"]:
                writer.writerow({key: row[key] for key in headers})
        return {
            "status": "success",
            "message": f"Exported {len(data['rows'])} realised trades to {target}",
            "path": str(target),
            "summary": data["summary"],
        }
