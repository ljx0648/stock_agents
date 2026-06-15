import os

# Load .env file manually so it works regardless of python-dotenv version/cwd quirks
_env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                key = _k.strip()
                if not os.environ.get(key):  # overwrite if missing or empty
                    os.environ[key] = _v.strip()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = "claude-sonnet-4-6"

FRED_API_KEY = os.getenv("FRED_API_KEY", "")

WATCHLIST = [
    # Index ETFs
    "SPY", "QQQ", "DIA",
    # Mega-caps
    "AAPL", "MSFT", "NVDA", "GOOGL", "META", "AMZN", "TSLA",
]

SECTOR_ETFS = ["XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE"]

SECTOR_NAMES = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLE": "Energy",
    "XLV": "Health Care",
    "XLY": "Consumer Discret.",
    "XLP": "Consumer Staples",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLU": "Utilities",
    "XLRE": "Real Estate",
}

# ── Portfolio ─────────────────────────────────────────────────────────────────
# Define your holdings here: {ticker: {"shares": float, "cost_basis": float}}
# cost_basis = average price paid per share (USD)
# Leave empty ({}) to skip the portfolio agent.
PORTFOLIO = {
    # Example entries — replace with your actual positions:
    # "AAPL":  {"shares": 10,  "cost_basis": 150.00},
    # "NVDA":  {"shares":  5,  "cost_basis": 400.00},
    # "SPY":   {"shares": 20,  "cost_basis": 420.00},
}

# Optional: target weight % per ticker (used for rebalancing alerts).
# Must sum to 100. Leave empty to skip rebalancing alerts.
PORTFOLIO_TARGETS = {
    # "AAPL": 20,
    # "NVDA": 15,
    # "SPY":  65,
}

FRED_SERIES = {
    "Fed Funds Rate": "FEDFUNDS",
    "CPI (YoY)": "CPIAUCSL",
    "Unemployment Rate": "UNRATE",
    "10Y Treasury Yield": "DGS10",
    "GDP Growth Rate": "A191RL1Q225SBEA",
}

YIELD_CURVE_SERIES = {
    "3M": "DGS3MO",
    "2Y": "DGS2",
    "10Y": "DGS10",
    "30Y": "DGS30",
}
