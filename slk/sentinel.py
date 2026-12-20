import json
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple
from wallet import sha3_256_hex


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
