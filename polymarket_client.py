"""
Polymarket API client — direct HTTP implementation.
No SDK dependency. Handles market data (Gamma/CLOB) and authenticated trading.
"""

import hashlib
import hmac
import json
import time
import base64
import secrets
from typing import Optional

import requests
from eth_account import Account
from eth_account.messages import encode_typed_data

from config import Config

# ---------------------------------------------------------------------------
# EIP-712 domain & type definitions for Polymarket auth
# ---------------------------------------------------------------------------

CLOB_DOMAIN = {
    "name": "ClobAuthDomain",
    "version": "1",
    "chainId": 137,
}

CLOB_AUTH_TYPES = {
    "ClobAuth": [
        {"name": "address", "type": "address"},
        {"name": "timestamp", "type": "string"},
        {"name": "nonce", "type": "uint256"},
        {"name": "message", "type": "string"},
    ],
}

ATTESTATION = "This message attests that I control the given wallet"


class PolymarketClient:
    """Wrapper around Polymarket's REST APIs."""

    def __init__(self, config: Config):
        self.config = config
        self.gamma_url = config.GAMMA_URL
        self.clob_url = config.CLOB_URL
        self.data_url = config.DATA_URL
        self._api_creds: dict | None = None

    # =====================================================================
    # L1 auth helpers  (wallet-signed EIP-712)
    # =====================================================================

    def _l1_headers(self, nonce: int = 0) -> dict:
        ts = str(int(time.time()))
        acct = Account.from_key(self.config.PRIVATE_KEY)

        msg_data = {
            "address": acct.address,
            "timestamp": ts,
            "nonce": nonce,
            "message": ATTESTATION,
        }

        signable = encode_typed_data(
            domain_data=CLOB_DOMAIN,
            message_types=CLOB_AUTH_TYPES,
            primary_type="ClobAuth",
            message_data=msg_data,
        )
        signed = acct.sign_message(signable)

        return {
            "POLY_ADDRESS": acct.address,
            "POLY_SIGNATURE": signed.signature.hex(),
            "POLY_TIMESTAMP": ts,
            "POLY_NONCE": str(nonce),
        }

    # =====================================================================
    # L2 auth helpers  (HMAC-SHA256 with API credentials)
    # =====================================================================

    def _ensure_api_creds(self):
        if self._api_creds:
            return
        self._api_creds = self._create_api_creds()

    def _create_api_creds(self) -> dict:
        """Create or derive API credentials via L1 auth."""
        nonce = 0
        headers = self._l1_headers(nonce)
        resp = requests.get(
            f"{self.clob_url}/auth/derive-api-key",
            headers=headers,
        )
        resp.raise_for_status()
        return resp.json()

    def _l2_headers(self, method: str, path: str, body: str = "") -> dict:
        self._ensure_api_creds()
        ts = str(int(time.time()))
        acct = Account.from_key(self.config.PRIVATE_KEY)

        # HMAC payload: timestamp + method + path + body
        payload = ts + method.upper() + path + body
        secret = base64.b64decode(self._api_creds["secret"])
        sig = hmac.new(secret, payload.encode(), hashlib.sha256)
        signature = base64.b64encode(sig.digest()).decode()

        return {
            "POLY_ADDRESS": acct.address,
            "POLY_SIGNATURE": signature,
            "POLY_TIMESTAMP": ts,
            "POLY_API_KEY": self._api_creds["apiKey"],
            "POLY_PASSPHRASE": self._api_creds["passphrase"],
        }

    # =====================================================================
    # Market discovery  (Gamma API — no auth)
    # =====================================================================

    def search_markets(self, query: str, limit: int = 20) -> list[dict]:
        """Search for markets by keyword."""
        resp = requests.get(
            f"{self.gamma_url}/public-search",
            params={"q": query, "limit": limit},
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list):
            return data
        # Search returns {events: [...]} — extract markets from events
        events = data.get("events", [])
        markets = []
        for ev in events:
            ev_markets = ev.get("markets", [])
            if ev_markets:
                markets.extend(ev_markets)
            else:
                # Treat the event itself as a market-like object
                markets.append(ev)
        return markets[:limit] if markets else data.get("markets", data.get("results", []))

    def get_active_markets(
        self, limit: int = 50, order: str = "volume_24hr", offset: int = 0,
    ) -> list[dict]:
        """Get active (open) markets sorted by volume."""
        resp = requests.get(
            f"{self.gamma_url}/markets",
            params={
                "active": "true",
                "closed": "false",
                "limit": limit,
                "order": order,
                "ascending": "false",
                "offset": offset,
            },
        )
        resp.raise_for_status()
        return resp.json()

    def get_events(
        self, active: bool = True, limit: int = 20, order: str = "volume_24hr",
    ) -> list[dict]:
        """Get events (groups of related markets)."""
        resp = requests.get(
            f"{self.gamma_url}/events",
            params={
                "active": str(active).lower(),
                "closed": "false",
                "limit": limit,
                "order": order,
                "ascending": "false",
            },
        )
        resp.raise_for_status()
        return resp.json()

    def get_market_by_slug(self, slug: str) -> Optional[dict]:
        """Get a single market by its URL slug."""
        resp = requests.get(
            f"{self.gamma_url}/markets", params={"slug": slug},
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list) and data:
            return data[0]
        return data if isinstance(data, dict) else None

    def get_market_by_id(self, condition_id: str) -> Optional[dict]:
        """Get a single market by condition ID."""
        resp = requests.get(f"{self.gamma_url}/markets/{condition_id}")
        resp.raise_for_status()
        return resp.json()

    # =====================================================================
    # Pricing  (CLOB API — no auth for reads)
    # =====================================================================

    def get_orderbook(self, token_id: str) -> dict:
        resp = requests.get(
            f"{self.clob_url}/book", params={"token_id": token_id}
        )
        resp.raise_for_status()
        return resp.json()

    def get_price(self, token_id: str, side: str = "BUY") -> Optional[float]:
        resp = requests.get(
            f"{self.clob_url}/price",
            params={"token_id": token_id, "side": side},
        )
        resp.raise_for_status()
        price = resp.json().get("price")
        return float(price) if price else None

    def get_midpoint(self, token_id: str) -> Optional[float]:
        resp = requests.get(
            f"{self.clob_url}/midpoint", params={"token_id": token_id}
        )
        resp.raise_for_status()
        mid = resp.json().get("mid")
        return float(mid) if mid else None

    def get_spread(self, token_id: str) -> dict:
        resp = requests.get(
            f"{self.clob_url}/spread", params={"token_id": token_id}
        )
        resp.raise_for_status()
        return resp.json()

    def get_last_trade_price(self, token_id: str) -> Optional[float]:
        resp = requests.get(
            f"{self.clob_url}/last-trade-price",
            params={"token_id": token_id},
        )
        resp.raise_for_status()
        price = resp.json().get("price")
        return float(price) if price else None

    def get_price_history(
        self, token_id: str, fidelity: str = "1h", start_ts: Optional[int] = None,
    ) -> list[dict]:
        params: dict = {"market": token_id, "fidelity": fidelity}
        if start_ts:
            params["startTs"] = start_ts
        resp = requests.get(f"{self.clob_url}/prices-history", params=params)
        resp.raise_for_status()
        data = resp.json()
        return data.get("history", data) if isinstance(data, dict) else data

    # =====================================================================
    # Positions & trades  (Data API — no auth, public by address)
    # =====================================================================

    def get_positions(self, address: Optional[str] = None) -> list[dict]:
        addr = address or self.config.WALLET_ADDRESS
        resp = requests.get(
            f"{self.data_url}/positions", params={"user": addr}
        )
        resp.raise_for_status()
        return resp.json()

    def get_trades(self, address: Optional[str] = None) -> list[dict]:
        addr = address or self.config.WALLET_ADDRESS
        resp = requests.get(
            f"{self.data_url}/trades", params={"user": addr}
        )
        resp.raise_for_status()
        return resp.json()

    # =====================================================================
    # Trading  (CLOB API — L2 auth)
    # =====================================================================

    def get_open_orders(self) -> list[dict]:
        path = "/orders"
        headers = self._l2_headers("GET", path)
        resp = requests.get(f"{self.clob_url}{path}", headers=headers)
        resp.raise_for_status()
        return resp.json()

    def place_order(self, order_payload: dict) -> dict:
        """
        Post a signed order to the CLOB.

        order_payload should be a dict with: order (signed), owner, orderType, etc.
        For simplified usage, see place_limit_order / place_market_order.
        """
        path = "/order"
        body = json.dumps(order_payload)
        headers = self._l2_headers("POST", path, body)
        headers["Content-Type"] = "application/json"
        resp = requests.post(f"{self.clob_url}{path}", headers=headers, data=body)
        resp.raise_for_status()
        return resp.json()

    def cancel_order(self, order_id: str) -> dict:
        path = f"/order/{order_id}"
        headers = self._l2_headers("DELETE", path)
        resp = requests.delete(f"{self.clob_url}{path}", headers=headers)
        resp.raise_for_status()
        return resp.json()

    def cancel_all_orders(self) -> dict:
        path = "/cancel-all"
        headers = self._l2_headers("DELETE", path)
        resp = requests.delete(f"{self.clob_url}{path}", headers=headers)
        resp.raise_for_status()
        return resp.json()
