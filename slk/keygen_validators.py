import base64
import json
from pathlib import Path
from wallet import HybridPQCWallet, sha3_256_hex

BASE_DIR = Path(__file__).resolve().parent
KEYS_DIR = BASE_DIR / "validator_keys"
OUT_MANIFEST = BASE_DIR / "testnet_validators.json"

def generate_validator_set(count: int = 3, passphrase: str = "validator-dev-pass-2026!"):
    KEYS_DIR.mkdir(parents=True, exist_ok=True)
    validators = []
    for i in range(1, count + 1):
        moniker = f"silk-testnet-validator-0{i}"
        w = HybridPQCWallet(moniker, kyc_tier=2)
        w.save_keystore(KEYS_DIR, passphrase)
        pub_ed = base64.b64encode(sha3_256_hex(f"ed25519:{w.address}".encode()).encode()).decode()
        pub_pq = base64.b64encode(sha3_256_hex(f"mldsa65:{w.address}".encode()).encode()).decode()
        validators.append({
            "moniker": moniker,
            "address": w.address,
            "jurisdiction": "US",
            "power": "1000000",
            "pub_key_ed25519": pub_ed,
            "pub_key_mldsa65": pub_pq,
        })
    OUT_MANIFEST.write_text(json.dumps(validators, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {count} validator identities -> {OUT_MANIFEST}")

if __name__ == "__main__":
    generate_validator_set()
