#!/bin/bash
# Start the built Linux app's window on a clean distro (run inside a container) and make
# sure it stays up. Usage: gui_check.sh <folder holding "AI Social Video Editor">
# Exit 0 = window ran 40 s without crashing.
set -u
APP="$1/AI Social Video Editor"
if command -v pacman >/dev/null; then
  pacman -Syu --noconfirm --needed xorg-server-xvfb xorg-xauth mesa nss alsa-lib libxkbcommon-x11 \
    libxcomposite libxdamage libxrandr libxtst libxkbfile xcb-util-cursor xcb-util-image \
    xcb-util-keysyms xcb-util-renderutil xcb-util-wm fontconfig ttf-dejavu >/dev/null
elif command -v apt-get >/dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq xvfb xauth libgl1 libegl1 libgbm1 libnss3 \
    libasound2t64 libxkbcommon-x11-0 libxcomposite1 libxdamage1 libxrandr2 libxtst6 \
    libxkbfile1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-render-util0 libxcb-xinerama0 libxcb-shape0 libfontconfig1 fonts-dejavu-core \
    libglib2.0-0t64 libdbus-1-3 libharfbuzz0b libx11-xcb1 libxext6 libxrender1 libxi6 libxfixes3 >/dev/null
fi
export QT_QPA_PLATFORM=xcb
xvfb-run -a -s "-screen 0 1280x900x24" timeout 40 "$APP" > /tmp/gui.log 2>&1
rc=$?
grep -vi fontconfig /tmp/gui.log | tail -25
if [ $rc -eq 124 ]; then echo "GUI OK: window stayed up"; exit 0; fi
echo "GUI FAILED: app exited with code $rc"
echo "Libraries the app could not find:"
( cd "$1/_internal" && for f in PyQt6/*.so PyQt6/Qt6/lib/*.so.6 PyQt6/Qt6/plugins/platforms/*.so; do
    LD_LIBRARY_PATH="$1/_internal" ldd "$f" 2>/dev/null | grep -E "not found|GLIBC"; done | sort | uniq -c )
exit 1
