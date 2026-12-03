import pytest

import logic
from bruxeon.errors import BruxeonError


def test_file_round_trip(tmp_path):
    src = tmp_path / "notes.txt"
    src.write_bytes(b"hello from a phone")
    encrypted = logic.encrypt_file(str(src), "correct horse")
    assert encrypted.endswith(".bxn")
    src.unlink()
    restored = logic.decrypt_file(encrypted, "correct horse")
    with open(restored, "rb") as f:
        assert f.read() == b"hello from a phone"


def test_wrong_password_raises_the_engine_error(tmp_path):
    src = tmp_path / "a.bin"
    src.write_bytes(b"secret")
    encrypted = logic.encrypt_file(str(src), "right")
    with pytest.raises(BruxeonError):
        logic.decrypt_file(encrypted, "wrong")


def test_text_round_trip_survives_chat_quoting():
    block = logic.encrypt_message("Stay hungry, stay foolish.", "pw")
    assert "BEGIN BRUXEON MESSAGE" in block
    quoted = "\n".join("> " + line for line in block.splitlines())
    assert logic.decrypt_message(quoted, "pw") == "Stay hungry, stay foolish."
