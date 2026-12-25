import hashlib
from typing import Dict, List, Tuple

def _h(data: bytes) -> str:
    return hashlib.sha3_256(data).hexdigest()

def account_leaf(address: str, balance_uslk: int) -> str:
    return _h(f"leaf:{address}:{balance_uslk}".encode("utf-8"))

def build_account_merkle_proof(balances: Dict[str, int], target_address: str) -> dict:
    if target_address not in balances:
        raise KeyError(f"Address not found in ledger state: {target_address}")

    sorted_items: List[Tuple[str, int]] = sorted(balances.items(), key=lambda kv: kv[0])
    level: List[str] = [account_leaf(addr, bal) for addr, bal in sorted_items]
    idx = next(i for i, (addr, _) in enumerate(sorted_items) if addr == target_address)
    target_leaf = level[idx]
    branch: List[dict] = []

    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        next_level: List[str] = []
        for i in range(0, len(level), 2):
            left, right = level[i], level[i + 1]
            if i == idx or i + 1 == idx:
                if idx % 2 == 0:
                    branch.append({"position": "right", "hash": right})
                else:
                    branch.append({"position": "left", "hash": left})
            next_level.append(_h(f"node:{left}:{right}".encode("utf-8")))
        idx //= 2
        level = next_level

    return {
        "address": target_address,
        "balance_uslk": balances[target_address],
        "leaf": target_leaf,
        "merkle_root": level[0],
        "branch": branch,
        "leaf_count": len(sorted_items),
    }

def verify_account_proof(proof: dict) -> bool:
    cur = account_leaf(proof["address"], int(proof["balance_uslk"]))
    if cur != proof.get("leaf"):
        return False
    for step in proof.get("branch", []):
        if step["position"] == "right":
            cur = _h(f"node:{cur}:{step['hash']}".encode("utf-8"))
        else:
            cur = _h(f"node:{step['hash']}:{cur}".encode("utf-8"))
    return cur == proof.get("merkle_root")

