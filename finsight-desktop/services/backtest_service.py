import logging

from database.connection import get_db
from database.models import Stock, StockHistory

logger = logging.getLogger(__name__)

STRATEGIES = {
    "SMA_CROSS": "Buy when the fast moving average crosses above the slow one, sell on the reverse cross.",
    "MOMENTUM": "Buy when price is above its price N ticks ago, sell when it drops below.",
    "MEAN_REVERSION": "Buy when price is 2% below its moving average, sell when it is 2% above.",
}


class BacktestService:
    """Simple long/flat backtester over the stored price history."""

    @staticmethod
    def _history(symbol: str, limit: int = 400) -> list:
        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            if not stock:
                return []
            rows = (
                db.query(StockHistory)
                .filter_by(stock_id=stock.id)
                .order_by(StockHistory.timestamp.asc())
                .limit(limit)
                .all()
            )
            return [row.price for row in rows]

    @staticmethod
    def _sma(prices: list, window: int, index: int):
        if index + 1 < window:
            return None
        window_slice = prices[index + 1 - window : index + 1]
        return sum(window_slice) / window

    @staticmethod
    def run(symbol: str, strategy: str = "SMA_CROSS", initial_cash: float = 10000.0, fee_rate: float = 0.001) -> dict:
        symbol = (symbol or "").strip().upper()
        strategy = (strategy or "SMA_CROSS").strip().upper()
        if strategy not in STRATEGIES:
            return {"status": "fail", "message": f"Unknown strategy '{strategy}'."}

        prices = BacktestService._history(symbol)
        if len(prices) < 25:
            return {
                "status": "fail",
                "message": f"Not enough price history for {symbol} ({len(prices)} points, need 25+). "
                "Let the app run for a while or import more data.",
            }

        try:
            initial_cash = float(initial_cash)
        except (TypeError, ValueError):
            initial_cash = 10000.0
        if initial_cash <= 0:
            initial_cash = 10000.0

        cash = initial_cash
        shares = 0.0
        trades = []
        equity_curve = []
        benchmark_curve = []
        entry_price = None
        peak_equity = initial_cash
        max_drawdown = 0.0
        wins = losses = 0

        first_price = prices[0]

        for i, price in enumerate(prices):
            signal = 0  # 1 = go long, 0 = stay flat

            if strategy == "SMA_CROSS":
                fast = BacktestService._sma(prices, 5, i)
                slow = BacktestService._sma(prices, 20, i)
                if fast is not None and slow is not None:
                    signal = 1 if fast > slow else 0
            elif strategy == "MOMENTUM":
                lookback = 10
                signal = 1 if i >= lookback and price > prices[i - lookback] else 0
            elif strategy == "MEAN_REVERSION":
                sma = BacktestService._sma(prices, 20, i)
                if sma:
                    signal = 1 if price < sma * 0.98 else (0 if price > sma * 1.02 else (1 if shares else 0))

            if signal == 1 and shares == 0:
                qty = (cash * (1 - fee_rate)) / price
                if qty > 0:
                    shares = qty
                    cash = 0.0
                    entry_price = price
                    trades.append({"type": "BUY", "price": round(price, 2), "index": i})
            elif signal == 0 and shares > 0:
                cash = shares * price * (1 - fee_rate)
                if entry_price and price > entry_price:
                    wins += 1
                else:
                    losses += 1
                trades.append({"type": "SELL", "price": round(price, 2), "index": i})
                shares = 0.0
                entry_price = None

            equity = cash + shares * price
            equity_curve.append(round(equity, 2))
            benchmark_curve.append(round(initial_cash * price / first_price, 2))

            peak_equity = max(peak_equity, equity)
            if peak_equity > 0:
                drawdown = (peak_equity - equity) / peak_equity * 100.0
                max_drawdown = max(max_drawdown, drawdown)

        final_equity = equity_curve[-1] if equity_curve else initial_cash
        total_return = (final_equity - initial_cash) / initial_cash * 100.0
        benchmark_return = (benchmark_curve[-1] - initial_cash) / initial_cash * 100.0
        round_trips = wins + losses
        win_rate = (wins / round_trips * 100.0) if round_trips else 0.0

        return {
            "status": "success",
            "symbol": symbol,
            "strategy": strategy,
            "strategy_label": STRATEGIES[strategy],
            "points": len(prices),
            "initial_cash": round(initial_cash, 2),
            "final_equity": round(final_equity, 2),
            "total_return": round(total_return, 2),
            "benchmark_return": round(benchmark_return, 2),
            "alpha": round(total_return - benchmark_return, 2),
            "trades": len(trades),
            "round_trips": round_trips,
            "win_rate": round(win_rate, 1),
            "max_drawdown": round(max_drawdown, 2),
            "equity_curve": equity_curve,
            "benchmark_curve": benchmark_curve,
            "message": (
                f"{strategy} on {symbol}: {total_return:+.2f}% vs buy & hold {benchmark_return:+.2f}% "
                f"over {len(prices)} ticks ({len(trades)} trades)."
            ),
        }
