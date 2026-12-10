"""
Optional Migration Script: MongoDB -> SQLite (SQLAlchemy)
Extracts users, stocks, transactions, agents, loans, news, and logs from MongoDB and populates SQLite.
"""
import os
import sys
import logging
from pathlib import Path

# Ensure root directory is on python path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.connection import get_db, init_db
from database.models import User, Stock, StockHistory, PortfolioItem, Agent, AgentPortfolioItem, Loan, NewsEvent, AgentLog, Transaction

logger = logging.getLogger(__name__)

def migrate(mongo_uri: str):
    try:
        from pymongo import MongoClient
    except ImportError:
        logger.error("pymongo is not installed. Install pymongo to run migration.")
        return

    logger.info("Connecting to MongoDB...")
    mongo_client = MongoClient(mongo_uri)
    db_mongo = mongo_client.get_database()

    init_db()

    with get_db() as db_sql:
        # 1. Migrate Stocks
        logger.info("Migrating Stocks...")
        stocks_mongo = list(db_mongo["stocks"].find())
        stock_map = {} # mongo _id str -> sqlite stock obj
        for s in stocks_mongo:
            existing = db_sql.query(Stock).filter_by(symbol=s.get("symbol")).first()
            if not existing:
                stock = Stock(
                    symbol=s.get("symbol"),
                    name=s.get("name"),
                    sector=s.get("sector", "General"),
                    description=s.get("description", ""),
                    logo_url=s.get("logoUrl", ""),
                    price=float(s.get("price", 100.0)),
                    market_cap=float(s.get("marketCap", 0)),
                    pe_ratio=float(s.get("peRatio", 0)),
                    dividend_yield=float(s.get("dividendYield", 0)),
                    volatility=float(s.get("volatility", 0.02)),
                    volume=float(s.get("volume", 0)),
                    avg_volume=float(s.get("avgVolume", 0)),
                )
                db_sql.add(stock)
                db_sql.flush()
            else:
                stock = existing

            stock_map[str(s["_id"])] = stock

            # History
            for h in s.get("history", []):
                db_sql.add(StockHistory(
                    stock_id=stock.id,
                    price=float(h.get("price", stock.price)),
                    volume=float(h.get("volume", 0)),
                    timestamp=h.get("timestamp")
                ))

        # 2. Migrate Users
        logger.info("Migrating Users...")
        users_mongo = list(db_mongo["users"].find())
        user_map = {}
        for u in users_mongo:
            existing = db_sql.query(User).filter_by(email=u.get("email")).first()
            if not existing:
                user = User(
                    email=u.get("email"),
                    password_hash=u.get("password", ""),
                    balance=float(u.get("balance", 100000.0))
                )
                db_sql.add(user)
                db_sql.flush()
            else:
                user = existing
            user_map[str(u["_id"])] = user

            # User portfolio
            for item in u.get("portfolio", []):
                st_id_str = str(item.get("stock"))
                if st_id_str in stock_map:
                    db_sql.add(PortfolioItem(
                        user_id=user.id,
                        stock_id=stock_map[st_id_str].id,
                        quantity=float(item.get("quantity", 0)),
                        average_buy_price=float(item.get("averageBuyPrice", 0))
                    ))

        # 3. Migrate Agents
        logger.info("Migrating Agents...")
        agents_mongo = list(db_mongo["agents"].find())
        agent_map = {}
        for a in agents_mongo:
            existing = db_sql.query(Agent).filter_by(name=a.get("name")).first()
            if not existing:
                agent = Agent(
                    name=a.get("name"),
                    persona=a.get("persona"),
                    model=a.get("model", "gemini-2.5-pro"),
                    balance=float(a.get("balance", 100000.0))
                )
                db_sql.add(agent)
                db_sql.flush()
            else:
                agent = existing
            agent_map[str(a["_id"])] = agent

            # Agent portfolio
            for item in a.get("portfolio", []):
                st_id_str = str(item.get("stock"))
                if st_id_str in stock_map:
                    db_sql.add(AgentPortfolioItem(
                        agent_id=agent.id,
                        stock_id=stock_map[st_id_str].id,
                        quantity=float(item.get("quantity", 0)),
                        average_buy_price=float(item.get("averageBuyPrice", 0))
                    ))

        # 4. Migrate News
        logger.info("Migrating News Events...")
        news_mongo = list(db_mongo["newsevents"].find())
        news_map = {}
        for n in news_mongo:
            ne = NewsEvent(
                headline=n.get("headline", ""),
                content=n.get("content", ""),
                created_at=n.get("createdAt")
            )
            db_sql.add(ne)
            db_sql.flush()
            news_map[str(n["_id"])] = ne

        # 5. Migrate Loans
        logger.info("Migrating Loans...")
        loans_mongo = list(db_mongo["loans"].find())
        for l in loans_mongo:
            ag_id_str = str(l.get("agent"))
            if ag_id_str in agent_map:
                db_sql.add(Loan(
                    agent_id=agent_map[ag_id_str].id,
                    amount=float(l.get("amount", 0)),
                    interest_rate=float(l.get("interestRate", 0.05)),
                    repayment_amount=float(l.get("repaymentAmount", 0)),
                    status=l.get("status", "ACTIVE")
                ))

        # 6. Migrate Logs
        logger.info("Migrating Agent Logs...")
        logs_mongo = list(db_mongo["agentlogs"].find())
        for lg in logs_mongo:
            ag_id_str = str(lg.get("agent"))
            news_id_str = str(lg.get("newsEvent")) if lg.get("newsEvent") else None
            if ag_id_str in agent_map:
                db_sql.add(AgentLog(
                    agent_id=agent_map[ag_id_str].id,
                    news_event_id=news_map[news_id_str].id if news_id_str and news_id_str in news_map else None,
                    insight=lg.get("insight", ""),
                    actions_taken=lg.get("actionsTaken", ""),
                    market_sentiment=lg.get("marketSentiment", "Neutral"),
                    net_worth_snapshot=float(lg.get("netWorthSnapshot", 0)),
                    created_at=lg.get("createdAt")
                ))

        db_sql.commit()
        logger.info("MongoDB to SQLite migration finished successfully!")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uri = sys.argv[1] if len(sys.argv) > 1 else os.getenv("MONGO_URL", "")
    if not uri:
        logger.error("Please provide a MongoDB connection URI as an argument or set MONGO_URL env var.")
    else:
        migrate(uri)
