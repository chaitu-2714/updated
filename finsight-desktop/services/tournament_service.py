import logging
from datetime import datetime

from config import DEFAULT_AGENT_BALANCE
from database.connection import get_db
from database.models import Agent, AgentLog, Transaction

logger = logging.getLogger(__name__)


class TournamentService:
    """Weekly agent tournament: standings, return % and badges."""

    @staticmethod
    def season_key() -> str:
        now = datetime.utcnow()
        iso = now.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"

    @staticmethod
    def _max_drawdown(values: list) -> float:
        peak = None
        worst = 0.0
        for value in values:
            peak = value if peak is None else max(peak, value)
            if peak and peak > 0:
                worst = max(worst, (peak - value) / peak * 100.0)
        return round(worst, 2)

    @staticmethod
    def standings() -> dict:
        with get_db() as db:
            agents = db.query(Agent).all()
            rows = []
            for agent in agents:
                portfolio_value = sum(
                    item.quantity * (item.stock.price if item.stock else 0.0) for item in agent.portfolio_items
                )
                net_worth = agent.balance + portfolio_value
                start = DEFAULT_AGENT_BALANCE or 1.0
                return_pct = (net_worth - start) / start * 100.0
                trades = db.query(Transaction).filter_by(agent_id=agent.id).count()
                snapshots = [
                    log.net_worth_snapshot
                    for log in db.query(AgentLog)
                    .filter_by(agent_id=agent.id)
                    .order_by(AgentLog.created_at.asc())
                    .limit(200)
                    .all()
                    if log.net_worth_snapshot
                ]
                drawdown = TournamentService._max_drawdown(snapshots) if snapshots else 0.0
                risk_adjusted = return_pct / (drawdown + 1.0) if drawdown >= 0 else return_pct
                rows.append(
                    {
                        "agent_id": agent.id,
                        "name": agent.name,
                        "model": agent.model,
                        "style": agent.style or "balanced",
                        "net_worth": round(net_worth, 2),
                        "return_pct": round(return_pct, 2),
                        "trades": trades,
                        "max_drawdown": drawdown,
                        "risk_adjusted": round(risk_adjusted, 2),
                        "badges": [],
                    }
                )

        if not rows:
            return {"season": TournamentService.season_key(), "standings": [], "summary": "No agents yet."}

        best_return = max(rows, key=lambda r: r["return_pct"])
        most_active = max(rows, key=lambda r: r["trades"])
        best_risk = max(rows, key=lambda r: r["risk_adjusted"])

        best_return["badges"].append("🏆 Season Leader")
        if most_active["agent_id"] != best_return["agent_id"]:
            most_active["badges"].append("⚡ Most Active")
        else:
            best_return["badges"].append("⚡ Most Active")
        if best_risk["agent_id"] not in (best_return["agent_id"], most_active["agent_id"]):
            best_risk["badges"].append("🛡 Best Risk-Adjusted")
        elif not best_return["badges"] or "🛡 Best Risk-Adjusted" not in best_return["badges"]:
            best_risk["badges"].append("🛡 Best Risk-Adjusted")

        rows.sort(key=lambda r: r["return_pct"], reverse=True)
        for index, row in enumerate(rows, start=1):
            row["rank"] = index

        leader = rows[0]
        return {
            "season": TournamentService.season_key(),
            "standings": rows,
            "summary": (
                f"{leader['name']} leads {TournamentService.season_key()} with "
                f"{leader['return_pct']:+.2f}% return over {leader['trades']} trades."
            ),
        }
