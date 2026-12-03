"""High-level operations used by both the CLI and the GUI."""

from __future__ import annotations

import contextlib
import os
import shutil
import tarfile
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.mlkem import (
    MLKEM768PrivateKey,
    MLKEM768PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)

from ..errors import BruxeonError, FormatError, UsageError
from .crypto import (
    argon2_derive,
    build_secret,
    hybrid_master,
    keyfile_digest,
    make_aead,
    payload_key,
)
from .format import (
    CIPHER_IDS,
    CIPHER_LABELS,
    DEFAULT_CHUNK_LOG2,
    FLAG_KEYFILE,
    FLAG_PASSWORD,
    MAX_CHUNK_LOG2,
    MIN_CHUNK_LOG2,
    MODE_PASSWORD,
    MODE_PUBKEY,
    NONCE_PREFIX_LEN,
    SALT_LEN,
    Header,
    KdfParams,
)
from .keys import PrivateKey, PublicKey
from .stream import DecryptReader, EncryptWriter, OpContext, ProgressFn

EXTENSION = ".bxn"
_IO_BLOCK = 1 << 20


# ------------------------------------------------------------------- encryption
def encrypt_path(
    src: str | Path,
    dst: str | Path | None = None,
    *,
    password: str | None = None,
    keyfile: str | Path | None = None,
    recipient: PublicKey | None = None,
    cipher: str = "aes-256-gcm",
    kdf: KdfParams | None = None,
    chunk_log2: int = DEFAULT_CHUNK_LOG2,
    force: bool = False,
    verify: bool = False,
    progress: ProgressFn | None = None,
    cancel: threading.Event | None = None,
) -> Path:
    """Encrypt a file or folder. Returns the path of the encrypted file.

    Use either ``recipient`` (public-key mode) or ``password`` and/or ``keyfile``.
    With ``verify=True`` the finished file is re-read and authenticated before it is
    moved into place.
    """
    src = Path(src).absolute()
    if not src.exists():
        raise UsageError(f"Not found: {src}")
    if src.is_dir():
        kind = "dir"
    elif src.is_file():
        kind = "file"
    else:
        raise UsageError(f"Not a regular file or folder: {src}")

    if recipient is not None and (password or keyfile):
        raise UsageError("Choose either a recipient public key or a password/keyfile, not both.")
    if recipient is None and not password and not keyfile:
        raise UsageError("Provide a password, a keyfile, or a recipient public key.")
    if cipher not in CIPHER_IDS:
        raise UsageError(f"Unknown cipher '{cipher}'. Choose: {', '.join(CIPHER_IDS)}.")
    if not MIN_CHUNK_LOG2 <= chunk_log2 <= MAX_CHUNK_LOG2:
        raise UsageError(f"chunk_log2 must be {MIN_CHUNK_LOG2}..{MAX_CHUNK_LOG2}.")

    dst = Path(dst).absolute() if dst else src.with_name(src.name + EXTENSION)
    _check_output(src, dst, kind, force)

    header, key = _new_header_and_key(
        cipher_id=CIPHER_IDS[cipher],
        chunk_log2=chunk_log2,
        password=password,
        keyfile=keyfile,
        recipient=recipient,
        kdf=kdf,
    )
    aead = make_aead(header.cipher, key)

    total = _tree_size(src) if kind == "dir" else src.stat().st_size
    ctx = OpContext(progress, cancel, total=total)
    metadata = {"v": 1, "name": src.name, "kind": kind, "size": total}

    with _atomic_file(dst, force) as (sink, tmp_path):
        writer = EncryptWriter(sink, aead, header, metadata, ctx)
        if kind == "file":
            with open(src, "rb") as f:
                while block := f.read(_IO_BLOCK):
                    writer.write(block)
        else:
            _write_tar(src, writer)
        writer.close()
        sink.flush()
        if verify:
            _verify_with_key(tmp_path, key)
    ctx.finish()
    return dst


def _new_header_and_key(
    *,
    cipher_id: int,
    chunk_log2: int,
    password: str | None,
    keyfile: str | Path | None,
    recipient: PublicKey | None,
    kdf: KdfParams | None,
) -> tuple[Header, bytes]:
    prefix = os.urandom(NONCE_PREFIX_LEN)
    if recipient is None:
        kdf = kdf or KdfParams()
        kdf.validate_for_encrypt()
        salt = os.urandom(SALT_LEN)
        flags = (FLAG_PASSWORD if password else 0) | (FLAG_KEYFILE if keyfile else 0)
        kf = keyfile_digest(keyfile) if keyfile else None
        master = argon2_derive(build_secret(password or None, kf), salt, kdf)
        header = Header(
            MODE_PASSWORD, cipher_id, chunk_log2, prefix, flags=flags, kdf=kdf, salt=salt
        )
    else:
        try:
            eph = X25519PrivateKey.generate()
            eph_pub = eph.public_key().public_bytes_raw()
            ss_x = eph.exchange(X25519PublicKey.from_public_bytes(recipient.x25519))
            ss_k, kem_ct = MLKEM768PublicKey.from_public_bytes(recipient.mlkem).encapsulate()
        except ValueError:
            raise FormatError("The recipient public key is invalid.") from None
        master = hybrid_master(ss_x, ss_k, eph_pub, kem_ct, recipient.x25519, recipient.mlkem)
        header = Header(MODE_PUBKEY, cipher_id, chunk_log2, prefix, eph_pub=eph_pub, kem_ct=kem_ct)
    return header, payload_key(master, header.pack())


# ------------------------------------------------------------------- decryption
def decrypt_path(
    src: str | Path,
    dst: str | Path | None = None,
    *,
    password: str | None = None,
    keyfile: str | Path | None = None,
    identity: PrivateKey | None = None,
    force: bool = False,
    progress: ProgressFn | None = None,
    cancel: threading.Event | None = None,
) -> Path:
    """Decrypt a bruxeon file. Returns the path of the restored file or folder.

    Output is written to a temporary location and only moved into place after the
    whole file has been authenticated, so a failed or tampered decrypt leaves nothing.
    """
    src = Path(src).absolute()
    if not src.is_file():
        raise UsageError(f"Not found: {src}")
    ctx = OpContext(progress, cancel, total=src.stat().st_size)

    with open(src, "rb") as f:
        header = Header.read(f)
        ctx.advance(len(header.pack()))
        key = _derive_key(header, password, keyfile, identity)
        reader = DecryptReader(f, make_aead(header.cipher, key), header, ctx)

        kind = reader.metadata.get("kind")
        if kind not in ("file", "dir"):
            raise FormatError("Corrupt file (unknown content type).")
        fallback = (
            src.name[: -len(EXTENSION)] if src.name.endswith(EXTENSION) else src.name + ".out"
        )
        name = _safe_name(reader.metadata.get("name"), fallback or "decrypted_output")
        out = _resolve_output(src, dst, name, kind, force)

        if kind == "file":
            with _atomic_file(out, force) as (sink, _tmp):
                while block := reader.read(_IO_BLOCK):
                    sink.write(block)
        else:
            _extract_dir(reader, out)
    ctx.finish()
    return out


def _derive_key(
    header: Header, password: str | None, keyfile: str | Path | None, identity: PrivateKey | None
) -> bytes:
    if header.mode == MODE_PASSWORD:
        if header.kdf is None:
            raise FormatError("Corrupt header (missing key-derivation settings).")
        need_pw = bool(header.flags & FLAG_PASSWORD)
        need_kf = bool(header.flags & FLAG_KEYFILE)
        if need_pw and not password:
            raise UsageError("This file is protected by a password.")
        if need_kf and not keyfile:
            raise UsageError("This file also needs the keyfile it was encrypted with.")
        kf = keyfile_digest(keyfile) if need_kf and keyfile else None
        secret = build_secret(password if need_pw else None, kf)
        master = argon2_derive(secret, header.salt, header.kdf)
    else:
        if identity is None:
            raise UsageError(
                "This file is encrypted to a public key; provide your private key file."
            )
        try:
            ss_x = X25519PrivateKey.from_private_bytes(identity.x25519).exchange(
                X25519PublicKey.from_public_bytes(header.eph_pub)
            )
            ss_k = MLKEM768PrivateKey.from_seed_bytes(identity.mlkem_seed).decapsulate(
                header.kem_ct
            )
        except ValueError:
            raise FormatError("Corrupt file (invalid key exchange data).") from None
        pub = identity.public()
        master = hybrid_master(ss_x, ss_k, header.eph_pub, header.kem_ct, pub.x25519, pub.mlkem)
    return payload_key(master, header.pack())


def _extract_dir(reader: DecryptReader, out: Path) -> None:
    if not hasattr(tarfile, "data_filter"):
        raise BruxeonError("This Python lacks safe tar extraction; upgrade to 3.11.4 or newer.")
    tmp = Path(tempfile.mkdtemp(dir=out.parent, prefix=".bruxeon-", suffix=".part"))
    try:
        try:
            with tarfile.open(fileobj=reader, mode="r|") as tar:
                tar.extractall(tmp, filter="data")
        except tarfile.FilterError as e:
            raise FormatError(f"Refusing to extract unsafe archive entry: {e}") from None
        except tarfile.TarError:
            raise FormatError("Corrupt archive inside the encrypted file.") from None
        # tar may stop before the end of the stream; drain it so the final chunk is verified.
        while reader.read(_IO_BLOCK):
            pass
        if not reader.complete:  # pragma: no cover - defensive
            raise FormatError("File is truncated.")
        os.rename(tmp, out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


# -------------------------------------------------------------------- utilities
def read_info(path: str | Path) -> dict:
    """Describe an encrypted file without decrypting it (header is public)."""
    p = Path(path)
    if not p.is_file():
        raise UsageError(f"Not found: {p}")
    with open(p, "rb") as f:
        h = Header.read(f)
    info: dict = {
        "path": str(p),
        "size": p.stat().st_size,
        "format_version": 1,
        "cipher": CIPHER_LABELS[h.cipher],
        "chunk_size": h.chunk_size,
    }
    if h.mode == MODE_PASSWORD:
        if h.kdf is None:
            raise FormatError("Corrupt header (missing key-derivation settings).")
        info.update(
            mode="password",
            needs_password=bool(h.flags & FLAG_PASSWORD),
            needs_keyfile=bool(h.flags & FLAG_KEYFILE),
            kdf=f"Argon2id (t={h.kdf.iterations}, m={h.kdf.memory_kib // 1024} MiB, p={h.kdf.lanes})",
        )
    else:
        info.update(mode="public-key", needs_private_key=True, kex="X25519 + ML-KEM-768 (hybrid)")
    return info


def shred_path(path: str | Path, passes: int = 1) -> None:
    """Overwrite a file (or every file in a folder) with random bytes, then delete it.

    Best-effort only: it cannot reach SSD wear-leveling spares, filesystem journals,
    snapshots, backups or cloud-sync copies. Full-disk encryption is the real answer.
    """
    p = Path(path)
    if p.is_dir() and not p.is_symlink():
        for root, dirs, files in os.walk(p, topdown=False, followlinks=False):
            for name in files:
                _shred_file(Path(root) / name, passes)
            for name in dirs:
                d = Path(root) / name
                if d.is_symlink():
                    d.unlink()
                else:
                    d.rmdir()
        p.rmdir()
    else:
        _shred_file(p, passes)


def _shred_file(p: Path, passes: int) -> None:
    if p.is_symlink() or not p.is_file():
        p.unlink(missing_ok=True)
        return
    size = p.stat().st_size
    with open(p, "r+b") as f:
        for _ in range(max(1, passes)):
            f.seek(0)
            remaining = size
            while remaining:
                n = min(_IO_BLOCK, remaining)
                f.write(os.urandom(n))
                remaining -= n
            f.flush()
            os.fsync(f.fileno())
    p.unlink()


def _check_output(src: Path, dst: Path, kind: str, force: bool) -> None:
    if dst == src or dst.resolve() == src.resolve():
        raise UsageError("Output path must differ from the input.")
    if kind == "dir" and dst.resolve().is_relative_to(src.resolve()):
        raise UsageError("Output file cannot be inside the folder being encrypted.")
    if dst.is_dir():
        raise UsageError(f"{dst} is a folder; give a file name for the output.")
    if dst.exists() and not force:
        raise UsageError(f"{dst} already exists (use --force to overwrite).")
    if not dst.parent.is_dir():
        raise UsageError(f"Output folder does not exist: {dst.parent}")


def _resolve_output(src: Path, dst: str | Path | None, name: str, kind: str, force: bool) -> Path:
    if dst is None:
        out = src.parent / name
    else:
        out = Path(dst).absolute()
        if out.is_dir():
            out = out / name
    if out == src:
        raise UsageError("Output path must differ from the encrypted input.")
    if not out.parent.is_dir():
        raise UsageError(f"Output folder does not exist: {out.parent}")
    if out.exists() or out.is_symlink():
        if kind == "dir":
            raise UsageError(f"{out} already exists; remove it or choose another output.")
        if not force:
            raise UsageError(f"{out} already exists (use --force to overwrite).")
        if out.is_dir():
            raise UsageError(f"{out} is a folder; cannot overwrite it with a file.")
    return out


_BAD_NAME_CHARS = set('<>:"|?*')


def _safe_name(name: object, fallback: str) -> str:
    """Make the stored name safe to use as a single path component."""
    if not isinstance(name, str):
        return fallback
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join("_" if (c in _BAD_NAME_CHARS or not c.isprintable()) else c for c in name)
    name = name.strip(" .")[:200]
    return name if name else fallback


def _tree_size(root: Path) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(root, followlinks=False):
        for name in files:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(dirpath, name)).st_size + 1024  # + tar overhead
    return total


def _write_tar(src: Path, writer: EncryptWriter) -> None:
    def vet(member: tarfile.TarInfo) -> tarfile.TarInfo:
        if member.issym() or member.islnk():
            target = member.linkname
            joined = os.path.normpath(os.path.join(os.path.dirname(member.name), target))
            if os.path.isabs(target) or joined.startswith(".."):
                raise UsageError(
                    f"'{member.name}' is a link pointing outside the folder; remove it first."
                )
        elif not (member.isfile() or member.isdir()):
            raise UsageError(f"'{member.name}' is a special file and cannot be encrypted.")
        member.uid = member.gid = 0
        member.uname = member.gname = ""
        return member

    with tarfile.open(fileobj=writer, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        tar.add(src, arcname=".", filter=vet)


@contextlib.contextmanager
def _atomic_file(dst: Path, force: bool) -> Iterator[tuple]:
    """Write to a private temp file beside ``dst``; rename into place only on success."""
    fd, tmp_name = tempfile.mkstemp(dir=dst.parent, prefix=".bruxeon-", suffix=".part")
    f = os.fdopen(fd, "wb")
    try:
        yield f, Path(tmp_name)
        f.flush()
        os.fsync(f.fileno())
        f.close()
        if dst.exists() and not force:
            raise UsageError(f"{dst} already exists (use --force to overwrite).")
        os.replace(tmp_name, dst)
    except BaseException:
        with contextlib.suppress(Exception):
            f.close()
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def _verify_with_key(path: Path, key: bytes) -> None:
    """Re-read a freshly written file and authenticate every chunk."""
    with open(path, "rb") as f:
        header = Header.read(f)
        reader = DecryptReader(f, make_aead(header.cipher, key), header)
        while reader.read(_IO_BLOCK):
            pass
        if not reader.complete:  # pragma: no cover - defensive
            raise BruxeonError("Verification failed: output file is incomplete.")


def verify_file(src: str | Path, **credentials) -> None:
    """Authenticate an entire encrypted file without writing any output."""
    src = Path(src)
    with open(src, "rb") as f:
        header = Header.read(f)
        key = _derive_key(
            header,
            credentials.get("password"),
            credentials.get("keyfile"),
            credentials.get("identity"),
        )
        reader = DecryptReader(f, make_aead(header.cipher, key), header)
        while reader.read(_IO_BLOCK):
            pass
