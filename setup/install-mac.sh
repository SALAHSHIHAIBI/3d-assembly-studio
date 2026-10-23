#!/bin/sh
# Assembly Studio installer for macOS (Apple Silicon or Intel). Safe to run again.
#
#   setup/install-mac.sh            core tools + Blender app
#   setup/install-mac.sh --unity    also install Unity Hub (for the optional Unity viewer)
#
# Installs prebuilt binaries only (no compiling), into ~/.local/bin or /Applications.
set -e
cd "$(dirname "$0")/.."
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
export PATH="$BIN:$PATH"
ARCH="$(uname -m)"; [ "$ARCH" = "x86_64" ] && GOARCH=amd64 || GOARCH=arm64

step() { printf '\n==> %s\n' "$1"; }

latest_tag() {  # latest_tag owner/repo -> v1.2.3
  curl -fsSL "https://api.github.com/repos/$1/releases/latest" | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' | head -1
}

step "uv (Python and package manager)"
if command -v uv >/dev/null 2>&1; then uv --version; else curl -LsSf https://astral.sh/uv/install.sh | sh; fi

step "git"
if ! command -v git >/dev/null 2>&1; then
  echo "git is missing. macOS will now offer to install the Command Line Tools; accept, then re-run this script."
  xcode-select --install || true
  exit 1
fi
git --version

step "git-lfs (stores big STEP/GLB files on GitHub)"
if ! git lfs version >/dev/null 2>&1; then
  TAG="$(latest_tag git-lfs/git-lfs)"
  TMP="$(mktemp -d)"
  curl -fsSL "https://github.com/git-lfs/git-lfs/releases/download/$TAG/git-lfs-darwin-$GOARCH-$TAG.zip" -o "$TMP/lfs.zip"
  unzip -q "$TMP/lfs.zip" -d "$TMP"
  cp "$(find "$TMP" -type f -name git-lfs | head -1)" "$BIN/git-lfs"
  chmod +x "$BIN/git-lfs"
  rm -rf "$TMP"
fi
git lfs install --skip-repo >/dev/null
git lfs version

step "GitHub CLI (gh)"
if ! command -v gh >/dev/null 2>&1; then
  TAG="$(latest_tag cli/cli)"; V="${TAG#v}"
  TMP="$(mktemp -d)"
  curl -fsSL "https://github.com/cli/cli/releases/download/$TAG/gh_${V}_macOS_${GOARCH}.zip" -o "$TMP/gh.zip"
  unzip -q "$TMP/gh.zip" -d "$TMP"
  cp "$(find "$TMP" -type f -path '*/bin/gh' | head -1)" "$BIN/gh"
  chmod +x "$BIN/gh"
  rm -rf "$TMP"
fi
gh --version | head -1

step "Blender app (optional: lets Claude drive Blender live)"
if [ -d /Applications/Blender.app ]; then
  echo "Blender already installed"
elif command -v brew >/dev/null 2>&1; then
  HOMEBREW_NO_AUTO_UPDATE=1 brew install --cask blender || echo "Blender install skipped (install it from blender.org if you want it)"
else
  echo "Homebrew not found: download Blender from https://www.blender.org/download/ if you want it"
fi

if [ "$1" = "--unity" ]; then
  step "Unity Hub"
  if [ -d "/Applications/Unity Hub.app" ]; then echo "Unity Hub already installed"
  else HOMEBREW_NO_AUTO_UPDATE=1 brew install --cask unity-hub; fi
fi

step "Python environment (Blender as a library, OpenCASCADE, ...)"
uv sync

step "Narration voice (Piper 'Cori', British English, 114 MB, public-domain recordings)"
VOICE=voices/en_GB-cori-high.onnx
VOICE_SHA=470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903
VOICE_URL=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/cori/high
if [ -f "$VOICE" ]; then echo "Already downloaded"; else
  mkdir -p voices
  curl -fL "$VOICE_URL/en_GB-cori-high.onnx" -o "$VOICE.part"
  curl -fsSL "$VOICE_URL/en_GB-cori-high.onnx.json" -o "$VOICE.json"
  if [ "$(shasum -a 256 "$VOICE.part" | cut -d' ' -f1)" = "$VOICE_SHA" ]; then mv "$VOICE.part" "$VOICE"
  else rm -f "$VOICE.part"; echo "Voice download failed its checksum; narration will use the browser's voice"; fi
fi

step "Checking everything"
./asm doctor

# Make sure new terminals find ~/.local/bin (uv's installer usually does this already).
if ! grep -Eqs '^[^#]*\.local/bin' "$HOME/.zshrc" "$HOME/.zprofile"; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.zshrc"
  echo "Added ~/.local/bin to your PATH in ~/.zshrc (open a new terminal to pick it up)."
fi
printf '\nDone. Next: open this folder in Claude and say "make assembly instructions for <your STEP file>".\n'
