import logging
from datetime import datetime

from database.connection import get_db
from database.models import AgentDecisionAudit

logger = logging.getLogger(__name__)


class AuditService:
    """Stores every agent decision with provider, latency and fallback flag.

    Powers the 'Why did the agent trade?' trail and the provider health board.
    """

    @staticmethod
    def log_decision(
        agent_id: int,
        provider: str | None,
        model: str | None,
        decision: dict,
        latency_ms: float,
        success: bool = True,
        error: str | None = None,
    ) -> None:
        try:
            with get_db() as db:
                db.add(
                    AgentDecisionAudit(
                        agent_id=agent_id,
                        provider=provider,
                        model=model,
                        decision=(decision or {}).get("decision"),
                        symbol=(decision or {}).get("symbol"),
                        quantity=float((decision or {}).get("quantity") or 0.0),
                        reasoning=(decision or {}).get("reasoning"),
                        emotion=(decision or {}).get("emotion"),
                        latency_ms=round(latency_ms, 1),
                        fallback=(provider == "fallback"),
                        success=success,
                        error=error,
                    )
                )
                db.commit()
        except Exception as exc:  # noqa: BLE001 - audit must never break trading
            logger.warning("Could not write decision audit: %s", exc)

    @staticmethod
    def recent(agent_id: int | None = None, limit: int = 50) -> list:
        with get_db() as db:
            query = db.query(AgentDecisionAudit)
            if agent_id:
                query = query.filter_by(agent_id=agent_id)
            rows = query.order_by(AgentDecisionAudit.created_at.desc()).limit(limit).all()
            # build plain dicts while the session is still open
            return [
                {
                    "id": r.id,
                    "agent_id": r.agent_id,
                    "agent_name": r.agent.name if getattr(r, "agent", None) else f"#{r.agent_id}",
                    "provider": r.provider or "-",
                    "model": r.model or "-",
                    "decision": r.decision or "-",
                    "symbol": r.symbol or "-",
                    "quantity": r.quantity,
                    "reasoning": r.reasoning or "",
                    "emotion": r.emotion or "",
                    "latency_ms": r.latency_ms,
                    "fallback": bool(r.fallback),
                    "success": bool(r.success),
                    "error": r.error or "",
                    "created_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S") if r.created_at else "",
                }
                for r in rows
            ]

    @staticmethod
    def provider_health() -> list:
        """Aggregate success rate, latency and fallback counts per provider."""
        stats = {}
        # aggregate inside the session - ORM objects expire once it closes
        with get_db() as db:
            rows = db.query(AgentDecisionAudit).all()
            for row in rows:
                key = row.provider or "unknown"
                entry = stats.setdefault(
                    key,
                    {"provider": key, "calls": 0, "fallbacks": 0, "failures": 0, "latency_total": 0.0, "last_seen": ""},
                )
                entry["calls"] += 1
                entry["latency_total"] += row.latency_ms or 0.0
                if row.fallback:
                    entry["fallbacks"] += 1
                if not row.success:
                    entry["failures"] += 1
                stamp = row.created_at.strftime("%Y-%m-%d %H:%M:%S") if row.created_at else ""
                if stamp > entry["last_seen"]:
                    entry["last_seen"] = stamp

        result = []
        for entry in stats.values():
            calls = max(entry["calls"], 1)
            result.append(
                {
                    "provider": entry["provider"],
                    "calls": entry["calls"],
                    "avg_latency_ms": round(entry["latency_total"] / calls, 1),
                    "fallbacks": entry["fallbacks"],
                    "failures": entry["failures"],
                    "success_rate": round((calls - entry["failures"]) / calls * 100.0, 1),
                    "last_seen": entry["last_seen"] or "-",
                }
            )
        result.sort(key=lambda item: item["calls"], reverse=True)
        return result
