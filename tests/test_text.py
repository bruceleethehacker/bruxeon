import os

import pytest
from typer.testing import CliRunner

from bruxeon.cli import app
from bruxeon.core import (
    AuthenticationError,
    FormatError,
    UsageError,
    decrypt_text,
    encrypt_text,
    generate_keypair,
    is_message,
)

PW = "a long quote passphrase"
QUOTE = "“Stay hungry, stay foolish.” — Steve Jobs 🌱 नमस्ते"


def test_roundtrip_unicode_and_empty(fast_kdf):
    for text in (QUOTE, "", "x" * 200_000):
        block = encrypt_text(text, password=PW, kdf=fast_kdf)
        assert is_message(block)
        assert block.startswith("-----BEGIN BRUXEON MESSAGE-----")
        assert decrypt_text(block, password=PW) == text


def test_block_survives_chat_quoting_and_surrounding_text(fast_kdf):
    block = encrypt_text(QUOTE, password=PW, kdf=fast_kdf)
    quoted = "Alice said:\n" + "\n".join("> " + line for line in block.splitlines()) + "\nthanks!"
    assert decrypt_text(quoted, password=PW) == QUOTE


def test_wrong_password_and_tampering(fast_kdf):
    block = encrypt_text(QUOTE, password=PW, kdf=fast_kdf)
    with pytest.raises(AuthenticationError):
        decrypt_text(block, password="wrong")
    lines = block.splitlines()
    lines[2] = ("B" if lines[2][0] != "B" else "C") + lines[2][1:]
    with pytest.raises((AuthenticationError, FormatError)):
        decrypt_text("\n".join(lines), password=PW)


def test_keyfile_and_public_key(tmp_path, fast_kdf):
    kf = tmp_path / "k.bin"
    kf.write_bytes(os.urandom(64))
    block = encrypt_text("kf", password=None, keyfile=str(kf), kdf=fast_kdf)
    assert decrypt_text(block, keyfile=str(kf)) == "kf"
    with pytest.raises(UsageError):
        decrypt_text(block)

    priv = generate_keypair()
    block = encrypt_text("for you", recipient=priv.public())
    assert decrypt_text(block, identity=priv) == "for you"
    with pytest.raises(AuthenticationError):
        decrypt_text(block, identity=generate_keypair())


def test_argument_rules(fast_kdf):
    with pytest.raises(UsageError):
        encrypt_text("x", kdf=fast_kdf)  # no credentials
    with pytest.raises(UsageError):
        encrypt_text("x", password=PW, recipient=generate_keypair().public())
    with pytest.raises(FormatError):
        decrypt_text("not a message at all")


def test_file_is_not_a_message_and_vice_versa(tmp_path, fast_kdf):
    from bruxeon.core import decrypt_path, encrypt_path

    f = tmp_path / "a.txt"
    f.write_text("file content")
    enc = encrypt_path(f, password=PW, kdf=fast_kdf)
    with pytest.raises(FormatError):
        decrypt_text(enc.read_bytes().decode("latin-1"), password=PW)
    block = encrypt_text("msg", password=PW, kdf=fast_kdf)
    msg_file = tmp_path / "m.bxn"
    msg_file.write_text(block)
    with pytest.raises(FormatError):
        decrypt_path(msg_file, password=PW)


def test_cli_text_roundtrip(tmp_path):
    runner = CliRunner()
    src = tmp_path / "quote.txt"
    src.write_text(QUOTE, encoding="utf-8")
    r = runner.invoke(
        app,
        ["text", "encrypt", "-f", str(src), "--password-stdin", "--kdf-memory-mib", "8"],
        input=PW + "\n",
    )
    assert r.exit_code == 0, r.output
    block = r.stdout
    assert "BEGIN BRUXEON MESSAGE" in block
    armored = tmp_path / "quote.asc"
    armored.write_text(block, encoding="utf-8")
    r = runner.invoke(
        app, ["text", "decrypt", "-f", str(armored), "--password-stdin"], input=PW + "\n"
    )
    assert r.exit_code == 0, r.output
    assert r.stdout.strip() == QUOTE


def test_cli_text_wrong_password_and_stdin_rules(tmp_path):
    runner = CliRunner()
    r = runner.invoke(app, ["text", "encrypt", "--password-stdin"], input="x\n")
    assert r.exit_code == 2  # --password-stdin needs --file
    src = tmp_path / "m.txt"
    src.write_text("hello")
    r = runner.invoke(
        app,
        ["text", "encrypt", "-f", str(src), "--password-stdin", "--kdf-memory-mib", "8"],
        input=PW + "\n",
    )
    assert r.exit_code == 0, r.output
    armored = tmp_path / "m.asc"
    armored.write_text(r.stdout)
    r = runner.invoke(
        app, ["text", "decrypt", "-f", str(armored), "--password-stdin"], input="wrong\n"
    )
    assert r.exit_code == 1 and "Wrong password" in r.output
