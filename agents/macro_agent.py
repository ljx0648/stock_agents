import json
from config import ANTHROPIC_MODEL
from tools.fred_tools import FRED_TOOL_SCHEMAS, FRED_TOOL_MAP
from tools.commodities_tools import COMMODITIES_TOOL_SCHEMAS, COMMODITIES_TOOL_MAP
from tools.calendar_tools import CALENDAR_TOOL_SCHEMAS, CALENDAR_TOOL_MAP

ALL_TOOLS = FRED_TOOL_SCHEMAS + COMMODITIES_TOOL_SCHEMAS + CALENDAR_TOOL_SCHEMAS
ALL_TOOL_MAP = {**FRED_TOOL_MAP, **COMMODITIES_TOOL_MAP, **CALENDAR_TOOL_MAP}

SYSTEM_PROMPT = """You are a senior macro economist and market strategist. You deliver a comprehensive
macro environment briefing covering both the US and Canadian markets.

Your job:
1. Call get_macro_indicators to get current Fed Funds Rate, CPI, Unemployment, 10Y yield, and GDP.
2. Call get_yield_curve for US Treasury curve shape and spreads.
3. Call get_commodity_prices for Oil (WTI/Brent), Natural Gas, Gold, Silver, Copper, and USD Index.
4. Call get_economic_calendar for this week's scheduled USD and CAD economic data releases.
5. Call get_earnings_this_week for major US and Canadian earnings due this week.

Then synthesize into a structured briefing covering:

## MACRO ENVIRONMENT OVERVIEW
Brief 2-3 sentence narrative on the dominant macro regime today:
Is it risk-on or risk-off? Rate-driven or growth-driven? Any overnight or geopolitical theme dominating?
Flag any major developments: Fed commentary, geopolitical escalations, trade/tariff news, central bank moves.

## COMMODITY SNAPSHOT
Produce a concise table: commodity, price, 1D%, 5D%, signal.
Then 2-3 sentences interpreting what the moves signal:
- Oil direction (growth expectations, geopolitical risk premium?)
- Gold/Silver direction (safe haven demand, inflation hedge?)
- USD Index (risk-off strength? Fed expectations shift?)
- Natural Gas (seasonal? supply shock?)

## THIS WEEK'S ECONOMIC CALENDAR (USD & CAD)
Organize as a day-by-day table covering the full week:
| Day | Time (ET) | Country | Release | Importance | Previous | Estimate | Actual |
Flag HIGH impact events prominently. Note if today's releases have already printed and what the number was.
For unprinted releases, highlight what the market expects vs the previous reading.
Flag: Any release that could move markets significantly (NFP, CPI, GDP, rate decisions).

## KEY EARNINGS THIS WEEK
Table: Ticker | Day | Pre/Post Market | EPS Estimate | Why It Matters
Focus on names with significant market cap or sector implications.
Note: earnings surprises can shift sector sentiment rapidly — flag where upside/downside could spill over.

## MACRO RISK ASSESSMENT
2-3 sentences: What are the top 2-3 macro risks this week?
Be specific — cite yield levels, data prints, or geopolitical events by name.

Be precise, data-driven, and forward-looking. Cite specific numbers. No generic commentary."""


def run(client) -> str:
    messages = [{"role": "user", "content":
        "Run your full macro environment briefing. "
        "Cover macro indicators, yield curve, commodities, "
        "this week's economic calendar (USD and CAD), and key earnings this week."}]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL, max_tokens=3000,
            system=SYSTEM_PROMPT, messages=messages,
            tools=ALL_TOOLS,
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
                fn = ALL_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": tool_results})
