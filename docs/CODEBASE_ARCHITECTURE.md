# Silk (`SLK`) Reference Prototype — Engineering & Codebase Dissection

**Version:** `1.0.0-alpha` (Hardened Reference Proof-of-Concept)  
**Target Audience:** Protocol Engineers, Cryptographers, AI Security Developers, and Technical Due Diligence Reviewers  
**Purpose:** Executable behavioral specification for the **Silk (`SLK`)** post-quantum, compliance-aware, AI-defended Layer-1 blockchain.

---

## 1. High-Level System Architecture & Directory Topology

The `SILK-Silk-silk-SLK-Slk-slk/` workspace separates cryptographic identity, encrypted keystore persistence, pre-finality AI threat detection, crash-safe SQLite state transitions, and simulation orchestration into modular components:

```text
SILK-Silk-silk-SLK-Slk-slk/
├── .gitignore                      # Excludes __pycache__, local SQLite DBs, keystores, and scratch files
├── docs/
│   └── CODEBASE_ARCHITECTURE.md    # This engineering reference document
└── slk/
    ├── genesis.json                # Block 0 constitution: chain ID, supply, PQC suite, compliance & AI rules
    ├── wallet.py                   # Hybrid PQC signing + PBKDF2/AES-256-GCM encrypted keystores
    ├── sentinel.py                 # Canonical transaction schema and deterministic AI Mempool Sentinel
    ├── ledger.py                   # Hardened SQLite WAL state machine, boot tamper audit & BFT sealer
    ├── main.py                     # Executable integration harness & 4-scenario verification suite
    ├── api.py                      # Reserved REST/WebSocket endpoint module (Phase 2 expansion)
    ├── keystores/                  # Runtime encrypted wallet keystores (*.keystore.json)
    └── silk_ledger.db              # Runtime tamper-evident SQLite WAL ledger & quarantine audit DB
```

### End-to-End Transaction & Security Pipeline

Every transaction passes through **six deterministic gates** before mutating persistent ledger state:

```text
[1. Encrypted Wallet Unlock & Hybrid Signing] (wallet.py)
   PBKDF2-HMAC-SHA256 + AES-256-GCM decrypt -> Hybrid Ed25519 + NIST ML-DSA-65 signature
         |
         v
[2. Replay & Chain Isolation] (ledger.py -> submit_transaction)
   Verifies tx.chain_id == genesis["chain_id"] ("silk-mainnet-1")
         |
         v
[3. Cryptographic & Solvency Check] (ledger.py -> submit_transaction)
   Verifies dual signature presence & sender_balance >= amount_uslk
         |
         v
[4. Programmable Banking Compliance Gate] (ledger.py -> validate_compliance)
   Enforces zk-KYC tier USD caps (\$50 Tier 0 / \$10k Tier 1 / Unlimited Tier 2)
   Enforces mandatory encrypted Travel Rule envelope above \$1,000.00
         |
         v
[5. AI Mempool Sentinel Inspection] (sentinel.py -> score_transaction)
   Computes deterministic risk score [0.00 - 1.00]; logs & quarantines to SQLite if >= 0.85
         |
         v
[6. Atomic WAL Block Finality & State Root Commitment] (ledger.py -> seal_block)
   Atomic SQLite transaction commits balances/nonces and seals SHA3-256 state_root
```

---

## 2. Module-by-Module Engineering Breakdown

### 2.1 `genesis.json` — Network Constitution (Block 0)
* **Role:** Immutable initial state and consensus parameterization loaded at node boot.
* **Critical Engineering Invariants:**
  * `chain_id` (`"silk-mainnet-1"`): Prevents cross-chain signature replay attacks between testnets and mainnet.
  * `base_denom` (`"uslk"`) & `decimals` (`8`): Enforces `1 SLK = 100,000,000 uslk`. All ledger arithmetic is strictly `int` to eliminate IEEE-754 floating-point drift.
  * `cryptography_suite`: Mandates `SHA3-256` hashing, `HYBRID_ED25519_ML_DSA_65` signatures, `ML-KEM-1024` P2P transport encryption, and `SLH-DSA-SHA2-128f` stateless hash-based fallback.
  * `compliance_and_rail_params`: Parameterizes tiered `zk-KYC` limits, `ISO 20022` compatibility, and FATF Travel Rule thresholds directly in protocol state.
  * `ai_sentinel_params`: Sets `quarantine_risk_threshold` (`0.85`) so all validators share the exact same quarantine boundary.

---

### 2.2 `wallet.py` — Post-Quantum Identity & Encrypted Keystore Storage
* **Hybrid Post-Quantum Signing (`HybridPQCWallet`):**
  * Combines classical `Ed25519` speed with NIST post-quantum `ML-DSA-65` (FIPS 204) lattice signatures via `liboqs-python` (with a deterministic SHA3-256 fallback when C bindings are absent).
  * Derives addresses as `silk1` + first 40 hex characters of `SHA3-256(ed25519_pub + ":" + mldsa65_pub)`.
* **Encrypted Keystore Persistence (`save_keystore` / `load_keystore`):**
  * Never writes plaintext private keys to disk.
  * Derives separate 256-bit encryption and MAC keys from the user passphrase using **310,000 iterations** of `PBKDF2-HMAC-SHA256` with a 128-bit cryptographic random salt.
  * Encrypts secret key material using authenticated **`AES-256-GCM`** (via `cryptography`) or a built-in **`SHA3-256-CTR` + `HMAC-SHA3-256`** authenticated cipher fallback.
  * Verifies on load that decrypted keys re-derive the exact `silk1...` address stored in the keystore metadata.

---

### 2.3 `sentinel.py` — Canonical Transaction Schema & AI Security Hook
* **Dataclass `SilkTransaction`:** Serializes unsigned transaction fields deterministically via `canonical_bytes()` (`sort_keys=True`) and computes `tx_hash()` over payload + composite signatures.
* **Class `AIMempoolSentinel`:** Evaluates transactions pre-finality and returns `(risk_score, reason_string)`.
* **CRITICAL CONSENSUS REQUIREMENT FOR AI ENGINEERS:**  
  Every validator node in a BFT network must compute the **exact same `risk_score`** for a given transaction; otherwise validators will diverge on block validity. Any ML/AI model integrated into `score_transaction()` must run in **deterministic inference mode** (pinned model weight hash in `genesis.json`, fixed seeds, deterministic CPU/quantized execution).

---

### 2.4 `ledger.py` — Hardened SQLite WAL State Machine & Boot Tamper Audit
* **Crash-Safe Persistence (`_configure_hardened_db`):**
  * Configures SQLite with `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = FULL;`, and `CHECK (balance_uslk >= 0)` constraints across `accounts`, `blocks`, and `quarantine_audit` tables.
  * Wraps every `seal_block()` execution inside an atomic SQLite transaction (`with self.conn:`).
* **Boot-Time Cryptographic Integrity Audit (`_load_and_verify_from_disk`):**
  * On startup, recomputes every block's `SHA3-256` header hash, verifies `prev_hash` links back to `genesis.json`, and recalculates the live `state_root` across all SQLite account rows.
  * Raises an immediate `RuntimeError("SECURITY HALT: ...")` if local disk data was corrupted or manually altered.
* **Forensic Quarantine Audit (`quarantine_audit` table):**
  * Persists every transaction blocked by `AIMempoolSentinel` (`timestamp`, `tx_hash`, `sender`, `amount_uslk`, `risk_score`, `reason`) for offline AI red-team retraining.

---

### 2.5 `main.py` & `api.py`
* **`main.py`:** Executable integration harness that unlocks or provisions encrypted keystores in `slk/keystores/`, boots `SilkLedgerNode`, runs 4 compliance/security scenarios, and appends sequential finalized blocks to `silk_ledger.db`.
* **`api.py`:** Reserved module for exposing `FastAPI` HTTP/WebSocket endpoints (balance queries, signed transaction ingress, and block explorer inspection).

---

## 3. Production Roadmap & Engineering Handoff Checklist

| **Subsystem** | **Current Prototype (`v1.0.0-alpha`)** | **Production Target Architecture** |
|---|---|---|
| **Cryptographic Verification** | Composite signature checks + encrypted keystores | Mandatory native `Ed25519` + `ML-DSA-65` signature verification (`oqs.Signature.verify`) + FIPS 140-3 HSM signing |
| **State Storage & Proofs** | Hardened SQLite WAL + boot `SHA3-256` audit | `RocksDB` KV store backed by a **Sparse Merkle Tree (SMT)** for O(log n) light-client proofs |
| **Nonce & Fee Engine** | Sequential nonce tracking; zero-fee demo | Strict `tx.nonce == current_nonce` enforcement, `uslk` gas metering, fee burn, and `sUSD` gas abstraction |
| **Consensus (`SilkBFT-PoS`)** | Single-node atomic block sealing | Multi-validator BFT state machine (`Propose -> Prevote -> Precommit` with `> 2/3` voting power quorum and slashing) |
| **P2P Networking** | Local node + `api.py` placeholder | Asynchronous `libp2p` / `gRPC` gossip mesh encrypted with **NIST `ML-KEM-1024`** |
| **AI Security Sentinel** | Deterministic rule hook + SQLite audit log | Version-pinned, deterministic ONNX / quantized neural inference engine + continuous testnet red-team fuzzer |

