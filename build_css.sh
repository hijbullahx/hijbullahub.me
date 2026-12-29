#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI="$ROOT_DIR/tools/tailwindcss"

if [ ! -x "$CLI" ]; then
  echo "Tailwind standalone CLI not found at $CLI."
  echo "Download v3.4.17 from https://github.com/tailwindlabs/tailwindcss/releases/tag/v3.4.17"
  exit 1
fi

cd "$ROOT_DIR/backend"
"$CLI" -c tailwind.config.js -i static/src/site.css -o static/css/site.css --minify
echo "Built backend/static/css/site.css"
