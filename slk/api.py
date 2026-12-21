import json
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from wallet import HybridPQCWallet, USLK_PER_SLK, HAS_LIBOQS
from sentinel import SilkTransaction
from ledger import SilkLedgerNode
from oracle import SilkLiquidityEngine

BASE_DIR = Path(__file__).resolve().parent
GENESIS_PATH = BASE_DIR / "genesis.json"
KEYSTORE_DIR = BASE_DIR / "keystores"
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

with open(GENESIS_PATH, "r", encoding="utf-8") as f:
    GENESIS_CFG = json.load(f)

node = SilkLedgerNode(GENESIS_CFG)
liquidity_pool = SilkLiquidityEngine(node.conn)

def _seed_demo_wallets():
    KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
    demo_accounts = [
        ("GlobalBank_NY_Tier2", 2, "strong-pass-2026!", 25_000.0, 5_000.0),
        ("Merchant_ACC_Tier1", 1, "strong-pass-2026!", 1_500.0, 500.0),
        ("Scholar_Grad_2027", 1, "strong-pass-2026!", 200.0, 100.0),
    ]
    for label, tier, passphrase, grant_slk, start_susd in demo_accounts:
        ks_path = KEYSTORE_DIR / f"{label.lower()}.keystore.json"
        if not ks_path.exists():
            wallet = HybridPQCWallet(label, kyc_tier=tier)
            wallet.save_keystore(KEYSTORE_DIR, passphrase)
            if node.balances.get(wallet.address, 0) == 0:
                node.fund_test_account(wallet.address, grant_slk)
            liquidity_pool.ensure_user_portfolio(wallet.address, default_susd=start_susd)

_seed_demo_wallets()

app = FastAPI(
    title="Silk (SLK) Sovereign Layer-1 & Consumer App API",
    description="Post-Quantum, Compliance-Aware, AI-Defended Settlement Network & Silk App",
    version=GENESIS_CFG.get("protocol_version", "1.0.0-alpha"),
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
class CreateWalletRequest(BaseModel):
    label: str = Field(..., example="Student_Jane_2027")
    kyc_tier: int = Field(1, ge=0, le=2, example=1)
    passphrase: str = Field(..., min_length=8, example="strong-pass-2026!")
    initial_grant_slk: float = Field(100.0, ge=0.0, example=100.0)

class SendPaymentRequest(BaseModel):
    sender_label: str
    sender_passphrase: str
    recipient_address: str
    amount_slk: float = Field(..., gt=0.0)
    usd_equivalent: float = Field(..., gt=0.0)
    iso20022_end_to_end_id: Optional[str] = None
    travel_rule_envelope: Optional[str] = None
    tx_type: str = "PAYMENT"

class SusdPayRequest(BaseModel):
    sender_label: str
    sender_passphrase: str
    recipient_address: str
    usd_amount: float = Field(..., gt=0.0)
    note: str = "Merchant QR Payment"

class SwapRequest(BaseModel):
    direction: str
    amount: float = Field(..., gt=0.0)

class OrderRequest(BaseModel):
    wallet_label: str
    passphrase: str
    pair: str
    side: str
    usd_amount: float = Field(..., gt=0.0)

class QuizSubmitRequest(BaseModel):
    wallet_label: str
    module_id: str
    answer_index: int

ACADEMY_QUIZZES = {
    "mod1": {
        "title": "Budgeting & Stable Money (sUSD)",
        "grant_usd": 25.0,
        "question": "Why does Silk Pay use 1:1 reserved sUSD for campus coffee & textbook purchases instead of a volatile coin?",
        "options": [
            "So $25.00 of lunch & book money stays worth exactly $25.00 at checkout",
            "Because sUSD has no reserve backing",
            "To slow down settlement to 3 business days",
        ],
        "correct_index": 0,
    },
    "mod2": {
        "title": "Inflation, Gold (XAU) & Asset Allocation",
        "grant_usd": 25.0,
        "question": "How does Silk establish transparent commodity price discovery for SLK?",
        "options": [
            "By hiding all reserve balances off-chain",
            "By pairing SLK directly against tokenized physical gold (SLK/XAU) liquidity pools",
            "By printing unlimited new SLK every week",
        ],
        "correct_index": 1,
    },
    "mod3": {
        "title": "AI Security & Post-Quantum Safety",
        "grant_usd": 50.0,
        "question": "What does Silk's AI Mempool Sentinel do if a hacker attempts a 99% flash-drain attack?",
        "options": [
            "It waits until after the money is stolen to send an email",
            "It quarantines the malicious transaction pre-finality before it enters a block",
            "It disables encryption on the user's keystore",
        ],
        "correct_index": 1,
    },
}

@app.get("/", response_class=HTMLResponse)
def serve_dashboard():
    html_path = BASE_DIR / "dashboard.html"
    return html_path.read_text(encoding="utf-8") if html_path.exists() else "<h1>Silk Node Online</h1>"

@app.get("/app", response_class=HTMLResponse)
def serve_silk_consumer_app():
    app_path = BASE_DIR / "app.html"
    return app_path.read_text(encoding="utf-8") if app_path.exists() else "<h1>Silk App</h1>"

@app.get("/wallets")
def list_wallets():
    KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
    wallets = []
    for file in sorted(KEYSTORE_DIR.glob("*.keystore.json")):
        doc = json.loads(file.read_text(encoding="utf-8"))
        addr = doc["address"]
        slk_bal = node.balances.get(addr, 0) / USLK_PER_SLK
        portfolio = liquidity_pool.get_portfolio(addr, slk_bal)
        wallets.append({
            "label": doc["label"],
            "address": addr,
            "kyc_tier": doc["kyc_tier"],
            "balance_slk": slk_bal,
            "nonce": node.nonces.get(addr, 0),
            "portfolio": portfolio,
        })
    return {"wallets": wallets}
@app.get("/activity/{address}")
def get_user_activity(address: str):
    cur = node.conn.cursor()
    cur.execute("SELECT * FROM app_activity WHERE address = ? ORDER BY id DESC LIMIT 15;", (address,))
    return {"records": [dict(r) for r in cur.fetchall()]}

@app.get("/academy/quizzes")
def get_academy_quizzes():
    return {
        k: {"title": v["title"], "grant_usd": v["grant_usd"], "question": v["question"], "options": v["options"]}
        for k, v in ACADEMY_QUIZZES.items()
    }

@app.post("/academy/submit")
def submit_academy_quiz(req: QuizSubmitRequest):
    quiz = ACADEMY_QUIZZES.get(req.module_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz module not found.")
    if req.answer_index != quiz["correct_index"]:
        raise HTTPException(status_code=400, detail="Incorrect answer—review the concept and try again!")

    ks_path = KEYSTORE_DIR / f"{req.wallet_label.lower()}.keystore.json"
    if not ks_path.exists():
        raise HTTPException(status_code=404, detail="Wallet not found.")
    addr = json.loads(ks_path.read_text(encoding="utf-8"))["address"]

    cur = node.conn.cursor()
    cur.execute("SELECT COUNT(*) AS cnt FROM completed_quizzes WHERE address = ? AND module_id = ?;", (addr, req.module_id))
    if cur.fetchone()["cnt"] > 0:
        raise HTTPException(status_code=400, detail="Grant already claimed for this module!")

    with node.conn:
        node.conn.execute("INSERT INTO completed_quizzes (address, module_id) VALUES (?, ?);", (addr, req.module_id))
    liquidity_pool.credit_susd(addr, quiz["grant_usd"], f"Silk Academy Passed: {quiz['title']}")
    return {"status": f"Passed! +${quiz['grant_usd']:.2f} sUSD graduation grant credited."}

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
        raise HTTPException(status_code=400, detail="Use XAU_TO_SLK or SLK_TO_XAU.")
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

@app.post("/app/pay-susd")
def pay_with_susd(req: SusdPayRequest):
    ks_path = KEYSTORE_DIR / f"{req.sender_label.lower()}.keystore.json"
    if not ks_path.exists():
        raise HTTPException(status_code=404, detail="Sender wallet not found.")
    try:
        wallet = HybridPQCWallet.load_keystore(ks_path, req.sender_passphrase)
        liquidity_pool.spend_susd(wallet.address, req.recipient_address, req.usd_amount, req.note)
        return {"status": f"Paid ${req.usd_amount:.2f} sUSD ({req.note})"}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

@app.post("/market/order")
def place_market_order(req: OrderRequest):
    ks_path = KEYSTORE_DIR / f"{req.wallet_label.lower()}.keystore.json"
    if not ks_path.exists():
        raise HTTPException(status_code=404, detail="Wallet not found.")
    try:
        wallet = HybridPQCWallet.load_keystore(ks_path, req.passphrase)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=str(err))

    pair = req.pair.upper()
    side = req.side.upper()
    rates = liquidity_pool.get_market_rates()

    try:
        if pair == "SLK/USD":
            slk_qty = round(req.usd_amount / rates["slk_usd"], 4)
            if side == "BUY":
                liquidity_pool.spend_susd(wallet.address, "silk1vault_public_liquidity_and_market_making", req.usd_amount, f"Buy {slk_qty} SLK")
                node.fund_test_account(wallet.address, slk_qty)
                liquidity_pool.slk_reserve = max(10_000.0, liquidity_pool.slk_reserve - slk_qty * 0.25)
                liquidity_pool._record_price_tick()
            else:
                tx = SilkTransaction(
                    chain_id=node.chain_id,
                    sender=wallet.address,
                    recipient="silk1vault_public_liquidity_and_market_making",
                    amount_uslk=int(round(slk_qty * USLK_PER_SLK)),
                    usd_equivalent=req.usd_amount,
                    nonce=node.nonces.get(wallet.address, 0),
                    sender_kyc_tier=wallet.kyc_tier,
                )
                tx.signatures = wallet.sign_payload(tx.canonical_bytes())
                res = node.submit_transaction(tx)
                if not res.startswith("[ACCEPTED"):
                    raise ValueError(res)
                node.seal_block()
                liquidity_pool.credit_susd(wallet.address, req.usd_amount, f"Sold {slk_qty} SLK for ${req.usd_amount:.2f} sUSD")
                liquidity_pool.slk_reserve += slk_qty * 0.25
                liquidity_pool._record_price_tick()
            return {"pair": pair, "side": side, "price_usd": rates["slk_usd"], "quantity": slk_qty, "asset": "SLK", "usd_total": req.usd_amount}

        return liquidity_pool.execute_user_trade(wallet.address, pair, side, req.usd_amount)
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
        raise HTTPException(status_code=400, detail=f"Wallet '{req.label}' already exists.")
    wallet = HybridPQCWallet(req.label, kyc_tier=req.kyc_tier)
    wallet.save_keystore(KEYSTORE_DIR, req.passphrase)
    if req.initial_grant_slk > 0:
        node.fund_test_account(wallet.address, req.initial_grant_slk)
    liquidity_pool.ensure_user_portfolio(wallet.address, default_susd=50.0)
    return {"label": wallet.label, "address": wallet.address, "kyc_tier": wallet.kyc_tier}

@app.get("/balance/{address}")
def get_balance(address: str):
    bal_uslk = node.balances.get(address, 0)
    return {"address": address, "balance_uslk": bal_uslk, "balance_slk": bal_uslk / USLK_PER_SLK, "nonce": node.nonces.get(address, 0)}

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
    return {"status": result, "tx_hash": tx.tx_hash(), "sender": tx.sender, "recipient": tx.recipient, "amount_slk": req.amount_slk, "nonce": tx.nonce}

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
