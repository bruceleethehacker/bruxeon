"""Exceptions. Every message here is written to be shown directly to the user."""


class VaultxError(Exception):
    """Base class for all expected, user-facing errors."""


class UsageError(VaultxError):
    """The request itself is wrong (missing password, output exists, bad option...)."""


class FormatError(VaultxError):
    """The input is not a vaultx file, is truncated, or uses an unsupported version."""


class AuthenticationError(VaultxError):
    """Wrong password/key, or the file was modified or corrupted."""


class Cancelled(VaultxError):
    """The operation was cancelled by the user."""
