#!/usr/bin/env bash
# AI Social Video Editor - install the ready-made Linux build for this user.
#   bash install.sh      install or update (no sudo needed)
#   bash uninstall.sh    remove it
set -euo pipefail
APP_ID="ai-social-video-editor"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA/$APP_ID/app"
BIN="$HOME/.local/bin"

[[ -x "$HERE/app/AI Social Video Editor" ]] || { echo "Run this from the unpacked folder." >&2; exit 1; }
echo "==> Copying the app to $DEST"
rm -rf "$DEST"
mkdir -p "$(dirname "$DEST")" "$BIN" "$DATA/applications" "$DATA/icons/hicolor/256x256/apps"
cp -a "$HERE/app" "$DEST"

cat > "$BIN/$APP_ID" <<EOF
#!/usr/bin/env bash
exec "$DEST/AI Social Video Editor" "\$@"
EOF
chmod +x "$BIN/$APP_ID"
cp "$HERE/icon.png" "$DATA/icons/hicolor/256x256/apps/$APP_ID.png"
cat > "$DATA/applications/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AI Social Video Editor
Comment=Edit videos for every social platform and post them after your approval
Exec=$BIN/$APP_ID
Icon=$APP_ID
Terminal=false
Categories=AudioVideo;Video;AudioVideoEditing;
StartupWMClass=AI Social Video Editor
Actions=server;

[Desktop Action server]
Name=Run as a server (use it from other devices)
Exec=$BIN/$APP_ID --server --open
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q "$DATA/icons/hicolor" >/dev/null 2>&1 || true
echo "Done. Open 'AI Social Video Editor' from your app launcher, or run: $APP_ID"
