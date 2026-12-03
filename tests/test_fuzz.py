"""Mutation fuzzing: hostile or damaged input must only ever raise BRUXEON errors.

Any other exception type (IndexError, struct.error, ...) or any leftover partial
output would be a robustness bug, so both are checked explicitly.
"""

import os
import random
from io import BytesIO

from bruxeon.core import BruxeonError, decrypt_path, decrypt_text, encrypt_path, encrypt_text
from bruxeon.core.format import Header

PW = "fuzz passphrase for tests"
ROUNDS = 300


def _mutate(rng: random.Random, data: bytes) -> bytes:
    b = bytearray(data)
    op = rng.randrange(5)
    if op == 0 and b:  # flip bits
        for _ in range(rng.randint(1, 4)):
            b[rng.randrange(len(b))] ^= 1 << rng.randrange(8)
    elif op == 1 and b:  # overwrite a run with random bytes
        i = rng.randrange(len(b))
        b[i : i + rng.randint(1, 32)] = os.urandom(rng.randint(1, 32))
    elif op == 2:  # truncate
        b = b[: rng.randrange(len(b) + 1)]
    elif op == 3:  # append junk
        b += os.urandom(rng.randint(1, 64))
    else:  # delete a slice
        if b:
            i = rng.randrange(len(b))
            del b[i : i + rng.randint(1, 64)]
    return bytes(b)


def test_file_mutations_only_raise_bruxeon_errors(tmp_path, fast_kdf):
    src = tmp_path / "victim.bin"
    src.write_bytes(os.urandom(70_000))
    enc = encrypt_path(src, password=PW, kdf=fast_kdf, chunk_log2=12)
    original = enc.read_bytes()
    src.unlink()
    rng = random.Random(20261203)
    work = tmp_path / "work"
    work.mkdir()
    for n in range(ROUNDS):
        target = work / f"m{n}.bxn"
        target.write_bytes(_mutate(rng, original))
        try:
            decrypt_path(target, work / f"out{n}.bin", password=PW)
        except BruxeonError:
            pass
        else:
            raise AssertionError("a mutated file decrypted: authentication is broken")
        # nothing may be left behind after a failed decrypt
        assert not (work / f"out{n}.bin").exists()
        assert not [p for p in work.iterdir() if p.name.startswith(".bruxeon-")]


def test_random_headers_only_raise_format_errors():
    rng = random.Random(7)
    for _ in range(2000):
        blob = os.urandom(rng.randint(0, 80))
        if rng.random() < 0.5:  # give the magic bytes a fair chance
            blob = b"BRX" + blob[3:]
        try:
            Header.read(BytesIO(blob))
        except BruxeonError:
            pass


def test_random_armor_only_raises_bruxeon_errors(fast_kdf):
    rng = random.Random(99)
    good = encrypt_text("fuzz me", password=PW, kdf=fast_kdf)
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=\n >"
    cases = [good[: rng.randrange(len(good))] for _ in range(100)]
    cases += ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 300))) for _ in range(200)]
    cases += [good.replace("A", "B", 1), good + "\x00\x00"]
    for text in cases:
        try:
            decrypt_text(text, password=PW)
        except BruxeonError:
            pass
