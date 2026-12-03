"""End-to-end GUI tests driving the real widgets.

Opt-in (needs tkinter, customtkinter and a display)::

    BRUXEON_GUI_TEST=1 xvfb-run -a pytest tests/test_gui.py
"""

import hashlib
import os
import time
from pathlib import Path
from unittest import mock

import pytest

if not os.environ.get("BRUXEON_GUI_TEST"):
    pytest.skip("set BRUXEON_GUI_TEST=1 to run GUI tests", allow_module_level=True)

pytest.importorskip("tkinter")
pytest.importorskip("customtkinter")

import bruxeon.gui as g
from bruxeon.core import KdfParams
from bruxeon.paths import tour_seen

FAST = KdfParams(1, 1, 8 * 1024)
PW = "a very long test passphrase"


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("BRUXEON_NO_TOUR", "1")  # keep the first-run tour out of the way
    monkeypatch.setenv("BRUXEON_CONFIG_DIR", str(tmp_path / "config"))
    real_enc, real_save = g.encrypt_path, g.save_private
    monkeypatch.setattr(g, "encrypt_path", lambda *a, **k: real_enc(*a, kdf=FAST, **k))
    monkeypatch.setattr(g, "save_private", lambda *a, **k: real_save(*a, kdf=FAST, **k))
    monkeypatch.setattr(g.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(g.messagebox, "showwarning", lambda *a, **k: None)
    a = g.App()
    a.geometry("840x600")
    a.update()
    yield a
    a.destroy()


def pump(app, until, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def test_password_and_public_key_flows(app, tmp_path):
    f = tmp_path / "holiday.mp4"
    f.write_bytes(os.urandom(300_000))
    want = hashlib.sha256(f.read_bytes()).hexdigest()
    enc, dec = app.encrypt_tab, app.decrypt_tab

    # encrypt with a password
    enc.src.set_paths([f])
    enc.pw.entry.insert(0, PW)
    enc.pw2.entry.insert(0, PW)
    enc.button.invoke()
    assert pump(app, lambda: not app._busy and (tmp_path / "holiday.mp4.bxn").exists())
    assert enc.pw.get() == ""  # secrets are cleared after success

    # decrypt: wrong password first, then the right one
    f.unlink()
    dec.src.set_paths([tmp_path / "holiday.mp4.bxn"])
    assert "password" in dec.hint.cget("text")
    dec.pw.entry.insert(0, "WRONG")
    dec.button.invoke()
    assert pump(app, lambda: not app._busy and "[failed]" in app.log.get("1.0", "end"))
    assert not f.exists()
    dec.pw.clear()
    dec.pw.entry.insert(0, PW)
    dec.button.invoke()
    assert pump(app, lambda: not app._busy and f.exists())
    assert hashlib.sha256(f.read_bytes()).hexdigest() == want

    # generate a key pair, encrypt to it, decrypt with it
    app.keys_tab.pw.entry.insert(0, "key passphrase")
    app.keys_tab.pw2.entry.insert(0, "key passphrase")
    with mock.patch.object(g.filedialog, "asksaveasfilename", return_value=str(tmp_path / "bob")):
        app.keys_tab._generate()
    assert pump(app, lambda: (tmp_path / "bob.key").exists() and not app._busy)

    enc.method.set("Public key")
    enc._on_method("Public key")
    enc.src.set_paths([f])
    enc.recipient.set_paths([tmp_path / "bob.pub"])
    assert "Fingerprint" in enc.fp_label.cget("text")
    enc.button.invoke()
    # holiday.mp4.bxn already exists from the password run, so the GUI must refuse to overwrite it
    assert pump(app, lambda: not app._busy and "already exists" in app.log.get("1.0", "end"))

    # a fresh name lets the public-key encryption go through
    f.rename(tmp_path / "renamed.mp4")
    enc.src.set_paths([tmp_path / "renamed.mp4"])
    enc.button.invoke()
    assert pump(app, lambda: not app._busy and (tmp_path / "renamed.mp4.bxn").exists())
    (tmp_path / "renamed.mp4").unlink()
    dec.src.set_paths([tmp_path / "renamed.mp4.bxn"])
    assert "private key" in dec.hint.cget("text")
    dec.identity.set_paths([tmp_path / "bob.key"])
    dec.phrase.entry.insert(0, "key passphrase")
    dec.button.invoke()
    assert pump(app, lambda: not app._busy and (tmp_path / "renamed.mp4").exists())
    assert hashlib.sha256(Path(tmp_path / "renamed.mp4").read_bytes()).hexdigest() == want


def test_tour_walks_through_and_is_remembered(app, monkeypatch):
    monkeypatch.delenv("BRUXEON_NO_TOUR", raising=False)
    assert not tour_seen()
    app.open_tour()
    tour = app._tour
    assert tour is not None
    assert tour._index == 0
    for _ in range(len(g.TOUR_STEPS) - 1):
        tour._next()
    assert tour._index == len(g.TOUR_STEPS) - 1
    tour._next()  # "Finish"
    assert tour_seen()
    assert not tour.winfo_exists()


def test_tour_skip_marks_seen(app):
    app.open_tour()
    app._tour._close()
    assert tour_seen()


def test_text_tab_round_trip_survives_chat_quoting(app, monkeypatch):
    monkeypatch.setattr(g, "DEFAULT_KDF", FAST)
    tt = app.text_tab
    quote = "Stay hungry, stay foolish."
    tt.plain.insert("1.0", quote)
    tt.pw.entry.insert(0, PW)
    tt.pw2.entry.insert(0, PW)
    tt.encrypt_btn.invoke()
    block = tt.cipher_out.get("1.0", "end")
    assert "BEGIN BRUXEON MESSAGE" in block
    assert tt.pw.get() == "" and tt.pw2.get() == ""  # secrets cleared after success

    # a block copied out of a chat, with every line prefixed by "> ", must still open
    tt.armor_in.insert("1.0", "\n".join("> " + line for line in block.splitlines()))
    tt.open_pw.entry.insert(0, "WRONG")
    tt._decrypt()
    assert tt.plain_out.get("1.0", "end").strip() == ""

    tt.open_pw.clear()
    tt.open_pw.entry.insert(0, PW)
    tt._decrypt()
    assert tt.plain_out.get("1.0", "end").strip() == quote


def test_trackpad_small_wheel_deltas_scroll_the_tab(app, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(g, "_precise_wheel", lambda: True)  # exercise the Windows path on any OS
    app.geometry("840x380")
    for _ in range(5):
        app.update()
    tab = app.encrypt_tab
    assert isinstance(tab, g.ScrollFrame)
    canvas = tab._parent_canvas
    assert canvas.yview() != (0.0, 1.0)  # the tab is taller than the window
    before = canvas.yview()[0]

    trackpad = SimpleNamespace(widget=canvas, delta=-1, num=None)  # tiny delta, far below one notch
    for _ in range(120):  # 120 * 1/120 notch = one mouse notch = 20 px
        tab._mouse_wheel_all(trackpad)
    app.update()
    assert canvas.yview()[0] > before

    trackpad.delta = 1  # scroll back up with the same tiny steps
    for _ in range(120):
        tab._mouse_wheel_all(trackpad)
    app.update()
    assert canvas.yview()[0] == pytest.approx(before, abs=1e-6)
