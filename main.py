import os
import sys
import io
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import ANTHROPIC_API_KEY
from anthropic_client import AnthropicClient
import agents.market_agent       as market_agent
import agents.macro_agent        as macro_agent
import agents.sector_agent       as sector_agent
import agents.technical_agent    as technical_agent
import agents.options_agent      as options_agent
import agents.fundamentals_agent as fundamentals_agent
import agents.sentiment_agent    as sentiment_agent
import agents.portfolio_agent    as portfolio_agent
import agents.risk_agent         as risk_agent
import agents.report_agent       as report_agent

console = Console(highlight=False)

AGENTS = [
    ("Market Agent",       "Equity Price Action & Movers",                "cyan",           market_agent),
    ("Macro Agent",        "Economic Indicators & Yield Curve",            "yellow",         macro_agent),
    ("Sector Agent",       "Sector Rotation Analysis",                     "green",          sector_agent),
    ("Technical Agent",    "RSI / MACD / MA / Bollinger Bands",            "blue",           technical_agent),
    ("Options Agent",      "Put/Call Ratio, IV, Unusual Activity",         "bright_magenta", options_agent),
    ("Fundamentals Agent", "Valuations, Earnings, Insider Activity",       "bright_cyan",    fundamentals_agent),
    ("Sentiment Agent",    "Fear & Greed, Short Interest, Analysts, News", "bright_yellow",  sentiment_agent),
    ("Risk Agent",         "VaR, Sharpe, Sortino, Drawdown, Correlation",  "bright_red",     risk_agent),
]

AGENT_KEYS = {
    "market":       "Market Agent",
    "macro":        "Macro Agent",
    "sector":       "Sector Agent",
    "technical":    "Technical Agent",
    "options":      "Options Agent",
    "fundamentals": "Fundamentals Agent",
    "sentiment":    "Sentiment Agent",
    "risk":         "Risk Agent",
    "portfolio":    "Portfolio Agent",
}


def market_freshness_warning():
    now = datetime.now()
    weekday = now.weekday()
    hour = now.hour
    if weekday >= 5:
        day_name = "Saturday" if weekday == 5 else "Sunday"
        return "Warning: Markets closed (" + day_name + ") -- data reflects Friday's close."
    if hour < 9 or (hour == 9 and now.minute < 30):
        return "Warning: Pre-market (" + now.strftime('%H:%M') + ") -- price data may not reflect today's open yet."
    if hour >= 16:
        return "Warning: After-hours (" + now.strftime('%H:%M') + ") -- data reflects today's close."
    return None


def print_header():
    today = datetime.now().strftime("%A, %B %d, %Y")
    console.print()
    console.print(Rule("[bold cyan]Daily Market Intelligence Brief -- " + today + "[/bold cyan]"))
    console.print("[dim]  8 specialist agents (parallel) + 1 portfolio agent + 1 synthesizer[/dim]")
    warning = market_freshness_warning()
    if warning:
        console.print("[bold yellow]  " + warning + "[/bold yellow]")
    console.print()


def print_section(title, content, border_style="blue"):
    console.print(Panel(content, title="[bold]" + title + "[/bold]",
                        border_style=border_style, padding=(1, 2)))
    console.print()


def save_report(results, final_report, output_dir=None):
    if output_dir is None:
        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    filepath = os.path.join(output_dir, "brief_" + timestamp + ".md")
    lines = ["# Daily Market Intelligence Brief", "**" + datetime.now().strftime('%A, %B %d, %Y %H:%M') + "**", ""]
    for name, subtitle, _, _ in AGENTS:
        lines += ["## " + name + " -- " + subtitle, "", results.get(name, "No output."), ""]
    if "Risk Agent" in results:
        lines += ["## Risk Agent -- VaR, Sharpe, Sortino, Drawdown, Correlation", "", results["Risk Agent"], ""]
    if "Portfolio Agent" in results:
        lines += ["## Portfolio Agent -- P&L, Exposure & Rebalancing", "", results["Portfolio Agent"], ""]
    lines += ["## Final Daily Brief -- Portfolio Manager Summary", "", final_report, ""]
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return filepath


def run_agent(name, agent, client):
    try:
        return name, agent.run(client)
    except Exception as e:
        return name, "[Agent error: " + str(e) + "]"


def main():
    parser = argparse.ArgumentParser(
        description="Stock AI Assistant Team",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Available agents: " + ", ".join(AGENT_KEYS.keys()),
    )
    parser.add_argument("--save", action="store_true", help="Save brief to outputs/ as markdown")
    parser.add_argument("--agent", metavar="NAME", help="Run a single agent only")
    args = parser.parse_args()

    api_key = ANTHROPIC_API_KEY or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[bold red]Error:[/bold red] ANTHROPIC_API_KEY not set.")
        sys.exit(1)

    if args.agent and args.agent.lower() not in AGENT_KEYS:
        console.print("[bold red]Unknown agent:[/bold red] '" + args.agent + "'. Choose from: " + ", ".join(AGENT_KEYS.keys()))
        sys.exit(1)

    client = AnthropicClient(api_key=api_key)
    print_header()

    # Single-agent mode
    if args.agent:
        key = args.agent.lower()
        if key == "portfolio":
            console.print("[green]>> Running Portfolio Agent only...[/green]")
            _, result = run_agent("Portfolio Agent", portfolio_agent, client)
            print_section("Portfolio Agent - P&L, Exposure & Rebalancing", result, "green")
            if args.save:
                saved_path = save_report({"Portfolio Agent": result}, result)
                console.print("[dim]Saved to: " + saved_path + "[/dim]")
        else:
            target_name = AGENT_KEYS[key]
            name, subtitle, color, agent = next(a for a in AGENTS if a[0] == target_name)
            console.print("[" + color + "]>> Running " + name + " only...[/" + color + "]")
            _, result = run_agent(name, agent, client)
            print_section(name + " - " + subtitle, result, color)
            if args.save:
                saved_path = save_report({name: result}, result)
                console.print("[dim]Saved to: " + saved_path + "[/dim]")
        console.print(Rule("[dim]Done[/dim]"))
        return

    # Full brief mode
    for name, _, color, _ in AGENTS:
        console.print("[" + color + "]>> Starting " + name + "...[/" + color + "]")
    console.print()

    results = {}
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {
            executor.submit(run_agent, name, agent, client): (name, subtitle, color)
            for name, subtitle, color, agent in AGENTS
        }
        for future in as_completed(futures):
            name, subtitle, color = futures[future]
            agent_name, result = future.result()
            results[agent_name] = result
            console.print("[" + color + "]+ " + agent_name + " done[/" + color + "]")

    console.print()

    for name, subtitle, color, _ in AGENTS:
        print_section(name + " - " + subtitle, results[name], color)

    console.print("[green]>> Running Portfolio Agent...[/green]")
    _, portfolio_result = run_agent("Portfolio Agent", portfolio_agent, client)
    results["Portfolio Agent"] = portfolio_result
    print_section("Portfolio Agent - P&L, Exposure & Rebalancing", portfolio_result, "green")

    console.print("[magenta]>> Running Report Agent - synthesizing all inputs...[/magenta]")
    final_report = report_agent.run(
        client,
        market       = results["Market Agent"],
        macro        = results["Macro Agent"],
        sector       = results["Sector Agent"],
        technical    = results["Technical Agent"],
        options      = results["Options Agent"],
        fundamentals = results["Fundamentals Agent"],
        sentiment    = results["Sentiment Agent"],
        risk         = results["Risk Agent"],
        portfolio    = results["Portfolio Agent"],
    )
    print_section("Final Daily Brief - Portfolio Manager Summary", final_report, "magenta")

    if args.save:
        saved_path = save_report(results, final_report)
        console.print("[dim]Brief saved to: " + saved_path + "[/dim]")
        console.print()

    console.print(Rule("[dim]End of Daily Brief[/dim]"))
    console.print()


if __name__ == "__main__":
    main()
