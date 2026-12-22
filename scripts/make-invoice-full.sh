#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

CHROME="${CHROME:-}"
if [ -z "$CHROME" ]; then
  for candidate in chromium chromium-browser google-chrome google-chrome-stable /snap/bin/chromium; do
    if command -v "$candidate" >/dev/null 2>&1; then
      CHROME="$(command -v "$candidate")"
      break
    fi
  done
fi
if [ -z "$CHROME" ]; then
  echo "Chromium/Chrome не найден. Укажите путь: CHROME=/path/to/chrome bash scripts/make-invoice-full.sh" >&2
  exit 1
fi

PROFILE_DIR="$(mktemp -d)"
trap 'rm -rf "$PROFILE_DIR"' EXIT

"$CHROME" \
  --headless \
  --no-sandbox \
  --disable-gpu \
  --no-pdf-header-footer \
  --user-data-dir="$PROFILE_DIR" \
  --print-to-pdf="$PWD/data/invoice-demo-full.pdf" \
  "file://$PWD/scripts/invoice-full.html"

echo "data/invoice-demo-full.pdf обновлён."
