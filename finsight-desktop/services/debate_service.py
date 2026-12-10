import logging

from services.llm_service import LLMService
from services.news_service import NewsService
from services.stock_service import StockService

logger = logging.getLogger(__name__)


class DebateService:
    """Bull vs Bear vs Judge debate on one stock, powered by the LLM chain."""

    @staticmethod
    def _context(stock: dict) -> str:
        pe = stock.get("pe_ratio")
        return (
            f"Stock: {stock['symbol']} ({stock['name']}), sector {stock.get('sector', 'n/a')}. "
            f"Current price ${stock.get('price', 0):,.2f}. "
            f"P/E {pe if pe is not None else 'n/a'}. "
            f"Volatility {stock.get('volatility', 0):.3f}. "
            f"Business: {(stock.get('description') or 'not available')[:200]}"
        )

    @staticmethod
    def _fallback_bull(stock: dict) -> str:
        return (
            f"Bull case for {stock['symbol']}: the business operates in {stock.get('sector', 'its sector')} "
            f"with a current price of ${stock.get('price', 0):,.2f}. If earnings keep compounding and the "
            f"sector tailwind continues, the stock can re-rate higher. No live LLM is connected, so this is "
            f"the built-in template argument."
        )

    @staticmethod
    def _fallback_bear(stock: dict) -> str:
        pe = stock.get("pe_ratio")
        valuation = f"P/E of {pe:.1f}" if pe else "current valuation"
        return (
            f"Bear case for {stock['symbol']}: at {valuation} the market already prices in a lot of good news. "
            f"Volatility of {stock.get('volatility', 0):.3f} means drawdowns can be sharp, and any earnings miss "
            f"or sector rotation can compress the multiple. No live LLM is connected, so this is the built-in "
            f"template argument."
        )

    @staticmethod
    def _fallback_verdict(stock: dict) -> str:
        return (
            f"Verdict on {stock['symbol']}: both sides have merit. Without a live LLM the judge falls back to a "
            f"balanced stance - size the position according to your risk appetite and keep a stop-loss in place."
        )

    @classmethod
    def run(cls, symbol: str) -> dict:
        symbol = (symbol or "").strip().upper()
        stock = StockService.get_stock_by_symbol(symbol)
        if not stock:
            return {"status": "fail", "message": f"Stock '{symbol}' not found. Import it from Admin first."}

        context = cls._context(stock)
        news_data = NewsService.get_stock_news(symbol, limit=3)
        headlines = [item.get("title", "") for item in (news_data.get("items") or []) if item.get("title")]
        if headlines:
            context += "\nRecent Live Headlines: " + "; ".join(headlines)
        turns = []

        bull_prompt = (
            f"You are a bullish equity analyst. {context}\n"
            "Search the internet if available and make the strongest 3-sentence case to BUY this stock. Be concrete and reference the numbers."
        )
        bull = LLMService.generate_text(bull_prompt, provider="gemini", use_search=True)
        turns.append(
            {
                "role": "Bull",
                "provider": bull["provider"] or "fallback",
                "text": bull["text"] or cls._fallback_bull(stock),
                "ok": bool(bull["text"]),
            }
        )

        bear_prompt = (
            f"You are a bearish equity analyst. {context}\n"
            f"The bull said: {turns[0]['text']}\n"
            "Rebutt in 3 sentences and explain why this is a SELL or AVOID."
        )
        bear = LLMService.generate_text(bear_prompt, provider="claude", use_search=True)
        turns.append(
            {
                "role": "Bear",
                "provider": bear["provider"] or "fallback",
                "text": bear["text"] or cls._fallback_bear(stock),
                "ok": bool(bear["text"]),
            }
        )

        judge_prompt = (
            f"You are a neutral portfolio manager judging a debate. {context}\n"
            f"Bull: {turns[0]['text']}\nBear: {turns[1]['text']}\n"
            "Give a verdict in 3 sentences: BUY, SELL or HOLD, and why."
        )
        judge = LLMService.generate_text(judge_prompt, provider="openai", use_search=True)
        verdict = judge["text"] or cls._fallback_verdict(stock)
        turns.append(
            {
                "role": "Judge",
                "provider": judge["provider"] or "fallback",
                "text": verdict,
                "ok": bool(judge["text"]),
            }
        )

        live_turns = sum(1 for turn in turns if turn["ok"])
        return {
            "status": "success",
            "symbol": symbol,
            "stock": {"name": stock["name"], "price": stock["price"], "sector": stock.get("sector", "")},
            "turns": turns,
            "verdict": verdict,
            "live_providers": live_turns,
            "message": f"Debate completed for {symbol} ({live_turns}/3 turns answered by a live LLM).",
        }
