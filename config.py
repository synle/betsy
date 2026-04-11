import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Polymarket
    PRIVATE_KEY: str = os.getenv("POLYMARKET_PRIVATE_KEY", "")
    WALLET_ADDRESS: str = os.getenv("POLYMARKET_WALLET_ADDRESS", "")
    FUNDER_ADDRESS: str = os.getenv("POLYMARKET_FUNDER_ADDRESS", "")
    SIGNATURE_TYPE: int = int(os.getenv("POLYMARKET_SIGNATURE_TYPE", "2"))

    # API URLs
    CLOB_URL: str = "https://clob.polymarket.com"
    GAMMA_URL: str = "https://gamma-api.polymarket.com"
    DATA_URL: str = "https://data-api.polymarket.com"
    CHAIN_ID: int = 137  # Polygon mainnet

    # Claude AI
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")

    # Safety
    MAX_BET_SIZE: float = float(os.getenv("MAX_BET_SIZE", "50"))
    MIN_CONFIDENCE: int = int(os.getenv("MIN_CONFIDENCE", "65"))
    DEFAULT_ORDER_TYPE: str = os.getenv("DEFAULT_ORDER_TYPE", "GTC")
    DRY_RUN: bool = os.getenv("DRY_RUN", "true").lower() == "true"
