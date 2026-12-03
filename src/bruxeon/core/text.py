"""Text and quote encryption.

A message is encrypted with the same engine as files (same header, KDF, AEAD and
chunking), then wrapped in an ASCII armor block so it can be pasted into chat,
email, a note or a README::

    -----BEGIN BRUXEON MESSAGE-----
    <base64, 64 characters per line>
    -----END BRUXEON MESSAGE-----

The armor is tolerant: surrounding text, quote markers ("> ") and line breaks are
ignored when decrypting, so a message copied out of a chat still works.
"""

from __future__ import annotations

import base64
import binascii
import io
import re

from ..errors import FormatError, UsageError
from .api import _derive_key, _new_header_and_key
from .crypto import make_aead
from .format import CIPHER_IDS, Header, KdfParams
from .stream import DecryptReader, EncryptWriter

BEGIN = "-----BEGIN BRUXEON MESSAGE-----"
END = "-----END BRUXEON MESSAGE-----"
MAX_TEXT_BYTES = 16 * 1024 * 1024  # messages are meant to be small; files use `encrypt`
_CHUNK_LOG2 = 16  # 64 KiB chunks
_BLOCK = re.compile(re.escape(BEGIN) + r"(.*?)" + re.escape(END), re.DOTALL)
_QUOTE_PREFIX = re.compile(r"^[ \t]*>+[ \t]?", re.MULTILINE)


def encrypt_text(
    text: str,
    *,
    password: str | None = None,
    keyfile: str | None = None,
    recipient=None,
    cipher: str = "aes-256-gcm",
    kdf: KdfParams | None = None,
) -> str:
    """Encrypt a string and return a pasteable BRUXEON message block."""
    if not isinstance(text, str):
        raise UsageError("Text must be a string.")
    data = text.encode("utf-8")
    if len(data) > MAX_TEXT_BYTES:
        raise UsageError("Text is too large for a message; encrypt it as a file instead.")
    if recipient is not None and (password or keyfile):
        raise UsageError("Choose either a recipient public key or a password/keyfile, not both.")
    if recipient is None and not password and not keyfile:
        raise UsageError("Provide a password, a keyfile, or a recipient public key.")
    if cipher not in CIPHER_IDS:
        raise UsageError(f"Unknown cipher '{cipher}'.")

    header, key = _new_header_and_key(
        cipher_id=CIPHER_IDS[cipher],
        chunk_log2=_CHUNK_LOG2,
        password=password,
        keyfile=keyfile,
        recipient=recipient,
        kdf=kdf,
    )
    buf = io.BytesIO()
    writer = EncryptWriter(
        buf, make_aead(header.cipher, key), header, {"v": 1, "kind": "text", "size": len(data)}
    )
    writer.write(data)
    writer.close()
    return _armor(buf.getvalue())


def decrypt_text(
    armored: str,
    *,
    password: str | None = None,
    keyfile: str | None = None,
    identity=None,
) -> str:
    """Decrypt a BRUXEON message block and return the original text."""
    blob = _dearmor(armored)
    src = io.BytesIO(blob)
    header = Header.read(src)
    key = _derive_key(header, password, keyfile, identity)
    reader = DecryptReader(src, make_aead(header.cipher, key), header)
    if reader.metadata.get("kind") != "text":
        raise FormatError("This is an encrypted file, not a message. Use `bruxeon decrypt`.")
    data = reader.read()
    if not reader.complete:
        raise FormatError("Message is truncated.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise FormatError("Corrupt message (invalid text encoding).") from None


def is_message(text: str) -> bool:
    return BEGIN in text and END in text


def _armor(blob: bytes) -> str:
    body = base64.b64encode(blob).decode("ascii")
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    return BEGIN + "\n" + "\n".join(lines) + "\n" + END + "\n"


def _dearmor(armored: str) -> bytes:
    if not isinstance(armored, str):
        raise FormatError("Not a BRUXEON message.")
    match = _BLOCK.search(armored)
    if match is None:
        raise FormatError("Not a BRUXEON message (BEGIN/END lines not found).")
    # ignore quote markers that chat apps add ("> ") and any whitespace inside the block
    body = "".join(_QUOTE_PREFIX.sub("", match.group(1)).split())
    try:
        return base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        raise FormatError("Corrupt message (damaged base64).") from None
