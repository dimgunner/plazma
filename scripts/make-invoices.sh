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
  echo "Chromium/Chrome не найден. Укажите путь: CHROME=/path/to/chrome bash scripts/make-invoices.sh" >&2
  exit 1
fi

PROFILE_DIR="$(mktemp -d)"
trap 'rm -rf "$PROFILE_DIR"' EXIT

render() {
  local html="$1"
  local pdf="$2"
  local profile="$PROFILE_DIR/$(basename "$html" .html)"
  mkdir -p "$profile"
  "$CHROME" \
    --headless \
    --no-sandbox \
    --disable-gpu \
    --no-pdf-header-footer \
    --user-data-dir="$profile" \
    --print-to-pdf="$PWD/$pdf" \
    "file://$PWD/$html"
}

render "scripts/invoice-demo.html" "data/invoice-demo.pdf"
render "scripts/invoice-full.html" "data/invoice-demo-full.pdf"

echo "data/invoice-demo.pdf и data/invoice-demo-full.pdf обновлены."
