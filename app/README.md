# BRUXEON app

Encrypt anything. Trust nothing. BRUXEON is an on-device file, folder and text encryption app by **Veda Nishanth** ([www.bruceleethehacker.in](https://www.bruceleethehacker.in)). It reads and writes the exact `.bxn` format used by the [BRUXEON CLI](https://github.com/bruceleethehacker/bruxeon).

## Downloads

Download the current packages from the repository's [Releases page](https://github.com/bruceleethehacker/bruxeon/releases/latest).

### Android

Download `BRUXEON-app-v…-Android.apk`, open it, and allow installation from your browser or file manager if Android asks. The APK is bundled for offline use.

### Windows

Download and run `BRUXEON-app-v…-Windows-Setup.exe`. Unsigned builds may trigger a SmartScreen unknown-publisher warning.

### Linux

Download `BRUXEON-app-v…-Linux.AppImage`, then run:

```sh
chmod +x BRUXEON-app-v*-Linux.AppImage
./BRUXEON-app-v*-Linux.AppImage
```

## Features

- Password encryption with Argon2id and AES-256-GCM or ChaCha20-Poly1305
- Hybrid X25519 + ML-KEM-768 public-key encryption
- Files, folders, text blocks, identities and contacts
- First-launch guide, progress, cancellation and authenticated output
- Offline Android, Windows and Linux packages
- CLI-compatible fixtures and round-trip tests

## Local development

Requires Node.js 22 and npm:

```sh
npm ci
npm run dev
```

Validation and production build:

```sh
npm test
npm run typecheck
npm run build
```

The web build and prerendered native assets are written to `dist/`.

## Native builds

See [docs/PUBLISHING.md](docs/PUBLISHING.md) for Android signing, desktop packaging and automated GitHub releases.

## Security

All encryption runs locally in a Web Worker. Private keys are stored only as passphrase-encrypted armor; unlocked keys stay in memory. No application server receives user files, passwords or keys.

**BRUXEON has not been independently audited.** Treat it accordingly for high-stakes secrets.

## License

MIT © 2026 Veda Nishanth.
