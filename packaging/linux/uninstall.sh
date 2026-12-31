#!/usr/bin/env bash
# Removes VoxPop. Use --purge to also delete config and the system uinput rules.
set -uo pipefail
APP_DIR="$HOME/.local/share/voxpop"
EXT_UUID="voxpop-position@local"
IBUS_COMP_DIR="$HOME/.local/share/ibus/component"
PYTHONPATH="$APP_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

"$HOME/.local/bin/voxpop" quit 2>/dev/null
PYTHONPATH="$PYTHONPATH" /usr/bin/python3 -m voxpop.platform.linux.shortcut --remove-shortcut 2>/dev/null
systemctl --user disable --now voxpop-ydotoold.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/voxpop-ydotoold.service" \
      "$HOME/.config/autostart/voxpop.desktop" \
      "$HOME/.local/share/applications/voxpop.desktop" \
      "$HOME/.local/bin/voxpop"
ICON_ROOT="$HOME/.local/share/icons/hicolor"
rm -f "$ICON_ROOT/scalable/apps/voxpop.svg" \
      "$ICON_ROOT/scalable/apps/voxpop-symbolic.svg"
for size in 16 24 32 48 64 128 256 512; do
    rm -f "$ICON_ROOT/${size}x${size}/apps/voxpop.png"
done
gtk-update-icon-cache -q -t "$ICON_ROOT" 2>/dev/null || true
systemctl --user daemon-reload
gnome-extensions disable "$EXT_UUID" 2>/dev/null || true
python3 - "$EXT_UUID" <<'PY' 2>/dev/null || true
import ast, subprocess, sys
uuid = sys.argv[1]
r = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                   capture_output=True, text=True)
raw = r.stdout.strip()
if raw.startswith("@as"):
    raw = raw[3:].strip()
try:
    items = list(ast.literal_eval(raw))
except Exception:
    items = []
if uuid in items:
    items.remove(uuid)
    subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions",
                    str(items) if items else "@as []"], check=False)
PY
rm -rf "$HOME/.local/share/gnome-shell/extensions/$EXT_UUID" "$APP_DIR" "$HOME/.cache/voxpop"
rm -f "$IBUS_COMP_DIR/voxpop.xml"
IBUS_COMPONENT_PATH="$IBUS_COMP_DIR:/usr/share/ibus/component" ibus write-cache >/dev/null 2>&1 || true
ibus restart >/dev/null 2>&1 || true
pkill -f '[v]oxpop\.platform\.linux\.ime_engine' 2>/dev/null || true
rm -f "${XDG_RUNTIME_DIR:-/tmp}"/voxpop*.sock

if [ "${1:-}" = "--purge" ]; then
    rm -rf "$HOME/.config/voxpop"
    sudo rm -f /etc/udev/rules.d/60-voxpop-uinput.rules /etc/modules-load.d/voxpop-uinput.conf
    sudo udevadm control --reload-rules
fi
echo "VoxPop removed."
