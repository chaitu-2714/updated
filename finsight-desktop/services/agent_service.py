import logging
from datetime import datetime
from database.connection import get_db
from database.models import (
    Agent, AgentPortfolioItem, Stock, Loan, AgentLog, NewsEvent, User, Transaction,
    CopyTrade, AgentDecisionAudit
)
from config import MAX_STOCK_WEIGHT
from services.copy_trade_service import CopyTradeService
from services.stock_service import market_pressure

logger = logging.getLogger(__name__)

class AgentService:
    @staticmethod
    def build_persona(name: str, risk_appetite: float, patience: int, style: str) -> str:
        """Generate an investment persona prompt from the agent DNA sliders."""
        if risk_appetite < 0.3:
            risk_word = "very cautious, capital-preservation first"
            sizing = "small position sizes and quick exits"
        elif risk_appetite < 0.7:
            risk_word = "balanced, risk-aware"
            sizing = "moderate position sizes"
        else:
            risk_word = "aggressive, high conviction"
            sizing = "large position sizes when conviction is high"

        style_word = {
            "contrarian": "buys fear and sells euphoria (contrarian)",
            "momentum": "follows trends and buys strength (momentum)",
        }.get(style, "mixes value and trend signals (balanced)")

        return (
            f"{name} is a {risk_word} investor who {style_word}. "
            f"It typically holds a position for about {patience} price ticks and prefers {sizing}. "
            f"It always explains its reasoning before trading."
        )

    @staticmethod
    def create_agent(
        name: str,
        persona: str,
        model: str = "gemini-2.5-pro",
        risk_appetite: float | None = None,
        patience: int | None = None,
        style: str | None = None,
    ) -> dict:
        """Create a new AI trading agent (persona can come from the DNA sliders)."""
        name = name.strip()
        persona = (persona or "").strip()
        model = model.strip() if model else "gemini-2.5-pro"

        risk_appetite = 0.5 if risk_appetite is None else max(0.0, min(1.0, float(risk_appetite)))
        patience = 5 if patience is None else max(1, int(patience))
        style = (style or "balanced").strip().lower()
        if style not in ("contrarian", "balanced", "momentum"):
            style = "balanced"

        if not name:
            return {"status": "fail", "message": "Agent name is required."}
        if not persona:
            persona = AgentService.build_persona(name, risk_appetite, patience, style)

        with get_db() as db:
            existing = db.query(Agent).filter_by(name=name).first()
            if existing:
                return {"status": "fail", "message": "An agent with this name already exists."}

            agent = Agent(
                name=name,
                persona=persona,
                model=model,
                risk_appetite=risk_appetite,
                patience=patience,
                style=style,
                balance=100000.0,
            )
            db.add(agent)
            db.commit()

            return {
                "status": "success",
                "message": f"Agent '{name}' created successfully.",
                "data": {
                    "id": agent.id,
                    "name": agent.name,
                    "persona": agent.persona,
                    "model": agent.model,
                    "risk_appetite": agent.risk_appetite,
                    "patience": agent.patience,
                    "style": agent.style,
                    "balance": agent.balance,
                },
            }

    @staticmethod
    def get_all_agents() -> list:
        """Fetch summary of all AI agents."""
        with get_db() as db:
            agents = db.query(Agent).all()
            result = []
            for a in agents:
                # Calculate net worth
                p_val = sum(
                    item.quantity * (item.stock.price if item.stock else 0.0)
                    for item in a.portfolio_items
                )
                net_worth = a.balance + p_val
                result.append({
                    "id": a.id,
                    "name": a.name,
                    "persona": a.persona,
                    "model": a.model,
                    "balance": round(a.balance, 2),
                    "portfolio_value": round(p_val, 2),
                    "net_worth": round(net_worth, 2)
                })
            return result

    @staticmethod
    def get_agent_details(agent_id: int) -> dict | None:
        """Fetch detailed information for a single agent."""
        with get_db() as db:
            agent = db.query(Agent).filter_by(id=agent_id).first()
            if not agent:
                return None

            loans = (
                db.query(Loan)
                .filter_by(agent_id=agent.id, status="ACTIVE")
                .all()
            )

            logs = (
                db.query(AgentLog)
                .filter_by(agent_id=agent.id)
                .order_by(AgentLog.created_at.desc())
                .all()
            )

            portfolio = []
            p_val = 0.0
            for item in agent.portfolio_items:
                st = item.stock
                price = st.price if st else 0.0
                val = item.quantity * price
                p_val += val
                portfolio.append({
                    "stock_id": st.id if st else None,
                    "symbol": st.symbol if st else "",
                    "name": st.name if st else "",
                    "quantity": item.quantity,
                    "average_buy_price": round(item.average_buy_price, 2),
                    "current_price": round(price, 2),
                    "current_value": round(val, 2)
                })

            net_worth = agent.balance + p_val

            return {
                "id": agent.id,
                "name": agent.name,
                "persona": agent.persona,
                "model": agent.model,
                "balance": round(agent.balance, 2),
                "portfolio_value": round(p_val, 2),
                "net_worth": round(net_worth, 2),
                "portfolio": portfolio,
                "loans": [
                    {
                        "id": l.id,
                        "amount": l.amount,
                        "interest_rate": l.interest_rate,
                        "repayment_amount": l.repayment_amount,
                        "status": l.status
                    }
                    for l in loans
                ],
                "logs": [
                    {
                        "id": lg.id,
                        "insight": lg.insight,
                        "actions_taken": lg.actions_taken,
                        "market_sentiment": lg.market_sentiment,
                        "net_worth_snapshot": lg.net_worth_snapshot,
                        "news_event_headline": lg.news_event.headline if lg.news_event else None,
                        "created_at": lg.created_at.strftime("%Y-%m-%d %H:%M:%S") if lg.created_at else ""
                    }
                    for lg in logs
                ]
            }

    @staticmethod
    def agent_buy_stock(agent_id: int, symbol: str, quantity: float) -> dict:
        """Agent buys stock shares."""
        symbol = symbol.strip().upper()
        if quantity <= 0:
            return {"status": "fail", "message": "Quantity must be positive."}

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            agent = db.query(Agent).filter_by(id=agent_id).first()

            if not stock or not agent:
                return {"status": "fail", "message": "Stock or Agent not found."}

            cost = stock.price * quantity
            if agent.balance < cost:
                return {"status": "fail", "message": "Agent has insufficient funds."}

            # Risk limit: one stock may not exceed MAX_STOCK_WEIGHT of the agent's net worth
            held_value = sum(
                item.quantity * (item.stock.price if item.stock else 0.0)
                for item in agent.portfolio_items
            )
            net_worth = agent.balance + held_value + cost
            existing_value = sum(
                item.quantity * (item.stock.price if item.stock else 0.0)
                for item in agent.portfolio_items
                if item.stock_id == stock.id
            )
            if net_worth > 0 and (existing_value + cost) / net_worth > MAX_STOCK_WEIGHT:
                return {
                    "status": "fail",
                    "message": (
                        f"Risk limit: {symbol} would be {(existing_value + cost) / net_worth * 100:.1f}% "
                        f"of the agent's net worth (limit {MAX_STOCK_WEIGHT * 100:.0f}%)."
                    ),
                }

            item = (
                db.query(AgentPortfolioItem)
                .filter_by(agent_id=agent.id, stock_id=stock.id)
                .first()
            )

            if item:
                total_qty = item.quantity + quantity
                item.average_buy_price = (
                    (item.average_buy_price * item.quantity) + cost
                ) / total_qty
                item.quantity = total_qty
            else:
                item = AgentPortfolioItem(
                    agent_id=agent.id,
                    stock_id=stock.id,
                    quantity=quantity,
                    average_buy_price=stock.price
                )
                db.add(item)

            agent.balance -= cost

            # Record transaction
            db.add(Transaction(
                user_id=None,
                agent_id=agent.id,
                stock_id=stock.id,
                type="buy",
                quantity=quantity,
                price=stock.price,
                timestamp=datetime.utcnow()
            ))

            db.commit()

            # Record market pressure
            market_pressure[symbol] = market_pressure.get(symbol, 0.0) + float(quantity)

            agent_name = agent.name
            new_balance = agent.balance
            trade_price = stock.price

        # Mirror to copy-traders after the session is closed
        CopyTradeService.mirror(agent_id, symbol, "BUY", quantity, trade_price)

        return {
            "status": "success",
            "message": f"Agent '{agent_name}' bought {quantity} shares of {symbol}.",
            "balance": new_balance
        }

    @staticmethod
    def agent_sell_stock(agent_id: int, symbol: str, quantity: float) -> dict:
        """Agent sells stock shares."""
        symbol = symbol.strip().upper()
        if quantity <= 0:
            return {"status": "fail", "message": "Quantity must be positive."}

        with get_db() as db:
            stock = db.query(Stock).filter_by(symbol=symbol).first()
            agent = db.query(Agent).filter_by(id=agent_id).first()

            if not stock or not agent:
                return {"status": "fail", "message": "Stock or Agent not found."}

            item = (
                db.query(AgentPortfolioItem)
                .filter_by(agent_id=agent.id, stock_id=stock.id)
                .first()
            )

            if not item or item.quantity < quantity:
                return {"status": "fail", "message": "Agent does not own enough shares to sell."}

            revenue = stock.price * quantity
            item.quantity -= quantity

            if item.quantity <= 0:
                db.delete(item)

            agent.balance += revenue

            # Record transaction
            db.add(Transaction(
                user_id=None,
                agent_id=agent.id,
                stock_id=stock.id,
                type="sell",
                quantity=quantity,
                price=stock.price,
                timestamp=datetime.utcnow()
            ))

            db.commit()

            # Record market pressure
            market_pressure[symbol] = market_pressure.get(symbol, 0.0) - float(quantity)

            agent_name = agent.name
            new_balance = agent.balance
            trade_price = stock.price

        # Mirror to copy-traders after the session is closed
        CopyTradeService.mirror(agent_id, symbol, "SELL", quantity, trade_price)

        return {
            "status": "success",
            "message": f"Agent '{agent_name}' sold {quantity} shares of {symbol}.",
            "balance": new_balance
        }

    @staticmethod
    def take_loan(agent_id: int, amount: float) -> dict:
        """
        Agent applies for a loan with tiered interest rates:
        - < 10000: 8%
        - < 50000: 6%
        - >= 50000: 4%
        """
        if amount <= 0:
            return {"status": "fail", "message": "Loan amount must be positive."}

        with get_db() as db:
            agent = db.query(Agent).filter_by(id=agent_id).first()
            if not agent:
                return {"status": "fail", "message": "Agent not found."}

            if amount < 10000:
                interest_rate = 0.08
            elif amount < 50000:
                interest_rate = 0.06
            else:
                interest_rate = 0.04

            repayment_amount = amount * (1.0 + interest_rate)

            loan = Loan(
                agent_id=agent.id,
                amount=amount,
                interest_rate=interest_rate,
                repayment_amount=repayment_amount,
                status="ACTIVE"
            )
            db.add(loan)
            agent.balance += amount
            db.commit()

            return {
                "status": "success",
                "message": f"Loan of ${amount:,.2f} approved for Agent {agent.name} at {interest_rate*100:.1f}% interest.",
                "repayment_amount": repayment_amount,
                "new_balance": agent.balance
            }

    @staticmethod
    def create_agent_log(
        agent_id: int,
        insight: str,
        actions_taken: str,
        market_sentiment: str,
        net_worth_snapshot: float,
        news_event_id: int | None = None
    ) -> dict:
        """Save a daily or news-triggered log entry for an agent."""
        with get_db() as db:
            log = AgentLog(
                agent_id=agent_id,
                news_event_id=news_event_id,
                insight=insight,
                actions_taken=actions_taken,
                market_sentiment=market_sentiment,
                net_worth_snapshot=net_worth_snapshot,
                created_at=datetime.utcnow()
            )
            db.add(log)
            db.commit()

            return {"status": "success", "log_id": log.id}

    @staticmethod
    def delete_agent(agent_id: int) -> dict:
        """Delete an agent and associated records."""
        with get_db() as db:
            agent = db.query(Agent).filter_by(id=agent_id).first()
            if not agent:
                return {"status": "fail", "message": "Agent not found."}

            db.query(CopyTrade).filter_by(agent_id=agent_id).delete()
            db.query(AgentDecisionAudit).filter_by(agent_id=agent_id).delete()
            db.delete(agent)
            db.commit()
            return {"status": "success", "message": "Agent deleted successfully."}

    @staticmethod
    def get_leaderboard() -> list:
        """
        Combined Leaderboard of Users and Agents sorted by Net Worth descending.
        """
        leaderboard = []
        with get_db() as db:
            # Users
            users = db.query(User).all()
            for u in users:
                p_val = sum(
                    item.quantity * (item.stock.price if item.stock else 0.0)
                    for item in u.portfolio_items
                )
                net_worth = u.balance + p_val
                leaderboard.append({
                    "type": "User",
                    "id": u.id,
                    "name": u.email,
                    "persona": "Human Trader",
                    "net_worth": round(net_worth, 2),
                    "balance": round(u.balance, 2),
                    "portfolio_value": round(p_val, 2)
                })

            # Agents
            agents = db.query(Agent).all()
            for a in agents:
                p_val = sum(
                    item.quantity * (item.stock.price if item.stock else 0.0)
                    for item in a.portfolio_items
                )
                net_worth = a.balance + p_val
                leaderboard.append({
                    "type": "Agent",
                    "id": a.id,
                    "name": a.name,
                    "persona": a.persona,
                    "model": a.model,
                    "net_worth": round(net_worth, 2),
                    "balance": round(a.balance, 2),
                    "portfolio_value": round(p_val, 2)
                })

        leaderboard.sort(key=lambda x: x["net_worth"], reverse=True)
        return leaderboard
