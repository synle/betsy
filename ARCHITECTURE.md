# betsy — Architecture

## High-Level Overview

`betsy` is a Python command-line app that connects to
[Polymarket](https://polymarket.com) prediction markets and uses Claude
(Anthropic) to analyze markets and recommend trades. It is a single-process
CLI — no server, no daemon, no persistent storage. State lives in two
places: environment variables (loaded from `.env`) and the Polymarket / CLOB
APIs themselves.

Runtime model:

- **CLI entry point** (`betsy.py`) — argparse-driven dispatcher. Every
  user-facing command (`browse`, `search`, `analyze`, `price`, `book`,
  `bet`, `positions`, `portfolio`, `cancel`, `cancel-all`) is a function in
  this file.
- **Polymarket client** (`polymarket_client.py`) — thin wrapper over the
  three Polymarket REST surfaces: Gamma (market discovery), CLOB (pricing
  + trading, L1 / L2 auth), Data (positions + activity). Wraps
  `py-clob-client` for order signing.
- **AI analyzer** (`ai_analyzer.py`) — calls Anthropic's Messages API with
  a market snapshot, parses Claude's structured recommendation
  (`BUY_YES` / `BUY_NO` / `HOLD` / `SELL_YES` / `SELL_NO` / `SKIP`),
  enforces edge + confidence thresholds.
- **Config** (`config.py`) — `Config` class reads `.env` via
  `python-dotenv` at import time; exposes wallet creds, API URLs,
  safety bounds (`MAX_BET_SIZE`, `MIN_CONFIDENCE`, `DRY_RUN`).

Stack: Python 3.11+, `anthropic`, `requests`, `web3` / `eth-account`,
`rich` for terminal UI, `tabulate` for tables.

## Key Directories

- `tests/` — pytest unit tests. Currently `test_basics.py` covers config
  defaults, the price-parsing helper, and `PolymarketClient` construction
  (no network). New tests should follow the same pattern: pure functions
  + dependency-injected `Config`, no live HTTP.
- `.github/workflows/` — `ci.yml` (push to `main` + manual dispatch,
  matrix on Python 3.11 / 3.12), `pr-check.yml` (PR gate on 3.12),
  `release.yml` (manual `workflow_dispatch`, packages a source tarball).
- `.vscode/` — `launch.json` debug targets for every command + tests.

## Important Files

- `betsy.py` — CLI surface. All commands flow through here; argparse
  dispatches to `cmd_browse`, `cmd_search`, `cmd_analyze`, `cmd_bet`,
  etc. Owns terminal rendering (Rich tables, status spinners) and the
  `DRY_RUN` guard around order placement.
- `polymarket_client.py` — `PolymarketClient` class. Handles:
  - Gamma market lookup (`get_markets`, `search_markets`,
    `get_market_by_slug`).
  - CLOB order book + pricing (no auth): `get_book`, `get_midpoint`,
    `get_prices_history`.
  - L2 (HMAC) auth for trading: lazy-creates API creds via
    `create_or_derive_api_creds()`, then signs every order via
    `py-clob-client`.
  - Data API for positions / trades / activity.
- `ai_analyzer.py` — `AIAnalyzer` class. Builds a prompt from a market
  snapshot, calls Claude (`ANTHROPIC_MODEL`, default
  `claude-sonnet-4-20250514`), and returns a typed recommendation with
  `edge`, `confidence`, `size_bucket`, and rationale. Refuses to
  recommend below `MIN_CONFIDENCE` or below ~5% edge.
- `config.py` — single `Config` dataclass-style class. All env-driven
  knobs live here; nothing else reads `os.environ` directly.
- `requirements.txt` — runtime deps only. Test extras (`pytest`) are
  installed by CI inline.
- `.env.example` — template covering Anthropic key, Polymarket wallet
  (`POLYMARKET_PRIVATE_KEY`, `POLYMARKET_WALLET_ADDRESS`,
  `POLYMARKET_FUNDER_ADDRESS`, `POLYMARKET_SIGNATURE_TYPE`), and safety
  caps. `DRY_RUN` defaults to `true` — must be flipped explicitly before
  any real order goes out.
- `format.sh` — repo formatter shim (Black + isort, run locally).
- `CLAUDE.md`, `DEV.md`, `README.md` — contributor docs. `README.md`
  doubles as the Polymarket API reference (endpoints, auth, fees, rate
  limits, contract addresses).

## Build & Release Flow

**Local run**

1. `pip install -r requirements.txt`
2. `cp .env.example .env`, fill in keys.
3. `python betsy.py browse` — sanity check (no auth required).
4. `python betsy.py analyze <slug>` — exercises Anthropic.
5. `python betsy.py bet <token_id> <amount>` — order placement
   (gated by `DRY_RUN`).

**Tests**

- `python3 -m pytest tests/ -v` — local.
- CI runs the same on Python 3.11 + 3.12, then validates imports
  (`from config import Config`, etc.) and smoke-tests the CLI by
  invoking `python betsy.py` (which prints help on no args).

**CI** — `.github/workflows/ci.yml` on push to `main` / `master` and
`workflow_dispatch`:

1. `actions/checkout@v6` + `setup-python@v6` (matrix 3.11, 3.12).
2. `pip install -r requirements.txt && pip install pytest`.
3. `pytest tests/ -v`.
4. Import validation: `config`, `polymarket_client`, `ai_analyzer`.
5. CLI smoke-test: `python betsy.py 2>&1 | head -5`.

**PR Check** — `.github/workflows/pr-check.yml` runs the same steps on
3.12 only and blocks merge on failure.

**Release** — `.github/workflows/release.yml`, `workflow_dispatch` only:

1. Inputs: `tag` (e.g. `v0.1.0`), `notes` (markdown).
2. Install deps + run tests.
3. Package a source tarball at
   `release-artifacts/betsy-<tag>-source.tar.gz` (excludes `.git`,
   `.venv`, `__pycache__`, `*.pyc`; includes `betsy.py`,
   `polymarket_client.py`, `ai_analyzer.py`, `config.py`,
   `requirements.txt`, `tests/`, `README.md`, `CLAUDE.md`,
   `.env.example`).
4. `softprops/action-gh-release@v2` creates a non-draft, non-prerelease
   GitHub Release at the supplied tag with the tarball attached.

There is no PyPI publish. The release tarball is the distribution
artifact; users `pip install -r requirements.txt` against the source
tree.
