import hashlib
import json
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, List


def quorum_threshold(total_power: int) -> int:
    """Returns the strict > 2/3 voting power required for SilkBFT-PoS finality."""
    return (2 * total_power) // 3 + 1


def max_byzantine_faults(validator_count: int) -> int:
    """Returns f where n >= 3f + 1."""
    return max(0, (validator_count - 1) // 3)


@dataclass
class BFTVote:
    height: int
    block_hash: str
    validator_address: str
    voting_power: int
    signature: str


@dataclass
class SilkBFTGossipNode:
    moniker: str
    validator_address: str
    validators: List[dict]
    peer_urls: List[str] = field(default_factory=list)
    votes_by_block: Dict[str, Dict[str, BFTVote]] = field(default_factory=dict)
    finalized_heights: Dict[int, str] = field(default_factory=dict)

    @property
    def power_map(self) -> Dict[str, int]:
        return {v["address"]: int(v["power"]) for v in self.validators}

    @property
    def total_power(self) -> int:
        return sum(self.power_map.values())

    def sign_prevote(self, height: int, block_hash: str, node_secret: str) -> BFTVote:
        power = self.power_map.get(self.validator_address, 0)
        if power <= 0:
            raise ValueError(f"Unknown validator address: {self.validator_address}")
        msg = f"prevote:{height}:{block_hash}:{self.validator_address}:{node_secret}".encode("utf-8")
        sig = hashlib.sha3_256(msg).hexdigest()
        return BFTVote(
            height=height,
            block_hash=block_hash,
            validator_address=self.validator_address,
            voting_power=power,
            signature=sig,
        )

    def record_vote(self, vote: BFTVote) -> bool:
        expected_power = self.power_map.get(vote.validator_address)
        if expected_power is None or vote.voting_power != expected_power:
            raise ValueError("Vote rejected: invalid validator or mismatched voting power.")
        bucket = self.votes_by_block.setdefault(vote.block_hash, {})
        bucket[vote.validator_address] = vote
        tally = sum(v.voting_power for v in bucket.values())
        if tally >= quorum_threshold(self.total_power):
            existing = self.finalized_heights.get(vote.height)
            if existing is not None and existing != vote.block_hash:
                raise RuntimeError(f"Safety violation detected at height {vote.height}")
            self.finalized_heights[vote.height] = vote.block_hash
            return True
        return False

    def broadcast_block(self, block_payload: dict) -> int:
        from concurrent.futures import ThreadPoolExecutor

        raw = json.dumps(block_payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        p2p_secret = os.environ.get("SILK_P2P_SECRET", "").strip()
        if p2p_secret:
            headers["X-Silk-P2P-Secret"] = p2p_secret

        def _send(peer: str) -> int:
            try:
                req = urllib.request.Request(
                    f"{peer.rstrip('/')}/p2p/block",
                    data=raw,
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return 1 if 200 <= resp.status < 300 else 0
            except Exception as exc:
                print(f"[P2P] broadcast to {peer} failed: {exc}")
                return 0

        if not self.peer_urls:
            return 0
        with ThreadPoolExecutor(max_workers=len(self.peer_urls)) as pool:
            return sum(pool.map(_send, self.peer_urls))

    def sync_missing_blocks(self, local_height: int) -> List[dict]:
        recovered: List[dict] = []
        for peer in self.peer_urls:
            try:
                with urllib.request.urlopen(f"{peer.rstrip('/')}/status", timeout=3) as resp:
                    tip = int(json.loads(resp.read().decode("utf-8"))["tip_height"])
                if tip <= local_height:
                    continue
                for h in range(local_height + 1, tip + 1):
                    with urllib.request.urlopen(f"{peer.rstrip('/')}/blocks/{h}", timeout=3) as b_resp:
                        recovered.append(json.loads(b_resp.read().decode("utf-8")))
                return recovered
            except Exception:
                continue
        return recovered
