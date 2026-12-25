# Silk (`SLK`) Codebase Architecture (`v1.0.0-alpha`)

## Repository Layout
- `contracts/SilkToken.sol` — Fixed-supply interim ERC-20 (`1,000,000,000 SLK`, `8` decimals) splitting genesis supply across Ecosystem (`35%`), Public Liquidity (`25%`), Staking (`20%`), Core Treasury (`12%`), and Seed (`8%`).
- `slk/genesis.json` — Block 0 constitution containing supply invariants, compliance tiers, and pinned AI model `SHA3-256` hash.
- `slk/wallet.py` — Hybrid PQC address derivation (`silk1...`), dual signing, and `PBKDF2-HMAC-SHA256` encrypted keystores.
- `slk/train_sentinel.py` & `slk/sentinel.py` — Deterministic 15-tree Random Forest + 20-tree Isolation Forest pipeline (`silk-sentinel-ensemble-v1`) scoring transactions pre-finality and quarantining risk `>= 0.85`.
- `slk/ledger.py` — Hardened SQLite WAL state machine with boot-time `SHA3-256` chain and account `state_root` tamper verification.
- `slk/db_adapter.py` — Database connector switching automatically from local SQLite WAL to PostgreSQL when `DATABASE_URL` is configured.
- `slk/keygen_validators.py` & `slk/testnet_validators.json` — Generates the 3-validator `silk-testnet-1` roster (keeping encrypted private keystores inside ignored `slk/validator_keys/`).
- `slk/oracle.py` — Constant-product `SLK/XAU` gold AMM (`x * y = k`), live spot feed polling (Binance public ticker with Coinbase spot fallback for `BTC`, `ETH`, `SOL`, `XRP`, `ADA`, `AVAX`, `LINK`, and `PAXG` gold, retrying immediately if zero pairs return), portfolio accounting, and activity logging.
- `slk/academy.py` — 5-module educational curriculum (`sUSD` stability, stocks & indices, FX base/quote pairs, `SLK/XAU` gold AMM mechanics, and position sizing / AI security).
- `slk/api.py` — FastAPI server serving HTML routes (`/`, `/silk-pay`, `/academy`, `/finances`, `/investments`, `/demos`, `/app`), `HMAC-SHA256` Bearer session auth (`/auth/register`, `/auth/login`, `/auth/me`), wallet/block/quarantine RPCs, AMM swap and order routes, and graded quiz endpoints.
- `slk/static/silk.css` — Shared Light/Dark CSS variables (`silk-theme` in `localStorage`), italicized `Oleo Script` wordmark styling, pill buttons, and scrollable timeframe bar styles shared across the website and `/app`.
- `slk/dashboard.html` — Minimalist landing hub served at `/` with mission overview, live spot/block preview card, regulatory notice, and navigation cards to each dedicated page.
- `slk/silk_pay.html`, `slk/academy_page.html`, `slk/finances.html`, `slk/investments.html`, `slk/demos.html` — Dedicated pages for lifestyle/pay options and FAQ, the developing 5-module syllabus, general capital-allocation and `SLK/USD -> sUSD` mechanics, upcoming `Silk Investments` model tracks, and tabbed live sandbox demos.
- `slk/app.html` & `slk/static/` — Installable PWA served at `/app` (`manifest.json`, `sw.js`, white/navy `Oleo Script` `icon.svg`), featuring `Silk Pay`, Silk Visa / Apple Pay `JIT` card tap preview, QR receive code builder, two-way synced `#chart-pair` and `#trade-pair` dropdowns driving `Line` / Chinese `Candles` rendering with `50 EMA` across `15m`, `1H`, `4H`, `1D`, `1W`, `1M`, and `1Y`, and graded 5-module `Silk Academy` quizzes.
- `slk/proofs.py` — Deterministic sorted-leaf `SHA3-256` account Merkle inclusion proofs exposed via `GET /proofs/account/{address}`.
- `slk/apply_genesis_validators.py` — Populates `slk/genesis.json` with the 4-validator `silk-testnet-1` roster (`n = 3f + 1`, tolerating `f = 1` faulty node) while keeping private keystores inside ignored `slk/validator_keys/`.
- `slk/bft_gossip.py` — `SilkBFT-PoS` supermajority quorum (`> 2/3` power) and HTTP peer gossip wired to `POST /p2p/block`, `POST /p2p/vote`, and `GET /p2p/status` (using `X-Silk-P2P-Secret` when `SILK_P2P_SECRET` is set).
- `slk/core-rs/` — Initial Rust crate (`Cargo.toml`, `src/lib.rs`) establishing fixed-supply invariants, `SHA3-256` leaf hashing, and quorum math ahead of full consensus/PQC migration and external audits.
