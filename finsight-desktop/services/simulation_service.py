import logging
import math
import random
import threading
from datetime import datetime

from PySide6.QtCore import QThread, Signal

from config import LIVE_REFRESH_SECONDS, MARKET_MODE, SIMULATION_INTERVAL_MS
from database.connection import get_db
from database.models import Stock, StockHistory
from services.automation_service import evaluate_tick as evaluate_automation
from services.market_data_service import MarketDataService
from services.stock_service import market_pressure

logger = logging.getLogger(__name__)


class SimulationWorker(QThread):
    """Price feed thread.

    Mode "live":    pull real quotes (Yahoo Finance) for every symbol; when the
                    network/provider is unavailable it automatically switches to
                    the built-in simulator and keeps retrying live in the
                    background.
    Mode "simulated": pure simulator, no network calls.

    Emits {id, symbol, name, price, old_price, change_pct, volume, timestamp,
    source} for every tick.
    """

    stock_updated = Signal(dict)
    mode_changed = Signal(str)
    automation_events = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_event = threading.Event()
        self.interval_sec = SIMULATION_INTERVAL_MS / 1000.0
        self.live_interval_sec = max(LIVE_REFRESH_SECONDS, self.interval_sec)
        self.mode = "live" if MARKET_MODE == "live" else "simulated"
        self._live_failures = 0
        self._ticks_since_live_try = 0
        self._last_live_error = ""

    # ------------------------------------------------------------------ control
    def stop(self):
        """Ask the thread to finish; the wait() below returns almost instantly."""
        self._stop_event.set()

    @property
    def is_running(self) -> bool:
        return not self._stop_event.is_set()

    def run(self):
        logger.info("Price feed worker started in '%s' mode.", self.mode)
        while not self._stop_event.is_set():
            try:
                self.tick()
            except Exception as exc:  # noqa: BLE001 - one bad tick must not kill the feed
                logger.error("Error in price feed tick: %s", exc, exc_info=True)
            # interruptible sleep: stop() wakes this immediately
            wait_sec = self.live_interval_sec if self.mode == "live" else self.interval_sec
            self._stop_event.wait(wait_sec)
        logger.info("Price feed worker stopped.")

    # --------------------------------------------------------------------- tick
    def tick(self):
        if self.mode == "live":
            if self._live_tick():
                self._live_failures = 0
                return
            self._live_failures += 1
            if self._live_failures >= 5:
                self.mode = "simulated"
                self._ticks_since_live_try = 0
                logger.warning(
                    "Live market data unavailable (%s). Switched to simulated feed.",
                    self._last_live_error or "no quotes returned",
                )
                self.mode_changed.emit("simulated")
        else:
            self._ticks_since_live_try += 1
            retry_every = max(1, int(self.live_interval_sec / self.interval_sec))
            if MARKET_MODE == "live" and self._ticks_since_live_try >= retry_every:
                self._ticks_since_live_try = 0
                if self._live_tick():
                    self.mode = "live"
                    self._live_failures = 0
                    logger.info("Live market data restored.")
                    self.mode_changed.emit("live")
                    return

        self._simulate_tick()

    # --------------------------------------------------------------------- live
    def _live_tick(self) -> bool:
        try:
            with get_db() as db:
                symbols = [s.symbol for s in db.query(Stock).all()]
            if not symbols:
                return False

            quotes = MarketDataService.fetch_quotes(symbols)
            if not quotes:
                self._last_live_error = "no quotes returned (offline or provider blocked)"
                return False

            with get_db() as db:
                for symbol, quote in quotes.items():
                    stock = db.query(Stock).filter_by(symbol=symbol).first()
                    if not stock or not quote.get("price"):
                        continue
                    old_price = stock.price
                    stock.price = float(quote["price"])
                    if quote.get("volume"):
                        stock.volume = float(quote["volume"])

                    db.add(
                        StockHistory(
                            stock_id=stock.id,
                            price=stock.price,
                            volume=float(quote.get("volume") or 0.0),
                            timestamp=datetime.utcnow(),
                        )
                    )
                    self._prune_history(db, stock.id)
                    db.commit()

                    self.stock_updated.emit(
                        {
                            "id": stock.id,
                            "symbol": stock.symbol,
                            "name": stock.name,
                            "price": stock.price,
                            "old_price": old_price,
                            "change_pct": quote.get("change_pct", 0.0),
                            "volume": stock.volume,
                            "timestamp": datetime.utcnow().strftime("%H:%M:%S"),
                            "source": "live",
                        }
                    )
                    self._run_automation(stock.symbol, stock.price)
            return True
        except Exception as exc:  # noqa: BLE001
            self._last_live_error = str(exc)
            logger.debug("Live tick failed: %s", exc)
            return False

    # -------------------------------------------------------------------- sim
    def _prune_history(self, db, stock_id: int):
        """Keep at most ~500 history points per stock."""
        hist_count = db.query(StockHistory).filter_by(stock_id=stock_id).count()
        if hist_count > 550:
            oldest = (
                db.query(StockHistory.id)
                .filter_by(stock_id=stock_id)
                .order_by(StockHistory.timestamp.asc())
                .first()
            )
            if oldest:
                db.query(StockHistory).filter(
                    StockHistory.stock_id == stock_id,
                    StockHistory.id <= oldest[0],
                ).delete()

    def _run_automation(self, symbol: str, price: float):
        """Fire stop-loss / take-profit / limit orders and price alerts."""
        try:
            events = evaluate_automation(symbol, price)
        except Exception as exc:  # noqa: BLE001
            logger.error("Automation check failed for %s: %s", symbol, exc)
            return
        if events:
            self.automation_events.emit(events)

    def _simulate_tick(self):
        """Built-in price movement algorithm (used when live data is off)."""
        with get_db() as db:
            stocks = db.query(Stock).all()
            for stock in stocks:
                avg_vol = stock.avg_volume if stock.avg_volume > 0 else 1000000.0

                # 1. Trading volume & pressure calculation
                trading_volume = avg_vol * (random.random() * 0.1)
                buy_pressure = random.random()

                simulated_buy = math.floor(trading_volume * buy_pressure)
                simulated_sell = math.floor(trading_volume * (1.0 - buy_pressure))

                # Incorporate user/agent market pressure
                extra_pressure = market_pressure.pop(stock.symbol, 0.0)
                if extra_pressure > 0:
                    simulated_buy += extra_pressure
                elif extra_pressure < 0:
                    simulated_sell += abs(extra_pressure)

                total_volume = simulated_buy + simulated_sell
                net_demand_ratio = (simulated_buy - simulated_sell) / avg_vol

                # 2. Price change calculation
                scaling_factor = 5.0
                change_percent = net_demand_ratio * stock.volatility * scaling_factor

                old_price = stock.price
                new_price = old_price * (1.0 + change_percent)
                new_price = max(0.01, round(new_price, 2))

                price_change_decimal = (new_price - old_price) / old_price if old_price > 0 else 0.0
                change_pct_100 = round(price_change_decimal * 100.0, 2)

                # 3. Update stock entity
                stock.price = new_price
                stock.volume += total_volume

                # 4. Insert history point
                db.add(
                    StockHistory(
                        stock_id=stock.id,
                        price=new_price,
                        volume=total_volume,
                        timestamp=datetime.utcnow(),
                    )
                )
                self._prune_history(db, stock.id)
                db.commit()

                # 5. Emit signal to the UI
                self.stock_updated.emit(
                    {
                        "id": stock.id,
                        "symbol": stock.symbol,
                        "name": stock.name,
                        "price": new_price,
                        "old_price": old_price,
                        "change_pct": change_pct_100,
                        "volume": stock.volume,
                        "timestamp": datetime.utcnow().strftime("%H:%M:%S"),
                        "source": "simulated",
                    }
                )
                self._run_automation(stock.symbol, new_price)
