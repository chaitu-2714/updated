from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Text, Boolean, DateTime, ForeignKey, Enum
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    reset_token = Column(String(255), nullable=True)
    reset_expiry = Column(DateTime, nullable=True)
    balance = Column(Float, default=100000.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    portfolio_items = relationship("PortfolioItem", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user", cascade="all, delete-orphan")


class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    sector = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    logo_url = Column(String(500), nullable=True)
    price = Column(Float, nullable=False)
    market_cap = Column(Float, nullable=True)
    pe_ratio = Column(Float, nullable=True)
    dividend_yield = Column(Float, nullable=True)
    volatility = Column(Float, default=0.02)
    volume = Column(Float, default=0.0)
    avg_volume = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    history = relationship("StockHistory", back_populates="stock", cascade="all, delete-orphan")
    user_portfolio_items = relationship("PortfolioItem", back_populates="stock")
    agent_portfolio_items = relationship("AgentPortfolioItem", back_populates="stock")
    transactions = relationship("Transaction", back_populates="stock")


class StockHistory(Base):
    __tablename__ = "stock_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    price = Column(Float, nullable=False)
    volume = Column(Float, default=0.0)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    stock = relationship("Stock", back_populates="history")


class PortfolioItem(Base):
    __tablename__ = "portfolio_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Float, nullable=False, default=0.0)
    average_buy_price = Column(Float, nullable=False)

    user = relationship("User", back_populates="portfolio_items")
    stock = relationship("Stock", back_populates="user_portfolio_items")


class Agent(Base):
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    persona = Column(Text, nullable=False)
    model = Column(String(100), default="gemini-2.5-pro", nullable=False)
    # Agent DNA (0.0 = very cautious .. 1.0 = very aggressive)
    risk_appetite = Column(Float, default=0.5)
    patience = Column(Integer, default=5)
    style = Column(String(30), default="balanced")  # contrarian | balanced | momentum
    balance = Column(Float, default=100000.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    portfolio_items = relationship("AgentPortfolioItem", back_populates="agent", cascade="all, delete-orphan")
    loans = relationship("Loan", back_populates="agent", cascade="all, delete-orphan")
    logs = relationship("AgentLog", back_populates="agent", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="agent", cascade="all, delete-orphan")


class AgentPortfolioItem(Base):
    __tablename__ = "agent_portfolio_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Float, nullable=False, default=0.0)
    average_buy_price = Column(Float, nullable=False)

    agent = relationship("Agent", back_populates="portfolio_items")
    stock = relationship("Stock", back_populates="agent_portfolio_items")


class Loan(Base):
    __tablename__ = "loans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Float, nullable=False)
    interest_rate = Column(Float, nullable=False)
    repayment_amount = Column(Float, nullable=False)
    status = Column(String(20), default="ACTIVE")  # 'ACTIVE', 'PAID'
    created_at = Column(DateTime, default=datetime.utcnow)

    agent = relationship("Agent", back_populates="loans")


class NewsEvent(Base):
    __tablename__ = "news_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    headline = Column(String(500), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    reactions = relationship("AgentLog", back_populates="news_event")


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    news_event_id = Column(Integer, ForeignKey("news_events.id", ondelete="SET NULL"), nullable=True, index=True)
    insight = Column(Text, nullable=False)
    actions_taken = Column(Text, nullable=False)
    market_sentiment = Column(String(100), nullable=False)
    net_worth_snapshot = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    agent = relationship("Agent", back_populates="logs")
    news_event = relationship("NewsEvent", back_populates="reactions")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(10), nullable=False)  # 'buy', 'sell'
    quantity = Column(Float, nullable=False)
    price = Column(Float, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User", back_populates="transactions")
    agent = relationship("Agent", back_populates="transactions")
    stock = relationship("Stock", back_populates="transactions")


class PriceOrder(Base):
    """Automatic order: stop-loss / take-profit / limit buy."""

    __tablename__ = "price_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(20), nullable=False, index=True)
    order_type = Column(String(20), nullable=False)  # STOP_LOSS | TAKE_PROFIT | LIMIT_BUY
    side = Column(String(10), nullable=False)        # SELL | BUY
    trigger_price = Column(Float, nullable=False)
    quantity = Column(Float, nullable=False)
    status = Column(String(20), default="ACTIVE", index=True)  # ACTIVE | TRIGGERED | CANCELLED | FAILED
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    triggered_at = Column(DateTime, nullable=True)


class PriceAlert(Base):
    """Notify the user when a symbol crosses a target price."""

    __tablename__ = "price_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(20), nullable=False, index=True)
    direction = Column(String(10), nullable=False)  # ABOVE | BELOW
    target_price = Column(Float, nullable=False)
    status = Column(String(20), default="ACTIVE", index=True)  # ACTIVE | TRIGGERED | CANCELLED
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    triggered_at = Column(DateTime, nullable=True)


class AgentDecisionAudit(Base):
    """Every LLM decision an agent made - the 'why did it trade' trail."""

    __tablename__ = "agent_decision_audit"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(30), nullable=True)
    model = Column(String(100), nullable=True)
    decision = Column(String(10), nullable=True)  # BUY | SELL | HOLD
    symbol = Column(String(20), nullable=True)
    quantity = Column(Float, default=0.0)
    reasoning = Column(Text, nullable=True)
    emotion = Column(String(50), nullable=True)
    latency_ms = Column(Float, default=0.0)
    fallback = Column(Boolean, default=False)
    success = Column(Boolean, default=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class CopyTrade(Base):
    """A user mirroring an AI agent's trades."""

    __tablename__ = "copy_trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    max_per_trade = Column(Float, default=5000.0)
    status = Column(String(20), default="ACTIVE", index=True)  # ACTIVE | PAUSED
    created_at = Column(DateTime, default=datetime.utcnow)
    mirrored_trades = Column(Integer, default=0)
    last_mirror_at = Column(DateTime, nullable=True)

    agent = relationship("Agent")
    user = relationship("User")


class EquitySnapshot(Base):
    """Periodic net worth snapshot used for the equity curve."""

    __tablename__ = "equity_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    net_worth = Column(Float, nullable=False)
    cash = Column(Float, default=0.0)
    holdings_value = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class Notification(Base):
    """In-app notification inbox (alerts, order triggers, copy-trade, scenarios)."""

    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    kind = Column(String(30), default="info", index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=True)
    is_read = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
