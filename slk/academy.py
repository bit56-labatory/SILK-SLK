from typing import Dict

ACADEMY_CURRICULUM: Dict[str, dict] = {
    "mod1": {
        "title": "1. Personal Finance & Stable Value (sUSD)",
        "grant_usd": 20.0,
        "summary": (
            "Track cash flow before investing: cover fixed essentials first, keep a liquid "
            "emergency reserve, and separate daily spending money from volatile assets. "
            "Silk Pay uses 1:1 reserved sUSD so lunch, transit, and textbook funds keep a "
            "predictable $1.00 unit value at checkout while compounding happens in long-term accounts."
        ),
        "market_lab": "Open Silk Pay, check your sUSD balance, and send a $5.00 sUSD test payment.",
        "question": "Why does Silk Pay use 1:1 reserved sUSD for everyday spending instead of a floating coin?",
        "options": [
            "So $25.00 set aside for books or groceries stays worth $25.00 at checkout",
            "Because sUSD has no reserve backing behind it",
            "To slow settlement down to 3 business days",
        ],
        "correct_index": 0,
    },
    "mod2": {
        "title": "2. Stocks, Ownership & Market Indices",
        "grant_usd": 20.0,
        "summary": (
            "A stock represents partial ownership in a business. Market cap equals share price "
            "multiplied by total shares outstanding—so a $20 stock can be a larger company than "
            "a $300 stock. Broad indices group many companies to spread single-company risk, and "
            "stock prices react to earnings growth, cash flow, and interest rates."
        ),
        "market_lab": "Compare two assets in Silk Markets by dollar market value rather than unit price alone.",
        "question": "Company A has 100M shares at $20; Company B has 2M shares at $300. Which is worth more?",
        "options": [
            "Company B ($600M market cap)",
            "Company A ($2.0B market cap)",
            "Both have the exact same market value",
        ],
        "correct_index": 1,
    },
    "mod3": {
        "title": "3. Currencies & FX Pairs (SLK/USD & SLK/GBP)",
        "grant_usd": 20.0,
        "summary": (
            "Currencies always trade in pairs written BASE / QUOTE. The quote tells you how many "
            "units of the second currency buy 1 unit of the first. On SLK/USD = 0.50, 1 SLK buys "
            "$0.50 USD. If USD strengthens against SLK while SLK stays flat, the quoted SLK/USD "
            "number drops. Always check the bid-ask spread and slippage before placing an order."
        ),
        "market_lab": "Open Markets and compare SLK/USD against SLK/GBP side by side.",
        "question": "If SLK/GBP is quoted at 0.40, what does that quote mean?",
        "options": [
            "1 GBP buys 0.40 SLK",
            "1 SLK buys 0.40 GBP",
            "Every trade charges a 40% fee",
        ],
        "correct_index": 1,
    },
    "mod4": {
        "title": "4. Commodities & Gold Liquidity (SLK/XAU)",
        "grant_usd": 20.0,
        "summary": (
            "Gold (ticker XAU) is priced per troy ounce and trades globally as a scarce commodity "
            "hedge against currency debasement. In a constant-product AMM pool (x * y = k), buying "
            "SLK with gold adds XAU to the pool and removes SLK, making SLK scarcer in the pool "
            "and raising the SLK/XAU price automatically."
        ),
        "market_lab": "Place a small BUY order on SLK/XAU in Markets and watch the SLK/USD spot tick update.",
        "question": "In an x * y = k SLK/XAU pool, what happens right after traders deposit gold to buy SLK?",
        "options": [
            "XAU reserve rises, SLK reserve falls, and SLK's price per ounce rises",
            "Both reserves shrink by the exact same amount",
            "The price stays permanently frozen",
        ],
        "correct_index": 0,
    },
    "mod5": {
        "title": "5. Position Sizing, Risk & AI Security",
        "grant_usd": 20.0,
        "summary": (
            "Professional traders size positions around maximum loss, often risking no more than "
            "1% to 2% of total account equity on a single trade and avoiding borrowed leverage on "
            "volatile pairs. On Silk, deterministic AI Mempool Sentinel scoring adds a second layer "
            "by quarantining flash-drain exploits before block finality."
        ),
        "market_lab": "Calculate 1% of your current Silk portfolio value before placing any trade in Markets.",
        "question": "With a $1,000 portfolio and a strict 2% max risk rule, what is the largest loss allowed on one trade?",
        "options": [
            "$200.00",
            "$20.00",
            "$2.00",
        ],
        "correct_index": 1,
    },
}
