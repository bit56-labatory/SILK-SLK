import time
from fastapi.testclient import TestClient
from api import app

def run_smoke_test():
    client = TestClient(app)
    handle = f"Smoke_{int(time.time())}"
    pw = "strong-pass-2026!"

    reg = client.post("/auth/register", json={"handle": handle, "passphrase": pw, "kyc_tier": 1})
    assert reg.status_code == 200, reg.text
    token = reg.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    start_susd = me.json()["portfolio"]["sUSD"]
    assert start_susd == 50.0, f"Expected 50.0 sUSD, got {start_susd}"

    pay = client.post(
        "/app/pay-susd",
        headers=headers,
        json={"recipient_address": "silk1smoke_peer", "usd_amount": 10.0, "note": "Smoke 0% check"},
    )
    assert pay.status_code == 200, pay.text
    after_pay = client.get("/auth/me", headers=headers).json()["portfolio"]["sUSD"]
    assert abs(after_pay - 40.0) < 1e-6, f"Expected 0% fee (40.0 left), got {after_pay}"

    order = client.post("/market/order", headers=headers, json={"pair": "SLK/USD", "side": "BUY", "usd_amount": 10.0})
    assert order.status_code == 200, order.text
    assert abs(order.json()["fee_usd"] - 0.03) < 1e-6, order.text

    quiz = client.post("/academy/submit", headers=headers, json={"module_id": "mod1", "answer_index": 0})
    assert quiz.status_code == 200, quiz.text

    atk = client.post(
        "/tx/send",
        json={
            "sender_label": handle,
            "sender_passphrase": pw,
            "recipient_address": "silk1target",
            "amount_slk": 99.0,
            "usd_equivalent": 45.0,
            "tx_type": "EXPLOIT_FLASH_DRAIN",
        },
    )
    assert atk.status_code == 200 and "QUARANTINED" in atk.json()["status"], atk.text
    new_pw = "rotated-pass-2027!"
    rot = client.post(
        "/auth/rotate-passphrase",
        headers=headers,
        json={"current_passphrase": pw, "new_passphrase": new_pw},
    )
    assert rot.status_code == 200 and rot.json()["address"] == me.json()["address"], rot.text

    for _ in range(5):
        bad = client.post("/auth/login", json={"handle": handle, "passphrase": "wrong-password"})
        assert bad.status_code == 401, bad.text
    locked = client.post("/auth/login", json={"handle": handle, "passphrase": new_pw})
    assert locked.status_code == 429, locked.text
    proof = client.get(f"/proofs/account/{me.json()['address']}")
    assert proof.status_code == 200 and proof.json()["verified"] is True, proof.text

    cash_dep = client.post(
        "/app/deposit-susd",
        headers=headers,
        json={"usd_amount": 25.00, "bank_label": "Smoke Checking (Sandbox)"},
    )
    assert cash_dep.status_code == 200, cash_dep.text
    dep_json = cash_dep.json()
    assert dep_json["fee_usd"] == 0.0 and dep_json["credited_susd"] == 25.0, dep_json

    cash_wd = client.post(
        "/app/withdraw-susd",
        headers=headers,
        json={"usd_amount": 10.00, "bank_label": "Smoke Checking (Sandbox)"},
    )
    assert cash_wd.status_code == 200, cash_wd.text
    wd_json = cash_wd.json()
    assert wd_json["fee_usd"] == 0.0 and wd_json["payout_usd"] == 10.0, wd_json

    print(f"PASS: register, login, 0% sUSD pay, 0.3% SLK swap, quiz, and AI quarantine verified for {handle}")

if __name__ == "__main__":
    run_smoke_test()

 
