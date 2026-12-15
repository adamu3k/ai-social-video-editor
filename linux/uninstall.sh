#!/usr/bin/env bash
# Removes AI Social Video Editor (your videos and settings are kept).
set -euo pipefail
APP_ID="ai-social-video-editor"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/$APP_ID"
rm -f "$HOME/.local/bin/$APP_ID" "$DATA/applications/$APP_ID.desktop" \
      "$DATA/icons/hicolor/256x256/apps/$APP_ID.png"
echo "Removed. Settings are still in ~/.config/$APP_ID (delete that folder too if you want)."
echo "System packages (ffmpeg, webkit2gtk-4.1, ...) were left installed."
