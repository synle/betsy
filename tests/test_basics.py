"""Basic tests — imports, config defaults, and price parsing."""

import json
import os
import sys

# Ensure project root is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import Config
from polymarket_client import PolymarketClient


# -- Config defaults ---------------------------------------------------------

def test_config_defaults():
    cfg = Config()
    assert cfg.CHAIN_ID == 137
    assert cfg.CLOB_URL == "https://clob.polymarket.com"
    assert cfg.GAMMA_URL == "https://gamma-api.polymarket.com"
    assert cfg.DATA_URL == "https://data-api.polymarket.com"
    assert cfg.MAX_BET_SIZE > 0
    assert cfg.DRY_RUN is True  # safe default


def test_config_dry_run_default_is_true():
    """DRY_RUN must default to true so CI never places real orders."""
    cfg = Config()
    assert cfg.DRY_RUN is True


# -- Price / token parsing (from betsy.py helpers) ---------------------------

def _parse_prices(market: dict):
    raw = market.get("outcomePrices", "")
    if not raw:
        return None, None
    try:
        prices = json.loads(raw) if isinstance(raw, str) else raw
        yes = float(prices[0]) if len(prices) > 0 else None
        no = float(prices[1]) if len(prices) > 1 else None
        return yes, no
    except (json.JSONDecodeError, IndexError, TypeError, ValueError):
        return None, None


def test_parse_prices_normal():
    m = {"outcomePrices": '["0.65","0.35"]'}
    yes, no = _parse_prices(m)
    assert abs(yes - 0.65) < 1e-9
    assert abs(no - 0.35) < 1e-9


def test_parse_prices_list():
    m = {"outcomePrices": [0.5, 0.5]}
    yes, no = _parse_prices(m)
    assert yes == 0.5
    assert no == 0.5


def test_parse_prices_empty():
    assert _parse_prices({}) == (None, None)
    assert _parse_prices({"outcomePrices": ""}) == (None, None)


def test_parse_prices_bad_json():
    assert _parse_prices({"outcomePrices": "not json"}) == (None, None)


# -- Client instantiation (no network) --------------------------------------

def test_client_creates_without_creds():
    cfg = Config()
    client = PolymarketClient(cfg)
    assert client.gamma_url == "https://gamma-api.polymarket.com"
    assert client._api_creds is None
