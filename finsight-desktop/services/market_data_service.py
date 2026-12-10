import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from config import LIVE_CACHE_TTL_SECONDS, LIVE_SYMBOL_LIMIT, USD_INR_RATE

logger = logging.getLogger(__name__)

try:  # optional dependency - the app must still run without it
    import yfinance as yf
except Exception as exc:  # noqa: BLE001
    yf = None
    logger.warning("yfinance not available, live market data disabled: %s", exc)

INDIAN_SUFFIXES = (".NS", ".BO")


class MarketDataService:
    """Real time quote + news fetcher backed by Yahoo Finance.

    Every method degrades quietly (returns None / empty list) when the network,
    the library or the upstream provider is unavailable, so the simulator can
    take over without the UI breaking.
    """

    _cache: dict = {}

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def is_available() -> bool:
        return yf is not None

    @staticmethod
    def to_yahoo_symbol(symbol: str) -> str:
        s = (symbol or "").strip().upper()
        if s.startswith("NSE:"):
            return s[4:] + ".NS"
        if s.startswith("BSE:"):
            return s[4:] + ".BO"
        return s

    @staticmethod
    def is_indian(symbol: str) -> bool:
        return (symbol or "").strip().upper().endswith(INDIAN_SUFFIXES)

    @staticmethod
    def to_usd(value, symbol: str):
        """Convert INR quotes to USD so one cash balance stays consistent."""
        if value is None:
            return None
        try:
            if MarketDataService.is_indian(symbol) and USD_INR_RATE > 0:
                return round(float(value) / USD_INR_RATE, 4)
        except (TypeError, ValueError):
            return None
        return value

    @staticmethod
    def status() -> dict:
        return {
            "library": "yfinance" if yf is not None else "missing",
            "available": yf is not None,
            "usd_inr_rate": USD_INR_RATE,
        }

    # ------------------------------------------------------------------ quotes
    @staticmethod
    def fetch_quote(symbol: str, use_cache: bool = True) -> dict | None:
        """Return one live quote or None when unavailable."""
        ysym = MarketDataService.to_yahoo_symbol(symbol)
        now = time.time()
        cached = MarketDataService._cache.get(ysym)
        if use_cache and cached and (now - cached["ts"]) < LIVE_CACHE_TTL_SECONDS:
            return cached["data"]

        if yf is None:
            return None

        try:
            ticker = yf.Ticker(ysym)
            fast = ticker.fast_info
            price = fast["last_price"]
            prev_close = fast["previous_close"]
            volume = 0.0
            try:
                volume = float(fast["last_volume"] or 0.0)
            except Exception:
                volume = 0.0

            if not price or float(price) <= 0:
                return None

            raw_price = float(price)
            change_pct = 0.0
            if prev_close:
                try:
                    change_pct = (raw_price - float(prev_close)) / float(prev_close) * 100.0
                except ZeroDivisionError:
                    change_pct = 0.0

            data = {
                "symbol": symbol,
                "yahoo_symbol": ysym,
                "raw_price": round(raw_price, 4),
                "price": MarketDataService.to_usd(round(raw_price, 4), symbol),
                "change_pct": round(change_pct, 2),
                "volume": volume,
                "source": "live",
                "timestamp": datetime.now().strftime("%H:%M:%S"),
            }
            MarketDataService._cache[ysym] = {"ts": now, "data": data}
            return data
        except Exception as exc:  # noqa: BLE001
            logger.debug("Live quote failed for %s: %s", ysym, exc)
            return None

    @staticmethod
    def fetch_quotes(symbols: list) -> dict:
        """Fetch quotes for many symbols in parallel; returns {symbol: quote} for successes."""
        target_symbols = list(symbols)[:LIVE_SYMBOL_LIMIT]
        if not target_symbols or yf is None:
            return {}

        quotes = {}
        workers = min(8, len(target_symbols))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_map = {
                pool.submit(MarketDataService.fetch_quote, sym): sym for sym in target_symbols
            }
            for fut in as_completed(future_map):
                sym = future_map[fut]
                try:
                    quote = fut.result()
                    if quote and quote.get("price"):
                        quotes[sym] = quote
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Parallel quote failed for %s: %s", sym, exc)
        return quotes

    @staticmethod
    def fetch_history(symbol: str, period: str = "1mo", interval: str = "1d") -> list:
        """Fetch real historical OHLC close points from Yahoo Finance."""
        if yf is None:
            return []
        ysym = MarketDataService.to_yahoo_symbol(symbol)
        try:
            df = yf.Ticker(ysym).history(period=period, interval=interval)
            if df is None or df.empty:
                return []
            points = []
            for idx, row in df.iterrows():
                close_val = row.get("Close")
                if close_val is None or float(close_val) <= 0:
                    continue
                price_usd = MarketDataService.to_usd(round(float(close_val), 4), ysym)
                vol = float(row.get("Volume") or 0.0)
                ts = idx.to_pydatetime().replace(tzinfo=None) if hasattr(idx, "to_pydatetime") else datetime.utcnow()
                points.append({"price": price_usd, "volume": vol, "timestamp": ts})
            return points
        except Exception as exc:  # noqa: BLE001
            logger.debug("History fetch failed for %s: %s", ysym, exc)
            return []

    @staticmethod
    def resolve_symbol(query: str) -> str | None:
        """Resolve a ticker or company name (e.g. 'Reliance', 'Wipro', 'NVIDIA') to a Yahoo symbol."""
        raw = (query or "").strip()
        if not raw:
            return None
        ysym = MarketDataService.to_yahoo_symbol(raw)
        if MarketDataService.fetch_quote(ysym, use_cache=False):
            return ysym
        if yf is None:
            return None
        # Try Indian NSE suffix first if single word without suffix
        if " " not in ysym and "." not in ysym:
            ns_sym = f"{ysym}.NS"
            if MarketDataService.fetch_quote(ns_sym, use_cache=False):
                return ns_sym
        try:
            search = yf.Search(raw, max_results=5)
            quotes = getattr(search, "quotes", None) or []
            for item in quotes:
                sym = (item.get("symbol") or "").strip().upper()
                if sym and item.get("quoteType", "EQUITY") in ("EQUITY", "ETF", "CRYPTOCURRENCY", "INDEX"):
                    return sym
            if quotes and quotes[0].get("symbol"):
                return str(quotes[0]["symbol"]).strip().upper()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Symbol search failed for '%s': %s", raw, exc)
        return None

    @staticmethod
    def fetch_stock_details(symbol: str) -> dict | None:
        """Fetch live quote, company fundamentals, and recent history for a symbol."""
        ysym = MarketDataService.to_yahoo_symbol(symbol)
        quote = MarketDataService.fetch_quote(ysym, use_cache=False)
        if not quote or not quote.get("price"):
            resolved = MarketDataService.resolve_symbol(symbol)
            if resolved and resolved != ysym:
                ysym = resolved
                quote = MarketDataService.fetch_quote(ysym, use_cache=False)
        if not quote or not quote.get("price"):
            return None

        info = {}
        if yf is not None:
            try:
                info = yf.Ticker(ysym).info or {}
            except Exception as exc:  # noqa: BLE001
                logger.debug("Info fetch failed for %s: %s", ysym, exc)
                info = {}

        mcap_raw = info.get("marketCap")
        mcap_b = None
        if mcap_raw:
            try:
                mcap_b = MarketDataService.to_usd(round(float(mcap_raw) / 1e9, 2), ysym)
            except (TypeError, ValueError):
                mcap_b = None

        pe = info.get("trailingPE") or info.get("forwardPE")
        try:
            pe = round(float(pe), 2) if pe is not None else None
        except (TypeError, ValueError):
            pe = None

        div_yield = info.get("dividendYield")
        try:
            div_yield = round(float(div_yield), 2) if div_yield is not None else 0.0
        except (TypeError, ValueError):
            div_yield = 0.0

        avg_vol = info.get("averageVolume") or quote.get("volume") or 1000000.0
        try:
            avg_vol = float(avg_vol)
        except (TypeError, ValueError):
            avg_vol = 1000000.0

        history = MarketDataService.fetch_history(ysym, period="1mo", interval="1d")
        return {
            "symbol": ysym,
            "name": str(info.get("shortName") or info.get("longName") or ysym).strip(),
            "sector": str(info.get("sector") or "Equities").strip(),
            "description": str(info.get("longBusinessSummary") or f"Live market listing for {ysym}.").strip(),
            "price": quote["price"],
            "raw_price": quote.get("raw_price"),
            "change_pct": quote.get("change_pct", 0.0),
            "volume": quote.get("volume", 0.0),
            "avg_volume": avg_vol,
            "market_cap": mcap_b,
            "pe_ratio": pe,
            "dividend_yield": div_yield,
            "history": history,
            "quote": quote,
        }

    # -------------------------------------------------------------------- news
    @staticmethod
    def fetch_news(symbol: str, limit: int = 6) -> list:
        """Latest headlines for a ticker (Yahoo Finance news feed)."""
        if yf is None:
            return []
        ysym = MarketDataService.to_yahoo_symbol(symbol)
        try:
            raw_items = yf.Ticker(ysym).news or []
        except Exception as exc:  # noqa: BLE001
            logger.debug("News fetch failed for %s: %s", ysym, exc)
            return []

        items = []
        for raw in raw_items[:limit]:
            content = raw.get("content") if isinstance(raw.get("content"), dict) else raw
            title = content.get("title") or raw.get("title")
            if not title:
                continue

            provider = content.get("provider")
            if isinstance(provider, dict):
                publisher = provider.get("displayName", "")
            else:
                publisher = content.get("publisher") or raw.get("publisher") or ""

            url = ""
            canonical = content.get("canonicalUrl")
            if isinstance(canonical, dict):
                url = canonical.get("url", "")
            url = url or content.get("link") or raw.get("link") or ""

            published = content.get("pubDate") or ""
            if not published and raw.get("providerPublishTime"):
                try:
                    published = datetime.fromtimestamp(
                        int(raw["providerPublishTime"])
                    ).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    published = ""

            items.append(
                {
                    "title": str(title).strip(),
                    "publisher": str(publisher).strip(),
                    "link": url,
                    "summary": str(content.get("summary") or content.get("description") or "").strip(),
                    "published": published,
                    "source": "live",
                }
            )
        return items
