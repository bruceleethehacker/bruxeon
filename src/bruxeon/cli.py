"""Command-line interface: ``bruxeon encrypt | decrypt | keygen | fingerprint | info | gui``.

Secrets are never accepted as command-line arguments (they would leak into shell
history and the process list). Passwords are prompted for, or read from stdin.
"""

import functools
import getpass
import os
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Table

from . import __author__, __version__
from .banner import show_banner
from .core import (
    CIPHER_IDS,
    EXTENSION,
    BruxeonError,
    KdfParams,
    UsageError,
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

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help=f"BRUXEON {__version__} by {__author__}: encrypt and decrypt any file or folder. "
    "Argon2id + AES-256-GCM / ChaCha20-Poly1305, with optional hybrid post-quantum keys.",
)
console = Console()
err = Console(stderr=True)

CipherChoice = Annotated[
    str,
    typer.Option("--cipher", help=f"One of: {', '.join(CIPHER_IDS)}."),
]


def _handle_errors(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except UsageError as e:
            err.print(f"[red]error:[/red] {e}")
            raise typer.Exit(2) from None
        except BruxeonError as e:
            err.print(f"[red]error:[/red] {e}")
            raise typer.Exit(1) from None
        except KeyboardInterrupt:
            err.print("[yellow]Interrupted.[/yellow]")
            raise typer.Exit(130) from None

    return wrapper


def _version_callback(value: bool):
    if value:
        console.print(f"bruxeon {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool, typer.Option("--version", callback=_version_callback, is_eager=True)
    ] = False,
):
    pass


# -------------------------------------------------------------------- helpers
def _read_secret(prompt: str, *, confirm: bool, from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    secret = getpass.getpass(f"{prompt}: ")
    if confirm and getpass.getpass("Confirm: ") != secret:
        raise UsageError("The two entries do not match.")
    return secret


def _progress_bar() -> Progress:
    return Progress(
        TextColumn("[bold]{task.description}"),
        BarColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        console=console,
        transient=True,
    )


def _kdf(memory_mib: int) -> KdfParams:
    return KdfParams(iterations=3, lanes=4, memory_kib=memory_mib * 1024)


# -------------------------------------------------------------------- encrypt
@app.command()
@_handle_errors
def encrypt(
    paths: Annotated[list[Path], typer.Argument(help="Files or folders to encrypt.")],
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Output file (only with a single input)."),
    ] = None,
    keyfile: Annotated[
        Path | None,
        typer.Option(
            "--keyfile",
            "-k",
            help="Also require this file (second factor).",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    recipient: Annotated[
        Path | None,
        typer.Option(
            "--recipient",
            "-r",
            help="Recipient's .pub file (public-key mode).",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    keyfile_only: Annotated[
        bool, typer.Option("--keyfile-only", help="Use the keyfile with no password.")
    ] = False,
    password_stdin: Annotated[
        bool, typer.Option("--password-stdin", help="Read the password from stdin.")
    ] = False,
    cipher: CipherChoice = "aes-256-gcm",
    kdf_memory_mib: Annotated[
        int, typer.Option("--kdf-memory-mib", help="Argon2id memory cost in MiB.", min=8)
    ] = 256,
    shred: Annotated[
        bool,
        typer.Option(
            "--shred", help="After a verified encryption, overwrite and delete the original."
        ),
    ] = False,
    verify: Annotated[
        bool, typer.Option("--verify", help="Re-read and authenticate the output before finishing.")
    ] = False,
    force: Annotated[bool, typer.Option("--force", help="Overwrite existing output.")] = False,
):
    """Encrypt files or folders (output: NAME.bxn)."""
    if output is not None and len(paths) != 1:
        raise UsageError("--output can only be used with a single input.")
    if keyfile_only and keyfile is None:
        raise UsageError("--keyfile-only needs --keyfile.")
    if recipient and (keyfile or keyfile_only or password_stdin):
        raise UsageError("Public-key mode (-r) does not use passwords or keyfiles.")

    password = None
    pub = None
    if recipient:
        pub = load_public(recipient)
        console.print(f"Encrypting to key [bold]{pub.fingerprint()}[/bold]")
    elif not keyfile_only:
        password = _read_secret("Password", confirm=not password_stdin, from_stdin=password_stdin)
        if not password:
            raise UsageError("Password cannot be empty.")
        if len(password) < 12:
            err.print(
                "[yellow]warning:[/yellow] short password; 12+ characters or a passphrase is safer."
            )

    for path in paths:
        with _progress_bar() as bar:
            task = bar.add_task(path.name, total=None)

            def on_progress(done: int, total: int, _t=task, _b=bar):
                _b.update(_t, completed=done, total=total or None)

            out = encrypt_path(
                path,
                output,
                password=password,
                keyfile=keyfile,
                recipient=pub,
                cipher=cipher,
                kdf=_kdf(kdf_memory_mib),
                force=force,
                verify=verify or shred,
                progress=on_progress,
            )
        console.print(f"[green]ok[/green] {path} -> {out}")
        if shred:
            shred_path(path)
            console.print(f"[green]ok[/green] original shredded: {path}")
            err.print(
                "[dim]note: shredding is best-effort on SSDs, journaling/CoW filesystems, "
                "snapshots and synced folders.[/dim]"
            )


# -------------------------------------------------------------------- decrypt
@app.command()
@_handle_errors
def decrypt(
    paths: Annotated[list[Path], typer.Argument(help=f"{EXTENSION} files to decrypt.")],
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Output file or folder (single input only)."),
    ] = None,
    keyfile: Annotated[
        Path | None,
        typer.Option(
            "--keyfile",
            "-k",
            help="Keyfile used at encryption time.",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    identity: Annotated[
        Path | None,
        typer.Option(
            "--identity",
            "-i",
            help="Your private .key file (public-key mode).",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    password_stdin: Annotated[
        bool, typer.Option("--password-stdin", help="Read the password/passphrase from stdin.")
    ] = False,
    force: Annotated[bool, typer.Option("--force", help="Overwrite existing output.")] = False,
):
    """Decrypt files or folders. The original name is restored from the encrypted metadata."""
    if output is not None and len(paths) != 1:
        raise UsageError("--output can only be used with a single input.")

    infos = [read_info(p) for p in paths]
    password = None
    private = None
    if any(i["mode"] == "password" and i["needs_password"] for i in infos):
        password = _read_secret("Password", confirm=False, from_stdin=password_stdin)
    if any(i["mode"] == "public-key" for i in infos):
        if identity is None:
            raise UsageError(
                "This file is encrypted to a public key; pass your private key with -i."
            )
        phrase = _read_secret("Private key passphrase", confirm=False, from_stdin=password_stdin)
        private = load_private(identity, phrase)

    for path in paths:
        with _progress_bar() as bar:
            task = bar.add_task(path.name, total=None)

            def on_progress(done: int, total: int, _t=task, _b=bar):
                _b.update(_t, completed=done, total=total or None)

            out = decrypt_path(
                path,
                output,
                password=password,
                keyfile=keyfile,
                identity=private,
                force=force,
                progress=on_progress,
            )
        console.print(f"[green]ok[/green] {path} -> {out}")


# --------------------------------------------------------------------- keygen
@app.command()
@_handle_errors
def keygen(
    name: Annotated[Path, typer.Argument(help="Base name: creates NAME.pub and NAME.key.")],
    passphrase_stdin: Annotated[
        bool, typer.Option("--passphrase-stdin", help="Read the passphrase from stdin.")
    ] = False,
    kdf_memory_mib: Annotated[
        int, typer.Option("--kdf-memory-mib", help="Argon2id memory cost in MiB.", min=8)
    ] = 256,
    force: Annotated[bool, typer.Option("--force", help="Overwrite existing key files.")] = False,
):
    """Create a hybrid post-quantum key pair (X25519 + ML-KEM-768)."""
    pub_path = name.with_name(name.name + ".pub")
    key_path = name.with_name(name.name + ".key")
    if not force:
        for p in (pub_path, key_path):
            if p.exists():
                raise UsageError(f"{p} already exists (use --force to overwrite).")
    phrase = _read_secret(
        "Passphrase to protect the private key",
        confirm=not passphrase_stdin,
        from_stdin=passphrase_stdin,
    )
    if not phrase:
        raise UsageError("Passphrase cannot be empty.")
    priv = generate_keypair()
    save_private(key_path, priv, phrase, kdf=_kdf(kdf_memory_mib), force=force)
    save_public(pub_path, priv.public(), force=force)
    console.print(f"[green]ok[/green] public key : {pub_path}   (share this)")
    console.print(f"[green]ok[/green] private key: {key_path}   (keep secret, back it up)")
    console.print(f"Fingerprint: [bold]{priv.public().fingerprint()}[/bold]")
    err.print(
        "[dim]Lose the private key or its passphrase and files encrypted to it are unrecoverable.[/dim]"
    )


@app.command()
@_handle_errors
def fingerprint(
    public_key: Annotated[Path, typer.Argument(help="A .pub file.", exists=True, dir_okay=False)],
):
    """Show a public key's fingerprint (compare it with the owner over a trusted channel)."""
    console.print(load_public(public_key).fingerprint())


# ----------------------------------------------------------------------- info
@app.command()
@_handle_errors
def info(file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)]):
    """Show how a file was encrypted (reads the public header only; no secrets needed)."""
    data = read_info(file)
    table = Table(show_header=False, box=None)
    for key, value in data.items():
        table.add_row(key.replace("_", " "), str(value))
    console.print(table)


# ------------------------------------------------------------------------ text
text_app = typer.Typer(
    no_args_is_help=True,
    help="Encrypt and decrypt quotes, notes and messages as pasteable BRUXEON blocks.",
)
app.add_typer(text_app, name="text")


def _read_input(file: Path | None) -> str:
    if file is not None:
        return file.read_text(encoding="utf-8")
    if sys.stdin.isatty():
        err.print(
            "[dim]Type or paste your text, then press Ctrl-D (Ctrl-Z then Enter on Windows).[/dim]"
        )
    return sys.stdin.read()


@text_app.command("encrypt")
@_handle_errors
def text_encrypt(
    file: Annotated[
        Path | None,
        typer.Option(
            "--file",
            "-f",
            help="Read the text from a file instead of stdin.",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    keyfile: Annotated[
        Path | None,
        typer.Option(
            "--keyfile",
            "-k",
            help="Also require this keyfile.",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    recipient: Annotated[
        Path | None,
        typer.Option(
            "--recipient",
            "-r",
            help="Recipient's .pub file (public-key mode).",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    password_stdin: Annotated[
        bool, typer.Option("--password-stdin", help="Read the password from stdin (needs --file).")
    ] = False,
    cipher: CipherChoice = "aes-256-gcm",
    kdf_memory_mib: Annotated[
        int, typer.Option("--kdf-memory-mib", help="Argon2id memory cost in MiB.", min=8)
    ] = 256,
):
    """Encrypt text from stdin (or --file) and print a BRUXEON message block."""
    if password_stdin and file is None:
        raise UsageError("--password-stdin needs --file, because stdin carries the text.")
    text = _read_input(file)
    if recipient is not None:
        pub = load_public(recipient)
        armored = encrypt_text(text, recipient=pub, cipher=cipher, kdf=_kdf(kdf_memory_mib))
        err.print(f"[dim]Encrypted to key {pub.fingerprint()}[/dim]")
    else:
        password = _read_secret("Password", confirm=not password_stdin, from_stdin=password_stdin)
        if not password and keyfile is None:
            raise UsageError("Password cannot be empty.")
        armored = encrypt_text(
            text,
            password=password or None,
            keyfile=keyfile,
            cipher=cipher,
            kdf=_kdf(kdf_memory_mib),
        )
    sys.stdout.write(armored)


@text_app.command("decrypt")
@_handle_errors
def text_decrypt(
    file: Annotated[
        Path | None,
        typer.Option(
            "--file",
            "-f",
            help="Read the message from a file instead of stdin.",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    keyfile: Annotated[
        Path | None,
        typer.Option(
            "--keyfile",
            "-k",
            help="Keyfile used at encryption time.",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    identity: Annotated[
        Path | None,
        typer.Option(
            "--identity",
            "-i",
            help="Your private .key file (public-key mode).",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    password_stdin: Annotated[
        bool, typer.Option("--password-stdin", help="Read the password from stdin (needs --file).")
    ] = False,
):
    """Decrypt a BRUXEON message block from stdin (or --file) and print the text."""
    if password_stdin and file is None:
        raise UsageError("--password-stdin needs --file, because stdin carries the message.")
    armored = _read_input(file)
    private = None
    if identity is not None:
        phrase = _read_secret("Private key passphrase", confirm=False, from_stdin=password_stdin)
        private = load_private(identity, phrase)
    password = None
    if private is None:
        password = _read_secret("Password", confirm=False, from_stdin=password_stdin)
    text = decrypt_text(armored, password=password or None, keyfile=keyfile, identity=private)
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


# ------------------------------------------------------------------------ gui
@app.command()
def gui():
    """Open the graphical interface."""
    try:
        from .gui import main as gui_main
    except ImportError:
        err.print('[red]error:[/red] the GUI needs extra packages: pip install "bruxeon\\[gui]"')
        raise typer.Exit(1) from None
    gui_main()


def main() -> None:
    argv = sys.argv[1:]
    if "--no-banner" in argv:
        argv.remove("--no-banner")
        os.environ["BRUXEON_NO_BANNER"] = "1"
    if "--version" not in argv:
        show_banner()
    app(args=argv, prog_name="bruxeon")


if __name__ == "__main__":
    main()
