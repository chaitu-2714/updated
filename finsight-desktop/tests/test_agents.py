import sys
import time
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.seed import seed_database
from services.agent_service import AgentService

def test_agent_creation_loans_and_leaderboard():
    """Verify AI Agent CRUD, tiered interest rate loans, and leaderboard sorting."""
    seed_database()

    # Create Agent with unique name
    agent_name = f"Buffett Bot {int(time.time())}"
    res = AgentService.create_agent(agent_name, "Aggressive Value", "gemini-2.5-pro")
    assert res["status"] == "success"
    agent_id = res["data"]["id"]

    # Apply for Tier 1 Loan (< $10,000 => 8%)
    l1 = AgentService.take_loan(agent_id, 5000.0)
    assert l1["status"] == "success"
    assert l1["repayment_amount"] == 5000.0 * 1.08

    # Apply for Tier 2 Loan (< $50,000 => 6%)
    l2 = AgentService.take_loan(agent_id, 20000.0)
    assert l2["status"] == "success"
    assert l2["repayment_amount"] == 20000.0 * 1.06

    # Verify Leaderboard
    leaderboard = AgentService.get_leaderboard()
    assert len(leaderboard) > 0
    # Check sorted descending
    net_worths = [item["net_worth"] for item in leaderboard]
    assert net_worths == sorted(net_worths, reverse=True)
