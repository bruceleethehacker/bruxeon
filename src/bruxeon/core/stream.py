"""Chunked authenticated encryption (STREAM construction).

The plaintext is cut into fixed-size chunks. Each chunk is sealed with its own
AEAD nonce::

    nonce = nonce_prefix(7) || chunk_counter(u32, big-endian) || last_flag(1)

* the counter stops chunks being reordered, duplicated or dropped from the middle
* the last-flag stops truncation (a stream cut at a chunk boundary fails to verify)
* chunk 0 is a small encrypted metadata block (original file name, kind, size)

Memory use is one chunk, so multi-gigabyte videos are fine.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from typing import BinaryIO

from cryptography.exceptions import InvalidTag

from ..errors import AuthenticationError, BruxeonError, Cancelled, FormatError
from .crypto import AEAD
from .format import TAG_LEN, Header

MAX_META_CT = 64 * 1024
MAX_COUNTER = 2**32 - 2

ProgressFn = Callable[[int, int], None]


class OpContext:
    """Progress reporting plus cooperative cancellation for one operation."""

    def __init__(
        self,
        progress: ProgressFn | None = None,
        cancel: threading.Event | None = None,
        total: int = 0,
    ) -> None:
        self.progress = progress
        self.cancel = cancel
        self.total = total
        self.done = 0
        self._last_report = 0.0

    def check(self) -> None:
        if self.cancel is not None and self.cancel.is_set():
            raise Cancelled("Cancelled.")

    def advance(self, n: int) -> None:
        self.done += n
        self.check()
        if self.progress is None:
            return
        now = time.monotonic()
        if now - self._last_report >= 0.05:
            self._last_report = now
            self.progress(self._shown(), self.total)

    def finish(self) -> None:
        if self.progress is not None:
            self.progress(self.total, self.total)

    def _shown(self) -> int:
        return min(self.done, self.total) if self.total else self.done


def _nonce(prefix: bytes, counter: int, last: bool) -> bytes:
    return prefix + counter.to_bytes(4, "big") + (b"\x01" if last else b"\x00")


class EncryptWriter:
    """File-like object: write plaintext in, ciphertext chunks go to ``sink``."""

    def __init__(
        self,
        sink: BinaryIO,
        aead: AEAD,
        header: Header,
        metadata: dict,
        ctx: OpContext | None = None,
    ) -> None:
        self._sink = sink
        self._aead = aead
        self._prefix = header.nonce_prefix
        self._chunk = header.chunk_size
        self._ctx = ctx
        self._buf = bytearray()
        self._counter = 1
        self._closed = False

        sink.write(header.pack())
        meta = json.dumps(metadata, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ct = aead.encrypt(_nonce(self._prefix, 0, False), meta, None)
        sink.write(len(ct).to_bytes(4, "big") + ct)

    def writable(self) -> bool:
        return True

    def flush(self) -> None:  # chunks are only emitted when full or on close()
        pass

    def write(self, data: bytes | bytearray | memoryview) -> int:
        if self._closed:
            raise ValueError("write to closed EncryptWriter")
        n = len(data)
        self._buf += data
        # Emit only while MORE than one chunk is buffered, so the final chunk
        # (flagged "last") is always held back until close().
        while len(self._buf) > self._chunk:
            self._emit(bytes(self._buf[: self._chunk]), last=False)
            del self._buf[: self._chunk]
        if self._ctx is not None:
            self._ctx.advance(n)
        return n

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._emit(bytes(self._buf), last=True)
        self._buf.clear()

    def _emit(self, plaintext: bytes, last: bool) -> None:
        if self._counter > MAX_COUNTER:
            raise BruxeonError("Input is too large for this chunk size.")
        ct = self._aead.encrypt(_nonce(self._prefix, self._counter, last), plaintext, None)
        self._counter += 1
        self._sink.write(ct)


class DecryptReader:
    """File-like object: read verified plaintext out of a ciphertext source.

    Each chunk is authenticated before any of its bytes are returned. Plaintext
    of earlier chunks is released before the whole stream is verified, so callers
    must treat output as provisional until ``complete`` is True (the API layer
    writes to a temporary file and only renames it after that).
    """

    def __init__(
        self,
        source: BinaryIO,
        aead: AEAD,
        header: Header,
        ctx: OpContext | None = None,
    ) -> None:
        self._src = source
        self._aead = aead
        self._prefix = header.nonce_prefix
        self._ct_size = header.chunk_size + TAG_LEN
        self._ctx = ctx
        self._counter = 1
        self._carry = b""
        self._cur = b""
        self._pos = 0
        self._done = False

        raw_len = source.read(4)
        if len(raw_len) != 4:
            raise FormatError("File is truncated.")
        n = int.from_bytes(raw_len, "big")
        if not TAG_LEN <= n <= MAX_META_CT:
            raise FormatError("Corrupt file (bad metadata block).")
        ct = source.read(n)
        if len(ct) != n:
            raise FormatError("File is truncated.")
        try:
            meta = aead.decrypt(_nonce(self._prefix, 0, False), ct, None)
        except InvalidTag:
            raise AuthenticationError(
                "Wrong password/key, or the file has been modified or corrupted."
            ) from None
        try:
            self.metadata = json.loads(meta.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise FormatError("Corrupt file (unreadable metadata).") from None
        if not isinstance(self.metadata, dict):
            raise FormatError("Corrupt file (unreadable metadata).")
        if ctx is not None:
            ctx.advance(4 + n)

    @property
    def complete(self) -> bool:
        """True once the final chunk has been authenticated and fully consumed."""
        return self._done and self._pos >= len(self._cur)

    def readable(self) -> bool:
        return True

    def read(self, n: int | None = -1) -> bytes:
        want = float("inf") if n is None or n < 0 else n
        parts: list[bytes] = []
        while want > 0:
            if self._pos >= len(self._cur):
                if self._done:
                    break
                self._cur = self._next_chunk()
                self._pos = 0
                continue
            take = int(min(want, len(self._cur) - self._pos))
            parts.append(self._cur[self._pos : self._pos + take])
            self._pos += take
            want -= take
        return b"".join(parts)

    def _next_chunk(self) -> bytes:
        # Read one byte beyond a full chunk: if it exists, this chunk is not the last.
        need = self._ct_size + 1
        buf = self._carry
        while len(buf) < need:
            more = self._src.read(need - len(buf))
            if not more:
                break
            buf += more
        if len(buf) > self._ct_size:
            last = False
            ct, self._carry = buf[: self._ct_size], buf[self._ct_size :]
        else:
            last = True
            ct, self._carry = buf, b""
        if len(ct) < TAG_LEN:
            raise FormatError("File is truncated.")
        if self._counter > MAX_COUNTER:
            raise FormatError("Corrupt file (too many chunks).")
        try:
            pt = self._aead.decrypt(_nonce(self._prefix, self._counter, last), ct, None)
        except InvalidTag:
            raise AuthenticationError(
                "Authentication failed: the file has been modified, truncated or corrupted."
            ) from None
        self._counter += 1
        self._done = last
        if self._ctx is not None:
            self._ctx.advance(len(ct))
        return pt
