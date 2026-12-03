"""Key derivation and AEAD construction. All primitives come from `cryptography`."""

from __future__ import annotations

import hashlib
import unicodedata
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..errors import FormatError
from .format import CIPHER_AES256GCM, CIPHER_CHACHA20, KdfParams

AEAD = AESGCM | ChaCha20Poly1305


def password_bytes(password: str) -> bytes:
    """NFKC-normalise so the same password typed on different systems matches."""
    return unicodedata.normalize("NFKC", password).encode("utf-8")


def keyfile_digest(path: str | Path) -> bytes:
    """BLAKE2b-256 of the whole keyfile (streamed, so large keyfiles are fine)."""
    h = hashlib.blake2b(digest_size=32)
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.digest()


def build_secret(password: str | None, kf_digest: bytes | None) -> bytes:
    """Combine password and/or keyfile into one fixed-size secret (unambiguous encoding)."""
    pw = password_bytes(password) if password else b""
    h = hashlib.blake2b(digest_size=64, person=b"bruxeon-secret")
    h.update(len(pw).to_bytes(8, "big"))
    h.update(pw)
    kf = kf_digest or b""
    h.update(len(kf).to_bytes(1, "big"))
    h.update(kf)
    return h.digest()


def argon2_derive(secret: bytes, salt: bytes, kdf: KdfParams, length: int = 32) -> bytes:
    return Argon2id(
        salt=salt,
        length=length,
        iterations=kdf.iterations,
        lanes=kdf.lanes,
        memory_cost=kdf.memory_kib,
    ).derive(secret)


def payload_key(master: bytes, header_raw: bytes) -> bytes:
    """Derive the per-file key, bound to the exact header bytes (tamper-evident header)."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"bruxeon/v1/payload" + header_raw,
    ).derive(master)


def hybrid_master(
    ss_x25519: bytes,
    ss_mlkem: bytes,
    eph_pub: bytes,
    kem_ct: bytes,
    recipient_x25519: bytes,
    recipient_mlkem: bytes,
) -> bytes:
    """Combine the classical and post-quantum shared secrets.

    Both secrets feed one HKDF, together with every public value they were derived
    from. An attacker must break *both* X25519 and ML-KEM-768 to recover the key.
    """
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"bruxeon/v1/hybrid" + eph_pub + kem_ct + recipient_x25519 + recipient_mlkem,
    ).derive(ss_x25519 + ss_mlkem)


def make_aead(cipher_id: int, key: bytes) -> AEAD:
    if cipher_id == CIPHER_AES256GCM:
        return AESGCM(key)
    if cipher_id == CIPHER_CHACHA20:
        return ChaCha20Poly1305(key)
    raise FormatError(f"Unknown cipher id {cipher_id}.")
