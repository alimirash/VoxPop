#!/usr/bin/env bash
# Removes VoxPop. Use --purge to also delete config and the system uinput rules.
set -uo pipefail
APP_DIR="$HOME/.local/share/voxpop"

"$HOME/.local/bin/voxpop" quit 2>/dev/null
python3 "$APP_DIR/config.py" --remove-shortcut 2>/dev/null
systemctl --user disable --now voxpop-ydotoold.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/voxpop-ydotoold.service" \
      "$HOME/.config/autostart/voxpop.desktop" \
      "$HOME/.local/share/applications/voxpop.desktop" \
      "$HOME/.local/bin/voxpop"
systemctl --user daemon-reload
gnome-extensions disable voxpop-position@local 2>/dev/null
rm -rf "$HOME/.local/share/gnome-shell/extensions/voxpop-position@local" "$APP_DIR" "$HOME/.cache/voxpop"

if [ "${1:-}" = "--purge" ]; then
    rm -rf "$HOME/.config/voxpop"
    sudo rm -f /etc/udev/rules.d/60-voxpop-uinput.rules /etc/modules-load.d/voxpop-uinput.conf
    sudo udevadm control --reload-rules
fi
echo "VoxPop removed."
