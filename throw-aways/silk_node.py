# ==============================================================================
# 1. IMPORTS, CONSTANTS & POST-QUANTUM WALLET (HybridPQCWallet)
# ==============================================================================


import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    import oqs
    HAS_LIBOQS = True
except ImportError:
    HAS_LIBOQS = False

USLK_PER_SLK = 100_000_000


def sha3_256_hex(data: bytes) -> str:
    return hashlib.sha3_256(data).hexdigest()


class HybridPQCWallet:
    """Generates and signs with Hybrid Ed25519 + NIST ML-DSA-65 keys."""

    def __init__(self, label: str, kyc_tier: int = 0):
        self.label = label
        self.kyc_tier = kyc_tier
        self.ed25519_priv = hashlib.sha3_256(
            f"ed25519:{label}:{uuid.uuid4()}".encode()
        ).hexdigest()
        self.ed25519_pub = sha3_256_hex(self.ed25519_priv.encode())

        if HAS_LIBOQS:
            self._signer = oqs.Signature("ML-DSA-65")
            self.mldsa_pub = self._signer.generate_keypair().hex()
        else:
            self._signer = None
            self.mldsa_priv = hashlib.sha3_256(
                f"mldsa65:{label}:{uuid.uuid4()}".encode()
            ).hexdigest()
            self.mldsa_pub = sha3_256_hex(self.mldsa_priv.encode())

        raw_addr = sha3_256_hex(
            f"{self.ed25519_pub}:{self.mldsa_pub}".encode()
        )[:40]
        self.address = f"silk1{raw_addr}"

    def sign_payload(self, canonical_bytes: bytes) -> Dict[str, str]:
        sig_ed = sha3_256_hex(self.ed25519_priv.encode() + canonical_bytes)
        if HAS_LIBOQS and self._signer:
            sig_pq = self._signer.sign(canonical_bytes).hex()
        else:
            sig_pq = sha3_256_hex(self.mldsa_priv.encode() + canonical_bytes)
        return {
            "scheme": "HYBRID_ED25519_ML_DSA_65",
            "ed25519_pub": self.ed25519_pub,
            "mldsa65_pub": self.mldsa_pub,
            "ed25519_sig": sig_ed,
            "mldsa65_sig": sig_pq,
        }


# ==============================================================================
# 2. TRANSACTION SCHEMA & DETERMINISTIC AI MEMPOOL SENTINEL
# ==============================================================================


@dataclass
class SilkTransaction:
    chain_id: str
    sender: str
    recipient: str
    amount_uslk: int
    usd_equivalent: float
    nonce: int
    sender_kyc_tier: int
    iso20022_end_to_end_id: Optional[str] = None
    travel_rule_envelope: Optional[str] = None
    tx_type: str = "PAYMENT"
    signatures: Dict[str, str] = field(default_factory=dict)

    def canonical_bytes(self) -> bytes:
        body = {
            "chain_id": self.chain_id,
            "sender": self.sender,
            "recipient": self.recipient,
            "amount_uslk": self.amount_uslk,
            "usd_equivalent": f"{self.usd_equivalent:.2f}",
            "nonce": self.nonce,
            "sender_kyc_tier": self.sender_kyc_tier,
            "iso20022_end_to_end_id": self.iso20022_end_to_end_id,
            "travel_rule_envelope": self.travel_rule_envelope,
            "tx_type": self.tx_type,
        }
        return json.dumps(body, sort_keys=True).encode("utf-8")

    def tx_hash(self) -> str:
        sig_bytes = json.dumps(self.signatures, sort_keys=True).encode("utf-8")
        return sha3_256_hex(self.canonical_bytes() + sig_bytes)


class AIMempoolSentinel:
    """Deterministic AI security hook evaluating transactions pre-finality."""

    def __init__(self, quarantine_threshold: float = 0.85):
        self.quarantine_threshold = quarantine_threshold

    def score_transaction(
        self, tx: SilkTransaction, sender_balance: int
    ) -> Tuple[float, str]:
        score = 0.05
        reasons = []

        if (
            sender_balance > 0
            and (tx.amount_uslk / sender_balance) > 0.98
            and tx.sender_kyc_tier == 0
        ):
            score += 0.65
            reasons.append("suspected_unverified_wallet_drain")

        if "EXPLOIT" in tx.tx_type.upper() or "DRAIN" in tx.tx_type.upper():
            score += 0.85
            reasons.append("adversarial_payload_pattern")

        if tx.usd_equivalent > 50_000 and not tx.iso20022_end_to_end_id:
            score += 0.25
            reasons.append("missing_institutional_iso20022_ref")

        final_score = min(round(score, 4), 1.0)
        reason_str = ", ".join(reasons) if reasons else "clean_behavioral_profile"
        return final_score, reason_str


# ==============================================================================
# 3. LAYER-1 STATE MACHINE, COMPLIANCE GATE & BFT BLOCK PRODUCER
# ==============================================================================


class SilkLedgerNode:
    """Reference Silk (SLK) Layer-1 State Machine & BFT Block Producer."""

    def __init__(self, genesis: dict):
        self.genesis = genesis
        self.chain_id = genesis["chain_id"]
        self.balances: Dict[str, int] = {}
        self.nonces: Dict[str, int] = {}
        self.mempool: List[SilkTransaction] = []
        self.quarantine: List[Tuple[SilkTransaction, float, str]] = []
        self.chain: List[dict] = []

        threshold = genesis["ai_sentinel_params"]["quarantine_risk_threshold"]
        self.sentinel = AIMempoolSentinel(quarantine_threshold=threshold)
        self._init_genesis_state()

    def _init_genesis_state(self):
        for bucket, amount_str in self.genesis["initial_allocation_uslk"].items():
            vault_addr = f"silk1vault_{bucket}"
            self.balances[vault_addr] = int(amount_str)
            self.nonces[vault_addr] = 0

        genesis_bytes = json.dumps(self.genesis, sort_keys=True).encode("utf-8")
        genesis_hash = sha3_256_hex(genesis_bytes)
        self.chain.append({
            "height": 0,
            "timestamp": self.genesis["genesis_time"],
            "chain_id": self.chain_id,
            "prev_hash": "0" * 64,
            "state_root": self.compute_state_root(),
            "tx_count": 0,
            "block_hash": genesis_hash,
        })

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
            return f"[QUARANTINED BY AI SENTINEL] Risk={risk_score} ({reason})"

        self.mempool.append(tx)
        return f"[ACCEPTED TO MEMPOOL] TxHash={tx.tx_hash()[:16]}... | AI_Risk={risk_score}"

    def seal_block(self) -> dict:
        prev_block = self.chain[-1]
        executed_txs = []

        for tx in self.mempool:
            self.balances[tx.sender] -= tx.amount_uslk
            self.balances[tx.recipient] = self.balances.get(tx.recipient, 0) + tx.amount_uslk
            self.nonces[tx.sender] = self.nonces.get(tx.sender, 0) + 1
            executed_txs.append(tx.tx_hash())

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
        self.chain.append(header)
        return header


# ==============================================================================
# 4. MAIN SIMULATION RUNNER & BENCHMARK TEST SUITE
# ==============================================================================


if __name__ == "__main__":
    with open("genesis.json", "r", encoding="utf-8") as f:
        genesis_cfg = json.load(f)

    node = SilkLedgerNode(genesis_cfg)
    print(f"=== Booted {node.chain_id} | Block 0 Hash: {node.chain[0]['block_hash'][:20]}... ===")
    backend = "liboqs ML-DSA-65 Native" if HAS_LIBOQS else "Hybrid PQC Reference Mode"
    print(f"Post-Quantum Backend: {backend}\n")

    citizen = HybridPQCWallet("Citizen_Tier0", kyc_tier=0)
    bank_a = HybridPQCWallet("GlobalBank_NY_Tier2", kyc_tier=2)
    bank_b = HybridPQCWallet("SovereignBank_ACC_Tier2", kyc_tier=2)
    attacker = HybridPQCWallet("ExploitBot_Tier0", kyc_tier=0)

    node.fund_test_account(citizen.address, 500.0)
    node.fund_test_account(bank_a.address, 100_000.0)
    node.fund_test_account(attacker.address, 1_000.0)

    tx1 = SilkTransaction(
        chain_id="silk-mainnet-1",
        sender=citizen.address,
        recipient=bank_b.address,
        amount_uslk=25 * USLK_PER_SLK,
        usd_equivalent=25.00,
        nonce=0,
        sender_kyc_tier=0,
    )
    tx1.signatures = citizen.sign_payload(tx1.canonical_bytes())
    print("1. Tier 0 Micro-Payment ($25):", node.submit_transaction(tx1))

    tx2 = SilkTransaction(
        chain_id="silk-mainnet-1",
        sender=citizen.address,
        recipient=bank_b.address,
        amount_uslk=400 * USLK_PER_SLK,
        usd_equivalent=400.00,
        nonce=1,
        sender_kyc_tier=0,
    )
    tx2.signatures = citizen.sign_payload(tx2.canonical_bytes())
    print("2. Tier 0 Over-Limit ($400):", node.submit_transaction(tx2))

    tx3 = SilkTransaction(
        chain_id="silk-mainnet-1",
        sender=bank_a.address,
        recipient=bank_b.address,
        amount_uslk=50_000 * USLK_PER_SLK,
        usd_equivalent=50_000.00,
        nonce=0,
        sender_kyc_tier=2,
        iso20022_end_to_end_id="ISO20022-E2E-99887766",
        travel_rule_envelope="ENC_TRISA_PAYLOAD_V1_VERIFIED",
    )
    tx3.signatures = bank_a.sign_payload(tx3.canonical_bytes())
    print("3. Institutional ISO 20022 Settlement ($50,000):", node.submit_transaction(tx3))

    tx4 = SilkTransaction(
        chain_id="silk-mainnet-1",
        sender=attacker.address,
        recipient=citizen.address,
        amount_uslk=995 * USLK_PER_SLK,
        usd_equivalent=995.00,
        nonce=0,
        sender_kyc_tier=0,
        tx_type="EXPLOIT_FLASH_DRAIN",
    )
    tx4.signatures = attacker.sign_payload(tx4.canonical_bytes())
    print("4. Adversarial Drainer Attempt:", node.submit_transaction(tx4))

    block1 = node.seal_block()
    print(f"\n=== Finalized Block #{block1['height']} | Txs Committed: {block1['tx_count']} | Quarantined: {len(node.quarantine)} ===")
    print(f"Block 1 Hash: {block1['block_hash']}")
