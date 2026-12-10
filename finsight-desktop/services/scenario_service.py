import logging

from database.connection import get_db
from database.models import Stock, StockHistory
from services.agent_orchestrator import AgentOrchestrator
from services.notification_service import NotificationService

logger = logging.getLogger(__name__)

SCENARIOS = {
    "market_crash": {
        "label": "Market crash (-20% broad, -30% tech)",
        "sectors": {"Technology": 0.70, "Finance": 0.78, "Consumer": 0.82, "Automotive": 0.75},
        "default": 0.80,
        "headline": "Global sell-off: markets crash on growth fears",
        "content": (
            "Equity markets fell sharply in a broad risk-off move. Technology names led the decline "
            "as investors cut exposure to high-multiple stocks; defensive sectors held up slightly better."
        ),
    },
    "rate_cut_rally": {
        "label": "Rate cut rally (banks & growth up)",
        "sectors": {"Finance": 1.10, "Technology": 1.08, "Automotive": 1.05, "Consumer": 1.03},
        "default": 1.02,
        "headline": "Central bank surprises with a 50 bps rate cut",
        "content": (
            "The central bank cut policy rates by 50 bps, citing cooling inflation. Rate sensitive sectors "
            "such as banks, autos and growth technology rallied on expectations of cheaper credit."
        ),
    },
    "inflation_spike": {
        "label": "Inflation spike (energy up, consumer down)",
        "sectors": {"Energy": 1.12, "Consumer": 0.90, "Technology": 0.95, "Healthcare": 1.02},
        "default": 0.97,
        "headline": "Inflation surprise: crude and food prices spike",
        "content": (
            "Headline inflation came in well above expectations as crude oil and food prices surged. "
            "Energy producers gained while consumer facing companies saw margin pressure."
        ),
    },
    "tech_boom": {
        "label": "Tech boom (AI rally)",
        "sectors": {"Technology": 1.18, "Media": 1.08, "Finance": 1.03},
        "default": 1.0,
        "headline": "AI spending boom lifts technology stocks",
        "content": (
            "A wave of large AI infrastructure orders lifted the technology sector. Analysts raised earnings "
            "estimates across semiconductors and software, while the rest of the market was broadly flat."
        ),
    },
}


class ScenarioService:
    """Stress-test the market: shock prices by sector, then let the agents react."""

    @staticmethod
    def list_scenarios() -> list:
        return [{"key": key, "label": value["label"]} for key, value in SCENARIOS.items()]

    @staticmethod
    def run(key: str) -> dict:
        scenario = SCENARIOS.get(key)
        if not scenario:
            return {"status": "fail", "message": f"Unknown scenario '{key}'."}

        moved = []
        with get_db() as db:
            stocks = db.query(Stock).all()
            for stock in stocks:
                multiplier = scenario["sectors"].get(stock.sector, scenario["default"])
                if multiplier == 1.0:
                    continue
                old_price = stock.price
                stock.price = round(max(0.01, old_price * multiplier), 2)
                db.add(
                    StockHistory(
                        stock_id=stock.id,
                        price=stock.price,
                        volume=0.0,
                    )
                )
                moved.append(
                    {
                        "symbol": stock.symbol,
                        "sector": stock.sector,
                        "old_price": round(old_price, 2),
                        "new_price": stock.price,
                        "change_pct": round((stock.price - old_price) / old_price * 100.0, 2) if old_price else 0.0,
                    }
                )
            db.commit()

        agents_result = AgentOrchestrator.trigger_news_event(scenario["headline"], scenario["content"])

        NotificationService.push(
            "scenario",
            f"Stress test run: {scenario['label']}",
            f"{len(moved)} stocks were repriced and all AI agents were triggered.",
        )

        return {
            "status": "success",
            "scenario": key,
            "label": scenario["label"],
            "headline": scenario["headline"],
            "moved_count": len(moved),
            "moves": sorted(moved, key=lambda item: item["change_pct"])[:10],
            "agents": agents_result,
            "message": (
                f"{scenario['label']}: {len(moved)} stocks repriced and all AI agents were triggered. "
                f"{agents_result.get('message', '')}"
            ),
        }
