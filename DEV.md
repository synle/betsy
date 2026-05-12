# Betsy

AI-powered Polymarket betting assistant CLI. Python app using Anthropic Claude for market analysis, `web3`/`eth-account` for Polygon trading, and `rich` for terminal UI.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt
```

```bash
# Configure environment
cp .env.example .env
# Edit .env: set ANTHROPIC_API_KEY (required for AI commands)
# and POLYMARKET_PRIVATE_KEY / WALLET_ADDRESS (required for trading)
```

```bash
# Browse trending markets (no keys required)
python betsy.py browse
```

```bash
# AI-analyze a market by slug
python betsy.py analyze will-bitcoin-hit-100k
```

```bash
# Place a bet (DRY_RUN=true in .env recommended first)
python betsy.py bet <token_id> 25
```

```bash
# Run tests
python -m pytest tests/
```
