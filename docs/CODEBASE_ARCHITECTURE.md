# Silk (`SLK`) Codebase Architecture (`v1.0.0-alpha`)

## Repository Layout
- `contracts/SilkToken.sol` — Fixed-supply interim ERC-20 (`1,000,000,000 SLK`, `8` decimals) splitting genesis supply across Ecosystem (`35%`), Public Liquidity (`25%`), Staking (`20%`), Core Treasury (`12%`), and Seed (`8%`).
- `slk/genesis.json` — Block 0 constitution containing supply invariants, compliance tiers, and pinned AI model `SHA3-256` hash.
- `slk/wallet.py` — Hybrid PQC address derivation (`silk1...`), dual signing, and `PBKDF2-HMAC-SHA256` encrypted keystores.
- `slk/train_sentinel.py` & `slk/sentinel.py` — Deterministic 15-tree Random Forest + 20-tree Isolation Forest pipeline (`silk-sentinel-ensemble-v1`) scoring transactions pre-finality and quarantining risk `>= 0.85`.
- `slk/ledger.py` — Hardened SQLite WAL state machine with boot-time `SHA3-256` chain and account `state_root` tamper verification.
- `slk/db_adapter.py` — Database connector switching automatically from local SQLite WAL to PostgreSQL when `DATABASE_URL` is configured.
- `slk/keygen_validators.py` & `slk/testnet_validators.json` — Generates the 3-validator `silk-testnet-1` roster (keeping encrypted private keystores inside ignored `slk/validator_keys/`).
- `slk/oracle.py` — Constant-product `SLK/XAU` gold AMM (`x * y = k`), live CoinGecko + `PAXG` gold price polling (60s cache), portfolio accounting, and activity logging.
- `slk/academy.py` — 5-module financial literacy and markets curriculum (`sUSD` stability, stocks & indices, FX base/quote pairs, `SLK/XAU` gold AMM mechanics, and position sizing / AI security).
- `slk/api.py`, `slk/app.html`, `slk/dashboard.html`, `slk/static/` — FastAPI server with `HMAC-SHA256` Bearer session auth (`/auth/register`, `/auth/login`, `/auth/me`), installable PWA (`manifest.json`, `sw.js`, `icon.svg`), and technical explorer console.

