#!/usr/bin/env bash
# Builds dist-linux/ai-social-video-editor-omarchy.tar.gz from the current code.
# Run from Git Bash on Windows or from any Linux shell.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="ai-social-video-editor-omarchy"
STAGE="$ROOT/dist-linux/$NAME"
rm -rf "$ROOT/dist-linux"
mkdir -p "$STAGE"
cp "$ROOT"/{app,social_editor,approve_and_post,postiz,moments,styles,languages,music,ghana_asr,version}.py "$STAGE/"
mkdir -p "$STAGE/assets"
cp -r "$ROOT/assets/fonts" "$ROOT/assets/khaya_fbank.npz" "$STAGE/assets/"
cp "$ROOT/assets/icon.png" "$STAGE/icon.png"
cp "$ROOT/linux/install.sh" "$ROOT/linux/uninstall.sh" "$STAGE/"
cp "$ROOT/linux/README-omarchy.md" "$STAGE/README.md"
# Linux needs LF line endings
for f in "$STAGE"/*.sh "$STAGE"/*.py "$STAGE"/README.md; do sed -i 's/\r$//' "$f"; done
( cd "$ROOT/dist-linux" && tar --mode='a+rX,u+w' -czf "$NAME.tar.gz" "$NAME" )
echo "Built: dist-linux/$NAME.tar.gz"
