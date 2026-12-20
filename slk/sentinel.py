import hashlib
import json
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Deque, Dict, List, Optional, Tuple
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
    """Deterministic ML Anomaly Sentinel (RandomForest + IsolationForest Ensemble)."""

    def __init__(self, quarantine_threshold: float = 0.85, model_path: Optional[Path] = None):
        self.quarantine_threshold = quarantine_threshold
        self.model_path = model_path or (
            Path(__file__).resolve().parent / "models" / "silk_sentinel_v1.json"
        )
        self.recent_timestamps: Dict[str, Deque[float]] = {}
        self.model_sha3_256: Optional[str] = None
        self.model: Optional[dict] = None

        if self.model_path.exists():
            raw_text = self.model_path.read_text(encoding="utf-8")
            self.model_sha3_256 = hashlib.sha3_256(raw_text.encode("utf-8")).hexdigest()
            self.model = json.loads(raw_text)

    def _extract_features(self, tx: SilkTransaction, sender_balance: int) -> List[float]:
        now = time.time()
        history = self.recent_timestamps.setdefault(tx.sender, deque())
        while history and (now - history[0]) > 60.0:
            history.popleft()
        history.append(now)
        velocity_1m = float(len(history))

        drain_ratio = (tx.amount_uslk / sender_balance) if sender_balance > 0 else 1.0
        tier_caps = {0: 50.0, 1: 10_000.0, 2: 1_000_000.0}
        cap = tier_caps.get(tx.sender_kyc_tier, 50.0)
        cap_ratio = min(1.0, tx.usd_equivalent / cap)

        is_tier0 = 1.0 if tx.sender_kyc_tier == 0 else 0.0
        is_fresh = 1.0 if tx.nonce == 0 else 0.0
        miss_iso = 1.0 if (tx.usd_equivalent > 10_000.0 and not tx.iso20022_end_to_end_id) else 0.0
        miss_tr = 1.0 if (tx.usd_equivalent > 1_000.0 and not tx.travel_rule_envelope) else 0.0
        exploit_flag = 1.0 if ("EXPLOIT" in tx.tx_type.upper() or "DRAIN" in tx.tx_type.upper()) else 0.0

        return [
            round(drain_ratio, 4),
            round(cap_ratio, 4),
            is_tier0,
            is_fresh,
            miss_iso,
            miss_tr,
            velocity_1m,
            exploit_flag,
        ]

    @staticmethod
    def _eval_cart(tree: dict, row: List[float]) -> float:
        while not tree["leaf"]:
            tree = tree["left"] if row[tree["feature"]] <= tree["threshold"] else tree["right"]
        return tree["prob"]

    @staticmethod
    def _eval_iso_depth(tree: dict, row: List[float], depth: int = 0) -> float:
        if tree["leaf"]:
            n = tree["size"]
            if n <= 1:
                return float(depth)
            c = 2.0 * (2.302585 * (n - 1).__bit_length__() * 0.30103) if n > 2 else 1.0
            return float(depth) + c
        branch = tree["left"] if row[tree["feature"]] < tree["threshold"] else tree["right"]
        return AIMempoolSentinel._eval_iso_depth(branch, row, depth + 1)

    def score_transaction(
        self, tx: SilkTransaction, sender_balance: int
    ) -> Tuple[float, str]:
        features = self._extract_features(tx, sender_balance)
        reasons = []
        if features[0] > 0.90 and features[2] == 1.0:
            reasons.append("ml_unverified_high_drain_ratio")
        if features[1] > 0.95 and features[2] == 1.0:
            reasons.append("ml_tier0_cap_structuring")
        if features[7] == 1.0:
            reasons.append("ml_adversarial_payload_signature")
        if features[6] >= 5.0:
            reasons.append("ml_high_velocity_burst")

        if self.model is not None:
            rf_trees = self.model["rf_trees"]
            iso_trees = self.model["iso_trees"]
            c_norm = self.model["iso_c_norm"]

            rf_prob = sum(self._eval_cart(t, features) for t in rf_trees) / len(rf_trees)
            avg_depth = sum(self._eval_iso_depth(t, features) for t in iso_trees) / len(iso_trees)
            iso_anom = 2.0 ** (-avg_depth / c_norm)
            iso_scaled = max(0.0, min(1.0, (iso_anom - 0.45) / 0.30))

            score = round(
                min(1.0, max(0.0, self.model["rf_weight"] * rf_prob + self.model["iso_weight"] * iso_scaled)),
                4,
            )
            tag = f"ML_Ensemble[{self.model_sha3_256[:10]}]"
            reason_str = f"{tag}: {', '.join(reasons) if reasons else 'clean_behavioral_profile'}"
            return score, reason_str

        # Fallback if train_sentinel.py has not been executed yet
        fallback_score = 0.95 if reasons else 0.05
        return fallback_score, ", ".join(reasons) if reasons else "fallback_clean_profile"
