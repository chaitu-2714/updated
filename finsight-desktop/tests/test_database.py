import os
import sys
import pytest
from pathlib import Path

# Ensure desktop root directory is on python path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.connection import get_db, init_db
from database.models import User, Stock, StockHistory, Agent, Loan, NewsEvent, AgentLog, Transaction

def test_database_initialization():
    """Verify tables creation and schema."""
    init_db()
    with get_db() as db:
        # Create test stock
        stock = Stock(
            symbol="TEST",
            name="Test Corp",
            sector="Tech",
            price=100.0,
            volatility=0.02
        )
        db.add(stock)
        db.commit()

        queried = db.query(Stock).filter_by(symbol="TEST").first()
        assert queried is not None
        assert queried.price == 100.0

        # Clean up
        db.delete(queried)
        db.commit()
