"""Hybrid post-quantum key pairs: X25519 (classical) + ML-KEM-768 (NIST FIPS 203).

Public key file  (``NAME.pub``) is shareable. Private key file (``NAME.key``) is
encrypted with a passphrase (Argon2id + ChaCha20-Poly1305) and written 0600.
"""

from __future__ import annotations

import base64
import hashlib
import os
import struct
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from ..errors import AuthenticationError, FormatError, UsageError
from .crypto import argon2_derive, password_bytes
from .format import SALT_LEN, KdfParams

X25519_LEN = 32
MLKEM768_PUB_LEN = 1184
MLKEM768_SEED_LEN = 64

_PUB_MAGIC = b"BRP\x01"
_SEC_MAGIC = b"BRS\x01"
_SEC_HEAD = struct.Struct(">4sBBI16s")  # magic | iterations | lanes | memory KiB | salt
_NONCE_LEN = 12

PUB_LABEL = "BRUXEON PUBLIC KEY"
SEC_LABEL = "BRUXEON ENCRYPTED PRIVATE KEY"


@dataclass(frozen=True)
class PublicKey:
    x25519: bytes
    mlkem: bytes

    def fingerprint(self) -> str:
        """Short human-comparable ID, e.g. ``A1B2-C3D4-E5F6-0718-293A``."""
        digest = hashlib.sha256(_PUB_MAGIC + self.x25519 + self.mlkem).hexdigest().upper()[:20]
        return "-".join(digest[i : i + 4] for i in range(0, 20, 4))


@dataclass(frozen=True)
class PrivateKey:
    x25519: bytes
    mlkem_seed: bytes

    def public(self) -> PublicKey:
        x = X25519PrivateKey.from_private_bytes(self.x25519).public_key().public_bytes_raw()
        k = MLKEM768PrivateKey.from_seed_bytes(self.mlkem_seed).public_key().public_bytes_raw()
        return PublicKey(x, k)


def generate_keypair() -> PrivateKey:
    return PrivateKey(
        x25519=X25519PrivateKey.generate().private_bytes_raw(),
        mlkem_seed=MLKEM768PrivateKey.generate().private_bytes_raw(),
    )


# ---------------------------------------------------------------- armor helpers
def _armor(label: str, data: bytes) -> str:
    body = base64.b64encode(data).decode("ascii")
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    return f"-----BEGIN {label}-----\n" + "\n".join(lines) + f"\n-----END {label}-----\n"


def _dearmor(label: str, text: str) -> bytes:
    begin, end = f"-----BEGIN {label}-----", f"-----END {label}-----"
    text = text.strip()
    if not (text.startswith(begin) and text.endswith(end)):
        raise FormatError(f"Not a {label.lower()} file.")
    body = "".join(text[len(begin) : -len(end)].split())
    try:
        return base64.b64decode(body, validate=True)
    except ValueError:
        raise FormatError(f"Corrupt {label.lower()} file.") from None


def _write_new(path: Path, text: str, mode: int, force: bool) -> None:
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if force else os.O_EXCL)
    try:
        fd = os.open(path, flags, mode)
    except FileExistsError:
        raise UsageError(f"{path} already exists (use --force to overwrite).") from None
    with os.fdopen(fd, "w", encoding="ascii", newline="\n") as f:
        f.write(text)


# ------------------------------------------------------------------ public key
def save_public(path: str | Path, pub: PublicKey, force: bool = False) -> None:
    _write_new(Path(path), _armor(PUB_LABEL, _PUB_MAGIC + pub.x25519 + pub.mlkem), 0o644, force)


def load_public(path: str | Path) -> PublicKey:
    try:
        text = Path(path).read_text(encoding="ascii")
    except UnicodeDecodeError:
        raise FormatError("Not a public key file.") from None
    blob = _dearmor(PUB_LABEL, text)
    if len(blob) != len(_PUB_MAGIC) + X25519_LEN + MLKEM768_PUB_LEN or not blob.startswith(
        _PUB_MAGIC
    ):
        raise FormatError("Corrupt or unsupported public key file.")
    body = blob[len(_PUB_MAGIC) :]
    return PublicKey(body[:X25519_LEN], body[X25519_LEN:])


# ----------------------------------------------------------------- private key
def save_private(
    path: str | Path,
    priv: PrivateKey,
    passphrase: str,
    kdf: KdfParams | None = None,
    force: bool = False,
) -> None:
    if not passphrase:
        raise UsageError("A passphrase is required to protect the private key.")
    kdf = kdf or KdfParams()
    kdf.validate_for_encrypt()
    salt, nonce = os.urandom(SALT_LEN), os.urandom(_NONCE_LEN)
    head = _SEC_HEAD.pack(_SEC_MAGIC, kdf.iterations, kdf.lanes, kdf.memory_kib, salt)
    key = argon2_derive(password_bytes(passphrase), salt, kdf)
    ct = ChaCha20Poly1305(key).encrypt(nonce, priv.x25519 + priv.mlkem_seed, head)
    _write_new(Path(path), _armor(SEC_LABEL, head + nonce + ct), 0o600, force)


def load_private(path: str | Path, passphrase: str) -> PrivateKey:
    try:
        text = Path(path).read_text(encoding="ascii")
    except UnicodeDecodeError:
        raise FormatError("Not a private key file.") from None
    blob = _dearmor(SEC_LABEL, text)
    expected = _SEC_HEAD.size + _NONCE_LEN + X25519_LEN + MLKEM768_SEED_LEN + 16
    if len(blob) != expected:
        raise FormatError("Corrupt or unsupported private key file.")
    magic, iterations, lanes, memory_kib, salt = _SEC_HEAD.unpack(blob[: _SEC_HEAD.size])
    if magic != _SEC_MAGIC:
        raise FormatError("Corrupt or unsupported private key file.")
    kdf = KdfParams(iterations, lanes, memory_kib)
    kdf.validate_for_decrypt()
    nonce = blob[_SEC_HEAD.size : _SEC_HEAD.size + _NONCE_LEN]
    ct = blob[_SEC_HEAD.size + _NONCE_LEN :]
    key = argon2_derive(password_bytes(passphrase), salt, kdf)
    try:
        secret = ChaCha20Poly1305(key).decrypt(nonce, ct, blob[: _SEC_HEAD.size])
    except InvalidTag:
        raise AuthenticationError("Wrong passphrase, or the key file is damaged.") from None
    return PrivateKey(secret[:X25519_LEN], secret[X25519_LEN:])
