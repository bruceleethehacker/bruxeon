"""BRUXEON desktop GUI: animated header, colourful controls and a first-run guided tour.

Install with the GUI extra and start with ``bruxeon-gui`` or ``bruxeon gui``.
All cryptography runs in a worker thread through ``bruxeon.core``.
"""

from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox
from tkinter import font as tkfont

import customtkinter as ctk

from . import __author__, __version__
from .banner import GRADIENT, gradient
from .core import (
    CIPHER_IDS,
    EXTENSION,
    BruxeonError,
    Cancelled,
    decrypt_path,
    decrypt_text,
    encrypt_path,
    encrypt_text,
    generate_keypair,
    load_private,
    load_public,
    read_info,
    save_private,
    save_public,
    shred_path,
)
from .paths import mark_tour_seen, tour_seen

PAD = 14
DEFAULT_KDF = None  # None = engine default (Argon2id, 256 MiB)
BG = "#0B0E1A"
CARD = "#141A2E"
CARD_HI = "#1F2742"
CARD_HOVER = "#2B365C"
DIM = "#8B93B0"
INK = "#0B0E1A"
CYAN, VIOLET, MAGENTA, ORANGE, LIME = "#00E5FF", "#7C4DFF", "#FF2E88", "#FF9F1C", "#B6FF3B"

# (colour, hover colour) per section
ACCENT = {
    "encrypt": (VIOLET, "#9575FF"),
    "decrypt": ("#00B8D4", "#33D6F0"),
    "keys": (MAGENTA, "#FF5FA5"),
}


def _font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(size=size, weight=weight)


# ----------------------------------------------------------------- job plumbing
@dataclass
class JobIO:
    """What a background job can use to talk to the UI (all calls are thread-safe)."""

    progress: Callable[[int, int], None]
    cancel: threading.Event
    status: Callable[[str], None]
    log: Callable[[str], None]


def run_batch(io: JobIO, items: list[Path], fn: Callable[[Path], str], verb: str) -> None:
    """Run ``fn`` for each item; keep going after a failure; stop on cancel."""
    ok = failed = 0
    for i, item in enumerate(items, 1):
        if io.cancel.is_set():
            break
        io.status(f"{verb} {item.name}  ({i}/{len(items)})")
        try:
            io.log(f"[ok] {fn(item)}")
            ok += 1
        except Cancelled:
            io.log(f"(cancelled) {item.name}")
            raise
        except BruxeonError as e:
            io.log(f"[failed] {item.name}: {e}")
            failed += 1
    io.status(f"Done: {ok} succeeded" + (f", {failed} failed" if failed else ""))


# ---------------------------------------------------------------------- widgets
class AnimatedHeader(tk.Canvas):
    """Dark header with a letter-by-letter colour-cycling title and a scrolling gradient rule."""

    TITLE = "BRUXEON"
    SEGMENTS = 120
    RULE = 5

    def __init__(self, master, height: int = 104) -> None:
        super().__init__(master, height=height, bg=CARD, highlightthickness=0, bd=0)
        self._h = height
        self._phase = 0.0
        self._segments: list[int] = []
        self._letters: list[int] = []
        self._title_font = tkfont.Font(family="Helvetica", size=32, weight="bold")
        self._sub_font = tkfont.Font(family="Helvetica", size=11)
        self._sub = 0
        self.bind("<Configure>", self._build)
        self.after(60, self._tick)

    def _build(self, _event=None) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 2)
        seg_w = w / self.SEGMENTS
        self._segments = [
            self.create_rectangle(
                i * seg_w,
                self._h - self.RULE,
                (i + 1) * seg_w + 1,
                self._h,
                outline="",
                fill=CYAN,
            )
            for i in range(self.SEGMENTS)
        ]
        widths = [self._title_font.measure(ch) for ch in self.TITLE]
        x = (w - sum(widths)) / 2
        y = self._h / 2 - 12
        self._letters = []
        for ch, cw in zip(self.TITLE, widths, strict=True):
            self._letters.append(
                self.create_text(x + cw / 2, y, text=ch, font=self._title_font, fill=CYAN)
            )
            x += cw
        self._sub = self.create_text(
            w / 2,
            self._h - 26,
            text="ENCRYPT ANYTHING   |   TRUST NOTHING",
            fill=DIM,
            font=self._sub_font,
        )

    def _tick(self) -> None:
        try:
            self._phase = (self._phase + 0.004) % 1.0
            n = len(self._segments)
            for i, seg in enumerate(self._segments):
                self.itemconfigure(seg, fill=gradient(i / n + self._phase))
            m = len(self._letters)
            for i, let in enumerate(self._letters):
                self.itemconfigure(let, fill=gradient(i / m - self._phase * 2))
        except tk.TclError:
            return  # window closed
        self.after(45, self._tick)


class PathPicker(ctk.CTkFrame):
    """A labelled path entry with browse buttons. Supports a multi-file selection."""

    def __init__(
        self,
        master,
        label: str,
        *,
        files: bool = False,
        folder: bool = False,
        multiple: bool = False,
        filetypes: list[tuple[str, str]] | None = None,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self._multiple = multiple
        self._filetypes = filetypes or [("All files", "*.*")]
        self._on_change = on_change
        self._selected: list[Path] = []
        self._summary = ""
        self.columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=label, anchor="w", font=_font(13)).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 2)
        )
        self.entry = ctk.CTkEntry(
            self,
            height=36,
            corner_radius=10,
            fg_color=BG,
            border_color=CARD_HI,
            border_width=2,
        )
        self.entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        col = 1
        if files:
            ctk.CTkButton(
                self,
                text="Files" if multiple else "Browse",
                width=84,
                height=36,
                corner_radius=10,
                fg_color=CARD_HI,
                hover_color=CARD_HOVER,
                command=self._pick_files,
            ).grid(row=1, column=col, padx=(0, 8))
            col += 1
        if folder:
            ctk.CTkButton(
                self,
                text="Folder",
                width=84,
                height=36,
                corner_radius=10,
                fg_color=CARD_HI,
                hover_color=CARD_HOVER,
                command=self._pick_folder,
            ).grid(row=1, column=col)
        self.entry.bind("<FocusOut>", lambda _e: self._changed())
        self.entry.bind("<Return>", lambda _e: self._changed())

    def _changed(self) -> None:
        if self._on_change:
            self._on_change()

    def _set(self, text: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, text)

    def _pick_files(self) -> None:
        if self._multiple:
            chosen = filedialog.askopenfilenames(filetypes=self._filetypes)
        else:
            one = filedialog.askopenfilename(filetypes=self._filetypes)
            chosen = (one,) if one else ()
        if chosen:
            self.set_paths([Path(c) for c in chosen])

    def _pick_folder(self) -> None:
        chosen = filedialog.askdirectory()
        if chosen:
            self.set_paths([Path(chosen)])

    def set_paths(self, paths: list[Path]) -> None:
        self._selected = list(paths)
        self._summary = (
            str(paths[0])
            if len(paths) == 1
            else f"{len(paths)} items: " + ", ".join(p.name for p in paths)
        )
        self._set(self._summary)
        self._changed()

    def get_paths(self) -> list[Path]:
        text = self.entry.get().strip().strip('"')
        if not text:
            return []
        if self._selected and text == self._summary:
            return list(self._selected)
        return [Path(text).expanduser()]

    def get_path(self) -> Path | None:
        paths = self.get_paths()
        return paths[0] if paths else None


class SecretEntry(ctk.CTkFrame):
    """Password field with a show/hide toggle."""

    def __init__(self, master, label: str) -> None:
        super().__init__(master, fg_color="transparent")
        self.columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=label, anchor="w", font=_font(13)).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 2)
        )
        self.entry = ctk.CTkEntry(
            self,
            height=36,
            corner_radius=10,
            show="*",
            fg_color=BG,
            border_color=CARD_HI,
            border_width=2,
        )
        self.entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self._show = ctk.CTkCheckBox(
            self,
            text="Show",
            width=70,
            checkbox_width=18,
            checkbox_height=18,
            fg_color=VIOLET,
            hover_color="#9575FF",
            command=self._toggle,
        )
        self._show.grid(row=1, column=1)

    def _toggle(self) -> None:
        self.entry.configure(show="" if self._show.get() else "*")

    def get(self) -> str:
        return self.entry.get()

    def clear(self) -> None:
        self.entry.delete(0, "end")


def action_button(master, text: str, accent: tuple[str, str], command) -> ctk.CTkButton:
    return ctk.CTkButton(
        master,
        text=text,
        height=48,
        corner_radius=14,
        fg_color=accent[0],
        hover_color=accent[1],
        text_color=INK,
        font=_font(16, "bold"),
        command=command,
    )


def section_title(master, text: str, color: str) -> ctk.CTkLabel:
    return ctk.CTkLabel(master, text=text, font=_font(20, "bold"), text_color=color, anchor="w")


# ------------------------------------------------------------------------- tabs
# customtkinter scrolls on Windows with int(event.delta / 6). A mouse notch (delta 120) moves 20 px,
# but precision trackpads send small deltas that round down to 0, so they never scroll.
# ScrollFrame accumulates the fractional movement, so trackpads and mouse wheels both scroll.
_PX_PER_NOTCH = 20


def _precise_wheel() -> bool:
    return sys.platform.startswith("win")


class ScrollFrame(ctk.CTkScrollableFrame):
    """A scrollable tab body that also responds to trackpad gestures on Windows."""

    def __init__(self, *args, **kwargs) -> None:
        self._wheel_carry = 0.0
        super().__init__(*args, **kwargs)

    def _mouse_wheel_all(self, event) -> None:
        if not _precise_wheel() or not self._check_if_valid_scroll(event.widget):
            return super()._mouse_wheel_all(event)
        self._wheel_carry += -event.delta * _PX_PER_NOTCH / 120
        steps = int(self._wheel_carry)
        if steps == 0:
            return
        self._wheel_carry -= steps
        canvas = self._parent_canvas
        if getattr(self, "_shift_pressed", False):
            if canvas.xview() != (0.0, 1.0):
                canvas.xview("scroll", steps, "units")
        elif canvas.yview() != (0.0, 1.0):
            canvas.yview("scroll", steps, "units")


class EncryptTab(ScrollFrame):
    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color=CARD, corner_radius=18)
        self.app = app
        self.columnconfigure(0, weight=1)
        accent = ACCENT["encrypt"]

        section_title(self, "Lock something away", accent[0]).grid(
            row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 2)
        )
        ctk.CTkLabel(
            self,
            text="Files, folders, photos, videos, PDFs, audio: any format works.",
            text_color=DIM,
            anchor="w",
            font=_font(13),
        ).grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        self.src = PathPicker(
            self, "Files or folder to encrypt", files=True, folder=True, multiple=True
        )
        self.src.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        self.method = ctk.CTkSegmentedButton(
            self,
            values=["Password", "Public key"],
            command=self._on_method,
            selected_color=accent[0],
            selected_hover_color=accent[1],
            unselected_color=CARD_HI,
            unselected_hover_color=CARD_HOVER,
            height=34,
            font=_font(13, "bold"),
        )
        self.method.set("Password")
        self.method.grid(row=3, column=0, sticky="w", padx=PAD, pady=(0, PAD))

        # password panel
        self.pw_panel = ctk.CTkFrame(self, fg_color="transparent")
        self.pw_panel.columnconfigure(0, weight=1)
        self.pw = SecretEntry(self.pw_panel, "Password")
        self.pw.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.pw2 = SecretEntry(self.pw_panel, "Confirm password")
        self.pw2.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.keyfile = PathPicker(self.pw_panel, "Keyfile as second factor (optional)", files=True)
        self.keyfile.grid(row=2, column=0, sticky="ew")
        self.pw_panel.grid(row=4, column=0, sticky="ew", padx=PAD)

        # public-key panel
        self.key_panel = ctk.CTkFrame(self, fg_color="transparent")
        self.key_panel.columnconfigure(0, weight=1)
        self.recipient = PathPicker(
            self.key_panel,
            "Recipient's public key (.pub)",
            files=True,
            filetypes=[("Public key", "*.pub"), ("All files", "*.*")],
            on_change=self._show_fp,
        )
        self.recipient.grid(row=0, column=0, sticky="ew")
        self.fp_label = ctk.CTkLabel(
            self.key_panel, text="", anchor="w", text_color=LIME, font=_font(13)
        )
        self.fp_label.grid(row=1, column=0, sticky="w", pady=(6, 0))

        # options
        opts = ctk.CTkFrame(self, fg_color="transparent")
        opts.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(PAD, 0))
        ctk.CTkLabel(opts, text="Cipher", font=_font(13)).grid(row=0, column=0, padx=(0, 8))
        self.cipher = ctk.CTkOptionMenu(
            opts,
            values=list(CIPHER_IDS),
            width=190,
            fg_color=CARD_HI,
            button_color=accent[0],
            button_hover_color=accent[1],
            dropdown_fg_color=CARD_HI,
        )
        self.cipher.grid(row=0, column=1, padx=(0, PAD))
        self.verify = ctk.CTkCheckBox(
            opts, text="Verify result", fg_color=accent[0], hover_color=accent[1]
        )
        self.verify.grid(row=0, column=2, padx=(0, PAD))
        self.shred = ctk.CTkCheckBox(
            opts, text="Securely delete original", fg_color=ORANGE, hover_color="#FFB84D"
        )
        self.shred.grid(row=0, column=3)

        self.button = action_button(self, "Encrypt", accent, self._go)
        self.button.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(PAD, PAD))

    def _on_method(self, value: str) -> None:
        if value == "Password":
            self.key_panel.grid_remove()
            self.pw_panel.grid(row=4, column=0, sticky="ew", padx=PAD)
        else:
            self.pw_panel.grid_remove()
            self.key_panel.grid(row=4, column=0, sticky="ew", padx=PAD)

    def _show_fp(self) -> None:
        p = self.recipient.get_path()
        if not p:
            self.fp_label.configure(text="")
            return
        try:
            self.fp_label.configure(text=f"Fingerprint: {load_public(p).fingerprint()}")
        except (BruxeonError, OSError) as e:
            self.fp_label.configure(text=f"Warning: {e}", text_color=ORANGE)

    def _go(self) -> None:
        paths = self.src.get_paths()
        if not paths:
            return self.app.warn("Choose a file or folder to encrypt.")
        use_key = self.method.get() == "Public key"
        password = pub = keyfile = None
        if use_key:
            kp = self.recipient.get_path()
            if not kp:
                return self.app.warn("Choose the recipient's public key (.pub).")
            try:
                pub = load_public(kp)
            except (BruxeonError, OSError) as e:
                return self.app.warn(str(e))
        else:
            password, again = self.pw.get(), self.pw2.get()
            keyfile = self.keyfile.get_path()
            if not password and not keyfile:
                return self.app.warn("Enter a password, a keyfile, or both.")
            if password != again:
                return self.app.warn("The two passwords do not match.")
            if (
                password
                and len(password) < 12
                and not messagebox.askyesno(
                    "Short password",
                    "This password is shorter than 12 characters.\nUse it anyway?",
                )
            ):
                return
        shred, verify = bool(self.shred.get()), bool(self.verify.get())
        if shred and not messagebox.askyesno(
            "Delete originals?",
            "After a verified encryption the original will be overwritten and deleted.\n\n"
            "This is best-effort on SSDs, journaling filesystems, snapshots and synced folders. "
            "Make sure you can recover the password/key: without it the data is gone.\n\nContinue?",
        ):
            return
        cipher = self.cipher.get()

        def job(io: JobIO) -> None:
            def one(p: Path) -> str:
                out = encrypt_path(
                    p,
                    password=password or None,
                    keyfile=keyfile,
                    recipient=pub,
                    cipher=cipher,
                    verify=verify or shred,
                    progress=io.progress,
                    cancel=io.cancel,
                )
                if shred:
                    shred_path(p)
                return f"{p.name} -> {out.name}" + ("  (original shredded)" if shred else "")

            run_batch(io, paths, one, "Encrypting")

        self.app.start_job(job, on_success=lambda: (self.pw.clear(), self.pw2.clear()))


class DecryptTab(ScrollFrame):
    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color=CARD, corner_radius=18)
        self.app = app
        self.columnconfigure(0, weight=1)
        accent = ACCENT["decrypt"]

        section_title(self, "Unlock your files", accent[0]).grid(
            row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 2)
        )
        ctk.CTkLabel(
            self,
            text="BRUXEON tells you what this file needs before it asks you for anything.",
            text_color=DIM,
            anchor="w",
            font=_font(13),
        ).grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        self.src = PathPicker(
            self,
            f"Encrypted file(s) ({EXTENSION})",
            files=True,
            multiple=True,
            filetypes=[("BRUXEON files", f"*{EXTENSION}"), ("All files", "*.*")],
            on_change=self._inspect,
        )
        self.src.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, 4))
        self.hint = ctk.CTkLabel(
            self, text="", anchor="w", justify="left", text_color=LIME, font=_font(13)
        )
        self.hint.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        self.pw = SecretEntry(self, "Password (if the file needs one)")
        self.pw.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.keyfile = PathPicker(self, "Keyfile (if the file needs one)", files=True)
        self.keyfile.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.identity = PathPicker(
            self,
            "Your private key (.key) for public-key files",
            files=True,
            filetypes=[("Private key", "*.key"), ("All files", "*.*")],
        )
        self.identity.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.phrase = SecretEntry(self, "Private key passphrase")
        self.phrase.grid(row=7, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.outdir = PathPicker(
            self, "Output folder (optional; default: next to the file)", folder=True
        )
        self.outdir.grid(row=8, column=0, sticky="ew", padx=PAD)

        self.button = action_button(self, "Decrypt", accent, self._go)
        self.button.grid(row=9, column=0, sticky="ew", padx=PAD, pady=(PAD, PAD))

    def _inspect(self) -> None:
        paths = self.src.get_paths()
        if len(paths) != 1:
            self.hint.configure(text="")
            return
        try:
            info = read_info(paths[0])
        except (BruxeonError, OSError) as e:
            self.hint.configure(text=f"Warning: {e}", text_color=ORANGE)
            return
        self.hint.configure(text_color=LIME)
        if info["mode"] == "password":
            needs = [
                name
                for name, flag in (
                    ("a password", info["needs_password"]),
                    ("the keyfile", info["needs_keyfile"]),
                )
                if flag
            ]
            self.hint.configure(text="This file needs " + " and ".join(needs) + ".")
        else:
            self.hint.configure(
                text="Encrypted to a public key: provide your private key and its passphrase."
            )

    def _go(self) -> None:
        paths = self.src.get_paths()
        if not paths:
            return self.app.warn("Choose the encrypted file(s) to decrypt.")
        password = self.pw.get() or None
        keyfile = self.keyfile.get_path()
        identity_path = self.identity.get_path()
        phrase = self.phrase.get()
        outdir = self.outdir.get_path()
        if outdir is not None and not outdir.is_dir():
            return self.app.warn("The output folder does not exist.")

        def job(io: JobIO) -> None:
            identity = None
            if identity_path is not None:
                try:
                    identity = load_private(identity_path, phrase)
                except BruxeonError as e:
                    io.log(f"[failed] {e}")
                    io.status("Could not open the private key")
                    return

            def one(p: Path) -> str:
                out = decrypt_path(
                    p,
                    outdir,
                    password=password,
                    keyfile=keyfile,
                    identity=identity,
                    progress=io.progress,
                    cancel=io.cancel,
                )
                return f"{p.name} -> {out}"

            run_batch(io, paths, one, "Decrypting")

        self.app.start_job(job, on_success=lambda: (self.pw.clear(), self.phrase.clear()))


class KeysTab(ScrollFrame):
    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color=CARD, corner_radius=18)
        self.app = app
        self.columnconfigure(0, weight=1)
        accent = ACCENT["keys"]

        section_title(self, "Post-quantum keys", accent[0]).grid(
            row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 2)
        )
        ctk.CTkLabel(
            self,
            anchor="w",
            justify="left",
            wraplength=600,
            text_color=DIM,
            font=_font(13),
            text="Hybrid X25519 + ML-KEM-768. Share the .pub file, keep the .key file secret "
            "and backed up. Anyone can encrypt to your public key; only you can open the result.",
        ).grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        self.pw = SecretEntry(self, "Passphrase to protect the private key")
        self.pw.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.pw2 = SecretEntry(self, "Confirm passphrase")
        self.pw2.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        action_button(self, "Generate key pair", accent, self._generate).grid(
            row=4, column=0, sticky="ew", padx=PAD
        )
        ctk.CTkButton(
            self,
            text="Show fingerprint of a public key",
            height=40,
            corner_radius=14,
            fg_color=CARD_HI,
            hover_color=CARD_HOVER,
            font=_font(14, "bold"),
            command=self._fingerprint,
        ).grid(row=5, column=0, sticky="ew", padx=PAD, pady=(8, PAD))

    def _generate(self) -> None:
        phrase = self.pw.get()
        if not phrase:
            return self.app.warn("Enter a passphrase to protect the private key.")
        if phrase != self.pw2.get():
            return self.app.warn("The two passphrases do not match.")
        chosen = filedialog.asksaveasfilename(
            title="Name for the new key pair (creates NAME.pub and NAME.key)",
            initialfile="my-bruxeon-key",
        )
        if not chosen:
            return
        base = Path(chosen)
        pub_path, key_path = base.with_name(base.name + ".pub"), base.with_name(base.name + ".key")
        for p in (pub_path, key_path):
            if p.exists():
                return self.app.warn(f"{p.name} already exists; choose another name.")

        def job(io: JobIO) -> None:
            io.status("Generating keys...")
            priv = generate_keypair()
            save_private(key_path, priv, phrase)
            save_public(pub_path, priv.public())
            io.log(f"[ok] public key : {pub_path}")
            io.log(f"[ok] private key: {key_path}  (keep secret, back it up)")
            io.log(f"     fingerprint: {priv.public().fingerprint()}")
            io.status("Key pair created")

        self.app.start_job(job, on_success=lambda: (self.pw.clear(), self.pw2.clear()))

    def _fingerprint(self) -> None:
        chosen = filedialog.askopenfilename(
            filetypes=[("Public key", "*.pub"), ("All files", "*.*")]
        )
        if not chosen:
            return
        try:
            self.app.append_log(f"{Path(chosen).name}: {load_public(chosen).fingerprint()}")
        except (BruxeonError, OSError) as e:
            self.app.warn(str(e))


class TextTab(ScrollFrame):
    """Encrypt or decrypt quotes and messages as pasteable BRUXEON blocks."""

    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color=CARD, corner_radius=18)
        self.app = app
        self.columnconfigure(0, weight=1)
        accent = ("#2EE6A6", "#5FF2C0")

        section_title(self, "Quotes and messages", accent[0]).grid(
            row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 2)
        )
        ctk.CTkLabel(
            self,
            text="Encrypt a quote, note or message into text you can paste anywhere.",
            text_color=DIM,
            anchor="w",
            font=_font(13),
        ).grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))

        ctk.CTkLabel(self, text="Your text", anchor="w", font=_font(13)).grid(
            row=2, column=0, sticky="ew", padx=PAD
        )
        self.plain = ctk.CTkTextbox(self, height=110, corner_radius=10, fg_color=BG, font=_font(14))
        self.plain.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(2, 8))
        self.pw = SecretEntry(self, "Password")
        self.pw.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.pw2 = SecretEntry(self, "Confirm password")
        self.pw2.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        self.encrypt_btn = action_button(self, "Encrypt text", accent, self._encrypt)
        self.encrypt_btn.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(0, 8))

        ctk.CTkLabel(self, text="Encrypted block", anchor="w", font=_font(13)).grid(
            row=7, column=0, sticky="ew", padx=PAD
        )
        self.cipher_out = ctk.CTkTextbox(
            self, height=110, corner_radius=10, fg_color=BG, font=_font(12)
        )
        self.cipher_out.grid(row=8, column=0, sticky="ew", padx=PAD, pady=(2, 4))
        ctk.CTkButton(
            self,
            text="Copy block",
            height=34,
            corner_radius=10,
            fg_color=CARD_HI,
            hover_color=CARD_HOVER,
            command=lambda: self._copy(self.cipher_out),
        ).grid(row=9, column=0, sticky="e", padx=PAD, pady=(0, PAD))

        section_title(self, "Open a message", accent[0]).grid(
            row=10, column=0, sticky="ew", padx=PAD, pady=(PAD, 2)
        )
        self.armor_in = ctk.CTkTextbox(
            self, height=110, corner_radius=10, fg_color=BG, font=_font(12)
        )
        self.armor_in.grid(row=11, column=0, sticky="ew", padx=PAD, pady=(2, 8))
        self.open_pw = SecretEntry(self, "Password")
        self.open_pw.grid(row=12, column=0, sticky="ew", padx=PAD, pady=(0, 8))
        action_button(self, "Decrypt text", accent, self._decrypt).grid(
            row=13, column=0, sticky="ew", padx=PAD, pady=(0, 8)
        )
        ctk.CTkLabel(self, text="Plain text", anchor="w", font=_font(13)).grid(
            row=14, column=0, sticky="ew", padx=PAD
        )
        self.plain_out = ctk.CTkTextbox(
            self, height=110, corner_radius=10, fg_color=BG, font=_font(14)
        )
        self.plain_out.grid(row=15, column=0, sticky="ew", padx=PAD, pady=(2, 4))
        ctk.CTkButton(
            self,
            text="Copy text",
            height=34,
            corner_radius=10,
            fg_color=CARD_HI,
            hover_color=CARD_HOVER,
            command=lambda: self._copy(self.plain_out),
        ).grid(row=16, column=0, sticky="e", padx=PAD, pady=(0, PAD))

    def _copy(self, box: ctk.CTkTextbox) -> None:
        text = box.get("1.0", "end").strip()
        if text:
            self.app.clipboard_clear()
            self.app.clipboard_append(text)
            self.app.status.configure(text="Copied to clipboard", text_color=LIME)

    def _encrypt(self) -> None:
        text = self.plain.get("1.0", "end").strip("\n")
        password, again = self.pw.get(), self.pw2.get()
        if not text:
            return self.app.warn("Type or paste the text to encrypt.")
        if not password:
            return self.app.warn("Enter a password.")
        if password != again:
            return self.app.warn("The two passwords do not match.")
        try:
            block = encrypt_text(text, password=password, kdf=DEFAULT_KDF)
        except BruxeonError as e:
            return self.app.warn(str(e))
        self.cipher_out.delete("1.0", "end")
        self.cipher_out.insert("1.0", block)
        self.pw.clear()
        self.pw2.clear()
        self.app.status.configure(text="Text encrypted", text_color=LIME)

    def _decrypt(self) -> None:
        block = self.armor_in.get("1.0", "end")
        password = self.open_pw.get()
        if not block.strip():
            return self.app.warn("Paste an encrypted BRUXEON block.")
        if not password:
            return self.app.warn("Enter the password.")
        try:
            text = decrypt_text(block, password=password)
        except BruxeonError as e:
            return self.app.warn(str(e))
        self.plain_out.delete("1.0", "end")
        self.plain_out.insert("1.0", text)
        self.open_pw.clear()
        self.app.status.configure(text="Text decrypted", text_color=LIME)


# ------------------------------------------------------------------- first-run tour
TOUR_STEPS: tuple[tuple[str, str, str], ...] = (
    (
        "Welcome to BRUXEON",
        (
            "Encrypt any file or folder (photos, videos, PDFs, audio, anything) with modern "
            "cryptography.\n\nCreated by Veda Nishanth."
        ),
        CYAN,
    ),
    (
        "Encrypt",
        (
            "Pick files or folders, type a password (and an optional keyfile), then click Encrypt.\n\n"
            "The result gets the .bxn extension. Use a long passphrase: four or more random words."
        ),
        VIOLET,
    ),
    (
        "Decrypt",
        (
            "Pick a .bxn file. BRUXEON reads its header and tells you what it needs: a password, "
            "a keyfile or your private key.\n\nThe original name comes back automatically. Nothing "
            "is written unless the whole file checks out."
        ),
        CYAN,
    ),
    (
        "Keys (post-quantum)",
        (
            "Generate a key pair. Share the .pub file; keep the .key file secret. Anyone can "
            "encrypt to you, and only you can open it. Uses X25519 + ML-KEM-768."
        ),
        MAGENTA,
    ),
    (
        "Safety first",
        (
            "If you lose a password or private key, the data is gone for good. There is no backdoor.\n\n"
            "'Securely delete original' is best-effort on SSDs and synced folders."
        ),
        ORANGE,
    ),
    (
        "You're all set",
        "Replay this tour any time with the Replay tour button at the bottom.\n\nHappy locking!",
        LIME,
    ),
)


class TourWindow(ctk.CTkToplevel):
    """Modal, fading step-by-step tour. Closing it (any way) marks the tour as seen."""

    def __init__(self, master: App) -> None:
        super().__init__(master)
        self.title("BRUXEON tour")
        self.geometry("560x420")
        self.resizable(False, False)
        self.configure(fg_color=CARD)
        self.transient(master)
        self._index = 0
        self._closed = False
        self.attributes("-alpha", 0.0)

        self.accent_bar = ctk.CTkFrame(self, height=6, corner_radius=0, fg_color=CYAN)
        self.accent_bar.pack(fill="x")
        self.step_label = ctk.CTkLabel(self, text="", text_color=DIM, font=_font(12))
        self.step_label.pack(anchor="w", padx=30, pady=(22, 0))
        self.title_label = ctk.CTkLabel(self, text="", font=_font(26, "bold"), anchor="w")
        self.title_label.pack(fill="x", padx=30, pady=(4, 10))
        self.body = ctk.CTkLabel(
            self,
            text_color="#E6E9F5",
            text="",
            justify="left",
            anchor="nw",
            wraplength=480,
            font=_font(15),
        )
        self.body.pack(fill="both", expand=True, padx=30)
        self.dots = ctk.CTkLabel(self, text="", font=_font(20))
        self.dots.pack(pady=(8, 8))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=30, pady=(0, 24))
        ctk.CTkButton(
            row,
            text="Skip",
            width=96,
            height=40,
            corner_radius=12,
            fg_color="transparent",
            border_width=1,
            border_color=DIM,
            text_color=DIM,
            hover_color=CARD_HI,
            command=self._close,
        ).pack(side="left")
        self.next_btn = ctk.CTkButton(
            row,
            text="Next",
            width=130,
            height=40,
            corner_radius=12,
            text_color=INK,
            font=_font(15, "bold"),
            command=self._next,
        )
        self.next_btn.pack(side="right")
        self.back_btn = ctk.CTkButton(
            row,
            text="Back",
            width=96,
            height=40,
            corner_radius=12,
            fg_color=CARD_HI,
            hover_color=CARD_HOVER,
            command=self._back,
        )
        self.back_btn.pack(side="right", padx=10)

        self.protocol("WM_DELETE_WINDOW", self._close)
        self._show(0)
        self._fade(0.0)
        self.after(120, self._grab)

    def _grab(self) -> None:
        try:
            self.grab_set()
        except tk.TclError:
            pass  # not viewable yet on some platforms; the tour still works without it

    def _fade(self, alpha: float) -> None:
        if self._closed:
            return
        try:
            self.attributes("-alpha", min(alpha, 1.0))
        except tk.TclError:
            return
        if alpha < 1.0:
            self.after(18, lambda: self._fade(alpha + 0.09))

    def _show(self, index: int) -> None:
        title, body, color = TOUR_STEPS[index]
        last = index == len(TOUR_STEPS) - 1
        self.step_label.configure(text=f"Step {index + 1} of {len(TOUR_STEPS)}")
        self.title_label.configure(text=title, text_color=color)
        self.body.configure(text=body)
        self.accent_bar.configure(fg_color=color)
        self.dots.configure(
            text="   ".join("●" if j == index else "○" for j in range(len(TOUR_STEPS))),
            text_color=color,
        )
        self.back_btn.configure(state="disabled" if index == 0 else "normal")
        self.next_btn.configure(
            text="Finish" if last else "Next", fg_color=color, hover_color=color
        )

    def _next(self) -> None:
        if self._index >= len(TOUR_STEPS) - 1:
            return self._close()
        self._index += 1
        self._show(self._index)

    def _back(self) -> None:
        if self._index > 0:
            self._index -= 1
            self._show(self._index)

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        mark_tour_seen()
        self.destroy()


# ---------------------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(f"BRUXEON {__version__}")
        self.geometry("840x800")
        self.minsize(700, 660)
        self.configure(fg_color=BG)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._events: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._busy = False
        self._first_progress = False
        self._pulse = 0.0
        self._on_success: Callable[[], None] | None = None
        self._tour: TourWindow | None = None

        self.header = AnimatedHeader(self)
        self.header.grid(row=0, column=0, sticky="ew")

        self.tabs = ctk.CTkTabview(
            self,
            corner_radius=18,
            fg_color=BG,
            segmented_button_selected_color=VIOLET,
            segmented_button_selected_hover_color="#9575FF",
            segmented_button_unselected_color=CARD_HI,
            segmented_button_unselected_hover_color=CARD_HOVER,
            segmented_button_fg_color=CARD,
            text_color="#FFFFFF",
        )
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=PAD, pady=(PAD, 0))
        for name in ("Encrypt", "Decrypt", "Keys", "Text"):
            tab = self.tabs.add(name)
            tab.columnconfigure(0, weight=1)
            tab.rowconfigure(0, weight=1)
        self.encrypt_tab = EncryptTab(self.tabs.tab("Encrypt"), self)
        self.decrypt_tab = DecryptTab(self.tabs.tab("Decrypt"), self)
        self.keys_tab = KeysTab(self.tabs.tab("Keys"), self)
        self.text_tab = TextTab(self.tabs.tab("Text"), self)
        for t in (self.encrypt_tab, self.decrypt_tab, self.keys_tab, self.text_tab):
            t.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

        panel = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18)
        panel.grid(row=2, column=0, sticky="ew", padx=PAD, pady=PAD)
        panel.columnconfigure(0, weight=1)
        self.bar = ctk.CTkProgressBar(
            panel, height=12, corner_radius=6, progress_color=CYAN, fg_color=CARD_HI
        )
        self.bar.set(0)
        self.bar.grid(row=0, column=0, sticky="ew", padx=(PAD, 10), pady=(PAD, 6))
        self.cancel_btn = ctk.CTkButton(
            panel,
            text="Cancel",
            width=96,
            height=30,
            corner_radius=10,
            fg_color=ORANGE,
            hover_color="#FFB84D",
            text_color=INK,
            font=_font(13, "bold"),
            state="disabled",
            command=self._cancel.set,
        )
        self.cancel_btn.grid(row=0, column=1, padx=(0, PAD), pady=(PAD, 6))
        self.status = ctk.CTkLabel(
            panel, text="Ready", anchor="w", text_color=LIME, font=_font(14, "bold")
        )
        self.status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=PAD)
        self.log = ctk.CTkTextbox(
            panel, height=110, corner_radius=10, fg_color=BG, state="disabled", font=_font(12)
        )
        self.log.grid(row=2, column=0, columnspan=2, sticky="ew", padx=PAD, pady=(6, PAD))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        footer.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            footer,
            text=f"BRUXEON v{__version__}  -  created by {__author__}",
            text_color=DIM,
            font=_font(12),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            footer,
            text="Replay tour",
            width=120,
            height=30,
            corner_radius=10,
            fg_color=CARD_HI,
            hover_color=CARD_HOVER,
            font=_font(13, "bold"),
            command=self.open_tour,
        ).grid(row=0, column=1)

        self.after(50, self._poll)
        self.after(900, self._first_run_tour)

    # ---- tour
    def _first_run_tour(self) -> None:
        if os.environ.get("BRUXEON_NO_TOUR") or tour_seen():
            return
        self.open_tour()

    def open_tour(self) -> None:
        if self._tour is not None and self._tour.winfo_exists():
            self._tour.focus()
            return
        self._tour = TourWindow(self)

    # ---- helpers usable from the main thread
    def warn(self, message: str) -> None:
        self.status.configure(text=message, text_color=ORANGE)
        messagebox.showwarning("BRUXEON", message)
        self.status.configure(text_color=LIME)

    def append_log(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.cancel_btn.configure(state="normal" if busy else "disabled")
        for tab in (self.encrypt_tab, self.decrypt_tab):
            tab.button.configure(state="disabled" if busy else "normal")

    # ---- background jobs
    def start_job(
        self, job: Callable[[JobIO], None], on_success: Callable[[], None] | None = None
    ) -> None:
        if self._busy:
            return
        self._cancel.clear()
        self._set_busy(True)
        self._first_progress = False
        self._on_success = on_success
        self.bar.configure(mode="indeterminate")
        self.bar.start()
        self.status.configure(text="Working...", text_color=CYAN)

        io = JobIO(
            progress=lambda done, total: self._events.put(("progress", done, total)),
            cancel=self._cancel,
            status=lambda text: self._events.put(("status", text)),
            log=lambda text: self._events.put(("log", text)),
        )

        def target() -> None:
            try:
                job(io)
                self._events.put(("finished", None))
            except Cancelled:
                self._events.put(("finished", "Cancelled"))
            except BruxeonError as e:
                self._events.put(("log", f"[failed] {e}"))
                self._events.put(("finished", "Failed"))
            except Exception as e:  # noqa: BLE001 - keep the UI alive on unexpected bugs
                self._events.put(("log", f"[failed] unexpected error: {e!r}"))
                self._events.put(("finished", "Failed"))

        threading.Thread(target=target, daemon=True).start()

    def _poll(self) -> None:
        try:
            while True:
                kind, *args = self._events.get_nowait()
                if kind == "progress":
                    done, total = args
                    if not self._first_progress:
                        self._first_progress = True
                        self.bar.stop()
                        self.bar.configure(mode="determinate")
                    self.bar.set(done / total if total else 0)
                elif kind == "status":
                    self.status.configure(text=args[0], text_color=CYAN)
                elif kind == "log":
                    self.append_log(args[0])
                elif kind == "finished":
                    self.bar.stop()
                    self.bar.configure(mode="determinate")
                    self.bar.set(1 if args[0] is None else 0)
                    if args[0]:
                        self.status.configure(text=args[0], text_color=ORANGE)
                    else:
                        self.status.configure(text="Finished", text_color=LIME)
                        if self._on_success:
                            self._on_success()
                    self._set_busy(False)
        except queue.Empty:
            pass
        if self._busy:
            # cycle the progress colour through the brand gradient while working
            self._pulse = (self._pulse + 0.02) % 1.0
            self.bar.configure(progress_color=gradient(self._pulse, GRADIENT))
        self.after(50, self._poll)


def main() -> None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    App().mainloop()


if __name__ == "__main__":
    main()
