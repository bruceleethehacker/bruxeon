"""Desktop GUI (customtkinter). All crypto runs in a worker thread via ``vaultx.core``.

Install with ``pip install "vaultx[gui]"`` and start with ``vaultx-gui`` or ``vaultx gui``.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import __version__
from .core import (
    CIPHER_IDS,
    EXTENSION,
    Cancelled,
    VaultxError,
    decrypt_path,
    encrypt_path,
    generate_keypair,
    load_private,
    load_public,
    read_info,
    save_private,
    save_public,
    shred_path,
)

PAD = 10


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
            io.log(f"(cancelled): {item.name}")
            raise
        except VaultxError as e:
            io.log(f"[failed] {item.name}: {e}")
            failed += 1
    io.status(f"Done: {ok} succeeded" + (f", {failed} failed" if failed else ""))


# ---------------------------------------------------------------------- widgets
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
        ctk.CTkLabel(self, text=label, anchor="w").grid(row=0, column=0, columnspan=3, sticky="w")
        self.entry = ctk.CTkEntry(self)
        self.entry.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        col = 1
        if files:
            ctk.CTkButton(
                self, text="Files…" if multiple else "Browse…", width=80, command=self._pick_files
            ).grid(row=1, column=col, padx=(0, 6))
            col += 1
        if folder:
            ctk.CTkButton(self, text="Folder…", width=80, command=self._pick_folder).grid(
                row=1, column=col
            )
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
        ctk.CTkLabel(self, text=label, anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")
        self.entry = ctk.CTkEntry(self, show="•")
        self.entry.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        self._show = ctk.CTkCheckBox(self, text="Show", width=60, command=self._toggle)
        self._show.grid(row=1, column=1)

    def _toggle(self) -> None:
        self.entry.configure(show="" if self._show.get() else "•")

    def get(self) -> str:
        return self.entry.get()

    def clear(self) -> None:
        self.entry.delete(0, "end")


# ------------------------------------------------------------------------- tabs
class EncryptTab(ctk.CTkScrollableFrame):
    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.columnconfigure(0, weight=1)

        self.src = PathPicker(
            self, "Files or folder to encrypt", files=True, folder=True, multiple=True
        )
        self.src.grid(row=0, column=0, sticky="ew", pady=(0, PAD))

        self.method = ctk.CTkSegmentedButton(
            self, values=["Password", "Public key"], command=self._on_method
        )
        self.method.set("Password")
        self.method.grid(row=1, column=0, sticky="w", pady=(0, PAD))

        # --- password panel
        self.pw_panel = ctk.CTkFrame(self, fg_color="transparent")
        self.pw_panel.columnconfigure(0, weight=1)
        self.pw = SecretEntry(self.pw_panel, "Password")
        self.pw.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.pw2 = SecretEntry(self.pw_panel, "Confirm password")
        self.pw2.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.keyfile = PathPicker(self.pw_panel, "Keyfile as second factor (optional)", files=True)
        self.keyfile.grid(row=2, column=0, sticky="ew")
        self.pw_panel.grid(row=2, column=0, sticky="ew")

        # --- public-key panel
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
        self.fp_label = ctk.CTkLabel(self.key_panel, text="", anchor="w")
        self.fp_label.grid(row=1, column=0, sticky="w", pady=(4, 0))

        # --- options
        opts = ctk.CTkFrame(self, fg_color="transparent")
        opts.grid(row=3, column=0, sticky="ew", pady=(PAD, 0))
        ctk.CTkLabel(opts, text="Cipher").grid(row=0, column=0, padx=(0, 6))
        self.cipher = ctk.CTkOptionMenu(opts, values=list(CIPHER_IDS), width=190)
        self.cipher.grid(row=0, column=1, padx=(0, PAD))
        self.verify = ctk.CTkCheckBox(opts, text="Verify result")
        self.verify.grid(row=0, column=2, padx=(0, PAD))
        self.shred = ctk.CTkCheckBox(opts, text="Securely delete original")
        self.shred.grid(row=0, column=3)

        self.button = ctk.CTkButton(self, text="Encrypt", height=36, command=self._go)
        self.button.grid(row=4, column=0, sticky="ew", pady=(PAD, 0))

    def _on_method(self, value: str) -> None:
        if value == "Password":
            self.key_panel.grid_remove()
            self.pw_panel.grid(row=2, column=0, sticky="ew")
        else:
            self.pw_panel.grid_remove()
            self.key_panel.grid(row=2, column=0, sticky="ew")

    def _show_fp(self) -> None:
        p = self.recipient.get_path()
        if not p:
            self.fp_label.configure(text="")
            return
        try:
            self.fp_label.configure(text=f"Fingerprint: {load_public(p).fingerprint()}")
        except (VaultxError, OSError) as e:
            self.fp_label.configure(text=f"Warning: {e}")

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
            except (VaultxError, OSError) as e:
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
                    "Short password", "This password is shorter than 12 characters.\nUse it anyway?"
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


class DecryptTab(ctk.CTkScrollableFrame):
    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.columnconfigure(0, weight=1)

        self.src = PathPicker(
            self,
            f"Encrypted file(s) ({EXTENSION})",
            files=True,
            multiple=True,
            filetypes=[("vaultx files", f"*{EXTENSION}"), ("All files", "*.*")],
            on_change=self._inspect,
        )
        self.src.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.hint = ctk.CTkLabel(self, text="", anchor="w", justify="left")
        self.hint.grid(row=1, column=0, sticky="w", pady=(0, PAD))

        self.pw = SecretEntry(self, "Password (if the file needs one)")
        self.pw.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        self.keyfile = PathPicker(self, "Keyfile (if the file needs one)", files=True)
        self.keyfile.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        self.identity = PathPicker(
            self,
            "Your private key (.key) for public-key files",
            files=True,
            filetypes=[("Private key", "*.key"), ("All files", "*.*")],
        )
        self.identity.grid(row=4, column=0, sticky="ew", pady=(0, 6))
        self.phrase = SecretEntry(self, "Private key passphrase")
        self.phrase.grid(row=5, column=0, sticky="ew", pady=(0, 6))
        self.outdir = PathPicker(
            self, "Output folder (optional; default: next to the file)", folder=True
        )
        self.outdir.grid(row=6, column=0, sticky="ew")

        self.button = ctk.CTkButton(self, text="Decrypt", height=36, command=self._go)
        self.button.grid(row=7, column=0, sticky="ew", pady=(PAD, 0))

    def _inspect(self) -> None:
        paths = self.src.get_paths()
        if len(paths) != 1:
            self.hint.configure(text="")
            return
        try:
            info = read_info(paths[0])
        except (VaultxError, OSError) as e:
            self.hint.configure(text=f"Warning: {e}")
            return
        if info["mode"] == "password":
            needs = [
                n
                for n, f in (
                    ("a password", info["needs_password"]),
                    ("the keyfile", info["needs_keyfile"]),
                )
                if f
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
                except VaultxError as e:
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


class KeysTab(ctk.CTkScrollableFrame):
    def __init__(self, master, app: App) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self,
            anchor="w",
            justify="left",
            wraplength=620,
            text="Create a hybrid post-quantum key pair (X25519 + ML-KEM-768). Share the .pub file; "
            "keep the .key file secret and back it up. Files encrypted to your public key can "
            "only be opened with the private key and its passphrase.",
        ).grid(row=0, column=0, sticky="w", pady=(0, PAD))
        self.pw = SecretEntry(self, "Passphrase to protect the private key")
        self.pw.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.pw2 = SecretEntry(self, "Confirm passphrase")
        self.pw2.grid(row=2, column=0, sticky="ew", pady=(0, PAD))
        ctk.CTkButton(self, text="Generate key pair…", height=36, command=self._generate).grid(
            row=3, column=0, sticky="ew"
        )
        ctk.CTkButton(
            self,
            text="Show fingerprint of a public key…",
            height=32,
            fg_color="transparent",
            border_width=1,
            command=self._fingerprint,
        ).grid(row=4, column=0, sticky="ew", pady=(6, 0))

    def _generate(self) -> None:
        phrase = self.pw.get()
        if not phrase:
            return self.app.warn("Enter a passphrase to protect the private key.")
        if phrase != self.pw2.get():
            return self.app.warn("The two passphrases do not match.")
        chosen = filedialog.asksaveasfilename(
            title="Name for the new key pair (creates NAME.pub and NAME.key)",
            initialfile="my-vaultx-key",
        )
        if not chosen:
            return
        base = Path(chosen)
        pub_path, key_path = base.with_name(base.name + ".pub"), base.with_name(base.name + ".key")
        for p in (pub_path, key_path):
            if p.exists():
                return self.app.warn(f"{p.name} already exists; choose another name.")

        def job(io: JobIO) -> None:
            io.status("Generating keys…")
            priv = generate_keypair()
            save_private(key_path, priv, phrase)
            save_public(pub_path, priv.public())
            io.log(f"[ok] public key : {pub_path}")
            io.log(f"[ok] private key: {key_path}  (keep secret, back it up)")
            io.log(f"  fingerprint: {priv.public().fingerprint()}")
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
        except (VaultxError, OSError) as e:
            self.app.warn(str(e))


# -------------------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"vaultx {__version__}")
        self.geometry("760x720")
        self.minsize(640, 560)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self._events: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._busy = False
        self._first_progress = False

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=PAD, pady=(PAD, 0))
        for name in ("Encrypt", "Decrypt", "Keys"):
            tab = self.tabs.add(name)
            tab.columnconfigure(0, weight=1)
            tab.rowconfigure(0, weight=1)
        self.encrypt_tab = EncryptTab(self.tabs.tab("Encrypt"), self)
        self.decrypt_tab = DecryptTab(self.tabs.tab("Decrypt"), self)
        self.keys_tab = KeysTab(self.tabs.tab("Keys"), self)
        for t in (self.encrypt_tab, self.decrypt_tab, self.keys_tab):
            t.grid(row=0, column=0, sticky="nsew", padx=PAD, pady=PAD)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=1, column=0, sticky="ew", padx=PAD, pady=PAD)
        bottom.columnconfigure(0, weight=1)
        self.bar = ctk.CTkProgressBar(bottom)
        self.bar.set(0)
        self.bar.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.cancel_btn = ctk.CTkButton(
            bottom, text="Cancel", width=80, state="disabled", command=self._cancel.set
        )
        self.cancel_btn.grid(row=0, column=1)
        self.status = ctk.CTkLabel(bottom, text="Ready", anchor="w")
        self.status.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 4))
        self.log = ctk.CTkTextbox(bottom, height=100, state="disabled")
        self.log.grid(row=2, column=0, columnspan=2, sticky="ew")

        self.after(50, self._poll)

    # ---- helpers usable from the main thread
    def warn(self, message: str) -> None:
        self.status.configure(text=message)
        messagebox.showwarning("vaultx", message)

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
        self.status.configure(text="Working…")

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
            except VaultxError as e:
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
                    self.status.configure(text=args[0])
                elif kind == "log":
                    self.append_log(args[0])
                elif kind == "finished":
                    self.bar.stop()
                    self.bar.configure(mode="determinate")
                    self.bar.set(1 if args[0] is None else 0)
                    if args[0]:
                        self.status.configure(text=args[0])
                    elif self._on_success:
                        self._on_success()
                    self._set_busy(False)
        except queue.Empty:
            pass
        self.after(50, self._poll)


def main() -> None:
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    App().mainloop()


if __name__ == "__main__":
    main()
