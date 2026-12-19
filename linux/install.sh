#!/usr/bin/env bash
# AI Social Video Editor - installer for Omarchy / Arch Linux
#
#   ./install.sh            install or update (run as your normal user, not root)
#   ./uninstall.sh          remove it again
#
# What it does:
#   1. installs system packages with pacman (asks for your sudo password once)
#   2. creates a private Python environment in ~/.local/share/ai-social-video-editor
#   3. adds "AI Social Video Editor" to your app launcher (Super + Space)
#      and a terminal command: ai-social-video-editor
set -euo pipefail

APP_ID="ai-social-video-editor"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA/$APP_ID"
BIN="$HOME/.local/bin"

say() { printf '\n\033[1;35m==> %s\033[0m\n' "$*"; }

if ! command -v pacman >/dev/null; then
  echo "This installer is for Omarchy / Arch Linux (pacman not found)." >&2; exit 1
fi
for f in app.py social_editor.py approve_and_post.py postiz.py moments.py styles.py languages.py music.py ghana_asr.py voiceover.py ui_html.py server.py updater.py api_docs.py version.py icon.png; do
  [[ -f "$HERE/$f" ]] || { echo "Missing $f next to install.sh" >&2; exit 1; }
done

SUDO=""
if [[ $EUID -ne 0 ]]; then SUDO="sudo"; fi

say "Installing system packages (python, GTK web view, ffmpeg, fonts)"
$SUDO pacman -S --needed --noconfirm \
  python python-pip python-gobject gtk3 webkit2gtk-4.1 \
  ffmpeg ttf-liberation xdg-utils glib2

say "Copying the app to $DEST"
mkdir -p "$DEST/app"
cp "$HERE"/*.py "$DEST/app/"
mkdir -p "$DEST/app/assets"
cp -r "$HERE/assets/fonts" "$HERE/assets/khaya_fbank.npz" "$DEST/app/assets/"
cp "$HERE/icon.png" "$DEST/icon.png"

say "Setting up Python packages (speech-to-text, face tracking, window) - this takes a few minutes"
if [[ ! -x "$DEST/venv/bin/python" ]]; then
  # --system-site-packages lets the app use pacman's python-gobject (GTK)
  python -m venv --system-site-packages "$DEST/venv"
fi
"$DEST/venv/bin/python" -m pip install --upgrade --quiet pip
"$DEST/venv/bin/python" -m pip install --upgrade --quiet \
  faster-whisper "opencv-python-headless<5" numpy anthropic pywebview onnxruntime kokoro-onnx

say "Adding the launcher"
mkdir -p "$BIN"
cat > "$BIN/$APP_ID" <<EOF
#!/usr/bin/env bash
# avoids a blank window on some NVIDIA + Wayland setups
export WEBKIT_DISABLE_DMABUF_RENDERER=1
export PYWEBVIEW_GUI=gtk
exec "$DEST/venv/bin/python" "$DEST/app/app.py" "\$@"
EOF
chmod +x "$BIN/$APP_ID"

ICON_DIR="$DATA/icons/hicolor/256x256/apps"
mkdir -p "$ICON_DIR" "$DATA/applications"
cp "$HERE/icon.png" "$ICON_DIR/$APP_ID.png"
cat > "$DATA/applications/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AI Social Video Editor
Comment=Edit videos for every social platform and post them after your approval
Exec=$BIN/$APP_ID
Icon=$APP_ID
Terminal=false
Categories=AudioVideo;Video;AudioVideoEditing;
StartupWMClass=$APP_ID
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q "$DATA/icons/hicolor" >/dev/null 2>&1 || true

say "Checking the install"
"$DEST/venv/bin/python" - <<'EOF'
import importlib, shutil
for m in ("faster_whisper", "cv2", "numpy", "webview", "gi"):
    importlib.import_module(m)
import cv2
assert hasattr(cv2, "CascadeClassifier"), "OpenCV face detector missing"
import gi
gi.require_version("WebKit2", "4.1")
from gi.repository import WebKit2  # noqa: F401
assert shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg missing"
print("all parts found")
EOF

say "Done!"
echo "Open it from the app launcher (Super + Space, type 'AI Social') or run: $APP_ID"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(add $BIN to your PATH to use the terminal command)";; esac
echo "The first video you make downloads the speech model (~0.5 GB)."
