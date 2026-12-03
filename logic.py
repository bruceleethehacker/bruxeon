"""Glue between the Android screens and the BRUXEON engine.

This module has no Kivy imports, so it can be tested on a desktop Python.
"""

from bruxeon.core.api import decrypt_path, encrypt_path
from bruxeon.core.text import decrypt_text, encrypt_text
from bruxeon.errors import BruxeonError


def encrypt_file(src: str, password: str) -> str:
    """Encrypt src next to itself as <name>.bxn and return the new path."""
    return str(encrypt_path(src, password=password))


def decrypt_file(src: str, password: str) -> str:
    """Decrypt a .bxn file next to itself and return the restored path."""
    return str(decrypt_path(src, password=password))


def encrypt_message(text: str, password: str) -> str:
    return encrypt_text(text, password=password)


def decrypt_message(armored: str, password: str) -> str:
    return decrypt_text(armored, password=password)


def friendly_error(exc: BaseException) -> str:
    if isinstance(exc, BruxeonError):
        return str(exc)
    return f"Something went wrong: {exc}"
