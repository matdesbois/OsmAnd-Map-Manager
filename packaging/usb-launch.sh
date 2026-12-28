#!/bin/sh
# Lancé par le service systemd au branchement du Fairphone 6. Démarre l'UI dans la session graphique.
set -eu

CONF="${OSMAND_MAP_MANAGER_USB_CONF:-/etc/osmand-map-manager-usb.conf}"
if [ ! -f "$CONF" ]; then
    exit 0
fi
# shellcheck disable=SC1090
. "$CONF"

if [ -z "${OSMAND_MAP_MANAGER_BIN:-}" ] || [ -z "${OSMAND_MAP_MANAGER_USER:-}" ]; then
    exit 0
fi
if [ ! -x "$OSMAND_MAP_MANAGER_BIN" ]; then
    exit 0
fi

session=""
session_type=""
display=":0"
for sid in $(loginctl list-sessions --no-legend 2>/dev/null | awk '{print $1}'); do
    active=$(loginctl show-session "$sid" -p Active --value 2>/dev/null || true)
    type=$(loginctl show-session "$sid" -p Type --value 2>/dev/null || true)
    name=$(loginctl show-session "$sid" -p Name --value 2>/dev/null || true)
    if [ "$active" = "yes" ] && [ "$name" = "$OSMAND_MAP_MANAGER_USER" ]; then
        case "$type" in
            x11|wayland|mir)
                session="$sid"
                session_type="$type"
                shown=$(loginctl show-session "$sid" -p Display --value 2>/dev/null || true)
                if [ -n "$shown" ]; then
                    display="$shown"
                fi
                break
                ;;
        esac
    fi
done

if [ -z "$session" ]; then
    exit 0
fi

uid=$(id -u "$OSMAND_MAP_MANAGER_USER")
runtime="/run/user/$uid"
home=$(getent passwd "$OSMAND_MAP_MANAGER_USER" | cut -d: -f6)
wayland_display="wayland-0"

if [ "${OSMAND_USB_LAUNCH_DRY_RUN:-}" = "1" ]; then
    printf 'user=%s\nbin=%s\ndisplay=%s\nruntime=%s\ntype=%s\n' \
        "$OSMAND_MAP_MANAGER_USER" "$OSMAND_MAP_MANAGER_BIN" "$display" "$runtime" "$session_type"
    exit 0
fi

log_dir="$home/.cache/osmand-map-manager"
mkdir -p "$log_dir"
log_file="$log_dir/usb-launch.log"
{
    printf '%s launch user=%s bin=%s display=%s type=%s\n' \
        "$(date -Iseconds)" "$OSMAND_MAP_MANAGER_USER" "$OSMAND_MAP_MANAGER_BIN" \
        "$display" "$session_type"
} >>"$log_file" 2>/dev/null || true
chown "$OSMAND_MAP_MANAGER_USER:" "$log_dir" "$log_file" 2>/dev/null || true

# Le processus doit vivre hors du cgroup udev, sinon systemd-udevd le tue
# dès que l'événement USB est traité : la fenêtre s'ouvre puis se referme.
launch_env="HOME=$home DISPLAY=$display WAYLAND_DISPLAY=$wayland_display XAUTHORITY=$home/.Xauthority XDG_RUNTIME_DIR=$runtime DBUS_SESSION_BUS_ADDRESS=unix:path=${runtime}/bus"

if command -v systemd-run >/dev/null 2>&1; then
    if command -v runuser >/dev/null 2>&1; then
        runuser -u "$OSMAND_MAP_MANAGER_USER" -- env \
            HOME="$home" \
            XDG_RUNTIME_DIR="$runtime" \
            DBUS_SESSION_BUS_ADDRESS="unix:path=${runtime}/bus" \
            systemd-run --user --collect --quiet \
            /usr/bin/env HOME="$home" DISPLAY="$display" \
            WAYLAND_DISPLAY="$wayland_display" \
            XAUTHORITY="$home/.Xauthority" \
            XDG_RUNTIME_DIR="$runtime" \
            DBUS_SESSION_BUS_ADDRESS="unix:path=${runtime}/bus" \
            "$OSMAND_MAP_MANAGER_BIN" >>"$log_file" 2>&1
    else
        su -s /bin/sh "$OSMAND_MAP_MANAGER_USER" -c \
            "XDG_RUNTIME_DIR='$runtime' DBUS_SESSION_BUS_ADDRESS='unix:path=${runtime}/bus' systemd-run --user --collect --quiet /usr/bin/env $launch_env '$OSMAND_MAP_MANAGER_BIN'" \
            >>"$log_file" 2>&1
    fi
    exit 0
fi

echo "systemd-run est introuvable." >>"$log_file"
exit 1
