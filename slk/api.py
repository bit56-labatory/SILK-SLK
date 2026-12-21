import json
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from wallet import HybridPQCWallet, USLK_PER_SLK, HAS_LIBOQS
from sentinel import SilkTransaction
from ledger import SilkLedgerNode
from oracle import SilkLiquidityEngine

BASE_DIR = Path(__file__).resolve().parent
GENESIS_PATH = BASE_DIR / "genesis.json"
KEYSTORE_DIR = BASE_DIR / "keystores"

with open(GENESIS_PATH, "r", encoding="utf-8") as f:
    GENESIS_CFG = json.load(f)

node = SilkLedgerNode(GENESIS_CFG)
liquidity_pool = SilkLiquidityEngine()

def _seed_demo_wallets():
    """Provisions pre-funded encrypted demo wallets if none exist (ideal for cloud demos)."""
    KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
    demo_accounts = [
        ("GlobalBank_NY_Tier2", 2, "strong-pass-2026!", 25_000.0),
        ("Merchant_ACC_Tier1", 1, "strong-pass-2026!", 1_500.0),
    ]
    for label, tier, passphrase, grant_slk in demo_accounts:
        ks_path = KEYSTORE_DIR / f"{label.lower()}.keystore.json"
        if not ks_path.exists():
            wallet = HybridPQCWallet(label, kyc_tier=tier)
            wallet.save_keystore(KEYSTORE_DIR, passphrase)
            if node.balances.get(wallet.address, 0) == 0:
                node.fund_test_account(wallet.address, grant_slk)

_seed_demo_wallets()

app = FastAPI(
    title="Silk (SLK) Sovereign Layer-1 Node API",
    description="Post-Quantum, Compliance-Aware, AI-Defended Settlement Network RPC/REST Interface",
    version=GENESIS_CFG.get("protocol_version", "1.0.0-alpha"),
)

class CreateWalletRequest(BaseModel):
    label: str = Field(..., example="Merchant_ACC_01")
    kyc_tier: int = Field(0, ge=0, le=2, example=1)
    passphrase: str = Field(..., min_length=8, example="strong-pass-2026!")
    initial_grant_slk: float = Field(0.0, ge=0.0, example=250.0)

class SendPaymentRequest(BaseModel):
    sender_label: str = Field(..., example="Merchant_ACC_01")
    sender_passphrase: str = Field(..., example="strong-pass-2026!")
    recipient_address: str = Field(..., example="silk1...")
    amount_slk: float = Field(..., gt=0.0, example=15.0)
    usd_equivalent: float = Field(..., gt=0.0, example=15.0)
    iso20022_end_to_end_id: Optional[str] = Field(None, example="ISO20022-E2E-1001")
    travel_rule_envelope: Optional[str] = Field(None, example="ENC_TRISA_PAYLOAD_V1")
    tx_type: str = Field("PAYMENT", example="PAYMENT")

class SwapRequest(BaseModel):
    direction: str = Field(..., example="XAU_TO_SLK")
    amount: float = Field(..., gt=0.0, example=5.0)

@app.get("/", response_class=HTMLResponse)
def serve_dashboard():
    html_path = BASE_DIR / "dashboard.html"
    if not html_path.exists():
        return "<h1>Silk (SLK) Node Online</h1><p>Create slk/dashboard.html or visit <a href='/docs'>/docs</a>.</p>"
    return html_path.read_text(encoding="utf-8")

@app.get("/wallets")
def list_wallets():
    KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
    wallets = []
    for file in sorted(KEYSTORE_DIR.glob("*.keystore.json")):
        doc = json.loads(file.read_text(encoding="utf-8"))
        addr = doc["address"]
        wallets.append({
            "label": doc["label"],
            "address": addr,
            "kyc_tier": doc["kyc_tier"],
            "balance_slk": node.balances.get(addr, 0) / USLK_PER_SLK,
            "nonce": node.nonces.get(addr, 0),
        })
    return {"wallets": wallets}

@app.get("/market")
def get_market_overview():
    return liquidity_pool.get_market_rates()

@app.post("/market/swap")
def execute_pool_swap(req: SwapRequest):
    try:
        if req.direction == "XAU_TO_SLK":
            return liquidity_pool.swap_xau_for_slk(req.amount)
        elif req.direction == "SLK_TO_XAU":
            return liquidity_pool.swap_slk_for_xau(req.amount)
        raise HTTPException(status_code=400, detail="Invalid direction. Use XAU_TO_SLK or SLK_TO_XAU.")
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

class OrderRequest(BaseModel):
    pair: str = Field(..., example="SLK/USD")
    side: str = Field(..., example="BUY")
    usd_amount: float = Field(..., gt=0.0, example=100.0)

@app.get("/app", response_class=HTMLResponse)
def serve_silk_consumer_app():
    app_path = BASE_DIR / "app.html"
    if not app_path.exists():
        return "<h1>Silk App</h1><p>Create slk/app.html</p>"
    return app_path.read_text(encoding="utf-8")

@app.post("/market/order")
def place_market_order(req: OrderRequest):
    try:
        return liquidity_pool.execute_market_order(req.pair, req.side.upper(), req.usd_amount)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@app.get("/status")
def get_node_status():
    latest = node.chain[-1]
    return {
        "chain_id": node.chain_id,
        "protocol_version": GENESIS_CFG["protocol_version"],
        "tip_height": latest["height"],
        "latest_block_hash": latest["block_hash"],
        "state_root": latest["state_root"],
        "mempool_pending": len(node.mempool),
        "quarantined_total": len(node.quarantine),
        "pqc_backend": "liboqs ML-DSA-65 Native" if HAS_LIBOQS else "Hybrid PQC Reference Mode",
    }

@app.post("/wallets/create")
def create_wallet(req: CreateWalletRequest):
    ks_path = KEYSTORE_DIR / f"{req.label.lower()}.keystore.json"
    if ks_path.exists():
        raise HTTPException(status_code=400, detail=f"Keystore '{req.label}' already exists.")

    wallet = HybridPQCWallet(req.label, kyc_tier=req.kyc_tier)
    wallet.save_keystore(KEYSTORE_DIR, req.passphrase)

    if req.initial_grant_slk > 0:
        node.fund_test_account(wallet.address, req.initial_grant_slk)

    return {
        "label": wallet.label,
        "address": wallet.address,
        "kyc_tier": wallet.kyc_tier,
        "balance_slk": node.balances.get(wallet.address, 0) / USLK_PER_SLK,
        "keystore_saved": str(ks_path.name),
    }

@app.get("/balance/{address}")
def get_balance(address: str):
    bal_uslk = node.balances.get(address, 0)
    return {
        "address": address,
        "balance_uslk": bal_uslk,
        "balance_slk": bal_uslk / USLK_PER_SLK,
        "nonce": node.nonces.get(address, 0),
    }

@app.post("/tx/send")
def send_transaction(req: SendPaymentRequest):
    ks_path = KEYSTORE_DIR / f"{req.sender_label.lower()}.keystore.json"
    if not ks_path.exists():
        raise HTTPException(status_code=404, detail=f"Keystore '{req.sender_label}' not found.")

    try:
        wallet = HybridPQCWallet.load_keystore(ks_path, req.sender_passphrase)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=str(err))

    pending_from_sender = sum(1 for t in node.mempool if t.sender == wallet.address)
    next_nonce = node.nonces.get(wallet.address, 0) + pending_from_sender

    tx = SilkTransaction(
        chain_id=node.chain_id,
        sender=wallet.address,
        recipient=req.recipient_address,
        amount_uslk=int(round(req.amount_slk * USLK_PER_SLK)),
        usd_equivalent=req.usd_equivalent,
        nonce=next_nonce,
        sender_kyc_tier=wallet.kyc_tier,
        iso20022_end_to_end_id=req.iso20022_end_to_end_id,
        travel_rule_envelope=req.travel_rule_envelope,
        tx_type=req.tx_type,
    )
    tx.signatures = wallet.sign_payload(tx.canonical_bytes())

    result = node.submit_transaction(tx)
    if result.startswith("[REJECTED]"):
        raise HTTPException(status_code=400, detail=result)

    return {
        "status": result,
        "tx_hash": tx.tx_hash(),
        "sender": tx.sender,
        "recipient": tx.recipient,
        "amount_slk": req.amount_slk,
        "nonce": tx.nonce,
    }

@app.post("/blocks/seal")
def seal_new_block():
    return node.seal_block()

@app.get("/blocks/{height}")
def get_block(height: int):
    if height < 0 or height >= len(node.chain):
        raise HTTPException(status_code=404, detail=f"Block height {height} not found.")
    return node.chain[height]

@app.get("/quarantine")
def get_quarantined_transactions():
    cur = node.conn.cursor()
    cur.execute("SELECT * FROM quarantine_audit ORDER BY id DESC LIMIT 50;")
    rows = [dict(row) for row in cur.fetchall()]
    return {"count": len(rows), "records": rows}
