<div align="center">

<img src="assets/banner.svg" alt="BRUXEON: Encrypt anything. Trust nothing." width="900">

**Lock any file or folder away, from the terminal or a colourful desktop app.**
Photos · videos · PDFs · audio · archives · source code. Every format, one tool.

[![Python](https://img.shields.io/badge/python-3.11%2B-7C4DFF?style=for-the-badge&logo=python&logoColor=white)](#-quick-start)
[![License: MIT](https://img.shields.io/badge/license-MIT-00E5FF?style=for-the-badge)](LICENSE)
[![Post-quantum](https://img.shields.io/badge/crypto-post--quantum%20ready-FF2E88?style=for-the-badge)](#-how-it-works)
[![CI](https://img.shields.io/github/actions/workflow/status/bruceleethehacker/bruxeon/ci.yml?branch=main&style=for-the-badge&label=tests&logo=github)](https://github.com/bruceleethehacker/bruxeon/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/bruceleethehacker/bruxeon?style=for-the-badge&color=7C4DFF)](https://github.com/bruceleethehacker/bruxeon/releases/latest)

[**Quick start**](#-quick-start) · [**Command line**](#-command-line) · [**Desktop app**](#-desktop-app) · [**How it works**](#-how-it-works) · [**Security notes**](#-security-notes)

</div>

---

## ✨ Why BRUXEON?

| | |
|:--|:--|
| 🔐 **Strong by default** | Argon2id password hardening, then AES-256-GCM or ChaCha20-Poly1305 |
| 🧬 **Post-quantum ready** | Hybrid X25519 + ML-KEM-768 (NIST FIPS 203) public-key mode |
| 📦 **Any format** | Works on raw bytes, so every file type and whole folders are supported |
| 🛡️ **Tamper-evident** | Any change, truncation or reordering is detected; no partial output is kept |
| 💻 **CLI + GUI** | One engine behind a scriptable terminal tool and an animated desktop app |
| 🚀 **No venv needed** | One installer command puts `bruxeon` on your PATH |

---

## 🚀 Quick start

One command installs a single standalone `bruxeon` executable. **No Python, no pip, no virtual environment.**

<details open>
<summary><b>🐧 Linux / 🍎 macOS (Apple Silicon)</b></summary>

```bash
curl -fsSL https://raw.githubusercontent.com/bruceleethehacker/bruxeon/main/install.sh | sh
bruxeon --help
```

</details>

<details>
<summary><b>🪟 Windows (PowerShell)</b></summary>

```powershell
irm https://raw.githubusercontent.com/bruceleethehacker/bruxeon/main/install.ps1 | iex
# open a new terminal, then:
bruxeon --help
```

</details>

The installers download the right binary for your system from the [latest release](https://github.com/bruceleethehacker/bruxeon/releases/latest), verify its SHA-256 checksum, and put it on your PATH. You can also download the file by hand from the releases page.

<details>
<summary><b>From source (Intel Macs, other platforms, contributors)</b></summary>

```bash
pipx install git+https://github.com/bruceleethehacker/bruxeon          # CLI
pipx install "bruxeon[gui] @ git+https://github.com/bruceleethehacker/bruxeon"   # CLI + Python desktop app
```

</details>

---

## 📱 Cross-platform app downloads

The BRUXEON app encrypts files, folders and text on your device and uses the same `.bxn` format as the CLI. No server sees your files, passwords or keys. Get these packages from the [app release](https://github.com/bruceleethehacker/bruxeon/releases/tag/app-v1.0.0).

### Android — install the APK

1. Open the [app release](https://github.com/bruceleethehacker/bruxeon/releases/tag/app-v1.0.0) and download **`BRUXEON-app-v…-Android.apk`**.
2. Open the downloaded APK. If Android asks, allow your browser or file manager to **install unknown apps**, then install BRUXEON.
3. The app is bundled for offline use. Play Protect or Android may warn about apps installed outside Google Play; verify that the APK came from this repository's Releases page.

### Windows — install the EXE

1. Open the [app release](https://github.com/bruceleethehacker/bruxeon/releases/tag/app-v1.0.0) and download **`BRUXEON-app-v…-Windows-Setup.exe`**.
2. Run the installer and choose the installation folder and shortcuts.
3. Until the app is code-signed, Windows SmartScreen may show **Windows protected your PC**. Check the publisher and source carefully; choose **More info → Run anyway** only if you downloaded the installer here.

### Linux — install the AppImage

1. Open the [app release](https://github.com/bruceleethehacker/bruxeon/releases/tag/app-v1.0.0) and download **`BRUXEON-app-v…-Linux.AppImage`**.
2. Make it executable and run it:

```bash
chmod +x BRUXEON-app-v*-Linux.AppImage
./BRUXEON-app-v*-Linux.AppImage
```

AppImage is self-contained and needs no system installation. The package targets x86_64 Linux.

---

## 💻 Command line

```bash
bruxeon encrypt holiday.mp4                # passphrase prompt  ->  holiday.mp4.bxn
bruxeon decrypt holiday.mp4.bxn            # restores holiday.mp4 with its original name
bruxeon encrypt Documents/ -k my.keyfile   # a folder, with a second factor
bruxeon info holiday.mp4.bxn               # read the public header, no secrets needed

bruxeon keygen alice                       # alice.pub (share it) + alice.key (keep secret)
bruxeon encrypt report.pdf -r alice.pub    # encrypt TO Alice: anyone can do this
bruxeon decrypt report.pdf.bxn -i alice.key  # only Alice can do this

bruxeon encrypt secret.txt --shred         # verified encryption, then wipe the original
bruxeon gui                                # open the desktop app
```

<details>
<summary><b>More options</b></summary>

| Flag | What it does |
|:--|:--|
| `--cipher chacha20-poly1305` | Pick the cipher (default `aes-256-gcm`) |
| `--keyfile-only` | Use a keyfile instead of a password |
| `--verify` | Re-read and authenticate the output before finishing |
| `--kdf-memory-mib N` | Argon2id memory cost (default 256 MiB) |
| `-o OUTPUT`, `--force` | Choose the output path, or overwrite |
| `--password-stdin` | Read the secret from stdin, for scripts |
| `--no-banner` | Hide the startup banner (or set `BRUXEON_NO_BANNER=1`) |

Secrets are never passed as command-line arguments, so they never land in shell history.

</details>

---

## 💬 Text and quotes

Encrypt a message, note or quote so it can be pasted into chat, email or a README:

```bash
bruxeon text encrypt -f quote.txt > message.asc     # asks for a password, prints a BRUXEON block
bruxeon text decrypt -f message.asc                 # prints the original text
bruxeon text encrypt -f quote.txt -r alice.pub      # encrypt to a public key instead
```

A block looks like this:

```
-----BEGIN BRUXEON MESSAGE-----
QlJYAQEBEFd/nek1HUEBAwQABAAAqqW3KLKVcyESvLge7qrbgQAAAC/uSK37z2q4
Wrhz/M069vCoWunxdKGKv3hH0vk/Tldt2bn8JvXcmFCAmwtKGyq6B1l7fBFHYsZF
-----END BRUXEON MESSAGE-----
```

- Same engine as files: the same header, Argon2id key derivation and AEAD cipher
- Tolerant when reading: quote markers (`> `), surrounding text and line breaks are ignored, so a block copied out of a chat still opens
- Messages are limited to 16 MiB; use `bruxeon encrypt` for larger content

---

## 🖥️ Desktop app

```bash
bruxeon-gui        # or: bruxeon gui
```

- **Animated header** with a colour-cycling title and a flowing gradient rule
- **Encrypt, Decrypt, Keys and Text** tabs with drag-and-pick file selection and live feedback
- **Text** tab: type or paste a message or quote, encrypt it to a block you can post anywhere, and open a block by pasting it back in
- **Smart decrypt**: the moment you pick a `.bxn` file, it tells you what you need to open it
- **Cancel** any job at any time; a failed or tampered file leaves nothing behind
- **First-run tour**: a six-step walkthrough the first time you open the app
- **Replay tour** any time from the footer

<p align="center"><img src="assets/gui-main.png" alt="BRUXEON desktop app" width="640"></p>

---

## ⚖️ How BRUXEON compares

BRUXEON is new and has not been independently audited. The tools below have much longer track records. The point of BRUXEON is one open-source tool with one file format, shared by the CLI and the GUI.

| Tool | Typically used for | What BRUXEON offers in one tool |
|---|---|---|
| [age](https://age-encryption.org) | Small, scriptable file encryption | A desktop app, text and quote blocks, and hybrid post-quantum keys as the default public-key mode |
| [GnuPG](https://gnupg.org) | OpenPGP signing and encryption, keyservers, email | Password and public-key modes for any file or folder, with no keyserver or web of trust needed |
| [VeraCrypt](https://veracrypt.fr) | Encrypted disk containers that mount as drives | Single-file encryption you can send to someone, without a container |
| [Cryptomator](https://cryptomator.org) | Encrypted cloud folders that mount as drives | Works offline on any file, with no vault or cloud service |
| [7-Zip](https://7-zip.org) | Password-protected archives | Public-key encryption, post-quantum keys and text blocks |

Check each project's current documentation before relying on a comparison, because these tools change. Choose the tool whose track record fits your threat model.

---

## 🧠 How it works

```mermaid
flowchart LR
    PW["🔑 Password"] -->|Argon2id + random salt| MK["Master key"]
    KF["🗝️ Keyfile"] -->|BLAKE2b digest| MK
    PUB["👥 Recipient .pub"] -->|"X25519 + ML-KEM-768"| MK
    MK -->|"HKDF over the exact header"| FK["File key"]
    FK --> CH["🧱 1 MiB chunks<br/>AES-256-GCM or ChaCha20"]
    CH --> OUT[("📄 .bxn file")]
```

| Layer | Choice |
|:--|:--|
| Password to key | Argon2id, t=3, 256 MiB, p=4 (stored in the header so it can be raised later) |
| Bulk encryption | AES-256-GCM (default) or ChaCha20-Poly1305 |
| Streaming | STREAM construction: random prefix + chunk counter + last-chunk flag |
| Header binding | The exact header bytes feed the key derivation, so editing the header breaks decryption |
| Public-key mode | Ephemeral X25519 + ML-KEM-768; both secrets are combined with HKDF over every public value |
| Private key at rest | Argon2id + ChaCha20-Poly1305, file mode `0600` |
| Hidden metadata | Original file name, type and size live inside the encrypted stream |
| Output safety | Written to a temp file and renamed into place only after full authentication |

Every primitive comes from [`cryptography`](https://cryptography.io) (OpenSSL-backed). BRUXEON contains no hand-written ciphers.

---

## 🔒 Security notes

> **Read before trusting it with anything important.**

- **Not independently audited.** The building blocks are standard, but the file format and the hybrid key combiner have not been reviewed by outside cryptographers.
- **Your passphrase is the weakest link.** Use a long passphrase (four or more random words) or a keyfile.
- **No sender authentication yet.** Anyone with your public key can create a file that opens for you. Signatures are on the roadmap.
- **Visible metadata:** an observer can see that a file is BRUXEON-encrypted, which cipher and KDF settings it uses, and roughly how big the content is. The name and type stay hidden.
- **`--shred` is best-effort.** It cannot reach SSD spare areas, journals, snapshots, backups or cloud-synced copies. Full-disk encryption is the real protection.
- **Lose the passphrase or private key and the data is gone.** There is no recovery and no backdoor, by design.
- **Text needs care.** An encrypted block is safe to post publicly, but the plaintext you type in the Text tab stays on screen and may remain in clipboard history until you clear it.

---

## 🧪 Development

```bash
pip install -e ".[gui,dev]"                  # contributors use a venv as usual
ruff check . && pytest                       # engine and CLI tests
BRUXEON_GUI_TEST=1 xvfb-run -a pytest tests/test_gui.py   # drives the real GUI (Linux)
```

To make a release, push a tag such as `v0.3.0`. The **release** workflow builds standalone executables for Linux (x86_64, arm64), Windows and macOS (Apple Silicon), smoke-tests each one, and attaches them with a `SHA256SUMS.txt` to a GitHub Release.

The suite covers round trips across sizes, formats and both ciphers, keyfiles, wrong credentials, bit-flips in every region, truncation, appended data, chunk reordering, hostile folder archives (`../` and absolute paths), oversized KDF settings in forged headers, overwrite protection, cancellation, the post-quantum mode, the banner and the first-run tour.

---

## 🗺️ Roadmap

- [x] **Standalone executables** for Windows, Linux and macOS, with no Python needed
- [x] **BRUXEON app** for Android, Windows and Linux, compatible with `.bxn` files
- [ ] Sender signatures (ML-DSA-65 + Ed25519)
- [ ] Multiple recipients per file
- [ ] Drag-and-drop in the desktop app

---

## 👤 Author

**Veda Nishanth**: machine learning engineer working on AI, security and applied ML.

## 📄 License

MIT © 2026 Veda Nishanth. See [LICENSE](LICENSE).
