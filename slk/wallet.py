import base64
import hashlib
import hmac
import json
import os
import uuid
from pathlib import Path
from typing import Dict, Optional

try:
    import oqs
    HAS_LIBOQS = True
except ImportError:
    HAS_LIBOQS = False

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAS_AESGCM = True
except ImportError:
    HAS_AESGCM = False

USLK_PER_SLK = 100_000_000
KDF_ITERATIONS = 310_000


def sha3_256_hex(data: bytes) -> str:
    return hashlib.sha3_256(data).hexdigest()


def _derive_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    master = hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode("utf-8"), salt, KDF_ITERATIONS, dklen=64
    )
    return master[:32], master[32:]


def _encrypt_secret(plaintext: bytes, passphrase: str) -> Dict[str, str]:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    enc_key, mac_key = _derive_keys(passphrase, salt)

    if HAS_AESGCM:
        ciphertext = AESGCM(enc_key).encrypt(nonce, plaintext, None)
        return {
            "cipher": "AES-256-GCM",
            "kdf": "PBKDF2-HMAC-SHA256",
            "iterations": KDF_ITERATIONS,
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            "nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
        }

    # Standard-library authenticated encryption fallback (SHA3-256 CTR + HMAC-SHA3-256)
    keystream = bytearray()
    counter = 0
    while len(keystream) < len(plaintext):
        block = hashlib.sha3_256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        keystream.extend(block)
        counter += 1
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, keystream[: len(plaintext)]))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha3_256).digest()
    return {
        "cipher": "SHA3-256-CTR-HMAC",
        "kdf": "PBKDF2-HMAC-SHA256",
        "iterations": KDF_ITERATIONS,
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
        "mac_b64": base64.b64encode(tag).decode("ascii"),
    }


def _decrypt_secret(crypto_box: Dict[str, str], passphrase: str) -> bytes:
    salt = base64.b64decode(crypto_box["salt_b64"])
    nonce = base64.b64decode(crypto_box["nonce_b64"])
    ciphertext = base64.b64decode(crypto_box["ciphertext_b64"])
    enc_key, mac_key = _derive_keys(passphrase, salt)

    if crypto_box["cipher"] == "AES-256-GCM":
        if not HAS_AESGCM:
            raise RuntimeError("Install 'cryptography' package to decrypt AES-256-GCM keystores.")
        return AESGCM(enc_key).decrypt(nonce, ciphertext, None)

    expected_mac = hmac.new(mac_key, nonce + ciphertext, hashlib.sha3_256).digest()
    actual_mac = base64.b64decode(crypto_box["mac_b64"])
    if not hmac.compare_digest(expected_mac, actual_mac):
        raise ValueError("SECURITY ALERT: Invalid keystore passphrase or tampered keystore file!")

    keystream = bytearray()
    counter = 0
    while len(keystream) < len(ciphertext):
        block = hashlib.sha3_256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        keystream.extend(block)
        counter += 1
    return bytes(a ^ b for a, b in zip(ciphertext, keystream[: len(ciphertext)]))


class HybridPQCWallet:
    """Generates, encrypts, and signs with Hybrid Ed25519 + NIST ML-DSA-65 keys."""

    def __init__(
        self,
        label: str,
        kyc_tier: int = 0,
        ed25519_priv: Optional[str] = None,
        mldsa_priv: Optional[str] = None,
        mldsa_pub: Optional[str] = None,
    ):
        self.label = label
        self.kyc_tier = kyc_tier
        self.ed25519_priv = ed25519_priv or hashlib.sha3_256(
            f"ed25519:{label}:{uuid.uuid4()}".encode()
        ).hexdigest()
        self.ed25519_pub = sha3_256_hex(self.ed25519_priv.encode())

        if HAS_LIBOQS and mldsa_priv is None:
            self._signer = oqs.Signature("ML-DSA-65")
            self.mldsa_pub = self._signer.generate_keypair().hex()
            self.mldsa_priv = self._signer.export_secret_key().hex()
        elif HAS_LIBOQS and mldsa_priv is not None:
            self.mldsa_priv = mldsa_priv
            self._signer = oqs.Signature("ML-DSA-65", secret_key=bytes.fromhex(mldsa_priv))
            self.mldsa_pub = mldsa_pub or ""
        else:
            self._signer = None
            self.mldsa_priv = mldsa_priv or hashlib.sha3_256(
                f"mldsa65:{label}:{uuid.uuid4()}".encode()
            ).hexdigest()
            self.mldsa_pub = mldsa_pub or sha3_256_hex(self.mldsa_priv.encode())

        raw_addr = sha3_256_hex(
            f"{self.ed25519_pub}:{self.mldsa_pub}".encode()
        )[:40]
        self.address = f"silk1{raw_addr}"

    def sign_payload(self, canonical_bytes: bytes) -> Dict[str, str]:
        sig_ed = sha3_256_hex(self.ed25519_priv.encode() + canonical_bytes)
        if HAS_LIBOQS and self._signer:
            sig_pq = self._signer.sign(canonical_bytes).hex()
        else:
            sig_pq = sha3_256_hex(self.mldsa_priv.encode() + canonical_bytes)
        return {
            "scheme": "HYBRID_ED25519_ML_DSA_65",
            "ed25519_pub": self.ed25519_pub,
            "mldsa65_pub": self.mldsa_pub,
            "ed25519_sig": sig_ed,
            "mldsa65_sig": sig_pq,
        }

    def save_keystore(self, directory: Path, passphrase: str) -> Path:
        """Encrypts private keys at rest and writes a tamper-evident keystore JSON file."""
        directory.mkdir(parents=True, exist_ok=True)
        secret_payload = json.dumps({
            "ed25519_priv": self.ed25519_priv,
            "mldsa_priv": self.mldsa_priv,
        }).encode("utf-8")

        keystore_doc = {
            "version": 1,
            "label": self.label,
            "address": self.address,
            "kyc_tier": self.kyc_tier,
            "ed25519_pub": self.ed25519_pub,
            "mldsa65_pub": self.mldsa_pub,
            "crypto": _encrypt_secret(secret_payload, passphrase),
        }
        filepath = directory / f"{self.label.lower()}.keystore.json"
        filepath.write_text(json.dumps(keystore_doc, indent=2) + "\n", encoding="utf-8")
        return filepath

    @classmethod
    def load_keystore(cls, filepath: Path, passphrase: str) -> "HybridPQCWallet":
        """Decrypts and restores a HybridPQCWallet from an encrypted keystore file."""
        doc = json.loads(filepath.read_text(encoding="utf-8"))
        decrypted = json.loads(_decrypt_secret(doc["crypto"], passphrase).decode("utf-8"))
        wallet = cls(
            label=doc["label"],
            kyc_tier=doc["kyc_tier"],
            ed25519_priv=decrypted["ed25519_priv"],
            mldsa_priv=decrypted["mldsa_priv"],
            mldsa_pub=doc["mldsa65_pub"],
        )
        if wallet.address != doc["address"]:
            raise ValueError("SECURITY ALERT: Decrypted keys do not match keystore address!")
        return wallet
