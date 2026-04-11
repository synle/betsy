# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

Betsy is a Python CLI app for Polymarket prediction market betting with Claude AI-powered analysis. It wraps Polymarket's REST APIs directly (no SDK) and uses Claude to evaluate whether market odds are mispriced.

## Commands

```bash
# Run the CLI
python3 betsy.py browse
python3 betsy.py search "bitcoin"
python3 betsy.py analyze <market-slug>

# Run tests
python3 -m pytest tests/ -v

# Run a single test
python3 -m pytest tests/test_basics.py::test_config_defaults -v

# Install dependencies
pip install -r requirements.txt
pip install pytest  # for testing
```

## Architecture

**Entry point:** `betsy.py` — dictionary-dispatched CLI with 10 `cmd_*` functions. Three singletons are created at module level (not in `main()`): `config`, `pm` (Polymarket client), `ai` (Claude analyzer).

**Data flow for `analyze` command:**
```
Gamma API (market discovery) → CLOB API (pricing/orderbook) → Claude AI (analysis) → Rich (terminal UI)
```

**Authentication is two-tiered:**
- L1: EIP-712 wallet signing (`_l1_headers`) — used once to derive API credentials
- L2: HMAC-SHA256 (`_l2_headers`) — used for all subsequent trading calls
- Credentials are cached in memory (`_api_creds`), not persisted

**Market data fields arrive as JSON strings** inside the market dict. `outcomePrices` and `clobTokenIds` are JSON-encoded arrays that must be parsed — see `parse_prices()` and `parse_token_ids()` helpers in betsy.py.

**AI response contract:** `ai_analyzer.py` sends structured market data to Claude with a system prompt demanding a strict JSON schema back (recommendation, confidence, fair_value, edge, etc.). Response parsing strips markdown fences then calls `json.loads()`.

## Key Files

| File | Role |
|------|------|
| `betsy.py` | CLI entry point, all commands, UI rendering |
| `polymarket_client.py` | REST wrapper for Gamma/CLOB/Data APIs + L1/L2 auth |
| `ai_analyzer.py` | Claude integration — market analysis, portfolio review, exit signals |
| `config.py` | Loads `.env` via python-dotenv into a Config class |

## Polymarket API Endpoints Used

- **Gamma** (`gamma-api.polymarket.com`) — market discovery, search, events. No auth.
- **CLOB** (`clob.polymarket.com`) — order book, pricing (no auth), trading (L2 auth).
- **Data** (`data-api.polymarket.com`) — positions, trades by wallet address. No auth.

All on Polygon mainnet (chain ID 137), collateral is USDC.e.

## CI/CD

Two GitHub Actions workflows in `.github/workflows/`:
- **`ci.yml`** — runs on push to main/master + manual `workflow_dispatch`. Matrix: Python 3.11 + 3.12. Steps: install deps, pytest, validate imports, CLI smoke test.
- **`pr-check.yml`** — runs on PRs to main/master. Same pipeline, single Python 3.12.

## Things to Watch

- `DRY_RUN` defaults to `true` — never change this default, it prevents accidental real trades in CI/dev.
- The search endpoint uses param `q` (not `query`) — Gamma API returns 422 otherwise.
- `betsy.py` calls `pm.place_market_order()` in `cmd_bet()` but that method is not yet implemented in `polymarket_client.py` — it only has the lower-level `place_order()` that expects a pre-built payload.
- `websockets`, `tabulate`, and `web3` are in requirements.txt but not currently imported in source code.
- `MIN_CONFIDENCE` and `DEFAULT_ORDER_TYPE` are defined in Config but not enforced anywhere.
