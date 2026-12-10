import logging
import time
from database.connection import get_db
from database.models import NewsEvent
from services.stock_service import StockService
from services.agent_service import AgentService
from services.llm_service import LLMService
from services.audit_service import AuditService
from services.news_service import NewsService

logger = logging.getLogger(__name__)

class AgentOrchestrator:
    @staticmethod
    def process_single_agent(
        agent_data: dict,
        market_context: str,
        event_string: str,
        news_event_id: int | None = None,
        use_search: bool = False,
    ):
        """Runs decision cycle for one agent."""
        agent_id = agent_data["id"]
        agent_details = AgentService.get_agent_details(agent_id)
        if not agent_details:
            return

        balance = agent_details["balance"]
        p_val = agent_details["portfolio_value"]
        net_worth = agent_details["net_worth"]
        portfolio = agent_details["portfolio"]
        model_name = agent_details.get("model", "gemini-2.5-pro")

        if not portfolio:
            holdings_str = "You currently hold no stocks."
        else:
            items_str = [
                f"{item['quantity']} shares of {item['symbol']} (Avg. Buy: ${item['average_buy_price']:.2f})"
                for item in portfolio
            ]
            holdings_str = "Your current holdings are: " + ", ".join(items_str) + "."

        prompt = f"""
You are a trading agent named '{agent_details.get('name', 'N/A')}'.
Your Persona: '{agent_details.get('persona', 'N/A')}'.
Your AI Model: '{model_name}'

Your Financial Status:
- Cash Balance: ${balance:.2f}
- Portfolio Value: ${p_val:.2f}
- Total Net Worth: ${net_worth:.2f}
- {holdings_str}

{market_context}

Market Event:
{event_string}

Task:
Based on your persona, your current holdings, your cash balance, and the provided market data and event, decide whether to BUY, SELL, or HOLD.
- If you BUY, choose a stock from the list and specify a quantity you can afford.
- If you SELL, choose a stock from your portfolio and specify a quantity you own.
- If you HOLD, you take no action.
- Be rational. Your goal is to maximize your net worth.
"""
        started = time.perf_counter()
        decision = LLMService.generate_agent_decision(prompt, model_name, use_search=use_search)
        latency_ms = (time.perf_counter() - started) * 1000.0

        if not decision:
            AuditService.log_decision(
                agent_id, "fallback", "rule-based", None, latency_ms, success=False,
                error="no decision returned",
            )
            return

        AuditService.log_decision(
            agent_id,
            decision.get("provider", "fallback"),
            decision.get("model", "rule-based"),
            decision,
            latency_ms,
        )

        insight = decision.get("reasoning", "No reasoning provided.")
        action_decision = decision.get("decision", "HOLD").upper()
        symbol = decision.get("symbol")
        qty = decision.get("quantity", 0)
        sentiment = decision.get("emotion", "Neutral")

        actions_taken_str = f"Decision: {action_decision}, Symbol: {symbol}, Quantity: {qty}"

        # 1. Log decision
        AgentService.create_agent_log(
            agent_id=agent_id,
            insight=insight,
            actions_taken=actions_taken_str,
            market_sentiment=sentiment,
            net_worth_snapshot=net_worth,
            news_event_id=news_event_id
        )

        # 2. Execute trade action if valid
        if action_decision in ["BUY", "SELL"] and symbol and qty:
            try:
                qty_val = float(qty)
                if qty_val > 0:
                    if action_decision == "BUY":
                        AgentService.agent_buy_stock(agent_id, symbol, qty_val)
                    elif action_decision == "SELL":
                        AgentService.agent_sell_stock(agent_id, symbol, qty_val)
            except (ValueError, TypeError) as e:
                logger.warning(f"Failed trade execution for agent {agent_id}: {e}")

    @classmethod
    def trigger_news_event(cls, headline: str, content: str) -> dict:
        """
        Creates a news event in the DB and triggers all agents to react to it.
        """
        with get_db() as db:
            news = NewsEvent(headline=headline, content=content)
            db.add(news)
            db.commit()
            news_id = news.id

        event_string = f"A news event has just occurred: \"{headline}\" - {content}"
        cls._trigger_all_agents(event_string, news_id)

        return {
            "status": "success",
            "message": "News event broadcasted to all AI agents.",
            "news_id": news_id
        }

    @classmethod
    def trigger_live_news_review(cls, query: str = "") -> dict:
        """Fetch live internet market news via Gemini/web search and run all AI agents."""
        stocks = StockService.get_all_stocks()
        symbols = [s["symbol"] for s in stocks]
        brief = NewsService.fetch_live_market_brief(symbols=symbols, query=query)

        headline = brief.get("headline") or "Live Internet Market Brief"
        parts = [brief.get("summary", "").strip()]
        points = brief.get("key_points") or []
        if points:
            parts.append("Key points:\n" + "\n".join(f"- {p}" for p in points))
        headlines = brief.get("headlines") or []
        if headlines:
            parts.append(
                "Live headlines:\n" + "\n".join(f"- {h.get('title', '')}" for h in headlines[:5] if h.get("title"))
            )
        content = "\n\n".join(p for p in parts if p) or "Live market review with internet search."

        with get_db() as db:
            news = NewsEvent(headline=headline[:500], content=content)
            db.add(news)
            db.commit()
            news_id = news.id

        event_string = f"Live Internet Market News: \"{headline}\"\n{content}"
        cls._trigger_all_agents(event_string, news_event_id=news_id, use_search=True)

        return {
            "status": "success",
            "message": f"Live internet news ({brief.get('provider', 'web')}) fetched and broadcasted to all AI agents.",
            "news_id": news_id,
            "brief": brief,
        }

    @classmethod
    def trigger_daily_market_review(cls, use_live_news: bool = True) -> dict:
        """
        Triggers routine daily market review for all agents, enriched with live internet news.
        """
        news_id = None
        event_string = "The market is open for trading. Review your portfolio and current market prices to make a decision."

        if use_live_news:
            stocks = StockService.get_all_stocks()
            brief = NewsService.fetch_live_market_brief(symbols=[s["symbol"] for s in stocks])
            summary = (brief.get("summary") or "").strip()
            if summary and brief.get("status") == "success":
                headline = brief.get("headline") or "Daily Live Market Brief"
                with get_db() as db:
                    news = NewsEvent(headline=headline[:500], content=summary)
                    db.add(news)
                    db.commit()
                    news_id = news.id
                event_string = (
                    f"The market is open for trading.\n"
                    f"Live Internet Market News ({brief.get('provider', 'online')}): {headline}\n"
                    f"{summary}"
                )

        cls._trigger_all_agents(event_string, news_event_id=news_id, use_search=use_live_news)

        return {
            "status": "success",
            "message": "Daily market review completed for all agents (with live internet news).",
            "news_id": news_id,
        }

    @classmethod
    def _trigger_all_agents(
        cls, event_string: str, news_event_id: int | None = None, use_search: bool = False
    ):
        """Helper to build market context and process all agents."""
        stocks = StockService.get_all_stocks()
        if not stocks:
            return

        context_lines = ["Current Market Prices:"]
        for s in stocks:
            context_lines.append(f"- {s['symbol']} ({s['name']}): ${s['price']:.2f}")
        market_context = "\n".join(context_lines)

        agents = AgentService.get_all_agents()
        for agent in agents:
            cls.process_single_agent(
                agent, market_context, event_string, news_event_id, use_search=use_search
            )
