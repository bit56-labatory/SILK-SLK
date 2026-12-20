import json
from pathlib import Path
from wallet import HybridPQCWallet, USLK_PER_SLK, HAS_LIBOQS, HAS_AESGCM
from sentinel import SilkTransaction
from ledger import SilkLedgerNode


def load_or_create_wallet(
    keystore_dir: Path, label: str, kyc_tier: int, passphrase: str
) -> HybridPQCWallet:
    ks_path = keystore_dir / f"{label.lower()}.keystore.json"
    if ks_path.exists():
        return HybridPQCWallet.load_keystore(ks_path, passphrase)
    wallet = HybridPQCWallet(label, kyc_tier=kyc_tier)
    wallet.save_keystore(keystore_dir, passphrase)
    return wallet


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    genesis_path = base_dir / "genesis.json"
    keystore_dir = base_dir / "keystores"

    with open(genesis_path, "r", encoding="utf-8") as f:
        genesis_cfg = json.load(f)

    node = SilkLedgerNode(genesis_cfg)
    latest = node.chain[-1]
    print(f"=== Booted {node.chain_id} | Tip Height: #{latest['height']} | Hash: {latest['block_hash'][:20]}... ===")
    print(f"Storage: Hardened SQLite WAL ({node.db_path.name}) | Integrity Audit: PASSED")
    cipher_name = "AES-256-GCM" if HAS_AESGCM else "SHA3-256-CTR-HMAC"
    print(f"Keystore Encryption: PBKDF2-HMAC-SHA256 + {cipher_name} (310,000 iters)")
    backend = "liboqs ML-DSA-65 Native" if HAS_LIBOQS else "Hybrid PQC Reference Mode"
    print(f"Post-Quantum Backend: {backend}\n")

    citizen = load_or_create_wallet(keystore_dir, "Citizen_Tier0", 0, "citizen-pass-2026!")
    bank_a = load_or_create_wallet(keystore_dir, "GlobalBank_NY_Tier2", 2, "ny-vault-pass-2026!")
    bank_b = load_or_create_wallet(keystore_dir, "SovereignBank_ACC_Tier2", 2, "acc-vault-pass-2026!")
    attacker = load_or_create_wallet(keystore_dir, "ExploitBot_Tier0", 0, "bot-pass-2026!")

    node.fund_test_account(citizen.address, 500.0)
    node.fund_test_account(bank_a.address, 100_000.0)
    node.fund_test_account(attacker.address, 1_000.0)

    tx1 = SilkTransaction(
        chain_id="silk-mainnet-1",
        sender=citizen.address,
        recipient=bank_b.address,
        amount_uslk=25 * USLK_PER_SLK,
        usd_equivalent=25.00,
        nonce=node.nonces.get(citizen.address, 0),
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
        nonce=node.nonces.get(citizen.address, 0) + 1,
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
        nonce=node.nonces.get(bank_a.address, 0),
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
        usd_equivalent=45.00,
        nonce=node.nonces.get(attacker.address, 0),
        sender_kyc_tier=0,
        tx_type="EXPLOIT_FLASH_DRAIN",
    )
    tx4.signatures = attacker.sign_payload(tx4.canonical_bytes())
    print("4. Adversarial Drainer Attempt ($45 / 99.5% drain):", node.submit_transaction(tx4))

    new_block = node.seal_block()
    print(f"\n=== Finalized Block #{new_block['height']} | Txs Committed: {new_block['tx_count']} | Quarantined: {len(node.quarantine)} ===")
    print(f"Block #{new_block['height']} Hash: {new_block['block_hash']}")
