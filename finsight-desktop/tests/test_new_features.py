import sys
import time
import csv
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import USD_INR_RATE
from database.seed import seed_database
from services.agent_service import AgentService
from services.auth_service import AuthService
from services.llm_service import LLMService
from services.market_data_service import MarketDataService
from services.news_service import NewsService
from services.stock_service import StockService


def test_csv_import_creates_and_updates(tmp_path):
    """CSV import adds new symbols, updates existing ones and reports bad rows."""
    seed_database()
    suffix = int(time.time())

    good_symbol = f"CSVT{suffix}"
    inr_symbol = f"CSVI{suffix}"
    update_symbol = "AAPL"

    csv_path = tmp_path / "stocks.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "name", "sector", "price", "currency", "volatility"])
        writer.writerow([good_symbol, "CSV Test Corp", "Technology", "123.45", "USD", "0.02"])
        writer.writerow([inr_symbol, "CSV India Corp", "Energy", f"{USD_INR_RATE * 100:.2f}", "INR", "0.01"])
        writer.writerow([update_symbol, "Apple Inc.", "Technology", "111.11", "USD", "0.02"])
        writer.writerow(["", "Missing Symbol Row", "Technology", "10.00", "USD", "0.02"])
        writer.writerow(["BADPRICE" + str(suffix), "Bad Price Row", "Technology", "not-a-number", "USD", "0.02"])

    res = StockService.import_stocks_from_csv(csv_path)
    assert res["status"] == "success"
    assert res["created"] == 2
    assert res["updated"] == 1
    assert len(res["errors"]) == 2  # missing symbol + bad price

    stocks = {s["symbol"]: s for s in StockService.get_all_stocks()}
    assert stocks[good_symbol]["price"] == pytest.approx(123.45)
    # INR row is converted to USD on import
    assert stocks[inr_symbol]["price"] == pytest.approx(100.0, rel=1e-3)
    assert stocks[update_symbol]["price"] == pytest.approx(111.11)


def test_csv_import_rejects_missing_columns(tmp_path):
    seed_database()
    csv_path = tmp_path / "bad.csv"
    csv_path.write_text("symbol,name\nAAPL,Apple\n", encoding="utf-8")

    res = StockService.import_stocks_from_csv(csv_path)
    assert res["status"] == "fail"
    assert "Missing required column" in res["message"]


def test_signup_and_login_without_otp():
    """Signup creates an active account directly without mobile OTP."""
    seed_database()
    email = f"direct_{int(time.time() * 1000)}@example.com"

    res = AuthService.signup(email, "secretpassword123")
    assert res["status"] == "success"
    assert res["user"]["email"] == email

    login = AuthService.login(email, "secretpassword123")
    assert login["status"] == "success"
    assert login["user"]["email"] == email


def test_llm_provider_status_and_fallback(monkeypatch):
    """With no keys the chain returns the rule based fallback, never crashes."""
    for env_name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(env_name, "")
    status = LLMService.provider_status()
    assert {p["provider"] for p in status} == {"gemini", "openai", "claude", "ollama"}

    decision = LLMService.generate_agent_decision("You are a test agent.", "openai/gpt-4o-mini")
    assert decision["decision"] in ("BUY", "SELL", "HOLD")
    assert decision["provider"] in ("fallback", "ollama")


def test_llm_explain_news_fallback():
    explanation = LLMService.explain_news("Test headline", "Test content about a stock.", "AAPL")
    assert explanation["summary"]
    assert explanation["sentiment"] in ("Bullish", "Bearish", "Neutral")
    assert explanation["provider"] in ("fallback", "ollama")


def test_news_service_local_fallback():
    seed_database()
    result = NewsService.get_stock_news("AAPL", limit=3)
    assert result["symbol"] == "AAPL"
    assert result["source"] in ("live", "database")
    assert isinstance(result["items"], list)


def test_market_data_symbol_and_currency_helpers():
    assert MarketDataService.to_yahoo_symbol("nse:reliance") == "RELIANCE.NS"
    assert MarketDataService.to_yahoo_symbol("bse:tcs") == "TCS.BO"
    assert MarketDataService.to_yahoo_symbol("aapl") == "AAPL"
    assert MarketDataService.is_indian("RELIANCE.NS") is True
    assert MarketDataService.is_indian("AAPL") is False
    assert MarketDataService.to_usd(USD_INR_RATE, "RELIANCE.NS") == pytest.approx(1.0)
    assert MarketDataService.to_usd(100.0, "AAPL") == pytest.approx(100.0)


def test_agent_models_cover_all_providers():
    """Agents can be created for each provider prefix."""
    seed_database()
    for prefix in ("openai/", "claude/", "ollama/"):
        name = f"Provider Agent {prefix.strip()} {int(time.time() * 1000)}"
        res = AgentService.create_agent(name, "Diversified investor", f"{prefix}test-model")
        assert res["status"] == "success"
        assert res["data"]["model"] == f"{prefix}test-model"


def test_gemini_google_search_grounding_and_sources(monkeypatch):
    """Gemini call enables tools=[{google_search:{}}] and extracts grounding sources."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    captured = {}

    class DummyResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"headline":"Market rallies","summary":"Tech leads gains.","sentiment":"Bullish","impact":"High","key_points":["AI demand strong"]}'
                                }
                            ]
                        },
                        "groundingMetadata": {
                            "webSearchQueries": ["stock market news today"],
                            "groundingChunks": [
                                {"web": {"title": "Reuters", "uri": "https://www.reuters.com/markets/"}},
                                {"web": {"title": "Bloomberg", "uri": "https://www.bloomberg.com/markets"}},
                            ],
                        },
                    }
                ]
            }

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, **kwargs):
            captured["url"] = url
            captured["payload"] = json
            return DummyResp()

    monkeypatch.setattr("services.llm_service.httpx.Client", DummyClient)

    brief = LLMService.search_market_news("stock market today")
    assert captured["payload"]["tools"] == [{"google_search": {}}]
    assert brief["status"] == "success"
    assert brief["provider"] == "gemini"
    assert brief["sentiment"] == "Bullish"
    assert len(brief["sources"]) == 2
    assert brief["sources"][0]["url"] == "https://www.reuters.com/markets/"


def test_news_rss_and_live_agent_review(monkeypatch):
    """Internet RSS search feeds live market brief and AgentOrchestrator live news review."""
    seed_database()
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>NIFTY and S&amp;P 500 rise on cooling inflation</title>
        <link>https://example.com/news1</link>
        <pubDate>Wed, 09 Dec 2026 10:00:00 GMT</pubDate>
        <source>MarketWatch</source>
        <description>&lt;p&gt;Equities advanced broadly.&lt;/p&gt;</description>
      </item>
    </channel></rss>"""

    class DummyRssResp:
        text = rss_xml

        def raise_for_status(self):
            return None

    class DummyRssClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, **kwargs):
            return DummyRssResp()

    monkeypatch.setattr("services.news_service.httpx.Client", DummyRssClient)
    items = NewsService.search_internet_rss("stock market today", limit=3)
    assert len(items) == 1
    assert items[0]["publisher"] == "MarketWatch"
    assert items[0]["source"] == "live"

    monkeypatch.setattr(
        LLMService,
        "search_market_news",
        classmethod(
            lambda cls, q, headlines_context="": {
                "status": "success",
                "headline": "Cooling Inflation Lifts Equities",
                "summary": "Both US and Indian equities moved higher.",
                "sentiment": "Bullish",
                "impact": "High",
                "key_points": ["CPI cooled"],
                "provider": "gemini",
                "model": "gemini-2.5-pro",
                "sources": [{"title": "Reuters", "url": "https://reuters.com"}],
                "search_queries": ["inflation equities"],
                "error": None,
            }
        ),
    )

    from services.agent_orchestrator import AgentOrchestrator

    AgentService.create_agent(f"WebNewsBot {int(time.time() * 1000)}", "Macro trader", "gemini-2.5-pro")
    search_flags = []
    monkeypatch.setattr(
        LLMService,
        "generate_agent_decision",
        classmethod(
            lambda cls, prompt, model_name="gemini-2.5-pro", use_search=False: (
                search_flags.append(use_search)
                or {
                    "emotion": "Optimistic",
                    "reasoning": "Cooling inflation supports equities.",
                    "decision": "HOLD",
                    "symbol": None,
                    "quantity": 0,
                    "provider": "gemini",
                    "model": model_name,
                }
            )
        ),
    )

    res = AgentOrchestrator.trigger_live_news_review("inflation equities")
    assert res["status"] == "success"
    assert res["news_id"] is not None
    assert res["brief"]["headline"] == "Cooling Inflation Lifts Equities"
    assert search_flags and all(flag is True for flag in search_flags)
    formatted = NewsService.format_brief(res["brief"])
    assert "Cooling Inflation Lifts Equities" in formatted
    assert "https://reuters.com" in formatted


def test_add_and_sync_live_stock(monkeypatch):
    """Adding and syncing a live stock updates price and history from MarketDataService."""
    seed_database()
    sym = f"LIVE{int(time.time() * 1000)}.NS"

    monkeypatch.setattr(
        MarketDataService,
        "fetch_stock_details",
        staticmethod(
            lambda s: {
                "symbol": sym,
                "name": "Live India Corp",
                "sector": "Technology",
                "description": "Real live listing",
                "price": 25.5,
                "raw_price": 2244.0,
                "change_pct": 1.75,
                "volume": 500000.0,
                "avg_volume": 1000000.0,
                "market_cap": 120.0,
                "pe_ratio": 22.5,
                "dividend_yield": 1.2,
                "history": [
                    {"price": 24.0, "volume": 100000.0, "timestamp": datetime.utcnow()},
                    {"price": 25.5, "volume": 500000.0, "timestamp": datetime.utcnow()},
                ],
            }
        ),
    )

    added = StockService.add_or_sync_live_stock(sym)
    assert added["status"] == "success"
    assert added["is_new"] is True
    assert added["stock"]["price"] == pytest.approx(25.5)
    assert len(added["stock"]["history"]) == 2

    monkeypatch.setattr(
        MarketDataService,
        "fetch_quotes",
        staticmethod(lambda syms: {sym: {"price": 26.25, "volume": 600000.0, "change_pct": 2.9}}),
    )
    synced = StockService.sync_all_live_stocks()
    assert synced["status"] == "success"
    assert synced["updated"] >= 1
    assert StockService.get_stock_by_symbol(sym)["price"] == pytest.approx(26.25)


def test_resolve_symbol_and_gemini_flash_fallback(monkeypatch):
    """resolve_symbol resolves Indian tickers and Gemini falls back to gemini-2.5-flash on 429."""
    monkeypatch.setattr(
        MarketDataService,
        "fetch_quote",
        staticmethod(lambda s, use_cache=True: {"price": 12.0} if s == "WIPRO.NS" else None),
    )
    assert MarketDataService.resolve_symbol("WIPRO") == "WIPRO.NS"

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    called_urls = []

    class FakeHttpError(Exception):
        pass

    import httpx

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, **kwargs):
            called_urls.append(url)
            if "gemini-2.5-pro" in url:
                req = httpx.Request("POST", url)
                resp = httpx.Response(429, request=req)
                raise httpx.HTTPStatusError("rate limited", request=req, response=resp)

            class OkResp:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {"candidates": [{"content": {"parts": [{"text": "OK from flash"}]}}]}

            return OkResp()

    monkeypatch.setattr("services.llm_service.httpx.Client", DummyClient)
    res = LLMService._call_gemini("hi", "gemini-2.5-pro", use_search=True)
    assert res["text"] == "OK from flash"
    assert any("gemini-2.5-pro" in u for u in called_urls)
    assert any("gemini-2.5-flash" in u for u in called_urls)
