from dataclasses import dataclass

@dataclass
class SilkLiquidityEngine:
    """Simulated SLK/XAU (Gold) AMM Liquidity Pool & FX Oracle."""

    # Seeded at $0.50/SLK vs $2,650.00/oz Gold (XAU) -> $500k SLK + $500k XAU
    slk_reserve: float = 1_000_000.0
    xau_reserve_oz: float = 188.679245
    xau_usd_price: float = 2_650.00
    gbp_usd_rate: float = 1.27
    swap_fee_rate: float = 0.003  # 0.30% LP swap fee
    fees_collected_usd: float = 0.0

    def get_market_rates(self) -> dict:
        slk_per_xau = self.slk_reserve / self.xau_reserve_oz
        xau_per_slk = self.xau_reserve_oz / self.slk_reserve
        slk_usd = xau_per_slk * self.xau_usd_price
        slk_gbp = slk_usd / self.gbp_usd_rate
        tvl_usd = (self.slk_reserve * slk_usd) + (self.xau_reserve_oz * self.xau_usd_price)

        return {
            "pair": "SLK/XAU",
            "slk_usd": round(slk_usd, 4),
            "slk_gbp": round(slk_gbp, 4),
            "xau_usd": round(self.xau_usd_price, 2),
            "slk_per_xau": round(slk_per_xau, 2),
            "xau_per_slk": round(xau_per_slk, 8),
            "slk_reserve": round(self.slk_reserve, 2),
            "xau_reserve_oz": round(self.xau_reserve_oz, 4),
            "pool_tvl_usd": round(tvl_usd, 2),
            "fees_collected_usd": round(self.fees_collected_usd, 2),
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
