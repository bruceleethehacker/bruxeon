"""Public API of the vaultx engine (no printing, no prompts, no UI)."""

from ..errors import (
    AuthenticationError,
    Cancelled,
    FormatError,
    UsageError,
    VaultxError,
)
from .api import (
    EXTENSION,
    decrypt_path,
    encrypt_path,
    read_info,
    shred_path,
    verify_file,
)
from .format import CIPHER_IDS, KdfParams
from .keys import (
    PrivateKey,
    PublicKey,
    generate_keypair,
    load_private,
    load_public,
    save_private,
    save_public,
)

__all__ = [
    "CIPHER_IDS",
    "EXTENSION",
    "AuthenticationError",
    "Cancelled",
    "FormatError",
    "KdfParams",
    "PrivateKey",
    "PublicKey",
    "UsageError",
    "VaultxError",
    "decrypt_path",
    "encrypt_path",
    "generate_keypair",
    "load_private",
    "load_public",
    "read_info",
    "save_private",
    "save_public",
    "shred_path",
    "verify_file",
]
