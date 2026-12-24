#!/bin/sh
# Cuff AI: AI agent risk assessment, one-time scan (macOS and Linux).
# Run through your remote-management tool AS THE SIGNED-IN USER (agents live in the user's home folder).
# It reads only; it changes nothing. Output: one JSON file per computer, also printed so your tool captures it.
# No file contents, full keys or passwords are collected.
COMPANY="${1:-CLIENT NAME}"
OUT="${2:-$HOME/CuffAssessment}"
CUFF="$(command -v cuff || true)"
# macOS app, then the Linux package (.deb) location.
for p in "/Applications/Cuff AI.app/Contents/Resources/cuff-core/cuff-core" "/usr/lib/Cuff AI/cuff-core/cuff-core"; do
  [ -n "$CUFF" ] || { [ -x "$p" ] && CUFF="$p"; }
done
[ -n "$CUFF" ] && [ -x "$CUFF" ] || { echo "Cuff isn't installed on this computer. Install Cuff first (scan-only is fine)." >&2; exit 2; }
mkdir -p "$OUT"
# Check the user's home folder for AI keys in plain files and hidden instructions (names and masked keys only).
FILE="$("$CUFF" assess collect --out "$OUT" --company "$COMPANY" --folder "$HOME" | head -1 | sed 's/^Assessment scan saved: //')"
cat "$FILE"
