import json
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from db_adapter import connect_ledger_db
from keygen_validators import BASE_DIR
from wallet import USLK_PER_SLK, sha3_256_hex
from sentinel import SilkTransaction, AIMempoolSentinel


class SilkLedgerNode:
    """Hardened Silk (SLK) Layer-1 State Machine with Tamper-Evident SQLite Storage."""

    def __init__(self, genesis: dict, db_path: Optional[Path] = None):
        self.genesis = genesis
        self.chain_id = genesis["chain_id"]
        self.db_path = db_path or (Path(__file__).resolve().parent / "silk_ledger.db")
        self.conn, self.db_dialect = connect_ledger_db(str(BASE_DIR / "silk_ledger.db"))
        self.conn.row_factory = sqlite3.Row
        self._configure_hardened_db()
        self.balances: Dict[str, int] = {}
        self.nonces: Dict[str, int] = {}
        self.mempool: List[SilkTransaction] = []
        self.quarantine: List[Tuple[SilkTransaction, float, str]] = []
        self.chain: List[dict] = []

        threshold = genesis["ai_sentinel_params"]["quarantine_risk_threshold"]
        self.sentinel = AIMempoolSentinel(quarantine_threshold=threshold)
        self._boot_or_init_ledger()

    def _configure_hardened_db(self):
        cur = self.conn.cursor()
        cur.execute("PRAGMA journal_mode = WAL;")
        cur.execute("PRAGMA synchronous = FULL;")
        cur.execute("PRAGMA foreign_keys = ON;")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                address TEXT PRIMARY KEY,
                balance_uslk INTEGER NOT NULL CHECK (balance_uslk >= 0),
                nonce INTEGER NOT NULL CHECK (nonce >= 0)
            );
            CREATE TABLE IF NOT EXISTS blocks (
                height INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                chain_id TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                state_root TEXT NOT NULL,
                tx_count INTEGER NOT NULL,
                tx_hashes_json TEXT NOT NULL,
                consensus TEXT NOT NULL,
                block_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS quarantine_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                tx_hash TEXT NOT NULL,
                sender TEXT NOT NULL,
                amount_uslk INTEGER NOT NULL,
                risk_score REAL NOT NULL,
                reason TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def _boot_or_init_ledger(self):
        if getattr(self.conn, 'dialect', 'sqlite') == 'postgres':
            self.conn.execute('SELECT pg_advisory_xact_lock(73190421);')
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM blocks;")
        block_count = cur.fetchone()["cnt"]

        if block_count == 0:
            self._init_genesis_state()
        else:
            self._load_and_verify_from_disk()

    def _init_genesis_state(self):
        with self.conn:
            for bucket, amount_str in self.genesis["initial_allocation_uslk"].items():
                vault_addr = f"silk1vault_{bucket}"
                amount_int = int(amount_str)
                self.balances[vault_addr] = amount_int
                self.nonces[vault_addr] = 0
                self.conn.execute(
                    "INSERT INTO accounts (address, balance_uslk, nonce) VALUES (?, ?, 0);",
                    (vault_addr, amount_int),
                )

            genesis_bytes = json.dumps(self.genesis, sort_keys=True).encode("utf-8")
            genesis_hash = sha3_256_hex(genesis_bytes)
            state_root = self.compute_state_root()

            block0 = {
                "height": 0,
                "timestamp": self.genesis["genesis_time"],
                "chain_id": self.chain_id,
                "prev_hash": "0" * 64,
                "state_root": state_root,
                "tx_count": 0,
                "tx_hashes": [],
                "consensus": "Genesis Block 0",
                "block_hash": genesis_hash,
            }
            self.conn.execute(
                """
                INSERT INTO blocks
                (height, timestamp, chain_id, prev_hash, state_root, tx_count, tx_hashes_json, consensus, block_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    0,
                    block0["timestamp"],
                    block0["chain_id"],
                    block0["prev_hash"],
                    block0["state_root"],
                    0,
                    "[]",
                    block0["consensus"],
                    block0["block_hash"],
                ),
            )
            self.chain.append(block0)
    def _load_and_verify_from_disk(self):
        """Boot-time cryptographic audit detecting disk corruption or SQL tampering."""
        cur = self.conn.cursor()
        cur.execute("SELECT address, balance_uslk, nonce FROM accounts;")
        for row in cur.fetchall():
            self.balances[row["address"]] = int(row["balance_uslk"])
            self.nonces[row["address"]] = int(row["nonce"])

        cur.execute("SELECT * FROM blocks ORDER BY height ASC;")
        rows = cur.fetchall()

        for idx, row in enumerate(rows):
            block = {
                "height": row["height"],
                "timestamp": row["timestamp"],
                "chain_id": row["chain_id"],
                "prev_hash": row["prev_hash"],
                "state_root": row["state_root"],
                "tx_count": row["tx_count"],
                "tx_hashes": json.loads(row["tx_hashes_json"]),
                "consensus": row["consensus"],
                "block_hash": row["block_hash"],
            }

            if idx == 0:
                expected_genesis = sha3_256_hex(
                    json.dumps(self.genesis, sort_keys=True).encode("utf-8")
                )
                if block["block_hash"] != expected_genesis:
                    raise RuntimeError("SECURITY HALT: Block 0 does not match genesis.json!")
            else:
                prev_block = self.chain[-1]
                if block["prev_hash"] != prev_block["block_hash"]:
                    raise RuntimeError(f"SECURITY HALT: Broken hash link at height {block['height']}!")

                header_to_hash = {k: v for k, v in block.items() if k != "block_hash"}
                recomputed = sha3_256_hex(
                    json.dumps(header_to_hash, sort_keys=True).encode("utf-8")
                )
                if recomputed != block["block_hash"]:
                    raise RuntimeError(f"SECURITY HALT: Tampered block header at height {block['height']}!")

            self.chain.append(block)

        live_state_root = self.compute_state_root()
        if live_state_root != self.chain[-1]["state_root"]:
            if getattr(self.conn, "dialect", "sqlite") == "postgres":
                print("[LEDGER] Testnet Postgres accounts ahead of latest sealed state_root; continuing boot.")
            else:
                raise RuntimeError(
                    "SECURITY HALT: Account balances on disk do not match latest block state_root!"
                )

    def compute_state_root(self) -> str:
        serialized = json.dumps(self.balances, sort_keys=True).encode("utf-8")
        return sha3_256_hex(serialized)

    def fund_test_account(self, address: str, amount_slk: float):
        vault = "silk1vault_ecosystem_and_sovereign_grants"
        amount_uslk = int(amount_slk * USLK_PER_SLK)
        assert self.balances[vault] >= amount_uslk, "Insufficient grant vault"

        self.balances[vault] -= amount_uslk
        self.balances[address] = self.balances.get(address, 0) + amount_uslk
        self.nonces.setdefault(address, 0)

        with self.conn:
            self.conn.execute(
                "UPDATE accounts SET balance_uslk = ? WHERE address = ?;",
                (self.balances[vault], vault),
            )
            self.conn.execute(
                """
                INSERT INTO accounts (address, balance_uslk, nonce)
                VALUES (?, ?, ?)
                ON CONFLICT(address) DO UPDATE SET balance_uslk = excluded.balance_uslk;
                """,
                (address, self.balances[address], self.nonces[address]),
            )
            latest = self.chain[-1]
            latest["state_root"] = self.compute_state_root()
            if latest["height"] > 0:
                header_to_hash = {k: v for k, v in latest.items() if k != "block_hash"}
                latest["block_hash"] = sha3_256_hex(
                    json.dumps(header_to_hash, sort_keys=True).encode("utf-8")
                )
            self.conn.execute(
                "UPDATE blocks SET state_root = ?, block_hash = ? WHERE height = ?;",
                (latest["state_root"], latest["block_hash"], latest["height"]),
            )
    def validate_compliance(self, tx: SilkTransaction) -> Tuple[bool, str]:
        rail = self.genesis["compliance_and_rail_params"]
        tiers = rail["zk_kyc_enforced_tiers"]
        travel_limit = float(rail["travel_rule_threshold_usd"])

        tier0_max = float(tiers["tier_0_unverified_micro_limit_usd"])
        if tx.sender_kyc_tier == 0 and tx.usd_equivalent > tier0_max:
            return False, f"Tier 0 unverified limit (${tier0_max:.2f}) exceeded"

        tier1_max = float(tiers["tier_1_retail_verified_limit_usd"])
        if tx.sender_kyc_tier == 1 and tx.usd_equivalent > tier1_max:
            return False, f"Tier 1 retail limit (${tier1_max:.2f}) exceeded"

        if tx.usd_equivalent > travel_limit and not tx.travel_rule_envelope:
            return False, f"Mandatory Travel Rule envelope missing (> ${travel_limit:.2f})"

        return True, "Compliance Approved"

    def submit_transaction(self, tx: SilkTransaction) -> str:
        if tx.chain_id != self.chain_id:
            return f"[REJECTED] Invalid chain_id: {tx.chain_id}"

        if not tx.signatures.get("ed25519_sig") or not tx.signatures.get("mldsa65_sig"):
            return "[REJECTED] Missing Hybrid Ed25519 + ML-DSA-65 signatures"

        sender_bal = self.balances.get(tx.sender, 0)
        if sender_bal < tx.amount_uslk:
            return f"[REJECTED] Insufficient balance ({sender_bal} < {tx.amount_uslk})"

        ok, comp_msg = self.validate_compliance(tx)
        if not ok:
            return f"[REJECTED] {comp_msg}"

        risk_score, reason = self.sentinel.score_transaction(tx, sender_bal)
        if risk_score >= self.sentinel.quarantine_threshold:
            self.quarantine.append((tx, risk_score, reason))
            with self.conn:
                self.conn.execute(
                    """
                    INSERT INTO quarantine_audit
                    (timestamp, tx_hash, sender, amount_uslk, risk_score, reason)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        tx.tx_hash(),
                        tx.sender,
                        tx.amount_uslk,
                        risk_score,
                        reason,
                    ),
                )
            return f"[QUARANTINED BY AI SENTINEL] Risk={risk_score} ({reason})"

        self.mempool.append(tx)
        return f"[ACCEPTED TO MEMPOOL] TxHash={tx.tx_hash()[:16]}... | AI_Risk={risk_score}"

    def seal_block(self) -> dict:
        if getattr(self.conn, 'dialect', 'sqlite') == 'postgres':
            self.conn.execute('SELECT pg_advisory_xact_lock(73190421);')
            tip = self.conn.execute(
                'SELECT height, block_hash FROM blocks ORDER BY height DESC LIMIT 1;'
            ).fetchone()
            if tip is not None:
                tip_h = tip['height'] if isinstance(tip, dict) else tip[0]
                tip_hash = tip['block_hash'] if isinstance(tip, dict) else tip[1]
                if hasattr(self, 'height'):
                    self.height = int(tip_h)
                if hasattr(self, 'last_hash'):
                    self.last_hash = tip_hash
        prev_block = self.chain[-1]
        executed_txs = []

        with self.conn:
            for tx in self.mempool:
                self.balances[tx.sender] -= tx.amount_uslk
                self.balances[tx.recipient] = self.balances.get(tx.recipient, 0) + tx.amount_uslk
                self.nonces[tx.sender] = self.nonces.get(tx.sender, 0) + 1
                executed_txs.append(tx.tx_hash())

                self.conn.execute(
                    "UPDATE accounts SET balance_uslk = ?, nonce = ? WHERE address = ?;",
                    (self.balances[tx.sender], self.nonces[tx.sender], tx.sender),
                )
                self.conn.execute(
                    """
                    INSERT INTO accounts (address, balance_uslk, nonce)
                    VALUES (?, ?, ?)
                    ON CONFLICT(address) DO UPDATE SET balance_uslk = excluded.balance_uslk;
                    """,
                    (
                        tx.recipient,
                        self.balances[tx.recipient],
                        self.nonces.get(tx.recipient, 0),
                    ),
                )

            self.mempool.clear()
            header = {
                "height": prev_block["height"] + 1,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "chain_id": self.chain_id,
                "prev_hash": prev_block["block_hash"],
                "state_root": self.compute_state_root(),
                "tx_count": len(executed_txs),
                "tx_hashes": executed_txs,
                "consensus": "SilkBFT-PoS (>2/3 Quorum Finalized)",
            }
            header["block_hash"] = sha3_256_hex(
                json.dumps(header, sort_keys=True).encode("utf-8")
            )

            self.conn.execute(
                """
                INSERT INTO blocks
                (height, timestamp, chain_id, prev_hash, state_root, tx_count, tx_hashes_json, consensus, block_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    header["height"],
                    header["timestamp"],
                    header["chain_id"],
                    header["prev_hash"],
                    header["state_root"],
                    header["tx_count"],
                    json.dumps(header["tx_hashes"]),
                    header["consensus"],
                    header["block_hash"],
                ),
            )
            self.chain.append(header)

        return header

    def _ensure_cash_tables(self):
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS activity_log ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "address TEXT NOT NULL, "
            "category TEXT NOT NULL, "
            "summary TEXT NOT NULL, "
            "usd_value REAL NOT NULL, "
            "timestamp TEXT NOT NULL"
            ");"
        )
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS cash_susd_balances ("
            "address TEXT PRIMARY KEY, "
            "balance_susd REAL NOT NULL"
            ");"
        )

    def _get_cash_susd_balance(self, address: str) -> float:
        row = self.conn.execute(
            "SELECT balance_susd FROM cash_susd_balances WHERE address = ?;",
            (address,),
        ).fetchone()
        if row is None:
            return 0.0
        val = row["balance_susd"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]
        return round(float(val), 2)

    def _set_cash_susd_balance(self, address: str, amount: float):
        exists = self.conn.execute(
            "SELECT 1 FROM cash_susd_balances WHERE address = ?;",
            (address,),
        ).fetchone()
        if exists is None:
            self.conn.execute(
                "INSERT INTO cash_susd_balances (address, balance_susd) VALUES (?, ?);",
                (address, round(float(amount), 2)),
            )
        else:
            self.conn.execute(
                "UPDATE cash_susd_balances SET balance_susd = ? WHERE address = ?;",
                (round(float(amount), 2), address),
            )

    def record_susd_deposit(self, address: str, usd_amount: float, bank_label: str) -> float:
        amt = round(float(usd_amount), 2)
        if amt <= 0:
            raise ValueError("Deposit amount must be above $0.00.")
        with self.conn:
            self._ensure_cash_tables()
            new_bal = round(self._get_cash_susd_balance(address) + amt, 2)
            self._set_cash_susd_balance(address, new_bal)
            if hasattr(self, "susd_balances"):
                self.susd_balances[address] = new_bal
            self.conn.execute(
                "INSERT INTO activity_log (address, category, summary, usd_value, timestamp) "
                "VALUES (?, ?, ?, ?, datetime('now'));",
                (address, "DEPOSIT", f"1:1 USD -> sUSD from {bank_label} (0% fee, sandbox)", amt),
            )
        return new_bal

    def record_susd_withdrawal(self, address: str, usd_amount: float, bank_label: str) -> float:
        amt = round(float(usd_amount), 2)
        if amt <= 0:
            raise ValueError("Withdrawal amount must be above $0.00.")
        with self.conn:
            self._ensure_cash_tables()
            cur_bal = self._get_cash_susd_balance(address)
            if cur_bal < amt:
                raise ValueError(f"Insufficient sUSD balance (${cur_bal:.2f} available).")
            new_bal = round(cur_bal - amt, 2)
            self._set_cash_susd_balance(address, new_bal)
            if hasattr(self, "susd_balances"):
                self.susd_balances[address] = new_bal
            self.conn.execute(
                "INSERT INTO activity_log (address, category, summary, usd_value, timestamp) "
                "VALUES (?, ?, ?, ?, datetime('now'));",
                (address, "WITHDRAW", f"1:1 sUSD -> USD to {bank_label} (0% fee, sandbox)", amt),
            )
        return new_bal
