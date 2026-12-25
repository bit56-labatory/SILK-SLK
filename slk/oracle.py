import json
import sqlite3
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, List
from urllib.parse import urlunsplit

@dataclass
class SilkLiquidityEngine:
    """Live Multi-Crypto + Gold (XAU) Price Oracle & SLK/XAU AMM Pool."""

    conn: sqlite3.Connection
    slk_reserve: float = 1_000_000.0
    xau_reserve_oz: float = 188.679245
    xau_usd_price: float = 2_650.00
    gbp_usd_rate: float = 1.27
    swap_fee_rate: float = 0.003
    fees_collected_usd: float = 0.0
    last_feed_fetch: float = 0.0
    feed_source: str = "Cached Reference Oracle"
    price_history: List[float] = field(
        default_factory=lambda: [0.46, 0.475, 0.47, 0.488, 0.492, 0.50]
    )

    crypto_prices_usd: Dict[str, float] = field(
        default_factory=lambda: {
            "BTC": 96_500.00,
            "ETH": 3_420.00,
            "SOL": 215.00,
            "XRP": 2.45,
            "ADA": 0.98,
            "AVAX": 42.50,
            "LINK": 24.80,
        }
    )

    def __post_init__(self):
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS user_assets (
                    address TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    balance REAL NOT NULL DEFAULT 0.0 CHECK (balance >= 0.0),
                    PRIMARY KEY (address, symbol)
                );
                CREATE TABLE IF NOT EXISTS app_activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    address TEXT NOT NULL,
                    category TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    usd_value REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS completed_quizzes (
                    address TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    PRIMARY KEY (address, module_id)
                );
                """
            )
        self.refresh_live_feeds()
    def refresh_live_feeds(self):
        """Polls Binance ticker first, then Coinbase spot; retries right away if 0 return."""
        now = time.time()
        if self.last_feed_fetch > 0 and (now - self.last_feed_fetch) < 45.0:
            return

        binance_host = ".".join(["api", "binance", "com"])
        coinbase_host = ".".join(["api", "coinbase", "com"])
        pair_map = {
            "BTCUSDT": "BTC",
            "ETHUSDT": "ETH",
            "SOLUSDT": "SOL",
            "XRPUSDT": "XRP",
            "ADAUSDT": "ADA",
            "AVAXUSDT": "AVAX",
            "LINKUSDT": "LINK",
            "PAXGUSDT": "PAXG",
        }
        fetched = 0
        try:
            url = urlunsplit(("https", binance_host, "/api/v3/ticker/price", "", ""))
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                rows = json.loads(resp.read().decode("utf-8"))
            for row in rows:
                sym = pair_map.get(row.get("symbol", ""))
                if not sym:
                    continue
                price = float(row["price"])
                if sym == "PAXG":
                    self.xau_usd_price = price
                else:
                    self.crypto_prices_usd[sym] = price
                fetched += 1
        except Exception:
            for sym in pair_map.values():
                try:
                    cb_url = urlunsplit(("https", coinbase_host, f"/v2/prices/{sym}-USD/spot", "", ""))
                    req = urllib.request.Request(cb_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        price = float(json.loads(resp.read().decode("utf-8"))["data"]["amount"])
                    if sym == "PAXG":
                        self.xau_usd_price = price
                    else:
                        self.crypto_prices_usd[sym] = price
                    fetched += 1
                except Exception:
                    continue
        try:
            fx_host = ".".join(["api", "frankfurter", "dev"])
            fx_url = urlunsplit(("https", fx_host, "/v1/latest", "base=GBP&symbols=USD", ""))
            fx_req = urllib.request.Request(fx_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(fx_req, timeout=3) as fx_resp:
                fx_rate = float(json.loads(fx_resp.read().decode("utf-8"))["rates"]["USD"])
            if 0.5 < fx_rate < 3.0:
                self.gbp_usd_rate = round(fx_rate, 4)
        except Exception:
            pass

        if fetched > 0:
            self.last_feed_fetch = now
            self.feed_source = f"Live Market Feed ({fetched}/{len(pair_map)} pairs active)"
        else:
            self.last_feed_fetch = 0.0
            self.feed_source = "Live Browser Sync Ready"

    def _record_price_tick(self):
        xau_per_slk = self.xau_reserve_oz / self.slk_reserve
        slk_usd = round(xau_per_slk * self.xau_usd_price, 4)
        self.price_history.append(slk_usd)
        if len(self.price_history) > 24:
            self.price_history.pop(0)
    def ensure_user_portfolio(self, address: str, default_susd: float = 250.0):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM user_assets WHERE address = ?;", (address,))
        if cur.fetchone()["cnt"] == 0:
            with self.conn:
                all_syms = [("sUSD", default_susd), ("XAU", 0.0)] + [
                    (sym, 0.0) for sym in self.crypto_prices_usd.keys()
                ]
                for sym, bal in all_syms:
                    self.conn.execute(
                        "INSERT INTO user_assets (address, symbol, balance) VALUES (?, ?, ?);",
                        (address, sym, bal),
                    )

    def get_portfolio(self, address: str, slk_balance: float) -> dict:
        self.ensure_user_portfolio(address)
        self.refresh_live_feeds()
        cur = self.conn.cursor()
        cur.execute("SELECT symbol, balance FROM user_assets WHERE address = ?;", (address,))
        assets = {row["symbol"]: round(float(row["balance"]), 6) for row in cur.fetchall()}
        rates = self.get_market_rates()

        slk_usd_val = slk_balance * rates["slk_usd"]
        xau_usd_val = assets.get("XAU", 0.0) * self.xau_usd_price
        susd_val = assets.get("sUSD", 0.0)
        crypto_usd_total = sum(
            assets.get(sym, 0.0) * price for sym, price in self.crypto_prices_usd.items()
        )
        total_usd = round(susd_val + slk_usd_val + xau_usd_val + crypto_usd_total, 2)
        return {
            "address": address,
            "total_usd": total_usd,
            "sUSD": round(susd_val, 2),
            "SLK": round(slk_balance, 4),
            "SLK_usd": round(slk_usd_val, 2),
            "XAU_oz": round(assets.get("XAU", 0.0), 6),
            "XAU_usd": round(xau_usd_val, 2),
            "crypto_usd_total": round(crypto_usd_total, 2),
            "holdings": assets,
        }

    def credit_susd(self, address: str, amount_usd: float, reason: str):
        self.ensure_user_portfolio(address)
        with self.conn:
            self.conn.execute(
                "UPDATE user_assets SET balance = balance + ? WHERE address = ? AND symbol = 'sUSD';",
                (amount_usd, address),
            )
            self.conn.execute(
                "INSERT INTO app_activity (timestamp, address, category, summary, usd_value) VALUES (datetime('now'), ?, 'GRANT', ?, ?);",
                (address, reason, amount_usd),
            )

    def spend_susd(self, sender_addr: str, recipient_addr: str, amount_usd: float, note: str):
        if amount_usd <= 0:
            raise ValueError("Payment amount must be greater than $0.00.")
        self.ensure_user_portfolio(sender_addr)
        self.ensure_user_portfolio(recipient_addr)
        cur = self.conn.cursor()
        cur.execute("SELECT balance FROM user_assets WHERE address = ? AND symbol = 'sUSD';", (sender_addr,))
        bal = float(cur.fetchone()["balance"])
        if bal < amount_usd:
            raise ValueError(f"Insufficient sUSD balance (${bal:.2f} < ${amount_usd:.2f}).")
        with self.conn:
            self.conn.execute("UPDATE user_assets SET balance = balance - ? WHERE address = ? AND symbol = 'sUSD';", (amount_usd, sender_addr))
            self.conn.execute("UPDATE user_assets SET balance = balance + ? WHERE address = ? AND symbol = 'sUSD';", (amount_usd, recipient_addr))
            self.conn.execute(
                "INSERT INTO app_activity (timestamp, address, category, summary, usd_value) VALUES (datetime('now'), ?, 'SILK_PAY', ?, ?);",
                (sender_addr, f"Sent ${amount_usd:.2f} sUSD ({note})", amount_usd),
            )

    def get_market_rates(self) -> dict:
        self.refresh_live_feeds()
        slk_per_xau = self.slk_reserve / self.xau_reserve_oz
        xau_per_slk = self.xau_reserve_oz / self.slk_reserve
        slk_usd = xau_per_slk * self.xau_usd_price
        slk_gbp = slk_usd / self.gbp_usd_rate
        tvl_usd = (self.slk_reserve * slk_usd) + (self.xau_reserve_oz * self.xau_usd_price)
        return {
            "pair": "SLK/XAU",
            "feed_source": self.feed_source,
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
            "price_history": self.price_history,
            "crypto_pairs": {f"{sym}/sUSD": price for sym, price in self.crypto_prices_usd.items()},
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
        self._record_price_tick()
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
        self._record_price_tick()
        return {
            "side": "SELL_SLK_FOR_GOLD",
            "slk_in": round(slk_in, 2),
            "xau_out_oz": round(xau_out, 6),
            "usd_value": round(xau_out * self.xau_usd_price, 2),
            "rates": self.get_market_rates(),
        }

    def execute_user_trade(self, address: str, pair: str, side: str, usd_amount: float) -> dict:
        if usd_amount <= 0:
            raise ValueError("Order amount must be greater than $0.")
        self.ensure_user_portfolio(address)
        self.refresh_live_feeds()
        fee_usd = round(usd_amount * 0.002, 4)

        target_sym = "XAU" if pair == "SLK/XAU" else pair.split("/")[0]
        if target_sym != "XAU" and target_sym not in self.crypto_prices_usd:
            raise ValueError(f"Unsupported pair: {pair}")

        unit_price = self.xau_usd_price if target_sym == "XAU" else self.crypto_prices_usd[target_sym]
        cur = self.conn.cursor()

        if side == "BUY":
            cur.execute("SELECT balance FROM user_assets WHERE address = ? AND symbol = 'sUSD';", (address,))
            susd_bal = float(cur.fetchone()["balance"])
            if susd_bal < usd_amount:
                raise ValueError(f"Insufficient sUSD (${susd_bal:.2f} < ${usd_amount:.2f}).")
            qty = round((usd_amount - fee_usd) / unit_price, 6)
            if target_sym == "XAU":
                self.swap_xau_for_slk(qty)
            with self.conn:
                self.conn.execute("UPDATE user_assets SET balance = balance - ? WHERE address = ? AND symbol = 'sUSD';", (usd_amount, address))
                self.conn.execute(
                    """
                    INSERT INTO user_assets (address, symbol, balance) VALUES (?, ?, ?)
                    ON CONFLICT(address, symbol) DO UPDATE SET balance = balance + excluded.balance;
                    """,
                    (address, target_sym, qty),
                )
                self.conn.execute(
                    "INSERT INTO app_activity (timestamp, address, category, summary, usd_value) VALUES (datetime('now'), ?, 'TRADE', ?, ?);",
                    (address, f"Bought {qty} {target_sym} @ ${unit_price:,.2f}", usd_amount),
                )
        else:
            qty_needed = round(usd_amount / unit_price, 6)
            cur.execute("SELECT balance FROM user_assets WHERE address = ? AND symbol = ?;", (address, target_sym))
            row = cur.fetchone()
            asset_bal = float(row["balance"]) if row else 0.0
            if asset_bal < qty_needed:
                raise ValueError(f"Insufficient {target_sym} ({asset_bal} < {qty_needed}).")
            net_usd = round(usd_amount - fee_usd, 2)
            with self.conn:
                self.conn.execute("UPDATE user_assets SET balance = balance - ? WHERE address = ? AND symbol = ?;", (qty_needed, address, target_sym))
                self.conn.execute("UPDATE user_assets SET balance = balance + ? WHERE address = ? AND symbol = 'sUSD';", (net_usd, address))
                self.conn.execute(
                    "INSERT INTO app_activity (timestamp, address, category, summary, usd_value) VALUES (datetime('now'), ?, 'TRADE', ?, ?);",
                    (address, f"Sold {qty_needed} {target_sym} for ${net_usd:.2f} sUSD", net_usd),
                )
            qty = qty_needed

        self.fees_collected_usd += fee_usd
        return {"pair": pair, "side": side, "price_usd": unit_price, "quantity": qty, "asset": target_sym, "usd_total": usd_amount}
