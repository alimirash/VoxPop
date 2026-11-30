#!/usr/bin/env bash
# VoxPop installer for Ubuntu (GNOME, Wayland). Run as your normal user; sudo is used where needed.
set -euo pipefail

[ "$(id -u)" -eq 0 ] && { echo "Run as your normal user, not root (sudo is called when needed)."; exit 1; }

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/voxpop"
BIN_DIR="$HOME/.local/bin"
AUTOSTART=1
[ "${1:-}" = "--no-autostart" ] && AUTOSTART=0

echo "==> System packages"
sudo apt-get update -qq
sudo apt-get install -y python3-venv python3-numpy python3-sounddevice libportaudio2 \
    wl-clipboard ydotool libxkbcommon0 libegl1 libgl1 libfontconfig1 libdbus-1-3
sudo apt-get install -y python3-pyside6.qtwidgets python3-pyside6.qtnetwork 2>/dev/null || true

command -v ydotoold >/dev/null || { echo "ydotoold not found (need ydotool >= 1.0). Install it and re-run."; exit 1; }

echo "==> Migrating from the old VoiceType name (if present)"
OLD="$HOME/.local/share/voicetype"
if [ -d "$OLD" ]; then
    "$HOME/.local/bin/voicetype" quit 2>/dev/null || true
    python3 "$OLD/config.py" --remove-shortcut 2>/dev/null || true
    systemctl --user disable --now voicetype-ydotoold.service 2>/dev/null || true
    gnome-extensions disable voicetype-position@local 2>/dev/null || true
    rm -rf "$OLD" "$HOME/.local/share/gnome-shell/extensions/voicetype-position@local" "$HOME/.cache/voicetype"
    rm -f "$HOME/.config/systemd/user/voicetype-ydotoold.service" "$HOME/.config/autostart/voicetype.desktop" \
          "$HOME/.local/share/applications/voicetype.desktop" "$HOME/.local/bin/voicetype"
    sudo rm -f /etc/udev/rules.d/60-voicetype-uinput.rules /etc/modules-load.d/voicetype-uinput.conf
    if [ -d "$HOME/.config/voicetype" ] && [ ! -d "$HOME/.config/voxpop" ]; then
        mv "$HOME/.config/voicetype" "$HOME/.config/voxpop"
        sed -i 's/VOICETYPE_/VOXPOP_/g' "$HOME/.config/voxpop/env" 2>/dev/null || true
    fi
fi

echo "==> App files -> $APP_DIR"
mkdir -p "$APP_DIR" "$BIN_DIR"
cp "$SRC"/{app,config,ctl,recorder,transcriber,inserter,ui}.py "$APP_DIR/"
chmod +x "$APP_DIR/ctl.py"
ln -sf "$APP_DIR/ctl.py" "$BIN_DIR/voxpop"

echo "==> Python environment"
python3 -m venv --system-site-packages "$APP_DIR/venv"
PY="$APP_DIR/venv/bin/python"
"$PY" -c "import PySide6.QtWidgets, PySide6.QtNetwork" 2>/dev/null || "$PY" -m pip install -q PySide6-Essentials
"$PY" -c "import numpy, sounddevice" 2>/dev/null || "$PY" -m pip install -q numpy sounddevice

echo "==> uinput access for synthetic paste (ydotool)"
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' \
    | sudo tee /etc/udev/rules.d/60-voxpop-uinput.rules >/dev/null
echo uinput | sudo tee /etc/modules-load.d/voxpop-uinput.conf >/dev/null
sudo modprobe uinput
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput || true

mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/voxpop-ydotoold.service" <<UNIT
[Unit]
Description=ydotoold for VoxPop

[Service]
ExecStart=$(command -v ydotoold) --socket-path=%t/.ydotool_socket --socket-perm=0600
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now voxpop-ydotoold.service

echo "==> Desktop entry / autostart"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/voxpop.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=VoxPop
Comment=Dictate into any app
Exec=$BIN_DIR/voxpop settings
Icon=audio-input-microphone
Categories=Utility;
Actions=toggle;

[Desktop Action toggle]
Name=Start/stop dictation
Exec=$BIN_DIR/voxpop toggle
DESK
if [ "$AUTOSTART" = 1 ]; then
    mkdir -p "$HOME/.config/autostart"
    cat > "$HOME/.config/autostart/voxpop.desktop" <<AUTO
[Desktop Entry]
Type=Application
Name=VoxPop
Exec=$BIN_DIR/voxpop start
X-GNOME-Autostart-enabled=true
NoDisplay=true
AUTO
fi

echo "==> GNOME Shell extension (bottom-center position)"
EXT="$HOME/.local/share/gnome-shell/extensions/voxpop-position@local"
mkdir -p "$EXT" && cp "$SRC"/extension/* "$EXT/"
gnome-extensions enable voxpop-position@local 2>/dev/null \
    || echo "Extension installed; log out/in, then enable 'VoxPop Position' in Extension Manager."

echo "==> Global shortcut (GNOME custom keybinding)"
python3 "$APP_DIR/config.py" --apply-shortcut \
    || echo "WARNING: could not set the shortcut. Open 'voxpop settings' to set it."

"$BIN_DIR/voxpop" start || true

cat <<MSG

Done. Press Ctrl+Q anywhere to start dictating, press it again to stop and insert.
 - Whisper endpoint (default http://localhost:9000/v1/audio/transcriptions): run 'voxpop settings'
 - If the paste step does nothing right after install, log out and back in once (uinput permissions).
 - Ctrl+Q is also "Quit" in most apps; this shortcut overrides it system-wide. Change it in settings.
 - Logs: ~/.cache/voxpop/voxpop.log
MSG
