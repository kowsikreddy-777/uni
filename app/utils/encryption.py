"""
AES-256-GCM encryption utility for Credential Vault.
Uses AESGCM from cryptography.hazmat for authenticated encryption.
Key is derived from SECRET_KEY using HKDF-SHA256 to produce a proper 256-bit key.
"""
import os
import base64
from app.core.config import settings


def _get_key() -> bytes:
    """Derive a 32-byte AES-256 key from SECRET_KEY using HKDF-SHA256."""
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.backends import default_backend
    hkdf = HKDF(
        algorithm=SHA256(),
        length=32,
        salt=b"upmp-credential-vault-v1",
        info=b"aes-256-gcm-key",
        backend=default_backend(),
    )
    return hkdf.derive(settings.SECRET_KEY.encode("utf-8"))


def encrypt(plaintext: str) -> str:
    """Encrypt plaintext using AES-256-GCM. Returns base64-encoded nonce+ciphertext."""
    if not plaintext:
        return plaintext
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = _get_key()
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)  # 96-bit nonce for GCM
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    # Prepend nonce to ciphertext, then base64-encode
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")


def decrypt(ciphertext: str) -> str:
    """Decrypt AES-256-GCM ciphertext. Handles both new GCM format and legacy Fernet."""
    if not ciphertext:
        return ciphertext
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key = _get_key()
        aesgcm = AESGCM(key)
        raw = base64.urlsafe_b64decode(ciphertext.encode("utf-8"))
        nonce = raw[:12]
        ct = raw[12:]
        return aesgcm.decrypt(nonce, ct, None).decode("utf-8")
    except Exception:
        # Fallback: try legacy Fernet decryption for existing data
        try:
            from cryptography.fernet import Fernet
            legacy_key = base64.urlsafe_b64encode(settings.SECRET_KEY[:32].encode().ljust(32, b"0"))
            f = Fernet(legacy_key)
            return f.decrypt(ciphertext.encode()).decode()
        except Exception:
            return ciphertext  # Return as-is if all decryption fails
