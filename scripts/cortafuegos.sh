#!/bin/bash
# Cortafuegos de Athena (17/12/2026). Ejecutar UNA vez con: sudo bash /tmp/cortafuegos.sh
# Entra solo lo de casa (192.168.1.x) y Tailscale; sale todo. Si algo va mal: sudo ufw disable
set -e
[ "$(id -u)" = 0 ] || { echo "Hay que ejecutarlo con sudo"; exit 1; }
echo "Antes:"; ufw status | head -3
ufw --force reset >/dev/null
ufw default deny incoming
ufw default allow outgoing
LAN=192.168.1.0/24
ufw limit from $LAN to any port 22 proto tcp comment 'SSH desde casa'
ufw allow from $LAN to any port 8767 proto tcp comment 'Nexus movil'
ufw allow from $LAN to any port 22000 comment 'Syncthing'
ufw allow from $LAN to any port 21027 proto udp comment 'Syncthing descubrimiento'
ufw allow in on tailscale0 comment 'Tailscale'
ufw allow 41641/udp comment 'Tailscale directo'
ufw logging low
ufw --force enable
systemctl enable ufw >/dev/null 2>&1 || true
echo; echo "Después:"; ufw status numbered
echo; echo "OK: cortafuegos activo. Para quitarlo: sudo ufw disable"
