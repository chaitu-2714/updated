import logging
from datetime import datetime

from database.connection import get_db
from database.models import PortfolioItem, PriceAlert, PriceOrder, Stock
from services.notification_service import NotificationService
from services.stock_service import StockService

logger = logging.getLogger(__name__)

ORDER_TYPES = {
    "STOP_LOSS": "Sell when price falls to/below the trigger",
    "TAKE_PROFIT": "Sell when price rises to/above the trigger",
    "LIMIT_BUY": "Buy when price falls to/below the trigger",
}

ALERT_DIRECTIONS = {"ABOVE": "Notify when price goes above", "BELOW": "Notify when price falls below"}


class OrderService:
    """Stop-loss / take-profit / limit orders evaluated on every price tick."""

    @staticmethod
    def create_order(user_id: int, symbol: str, order_type: str, trigger_price: float, quantity: float) -> dict:
        symbol = (symbol or "").strip().upper()
        order_type = (order_type or "").strip().upper()

        if order_type not in ORDER_TYPES:
            return {"status": "fail", "message": f"Unknown order type '{order_type}'."}
        try:
            trigger_price = float(trigger_price)
            quantity = float(quantity)
        except (TypeError, ValueError):
            return {"status": "fail", "message": "Trigger price and quantity must be numbers."}
        if trigger_price <= 0 or quantity <= 0:
            return {"status": "fail", "message": "Trigger price and quantity must be greater than zero."}

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            if not stock:
                return {"status": "fail", "message": f"Stock '{symbol}' not found. Import it from Admin first."}

            side = "BUY" if order_type == "LIMIT_BUY" else "SELL"
            if side == "SELL":
                holding = (
                    db.query(PortfolioItem)
                    .filter_by(user_id=user_id, stock_id=stock.id)
                    .first()
                )
                owned = holding.quantity if holding else 0.0
                if owned <= 0:
                    return {"status": "fail", "message": f"You do not own any {symbol} to sell."}
                if quantity > owned:
                    return {"status": "fail", "message": f"You only own {owned:g} {symbol} shares."}

            order = PriceOrder(
                user_id=user_id,
                symbol=symbol,
                order_type=order_type,
                side=side,
                trigger_price=trigger_price,
                quantity=quantity,
                status="ACTIVE",
            )
            db.add(order)
            db.commit()
            order_id = order.id

        return {
            "status": "success",
            "message": f"{order_type.replace('_', ' ').title()} order placed for {quantity:g} {symbol} @ ${trigger_price:,.2f}.",
            "order_id": order_id,
        }

    @staticmethod
    def list_orders(user_id: int, status: str | None = None) -> list:
        with get_db() as db:
            query = db.query(PriceOrder).filter_by(user_id=user_id)
            if status:
                query = query.filter_by(status=status)
            orders = query.order_by(PriceOrder.created_at.desc()).limit(100).all()
            return [
                {
                    "id": o.id,
                    "symbol": o.symbol,
                    "order_type": o.order_type,
                    "side": o.side,
                    "trigger_price": round(o.trigger_price, 2),
                    "quantity": o.quantity,
                    "status": o.status,
                    "note": o.note or "",
                    "created_at": o.created_at.strftime("%Y-%m-%d %H:%M:%S") if o.created_at else "",
                    "triggered_at": o.triggered_at.strftime("%Y-%m-%d %H:%M:%S") if o.triggered_at else "",
                }
                for o in orders
            ]

    @staticmethod
    def cancel_order(order_id: int, user_id: int) -> dict:
        with get_db() as db:
            order = db.query(PriceOrder).filter_by(id=order_id, user_id=user_id).first()
            if not order:
                return {"status": "fail", "message": "Order not found."}
            if order.status != "ACTIVE":
                return {"status": "fail", "message": f"Order is already {order.status.lower()}."}
            order.status = "CANCELLED"
            db.commit()
        return {"status": "success", "message": "Order cancelled."}

    @staticmethod
    def evaluate_tick(symbol: str, price: float) -> list:
        """Check every ACTIVE order for this symbol and execute the triggered ones."""
        triggered = []
        with get_db() as db:
            orders = (
                db.query(PriceOrder)
                .filter_by(symbol=symbol, status="ACTIVE")
                .all()
            )
            pending = [(o.id, o.user_id, o.order_type, o.trigger_price, o.quantity) for o in orders]

        for order_id, user_id, order_type, trigger_price, quantity in pending:
            hit = False
            if order_type == "STOP_LOSS" and price <= trigger_price:
                hit = True
            elif order_type == "TAKE_PROFIT" and price >= trigger_price:
                hit = True
            elif order_type == "LIMIT_BUY" and price <= trigger_price:
                hit = True
            if not hit:
                continue

            if order_type == "LIMIT_BUY":
                result = StockService.buy_stock(user_id, symbol, quantity)
            else:
                result = StockService.sell_stock(user_id, symbol, quantity)

            ok = result.get("status") == "success"
            with get_db() as db:
                order = db.query(PriceOrder).filter_by(id=order_id).first()
                if order:
                    order.status = "TRIGGERED" if ok else "FAILED"
                    order.note = result.get("message", "")
                    order.triggered_at = datetime.utcnow()
                    db.commit()

            NotificationService.push(
                "order",
                f"{order_type.replace('_', ' ').title()} order {('triggered' if ok else 'failed')}",
                result.get("message", ""),
                user_id=user_id,
            )

            triggered.append(
                {
                    "kind": "order",
                    "order_id": order_id,
                    "symbol": symbol,
                    "order_type": order_type,
                    "price": price,
                    "status": "TRIGGERED" if ok else "FAILED",
                    "message": result.get("message", ""),
                }
            )
        return triggered


class AlertService:
    """Simple price alerts; the UI raises a desktop notification when one fires."""

    @staticmethod
    def create_alert(user_id: int, symbol: str, direction: str, target_price: float) -> dict:
        symbol = (symbol or "").strip().upper()
        direction = (direction or "").strip().upper()
        if direction not in ALERT_DIRECTIONS:
            return {"status": "fail", "message": f"Unknown direction '{direction}'."}
        try:
            target_price = float(target_price)
        except (TypeError, ValueError):
            return {"status": "fail", "message": "Target price must be a number."}
        if target_price <= 0:
            return {"status": "fail", "message": "Target price must be greater than zero."}

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            if not stock:
                return {"status": "fail", "message": f"Stock '{symbol}' not found."}
            alert = PriceAlert(
                user_id=user_id, symbol=symbol, direction=direction, target_price=target_price, status="ACTIVE"
            )
            db.add(alert)
            db.commit()
            alert_id = alert.id

        return {
            "status": "success",
            "message": f"Alert set: notify when {symbol} goes {direction.lower()} ${target_price:,.2f}.",
            "alert_id": alert_id,
        }

    @staticmethod
    def list_alerts(user_id: int, status: str | None = None) -> list:
        with get_db() as db:
            query = db.query(PriceAlert).filter_by(user_id=user_id)
            if status:
                query = query.filter_by(status=status)
            alerts = query.order_by(PriceAlert.created_at.desc()).limit(100).all()
            return [
                {
                    "id": a.id,
                    "symbol": a.symbol,
                    "direction": a.direction,
                    "target_price": round(a.target_price, 2),
                    "status": a.status,
                    "created_at": a.created_at.strftime("%Y-%m-%d %H:%M:%S") if a.created_at else "",
                    "triggered_at": a.triggered_at.strftime("%Y-%m-%d %H:%M:%S") if a.triggered_at else "",
                }
                for a in alerts
            ]

    @staticmethod
    def cancel_alert(alert_id: int, user_id: int) -> dict:
        with get_db() as db:
            alert = db.query(PriceAlert).filter_by(id=alert_id, user_id=user_id).first()
            if not alert:
                return {"status": "fail", "message": "Alert not found."}
            if alert.status != "ACTIVE":
                return {"status": "fail", "message": f"Alert is already {alert.status.lower()}."}
            alert.status = "CANCELLED"
            db.commit()
        return {"status": "success", "message": "Alert cancelled."}

    @staticmethod
    def evaluate_tick(symbol: str, price: float) -> list:
        fired = []
        with get_db() as db:
            alerts = db.query(PriceAlert).filter_by(symbol=symbol, status="ACTIVE").all()
            pending = [(a.id, a.user_id, a.direction, a.target_price) for a in alerts]

        for alert_id, user_id, direction, target in pending:
            hit = (direction == "ABOVE" and price >= target) or (direction == "BELOW" and price <= target)
            if not hit:
                continue
            with get_db() as db:
                alert = db.query(PriceAlert).filter_by(id=alert_id).first()
                if alert:
                    alert.status = "TRIGGERED"
                    alert.triggered_at = datetime.utcnow()
                    db.commit()
            NotificationService.push(
                "alert",
                f"Price alert: {symbol} {direction.lower()} ${target:,.2f}",
                f"{symbol} is now ${price:,.2f} (target ${target:,.2f}).",
                user_id=user_id,
            )

            fired.append(
                {
                    "kind": "alert",
                    "alert_id": alert_id,
                    "symbol": symbol,
                    "direction": direction,
                    "target_price": target,
                    "price": price,
                    "message": f"{symbol} went {direction.lower()} ${target:,.2f} (now ${price:,.2f})",
                }
            )
        return fired


def evaluate_tick(symbol: str, price: float) -> list:
    """Run orders and alerts for one price tick (called from the feed worker)."""
    events = []
    try:
        events.extend(OrderService.evaluate_tick(symbol, price))
    except Exception as exc:  # noqa: BLE001
        logger.error("Order evaluation failed for %s: %s", symbol, exc)
    try:
        events.extend(AlertService.evaluate_tick(symbol, price))
    except Exception as exc:  # noqa: BLE001
        logger.error("Alert evaluation failed for %s: %s", symbol, exc)
    return events
