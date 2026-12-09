#!/bin/sh
# Cuff AI: AI agent risk assessment, one-time scan (macOS and Linux).
# Run through your remote-management tool AS THE SIGNED-IN USER (agents live in the user's home folder).
# It reads only; it changes nothing. Output: one JSON file per computer, also printed so your tool captures it.
# No file contents, full keys or passwords are collected.
COMPANY="${1:-CLIENT NAME}"
OUT="${2:-$HOME/CuffAssessment}"
CUFF="$(command -v cuff || echo "/Applications/Cuff AI.app/Contents/Resources/cuff-core/cuff-core")"
[ -x "$CUFF" ] || { echo "Cuff isn't installed on this computer. Install Cuff first (scan-only is fine)." >&2; exit 2; }
mkdir -p "$OUT"
FILE="$("$CUFF" assess collect --out "$OUT" --company "$COMPANY" | head -1 | sed 's/^Assessment scan saved: //')"
cat "$FILE"
