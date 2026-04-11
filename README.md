# Betsy - AI-Powered Polymarket Betting Assistant

A command-line app that connects to Polymarket's prediction markets with AI-powered analysis to help you make informed betting decisions.

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env with your keys (see Setup Guide below)

# 3. Browse markets (no keys needed)
python betsy.py browse

# 4. AI-analyze a market (needs ANTHROPIC_API_KEY)
python betsy.py analyze will-bitcoin-hit-100k

# 5. Place a bet (needs POLYMARKET_PRIVATE_KEY)
python betsy.py bet <token_id> 25
```

---

## Commands

| Command | Description | Auth Required |
|---------|-------------|---------------|
| `browse` | Browse trending markets by volume | None |
| `search <query>` | Search markets by keyword | None |
| `analyze <slug>` | AI analysis with buy/sell recommendation | Anthropic API key |
| `price <token_id>` | Current bid/ask/midpoint prices | None |
| `book <token_id>` | View order book depth | None |
| `bet <token_id> [amount]` | Place a bet with AI guidance | Polymarket wallet |
| `positions` | View your open positions | None (public data) |
| `portfolio` | AI portfolio analysis & rebalancing | Anthropic API key |
| `cancel <order_id>` | Cancel a specific order | Polymarket wallet |
| `cancel-all` | Cancel all open orders | Polymarket wallet |

---

## Setup Guide

### 1. Anthropic API Key (for AI features)

1. Go to [console.anthropic.com](https://console.anthropic.com/)
2. Create an account and add billing
3. Go to **API Keys** and create a new key
4. Add to `.env`:
   ```
   ANTHROPIC_API_KEY=sk-ant-api03-XXXX
   ```

### 2. Polymarket Wallet (for trading)

Polymarket runs on **Polygon** (chain ID 137) and uses **USDC.e** as collateral.

#### Option A: Use an existing Ethereum wallet

1. Export your private key from MetaMask or another wallet
2. Add to `.env`:
   ```
   POLYMARKET_PRIVATE_KEY=0xYourPrivateKey
   POLYMARKET_WALLET_ADDRESS=0xYourAddress
   POLYMARKET_FUNDER_ADDRESS=0xYourAddress
   POLYMARKET_SIGNATURE_TYPE=0
   ```
3. Fund with USDC.e on Polygon and POL for gas

#### Option B: Use Polymarket's proxy wallet (recommended)

1. Sign up at [polymarket.com](https://polymarket.com) with email
2. Your proxy wallet is created automatically
3. Deposit USDC via the Polymarket UI
4. Export your wallet details and use signature type `1` (POLY_PROXY) or `2` (GNOSIS_SAFE)

#### Funding your wallet

- **Bridge USDC**: Transfer USDC from Ethereum/Arbitrum/etc. to Polygon via the Polymarket bridge or any bridge
- **Direct**: Buy USDC.e directly on Polygon via an exchange
- **Minimum**: No minimum, but start small ($10-50) while testing

### 3. Safety Settings

In `.env`:
```bash
# Maximum single bet (USDC) - safety cap
MAX_BET_SIZE=50

# Minimum AI confidence to recommend a bet (0-100)
MIN_CONFIDENCE=65

# IMPORTANT: Start with dry run mode ON
DRY_RUN=true
```

Set `DRY_RUN=false` only when you're ready to use real money.

---

## How the AI Works

Betsy uses Claude to analyze each market:

1. **Data Collection**: Fetches market question, description, current prices, order book depth, and price history
2. **AI Analysis**: Claude evaluates whether the market is mispriced by comparing implied probability to its fair value estimate
3. **Edge Calculation**: `edge = |fair_value - current_price| / current_price * 100`
4. **Recommendation**: One of:
   - `BUY_YES` / `BUY_NO` - Market is mispriced, take a position
   - `HOLD` - Keep existing position
   - `SELL_YES` / `SELL_NO` - Exit existing position
   - `SKIP` - Not enough edge or too risky
5. **Position Sizing**: `small` (5-15%), `medium` (15-40%), `large` (40-80%) of max bet

The AI only recommends trades with **>5% edge** and factors in liquidity, time to resolution, and risk.

---

## Polymarket API Reference

### Architecture

Polymarket has **4 APIs** and **3 WebSocket channels**:

| API | URL | Auth | Purpose |
|-----|-----|------|---------|
| **Gamma** | `gamma-api.polymarket.com` | No | Market discovery, search, events |
| **CLOB** | `clob.polymarket.com` | Partial | Order book, pricing, trading |
| **Data** | `data-api.polymarket.com` | No | Positions, trades, leaderboards |
| **Bridge** | `bridge.polymarket.com` | Yes | Deposits / withdrawals |

WebSocket channels:
- `wss://ws-subscriptions-clob.polymarket.com/ws/market` - Real-time market data
- `wss://ws-subscriptions-clob.polymarket.com/ws/user` - Your order updates
- `wss://ws-subscriptions-clob.polymarket.com/ws/sports` - Sports events

### Authentication

**Two levels:**

1. **L1 (Wallet Signing)** - EIP-712 typed data signing for creating API credentials
   - Headers: `POLY_ADDRESS`, `POLY_SIGNATURE`, `POLY_TIMESTAMP`, `POLY_NONCE`

2. **L2 (API Key + HMAC)** - HMAC-SHA256 signing for trading operations
   - Headers: `POLY_ADDRESS`, `POLY_SIGNATURE`, `POLY_TIMESTAMP`, `POLY_API_KEY`, `POLY_PASSPHRASE`

Credentials have 3 parts: `apiKey` (UUID), `secret` (base64), `passphrase` (random string).

**Signature types:**
| Type | Value | Description |
|------|-------|-------------|
| EOA | 0 | Standard wallet (MetaMask) |
| POLY_PROXY | 1 | Email/Magic Link wallet |
| GNOSIS_SAFE | 2 | Proxy wallet (recommended for bots) |

### Key Endpoints

#### Market Discovery (Gamma API)

```
GET /markets                                    # List all markets
GET /markets?active=true&closed=false&limit=50  # Active markets
GET /markets?slug=<slug>                        # Market by slug
GET /events?active=true&limit=20                # Events
GET /public-search?query=bitcoin                # Search
GET /tags                                       # All tags
```

**Market object key fields:**
- `question` - The market question
- `outcomes` - `["Yes", "No"]`
- `outcomePrices` - Current prices as JSON array
- `clobTokenIds` - `[yes_token_id, no_token_id]` (pass to CLOB API)
- `volume`, `volume24hr`, `liquidity`
- `bestBid`, `bestAsk`, `spread`, `lastTradePrice`
- `orderPriceMinTickSize` - Minimum price increment
- `negRisk` - Boolean for multi-outcome markets
- `active`, `closed`, `archived` - Status flags
- `endDate` - Resolution date

#### Pricing (CLOB API, no auth)

```
GET /book?token_id=<id>                                         # Order book
GET /price?token_id=<id>&side=BUY                               # Best price
GET /midpoint?token_id=<id>                                     # Midpoint
GET /spread?token_id=<id>                                       # Spread
GET /last-trade-price?token_id=<id>                             # Last trade
GET /tick-size?token_id=<id>                                    # Tick size
GET /prices-history?market=<cid>&startTs=<ts>&fidelity=1h       # History
```

Fidelity options: `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d`, `1w`

#### Trading (CLOB API, L2 auth)

```
POST   /order                   # Place order
POST   /orders                  # Batch (max 15)
GET    /orders                  # Open orders
GET    /order/<id>              # Order by ID
DELETE /order/<id>              # Cancel one
DELETE /orders                  # Cancel multiple (max 3000)
DELETE /cancel-all              # Cancel all
DELETE /cancel-market-orders    # Cancel by market
GET    /trades                  # Trade history
POST   /heartbeat               # Keep orders alive (every 5s)
```

#### Positions (Data API, no auth)

```
GET /positions?user=<addr>          # Open positions
GET /closed-positions?user=<addr>   # Closed positions
GET /trades?user=<addr>             # Trade history
GET /activity?user=<addr>           # Activity log
GET /leaderboard                    # Top traders
```

### Order Types

| Type | Behavior |
|------|----------|
| **GTC** | Good-Til-Cancelled - stays on book until filled or cancelled |
| **GTD** | Good-Til-Date - expires at specified timestamp |
| **FOK** | Fill-Or-Kill - fill entirely now or cancel |
| **FAK** | Fill-And-Kill - fill what's available, cancel rest |

### Placing Orders (Python)

```python
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import OrderArgs, MarketOrderArgs, OrderType
from py_clob_client.order_builder.constants import BUY

client = ClobClient(
    "https://clob.polymarket.com",
    key="0xYourPrivateKey",
    chain_id=137,
    signature_type=2,
    funder="0xYourAddress"
)
client.set_api_creds(client.create_or_derive_api_creds())

# Limit order: Buy 10 Yes tokens at $0.50
signed = client.create_order(OrderArgs(
    token_id="<token_id>",
    price=0.50,
    size=10,
    side=BUY
))
client.post_order(signed, OrderType.GTC)

# Market order: Spend $100 with 5% slippage
signed = client.create_market_order(MarketOrderArgs(
    token_id="<token_id>",
    amount=100.0,
    side=BUY,
    price=0.55
))
client.post_order(signed, OrderType.FOK)
```

### Heartbeat System

If you have open GTC/GTD orders, you **must** send heartbeats every 5 seconds. If no heartbeat arrives within 10 seconds, all open orders are auto-cancelled.

```python
# First heartbeat
resp = client.heartbeat("")
heartbeat_id = resp["heartbeat_id"]

# Subsequent heartbeats (every 5s)
resp = client.heartbeat(heartbeat_id)
heartbeat_id = resp["heartbeat_id"]
```

### How Pricing Works

- Prices range from **$0.00 to $1.00** representing implied probability
- **Yes + No = $1.00** always (e.g., Yes at $0.60 means No at $0.40)
- When $0.60 Yes buyer matches $0.40 No buyer -> 1 USDC splits into 1 Yes + 1 No token
- Winning tokens redeem for $1.00 each after resolution
- Losing tokens = $0.00

### Fees

| Category | Taker Fee Rate | Maker Fee |
|----------|---------------|-----------|
| Crypto | 7.2% | 0% (free) |
| Sports | 3.0% | 0% |
| Finance/Politics/Tech | 4.0% | 0% |
| Economics/Culture/Weather | 5.0% | 0% |
| Geopolitics | 0% | 0% |

Fee formula: `fee = C * feeRate * price * (1 - price)`. Fees are highest at 50% probability and approach zero near 0% and 100%.

**Makers never pay fees.** Limit orders that rest on the book are maker orders.

### Rate Limits

Enforced per 10-second sliding window:

| Endpoint | Limit |
|----------|-------|
| Global | 15,000 / 10s |
| Gamma `/markets` | 300 / 10s |
| Gamma `/events` | 500 / 10s |
| CLOB general | 9,000 / 10s |
| CLOB pricing endpoints | 1,500 / 10s each |
| `POST /order` | 3,500 / 10s |
| `DELETE /order` | 3,000 / 10s |
| `POST /orders` (batch) | 1,000 / 10s |

### Smart Contracts (Polygon)

| Contract | Address |
|----------|---------|
| CTF Exchange | `0x4bFb41d5B3570DeFd03C39a9A4D8dE6Bd8B8982E` |
| Neg Risk CTF Exchange | `0xC5d563A36AE78145C45a50134d48A1215220f80a` |
| Neg Risk Adapter | `0xd91E80cF2E7be2e162c6513ceD06f1dD0dA35296` |
| Conditional Tokens | `0x4D97DCd97eC945f40cF65F87097ACe5EA0476045` |
| USDC.e | `0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174` |

### SDKs

| Language | Package | Install |
|----------|---------|---------|
| Python | `py-clob-client` | `pip install py-clob-client` |
| TypeScript | `@polymarket/clob-client` | `npm install @polymarket/clob-client` |
| Rust | `polymarket-client-sdk` | `cargo add polymarket-client-sdk` |

### Official Documentation

- Main docs: [docs.polymarket.com](https://docs.polymarket.com/)
- OpenAPI specs:
  - CLOB: `https://docs.polymarket.com/api-spec/clob-openapi.yaml`
  - Gamma: `https://docs.polymarket.com/api-spec/gamma-openapi.yaml`
  - Data: `https://docs.polymarket.com/api-spec/data-openapi.yaml`
- Full page index: `https://docs.polymarket.com/llms.txt`

---

## Project Structure

```
betsy/
├── .github/workflows/
│   ├── ci.yml             # CI: push to main + manual trigger (Python 3.11/3.12)
│   └── pr-check.yml       # PR gate: runs on PRs to main/master
├── .vscode/
│   └── launch.json        # Debug configs (Browse, Search, Analyze, Tests, etc.)
├── tests/
│   └── test_basics.py     # Config defaults, price parsing, client init
├── betsy.py               # Main CLI app - all commands
├── polymarket_client.py   # Polymarket API wrapper (Gamma + CLOB + Data)
├── ai_analyzer.py         # Claude AI analysis engine
├── config.py              # Configuration from .env
├── requirements.txt       # Python dependencies
├── .env.example           # Template for environment variables
├── .gitignore             # Ignores .env, __pycache__, .DS_Store
├── CLAUDE.md              # AI assistant guidance for this repo
└── README.md              # This file
```

---

## Development

### Running Tests

```bash
# All tests
python3 -m pytest tests/ -v

# Single test
python3 -m pytest tests/test_basics.py::test_config_defaults -v
```

### CI/CD

Two GitHub Actions workflows:

- **CI** (`.github/workflows/ci.yml`) — Runs on push to `main`/`master` and on manual `workflow_dispatch`. Tests against Python 3.11 and 3.12. Install deps, run pytest, validate imports, smoke-test the CLI.
- **PR Check** (`.github/workflows/pr-check.yml`) — Runs on pull requests to `main`/`master`. Same steps on Python 3.12. Blocks merge if tests fail.

To trigger CI manually: **GitHub Actions tab → CI → Run workflow**.

### VSCode Debugging

Open the project in VSCode and use the Run/Debug panel (F5). Pre-configured launch targets:

| Config | What it does |
|--------|-------------|
| Betsy: Browse | Runs `browse 10` under debugger |
| Betsy: Search | Prompts for query, runs `search` |
| Betsy: Analyze | Prompts for slug, runs `analyze` |
| Betsy: Custom Command | Prompts for any CLI args |
| Betsy: Current File | Debugs the open file |
| Tests | Runs `pytest tests/ -v` under debugger |

All configs auto-load `.env` and use the integrated terminal.

---

## Tips

- **Start with `browse` and `search`** - these don't need any API keys
- **Use `DRY_RUN=true`** until you're comfortable with the tool
- **Start small** - set `MAX_BET_SIZE=10` initially
- **Markets with high volume/liquidity** have tighter spreads and better execution
- **The AI is a tool, not a guarantee** - always apply your own judgment
- **Token IDs are long hex strings** - copy them from the `analyze` output or Gamma API

---

## Disclaimer

This software is for educational purposes. Prediction market trading involves real financial risk. Never bet more than you can afford to lose. The AI recommendations are not financial advice.
