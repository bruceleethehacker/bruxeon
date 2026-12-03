# BRUXEON for Android

The Android app for [BRUXEON](https://github.com/bruceleethehacker/bruxeon). It uses the same engine and file format as the desktop tools, so files encrypted on a phone open on a computer and the reverse.

## What it does

- Encrypt and decrypt any file with a password (Argon2id, AES-256-GCM or ChaCha20-Poly1305).
- Encrypt and decrypt text and quotes as paste-ready BRUXEON blocks.

## Build the APK

Push a tag such as `v0.2.0` (or run the **build-android** workflow manually). The workflow fetches the engine from tag `v0.2.0` of the main repository, builds a debug APK with Buildozer, and attaches it to the run as `bruxeon-android`.

## Limits

- Password mode only. Public-key (post-quantum) files are not supported on Android yet.
- The APK is an unsigned debug build. Enable "install unknown apps" to install it.
- On Android 11 and later, files outside media folders may not be visible to the file picker.
- Not yet tested on a phone, and not independently audited.

## Run the logic tests on a desktop

    PYTHONPATH=.:/path/to/bruxeon/src python -m pytest tests

Created by Veda Nishanth.
