import json
from config import ANTHROPIC_MODEL, WATCHLIST
from tools.fundamentals_tools import FUNDAMENTALS_TOOL_SCHEMAS, FUNDAMENTALS_TOOL_MAP

SYSTEM_PROMPT = """You are a fundamental equity analyst. You assess whether stocks are cheap or expensive
and whether business momentum is accelerating or decelerating.

Your job:
1. Call get_valuation_ratios for the full watchlist to get P/E, PEG, P/S, growth rates, and margins.
2. Call get_earnings_calendar to find upcoming earnings dates and historical surprise rates.
3. Call get_insider_activity to check recent buying/selling by insiders.
4. Summarize:
   - A valuation comparison table: flag names that look expensive (PEG>2, P/E>40) vs cheap relative to growth
   - Any earnings events in the next 30 days with expected EPS and historical beat rate
   - Notable insider transactions (large buys or mass selling are most significant)
   - 1-sentence fundamental health verdict per ticker: STRONG / FAIR / WEAK / EXPENSIVE

Be rigorous. Growth justifies higher multiples — always compare P/E to growth rate (PEG)."""

def run(client) -> str:
    messages = [{
        "role": "user",
        "content": f"Run your daily fundamental analysis for this watchlist: {WATCHLIST}."
    }]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL, max_tokens=2048,
            system=SYSTEM_PROMPT, messages=messages,
            tools=FUNDAMENTALS_TOOL_SCHEMAS,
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
                fn = FUNDAMENTALS_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": tool_results})
