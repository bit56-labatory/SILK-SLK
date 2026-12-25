# Silk (`SLK`) External Security Audit Scope (`v1.0.0-alpha` / `silk-core v0.2.0`)

## In-Scope Components
1. **Rust Consensus & PQC Crate (`slk/core-rs/`):**
   - `Cargo.toml` and `src/lib.rs` (`verify_hybrid_signature` over `Ed25519` + FIPS 204 `ML-DSA-65`, sorted-leaf `SHA3-256` Merkle proofs, fixed-supply constants `1,000,000,000 SLK = 10^17 uslk`, and `BftRoundTracker` quorum and conflict detection).
2. **Interim Fixed-Supply Token Contract (`contracts/SilkToken.sol`):**
   - Total supply invariant, `8`-decimal accounting, burn mechanics, and absence of post-deployment minting.
3. **Python Testnet Node, Auth & AI Sentinel (`slk/`):**
   - `wallet.py` (`PBKDF2-HMAC-SHA256`, `310,000` iterations keystore encryption), `ledger.py` (boot-time `SHA3-256` chain and `state_root` verification), `proofs.py` (parity with Rust Merkle proof output), `bft_gossip.py` (`/p2p/block` deduplication, `/p2p/vote` quorum tally, and `X-Silk-P2P-Secret` validation), `api.py` (Bearer `HMAC-SHA256` session verification, `429` login throttling, passphrase rotation, and `0.3%` `SLK/USD` fee math), and `sentinel.py` / `models/silk_sentinel_v1.json`.

## Known Prototype Boundaries (Explicitly Flagged for Remediation Pre-Mainnet)
- `SilkBFTGossipNode.sign_prevote()` in `slk/bft_gossip.py` currently uses a `SHA3-256` shared-secret placeholder tag on testnet; mainnet consensus must replace this with `Ed25519` + `ML-DSA-65` validator signatures verified inside `silk-core`.
- Cross-language test vectors comparing `slk/proofs.py` output directly against `slk/core-rs/src/lib.rs` should be locked into CI prior to audit freeze.
