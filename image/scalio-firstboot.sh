#!/usr/bin/env bash
# First boot of the Scalio ISO: runs scalio-update (the newest get.sh, else the one from the ISO: Docker, /opt/scalio,
# Caddy, Scalio Installer) and writes the installer address to the login screen of the console without persisting the
# one-time setup code in world-readable files or logs. Runs again on the next boot until it worked.
set -euo pipefail
LOG=/var/log/scalio-firstboot.log
ISSUE=/etc/issue.d/scalio.issue
install -d /etc/issue.d
(umask 077 && touch "$LOG")
chmod 0600 "$LOG"
printf '\nScalio wird eingerichtet … (Protokoll: %s)\n\n' "$LOG" > "$ISSUE"
chmod 0644 "$ISSUE"
# SSH: key only once the administrator has a key (imported in the installer); without one, password sign-in stays on
# (fail2ban watches it); after adding a key later (ssh-import-id-gh <user>) write the same file by hand.
if ls /home/*/.ssh/authorized_keys >/dev/null 2>&1; then
  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/10-scalio.conf
  systemctl reload ssh >/dev/null 2>&1 || true
fi
# cloud-init may still install packages (apt lock) or write files; wait for it (no-op without cloud-init).
command -v cloud-init >/dev/null 2>&1 && { timeout 900 cloud-init status --wait >/dev/null 2>&1 || true; }
for i in 1 2 3 4 5; do
  if SCALIO_HIDE_CODE=1 /usr/local/sbin/scalio-update 2>&1 \
    | awk '{ if ($0 ~ /Einmal-Code:/) print "  Einmal-Code:         [redacted]"; else print; fflush() }' >>"$LOG"; then
    break
  fi
  [ "$i" = 5 ] && { printf '\nScalio: Einrichtung fehlgeschlagen, siehe %s\n\n' "$LOG" > "$ISSUE"; chmod 0644 "$ISSUE"; exit 1; }
  sleep $((i * 20))
done
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
{
  printf '\n  Scalio Installer läuft.\n'
  printf '  Im Browser öffnen:  https://%s  (Zertifikatswarnung beim ersten Aufruf bestätigen)\n' "${IP:-<IP>}"
  printf '  Einmal-Code:        nach Anmeldung sichtbar oder sudo scalio-code\n'
  printf '  Neuer Anmelde-Code: sudo scalio-code\n'
  printf '  Aktualisieren:      sudo scalio-update\n'
  printf '\n'
} > "$ISSUE"
chmod 0644 "$ISSUE"
systemctl disable scalio-firstboot.service >/dev/null 2>&1 || true
