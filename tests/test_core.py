import hashlib
import io
import os
import struct
import sys
import tarfile
import threading
import wave
import zlib
from pathlib import Path

import pytest

from bruxeon.core import (
    AuthenticationError,
    Cancelled,
    FormatError,
    KdfParams,
    UsageError,
    decrypt_path,
    encrypt_path,
    generate_keypair,
    load_private,
    load_public,
    read_info,
    save_private,
    save_public,
    shred_path,
    verify_file,
)
from bruxeon.core.api import _new_header_and_key, _safe_name
from bruxeon.core.crypto import make_aead
from bruxeon.core.stream import EncryptWriter

CHUNK_LOG2 = 12  # 4 KiB chunks so small files exercise multi-chunk logic
CHUNK = 1 << CHUNK_LOG2
PW = "correct horse battery staple"


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def enc(src, fast_kdf, **kw):
    kw.setdefault("password", PW)
    return encrypt_path(src, kdf=fast_kdf, chunk_log2=CHUNK_LOG2, **kw)


def roundtrip(tmp_path, data: bytes, fast_kdf, name="f.bin", **kw):
    src = tmp_path / name
    src.write_bytes(data)
    want = sha(src)
    out = enc(src, fast_kdf, **kw)
    src.unlink()
    res = decrypt_path(out, password=kw.get("password", PW), keyfile=kw.get("keyfile"))
    assert res == src
    assert sha(res) == want
    return out


# ------------------------------------------------------------------ round trips
@pytest.mark.parametrize(
    "size", [0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 2 * CHUNK, 3 * CHUNK + 17, 200_000]
)
@pytest.mark.parametrize("cipher", ["aes-256-gcm", "chacha20-poly1305"])
def test_roundtrip_sizes_and_ciphers(tmp_path, fast_kdf, size, cipher):
    roundtrip(tmp_path, os.urandom(size), fast_kdf, cipher=cipher)


def _png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + bytes([x % 256, 0, 255]) * 8 for x in range(8))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _wav(path: Path) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(os.urandom(16000))


@pytest.mark.parametrize("kind", ["png", "pdf", "wav", "mp4", "zip", "noext"])
def test_any_file_format(tmp_path, fast_kdf, kind):
    """Format is irrelevant: everything is just bytes."""
    if kind == "wav":
        p = tmp_path / "clip.wav"
        _wav(p)
        data = p.read_bytes()
        p.unlink()
    else:
        data = {
            "png": _png(),
            "pdf": b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + os.urandom(9000),
            "mp4": b"\x00\x00\x00\x18ftypmp42" + os.urandom(150_000),
            "zip": b"PK\x03\x04" + os.urandom(20_000),
            "noext": os.urandom(5000),
        }[kind]
    name = {"noext": "README"}.get(kind, f"file.{kind}")
    roundtrip(tmp_path, data, fast_kdf, name=name)


def test_unicode_and_spaces_in_name(tmp_path, fast_kdf):
    roundtrip(tmp_path, b"hello", fast_kdf, name="résumé – 日本語 final (1).txt")


def test_keyfile_with_password_and_keyfile_only(tmp_path, fast_kdf):
    kf = tmp_path / "my.key"
    kf.write_bytes(os.urandom(5000))
    roundtrip(tmp_path, b"both" * 3000, fast_kdf, keyfile=kf)
    roundtrip(tmp_path, b"only keyfile", fast_kdf, name="g.bin", keyfile=kf, password=None)


def test_keyfile_required_and_must_match(tmp_path, fast_kdf):
    kf, other = tmp_path / "a.key", tmp_path / "b.key"
    kf.write_bytes(b"A" * 100)
    other.write_bytes(b"B" * 100)
    src = tmp_path / "s.txt"
    src.write_text("secret")
    out = enc(src, fast_kdf, keyfile=kf)
    src.unlink()
    with pytest.raises(UsageError):
        decrypt_path(out, password=PW)
    with pytest.raises(AuthenticationError):
        decrypt_path(out, password=PW, keyfile=other)
    with pytest.raises(AuthenticationError):
        decrypt_path(out, password="nope", keyfile=kf)
    assert decrypt_path(out, password=PW, keyfile=kf).read_text() == "secret"


# -------------------------------------------------------------------- folders
def test_directory_roundtrip(tmp_path, fast_kdf):
    root = tmp_path / "project"
    (root / "sub" / "deep").mkdir(parents=True)
    (root / "empty").mkdir()
    (root / "a.txt").write_text("alpha")
    (root / "sub" / "b.bin").write_bytes(os.urandom(50_000))
    (root / "sub" / "deep" / "ñ.txt").write_text("deep")
    want = {p.relative_to(root).as_posix(): sha(p) for p in root.rglob("*") if p.is_file()}
    out = enc(root, fast_kdf)
    import shutil

    shutil.rmtree(root)
    res = decrypt_path(out, password=PW)
    assert res == root
    got = {p.relative_to(root).as_posix(): sha(p) for p in root.rglob("*") if p.is_file()}
    assert got == want
    assert (root / "empty").is_dir()


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_directory_symlinks(tmp_path, fast_kdf):
    root = tmp_path / "d"
    root.mkdir()
    (root / "real.txt").write_text("x")
    (root / "inside").symlink_to("real.txt")
    out = enc(root, fast_kdf)
    import shutil

    shutil.rmtree(root)
    assert (decrypt_path(out, password=PW) / "inside").is_symlink()

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "escape").symlink_to("/etc/passwd")
    with pytest.raises(UsageError, match="outside the folder"):
        enc(bad, fast_kdf)


def _craft_dir_file(tmp_path: Path, members: list[tuple[str, bytes]], fast_kdf) -> Path:
    """Build an *authentic* encrypted folder whose tar contains hostile entries."""
    header, key = _new_header_and_key(
        cipher_id=1, chunk_log2=CHUNK_LOG2, password=PW, keyfile=None, recipient=None, kdf=fast_kdf
    )
    out = tmp_path / "evil.bxn"
    with open(out, "wb") as f:
        w = EncryptWriter(f, make_aead(1, key), header, {"v": 1, "name": "evil", "kind": "dir"})
        with tarfile.open(fileobj=w, mode="w|") as tar:
            for name, data in members:
                ti = tarfile.TarInfo(name)
                ti.size = len(data)
                tar.addfile(ti, io.BytesIO(data))
        w.close()
    return out


def test_malicious_tar_path_traversal_is_blocked(tmp_path, fast_kdf):
    work = tmp_path / "work"
    work.mkdir()
    out = _craft_dir_file(work, [("../escaped.txt", b"pwned")], fast_kdf)
    with pytest.raises(FormatError):
        decrypt_path(out, password=PW)
    assert not (tmp_path / "escaped.txt").exists()
    assert not (work / "evil").exists()
    assert [p.name for p in work.iterdir()] == ["evil.bxn"]  # no temp leftovers


def test_malicious_tar_absolute_path_stays_inside(tmp_path, fast_kdf):
    work = tmp_path / "work"
    work.mkdir()
    target = tmp_path / "abs_target.txt"
    out = _craft_dir_file(work, [(str(target), b"pwned")], fast_kdf)
    try:
        decrypt_path(out, password=PW)
    except FormatError:
        pass
    assert not target.exists()


# ------------------------------------------------------------------ wrong creds
def test_wrong_password_leaves_nothing_behind(tmp_path, fast_kdf):
    src = tmp_path / "s.txt"
    src.write_text("data")
    out = enc(src, fast_kdf)
    src.unlink()
    with pytest.raises(AuthenticationError):
        decrypt_path(out, password="wrong")
    assert [p.name for p in tmp_path.iterdir()] == ["s.txt.bxn"]


# --------------------------------------------------------------- tamper checks
def _layout(path: Path):
    raw = path.read_bytes()
    hdr_len = 14 + 23  # password-mode header
    meta_len = int.from_bytes(raw[hdr_len : hdr_len + 4], "big")
    first_chunk = hdr_len + 4 + meta_len
    return raw, hdr_len, first_chunk


@pytest.fixture
def encrypted(tmp_path, fast_kdf):
    src = tmp_path / "doc.bin"
    src.write_bytes(os.urandom(CHUNK * 3 + 100))  # 4 data chunks (3 full + 1 short)
    out = enc(src, fast_kdf)
    src.unlink()
    return out


def _expect_rejected(path: Path, tmp_path: Path):
    with pytest.raises((AuthenticationError, FormatError)):
        decrypt_path(path, password=PW)
    leftovers = [p.name for p in tmp_path.iterdir() if p.name != path.name]
    assert leftovers == [], leftovers


@pytest.mark.parametrize(
    "region", ["header-salt", "header-prefix", "meta", "chunk0", "last-chunk", "tag"]
)
def test_bit_flip_anywhere_is_detected(encrypted, tmp_path, region):
    raw, hdr_len, first = _layout(encrypted)
    pos = {
        "header-salt": hdr_len - 5,
        "header-prefix": 10,
        "meta": hdr_len + 10,
        "chunk0": first + 5,
        "last-chunk": len(raw) - 20,
        "tag": len(raw) - 1,
    }[region]
    bad = bytearray(raw)
    bad[pos] ^= 0x01
    encrypted.write_bytes(bytes(bad))
    _expect_rejected(encrypted, tmp_path)


def test_truncation_at_chunk_boundary_is_detected(encrypted, tmp_path):
    raw, _hdr, first = _layout(encrypted)
    encrypted.write_bytes(raw[: first + 2 * (CHUNK + 16)])  # whole chunks only, last one dropped
    _expect_rejected(encrypted, tmp_path)


def test_truncation_mid_chunk_and_empty_tail(encrypted, tmp_path):
    raw, *_ = _layout(encrypted)
    encrypted.write_bytes(raw[:-7])
    _expect_rejected(encrypted, tmp_path)
    encrypted.write_bytes(raw[:20])
    _expect_rejected(encrypted, tmp_path)


def test_appended_data_is_detected(encrypted, tmp_path):
    encrypted.write_bytes(encrypted.read_bytes() + b"extra bytes")
    _expect_rejected(encrypted, tmp_path)


def test_chunk_reordering_is_detected(encrypted, tmp_path):
    raw, _hdr, first = _layout(encrypted)
    size = CHUNK + 16
    c0, c1 = raw[first : first + size], raw[first + size : first + 2 * size]
    swapped = raw[:first] + c1 + c0 + raw[first + 2 * size :]
    encrypted.write_bytes(swapped)
    _expect_rejected(encrypted, tmp_path)


def test_not_a_bruxeon_file(tmp_path):
    p = tmp_path / "plain.txt"
    p.write_text("hello world, this is not encrypted at all" * 3)
    with pytest.raises(FormatError):
        decrypt_path(p, password=PW)
    with pytest.raises(FormatError):
        read_info(p)


def test_hostile_kdf_memory_in_header_is_refused(encrypted, tmp_path):
    raw = bytearray(encrypted.read_bytes())
    raw[14 + 3 : 14 + 7] = (0xFFFFFFFF).to_bytes(4, "big")  # memory KiB field
    encrypted.write_bytes(bytes(raw))
    with pytest.raises(FormatError, match="unsafe key-derivation"):
        decrypt_path(encrypted, password=PW)


def test_verify_file(encrypted):
    verify_file(encrypted, password=PW)
    with pytest.raises(AuthenticationError):
        verify_file(encrypted, password="bad")


# -------------------------------------------------------------- output handling
def test_refuses_overwrite_without_force(tmp_path, fast_kdf):
    src = tmp_path / "x.txt"
    src.write_text("1")
    out = enc(src, fast_kdf)
    with pytest.raises(UsageError, match="already exists"):
        enc(src, fast_kdf)
    first = out.read_bytes()
    enc(src, fast_kdf, force=True)
    assert out.read_bytes() != first  # fresh salt/nonce each time
    src.unlink()
    out2 = decrypt_path(out, password=PW)
    with pytest.raises(UsageError, match="already exists"):
        decrypt_path(out, password=PW)
    out2.unlink()


def test_decrypt_to_explicit_path_and_folder(tmp_path, fast_kdf):
    src = tmp_path / "x.txt"
    src.write_text("payload")
    enc_file = enc(src, fast_kdf)
    target = tmp_path / "renamed.txt"
    assert decrypt_path(enc_file, target, password=PW) == target
    sub = tmp_path / "sub"
    sub.mkdir()
    assert decrypt_path(enc_file, sub, password=PW) == sub / "x.txt"


def test_output_inside_encrypted_folder_rejected(tmp_path, fast_kdf):
    root = tmp_path / "d"
    root.mkdir()
    (root / "a").write_text("a")
    with pytest.raises(UsageError, match="inside the folder"):
        enc(root, fast_kdf, dst=root / "out.bxn")


def test_argument_validation(tmp_path, fast_kdf):
    src = tmp_path / "x"
    src.write_text("x")
    with pytest.raises(UsageError):
        encrypt_path(src, kdf=fast_kdf)  # no credentials
    with pytest.raises(UsageError):
        encrypt_path(src, password="a", cipher="rot13", kdf=fast_kdf)
    with pytest.raises(UsageError):
        encrypt_path(tmp_path / "missing", password="a", kdf=fast_kdf)
    with pytest.raises(UsageError):
        encrypt_path(src, password="a", kdf=KdfParams(1, 1, 4))  # below Argon2 minimum (8*lanes)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("..\\..\\win.ini", "win.ini"),
        ("..", "FALLBACK"),
        (".", "FALLBACK"),
        ("", "FALLBACK"),
        (None, "FALLBACK"),
        ("a\x00b\nc", "a_b_c"),
        ("normal name.txt", "normal name.txt"),
    ],
)
def test_safe_name(raw, expected):
    assert _safe_name(raw, "FALLBACK") == expected


def test_stored_name_with_traversal_cannot_escape(tmp_path, fast_kdf):
    header, key = _new_header_and_key(
        cipher_id=1, chunk_log2=CHUNK_LOG2, password=PW, keyfile=None, recipient=None, kdf=fast_kdf
    )
    work = tmp_path / "work"
    work.mkdir()
    out = work / "x.bxn"
    with open(out, "wb") as f:
        w = EncryptWriter(
            f, make_aead(1, key), header, {"name": "../../escape.txt", "kind": "file"}
        )
        w.write(b"data")
        w.close()
    res = decrypt_path(out, password=PW)
    assert res.parent == work and res.name == "escape.txt"


# ----------------------------------------------------------------- progress etc.
def test_progress_and_info(tmp_path, fast_kdf):
    src = tmp_path / "p.bin"
    src.write_bytes(os.urandom(100_000))
    calls = []
    out = enc(src, fast_kdf, progress=lambda d, t: calls.append((d, t)))
    assert calls and calls[-1][0] == calls[-1][1] == 100_000
    info = read_info(out)
    assert info["mode"] == "password" and info["needs_password"] and not info["needs_keyfile"]
    assert info["cipher"] == "aes-256-gcm" and "Argon2id" in info["kdf"]


def test_cancel_leaves_no_files(tmp_path, fast_kdf):
    src = tmp_path / "big.bin"
    src.write_bytes(os.urandom(300_000))
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        enc(src, fast_kdf, cancel=ev)
    assert [p.name for p in tmp_path.iterdir()] == ["big.bin"]


def test_verify_option_and_shred(tmp_path, fast_kdf):
    src = tmp_path / "s.bin"
    src.write_bytes(b"secret" * 1000)
    out = enc(src, fast_kdf, verify=True)
    shred_path(src)
    assert not src.exists() and out.exists()
    root = tmp_path / "folder"
    (root / "x").mkdir(parents=True)
    (root / "x" / "f").write_bytes(b"1" * 10)
    shred_path(root)
    assert not root.exists()


# --------------------------------------------------------- public-key (hybrid PQ)
@pytest.fixture
def keypair(tmp_path, fast_kdf):
    priv = generate_keypair()
    save_public(tmp_path / "alice.pub", priv.public())
    save_private(tmp_path / "alice.key", priv, "key passphrase", kdf=fast_kdf)
    return priv, tmp_path / "alice.pub", tmp_path / "alice.key"


def test_key_files_roundtrip_and_permissions(keypair, fast_kdf):
    priv, pub_path, key_path = keypair
    assert load_public(pub_path) == priv.public()
    assert load_private(key_path, "key passphrase") == priv
    assert pub_path.read_text().startswith("-----BEGIN BRUXEON PUBLIC KEY-----")
    assert "BEGIN BRUXEON ENCRYPTED PRIVATE KEY" in key_path.read_text()
    if sys.platform != "win32":
        assert (key_path.stat().st_mode & 0o777) == 0o600
    with pytest.raises(AuthenticationError):
        load_private(key_path, "wrong")
    with pytest.raises(UsageError):
        save_private(key_path, priv, "x", kdf=fast_kdf)  # exists, no force
    with pytest.raises(UsageError):
        save_private(key_path.with_name("n.key"), priv, "", kdf=fast_kdf)


def test_public_key_roundtrip(tmp_path, keypair, fast_kdf):
    priv, pub_path, _ = keypair
    src = tmp_path / "msg.bin"
    src.write_bytes(os.urandom(CHUNK * 2 + 5))
    want = sha(src)
    out = enc(src, fast_kdf, password=None, recipient=load_public(pub_path), verify=True)
    assert read_info(out)["mode"] == "public-key"
    src.unlink()
    res = decrypt_path(out, identity=priv)
    assert sha(res) == want


def test_public_key_wrong_identity_and_missing_identity(tmp_path, keypair, fast_kdf):
    priv, _pub_path, _ = keypair
    src = tmp_path / "m.txt"
    src.write_text("for alice only")
    out = enc(src, fast_kdf, password=None, recipient=priv.public())
    src.unlink()
    with pytest.raises(AuthenticationError):
        decrypt_path(out, identity=generate_keypair())
    with pytest.raises(UsageError):
        decrypt_path(out, password=PW)


@pytest.mark.parametrize("field", ["eph_pub", "kem_ct"])
def test_public_key_header_tamper_detected(tmp_path, keypair, fast_kdf, field):
    priv, *_ = keypair
    src = tmp_path / "m.txt"
    src.write_text("hello")
    out = enc(src, fast_kdf, password=None, recipient=priv.public())
    src.unlink()
    raw = bytearray(out.read_bytes())
    raw[14 + (5 if field == "eph_pub" else 100)] ^= 0x01
    out.write_bytes(bytes(raw))
    with pytest.raises((AuthenticationError, FormatError)):
        decrypt_path(out, identity=priv)


def test_cannot_mix_recipient_and_password(tmp_path, keypair, fast_kdf):
    priv, *_ = keypair
    src = tmp_path / "m.txt"
    src.write_text("x")
    with pytest.raises(UsageError):
        enc(src, fast_kdf, recipient=priv.public(), password="also")
