"""
AI-powered market analysis using Claude.
Evaluates betting odds and recommends entry/exit decisions.
"""

import json
import anthropic

from config import Config

SYSTEM_PROMPT = """\
You are Betsy, an AI betting analyst for Polymarket prediction markets. \
Your job is to analyze markets and provide actionable trading recommendations.

You evaluate:
1. Whether the current market price (implied probability) is mispriced
2. The strength of evidence for each outcome
3. Risk/reward ratio
4. Whether to enter, hold, or exit a position

You MUST respond with valid JSON matching this schema:
{
  "recommendation": "BUY_YES" | "BUY_NO" | "SELL_YES" | "SELL_NO" | "HOLD" | "SKIP",
  "confidence": <0-100>,
  "fair_value": <0.0-1.0>,
  "current_price": <0.0-1.0>,
  "edge": <percentage difference between fair value and current price>,
  "size_suggestion": "small" | "medium" | "large",
  "reasoning": "<2-4 sentence explanation>",
  "risk_factors": ["<risk 1>", "<risk 2>"],
  "exit_strategy": "<when to close the position>"
}

Rules:
- "edge" = abs(fair_value - current_price) / current_price * 100
- Only recommend BUY when edge > 5%
- "small" = 5-15% of max bet, "medium" = 15-40%, "large" = 40-80%
- Be conservative. When uncertain, recommend SKIP
- Consider liquidity - thin books mean higher slippage
- Factor in time to resolution - closer events have less uncertainty
"""


class AIAnalyzer:
    """Uses Claude to analyze Polymarket betting opportunities."""

    def __init__(self, config: Config):
        self.config = config
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.model = config.ANTHROPIC_MODEL

    def analyze_market(
        self,
        market: dict,
        orderbook: dict | None = None,
        price_history: list[dict] | None = None,
        user_position: dict | None = None,
    ) -> dict:
        """
        Analyze a market and return a trading recommendation.

        Args:
            market: Market data from Gamma API
            orderbook: Order book data from CLOB API
            price_history: Recent price history
            user_position: User's current position in this market (if any)

        Returns:
            AI recommendation dict with confidence, edge, sizing, etc.
        """
        # Build the analysis prompt with all available data
        prompt_parts = []

        # Market info
        question = market.get("question", "Unknown")
        description = market.get("description", "No description")
        outcomes = market.get("outcomes", "")
        outcome_prices = market.get("outcomePrices", "")
        volume = market.get("volume", 0)
        volume_24h = market.get("volume24hr", 0)
        liquidity = market.get("liquidity", 0)
        end_date = market.get("endDate", "Unknown")
        best_bid = market.get("bestBid", "N/A")
        best_ask = market.get("bestAsk", "N/A")

        prompt_parts.append(f"""## Market
- Question: {question}
- Description: {description[:500]}
- Outcomes: {outcomes}
- Current prices: {outcome_prices}
- Best bid: {best_bid} / Best ask: {best_ask}
- Total volume: ${volume:,.0f} | 24h volume: ${volume_24h:,.0f}
- Liquidity: ${liquidity:,.0f}
- End date: {end_date}""")

        # Order book depth
        if orderbook:
            bids = orderbook.get("bids", [])[:5]
            asks = orderbook.get("asks", [])[:5]
            prompt_parts.append(f"""## Order Book (top 5 levels)
- Bids: {json.dumps(bids)}
- Asks: {json.dumps(asks)}""")

        # Price history
        if price_history:
            recent = price_history[-20:]  # last 20 data points
            prompt_parts.append(f"""## Recent Price History
{json.dumps(recent, indent=2)}""")

        # Current position
        if user_position:
            prompt_parts.append(f"""## Your Current Position
{json.dumps(user_position, indent=2)}
Analyze whether to HOLD or EXIT this position.""")
        else:
            prompt_parts.append("## Position: None (evaluating fresh entry)")

        prompt_parts.append(
            "\nAnalyze this market. Return ONLY the JSON object, no markdown fences."
        )

        user_msg = "\n\n".join(prompt_parts)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )

        # Parse the JSON response
        text = response.content[0].text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        return json.loads(text)

    def analyze_portfolio(self, positions: list[dict], markets: list[dict]) -> dict:
        """
        Analyze the entire portfolio and suggest rebalancing.

        Returns overall portfolio assessment and per-position recommendations.
        """
        prompt = f"""## Current Portfolio Positions
{json.dumps(positions, indent=2)}

## Market Details
{json.dumps(markets, indent=2)}

Analyze the portfolio. For each position recommend HOLD, ADD, or EXIT.
Also provide overall portfolio assessment.

Return JSON:
{{
  "overall_assessment": "<1-2 sentences>",
  "total_risk": "low" | "medium" | "high",
  "diversification": "good" | "needs_work" | "poor",
  "positions": [
    {{
      "market": "<question>",
      "recommendation": "HOLD" | "ADD" | "EXIT",
      "reasoning": "<short reason>"
    }}
  ]
}}

Return ONLY the JSON object, no markdown fences."""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        text = response.content[0].text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        return json.loads(text)

    def should_exit(
        self,
        market: dict,
        entry_price: float,
        current_price: float,
        side: str,
    ) -> dict:
        """
        Quick check: should we exit this position now?

        Returns:
            {"exit": bool, "reason": str, "urgency": "low"|"medium"|"high"}
        """
        pnl_pct = ((current_price - entry_price) / entry_price) * 100
        if side.upper() == "NO":
            pnl_pct = -pnl_pct

        prompt = f"""Quick exit analysis:
- Market: {market.get('question', 'Unknown')}
- Side: {side}
- Entry price: ${entry_price:.2f}
- Current price: ${current_price:.2f}
- P&L: {pnl_pct:+.1f}%
- Market end date: {market.get('endDate', 'Unknown')}

Should we exit? Return JSON only:
{{"exit": true/false, "reason": "<short reason>", "urgency": "low"|"medium"|"high"}}"""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=256,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        text = response.content[0].text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        return json.loads(text)
