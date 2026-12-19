#!/bin/sh
# Restart the server when it asks to (exit code 3 = after the Update button).
cd /app
while true; do
  python server.py "$@"
  code=$?
  [ "$code" = "3" ] || exit "$code"
  echo "Restarting with the updated code..."
done
