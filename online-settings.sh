#!/bin/sh
# Copies the private settings for the online server, ready to paste into Railway's RAW Editor.
# It shows only the invite code. Run it once: new settings sign everyone out.
cd "$(dirname "$0")" || exit 1
key=$(sed -n 's/^GOOGLE_API_KEY=//p' .env | tr -d "\"' ")
[ -n "$key" ] || { echo "No GOOGLE_API_KEY in .env"; exit 1; }
invite="sunrise-$(openssl rand -hex 4)"
printf 'GOOGLE_API_KEY=%s\nCAREER_SESSION_SECRET=%s\nCAREER_INVITE_CODE=%s\n' \
  "$key" "$(openssl rand -hex 32)" "$invite" | pbcopy
echo "Copied. Paste it into Railway now: your service > Variables > RAW Editor."
echo "Your invite code is: $invite"
