# Silk (`SLK`) — Sovereign Layer-1 Settlement Network & Unified App

Post-quantum, compliance-aware, AI-defended Layer-1 settlement network paired with the installable **Silk** PWA (`Silk Pay`, `Markets`, and the 5-module `Silk Academy` financial markets curriculum).

## Live Prototype Endpoints
- **Unified Silk App (PWA):** `/app` (white institutional default + Dark Mode, QR receive, graded 5-module course, live market feeds)
- **Node & AI Sentinel Explorer:** `/` (live `SLK/XAU` gold pool, block sealing, one-click cyber-attack simulation)
- **Interactive OpenAPI Docs:** `/docs`

## Core Highlights
- **Supply & Denominations:** Fixed cap of `1,000,000,000 SLK` (`8` decimals = `10^17 uslk`), paired with `1:1` reserved `sUSD` / `sGBP` settlement denominations and `SLK/XAU` gold liquidity discovery.
- **Post-Quantum & Encrypted Identity:** Hybrid `Ed25519` + NIST `ML-DSA-65` wallet model (`slk/wallet.py`) with `PBKDF2-HMAC-SHA256` (`310,000` iterations) keystores.
- **Consensus-Pinned AI Mempool Sentinel:** Deterministic Random Forest + Isolation Forest ensemble (`slk/models/silk_sentinel_v1.json`) achieving `98.79%` test accuracy, `0.000%` false-positive rate, and `0.0436 ms/tx` latency.
- **Dual Launch Tracks:**
  - **Path A (`contracts/SilkToken.sol`):** Fixed-supply ERC-20 interim token (`1,000,000,000 SLK`, `8` decimals, burnable, zero post-deploy minting) for early DEX liquidity (`SLK/PAXG`).
  - **Path B (`slk/`):** Sovereign Layer-1 testnet foundation (`silk-testnet-1`) with 3-validator key generation (`slk/keygen_validators.py`) and optional PostgreSQL adapter (`slk/db_adapter.py`).

## Quickstart (Local)
```powershell
pip install -r requirements.txt
cd slk
python train_sentinel.py
python keygen_validators.py
python -m uvicorn api:app --reload
```
