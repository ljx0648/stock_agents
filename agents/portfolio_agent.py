import json
from config import ANTHROPIC_MODEL, PORTFOLIO, PORTFOLIO_TARGETS
from tools.portfolio_tools import PORTFOLIO_TOOL_SCHEMAS, PORTFOLIO_TOOL_MAP

SYSTEM_PROMPT = """You are a portfolio manager assistant. You track a personal investment portfolio
and assess its health across four dimensions: P&L, risk exposure, rebalancing needs, and signal flags.

Your job:
1. Call get_portfolio_pnl to get current prices, unrealized gains/losses, and day change for every position.
2. Call get_portfolio_exposure to compute position and sector weights, and identify concentration risks.
3. Call get_rebalancing_alerts to find positions that have drifted from their targets (if targets are set).
4. Synthesize into a portfolio health report:

   **Portfolio Summary**: Total value, total unrealized P&L ($/%),  day change ($).
   **Top Performers / Laggards**: Best and worst positions by % return.
   **Concentration Risks**: Any single-name >20% or sector >40% — flag and explain the risk.
   **Rebalancing Alerts**: Which positions to trim or add, with approximate dollar amounts.
   **Position Signal Flags**: For each holding, note whether it's a winner/flat/loser and any concern.

If PORTFOLIO is empty, clearly state that no positions are defined and explain how to add them
(edit PORTFOLIO in config.py with ticker, shares, and cost_basis).

Be concise but complete. This report feeds the final portfolio manager synthesis."""


def run(client, agent_signals: dict = None) -> str:
    """
    agent_signals: optional dict of {ticker: signal_summary} from other agents
    (e.g. technical, sentiment) to enrich the position-level commentary.
    """
    if not PORTFOLIO:
        return (
            "No portfolio positions defined.\n\n"
            "To enable portfolio tracking, edit `PORTFOLIO` in config.py:\n"
            "```python\n"
            "PORTFOLIO = {\n"
            '    "AAPL": {"shares": 10, "cost_basis": 150.00},\n'
            '    "NVDA": {"shares":  5, "cost_basis": 400.00},\n'
            "}\n"
            "```\n"
            "Optionally set `PORTFOLIO_TARGETS` for rebalancing alerts."
        )

    user_content = "Run a full portfolio health analysis."
    if agent_signals:
        signal_lines = "\n".join(f"- {k}: {v}" for k, v in agent_signals.items())
        user_content += f"\n\nAgent signals for portfolio holdings:\n{signal_lines}"

    messages = [{"role": "user", "content": user_content}]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL, max_tokens=2048,
            system=SYSTEM_PROMPT, messages=messages,
            tools=PORTFOLIO_TOOL_SCHEMAS,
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
                fn = PORTFOLIO_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": tool_results})
