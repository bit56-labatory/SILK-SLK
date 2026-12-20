# Silk (`SLK`) — Sovereign Layer-1 Settlement Network (`v1.0.0-alpha`)

**Silk (`SLK`)** is a post-quantum, AI-defended, compliance-aware Layer-1 blockchain engineered for instant cross-border payments, institutional settlement, and emerging-market accessibility.

## Key Architectural Pillars
* **Instant Single-Slot Finality (`SilkBFT-PoS`):** 1.0-second deterministic block finality with cryptoeconomic slashing.
* **Dual-Asset Monetary Engine (`SLK` + `sUSD`):** Fixed-cap 1,000,000,000 `SLK` (`10^8 uslk`) staking/governance coin paired with 1:1 fiat-backed `sUSD` settlement denominations and gas abstraction.
* **Defense-in-Depth Post-Quantum Cryptography:** Hybrid `Ed25519` + NIST `ML-DSA-65` (FIPS 204) wallet signatures, `SLH-DSA` sovereign vault fallback, `ML-KEM-1024` encrypted validator transport, and `SHA3-256` state roots.
* **Programmable Banking Compliance:** Tiered `zk-KYC` limits (`$50` Tier 0 unverified micro-payments, `$10,000` Tier 1 retail, unlimited Tier 2 institutional), native `ISO 20022` remittance fields, and encrypted FATF Travel Rule envelopes.
* **Autonomous AI Mempool Sentinel:** Pre-finality behavioral anomaly scoring (`quarantine_risk_threshold = 0.85`) with persistent forensic quarantine logging.
* **Tamper-Evident Persistence & Encrypted Keystores:** Crash-safe SQLite WAL storage with boot-time `SHA3-256` integrity auditing and `PBKDF2-HMAC-SHA256` + `AES-256-GCM` / `HMAC-SHA3-256` encrypted keystores.

## Repository Structure
```text
SILK-Silk-silk-SLK-Slk-slk/
├── README.md                       # Project overview & quickstart
├── .gitignore                      # Excludes runtime DBs, encrypted keystores, and __pycache__
├── docs/
│   └── CODEBASE_ARCHITECTURE.md    # Deep-dive engineering manual & production handoff checklist
└── slk/
    ├── genesis.json                # Block 0 constitution & protocol parameters
    ├── wallet.py                   # Hybrid PQC wallet & password-encrypted keystore manager
    ├── sentinel.py                 # Canonical transaction schema & AI Mempool Sentinel hook
    ├── ledger.py                   # Hardened SQLite WAL state machine & boot tamper audit
    ├── main.py                     # End-to-end verification & benchmark runner
    └── api.py                      # Reserved REST/WebSocket endpoint module (Phase 2)
```

## Quickstart
```bash
cd slk
python main.py
```

## Documentation
* **Engineering & Codebase Dissection:** [`docs/CODEBASE_ARCHITECTURE.md`](docs/CODEBASE_ARCHITECTURE.md)
* **Whitepaper & Genesis Specifications:** Available in the project package (`PDF` & `DOCX`).
