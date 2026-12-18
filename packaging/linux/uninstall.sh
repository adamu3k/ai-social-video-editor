#!/usr/bin/env bash
# Removes AI Social Video Editor. Your settings (~/.config/ai-social-video-editor)
# and downloaded speech models (~/.cache/huggingface) are kept.
set -euo pipefail
APP_ID="ai-social-video-editor"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/$APP_ID" "$HOME/.local/bin/$APP_ID" "$DATA/applications/$APP_ID.desktop" \
       "$DATA/icons/hicolor/256x256/apps/$APP_ID.png"
echo "Removed."
