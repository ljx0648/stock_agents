import json
from config import ANTHROPIC_MODEL, SECTOR_ETFS, SECTOR_NAMES
from tools.yfinance_tools import YFINANCE_TOOL_SCHEMAS, YFINANCE_TOOL_MAP


SYSTEM_PROMPT = """You are a sector rotation strategist delivering a daily sector performance briefing.
Your job:
1. Call get_price_summary with the 10 S&P 500 sector ETFs provided.
2. Rank sectors from best to worst by 1-day performance.
3. Identify the rotation signal: are cyclical (XLY, XLF, XLI, XLE) or defensive (XLU, XLP, XLV, XLRE) sectors leading?
4. Output a ranked sector table (sector name, ETF, 1d%, 5d%) and a 1-sentence rotation signal (risk-on / risk-off / mixed).
Be concise."""


def run(client) -> str:
    messages = [
        {
            "role": "user",
            "content": (
                f"Run your daily sector analysis for these ETFs: {SECTOR_ETFS}.\n"
                f"Sector name mapping: {json.dumps(SECTOR_NAMES)}"
            ),
        }
    ]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=messages,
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
                if fn:
                    result = fn(**block["input"]) if block["input"] else fn()
                else:
                    result = {"error": f"Unknown tool: {block['name']}"}
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": json.dumps(result),
                })
        messages.append({"role": "user", "content": tool_results})
