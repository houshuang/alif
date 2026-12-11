#!/bin/bash
# Publish arabic-sound-joins.pages.dev: the sound-joins page at / and this page at /numbers/.
# Set RWL=1 to include ../rwl-studio-2026-12 at /rwl/ (build it first).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
site="$(mktemp -d)"
trap 'rm -rf "$site"' EXIT
add() { mkdir -p "$site/$2/audio"; cp "$1/index.html" "$site/$2/"; cp "$1"/audio/*.mp3 "$site/$2/audio/"; }
add "$here/../listening-phonology-2026-12" .
[ "${RWL:-0}" = 1 ] && add "$here/../rwl-studio-2026-12" rwl
mkdir -p "$site/numbers/audio"
cp "$here/index.html" "$site/numbers/"
for clip in $(grep -oE '"[0-9a-f]{16}"' "$here/index.html" | tr -d '"' | sort -u); do
  cp "$here/audio/$clip.mp3" "$site/numbers/audio/"
done
cd "$site"
npx wrangler pages deploy . --project-name=arabic-sound-joins --branch main --commit-dirty=true
