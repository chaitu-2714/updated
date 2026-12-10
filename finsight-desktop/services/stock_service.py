import logging
from datetime import datetime
from database.connection import get_db
from database.models import Stock, StockHistory, User, PortfolioItem, Transaction

logger = logging.getLogger(__name__)

# Global market pressure dictionary tracking net buy/sell volumes per stock symbol
market_pressure = {}

class StockService:
    @staticmethod
    def get_all_stocks() -> list:
        """Fetch all stocks with their current price and details."""
        with get_db() as db:
            stocks = db.query(Stock).all()
            return [
                {
                    "id": s.id,
                    "symbol": s.symbol,
                    "name": s.name,
                    "sector": s.sector,
                    "description": s.description,
                    "logo_url": s.logo_url,
                    "price": s.price,
                    "market_cap": s.market_cap,
                    "pe_ratio": s.pe_ratio,
                    "dividend_yield": s.dividend_yield,
                    "volatility": s.volatility,
                    "volume": s.volume,
                    "avg_volume": s.avg_volume
                }
                for s in stocks
            ]

    @staticmethod
    def get_stock_by_symbol(symbol: str) -> dict | None:
        """Fetch single stock detail with recent price history (last 500 points)."""
        symbol = symbol.strip().upper()
        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            if not stock:
                return None

            history = (
                db.query(StockHistory)
                .filter_by(stock_id=stock.id)
                .order_by(StockHistory.timestamp.asc())
                .limit(500)
                .all()
            )

            return {
                "id": stock.id,
                "symbol": stock.symbol,
                "name": stock.name,
                "sector": stock.sector,
                "description": stock.description,
                "logo_url": stock.logo_url,
                "price": stock.price,
                "market_cap": stock.market_cap,
                "pe_ratio": stock.pe_ratio,
                "dividend_yield": stock.dividend_yield,
                "volatility": stock.volatility,
                "volume": stock.volume,
                "avg_volume": stock.avg_volume,
                "history": [
                    {
                        "price": h.price,
                        "volume": h.volume,
                        "timestamp": h.timestamp.isoformat() if h.timestamp else ""
                    }
                    for h in history
                ]
            }

    @staticmethod
    def buy_stock(user_id: int, symbol: str, quantity: float) -> dict:
        """
        User buys shares of a stock.
        Formula: es.averageBuyPrice = ((old_avg * old_qty) + cost) / total_qty
        """
        symbol = symbol.strip().upper()
        if quantity <= 0:
            return {"status": "fail", "message": "Quantity must be positive."}

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            user = db.query(User).filter_by(id=user_id).first()

            if not stock:
                return {"status": "fail", "message": "Stock not found."}
            if not user:
                return {"status": "fail", "message": "User not found."}

            cost = stock.price * quantity
            if user.balance < cost:
                return {"status": "fail", "message": "Insufficient funds to execute buy order."}

            portfolio_item = (
                db.query(PortfolioItem)
                .filter_by(user_id=user.id, stock_id=stock.id)
                .first()
            )

            if portfolio_item:
                total_qty = portfolio_item.quantity + quantity
                portfolio_item.average_buy_price = (
                    (portfolio_item.average_buy_price * portfolio_item.quantity) + cost
                ) / total_qty
                portfolio_item.quantity = total_qty
            else:
                portfolio_item = PortfolioItem(
                    user_id=user.id,
                    stock_id=stock.id,
                    quantity=quantity,
                    average_buy_price=stock.price
                )
                db.add(portfolio_item)

            user.balance -= cost

            # Record transaction
            txn = Transaction(
                user_id=user.id,
                agent_id=None,
                stock_id=stock.id,
                type="buy",
                quantity=quantity,
                price=stock.price,
                timestamp=datetime.utcnow()
            )
            db.add(txn)
            db.commit()

            # Record market pressure
            market_pressure[symbol] = market_pressure.get(symbol, 0.0) + float(quantity)

            return {
                "status": "success",
                "message": f"Successfully bought {quantity} shares of {symbol} @ ${stock.price:.2f}",
                "balance": user.balance
            }

    @staticmethod
    def sell_stock(user_id: int, symbol: str, quantity: float) -> dict:
        """
        User sells shares of a stock.
        Reduces quantity, removes item if 0, adds revenue to user balance.
        """
        symbol = symbol.strip().upper()
        if quantity <= 0:
            return {"status": "fail", "message": "Quantity must be positive."}

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            user = db.query(User).filter_by(id=user_id).first()

            if not stock:
                return {"status": "fail", "message": "Stock not found."}
            if not user:
                return {"status": "fail", "message": "User not found."}

            portfolio_item = (
                db.query(PortfolioItem)
                .filter_by(user_id=user.id, stock_id=stock.id)
                .first()
            )

            if not portfolio_item or portfolio_item.quantity < quantity:
                return {"status": "fail", "message": "You do not own enough shares to sell."}

            revenue = stock.price * quantity
            portfolio_item.quantity -= quantity

            if portfolio_item.quantity <= 0:
                db.delete(portfolio_item)

            user.balance += revenue

            # Record transaction
            txn = Transaction(
                user_id=user.id,
                agent_id=None,
                stock_id=stock.id,
                type="sell",
                quantity=quantity,
                price=stock.price,
                timestamp=datetime.utcnow()
            )
            db.add(txn)
            db.commit()

            # Record market pressure
            market_pressure[symbol] = market_pressure.get(symbol, 0.0) - float(quantity)

            return {
                "status": "success",
                "message": f"Successfully sold {quantity} shares of {symbol} @ ${stock.price:.2f}",
                "balance": user.balance
            }

    @staticmethod
    def get_user_transactions(user_id: int, symbol: str | None = None) -> list:
        """Get recent transaction history for a user."""
        with get_db() as db:
            query = db.query(Transaction).filter_by(user_id=user_id)
            if symbol:
                stock = db.query(Stock).filter_by(symbol=symbol.strip().upper()).first()
                if stock:
                    query = query.filter_by(stock_id=stock.id)

            txns = query.order_by(Transaction.timestamp.desc()).limit(50).all()
            return [
                {
                    "id": t.id,
                    "symbol": t.stock.symbol if t.stock else "",
                    "type": t.type,
                    "quantity": t.quantity,
                    "price": t.price,
                    "total": t.quantity * t.price,
                    "timestamp": t.timestamp.strftime("%Y-%m-%d %H:%M:%S") if t.timestamp else ""
                }
                for t in txns
            ]

    # ------------------------------------------------------------- CSV import
    CSV_REQUIRED_COLUMNS = ("symbol", "name", "sector", "price")
    CSV_OPTIONAL_COLUMNS = (
        "volatility", "volume", "avg_volume", "market_cap", "pe_ratio",
        "dividend_yield", "description", "logo_url", "currency",
    )

    @staticmethod
    def _to_float(value, default=None):
        if value is None or str(value).strip() == "":
            return default
        try:
            return float(str(value).strip().replace(",", ""))
        except ValueError:
            return default

    @staticmethod
    def import_stocks_from_csv(path) -> dict:
        """Import / update stocks from a CSV file.

        Required columns: symbol, name, sector, price.
        Optional: volatility, volume, avg_volume, market_cap, pe_ratio,
        dividend_yield, description, logo_url, currency (USD or INR - INR rows
        are converted with USD_INR_RATE so portfolio maths stays in one currency).
        Existing symbols are updated, new symbols are created.
        """
        import csv
        from pathlib import Path
        from config import USD_INR_RATE

        file_path = Path(path)
        if not file_path.exists() or not file_path.is_file():
            return {"status": "fail", "message": f"File not found: {file_path}", "created": 0, "updated": 0, "errors": []}

        created = updated = 0
        errors = []
        rows = []

        try:
            with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames:
                    return {"status": "fail", "message": "CSV is empty (no header row).", "created": 0, "updated": 0, "errors": []}

                headers = [h.strip().lower() for h in reader.fieldnames]
                missing = [c for c in StockService.CSV_REQUIRED_COLUMNS if c not in headers]
                if missing:
                    return {
                        "status": "fail",
                        "message": "Missing required column(s): " + ", ".join(missing),
                        "created": 0,
                        "updated": 0,
                        "errors": [],
                    }

                for line_no, raw in enumerate(reader, start=2):
                    row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
                    if not any(row.values()):
                        continue  # blank line

                    symbol = row.get("symbol", "").upper()
                    name = row.get("name", "")
                    sector = row.get("sector", "") or "General"
                    price = StockService._to_float(row.get("price"))

                    if not symbol or not name:
                        errors.append(f"Row {line_no}: symbol and name are required")
                        continue
                    if price is None or price <= 0:
                        errors.append(f"Row {line_no} ({symbol}): invalid price '{row.get('price')}'")
                        continue

                    currency = (row.get("currency") or "USD").upper()
                    if currency == "INR" and USD_INR_RATE > 0:
                        price = round(price / USD_INR_RATE, 4)

                    market_cap = StockService._to_float(row.get("market_cap"))
                    if market_cap is not None and currency == "INR" and USD_INR_RATE > 0:
                        market_cap = round(market_cap / USD_INR_RATE, 4)

                    rows.append(
                        {
                            "symbol": symbol,
                            "name": name,
                            "sector": sector,
                            "price": price,
                            "volatility": StockService._to_float(row.get("volatility"), 0.02),
                            "volume": StockService._to_float(row.get("volume"), 0.0),
                            "avg_volume": StockService._to_float(row.get("avg_volume"), 0.0),
                            "market_cap": market_cap,
                            "pe_ratio": StockService._to_float(row.get("pe_ratio")),
                            "dividend_yield": StockService._to_float(row.get("dividend_yield")),
                            "description": row.get("description") or None,
                            "logo_url": row.get("logo_url") or None,
                        }
                    )
        except Exception as exc:  # noqa: BLE001
            return {"status": "fail", "message": f"Could not read CSV: {exc}", "created": 0, "updated": 0, "errors": errors}

        if not rows:
            return {
                "status": "fail",
                "message": "No valid rows found in the CSV.",
                "created": 0,
                "updated": 0,
                "errors": errors[:20],
            }

        with get_db() as db:
            for data in rows:
                stock = db.query(Stock).filter_by(symbol=data["symbol"]).first()
                if stock:
                    stock.name = data["name"]
                    stock.sector = data["sector"]
                    stock.price = data["price"]
                    if data["volatility"] is not None:
                        stock.volatility = data["volatility"]
                    if data["avg_volume"] is not None:
                        stock.avg_volume = data["avg_volume"]
                    if data["market_cap"] is not None:
                        stock.market_cap = data["market_cap"]
                    if data["pe_ratio"] is not None:
                        stock.pe_ratio = data["pe_ratio"]
                    if data["dividend_yield"] is not None:
                        stock.dividend_yield = data["dividend_yield"]
                    if data["description"]:
                        stock.description = data["description"]
                    if data["logo_url"]:
                        stock.logo_url = data["logo_url"]
                    updated += 1
                else:
                    stock = Stock(**data)
                    db.add(stock)
                    db.flush()
                    db.add(StockHistory(stock_id=stock.id, price=stock.price, volume=0.0))
                    created += 1
            db.commit()

        message = f"Imported {created} new stock(s), updated {updated} existing stock(s)."
        if errors:
            message += f" {len(errors)} row(s) skipped."

        return {
            "status": "success",
            "message": message,
            "created": created,
            "updated": updated,
            "errors": errors[:20],
        }

    @staticmethod
    def write_stocks_template_csv(path) -> dict:
        """Write a ready to fill CSV template for stock import."""
        import csv
        from pathlib import Path

        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "symbol", "name", "sector", "price", "currency",
            "volatility", "avg_volume", "market_cap", "pe_ratio",
            "dividend_yield", "description", "logo_url",
        ]
        # market_cap is in BILLIONS of the row currency (same unit the app displays)
        sample_rows = [
            ["RELIANCE.NS", "Reliance Industries", "Energy", "1450.00", "INR", "0.015", "8000000", "19000", "26.5", "0.35", "Oil to telecom conglomerate", "https://logo.clearbit.com/ril.com"],
            ["INFY.NS", "Infosys Ltd", "Technology", "1550.00", "INR", "0.018", "6000000", "6400", "24.0", "2.40", "IT services exporter", "https://logo.clearbit.com/infosys.com"],
            ["NVDA", "NVIDIA Corporation", "Technology", "180.00", "USD", "0.03", "250000000", "4400", "48.0", "0.03", "AI and GPU chip designer", "https://logo.clearbit.com/nvidia.com"],
        ]
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(sample_rows)
        return {"status": "success", "message": f"Template written to {target}", "path": str(target)}

    @staticmethod
    def add_or_sync_live_stock(symbol: str) -> dict:
        """Fetch a real stock from Yahoo Finance and insert or update it in the DB."""
        from services.market_data_service import MarketDataService

        clean = (symbol or "").strip().upper()
        if not clean:
            return {"status": "fail", "message": "Enter a stock symbol (e.g. NVDA, RELIANCE.NS, TCS.NS)."}

        details = MarketDataService.fetch_stock_details(clean)
        if not details:
            return {
                "status": "fail",
                "message": f"Could not fetch live stock '{clean}'. Check the ticker (use .NS for NSE, .BO for BSE) or internet connection.",
            }

        ysym = details["symbol"]
        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=ysym).first()
            is_new = stock is None
            if is_new:
                stock = Stock(
                    symbol=ysym,
                    name=details["name"],
                    sector=details["sector"],
                    description=details["description"],
                    price=details["price"],
                    market_cap=details["market_cap"],
                    pe_ratio=details["pe_ratio"],
                    dividend_yield=details["dividend_yield"],
                    avg_volume=details["avg_volume"],
                    volume=details["volume"],
                    volatility=0.02,
                )
                db.add(stock)
                db.flush()
            else:
                stock.name = details["name"]
                stock.sector = details["sector"]
                if details["description"]:
                    stock.description = details["description"]
                stock.price = details["price"]
                if details["market_cap"] is not None:
                    stock.market_cap = details["market_cap"]
                if details["pe_ratio"] is not None:
                    stock.pe_ratio = details["pe_ratio"]
                if details["dividend_yield"] is not None:
                    stock.dividend_yield = details["dividend_yield"]
                if details["avg_volume"]:
                    stock.avg_volume = details["avg_volume"]
                if details["volume"]:
                    stock.volume = details["volume"]

            history = details.get("history") or []
            if history:
                db.query(StockHistory).filter_by(stock_id=stock.id).delete()
                for pt in history:
                    db.add(
                        StockHistory(
                            stock_id=stock.id,
                            price=pt["price"],
                            volume=pt["volume"],
                            timestamp=pt["timestamp"],
                        )
                    )
            elif is_new:
                db.add(StockHistory(stock_id=stock.id, price=stock.price, volume=stock.volume))

            db.commit()

        stock_dict = StockService.get_stock_by_symbol(ysym)
        return {
            "status": "success",
            "message": f"{'Added' if is_new else 'Synced'} live stock {ysym} ({details['name']}).",
            "symbol": ysym,
            "is_new": is_new,
            "change_pct": details.get("change_pct", 0.0),
            "stock": stock_dict,
        }

    @staticmethod
    def sync_all_live_stocks() -> dict:
        """Batch-fetch live quotes for all DB stocks and persist their latest prices."""
        from services.market_data_service import MarketDataService

        with get_db() as db:
            symbols = [s.symbol for s in db.query(Stock).all()]
        if not symbols:
            return {"status": "fail", "updated": 0, "quotes": {}, "message": "No stocks in database."}

        quotes = MarketDataService.fetch_quotes(symbols)
        if not quotes:
            return {"status": "fail", "updated": 0, "quotes": {}, "message": "Live market quotes unavailable."}

        updated = 0
        with get_db() as db:
            for symbol, quote in quotes.items():
                stock = db.query(Stock).filter_by(symbol=symbol).first()
                if not stock or not quote.get("price"):
                    continue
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
                updated += 1
            db.commit()

        return {
            "status": "success",
            "updated": updated,
            "quotes": quotes,
            "message": f"Synced live prices for {updated} stock(s).",
        }

    @staticmethod
    def refresh_stock_history_and_quote(symbol: str) -> dict | None:
        """Refresh a single stock's live quote and real 1-month Yahoo Finance chart history."""
        from services.market_data_service import MarketDataService

        ysym = MarketDataService.to_yahoo_symbol(symbol)
        quote = MarketDataService.fetch_quote(ysym, use_cache=False)
        history = MarketDataService.fetch_history(ysym, period="1mo", interval="1d")
        if not quote and not history:
            return None

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol.strip().upper()).first()
            if not stock:
                return None
            if quote and quote.get("price"):
                stock.price = float(quote["price"])
                if quote.get("volume"):
                    stock.volume = float(quote["volume"])
            if history:
                db.query(StockHistory).filter_by(stock_id=stock.id).delete()
                for pt in history:
                    db.add(
                        StockHistory(
                            stock_id=stock.id,
                            price=pt["price"],
                            volume=pt["volume"],
                            timestamp=pt["timestamp"],
                        )
                    )
                if quote and quote.get("price"):
                    db.add(
                        StockHistory(
                            stock_id=stock.id,
                            price=float(quote["price"]),
                            volume=float(quote.get("volume") or 0.0),
                            timestamp=datetime.utcnow(),
                        )
                    )
            db.commit()

        data = StockService.get_stock_by_symbol(symbol.strip().upper())
        if data and quote:
            data["change_pct"] = quote.get("change_pct", 0.0)
        return data
