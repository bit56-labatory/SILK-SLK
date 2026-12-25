import json
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VALIDATORS_PATH = BASE_DIR / "testnet_validators.json"
GENESIS_PATH = BASE_DIR / "genesis.json"


def apply_validators_to_genesis() -> dict:
    validators = json.loads(VALIDATORS_PATH.read_text(encoding="utf-8"))
    if len(validators) < 4:
        raise ValueError(
            "SilkBFT-PoS (3f + 1) requires at least 4 validators to tolerate f = 1 faulty node. "
            "Run generate_validator_set(count=4) in keygen_validators.py first."
        )
    genesis = json.loads(GENESIS_PATH.read_text(encoding="utf-8"))
    genesis["chain_id"] = "silk-testnet-1"
    genesis["genesis_time"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    genesis["validators"] = validators
    GENESIS_PATH.write_text(json.dumps(genesis, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {GENESIS_PATH} with {len(validators)} validators (max faulty f={(len(validators) - 1) // 3})")
    return genesis


if __name__ == "__main__":
    apply_validators_to_genesis()
