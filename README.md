# vaultx

Encrypt and decrypt **any file or folder** (photos, videos, PDFs, audio, archives, source code, anything) from the
terminal or a desktop window. One engine, two front ends.

- Modern authenticated encryption: **AES-256-GCM** or **ChaCha20-Poly1305**
- Password hardening with **Argon2id** (256 MiB by default) and optional **keyfile** as a second factor
- **Hybrid post-quantum public-key mode**: X25519 + ML-KEM-768 (NIST FIPS 203), so a file stays safe unless
  *both* the classical and the post-quantum algorithm are broken
- Streams in 1 MiB chunks: memory use does not grow with file size (a 400 MB file took ~1.4 s in testing)
- Detects any tampering, truncation or reordering; a wrong password or damaged file leaves **no partial output**
- Original **file name is encrypted** too (restored automatically on decrypt)
- Folders are supported (archived and encrypted as one unit, extracted with path-traversal protection)
- Optional `--verify` and `--shred` (verified encryption, then overwrite and delete the original)

## Install

```bash
# CLI only (recommended: isolated install, adds the `vaultx` command)
pipx install git+https://github.com/<your-username>/vaultx

# CLI + GUI
pipx install "vaultx[gui] @ git+https://github.com/<your-username>/vaultx"
```

Needs Python 3.11+. The GUI uses Tkinter (included with Python on Windows and macOS; on Debian/Ubuntu run
`sudo apt install python3-tk`).

## Command line

```bash
vaultx encrypt holiday.mp4                 # prompts for a password -> holiday.mp4.vx
vaultx decrypt holiday.mp4.vx              # restores holiday.mp4
vaultx encrypt Documents/ -k my.keyfile    # folder, password + keyfile (both required to open)
vaultx encrypt a.pdf b.png c.wav           # several files at once
vaultx info holiday.mp4.vx                 # how it was encrypted (public header only)

# public-key mode (hybrid post-quantum)
vaultx keygen alice                        # creates alice.pub (share) and alice.key (secret)
vaultx encrypt report.pdf -r alice.pub     # anyone with alice.pub can encrypt to Alice
vaultx decrypt report.pdf.vx -i alice.key  # only Alice can decrypt

vaultx encrypt secret.txt --shred          # verify the encrypted copy, then overwrite+delete the original
vaultx gui                                 # open the graphical interface (same as `vaultx-gui`)
```

Useful options: `--cipher chacha20-poly1305`, `--keyfile-only`, `--verify`, `--force`, `-o OUTPUT`,
`--kdf-memory-mib N`. Passwords are never accepted as command-line arguments (they would end up in shell
history); use the prompt or `--password-stdin` for scripts.

## Use as a library

```python
from vaultx.core import encrypt_path, decrypt_path

enc = encrypt_path("photo.jpg", password="correct horse battery staple")
decrypt_path(enc, password="correct horse battery staple")
```

## How it works

| Piece | Choice |
|---|---|
| Password to key | Argon2id (t=3, m=256 MiB, p=4 by default; parameters stored in the file header) |
| Second factor | BLAKE2b digest of a keyfile, mixed into the Argon2id input |
| Bulk encryption | AES-256-GCM (default) or ChaCha20-Poly1305, 1 MiB chunks |
| Chunk integrity | STREAM construction: nonce = random prefix, chunk counter, last-chunk flag |
| Header protection | The exact header bytes are mixed into the key derivation (HKDF-SHA256) |
| Public-key mode | Ephemeral X25519 + ML-KEM-768 encapsulation, secrets combined with HKDF over all public values |
| Private key storage | Argon2id + ChaCha20-Poly1305, file mode 0600 |
| Metadata | File name, type and size are inside the encrypted stream |
| Output safety | Written to a temp file, renamed into place only after full authentication |

All primitives come from the [`cryptography`](https://cryptography.io) library (OpenSSL-backed); vaultx contains
no hand-written ciphers.

### Threat model and limits

Read these before trusting it with something important:

- **Not independently audited.** The design uses standard, well-reviewed building blocks, but the way they are
  assembled here (file format, hybrid key combiner) has not been reviewed by outside cryptographers. The hybrid
  combiner is custom, not a standardized construction such as X-Wing.
- **Your password is the weakest link.** Argon2id slows guessing down; it cannot save a weak password.
  Use a long passphrase or a keyfile.
- **Public-key mode does not authenticate the sender.** Anyone who has your public key can create a file that
  decrypts for you. Signatures (ML-DSA + Ed25519) are on the roadmap.
- **What an attacker can still see:** that it is a vaultx file, the cipher and KDF settings, whether a keyfile
  was used, and the approximate size of the content (not the name or type).
- **`--shred` is best-effort.** Overwriting cannot reach SSD wear-levelling spares, filesystem journals,
  snapshots, backups or cloud-synced copies. Full-disk encryption is the real protection for deleted data.
- **Memory:** Python cannot reliably wipe secrets from RAM after use.
- **Lose the password or private key and the data is gone.** There is no recovery mechanism, by design.
- A decrypted file is created with mode 0600 on POSIX systems.

## File format (v1)

```
"VXF" | version | mode | cipher | chunk_log2 | nonce_prefix(7)       common header, 14 bytes
mode 1 (password): flags | argon2 t | lanes | memory KiB | salt(16)
mode 2 (public key): ephemeral X25519 public key(32) | ML-KEM-768 ciphertext(1088)
u32 length + AEAD(metadata JSON)                                      chunk 0
AEAD(chunk) ... AEAD(last chunk, flagged)                             data chunks, +16-byte tag each
```

## Development

```bash
pip install -e ".[gui,dev]"
ruff check .
pytest                                    # engine + CLI tests (fast Argon2 settings)
VAULTX_GUI_TEST=1 xvfb-run -a pytest      # also drives the real GUI (Linux; needs xvfb)
```

The test suite covers round trips for many sizes and formats, both ciphers, keyfiles, wrong credentials,
bit-flips in every region of a file, truncation, appended data, chunk reordering, hostile archives
(`../` and absolute paths), oversized KDF settings in a forged header, overwrite protection, cancellation and the
post-quantum key mode.

## Roadmap

- Signatures (ML-DSA-65 + Ed25519) to authenticate the sender
- Multiple recipients per file
- Drag-and-drop in the GUI, standalone installers (PyInstaller), shell completions

## License

MIT
