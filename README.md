# Silk (`SLK`) — Sovereign Layer-1 Settlement Network & Unified App

Post-quantum, compliance-aware, AI-defended Layer-1 settlement network paired with a multi-page official website, hosted interactive sandbox demos, and the installable **Silk** PWA (`Silk Pay`, `Silk Investments`, and the developing 5-module `Silk Academy` curriculum).

> **Prototype & Regulatory Notice:** Silk is a pre-incorporation software prototype and does **not** accept real customer deposits, process live card payments, sell equity, or manage customer funds. Any future managed or pooled offering under **Silk Investments** will launch only through licensed/registered U.S. entities and partner custodians. Content across the site and `Silk Academy` is educational and informational only, not personalized financial, legal, tax, or investment advice.

## Web & App Routes
- **Landing Hub (`/`):** Minimalist entry hub sharing Silk's mission (building toward America's #1 wallet for currency exchange, `SLK` crypto services, and everyday expenditure), live node/spot preview card, and direct links to each section page.
- **Silk Lifestyle & Pay (`/silk-pay`):** QR checkout, peer transfers, household bills and commodity spending overview, planned Visa / Apple Pay Just-in-Time (`JIT`) card integration, and customer service FAQ.
- **Silk Academy (`/academy`):** Draft five-module syllabus (actively in development) covering cash flow, equities and indices, FX base/quote pairs, gold AMM liquidity (`SLK/XAU`), and position-sizing risk control.
- **Finances (`/finances`):** General educational frameworks on surplus money allocation, short-term vs. long-term risk management, how `SLK/USD -> sUSD` works in the prototype ledger, and notes on optional future share ownership post-incorporation.
- **Silk Investments (`/investments`):** Pre-launch overview of planned portfolio tracks (`Reserve & Gold Core`, `Multi-Asset Growth`, and `Silk Ecosystem Focus`).
- **Hosted Live Demos (`/demos`):** Tabbed interactive sandbox for the `SLK/XAU` gold AMM pool, AI Mempool Sentinel quarantine log, encrypted PQC wallet creation, and block sealing.
- **Unified Silk App PWA (`/app`):** Synced Light/Dark theme (`silk-theme`), `Oleo Script` `"SILK"` wordmark, session-authenticated accounts, `sUSD` QR receive/send, Silk Visa / Apple Pay `JIT` preview, dynamic multi-pair `Line` / Chinese `Candles` chart (`15m`, `1H`, `4H`, `1D`, `1W`, `1M`, `1Y` with `50 EMA`), and graded 5-module `Silk Academy` quizzes.
- **Interactive OpenAPI Docs (`/docs`):** FastAPI schema and endpoint tester.

## Core Highlights
- **Supply & Denominations:** Fixed cap of `1,000,000,000 SLK` (`8` decimals = `10^17 uslk`), paired with `1:1` target reserved `sUSD` / `sGBP` settlement units and `SLK/XAU` gold liquidity discovery.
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
