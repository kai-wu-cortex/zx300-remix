#!/bin/bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
if pgrep -f '[m]acos_backend.py' >/dev/null; then
  echo 'An installer task is running. Wait for it to finish before rebuilding.'
  exit 1
fi
pkill -x ZX300Installer >/dev/null 2>&1 || true
python3 scripts/package_macos.py --no-archive
APP="$ROOT_DIR/dist/0.3.0-macos-preview.1/ZX300 Remix Installer.app"
case "${1:-run}" in
  run) open -n "$APP" ;;
  --preview) open -n "$APP" --args --preview ;;
  --verify) open -n "$APP"; sleep 2; pgrep -x ZX300Installer >/dev/null ;;
  --logs|--telemetry) open -n "$APP"; /usr/bin/log stream --info --predicate 'process == "ZX300Installer"' ;;
  --debug) lldb -- "$APP/Contents/MacOS/ZX300Installer" ;;
  *) echo 'usage: build_and_run.sh [--preview|--verify|--logs|--debug]'; exit 2 ;;
esac
