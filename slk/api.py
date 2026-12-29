import base64
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Header, HTTPException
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
SESSION_SECRET = os.environ.get("SILK_SESSION_SECRET", "silk-session-key-v1-2026").encode("utf-8")

with open(GENESIS_PATH, "r", encoding="utf-8") as f:
    GENESIS_CFG = json.load(f)

node = SilkLedgerNode(GENESIS_CFG)
liquidity_pool = SilkLiquidityEngine(node.conn)

def _issue_session_token(label: str, address: str) -> str:
    exp = int(time.time()) + 86400
    payload = f"{label}|{address}|{exp}".encode("utf-8")
    sig = hmac.new(SESSION_SECRET, payload, hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{label}|{address}|{exp}|{sig}".encode("utf-8")).decode("ascii")

def _verify_session_token(auth_header: Optional[str]) -> tuple[str, str]:
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
    token = auth_header.split(" ", 1)[1].strip()
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        label, address, exp_str, sig = raw.split("|")
        if int(exp_str) < int(time.time()):
            raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
        expected = hmac.new(SESSION_SECRET, f"{label}|{address}|{exp_str}".encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise HTTPException(status_code=401, detail="Invalid session token.")
        return label, address
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Malformed session token.")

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
class AuthRegisterRequest(BaseModel):
    handle: str = Field(..., min_length=3, example="Jordan_NJ_2027")
    passphrase: str = Field(..., min_length=8, example="strong-pass-2026!")
    kyc_tier: int = Field(1, ge=0, le=2, example=1)

class AuthLoginRequest(BaseModel):
    handle: str = Field(..., example="Scholar_Grad_2027")
    passphrase: str = Field(..., example="strong-pass-2026!")

class CreateWalletRequest(BaseModel):
    label: str
    kyc_tier: int = Field(1, ge=0, le=2)
    passphrase: str = Field(..., min_length=8)
    initial_grant_slk: float = Field(100.0, ge=0.0)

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
    recipient_address: str
    usd_amount: float = Field(..., gt=0.0)
    note: str = "Merchant QR Payment"

class SwapRequest(BaseModel):
    direction: str
    amount: float = Field(..., gt=0.0)

class OrderRequest(BaseModel):
    pair: str
    side: str
    usd_amount: float = Field(..., gt=0.0)

class QuizSubmitRequest(BaseModel):
    module_id: str
    answer_index: int

from academy import ACADEMY_CURRICULUM as ACADEMY_QUIZZES

@app.get("/", response_class=HTMLResponse)
def serve_dashboard():
    html_path = BASE_DIR / "dashboard.html"
    return html_path.read_text(encoding="utf-8") if html_path.exists() else "<h1>Silk Node Online</h1>"

@app.get("/app", response_class=HTMLResponse)
def serve_silk_consumer_app():
    app_path = BASE_DIR / "app.html"
    return app_path.read_text(encoding="utf-8") if app_path.exists() else "<h1>Silk App</h1>"

def _serve_page(filename: str, fallback_title: str) -> str:
    page_path = BASE_DIR / filename
    return page_path.read_text(encoding="utf-8") if page_path.exists() else f"<h1>{fallback_title}</h1>"

@app.get("/silk-pay", response_class=HTMLResponse)
def serve_silk_pay_page():
    return _serve_page("silk_pay.html", "Silk Lifestyle & Pay")

@app.get("/academy", response_class=HTMLResponse)
def serve_academy_page():
    return _serve_page("academy_page.html", "Silk Academy")

@app.get("/finances", response_class=HTMLResponse)
def serve_finances_page():
    return _serve_page("finances.html", "Silk Finances")

@app.get("/investments", response_class=HTMLResponse)
def serve_investments_page():
    return _serve_page("investments.html", "Silk Investments")

@app.get("/demos", response_class=HTMLResponse)
def serve_demos_page():
    return _serve_page("demos.html", "Silk Hosted Live Demos")

@app.post("/auth/register")
def auth_register(req: AuthRegisterRequest):
    clean_label = req.handle.strip().replace(" ", "_")
    ks_path = KEYSTORE_DIR / f"{clean_label.lower()}.keystore.json"
    if ks_path.exists():
        raise HTTPException(status_code=400, detail="Handle already registered. Please sign in.")
    wallet = HybridPQCWallet(clean_label, kyc_tier=req.kyc_tier)
    wallet.save_keystore(KEYSTORE_DIR, req.passphrase)
    node.fund_test_account(wallet.address, 100.0)
    node.seal_block()
    liquidity_pool.ensure_user_portfolio(wallet.address, default_susd=50.0)
    token = _issue_session_token(wallet.label, wallet.address)
    return {"token": token, "label": wallet.label, "address": wallet.address, "kyc_tier": wallet.kyc_tier}

class LoginRequest(BaseModel):
    handle: str
    passphrase: str

@app.post("/auth/login")
def login(req: LoginRequest):
    _check_login_throttle(req.handle)
    ks_path = KEYSTORE_DIR / f"{req.handle}.keystore.json"
    if not ks_path.exists():
        _record_login_failure(req.handle)
        raise HTTPException(status_code=401, detail="Invalid handle or passphrase.")
    try:
        wallet = HybridPQCWallet.load_keystore(ks_path, req.passphrase)
    except Exception:
        _record_login_failure(req.handle)
        raise HTTPException(status_code=401, detail="Invalid handle or passphrase.")
    _clear_login_failures(req.handle)
    token = _issue_session_token(wallet.label, wallet.address)
    return {
        "token": token,
        "label": wallet.label,
        "address": wallet.address,
        "kyc_tier": wallet.kyc_tier,
    }

import time as _time
from collections import defaultdict, deque

_FAILED_LOGINS = defaultdict(deque)
_MAX_LOGIN_ATTEMPTS = 5
_LOCKOUT_WINDOW_SEC = 60.0

def _check_login_throttle(handle: str):
    now = _time.time()
    q = _FAILED_LOGINS[handle.lower()]
    while q and (now - q[0]) > _LOCKOUT_WINDOW_SEC:
        q.popleft()
    if len(q) >= _MAX_LOGIN_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Wait 60 seconds and try again.")

def _record_login_failure(handle: str):
    _FAILED_LOGINS[handle.lower()].append(_time.time())

def _clear_login_failures(handle: str):
    _FAILED_LOGINS.pop(handle.lower(), None)

class RotatePassphraseRequest(BaseModel):
    current_passphrase: str
    new_passphrase: str

@app.post("/auth/rotate-passphrase")
def rotate_passphrase(req: RotatePassphraseRequest, authorization: str = Header(default="")):
    if len(req.new_passphrase) < 8:
        raise HTTPException(status_code=400, detail="New passphrase must be at least 8 characters.")
    label, address = _verify_session_token(authorization)
    try:
        wallet = HybridPQCWallet.load_keystore(KEYSTORE_DIR / f"{label}.keystore.json", req.current_passphrase)
    except Exception:
        raise HTTPException(status_code=401, detail="Current passphrase is incorrect.")
    wallet.save_keystore(KEYSTORE_DIR, req.new_passphrase)
    return {"status": "Passphrase rotated", "label": label, "address": address}

@app.get("/auth/me")
def auth_me(authorization: Optional[str] = Header(None)):
    label, addr = _verify_session_token(authorization)
    ks_path = KEYSTORE_DIR / f"{label.lower()}.keystore.json"
    if not ks_path.exists():
        raise HTTPException(status_code=404, detail="Keystore missing.")
    doc = json.loads(ks_path.read_text(encoding="utf-8"))
    slk_bal = node.balances.get(addr, 0) / USLK_PER_SLK
    portfolio = liquidity_pool.get_portfolio(addr, slk_bal)
    return {"label": doc["label"], "address": addr, "kyc_tier": doc["kyc_tier"], "portfolio": portfolio}
@app.get("/wallets")
def list_wallets():
    KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
    wallets = []
    for file in sorted(KEYSTORE_DIR.glob("*.keystore.json")):
        doc = json.loads(file.read_text(encoding="utf-8"))
        addr = doc["address"]
        slk_bal = node.balances.get(addr, 0) / USLK_PER_SLK
        wallets.append({
            "label": doc["label"],
            "address": addr,
            "kyc_tier": doc["kyc_tier"],
            "balance_slk": slk_bal,
            "nonce": node.nonces.get(addr, 0),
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
        k: {
            "title": v["title"],
            "grant_usd": v["grant_usd"],
            "summary": v["summary"],
            "market_lab": v["market_lab"],
            "question": v["question"],
            "options": v["options"],
        }
        for k, v in ACADEMY_QUIZZES.items()
    }

@app.post("/academy/submit")
def submit_academy_quiz(req: QuizSubmitRequest, authorization: Optional[str] = Header(None)):
    label, addr = _verify_session_token(authorization)
    quiz = ACADEMY_QUIZZES.get(req.module_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz module not found.")
    if req.answer_index != quiz["correct_index"]:
        raise HTTPException(status_code=400, detail="Incorrect answer—review the concept and try again!")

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
def pay_with_susd(req: SusdPayRequest, authorization: Optional[str] = Header(None)):
    label, sender_addr = _verify_session_token(authorization)
    try:
        liquidity_pool.spend_susd(sender_addr, req.recipient_address, req.usd_amount, req.note)
        return {"status": f"Paid ${req.usd_amount:.2f} sUSD ({req.note})"}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

@app.post("/market/order")
def place_market_order(req: OrderRequest, authorization: Optional[str] = Header(None)):
    label, addr = _verify_session_token(authorization)
    ks_path = KEYSTORE_DIR / f"{label.lower()}.keystore.json"
    doc = json.loads(ks_path.read_text(encoding="utf-8"))
    if doc["kyc_tier"] == 0:
        raise HTTPException(status_code=403, detail="Tier 0 accounts must complete 18+ / .edu verification before trading.")

    pair = req.pair.upper()
    side = req.side.upper()
    rates = liquidity_pool.get_market_rates()

    try:
        if pair == "SLK/USD":
            fee_usd = round(req.usd_amount * liquidity_pool.swap_fee_rate, 4)
            net_usd = round(req.usd_amount - fee_usd, 4)
            slk_qty = round(net_usd / rates["slk_usd"], 4)
            liquidity_pool.fees_collected_usd += fee_usd
            if side == "BUY":
                liquidity_pool.spend_susd(
                    addr,
                    "silk1vault_public_liquidity_and_market_making",
                    req.usd_amount,
                    f"Buy {slk_qty} SLK (0.3% fee: ${fee_usd:.2f})",
                )
                node.fund_test_account(addr, slk_qty)
                liquidity_pool.slk_reserve = max(10_000.0, liquidity_pool.slk_reserve - slk_qty * 0.25)
                liquidity_pool._record_price_tick()
            else:
                gross_slk = round(req.usd_amount / rates["slk_usd"], 4)
                bal_uslk = node.balances.get(addr, 0)
                needed_uslk = int(round(gross_slk * USLK_PER_SLK))
                if bal_uslk < needed_uslk:
                    raise ValueError(f"Insufficient SLK ({bal_uslk / USLK_PER_SLK:.2f} < {gross_slk}).")
                node.balances[addr] -= needed_uslk
                node.balances["silk1vault_public_liquidity_and_market_making"] += needed_uslk
                with node.conn:
                    node.conn.execute("UPDATE accounts SET balance_uslk = ? WHERE address = ?;", (node.balances[addr], addr))
                    node.conn.execute(
                        "UPDATE accounts SET balance_uslk = ? WHERE address = ?;",
                        (node.balances["silk1vault_public_liquidity_and_market_making"], "silk1vault_public_liquidity_and_market_making"),
                    )
                liquidity_pool.credit_susd(
                    addr,
                    round(net_usd, 2),
                    f"Sold {gross_slk} SLK for ${net_usd:.2f} sUSD (0.3% fee: ${fee_usd:.2f})",
                )
                liquidity_pool.slk_reserve += gross_slk * 0.25
                liquidity_pool._record_price_tick()
                slk_qty = gross_slk
            return {
                "pair": pair,
                "side": side,
                "price_usd": rates["slk_usd"],
                "quantity": slk_qty,
                "asset": "SLK",
                "fee_usd": round(fee_usd, 2),
                "usd_total": req.usd_amount,
            }

        return liquidity_pool.execute_user_trade(addr, pair, side, req.usd_amount)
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
    block = node.seal_block()
    if gossip_node.peer_urls:
        gossip_node.broadcast_block(
            {
                "height": block["height"],
                "block_hash": block["block_hash"],
                "state_root": block["state_root"],
                "prev_hash": block.get("prev_hash"),
                "tx_count": block.get("tx_count", 0),
                "proposer": gossip_node.moniker,
            }
        )
    return block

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

from proofs import build_account_merkle_proof, verify_account_proof

@app.get("/proofs/account/{address}")
def get_account_merkle_proof(address: str):
    try:
        proof = build_account_merkle_proof(dict(node.balances), address)
    except KeyError:
        raise HTTPException(status_code=404, detail="Address not found in ledger state.")
    proof["verified"] = verify_account_proof(proof)
    return proof

import hmac
import os
from typing import Optional
from bft_gossip import BFTVote, SilkBFTGossipNode, max_byzantine_faults, quorum_threshold

_GENESIS_VALIDATORS = GENESIS_CFG.get("validators", [])
_NODE_MONIKER = os.environ.get(
    "SILK_VALIDATOR_MONIKER",
    _GENESIS_VALIDATORS[0]["moniker"] if _GENESIS_VALIDATORS else "silk-testnet-validator-01",
)
_NODE_VAL_ADDR = os.environ.get(
    "SILK_VALIDATOR_ADDRESS",
    _GENESIS_VALIDATORS[0]["address"] if _GENESIS_VALIDATORS else "",
)
_PEER_URLS = [
    u.strip().rstrip("/")
    for u in os.environ.get("SILK_PEER_URLS", "").split(",")
    if u.strip()
]
_P2P_SHARED_SECRET = os.environ.get("SILK_P2P_SECRET", "").strip()

gossip_node = SilkBFTGossipNode(
    moniker=_NODE_MONIKER,
    validator_address=_NODE_VAL_ADDR,
    validators=_GENESIS_VALIDATORS,
    peer_urls=_PEER_URLS,
)
_SEEN_GOSSIP_HASHES = set()


def _verify_p2p_secret(x_silk_p2p_secret: str):
    if _P2P_SHARED_SECRET and not hmac.compare_digest(x_silk_p2p_secret, _P2P_SHARED_SECRET):
        raise HTTPException(status_code=401, detail="Invalid P2P shared secret.")


class P2PBlockPayload(BaseModel):
    height: int
    block_hash: str
    state_root: str
    prev_hash: Optional[str] = None
    tx_count: int = 0
    proposer: Optional[str] = None


class P2PVotePayload(BaseModel):
    height: int
    block_hash: str
    validator_address: str
    voting_power: int
    signature: str


@app.post("/p2p/block")
def receive_p2p_block(
    payload: P2PBlockPayload,
    x_silk_p2p_secret: str = Header(default=""),
):
    _verify_p2p_secret(x_silk_p2p_secret)
    if payload.height < 0 or not payload.block_hash:
        raise HTTPException(status_code=400, detail="Invalid block height or block_hash.")

    if payload.block_hash in _SEEN_GOSSIP_HASHES:
        return {
            "status": "duplicate_ignored",
            "moniker": gossip_node.moniker,
            "height": payload.height,
            "block_hash": payload.block_hash,
        }

    _SEEN_GOSSIP_HASHES.add(payload.block_hash)
    finalized = False
    if _NODE_VAL_ADDR and _P2P_SHARED_SECRET:
        vote = gossip_node.sign_prevote(payload.height, payload.block_hash, _P2P_SHARED_SECRET)
        finalized = gossip_node.record_vote(vote)

    return {
        "status": "accepted",
        "moniker": gossip_node.moniker,
        "height": payload.height,
        "block_hash": payload.block_hash,
        "finalized": finalized,
    }


@app.post("/p2p/vote")
def receive_p2p_vote(
    payload: P2PVotePayload,
    x_silk_p2p_secret: str = Header(default=""),
):
    _verify_p2p_secret(x_silk_p2p_secret)
    vote = BFTVote(
        height=payload.height,
        block_hash=payload.block_hash,
        validator_address=payload.validator_address,
        voting_power=payload.voting_power,
        signature=payload.signature,
    )
    try:
        finalized = gossip_node.record_vote(vote)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {
        "status": "vote_recorded",
        "height": vote.height,
        "block_hash": vote.block_hash,
        "finalized": finalized,
    }


@app.get("/p2p/status")
def get_p2p_status():
    return {
        "moniker": gossip_node.moniker,
        "validator_address": gossip_node.validator_address,
        "validator_count": len(gossip_node.validators),
        "max_faulty_f": max_byzantine_faults(len(gossip_node.validators)),
        "total_power": gossip_node.total_power,
        "quorum_power": quorum_threshold(gossip_node.total_power),
        "peer_count": len(gossip_node.peer_urls),
        "seen_blocks": len(_SEEN_GOSSIP_HASHES),
        "finalized_heights": gossip_node.finalized_heights,
    }
class WithdrawSUSDRequest(BaseModel):
    usd_amount: float
    bank_label: str = "Linked Checking (Sandbox)"

@app.post("/app/withdraw-susd")
def withdraw_susd_to_bank(req: WithdrawSUSDRequest, authorization: str = Header(default="")):
    if req.usd_amount <= 0:
        raise HTTPException(status_code=400, detail="Enter an amount above $0.00.")
    label, address = _verify_session_token(authorization)
    amt = round(float(req.usd_amount), 2)
    bank = (req.bank_label or "Linked Checking (Sandbox)").strip()[:60]
    node.record_susd_withdrawal(address=address, usd_amount=amt, bank_label=bank)
    return {
        "status": f"Redeemed ${amt:.2f} sUSD -> ${amt:.2f} USD to {bank} (1:1, 0% fee, sandbox).",
        "label": label,
        "address": address,
        "fee_usd": 0.0,
        "payout_usd": amt,
    }
class CashTransferRequest(BaseModel):
    usd_amount: float
    bank_label: str = "Linked Checking ???? 4821 (Sandbox)"


@app.post("/app/deposit-susd")
def deposit_usd_to_susd(req: CashTransferRequest, authorization: str = Header(default="")):
    if req.usd_amount <= 0:
        raise HTTPException(status_code=400, detail="Enter an amount above $0.00.")
    label, address = _verify_session_token(authorization)
    amt = round(float(req.usd_amount), 2)
    bank = (req.bank_label or "Linked Checking (Sandbox)").strip()[:60]
    try:
        new_bal = node.record_susd_deposit(address=address, usd_amount=amt, bank_label=bank)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "status": f"Deposited ${amt:.2f} USD -> ${amt:.2f} sUSD from {bank} (1:1, 0% fee, sandbox).",
        "label": label,
        "address": address,
        "fee_usd": 0.0,
        "credited_susd": amt,
        "balance_susd": new_bal,
    }


@app.post("/app/withdraw-susd")
def withdraw_susd_to_bank(req: CashTransferRequest, authorization: str = Header(default="")):
    if req.usd_amount <= 0:
        raise HTTPException(status_code=400, detail="Enter an amount above $0.00.")
    label, address = _verify_session_token(authorization)
    amt = round(float(req.usd_amount), 2)
    bank = (req.bank_label or "Linked Checking (Sandbox)").strip()[:60]
    try:
        new_bal = node.record_susd_withdrawal(address=address, usd_amount=amt, bank_label=bank)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "status": f"Redeemed ${amt:.2f} sUSD -> ${amt:.2f} USD to {bank} (1:1, 0% fee, sandbox).",
        "label": label,
        "address": address,
        "fee_usd": 0.0,
        "payout_usd": amt,
        "balance_susd": new_bal,
    }
@app.get("/app/me")
def app_me(authorization: str = Header(default="")):
    label, address = _verify_session_token(authorization)
    node._ensure_cash_tables()
    susd_bal = node._get_cash_susd_balance(address)
    if hasattr(node, "susd_balances"):
        node.susd_balances[address] = susd_bal
    slk_bal = round(int(node.balances.get(address, 0)) / 100_000_000, 8)
    rows = node.conn.execute(
        "SELECT timestamp, category, summary, usd_value FROM activity_log "
        "WHERE address = ? ORDER BY id DESC;",
        (address,),
    ).fetchall()
    activity = [dict(r) for r in rows] if rows else []
    return {
        "label": label,
        "address": address,
        "balance_susd": susd_bal,
        "balance_slk": slk_bal,
        "activity": activity,
    }
