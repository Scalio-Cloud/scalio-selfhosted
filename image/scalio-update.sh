#!/usr/bin/env bash
# Scalio Installer aktualisieren: holt die neuste get.sh und führt sie aus (Installer-Image, Caddy, neuer
# Anmelde-Code). Die installierten Apps und ihre Daten bleiben. Ohne Internet läuft die get.sh vom ISO.
#   sudo scalio-update            Kanal aus /opt/scalio-image/channel (vom ISO), sonst public
# Die geladene get.sh läuft nur mit gültiger Ed25519-Signatur (get.sh.sig, derselbe Schlüssel wie der Release-Index,
# Workflow «Sign get.sh»). Fehlt die Signatur oder passt sie nicht, wird die geladene Datei verworfen und die
# vorhandene get.sh (vom ISO oder zuletzt geprüft) läuft.
set -euo pipefail
URL="https://raw.githubusercontent.com/Scalio-Cloud/scalio-selfhosted/main/get.sh"
# Öffentlicher Schlüssel des Release-Index (kid 8a574227403a, TRUSTED_KEYS im Scalio Installer). Fest im Image, nie aus
# der Umgebung; ein neuer Schlüssel braucht ein neues Image.
PUBLIC_KEY="MPgDr5qu2tzgQAmMVxMmteIO1MvgVsCliYGqozc9m8Q="
DIR=/opt/scalio-image

# verify_sig <datei> <signatur (Base64)>: 0 nur bei gültiger Ed25519-Signatur von PUBLIC_KEY über die Bytes der Datei.
verify_sig() {
  local file="$1" sig="$2" tmp rc=0
  command -v openssl >/dev/null 2>&1 || { echo "Fehler: openssl fehlt, Signatur nicht prüfbar" >&2; return 1; }
  tmp="$(mktemp -d)"
  # SubjectPublicKeyInfo von Ed25519: 12 Byte Präfix (Base64 «MCowBQYDK2VwAyEA») + 32 Byte Schlüssel.
  printf -- '-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA%s\n-----END PUBLIC KEY-----\n' "$PUBLIC_KEY" > "$tmp/key.pem"
  if ! tr -d ' \r\n' < "$sig" | base64 -d > "$tmp/sig.bin" 2>/dev/null; then
    rc=1
  elif ! openssl pkeyutl -verify -pubin -inkey "$tmp/key.pem" -rawin -in "$file" -sigfile "$tmp/sig.bin" >/dev/null 2>&1; then
    rc=1
  fi
  rm -rf "$tmp"
  return "$rc"
}

[ "$(id -u)" -eq 0 ] || { echo "Fehler: bitte mit sudo starten: sudo scalio-update" >&2; exit 1; }
CHANNEL="${SCALIO_CHANNEL:-$(cat "$DIR/channel" 2>/dev/null || echo public)}"
NEW="$(mktemp)"
SIG="$(mktemp)"
trap 'rm -f "$NEW" "$SIG"' EXIT
if curl -fsSL --retry 3 --max-time 60 "$URL" -o "$NEW" && curl -fsSL --retry 3 --max-time 60 "$URL.sig" -o "$SIG"; then
  if verify_sig "$NEW" "$SIG" && head -n 1 "$NEW" | grep -q '^#!/usr/bin/env bash' && bash -n "$NEW"; then
    install -m 0755 "$NEW" "$DIR/get.sh"
    echo "Neuste get.sh geladen (Signatur geprüft)."
  else
    echo "Fehler: Signatur der neusten get.sh fehlt oder ist ungültig, sie wird nicht ausgeführt." >&2
    echo "Hinweis: nehme die vorhandene ($DIR/get.sh)." >&2
  fi
else
  echo "Hinweis: neuste get.sh oder ihre Signatur nicht erreichbar, nehme die vorhandene ($DIR/get.sh)."
fi
[ -f "$DIR/get.sh" ] || { echo "Fehler: keine get.sh in $DIR, Abbruch." >&2; exit 1; }
SCALIO_CHANNEL="$CHANNEL" SCALIO_HIDE_CODE="${SCALIO_HIDE_CODE:-}" bash "$DIR/get.sh"
