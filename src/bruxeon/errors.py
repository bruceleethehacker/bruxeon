"""Exceptions. Every message here is written to be shown directly to the user."""


class BruxeonError(Exception):
    """Base class for all expected, user-facing errors."""


class UsageError(BruxeonError):
    """The request itself is wrong (missing password, output exists, bad option...)."""


class FormatError(BruxeonError):
    """The input is not a bruxeon file, is truncated, or uses an unsupported version."""


class AuthenticationError(BruxeonError):
    """Wrong password/key, or the file was modified or corrupted."""


class Cancelled(BruxeonError):
    """The operation was cancelled by the user."""
