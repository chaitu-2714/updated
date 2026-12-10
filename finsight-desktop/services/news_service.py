import html
import logging
import re
import urllib.parse
import xml.etree.ElementTree as ET

import httpx

from database.connection import get_db
from database.models import NewsEvent, Stock
from services.llm_service import LLMService
from services.market_data_service import MarketDataService

logger = logging.getLogger(__name__)


class NewsService:
    """Stock & market news via Yahoo Finance, internet RSS search, and online LLM web search."""

    @staticmethod
    def _strip_html(raw: str) -> str:
        text = html.unescape(raw or "")
        text = re.sub(r"<[^>]+>", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def search_internet_rss(query: str, limit: int = 6) -> list:
        """Fetch live news headlines from Google News RSS (no API key required)."""
        clean_query = (query or "").strip()
        if not clean_query:
            return []

        encoded = urllib.parse.quote_plus(clean_query)
        url = f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                resp = client.get(url, headers={"User-Agent": "FinSightDesktop/2.1"})
                resp.raise_for_status()
            root = ET.fromstring(resp.text)
        except Exception as exc:  # noqa: BLE001 - network errors must degrade quietly
            logger.debug("Internet RSS search failed for '%s': %s", clean_query, exc)
            return []

        items = []
        for item in root.findall("./channel/item")[:limit]:
            title = (item.findtext("title") or "").strip()
            if not title:
                continue
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            src_el = item.find("source")
            publisher = (src_el.text or "").strip() if src_el is not None and src_el.text else "Google News"
            desc = NewsService._strip_html(item.findtext("description") or "")
            items.append(
                {
                    "title": title,
                    "publisher": publisher,
                    "link": link,
                    "summary": desc[:300] if desc and desc != title else "",
                    "published": pub_date,
                    "source": "live",
                }
            )
        return items

    @staticmethod
    def _db_news(symbol: str, limit: int) -> list:
        """Fallback: news events already stored in the local database."""
        symbol = (symbol or "").strip().upper()
        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            company = (stock.name if stock else "").strip()

            query = db.query(NewsEvent).order_by(NewsEvent.created_at.desc())
            rows = query.limit(200).all()

            matched = []
            for row in rows:
                haystack = f"{row.headline} {row.content}".upper()
                if symbol and symbol in haystack:
                    matched.append(row)
                elif company and company.upper() in haystack:
                    matched.append(row)
                if len(matched) >= limit:
                    break

            if not matched:  # nothing symbol specific - show the latest events
                matched = rows[:limit]

            return [
                {
                    "title": row.headline,
                    "publisher": "FinSight (local event)",
                    "link": "",
                    "summary": row.content,
                    "published": row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "",
                    "source": "database",
                }
                for row in matched
            ]

    @staticmethod
    def get_stock_news(symbol: str, limit: int = 6) -> dict:
        """Live Yahoo Finance + Google News RSS internet search first, local DB as fallback."""
        raw_query = (symbol or "").strip()
        upper_sym = raw_query.upper()
        items = []

        # Ticker lookup on Yahoo Finance when query looks like a stock symbol
        if raw_query and " " not in raw_query:
            items = MarketDataService.fetch_news(upper_sym, limit)

        # Fallback / supplement via live Google News RSS internet search
        if not items and raw_query:
            rss_query = raw_query if " " in raw_query else f"{upper_sym} stock market news"
            items = NewsService.search_internet_rss(rss_query, limit)

        source = "live"
        if not items:
            items = NewsService._db_news(upper_sym, limit)
            source = "database"
        return {"symbol": upper_sym, "source": source, "items": items}

    @staticmethod
    def explain(items: list, symbol: str | None = None, use_search: bool = True) -> dict:
        """Ask the online LLM (with Gemini Google Search) to explain the news."""
        if not items and not symbol:
            return {
                "summary": "No news found right now.",
                "sentiment": "Neutral",
                "impact": "Low",
                "key_points": [],
                "provider": "none",
                "model": "none",
                "sources": [],
            }

        headline = items[0].get("title", "") if items else f"Latest market news for {symbol}"
        body_lines = []
        for item in items[:6]:
            line = f"- {item.get('title', '')}"
            if item.get("publisher"):
                line += f" ({item['publisher']})"
            if item.get("summary"):
                line += f": {item['summary'][:280]}"
            body_lines.append(line)
        content = "\n".join(body_lines) or f"Search the web for the latest news and catalysts for {symbol}."

        return LLMService.explain_news(headline, content, symbol, use_search=use_search)

    @staticmethod
    def fetch_and_explain(symbol: str, limit: int = 6) -> dict:
        news = NewsService.get_stock_news(symbol, limit)
        news["explanation"] = NewsService.explain(news["items"], symbol, use_search=True)
        return news

    @staticmethod
    def fetch_live_market_brief(symbols: list[str] | None = None, query: str = "", limit: int = 6) -> dict:
        """Search internet news + use Gemini Google Search for a live market brief."""
        clean_query = (query or "").strip()
        if not clean_query:
            sym_hint = ", ".join((symbols or [])[:8])
            clean_query = (
                f"Indian NSE BSE and US stock market breaking news today ({sym_hint})"
                if sym_hint
                else "Indian NSE BSE and US stock market breaking news today"
            )

        rss_query = (query or "").strip() or "stock market news today India NSE US equities"
        headlines = NewsService.search_internet_rss(rss_query, limit=limit)
        if not headlines and symbols:
            for sym in symbols[:3]:
                headlines.extend(MarketDataService.fetch_news(sym, limit=2))

        context_lines = []
        for item in headlines[:limit]:
            line = f"- {item.get('title', '')}"
            if item.get("publisher"):
                line += f" ({item['publisher']})"
            context_lines.append(line)
        headlines_context = "\n".join(context_lines)

        brief = LLMService.search_market_news(clean_query, headlines_context=headlines_context)
        brief["headlines"] = headlines
        brief["query"] = clean_query
        return brief

    @staticmethod
    def format_brief(brief: dict) -> str:
        """Render a live market brief dictionary into readable plain text."""
        lines = [
            f"HEADLINE: {brief.get('headline', 'Live Market Brief')}",
            f"Provider: {brief.get('provider', 'n/a')} ({brief.get('model', 'n/a')})   "
            f"Sentiment: {brief.get('sentiment', 'n/a')}   Impact: {brief.get('impact', 'n/a')}",
            "",
            brief.get("summary", ""),
        ]
        points = brief.get("key_points") or []
        if points:
            lines.append("")
            lines.append("Key points:")
            for p in points:
                lines.append(f"• {p}")

        headlines = brief.get("headlines") or []
        if headlines:
            lines.append("")
            lines.append("Live internet headlines:")
            for h in headlines[:5]:
                pub = f" ({h['publisher']})" if h.get("publisher") else ""
                lines.append(f"- {h.get('title', '')}{pub}")

        sources = brief.get("sources") or []
        if sources:
            lines.append("")
            lines.append("Web sources (Gemini Google Search):")
            for s in sources[:6]:
                lines.append(f"• {s.get('title', s.get('url', ''))}: {s.get('url', '')}")

        return "\n".join(lines)
