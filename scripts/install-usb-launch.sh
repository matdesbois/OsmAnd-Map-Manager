#!/bin/sh
# Installe la règle udev qui ouvre OsmAnd Map Manager au branchement du Fairphone 6.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
BIN=$(command -v osmand-map-manager || true)
if [ -z "$BIN" ] && [ -x "$ROOT/.venv/bin/osmand-map-manager" ]; then
    BIN="$ROOT/.venv/bin/osmand-map-manager"
fi
if [ -z "$BIN" ]; then
    echo "osmand-map-manager est introuvable. Activez le venv puis relancez ce script." >&2
    exit 1
fi

USER_NAME=${SUDO_USER:-$USER}
if [ "$USER_NAME" = "root" ]; then
    echo "Lancez ce script depuis votre session utilisateur, pas en root direct." >&2
    exit 1
fi

if [ "$(id -u)" -ne 0 ]; then
    exec sudo -- "$0" "$@"
fi

install -d /usr/local/lib/osmand-map-manager
install -m 755 "$ROOT/packaging/usb-launch.sh" /usr/local/lib/osmand-map-manager/usb-launch.sh
install -m 644 "$ROOT/packaging/99-osmand-map-manager.rules" /etc/udev/rules.d/99-osmand-map-manager.rules
install -m 644 "$ROOT/packaging/osmand-map-manager-usb.service" /etc/systemd/system/osmand-map-manager-usb.service

cat > /etc/osmand-map-manager-usb.conf <<EOF
OSMAND_MAP_MANAGER_USER=$USER_NAME
OSMAND_MAP_MANAGER_BIN=$BIN
EOF
chmod 644 /etc/osmand-map-manager-usb.conf

systemctl daemon-reload
udevadm control --reload-rules
echo "Règle udev installée. Débranchez puis rebranchez le Fairphone 6, déverrouillé, en transfert de fichiers."
echo "Binaire : $BIN"
echo "Utilisateur : $USER_NAME"
