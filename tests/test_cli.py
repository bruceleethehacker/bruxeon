import hashlib
import os
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bruxeon import __version__
from bruxeon.cli import app

runner = CliRunner()
FAST = ["--kdf-memory-mib", "8"]
PW = "a-long-enough-passphrase\n"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args, input=None):
    return runner.invoke(app, args, input=input)


def test_version_and_help():
    r = run(["--version"])
    assert r.exit_code == 0 and __version__ in r.output
    r = run(["--help"])
    assert r.exit_code == 0
    for cmd in ("encrypt", "decrypt", "keygen", "fingerprint", "info", "gui"):
        assert cmd in r.output


def test_encrypt_decrypt_password(tmp_path):
    f = tmp_path / "video.mp4"
    f.write_bytes(os.urandom(70_000))
    want = sha(f)
    r = run(["encrypt", str(f), "--password-stdin", *FAST], input=PW)
    assert r.exit_code == 0, r.output
    enc = tmp_path / "video.mp4.bxn"
    assert enc.exists()
    f.unlink()
    r = run(["decrypt", str(enc), "--password-stdin"], input=PW)
    assert r.exit_code == 0, r.output
    assert sha(f) == want


def test_wrong_password_exit_code_and_message(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hi")
    run(["encrypt", str(f), "--password-stdin", *FAST], input=PW)
    f.unlink()
    r = run(["decrypt", str(tmp_path / "a.txt.bxn"), "--password-stdin"], input="nope\n")
    assert r.exit_code == 1
    assert "Wrong password" in r.output
    assert "Traceback" not in r.output
    assert not f.exists()


def test_multiple_files_and_output_flag_rules(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("A")
    b.write_text("B")
    r = run(
        ["encrypt", str(a), str(b), "-o", str(tmp_path / "x.bxn"), "--password-stdin", *FAST],
        input=PW,
    )
    assert r.exit_code == 2 and "single input" in r.output
    r = run(["encrypt", str(a), str(b), "--password-stdin", *FAST], input=PW)
    assert r.exit_code == 0, r.output
    assert (tmp_path / "a.txt.bxn").exists() and (tmp_path / "b.txt.bxn").exists()


def test_no_overwrite_without_force(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("A")
    assert run(["encrypt", str(a), "--password-stdin", *FAST], input=PW).exit_code == 0
    r = run(["encrypt", str(a), "--password-stdin", *FAST], input=PW)
    assert r.exit_code == 2 and "already exists" in r.output
    assert run(["encrypt", str(a), "--password-stdin", "--force", *FAST], input=PW).exit_code == 0


def test_folder_roundtrip(tmp_path):
    d = tmp_path / "proj"
    (d / "sub").mkdir(parents=True)
    (d / "sub" / "x.txt").write_text("deep")
    r = run(["encrypt", str(d), "--password-stdin", *FAST], input=PW)
    assert r.exit_code == 0, r.output
    import shutil

    shutil.rmtree(d)
    r = run(["decrypt", str(tmp_path / "proj.bxn"), "--password-stdin"], input=PW)
    assert r.exit_code == 0, r.output
    assert (d / "sub" / "x.txt").read_text() == "deep"


def test_keyfile_only(tmp_path):
    kf = tmp_path / "k.bin"
    kf.write_bytes(os.urandom(256))
    f = tmp_path / "s.txt"
    f.write_text("s")
    r = run(["encrypt", str(f), "-k", str(kf), "--keyfile-only", *FAST])
    assert r.exit_code == 0, r.output
    f.unlink()
    r = run(["decrypt", str(tmp_path / "s.txt.bxn")])  # no keyfile given
    assert r.exit_code == 2 and "keyfile" in r.output
    r = run(["decrypt", str(tmp_path / "s.txt.bxn"), "-k", str(kf)])
    assert r.exit_code == 0 and f.read_text() == "s"


def test_public_key_flow(tmp_path):
    r = run(
        ["keygen", str(tmp_path / "alice"), "--passphrase-stdin", *FAST], input="alice passphrase\n"
    )
    assert r.exit_code == 0, r.output
    pub, key = tmp_path / "alice.pub", tmp_path / "alice.key"
    assert pub.exists() and key.exists()
    fp = run(["fingerprint", str(pub)]).output.strip()
    assert fp in r.output
    if sys.platform != "win32":
        assert (key.stat().st_mode & 0o777) == 0o600

    f = tmp_path / "doc.pdf"
    f.write_bytes(os.urandom(30_000))
    want = sha(f)
    r = run(["encrypt", str(f), "-r", str(pub), *FAST])
    assert r.exit_code == 0 and fp in r.output
    f.unlink()

    # Missing identity
    r = run(["decrypt", str(tmp_path / "doc.pdf.bxn")])
    assert r.exit_code == 2 and "-i" in r.output
    # Wrong passphrase
    r = run(
        ["decrypt", str(tmp_path / "doc.pdf.bxn"), "-i", str(key), "--password-stdin"],
        input="bad\n",
    )
    assert r.exit_code == 1 and "passphrase" in r.output
    # Correct
    r = run(
        ["decrypt", str(tmp_path / "doc.pdf.bxn"), "-i", str(key), "--password-stdin"],
        input="alice passphrase\n",
    )
    assert r.exit_code == 0, r.output
    assert sha(f) == want


def test_shred_flag_removes_original_only_after_verified_encrypt(tmp_path):
    f = tmp_path / "secret.txt"
    f.write_text("top secret")
    r = run(["encrypt", str(f), "--shred", "--password-stdin", *FAST], input=PW)
    assert r.exit_code == 0, r.output
    assert not f.exists() and (tmp_path / "secret.txt.bxn").exists()
    r = run(["decrypt", str(tmp_path / "secret.txt.bxn"), "--password-stdin"], input=PW)
    assert r.exit_code == 0 and f.read_text() == "top secret"


def test_info_shows_header_without_secrets(tmp_path):
    f = tmp_path / "i.txt"
    f.write_text("x")
    run(["encrypt", str(f), "--password-stdin", "--cipher", "chacha20-poly1305", *FAST], input=PW)
    r = run(["info", str(tmp_path / "i.txt.bxn")])
    assert r.exit_code == 0
    assert "chacha20-poly1305" in r.output and "Argon2id" in r.output and "password" in r.output


def test_not_a_bruxeon_file_is_friendly(tmp_path):
    f = tmp_path / "plain.txt"
    f.write_text("this is just text, definitely not encrypted data at all")
    r = run(["decrypt", str(f), "--password-stdin"], input=PW)
    assert r.exit_code == 1 and "Not a bruxeon file" in r.output


@pytest.mark.parametrize("bad", [["encrypt", "--password-stdin"], ["decrypt"]])
def test_missing_arguments(bad):
    assert run(bad).exit_code == 2
