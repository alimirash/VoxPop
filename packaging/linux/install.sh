#!/usr/bin/env bash
# VoxPop installer for Ubuntu (GNOME, Wayland). Run as your normal user; sudo is used where needed.
set -euo pipefail

[ "$(id -u)" -eq 0 ] && { echo "Run as your normal user, not root (sudo is called when needed)."; exit 1; }

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP_DIR="$HOME/.local/share/voxpop"
BIN_DIR="$HOME/.local/bin"
TINYASR_SRC="${TINYASR_SRC:-$HOME/tinyasr}"
MODELS_SRC="${TINYASR_MODELS_SRC:-$TINYASR_SRC/models}"
EXT_UUID="voxpop-position@local"
EXT_DIR="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"
IBUS_COMP_DIR="$HOME/.local/share/ibus/component"
AUTOSTART=1
[ "${1:-}" = "--no-autostart" ] && AUTOSTART=0

echo "==> System packages"
sudo apt-get update -qq
sudo apt-get install -y python3-venv python3-numpy python3-sounddevice libportaudio2 \
    python3-gi gir1.2-ibus-1.0 ibus gcc libc6-dev \
    wl-clipboard ydotool libxkbcommon0 libegl1 libgl1 libfontconfig1 libdbus-1-3
sudo apt-get install -y python3-pyside6.qtwidgets python3-pyside6.qtnetwork \
    python3-pyside6.qtquick python3-pyside6.qtquickcontrols2 2>/dev/null || true

command -v ydotoold >/dev/null || { echo "ydotoold not found (need ydotool >= 1.0). Install it and re-run."; exit 1; }

echo "==> Migrating legacy VoiceType config/models (if any)"
if [ -d "$HOME/.config/voicetype" ] && [ ! -d "$HOME/.config/voxpop" ]; then
    mkdir -p "$HOME/.config/voxpop"
    [ -f "$HOME/.config/voicetype/config.json" ] && \
        cp "$HOME/.config/voicetype/config.json" "$HOME/.config/voxpop/config.json"
    if [ -f "$HOME/.config/voicetype/env" ]; then
        sed -E 's/^([[:space:]]*)VOICETYPE_/\1VOXPOP_/' "$HOME/.config/voicetype/env" \
            > "$HOME/.config/voxpop/env"
        chmod 600 "$HOME/.config/voxpop/env"
    fi
fi

echo "==> Migrating legacy flat VoxPop install (if any)"
if [ -f "$APP_DIR/app.py" ] || [ -L "$BIN_DIR/voxpop" ]; then
    "$BIN_DIR/voxpop" quit 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pgrep -f "$APP_DIR/app\.py" >/dev/null 2>&1 || break
        sleep 0.1
    done
    pkill -f "$APP_DIR/app\.py" 2>/dev/null || true
    rm -f "$APP_DIR/app.py" "$APP_DIR/config.py" "$APP_DIR/ctl.py" \
          "$APP_DIR/recorder.py" "$APP_DIR/transcriber.py" \
          "$APP_DIR/inserter.py" "$APP_DIR/ui.py"
    # The old installer symlinked ~/.local/bin/voxpop to ctl.py; remove the
    # symlink so the wrapper written below replaces it instead of writing
    # through it.
    if [ -L "$BIN_DIR/voxpop" ]; then
        rm -f "$BIN_DIR/voxpop"
    fi
fi

echo "==> Stopping running VoxPop daemon (if any)"
if [ -x "$BIN_DIR/voxpop" ]; then
    "$BIN_DIR/voxpop" quit 2>/dev/null || true
fi
for _ in 1 2 3 4 5 6 7 8 9 10; do
    pgrep -f '[v]oxpop\.daemon' >/dev/null 2>&1 || break
    sleep 0.1
done
pkill -f '[v]oxpop\.daemon' 2>/dev/null || true

echo "==> App files -> $APP_DIR"
mkdir -p "$APP_DIR/src" "$APP_DIR/native" "$BIN_DIR"
rm -rf "$APP_DIR/src/voxpop"
cp -r "$SRC/src/voxpop" "$APP_DIR/src/voxpop"
find "$APP_DIR/src" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$APP_DIR/src" -type f -name '*.pyc' -delete

cat > "$APP_DIR/run-ime-engine" <<EOF
#!/bin/sh
export PYTHONPATH="$APP_DIR/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 -m voxpop.platform.linux.ime_engine "\$@"
EOF
chmod +x "$APP_DIR/run-ime-engine"

echo "==> Building TinyASR bridge"
if [ -f "$TINYASR_SRC/target/release/libtinyasr.a" ] && [ -f "$TINYASR_SRC/include/tinyasr.h" ]; then
    "$SRC/native/build-bridge.sh" --tinyasr-src "$TINYASR_SRC" --out "$APP_DIR/native/tinyasr_bridge"
elif [ -x "$SRC/native/tinyasr_bridge" ]; then
    echo "TinyASR source tree not found; using prebuilt $SRC/native/tinyasr_bridge"
    install -m 755 "$SRC/native/tinyasr_bridge" "$APP_DIR/native/tinyasr_bridge"
else
    echo "TinyASR not found at $TINYASR_SRC (need target/release/libtinyasr.a and include/tinyasr.h)." >&2
    echo "Set TINYASR_SRC=/path/to/tinyasr and re-run." >&2
    exit 1
fi

echo "==> Local TinyASR models"
mkdir -p "$APP_DIR/models"
if [ -d "$HOME/.local/share/voicetype/models" ]; then
    for f in "$HOME/.local/share/voicetype/models"/*.tzf "$HOME/.local/share/voicetype/models"/silero_vad.onnx; do
        [ -f "$f" ] || continue
        dst="$APP_DIR/models/$(basename "$f")"
        [ -e "$dst" ] || cp "$f" "$dst"
    done
fi
install_model() {
    local gz="$1"
    local dst="$APP_DIR/models/${gz%.gz}"
    local src="$MODELS_SRC/$gz"
    if [ -f "$dst" ]; then
        return 0
    fi
    if [ -f "$src" ]; then
        echo "    decompressing $gz"
        local tmp="$dst.tmp.$$"
        gzip -dc "$src" > "$tmp"
        mv "$tmp" "$dst"
        return 0
    fi
    echo "    downloading $gz (pinned TinyASR revision, SHA-256 verified)"
    PYTHONPATH="$SRC/src" python3 - "$gz" "$APP_DIR/models" <<'PY'
import sys
from voxpop.core import packs

name, dest = sys.argv[1], sys.argv[2]
packs.download_pack(name, models_dir=dest)
PY
}
install_model "fa.tzf.gz"
install_model "en-es-it-pt.tzf.gz"
install_model "tr-az.tzf.gz"
install_model "silero_vad.onnx.gz"

echo "==> Python environment"
python3 -m venv --system-site-packages "$APP_DIR/venv"
PY="$APP_DIR/venv/bin/python"
if ! "$PY" -c "import PySide6.QtWidgets, PySide6.QtNetwork, PySide6.QtQml, PySide6.QtQuick, PySide6.QtQuickControls2" 2>/dev/null; then
    "$PY" -m pip install -q --ignore-installed "PySide6-Essentials==6.11.2"
fi
"$PY" -c "import numpy, sounddevice" 2>/dev/null || "$PY" -m pip install -q numpy sounddevice

cat > "$BIN_DIR/voxpop" <<EOF
#!/bin/sh
export PYTHONPATH="$APP_DIR/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$PY" -m voxpop.cli "\$@"
EOF
chmod +x "$BIN_DIR/voxpop"

echo "==> IBus engine"
VERSION="$(PYTHONPATH="$SRC/src" python3 -c 'import voxpop; print(voxpop.__version__)')"
mkdir -p "$IBUS_COMP_DIR"
cat > "$IBUS_COMP_DIR/voxpop.xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<component>
    <name>org.freedesktop.IBus.VoxPop</name>
    <description>VoxPop live dictation engine</description>
    <exec>$APP_DIR/run-ime-engine</exec>
    <version>$VERSION</version>
    <author>VoxPop</author>
    <license>MIT</license>
    <homepage>https://github.com/alimirash/VoxPop</homepage>
    <textdomain>voxpop</textdomain>
    <engines>
        <engine>
            <name>voxpop</name>
            <language>fa</language>
            <license>MIT</license>
            <author>VoxPop</author>
            <icon>audio-input-microphone</icon>
            <layout>us</layout>
            <longname>VoxPop</longname>
            <description>Live voice dictation</description>
            <rank>1</rank>
        </engine>
    </engines>
</component>
XML
IBUS_COMPONENT_PATH="$IBUS_COMP_DIR:/usr/share/ibus/component" ibus write-cache >/dev/null 2>&1 || true
ibus restart >/dev/null 2>&1 || true
sleep 1
if ! ibus list-engine 2>/dev/null | grep -q '^  voxpop '; then
    echo "WARNING: IBus did not list the voxpop engine. Log out/in once or run:"
    echo "  IBUS_COMPONENT_PATH=$IBUS_COMP_DIR:/usr/share/ibus/component ibus write-cache && ibus restart"
fi

echo "==> uinput access for synthetic paste (ydotool fallback)"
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

echo "==> Icons"
ICON_ROOT="$HOME/.local/share/icons/hicolor"
for size in 16 24 32 48 64 128 256 512; do
    install -Dm644 "$SRC/src/voxpop/ui/assets/png/voxpop-${size}.png" \
        "$ICON_ROOT/${size}x${size}/apps/voxpop.png"
done
install -Dm644 "$SRC/src/voxpop/ui/assets/voxpop-icon.svg" \
    "$ICON_ROOT/scalable/apps/voxpop.svg"
install -Dm644 "$SRC/src/voxpop/ui/assets/voxpop-symbolic.svg" \
    "$ICON_ROOT/scalable/apps/voxpop-symbolic.svg"
gtk-update-icon-cache -q -t "$ICON_ROOT" 2>/dev/null || true

echo "==> Desktop entry / autostart"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/voxpop.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=VoxPop
Comment=Dictate into any app
Exec=$BIN_DIR/voxpop settings
Icon=voxpop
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

echo "==> GNOME Shell overlay extension"
if command -v gnome-extensions >/dev/null 2>&1; then
    gnome-extensions disable "$EXT_UUID" >/dev/null 2>&1 || true
fi
mkdir -p "$EXT_DIR"
cp "$SRC"/extension/* "$EXT_DIR/"
if command -v gnome-extensions >/dev/null 2>&1; then
    if ! gnome-extensions enable "$EXT_UUID" >/dev/null 2>&1; then
        # The running shell has not scanned the new extension yet; add it to the
        # enabled list so it loads automatically after the next login.
        python3 - "$EXT_UUID" <<'PY'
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
if uuid not in items:
    items.append(uuid)
    subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(items)],
                   check=False)
PY
        echo "Extension installed; log out/in once so GNOME Shell can load 'VoxPop Overlay'."
    fi
fi

echo "==> Global shortcut (GNOME custom keybinding)"
PYTHONPATH="$APP_DIR/src" "$PY" -m voxpop.platform.linux.shortcut --apply-shortcut \
    || echo "WARNING: could not set the shortcut. Open 'voxpop settings' to set it."

"$BIN_DIR/voxpop" start || true

cat <<MSG

Done. Press Ctrl+Q anywhere to start dictating live, press it again to finish.
 - Local TinyASR is the default backend (no network requests). Language comes from
   VOXPOP_LANGUAGE in ~/.config/voxpop/env (default fa; use en for English).
 - Existing apps that do not support IBus preedit fall back to pasting on stop.
 - Cloud/OpenAI backend: set VOXPOP_BACKEND=openai in ~/.config/voxpop/env
   and configure the URL in 'voxpop settings'.
 - If the overlay does not appear or typing does not work on first install, log out
   and back in once (GNOME Shell extension / IBus / uinput permissions).
 - Logs: ~/.cache/voxpop/voxpop.log and ~/.cache/voxpop/ime.log
MSG
