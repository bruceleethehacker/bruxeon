"""On-disk file header.

Layout (all integers big-endian)::

    common   14 bytes   magic "BRX" | version | mode | cipher | chunk_log2 | nonce_prefix(7)
    mode 1   23 bytes   flags | argon2 iterations | lanes | memory KiB (u32) | salt(16)
    mode 2   1120 bytes ephemeral X25519 public key(32) | ML-KEM-768 ciphertext(1088)

The header is not secret, but it is cryptographically bound to the payload key
(see ``crypto.payload_key``), so any modification makes decryption fail.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import BinaryIO

from ..errors import FormatError, UsageError

MAGIC = b"BRX"
VERSION = 1

MODE_PASSWORD = 1
MODE_PUBKEY = 2

CIPHER_AES256GCM = 1
CIPHER_CHACHA20 = 2
CIPHER_IDS = {"aes-256-gcm": CIPHER_AES256GCM, "chacha20-poly1305": CIPHER_CHACHA20}
CIPHER_LABELS = {v: k for k, v in CIPHER_IDS.items()}

FLAG_PASSWORD = 1
FLAG_KEYFILE = 2

MIN_CHUNK_LOG2 = 12  # 4 KiB
MAX_CHUNK_LOG2 = 26  # 64 MiB
DEFAULT_CHUNK_LOG2 = 20  # 1 MiB

NONCE_PREFIX_LEN = 7
SALT_LEN = 16
X25519_LEN = 32
MLKEM768_CT_LEN = 1088
TAG_LEN = 16

MAX_KDF_MEMORY_KIB = 2 * 1024 * 1024  # 2 GiB cap so a hostile header cannot exhaust RAM
MAX_KDF_ITERATIONS = 20
MAX_KDF_LANES = 16

_COMMON = struct.Struct(">3sBBBB7s")
_PASSWORD = struct.Struct(">BBBI16s")


@dataclass(frozen=True)
class KdfParams:
    """Argon2id cost parameters (stored in the header so they can be raised later)."""

    iterations: int = 3
    lanes: int = 4
    memory_kib: int = 256 * 1024

    def problem(self) -> str | None:
        if not 1 <= self.iterations <= MAX_KDF_ITERATIONS:
            return f"Argon2 iterations must be 1..{MAX_KDF_ITERATIONS}"
        if not 1 <= self.lanes <= MAX_KDF_LANES:
            return f"Argon2 lanes must be 1..{MAX_KDF_LANES}"
        if not 8 * self.lanes <= self.memory_kib <= MAX_KDF_MEMORY_KIB:
            return f"Argon2 memory must be {8 * self.lanes}..{MAX_KDF_MEMORY_KIB} KiB"
        return None

    def validate_for_encrypt(self) -> None:
        msg = self.problem()
        if msg:
            raise UsageError(msg)

    def validate_for_decrypt(self) -> None:
        msg = self.problem()
        if msg:
            raise FormatError(f"Refusing unsafe key-derivation settings in file: {msg}")


@dataclass(frozen=True)
class Header:
    mode: int
    cipher: int
    chunk_log2: int
    nonce_prefix: bytes
    # password mode
    flags: int = 0
    kdf: KdfParams | None = None
    salt: bytes = b""
    # public-key mode
    eph_pub: bytes = b""
    kem_ct: bytes = b""

    @property
    def chunk_size(self) -> int:
        return 1 << self.chunk_log2

    def pack(self) -> bytes:
        out = _COMMON.pack(
            MAGIC, VERSION, self.mode, self.cipher, self.chunk_log2, self.nonce_prefix
        )
        if self.mode == MODE_PASSWORD:
            if self.kdf is None:
                raise ValueError("password-mode header needs KDF settings")
            out += _PASSWORD.pack(
                self.flags,
                self.kdf.iterations,
                self.kdf.lanes,
                self.kdf.memory_kib,
                self.salt,
            )
        else:
            out += self.eph_pub + self.kem_ct
        return out

    @classmethod
    def read(cls, fp: BinaryIO) -> Header:
        """Parse and validate a header; leaves ``fp`` positioned just after it."""
        raw = _read_exact(fp, _COMMON.size)
        magic, version, mode, cipher, chunk_log2, prefix = _COMMON.unpack(raw)
        if magic != MAGIC:
            raise FormatError("Not a bruxeon file (bad magic bytes).")
        if version != VERSION:
            raise FormatError(
                f"Unsupported bruxeon format version {version}; please upgrade bruxeon."
            )
        if cipher not in CIPHER_LABELS:
            raise FormatError(f"Unknown cipher id {cipher}.")
        if not MIN_CHUNK_LOG2 <= chunk_log2 <= MAX_CHUNK_LOG2:
            raise FormatError("Corrupt header (bad chunk size).")
        if mode == MODE_PASSWORD:
            flags, iterations, lanes, memory_kib, salt = _PASSWORD.unpack(
                _read_exact(fp, _PASSWORD.size)
            )
            if not flags & (FLAG_PASSWORD | FLAG_KEYFILE) or flags & ~(
                FLAG_PASSWORD | FLAG_KEYFILE
            ):
                raise FormatError("Corrupt header (bad credential flags).")
            kdf = KdfParams(iterations, lanes, memory_kib)
            kdf.validate_for_decrypt()
            return cls(mode, cipher, chunk_log2, prefix, flags=flags, kdf=kdf, salt=salt)
        if mode == MODE_PUBKEY:
            eph_pub = _read_exact(fp, X25519_LEN)
            kem_ct = _read_exact(fp, MLKEM768_CT_LEN)
            return cls(mode, cipher, chunk_log2, prefix, eph_pub=eph_pub, kem_ct=kem_ct)
        raise FormatError(f"Unknown encryption mode {mode}.")


def _read_exact(fp: BinaryIO, n: int) -> bytes:
    data = fp.read(n)
    if len(data) != n:
        raise FormatError("File is truncated or is not a bruxeon file.")
    return data
