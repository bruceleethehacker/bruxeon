<div align="center">

<img src="assets/logo.png" alt="BRUXEON logo" width="180"/>

# B R U X E O N

### `encrypt anything // trust nothing`

<sub><code>OPERATOR: VEDA NISHANTH // CLASSIFICATION: OPEN SOURCE // STATUS: ACTIVE</code></sub>

<br/>

<a href="https://github.com/bruceleethehacker/bruxeon/releases/tag/app-v1.1.0"><img src="https://img.shields.io/badge/App-Android%20·%20Windows%20·%20Linux-04060b?style=for-the-badge&logo=android&logoColor=39ff88&labelColor=04060b" alt="App downloads"/></a>
<a href="#-deploy-the-cli"><img src="https://img.shields.io/badge/CLI-no%20python%20needed-04060b?style=for-the-badge&logo=gnubash&logoColor=22d3ee&labelColor=04060b" alt="CLI"/></a>
<a href="#-under-the-hood"><img src="https://img.shields.io/badge/Crypto-post--quantum-04060b?style=for-the-badge&logo=letsencrypt&logoColor=a855f7&labelColor=04060b" alt="Post-quantum"/></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-04060b?style=for-the-badge&logo=opensourceinitiative&logoColor=ffbd2e&labelColor=04060b" alt="MIT"/></a>
<a href="https://github.com/bruceleethehacker/bruxeon/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/bruceleethehacker/bruxeon/ci.yml?branch=main&style=for-the-badge&label=tests&logo=github&labelColor=04060b&color=39ff88" alt="Tests"/></a>

</div>

---

## 🛰️ `> mission_brief`

**BRUXEON locks your files, folders and messages so only the right person can open them.** It runs entirely on your own device: no account, no cloud, no server ever sees your data, your password or your keys.

Pick a file. Set a password (or encrypt it to someone's public key). You get a sealed `.bxn` file you can store anywhere or send to anyone. Change a single byte of it and BRUXEON refuses to open it.

```yaml
what_it_does:   lock files, whole folders and text messages
where_it_runs:  terminal (CLI) · Android · Windows · Linux
who_sees_data:  nobody, everything stays on your device
crypto:         Argon2id · AES-256-GCM / ChaCha20-Poly1305 · X25519 + ML-KEM-768
one_format:     a .bxn made on your phone opens in the CLI, and the other way round
mission:        "your data is yours, prove it mathematically"
```

---

## 🧬 `> how_it_works` (the 30-second version)

```mermaid
flowchart LR
    A["📄 Your file<br/>or message"] --> B["🔑 Password, keyfile<br/>or recipient key"]
    B --> C["🧠 Key hardening<br/>Argon2id / X25519 + ML-KEM"]
    C --> D["🧱 Chunked encryption<br/>AES-256-GCM or ChaCha20"]
    D --> E[("🔒 Sealed .bxn")]
    E -->|"any tampering"| F["⛔ Refused"]
    E -->|"right key"| G["✅ Original restored"]
```

1. **Your secret becomes a key.** Passwords are stretched with Argon2id so guessing is slow and expensive. Public-key mode mixes classical X25519 with post-quantum ML-KEM-768, so it stays safe even against future quantum computers.
2. **Your data is sealed in chunks.** Large files stream through in 1 MiB pieces, each one authenticated, so reordering, cutting or editing anything is detected.
3. **Nothing half-done is left behind.** Output only appears once the whole file checks out. The original name and type are hidden inside the sealed file.

---

## 📱 `> deploy_the_app`

Grab your build from the **[latest app release](https://github.com/bruceleethehacker/bruxeon/releases/tag/app-v1.1.0)**. Same `.bxn` format as the CLI, works offline.

<table>
<tr>
<td width="33%" valign="top">

### 🤖 Android
1. Download **`BRUXEON-app-v…-Android.apk`**
2. Open it and allow **install unknown apps** for your browser or file manager
3. Install and launch

<sub>Android may warn about apps installed outside Google Play. Only install the APK from this repo's Releases page.</sub>

</td>
<td width="33%" valign="top">

### 🪟 Windows
1. Download **`BRUXEON-app-v…-Windows-Setup.exe`**
2. Run the installer, pick a folder and shortcuts
3. Launch BRUXEON from the Start menu

<sub>Until the installer is code-signed, SmartScreen may show <b>More info → Run anyway</b>.</sub>

</td>
<td width="33%" valign="top">

### 🐧 Linux
1. Download **`BRUXEON-app-v…-Linux.AppImage`**
2. Make it executable and run:

```bash
chmod +x BRUXEON-app-v*-Linux.AppImage
./BRUXEON-app-v*-Linux.AppImage
```

<sub>Self-contained, x86_64, no install needed.</sub>

</td>
</tr>
</table>

**Inside the app:** Encrypt · Decrypt · Text (encrypt *and* decrypt messages) · Keys · a first-launch tour that shows you around.

---

## ⌨️ `> deploy_the_cli`

One command installs a single `bruxeon` executable. **No Python, no pip, no virtual environment.**

```bash
# Linux / macOS (Apple Silicon)
curl -fsSL https://raw.githubusercontent.com/bruceleethehacker/bruxeon/main/install.sh | sh
```

```powershell
# Windows (PowerShell), then open a new terminal
irm https://raw.githubusercontent.com/bruceleethehacker/bruxeon/main/install.ps1 | iex
```

The installer grabs the right binary from the [latest CLI release](https://github.com/bruceleethehacker/bruxeon/releases/latest), verifies its SHA-256 checksum and puts it on your PATH.

<details>
<summary><b>From source (Intel Macs, contributors)</b></summary>

```bash
pipx install git+https://github.com/bruceleethehacker/bruxeon                    # CLI
pipx install "bruxeon[gui] @ git+https://github.com/bruceleethehacker/bruxeon"    # CLI + Python desktop app
```

</details>

### Field commands

```bash
bruxeon encrypt holiday.mp4                  # password prompt  ->  holiday.mp4.bxn
bruxeon decrypt holiday.mp4.bxn              # restores holiday.mp4
bruxeon encrypt Documents/ -k my.keyfile     # a whole folder, with a second factor
bruxeon info holiday.mp4.bxn                 # read the public header, no secrets needed

bruxeon keygen alice                         # alice.pub (share) + alice.key (keep secret)
bruxeon encrypt report.pdf -r alice.pub      # anyone can encrypt TO Alice
bruxeon decrypt report.pdf.bxn -i alice.key  # only Alice can open it

bruxeon text encrypt -f quote.txt > msg.asc  # a message block you can paste anywhere
bruxeon text decrypt -f msg.asc              # back to plain text
```

<details>
<summary><b>More flags</b></summary>

| Flag | What it does |
|:--|:--|
| `--cipher chacha20-poly1305` | Pick the cipher (default `aes-256-gcm`) |
| `--keyfile-only` | Use a keyfile instead of a password |
| `--verify` | Re-read and authenticate the output before finishing |
| `--shred` | Verified encryption, then best-effort wipe of the original |
| `--kdf-memory-mib N` | Argon2id memory cost (default 256 MiB) |
| `-o OUTPUT`, `--force` | Choose the output path, or overwrite |
| `--password-stdin` | Read the secret from stdin, for scripts |
| `--no-banner` | Hide the startup banner (or `BRUXEON_NO_BANNER=1`) |

Secrets are never passed as command-line arguments, so they never land in shell history.

</details>

---

## 🔬 `> under_the_hood`

| Layer | Choice |
|:--|:--|
| Password → key | Argon2id, t=3, 256 MiB, p=4 (stored in the header, can be raised later) |
| Bulk encryption | AES-256-GCM (default) or ChaCha20-Poly1305 |
| Streaming | STREAM construction: random prefix + chunk counter + last-chunk flag |
| Header binding | The exact header bytes feed key derivation, so editing the header breaks decryption |
| Public-key mode | Ephemeral X25519 + ML-KEM-768 (NIST FIPS 203), combined with HKDF |
| Private key at rest | Argon2id + ChaCha20-Poly1305, file mode `0600` |
| Hidden metadata | Original name, type and size live inside the encrypted stream |

The CLI uses [`cryptography`](https://cryptography.io) (OpenSSL); the apps use the [`@noble`](https://paulmillr.com/noble/) libraries. No hand-rolled ciphers.

---

## ⚠️ `> threat_model`

> **Read before trusting it with anything important.**

- **Not independently audited yet.** The building blocks are standard; the file format and hybrid key combiner have not had an outside review.
- **Your password is the weakest link.** Use four or more random words, or a keyfile.
- **No sender signatures yet.** Anyone with your public key can make a file that opens for you.
- **Lose the password or private key and the data is gone.** No recovery, no backdoor, by design.
- **Visible metadata:** an observer can tell a file is BRUXEON-encrypted and roughly how big it is. The name and type stay hidden.

---

## 🗺️ `> roadmap`

- [x] Standalone CLI executables for Windows, Linux and macOS
- [x] BRUXEON app for Android, Windows and Linux
- [x] Text encrypt **and** decrypt in the app
- [ ] Google Play release
- [ ] Sender signatures (ML-DSA-65 + Ed25519)
- [ ] Multiple recipients per file

<details>
<summary><b>🧪 Development</b></summary>

```bash
pip install -e ".[gui,dev]" && ruff check . && pytest    # CLI engine + tests
cd app && npm ci && npm test && npm run build              # cross-platform app
```

- Push a tag like `v0.3.0` → the **release** workflow builds and smoke-tests the CLI binaries.
- Push a tag like `app-v1.2.0` → the **app-release** workflow builds the Android APK, Windows installer and Linux AppImage.

</details>

---

## 📡 `> open_secure_channel`

<table>
<tr>
<td width="64%" valign="middle">

Built by **Veda Nishanth** (*Bruce Lee The Hacker*): ML engineer and ethical hacker building security systems that learn.

Questions, ideas, collaborations or a deeper walkthrough of BRUXEON? Reach out on any channel below.

```yaml
operator:  Veda Nishanth
website:   www.bruceleethehacker.in
open_to:   [collaboration, security_research, feedback]
```

</td>
<td width="36%" align="center" valign="middle">
<img src="assets/logo.png" width="120" alt="BRUXEON"/>
<br/><sub><code>CHANNEL: ENCRYPTED</code></sub>
</td>
</tr>
</table>

<div align="center">

<a href="https://www.bruceleethehacker.in"><img src="https://img.shields.io/badge/Website-04060b?style=for-the-badge&logo=googlechrome&logoColor=39ff88&labelColor=04060b" alt="Website"/></a>
<a href="https://bruceleethehacker.in/blogs"><img src="https://img.shields.io/badge/Blog-04060b?style=for-the-badge&logo=rss&logoColor=ffbd2e&labelColor=04060b" alt="Blog"/></a>
<a href="https://www.linkedin.com/in/veda-nishanth-50a006395"><img src="https://img.shields.io/badge/LinkedIn-04060b?style=for-the-badge&logo=linkedin&logoColor=22d3ee&labelColor=04060b" alt="LinkedIn"/></a>
<a href="https://www.instagram.com/veda_nishanth_"><img src="https://img.shields.io/badge/Instagram-04060b?style=for-the-badge&logo=instagram&logoColor=ff3b6b&labelColor=04060b" alt="Instagram"/></a>
<a href="https://github.com/bruceleethehacker"><img src="https://img.shields.io/badge/GitHub-04060b?style=for-the-badge&logo=github&logoColor=a855f7&labelColor=04060b" alt="GitHub"/></a>

<sub>MIT © 2026 Veda Nishanth · see <a href="LICENSE">LICENSE</a></sub>

</div>
