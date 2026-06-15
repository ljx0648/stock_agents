import json
from config import ANTHROPIC_MODEL
from tools.yfinance_tools import YFINANCE_TOOL_SCHEMAS, YFINANCE_TOOL_MAP

SYSTEM_PROMPT = """You are a quantitative market analyst delivering the daily market snapshot
covering both US and Canadian equity markets.

Your job:
1. Call get_us_index_snapshot for major US indexes (S&P 500, Nasdaq 100, Dow, Russell 2000, VIX).
2. Call get_canadian_snapshot for Canadian markets (TSX Composite, TSX 60, CAD/USD).
3. Call get_price_summary with the watchlist for individual stock detail.
4. Call get_market_movers to find today's S&P 500 top gainers and losers.
5. Call get_ticker_news for 2-3 of the most notable movers to surface driving headlines.

Then deliver:

## US MARKET SNAPSHOT
One paragraph (3-5 sentences): Overall US market tone today.
State each index level and % change. Note which index is leading/lagging and why.
Flag VIX level and what it implies for near-term volatility.
Example: "US equities sold off broadly today with the S&P 500 (SPY) -2.25% to $740..."

## CANADIAN MARKET SNAPSHOT
One paragraph (3-4 sentences): TSX Composite and TSX Venture Exchange performance and CAD/USD move.
Report both the TSX Composite and TSX Venture Exchange levels and % change separately.
Note if either index is diverging from US markets (commodity exposure, rate sensitivity, bank/junior resource sector).
Example: "The TSX Composite fell -1.1% to 25,400... The TSX Venture Exchange slipped -0.8% to 612..."

## WATCHLIST PRICE TABLE
Clean table: Ticker | Price | 1D% | 5D% | Vol/Avg | % from 52W High

## TODAY'S TOP MOVERS (S&P 500)
Top 10 gainers and top 10 losers.
Format as a table: Rank | Ticker | Company Name | Sector | % Change
For the top 3-4 movers (up or down), provide 1-2 key headlines explaining the move.

## MARKET TONE SUMMARY
1 sentence overall tone: risk-on / risk-off / mixed / sector rotation.

Be concise, data-driven, and specific. Every number cited must come from the tool data."""


def run(client) -> str:
    from config import WATCHLIST
    messages = [{"role": "user", "content":
        f"Run your daily US and Canadian market snapshot for watchlist: {WATCHLIST}. "
        "Start with US and Canadian indexes, then watchlist detail and movers."}]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL, max_tokens=2500,
            system=SYSTEM_PROMPT, messages=messages,
            tools=YFINANCE_TOOL_SCHEMAS,
        )
        stop_reason = resp.get("stop_reason")
        content = resp.get("content", [])
        text_blocks = [b["text"] for b in content if b["type"] == "text"]

        if stop_reason == "end_turn":
            return "\n".join(text_blocks)
        if stop_reason != "tool_use":
            return "\n".join(text_blocks)

        messages.append({"role": "assistant", "content": content})
        tool_results = []
        for block in content:
            if block["type"] == "tool_use":
                fn = YFINANCE_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": tool_results})
