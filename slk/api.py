from collections import defaultdict, deque
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from bft_gossip import BFTVote, SilkBFTGossipNode, max_byzantine_faults, quorum_threshold
from keygen_validators import BASE_DIR
from ledger import SilkLedgerNode
from oracle import SilkLiquidityEngine
from proofs import build_account_merkle_proof, verify_account_proof
from wallet import HybridPQCWallet

BASE_PATH = Path(BASE_DIR)
GENESIS_PATH = BASE_PATH / "genesis.json"
KEYSTORE_DIR = BASE_PATH / "keystores"
KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR = BASE_PATH / "static"

GENESIS_CFG = json.loads(GENESIS_PATH.read_text(encoding="utf-8"))
node = SilkLedgerNode(GENESIS_CFG)
liquidity_pool = SilkLiquidityEngine(node.conn)

_SESSION_SECRET = os.environ.get("SILK_SESSION_SECRET") or secrets.token_hex(32)
_FAILED_LOGINS = defaultdict(deque)
_MAX_LOGIN_ATTEMPTS = 5
_LOCKOUT_WINDOW_SEC = 60.0

app = FastAPI(title="Silk Layer-1 Node & App API")
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _issue_session_token(label: str, address: str) -> str:
    payload = f"{label}:{address}:{int(time.time())}"
    sig = hmac.new(_SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def _verify_session_token(authorization: str):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header.")
    raw = authorization.split(" ", 1)[1].strip()
    parts = raw.rsplit(":", 1)
    if len(parts) != 2:
        raise HTTPException(status_code=401, detail="Malformed session token.")
    payload, sig = parts
    expected = hmac.new(_SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(status_code=401, detail="Invalid session token signature.")
    fields = payload.split(":")
    if len(fields) < 3:
        raise HTTPException(status_code=401, detail="Invalid session payload.")
    return fields[0], fields[1]


def _page(filename: str) -> FileResponse:
    target = BASE_PATH / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Page not found: {filename}")
    return FileResponse(str(target))


@app.get("/")
def page_home():
    return _page("dashboard.html")


@app.get("/silk-pay")
def page_silk_pay():
    return _page("silk_pay.html")


@app.get("/academy")
def page_academy():
    return _page("academy_page.html")


@app.get("/finances")
def page_finances():
    return _page("finances.html")


@app.get("/investments")
def page_investments():
    return _page("investments.html")


@app.get("/demos")
def page_demos():
    return _page("demos.html")


@app.get("/app")
def page_app():
    return _page("app.html")
def _check_login_throttle(handle: str):
    now = time.time()
    q = _FAILED_LOGINS[handle.lower()]
    while q and (now - q[0]) > _LOCKOUT_WINDOW_SEC:
        q.popleft()
    if len(q) >= _MAX_LOGIN_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Wait 60 seconds and try again.",
        )


def _record_login_failure(handle: str):
    _FAILED_LOGINS[handle.lower()].append(time.time())


def _clear_login_failures(handle: str):
    _FAILED_LOGINS.pop(handle.lower(), None)


class RegisterRequest(BaseModel):
    handle: str
    passphrase: str
    kyc_tier: int = 1


class LoginRequest(BaseModel):
    handle: str
    passphrase: str


class RotatePassphraseRequest(BaseModel):
    current_passphrase: str
    new_passphrase: str


@app.post("/auth/register")
def auth_register(req: RegisterRequest):
    handle = req.handle.strip()
    if not handle or len(req.passphrase) < 8:
        raise HTTPException(status_code=400, detail="Provide a handle and a passphrase (8+ chars).")
    ks_path = KEYSTORE_DIR / f"{handle}.keystore.json"
    if ks_path.exists():
        raise HTTPException(status_code=409, detail="Handle already registered.")
    wallet = HybridPQCWallet.create(label=handle, kyc_tier=req.kyc_tier)
    wallet.save_keystore(KEYSTORE_DIR, req.passphrase)
    node.fund_test_account(wallet.address, 100.0)
    token = _issue_session_token(wallet.label, wallet.address)
    return {
        "token": token,
        "label": wallet.label,
        "address": wallet.address,
        "kyc_tier": wallet.kyc_tier,
    }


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
class PeerPayRequest(BaseModel):
    recipient: str
    usd_amount: float
    note: str = ""


class CashTransferRequest(BaseModel):
    usd_amount: float
    bank_label: str = "Linked Checking •••• 4821 (Sandbox)"


class MarketOrderRequest(BaseModel):
    pair: str = "SLK/USD"
    side: str = "BUY"
    usd_amount: float


@app.get("/app/me")
def app_me(authorization: str = Header(default="")):
    label, address = _verify_session_token(authorization)
    susd_bal = round(float(getattr(node, "susd_balances", {}).get(address, 0.0)), 2)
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


@app.post("/app/pay-susd")
def app_pay_susd(req: PeerPayRequest, authorization: str = Header(default="")):
    if req.usd_amount <= 0:
        raise HTTPException(status_code=400, detail="Enter an amount above $0.00.")
    label, address = _verify_session_token(authorization)
    amt = round(float(req.usd_amount), 2)
    recipient = req.recipient.strip()
    if not recipient:
        raise HTTPException(status_code=400, detail="Recipient is required.")
    try:
        node.record_susd_withdrawal(address=address, usd_amount=amt, bank_label=f"Silk Pay -> {recipient}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "status": f"Sent ${amt:.2f} sUSD to {recipient} (0% fee).",
        "from": label,
        "recipient": recipient,
        "fee_usd": 0.0,
    }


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


@app.post("/market/order")
def market_order(req: MarketOrderRequest, authorization: str = Header(default="")):
    if req.usd_amount <= 0:
        raise HTTPException(status_code=400, detail="Enter an order amount above $0.00.")
    _, address = _verify_session_token(authorization)
    gross = round(float(req.usd_amount), 2)
    fee = round(gross * 0.003, 2)
    net = round(gross - fee, 2)
    side = req.side.strip().upper()
    if side not in ("BUY", "SELL"):
        raise HTTPException(status_code=400, detail="Side must be BUY or SELL.")
    return {
        "status": f"{side} {req.pair}: gross ${gross:.2f}, fee ${fee:.2f} (0.3%), net ${net:.2f}.",
        "address": address,
        "pair": req.pair,
        "side": side,
        "gross_usd": gross,
        "fee_usd": fee,
        "net_usd": net,
    }


@app.get("/academy/quizzes")
def academy_quizzes():
    return {
        "quizzes": [
            {"id": "susd-vs-slk", "title": "sUSD (1:1 Cash) vs. SLK (Floating)", "reward": "Sandbox Badge"},
            {"id": "pqc-keys", "title": "Hybrid Ed25519 + ML-DSA-65 Keys", "reward": "Sandbox Badge"},
        ]
    }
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


@app.get("/proofs/account/{address}")
def get_account_merkle_proof(address: str):
    try:
        proof = build_account_merkle_proof(dict(node.balances), address)
    except KeyError:
        raise HTTPException(status_code=404, detail="Address not found in ledger state.")
    proof["verified"] = verify_account_proof(proof)
    return proof


@app.post("/p2p/block")
def receive_p2p_block(payload: P2PBlockPayload, x_silk_p2p_secret: str = Header(default="")):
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
def receive_p2p_vote(payload: P2PVotePayload, x_silk_p2p_secret: str = Header(default="")):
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
