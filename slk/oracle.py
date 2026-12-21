from dataclasses import dataclass, field
from typing import Dict

@dataclass
class SilkLiquidityEngine:
    """Unified SLK/XAU (Gold), SLK/USD, sUSD & Multi-Crypto Market Engine."""

    slk_reserve: float = 1_000_000.0
    xau_reserve_oz: float = 188.679245
    xau_usd_price: float = 2_650.00
    gbp_usd_rate: float = 1.27
    swap_fee_rate: float = 0.003
    fees_collected_usd: float = 0.0

    # Reference spot prices for multi-crypto trading pairs against sUSD
    crypto_prices_usd: Dict[str, float] = field(
        default_factory=lambda: {
            "BTC": 96_500.00,
            "ETH": 3_420.00,
            "SOL": 215.00,
        }
    )

    def get_market_rates(self) -> dict:
        slk_per_xau = self.slk_reserve / self.xau_reserve_oz
        xau_per_slk = self.xau_reserve_oz / self.slk_reserve
        slk_usd = xau_per_slk * self.xau_usd_price
        slk_gbp = slk_usd / self.gbp_usd_rate
        tvl_usd = (self.slk_reserve * slk_usd) + (self.xau_reserve_oz * self.xau_usd_price)

        return {
            "pair": "SLK/XAU",
            "susd_peg": 1.00,
            "slk_usd": round(slk_usd, 4),
            "slk_gbp": round(slk_gbp, 4),
            "xau_usd": round(self.xau_usd_price, 2),
            "slk_per_xau": round(slk_per_xau, 2),
            "xau_per_slk": round(xau_per_slk, 8),
            "slk_reserve": round(self.slk_reserve, 2),
            "xau_reserve_oz": round(self.xau_reserve_oz, 4),
            "pool_tvl_usd": round(tvl_usd, 2),
            "fees_collected_usd": round(self.fees_collected_usd, 2),
            "crypto_pairs": {
                "BTC/sUSD": self.crypto_prices_usd["BTC"],
                "ETH/sUSD": self.crypto_prices_usd["ETH"],
                "SOL/sUSD": self.crypto_prices_usd["SOL"],
            },
        }

    def swap_xau_for_slk(self, xau_oz_in: float) -> dict:
        if xau_oz_in <= 0:
            raise ValueError("Gold input must be greater than 0 oz.")
        fee_oz = xau_oz_in * self.swap_fee_rate
        net_xau_in = xau_oz_in - fee_oz
        k = self.slk_reserve * self.xau_reserve_oz

        new_xau = self.xau_reserve_oz + net_xau_in
        new_slk = k / new_xau
        slk_out = self.slk_reserve - new_slk

        self.xau_reserve_oz = new_xau
        self.slk_reserve = new_slk
        self.fees_collected_usd += fee_oz * self.xau_usd_price

        return {
            "side": "BUY_SLK_WITH_GOLD",
            "xau_in_oz": round(xau_oz_in, 4),
            "slk_out": round(slk_out, 2),
            "usd_value": round(xau_oz_in * self.xau_usd_price, 2),
            "rates": self.get_market_rates(),
        }

    def swap_slk_for_xau(self, slk_in: float) -> dict:
        if slk_in <= 0:
            raise ValueError("SLK input must be greater than 0.")
        fee_slk = slk_in * self.swap_fee_rate
        net_slk_in = slk_in - fee_slk
        k = self.slk_reserve * self.xau_reserve_oz

        new_slk = self.slk_reserve + net_slk_in
        new_xau = k / new_slk
        xau_out = self.xau_reserve_oz - new_xau

        slk_usd_before = (self.xau_reserve_oz / self.slk_reserve) * self.xau_usd_price
        self.slk_reserve = new_slk
        self.xau_reserve_oz = new_xau
        self.fees_collected_usd += fee_slk * slk_usd_before

        return {
            "side": "SELL_SLK_FOR_GOLD",
            "slk_in": round(slk_in, 2),
            "xau_out_oz": round(xau_out, 6),
            "usd_value": round(xau_out * self.xau_usd_price, 2),
            "rates": self.get_market_rates(),
        }

    def execute_market_order(self, pair: str, side: str, usd_amount: float) -> dict:
        if usd_amount <= 0:
            raise ValueError("Order amount must be greater than $0.")
        rates = self.get_market_rates()
        fee_usd = round(usd_amount * 0.002, 4)
        self.fees_collected_usd += fee_usd

        if pair == "SLK/USD":
            price = rates["slk_usd"]
            qty = round((usd_amount - fee_usd) / price, 4)
            # Nudge pool slightly to simulate real order-book/AMM price impact
            if side == "BUY":
                self.slk_reserve = max(10_000.0, self.slk_reserve - qty * 0.25)
            else:
                self.slk_reserve += qty * 0.25
            return {"pair": pair, "side": side, "price_usd": price, "quantity": qty, "asset": "SLK", "usd_total": usd_amount, "fee_usd": fee_usd, "rates": self.get_market_rates()}

        if pair == "SLK/XAU":
            if side == "BUY":
                oz_in = usd_amount / self.xau_usd_price
                res = self.swap_xau_for_slk(oz_in)
                return {"pair": pair, "side": side, "price_usd": rates["slk_usd"], "quantity": res["slk_out"], "asset": "SLK (via XAU)", "usd_total": usd_amount, "fee_usd": fee_usd, "rates": res["rates"]}
            else:
                slk_in = usd_amount / rates["slk_usd"]
                res = self.swap_slk_for_xau(slk_in)
                return {"pair": pair, "side": side, "price_usd": self.xau_usd_price, "quantity": res["xau_out_oz"], "asset": "oz XAU", "usd_total": usd_amount, "fee_usd": fee_usd, "rates": res["rates"]}

        base_symbol = pair.split("/")[0]
        if base_symbol in self.crypto_prices_usd:
            price = self.crypto_prices_usd[base_symbol]
            qty = round((usd_amount - fee_usd) / price, 6)
            return {"pair": pair, "side": side, "price_usd": price, "quantity": qty, "asset": base_symbol, "usd_total": usd_amount, "fee_usd": fee_usd, "rates": self.get_market_rates()}

        raise ValueError(f"Unsupported trading pair: {pair}")
