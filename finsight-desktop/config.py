import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file from app root or parent directory
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
if not ENV_PATH.exists():
    ENV_PATH = BASE_DIR.parent / ".env"

load_dotenv(dotenv_path=ENV_PATH)

# Database configuration
DB_DIR = BASE_DIR / "database"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_DIR / "finsight.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}")

# Data / import folder
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
STOCKS_TEMPLATE_PATH = DATA_DIR / "stocks_template.csv"

# ---------------------------------------------------------------------------
# AI / LLM configuration
# ---------------------------------------------------------------------------
# Online providers are tried in this order, then the local (offline) Ollama
# model, then a built-in rule based fallback so the app never breaks.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")

LLM_PROVIDER_ORDER = [
    p.strip().lower()
    for p in os.getenv("LLM_PROVIDER_ORDER", "gemini,openai,claude,ollama").split(",")
    if p.strip()
]
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "1024"))

# ---------------------------------------------------------------------------
# Market data (real time) configuration
# ---------------------------------------------------------------------------
# MARKET_MODE: "live"  -> try Yahoo Finance live quotes first, fall back to the
#                         built-in simulator automatically when offline.
#              "sim"   -> always use the simulator (no network calls).
MARKET_MODE = os.getenv("MARKET_MODE", "live").strip().lower()
LIVE_REFRESH_SECONDS = float(os.getenv("LIVE_REFRESH_SECONDS", "20"))
LIVE_SYMBOL_LIMIT = int(os.getenv("LIVE_SYMBOL_LIMIT", "60"))
LIVE_CACHE_TTL_SECONDS = float(os.getenv("LIVE_CACHE_TTL_SECONDS", "10"))
LIVE_RETRY_EVERY_TICKS = int(os.getenv("LIVE_RETRY_EVERY_TICKS", "20"))

# Indian quotes arrive in INR; they are converted to USD on ingest so that the
# single cash balance / portfolio maths stays consistent.
USD_INR_RATE = float(os.getenv("USD_INR_RATE", "88.0"))

# ---------------------------------------------------------------------------
# Application settings
# ---------------------------------------------------------------------------
APP_NAME = "FinSight Desktop"
APP_VERSION = "2.1.0"
DEFAULT_USER_BALANCE = 100000.0
DEFAULT_AGENT_BALANCE = 100000.0
SIMULATION_INTERVAL_MS = int(os.getenv("SIMULATION_INTERVAL_MS", "3000"))  # 3 seconds per tick

# ------------------------------ Risk limits --------------------------------
# Maximum share of net worth a single stock may hold before buys are blocked
MAX_STOCK_WEIGHT = float(os.getenv("MAX_STOCK_WEIGHT", "0.25"))
