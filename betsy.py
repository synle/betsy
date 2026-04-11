#!/usr/bin/env python3
"""
Betsy - AI-Powered Polymarket Betting Assistant

Usage:
    python betsy.py browse              Browse trending markets
    python betsy.py search <query>      Search for markets
    python betsy.py analyze <slug>      AI analysis of a market
    python betsy.py price <token_id>    Get current pricing
    python betsy.py book <token_id>     View order book
    python betsy.py bet <token_id>      Place a bet (with AI guidance)
    python betsy.py positions           View your positions
    python betsy.py portfolio           AI portfolio analysis
    python betsy.py cancel <order_id>   Cancel an order
    python betsy.py cancel-all          Cancel all orders
"""

import sys
import json

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

from config import Config
from polymarket_client import PolymarketClient
from ai_analyzer import AIAnalyzer

console = Console()
config = Config()
pm = PolymarketClient(config)
ai = AIAnalyzer(config)


# =============================================================================
# Helpers
# =============================================================================


def parse_prices(market: dict) -> tuple[float | None, float | None]:
    """Extract Yes/No prices from a market dict."""
    raw = market.get("outcomePrices", "")
    if not raw:
        return None, None
    try:
        if isinstance(raw, str):
            prices = json.loads(raw)
        else:
            prices = raw
        yes_price = float(prices[0]) if len(prices) > 0 else None
        no_price = float(prices[1]) if len(prices) > 1 else None
        return yes_price, no_price
    except (json.JSONDecodeError, IndexError, TypeError, ValueError):
        return None, None


def parse_token_ids(market: dict) -> tuple[str | None, str | None]:
    """Extract Yes/No token IDs from a market dict."""
    raw = market.get("clobTokenIds", "")
    if not raw:
        return None, None
    try:
        if isinstance(raw, str):
            ids = json.loads(raw)
        else:
            ids = raw
        return (
            ids[0] if len(ids) > 0 else None,
            ids[1] if len(ids) > 1 else None,
        )
    except (json.JSONDecodeError, IndexError, TypeError):
        return None, None


def format_price(p: float | None) -> str:
    if p is None:
        return "N/A"
    return f"${p:.2f} ({p * 100:.0f}%)"


def confidence_color(score: int) -> str:
    if score >= 80:
        return "green"
    if score >= 60:
        return "yellow"
    return "red"


# =============================================================================
# Commands
# =============================================================================


def cmd_browse(args: list[str]):
    """Browse trending markets."""
    limit = int(args[0]) if args else 20
    console.print("\n[bold]Trending Markets on Polymarket[/bold]\n")

    markets = pm.get_active_markets(limit=limit)
    table = Table(box=box.ROUNDED, show_lines=True, expand=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Question", style="bold", ratio=3, no_wrap=False)
    table.add_column("Yes", justify="center", width=14)
    table.add_column("No", justify="center", width=14)
    table.add_column("24h Vol", justify="right", width=12)
    table.add_column("Slug", style="dim", ratio=2, no_wrap=True)

    for i, m in enumerate(markets, 1):
        yes_p, no_p = parse_prices(m)
        vol24 = float(m.get("volume24hr", 0) or 0)
        table.add_row(
            str(i),
            m.get("question", "?"),
            format_price(yes_p),
            format_price(no_p),
            f"${vol24:,.0f}",
            m.get("slug", ""),
        )

    console.print(table)
    console.print(
        "\n[dim]Use 'python betsy.py analyze <slug>' to get AI analysis[/dim]\n"
    )


def cmd_search(args: list[str]):
    """Search for markets."""
    if not args:
        console.print("[red]Usage: python betsy.py search <query>[/red]")
        return

    query = " ".join(args)
    console.print(f"\n[bold]Searching for:[/bold] {query}\n")

    results = pm.search_markets(query)

    if not results:
        console.print("[yellow]No markets found.[/yellow]")
        return

    table = Table(box=box.ROUNDED, show_lines=True, expand=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Question", style="bold", ratio=3, no_wrap=False)
    table.add_column("Yes", justify="center", width=14)
    table.add_column("No", justify="center", width=14)
    table.add_column("Volume", justify="right", width=12)
    table.add_column("Slug", style="dim", ratio=2, no_wrap=True)

    for i, m in enumerate(results[:20], 1):
        yes_p, no_p = parse_prices(m)
        vol = float(m.get("volume", 0) or 0)
        table.add_row(
            str(i),
            m.get("question", "?"),
            format_price(yes_p),
            format_price(no_p),
            f"${vol:,.0f}",
            m.get("slug", ""),
        )

    console.print(table)


def cmd_analyze(args: list[str]):
    """AI analysis of a market by slug."""
    if not args:
        console.print("[red]Usage: python betsy.py analyze <slug>[/red]")
        return

    slug = args[0]
    console.print(f"\n[bold]Analyzing market:[/bold] {slug}\n")

    with console.status("Fetching market data..."):
        market = pm.get_market_by_slug(slug)

    if not market:
        console.print(f"[red]Market not found: {slug}[/red]")
        return

    # Get token IDs for pricing data
    yes_id, no_id = parse_token_ids(market)
    orderbook = None
    price_history = None

    if yes_id:
        with console.status("Fetching order book & history..."):
            try:
                orderbook = pm.get_orderbook(yes_id)
            except Exception:
                pass
            try:
                price_history = pm.get_price_history(yes_id, fidelity="1h")
            except Exception:
                pass

    # Show market info
    yes_p, no_p = parse_prices(market)
    info = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    info.add_column("Field", style="bold")
    info.add_column("Value")
    info.add_row("Question", market.get("question", "?"))
    info.add_row("Yes Price", format_price(yes_p))
    info.add_row("No Price", format_price(no_p))
    info.add_row("Volume", f"${float(market.get('volume', 0) or 0):,.0f}")
    info.add_row("24h Volume", f"${float(market.get('volume24hr', 0) or 0):,.0f}")
    info.add_row("Liquidity", f"${float(market.get('liquidity', 0) or 0):,.0f}")
    info.add_row("End Date", market.get("endDate", "N/A"))
    if yes_id:
        info.add_row("Yes Token", yes_id[:20] + "...")
    if no_id:
        info.add_row("No Token", no_id[:20] + "...")
    console.print(Panel(info, title="Market Info", border_style="blue"))

    # Run AI analysis
    with console.status("[bold green]AI is analyzing this market...[/bold green]"):
        try:
            analysis = ai.analyze_market(
                market, orderbook=orderbook, price_history=price_history
            )
        except Exception as e:
            console.print(f"[red]AI analysis failed: {e}[/red]")
            return

    # Display recommendation
    rec = analysis.get("recommendation", "SKIP")
    conf = analysis.get("confidence", 0)
    edge = analysis.get("edge", 0)
    fair = analysis.get("fair_value", 0)

    rec_color = {
        "BUY_YES": "green",
        "BUY_NO": "green",
        "SELL_YES": "red",
        "SELL_NO": "red",
        "HOLD": "yellow",
        "SKIP": "dim",
    }.get(rec, "white")

    rec_panel = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    rec_panel.add_column("Field", style="bold")
    rec_panel.add_column("Value")
    rec_panel.add_row("Recommendation", f"[bold {rec_color}]{rec}[/bold {rec_color}]")
    rec_panel.add_row(
        "Confidence",
        f"[{confidence_color(conf)}]{conf}%[/{confidence_color(conf)}]",
    )
    rec_panel.add_row("Fair Value", f"${fair:.2f} ({fair * 100:.0f}%)")
    rec_panel.add_row("Edge", f"{edge:+.1f}%")
    rec_panel.add_row("Size", analysis.get("size_suggestion", "N/A"))
    rec_panel.add_row("Reasoning", analysis.get("reasoning", "N/A"))
    rec_panel.add_row("Exit Strategy", analysis.get("exit_strategy", "N/A"))

    risks = analysis.get("risk_factors", [])
    if risks:
        rec_panel.add_row("Risks", "\n".join(f"  - {r}" for r in risks))

    console.print(Panel(rec_panel, title="AI Recommendation", border_style="green"))

    # Show actionable command
    if rec in ("BUY_YES", "BUY_NO"):
        token = yes_id if "YES" in rec else no_id
        if token:
            console.print(
                f"\n[dim]To place this bet: python betsy.py bet {token}[/dim]\n"
            )


def cmd_price(args: list[str]):
    """Get current pricing for a token."""
    if not args:
        console.print("[red]Usage: python betsy.py price <token_id>[/red]")
        return

    token_id = args[0]
    console.print(f"\n[bold]Pricing for token:[/bold] {token_id[:30]}...\n")

    with console.status("Fetching prices..."):
        mid = pm.get_midpoint(token_id)
        buy_price = pm.get_price(token_id, "BUY")
        sell_price = pm.get_price(token_id, "SELL")
        spread = pm.get_spread(token_id)
        last = pm.get_last_trade_price(token_id)

    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Metric", style="bold")
    table.add_column("Value")
    table.add_row("Midpoint", format_price(mid))
    table.add_row("Best Bid (Buy)", format_price(buy_price))
    table.add_row("Best Ask (Sell)", format_price(sell_price))
    table.add_row("Spread", json.dumps(spread))
    table.add_row("Last Trade", format_price(last))
    console.print(Panel(table, title="Current Prices", border_style="cyan"))


def cmd_book(args: list[str]):
    """View order book for a token."""
    if not args:
        console.print("[red]Usage: python betsy.py book <token_id>[/red]")
        return

    token_id = args[0]
    with console.status("Fetching order book..."):
        book = pm.get_orderbook(token_id)

    bids = book.get("bids", [])[:10]
    asks = book.get("asks", [])[:10]

    table = Table(title="Order Book", box=box.ROUNDED)
    table.add_column("Bid Size", justify="right", style="green")
    table.add_column("Bid Price", justify="center", style="green")
    table.add_column("Ask Price", justify="center", style="red")
    table.add_column("Ask Size", justify="left", style="red")

    max_rows = max(len(bids), len(asks))
    for i in range(max_rows):
        bid_p = f"${float(bids[i]['price']):.3f}" if i < len(bids) else ""
        bid_s = f"{float(bids[i]['size']):,.1f}" if i < len(bids) else ""
        ask_p = f"${float(asks[i]['price']):.3f}" if i < len(asks) else ""
        ask_s = f"{float(asks[i]['size']):,.1f}" if i < len(asks) else ""
        table.add_row(bid_s, bid_p, ask_p, ask_s)

    console.print(table)


def cmd_bet(args: list[str]):
    """Place a bet with AI guidance."""
    if not args:
        console.print("[red]Usage: python betsy.py bet <token_id> [amount][/red]")
        return

    token_id = args[0]
    amount = float(args[1]) if len(args) > 1 else None

    # Fetch current price
    with console.status("Fetching market data..."):
        mid = pm.get_midpoint(token_id)
        buy_price = pm.get_price(token_id, "BUY")

    if mid is None:
        console.print("[red]Could not fetch price for this token.[/red]")
        return

    console.print(f"\n[bold]Token:[/bold] {token_id[:30]}...")
    console.print(f"[bold]Current Price:[/bold] {format_price(mid)}")
    console.print(f"[bold]Best Buy Price:[/bold] {format_price(buy_price)}")

    # Safety check
    if amount and amount > config.MAX_BET_SIZE:
        console.print(
            f"\n[red]Amount ${amount} exceeds max bet size ${config.MAX_BET_SIZE}.[/red]"
        )
        console.print("[dim]Change MAX_BET_SIZE in .env to increase.[/dim]")
        return

    if amount is None:
        console.print(f"\n[bold]Max bet size:[/bold] ${config.MAX_BET_SIZE}")
        try:
            amount_str = input("Enter bet amount in USDC (or 'q' to quit): ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nCancelled.")
            return

        if amount_str.lower() == "q":
            return
        amount = float(amount_str)

        if amount > config.MAX_BET_SIZE:
            console.print(f"[red]Exceeds max bet size ${config.MAX_BET_SIZE}.[/red]")
            return

    # Dry run check
    if config.DRY_RUN:
        console.print(
            Panel(
                f"[yellow]DRY RUN MODE[/yellow]\n\n"
                f"Would place: BUY {amount:.2f} USDC of token\n"
                f"At price: ~{format_price(buy_price)}\n"
                f"Shares: ~{amount / (buy_price or 0.5):.1f}\n\n"
                f"[dim]Set DRY_RUN=false in .env to place real orders[/dim]",
                title="Simulated Order",
                border_style="yellow",
            )
        )
        return

    # Confirm
    console.print(
        f"\n[bold yellow]About to spend ${amount:.2f} USDC on this token.[/bold yellow]"
    )
    try:
        confirm = input("Confirm? (yes/no): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        console.print("\nCancelled.")
        return

    if confirm != "yes":
        console.print("Cancelled.")
        return

    # Place the order
    with console.status("Placing order..."):
        try:
            result = pm.place_market_order(
                token_id=token_id,
                amount=amount,
                side="BUY",
            )
            console.print(
                Panel(
                    f"[green]Order placed![/green]\n{json.dumps(result, indent=2)}",
                    title="Order Result",
                    border_style="green",
                )
            )
        except Exception as e:
            console.print(f"[red]Order failed: {e}[/red]")


def cmd_positions(args: list[str]):
    """View current positions."""
    console.print("\n[bold]Your Positions[/bold]\n")

    with console.status("Fetching positions..."):
        positions = pm.get_positions()

    if not positions:
        console.print("[yellow]No open positions found.[/yellow]")
        return

    table = Table(box=box.ROUNDED, show_lines=True)
    table.add_column("Market", style="bold", max_width=40)
    table.add_column("Side", justify="center")
    table.add_column("Size", justify="right")
    table.add_column("Avg Price", justify="right")
    table.add_column("Current", justify="right")
    table.add_column("P&L", justify="right")

    for pos in positions:
        table.add_row(
            str(pos.get("market", {}).get("question", "?"))[:40],
            pos.get("outcome", "?"),
            str(pos.get("size", "?")),
            f"${float(pos.get('avgPrice', 0)):.2f}",
            f"${float(pos.get('curPrice', 0)):.2f}",
            f"${float(pos.get('pnl', 0)):.2f}",
        )

    console.print(table)


def cmd_portfolio(args: list[str]):
    """AI portfolio analysis."""
    console.print("\n[bold]Portfolio Analysis[/bold]\n")

    with console.status("Fetching positions..."):
        positions = pm.get_positions()

    if not positions:
        console.print("[yellow]No positions to analyze.[/yellow]")
        return

    with console.status("[bold green]AI is analyzing your portfolio...[/bold green]"):
        try:
            analysis = ai.analyze_portfolio(positions, [])
        except Exception as e:
            console.print(f"[red]Analysis failed: {e}[/red]")
            return

    console.print(
        Panel(
            f"[bold]{analysis.get('overall_assessment', 'N/A')}[/bold]\n\n"
            f"Risk: {analysis.get('total_risk', 'N/A')}\n"
            f"Diversification: {analysis.get('diversification', 'N/A')}",
            title="Portfolio Overview",
            border_style="blue",
        )
    )

    for p in analysis.get("positions", []):
        rec = p.get("recommendation", "HOLD")
        color = {"HOLD": "yellow", "ADD": "green", "EXIT": "red"}.get(rec, "white")
        console.print(
            f"  [{color}]{rec}[/{color}] {p.get('market', '?')} - {p.get('reasoning', '')}"
        )


def cmd_cancel(args: list[str]):
    """Cancel an order."""
    if not args:
        console.print("[red]Usage: python betsy.py cancel <order_id>[/red]")
        return

    with console.status("Cancelling order..."):
        try:
            result = pm.cancel_order(args[0])
            console.print(f"[green]Order cancelled.[/green] {result}")
        except Exception as e:
            console.print(f"[red]Cancel failed: {e}[/red]")


def cmd_cancel_all(args: list[str]):
    """Cancel all orders."""
    try:
        confirm = input("Cancel ALL open orders? (yes/no): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        console.print("\nCancelled.")
        return

    if confirm != "yes":
        return

    with console.status("Cancelling all orders..."):
        try:
            result = pm.cancel_all_orders()
            console.print(f"[green]All orders cancelled.[/green] {result}")
        except Exception as e:
            console.print(f"[red]Cancel failed: {e}[/red]")


# =============================================================================
# Main
# =============================================================================

COMMANDS = {
    "browse": cmd_browse,
    "search": cmd_search,
    "analyze": cmd_analyze,
    "price": cmd_price,
    "book": cmd_book,
    "bet": cmd_bet,
    "positions": cmd_positions,
    "portfolio": cmd_portfolio,
    "cancel": cmd_cancel,
    "cancel-all": cmd_cancel_all,
}


def main():
    banner = Text()
    banner.append("\n  BETSY", style="bold magenta")
    banner.append(" - AI-Powered Polymarket Betting Assistant\n", style="dim")
    console.print(banner)

    if len(sys.argv) < 2:
        console.print("[bold]Commands:[/bold]")
        console.print("  browse              Browse trending markets")
        console.print("  search <query>      Search for markets")
        console.print("  analyze <slug>      AI analysis of a market")
        console.print("  price <token_id>    Get current pricing")
        console.print("  book <token_id>     View order book")
        console.print("  bet <token_id>      Place a bet (AI-guided)")
        console.print("  positions           View your positions")
        console.print("  portfolio           AI portfolio analysis")
        console.print("  cancel <order_id>   Cancel an order")
        console.print("  cancel-all          Cancel all open orders")
        console.print(
            "\n[dim]Example: python betsy.py search 'bitcoin price'[/dim]\n"
        )
        return

    cmd = sys.argv[1].lower()
    args = sys.argv[2:]

    if cmd not in COMMANDS:
        console.print(f"[red]Unknown command: {cmd}[/red]")
        console.print(f"[dim]Available: {', '.join(COMMANDS.keys())}[/dim]")
        return

    # Check required config
    if cmd in ("bet", "cancel", "cancel-all") and not config.PRIVATE_KEY:
        console.print(
            "[red]POLYMARKET_PRIVATE_KEY required for trading. Set it in .env[/red]"
        )
        return

    if cmd in ("analyze", "portfolio") and not config.ANTHROPIC_API_KEY:
        console.print(
            "[red]ANTHROPIC_API_KEY required for AI analysis. Set it in .env[/red]"
        )
        return

    COMMANDS[cmd](args)


if __name__ == "__main__":
    main()
