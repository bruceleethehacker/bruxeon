#!/usr/bin/env sh
# BRUXEON installer for Linux and macOS. No Python, pip or virtual environment needed.
#
#   curl -fsSL https://raw.githubusercontent.com/bruceleethehacker/bruxeon/main/install.sh | sh
#
# Downloads the standalone `bruxeon` executable for your system from the latest
# GitHub Release, checks its SHA-256, and puts it in ~/.local/bin (or $BRUXEON_BIN).
set -eu

REPO="bruceleethehacker/bruxeon"
BIN_DIR="${BRUXEON_BIN:-$HOME/.local/bin}"

case "$(uname -s)" in
    Linux)  os="linux" ;;
    Darwin) os="macos" ;;
    *) echo "error: unsupported system $(uname -s). On Windows use install.ps1." >&2; exit 1 ;;
esac
case "$(uname -m)" in
    x86_64|amd64)  arch="x86_64" ;;
    arm64|aarch64) arch="arm64" ;;
    *) echo "error: unsupported CPU $(uname -m)." >&2; exit 1 ;;
esac

asset="bruxeon-${os}-${arch}"
if [ "$asset" = "bruxeon-macos-x86_64" ]; then
    echo "No prebuilt binary for Intel Macs yet. Install from source instead:" >&2
    echo "  pipx install git+https://github.com/${REPO}" >&2
    exit 1
fi
base="https://github.com/${REPO}/releases/latest/download"

fetch() {
    if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
    elif command -v wget >/dev/null 2>&1; then wget -qO "$2" "$1"
    else echo "error: curl or wget is required." >&2; exit 1; fi
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT INT TERM

echo "Downloading ${asset}..."
fetch "${base}/${asset}" "${tmp}/bruxeon"
fetch "${base}/SHA256SUMS.txt" "${tmp}/SHA256SUMS.txt"

expected="$(grep " ${asset}\$" "${tmp}/SHA256SUMS.txt" | cut -d' ' -f1)"
if command -v sha256sum >/dev/null 2>&1; then actual="$(sha256sum "${tmp}/bruxeon" | cut -d' ' -f1)"
else actual="$(shasum -a 256 "${tmp}/bruxeon" | cut -d' ' -f1)"; fi
if [ -z "$expected" ] || [ "$expected" != "$actual" ]; then
    echo "error: checksum mismatch, refusing to install." >&2; exit 1
fi

mkdir -p "$BIN_DIR"
install -m 0755 "${tmp}/bruxeon" "${BIN_DIR}/bruxeon"
# macOS: clear the download quarantine flag so Gatekeeper doesn't block the binary.
[ "$os" = "macos" ] && xattr -d com.apple.quarantine "${BIN_DIR}/bruxeon" 2>/dev/null || true

echo "Installed: ${BIN_DIR}/bruxeon"
case ":$PATH:" in
    *":${BIN_DIR}:"*) ;;
    *) echo "Add it to your PATH:  export PATH=\"${BIN_DIR}:\$PATH\"  (put that line in ~/.bashrc or ~/.zshrc)" ;;
esac
"${BIN_DIR}/bruxeon" --version || true
