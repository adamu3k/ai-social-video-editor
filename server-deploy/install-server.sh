#!/usr/bin/env bash
# Install AI Social Video Editor as a server on Linux (Ubuntu, Debian, Fedora, Arch...).
#   curl -fsSL https://raw.githubusercontent.com/adamu3k/ai-social-video-editor/main/server-deploy/install-server.sh | bash
# Options (environment):  AISVE_PORT=8765  AISVE_DIR=<install folder>  AISVE_PASSWORD=<admin password>
# As root it installs a system service (user "aisve", /opt/ai-social-video-editor-server);
# as a normal user it installs a user service in ~/ai-social-video-editor-server.
set -euo pipefail
REPO=https://github.com/adamu3k/ai-social-video-editor.git
PORT=${AISVE_PORT:-8765}
say() { printf '\033[1;35m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mError:\033[0m %s\n' "$*" >&2; exit 1; }

if [ "$(id -u)" = 0 ]; then
  MODE=system; DIR=${AISVE_DIR:-/opt/ai-social-video-editor-server}; DATA=/var/lib/ai-social-video-editor
else
  MODE=user; DIR=${AISVE_DIR:-$HOME/ai-social-video-editor-server}; DATA=$DIR/data
fi

need=()
command -v git >/dev/null || need+=(git)
command -v ffmpeg >/dev/null || need+=(ffmpeg)
command -v python3 >/dev/null || need+=(python3)
if [ ${#need[@]} -gt 0 ] || ! python3 -c "import venv, ensurepip" 2>/dev/null; then
  SUDO=""; [ "$(id -u)" = 0 ] || SUDO=sudo
  say "Installing ${need[*]:-} python venv support"
  if command -v apt-get >/dev/null; then $SUDO apt-get update -qq && $SUDO apt-get install -y git ffmpeg python3 python3-venv
  elif command -v dnf >/dev/null; then $SUDO dnf install -y git ffmpeg python3
  elif command -v pacman >/dev/null; then $SUDO pacman -S --needed --noconfirm git ffmpeg python
  else die "please install: git ffmpeg python3 (with venv)"; fi
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10 or newer is needed"

if [ -d "$DIR/.git" ]; then
  say "Updating $DIR"; git -C "$DIR" pull --ff-only
else
  say "Getting the code into $DIR"; git clone --depth 50 "$REPO" "$DIR"
fi
say "Installing Python packages (a few minutes)"
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements-server.txt"
mkdir -p "$DATA"

ARGS="--host 0.0.0.0 --port $PORT --data $DATA"
NEWKEY=""
if [ -n "${AISVE_PASSWORD:-}" ]; then
  NEWKEY=$("$DIR/.venv/bin/python" "$DIR/server.py" --data "$DATA" --password "$AISVE_PASSWORD" --new-key installer)
fi
UNIT="[Unit]
Description=AI Social Video Editor server
After=network-online.target

[Service]
WorkingDirectory=$DIR
Environment=AISVE_SUPERVISED=1 PYTHONUNBUFFERED=1
ExecStart=$DIR/.venv/bin/python $DIR/server.py $ARGS
Restart=always
RestartSec=3"

if [ $MODE = system ]; then
  id aisve >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin aisve
  chown -R aisve: "$DATA" "$DIR"
  printf '%s\nUser=aisve\nEnvironment=HOME=%s\n\n[Install]\nWantedBy=multi-user.target\n' "$UNIT" "$DATA" \
    > /etc/systemd/system/ai-social-video-editor.service
  systemctl daemon-reload && systemctl enable --now ai-social-video-editor
  systemctl restart ai-social-video-editor
  LOGS="journalctl -u ai-social-video-editor"
else
  mkdir -p ~/.config/systemd/user
  printf '%s\n\n[Install]\nWantedBy=default.target\n' "$UNIT" > ~/.config/systemd/user/ai-social-video-editor.service
  systemctl --user daemon-reload && systemctl --user enable --now ai-social-video-editor
  systemctl --user restart ai-social-video-editor
  loginctl enable-linger "$USER" 2>/dev/null || echo "(run 'sudo loginctl enable-linger $USER' to keep it running after you log out)"
  LOGS="journalctl --user -u ai-social-video-editor"
fi

for i in $(seq 1 30); do curl -fs "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1 && break; sleep 1; done
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
say "Done. Open http://${IP:-localhost}:$PORT/   (API docs: /docs)"
if [ -f "$DATA/FIRST-START.txt" ]; then
  echo; cat "$DATA/FIRST-START.txt" 2>/dev/null || sudo cat "$DATA/FIRST-START.txt"
fi
[ -n "$NEWKEY" ] && echo "Your password is the one you chose. API key (for automations): $NEWKEY"
echo "Logs: $LOGS"
