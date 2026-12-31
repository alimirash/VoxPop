import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {
    clampOverlayOffset,
    computePlacement,
    offsetFromMessage,
    resolveMonitorIndex,
    shrinkWorkAreaForDock,
} from './placement.js';

const TICK_MS = 50;
const BARS = [0.45, 0.7, 1, 0.8, 1, 0.65, 0.4];

function currentLanguage() {
    try {
        const path = GLib.build_filenamev([GLib.get_user_config_dir(), 'voxpop', 'env']);
        const [, bytes] = GLib.file_get_contents(path);
        const text = new TextDecoder().decode(bytes);
        const found = text.match(/^[ \t]*VOXPOP_LANGUAGE[ \t]*=[ \t]*["']?([A-Za-z0-9_-]+)/m);
        return (found?.[1] || 'fa').toUpperCase();
    } catch (e) {
        return 'FA';
    }
}

function currentOverlayOffset() {
    try {
        const path = GLib.build_filenamev([GLib.get_user_config_dir(), 'voxpop', 'config.json']);
        const [, bytes] = GLib.file_get_contents(path);
        const config = JSON.parse(new TextDecoder().decode(bytes));
        return clampOverlayOffset(config?.overlay_offset);
    } catch (e) {
        return 0;
    }
}

class VoxPopOverlay {
    constructor() {
        this._visible = false;
        this._state = 'recording';
        this._message = '';
        this._level = 0;
        this._tickId = 0;
        this._monitorIndex = -1;
        this._offset = null;
        this._struts = null;
        this._strutsUpdatedId = 0;

        // Non-reactive, non-focusable shell actor: it never takes focus or input.
        this._box = new St.BoxLayout({
            style_class: 'voxpop-pill',
            reactive: false,
            can_focus: false,
            track_hover: false,
        });
        this._box.set_opacity(0);

        const center = Clutter.ActorAlign.CENTER;
        this._mic = new St.Icon({
            icon_name: 'audio-input-microphone-symbolic',
            style_class: 'voxpop-mic',
            y_align: center,
        });
        this._wave = new St.BoxLayout({style_class: 'voxpop-wave', y_align: center});
        this._bars = BARS.map(() => {
            const bar = new St.Widget({style_class: 'voxpop-bar', y_align: center, height: 4});
            this._wave.add_child(bar);
            return bar;
        });
        this._title = new St.Label({style_class: 'voxpop-title', y_align: center});
        this._title.clutter_text.set_ellipsize(Pango.EllipsizeMode.END);
        this._lang = new St.Label({style_class: 'voxpop-lang', y_align: center});
        for (const child of [this._mic, this._wave, this._title, this._lang])
            this._box.add_child(child);

        this._box.hide();
        Main.layoutManager.addChrome(this._box, {
            affectsStruts: false,
            trackFullscreen: false,
        });
        this._widthId = this._box.connect('notify::width', () => this._reposition());
        this._heightId = this._box.connect('notify::height', () => this._reposition());
        this._monitorsId = Main.layoutManager.connect('monitors-changed', () => {
            this._monitorIndex = this._resolveMonitorIndex();
            this._reposition();
        });
        this._workareasId = global.display.connect('workareas-changed', () => this._reposition());
        this._extensionsChangedId = Main.extensionManager.connect(
            'extension-state-changed', () => this._syncDockStruts());
        this._syncDockStruts();
    }

    _syncDockStruts() {
        if (this._struts && this._strutsUpdatedId) {
            try {
                this._struts.disconnect(this._strutsUpdatedId);
            } catch (e) {
                // The dock already destroyed its struts object.
            }
        }
        this._struts = null;
        this._strutsUpdatedId = 0;
        const struts = Main.layoutManager.dashToDockStruts;
        if (!struts)
            return;
        this._struts = struts;
        this._strutsUpdatedId = struts.connect('updated', () => this._reposition());
    }

    destroy() {
        this._stopTick();
        if (this._monitorsId) {
            Main.layoutManager.disconnect(this._monitorsId);
            this._monitorsId = 0;
        }
        if (this._workareasId) {
            global.display.disconnect(this._workareasId);
            this._workareasId = 0;
        }
        if (this._extensionsChangedId) {
            Main.extensionManager.disconnect(this._extensionsChangedId);
            this._extensionsChangedId = 0;
        }
        if (this._struts && this._strutsUpdatedId) {
            try {
                this._struts.disconnect(this._strutsUpdatedId);
            } catch (e) {
                // Already destroyed.
            }
        }
        this._struts = null;
        this._strutsUpdatedId = 0;
        if (this._box) {
            if (this._widthId)
                this._box.disconnect(this._widthId);
            if (this._heightId)
                this._box.disconnect(this._heightId);
            this._widthId = 0;
            this._heightId = 0;
            Main.layoutManager.removeChrome(this._box);
            this._box.destroy();
            this._box = null;
        }
    }

    _resolveMonitorIndex() {
        const focusWindow = global.display.focus_window;
        return resolveMonitorIndex({
            focusMonitor: focusWindow?.get_monitor?.() ?? -1,
            pointerMonitor: global.display.get_current_monitor?.() ?? -1,
            primaryIndex: Main.layoutManager.primaryIndex,
            monitorCount: Main.layoutManager.monitors?.length ?? 0,
        });
    }

    handleMessage(msg) {
        if (!msg || typeof msg !== 'object')
            return;
        switch (msg.type) {
        case 'show':
            this._show(msg.state || 'recording', msg.message || '');
            break;
        case 'state':
            this._setState(msg.state || 'recording', msg.message ?? '');
            break;
        case 'level':
            this._level = Math.max(0, Math.min(1, Number(msg.level) || 0));
            if (this._visible && this._state === 'recording')
                this._updateTick();
            break;
        case 'offset': {
            const offset = offsetFromMessage(msg);
            if (offset !== null) {
                this._offset = offset;
                this._reposition();
            }
            break;
        }
        case 'error':
            this._show('error', msg.message || 'Error');
            break;
        case 'hide':
            this.hide();
            break;
        }
    }

    _show(state, message) {
        this._state = state;
        this._message = message;
        this._visible = true;
        this._monitorIndex = this._resolveMonitorIndex();
        this._offset = null;
        this._lang.text = currentLanguage();
        this._applyState();
        this._box.show();
        this._box.opacity = 255;
        this._reposition();
    }

    _setState(state, message) {
        if (!this._visible) {
            this._show(state, message);
            return;
        }
        this._state = state;
        if (message !== '')
            this._message = message;
        else if (state !== 'recording' || this._message === 'Paste on stop')
            this._message = '';
        this._applyState();
    }

    _applyState() {
        const fallback = {recording: '', processing: 'Transcribing…', success: 'Done'};
        const title = this._message || (this._state in fallback ? fallback[this._state] : 'Error');
        this._title.text = title;
        this._title.visible = title !== '';
        this._wave.visible = this._state === 'recording';
        this._mic.style_class = `voxpop-mic ${this._state}`;
        if (this._state === 'recording') {
            this._ensureTick();
            this._updateTick();
        } else {
            this._stopTick();
        }
        this._reposition();
    }

    _ensureTick() {
        if (!this._tickId && this._visible) {
            this._tickId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, TICK_MS, () => {
                if (!this._visible || this._state !== 'recording') {
                    this._tickId = 0;
                    return GLib.SOURCE_REMOVE;
                }
                this._updateTick();
                return GLib.SOURCE_CONTINUE;
            });
        }
    }

    _stopTick() {
        if (this._tickId) {
            GLib.source_remove(this._tickId);
            this._tickId = 0;
        }
    }

    _updateTick() {
        if (!this._box || this._state !== 'recording')
            return;
        const now = GLib.get_monotonic_time() / 1e6;
        this._bars.forEach((bar, i) => {
            const wobble = 0.65 + 0.35 * Math.sin(now * 11 + i * 1.7);
            bar.height = Math.round(4 + 18 * Math.sqrt(this._level) * BARS[i] * wobble);
        });
    }

    _workAreaForMonitor(index) {
        const monitors = Main.layoutManager.monitors ?? [];
        const fallback = monitors[index] ?? Main.layoutManager.primaryMonitor;
        if (!fallback)
            return null;
        let workArea = fallback;
        try {
            const rect = Main.layoutManager.getWorkAreaForMonitor(index);
            if (rect)
                workArea = {x: rect.x, y: rect.y, width: rect.width, height: rect.height};
        } catch (e) {
            // Fall back to the raw monitor rectangle.
        }
        const dock = Main.layoutManager.dashToDockStruts?.monitors?.[index] ?? null;
        return shrinkWorkAreaForDock(workArea, dock, St.Side.BOTTOM);
    }

    _reposition() {
        if (!this._box)
            return;
        const monitors = Main.layoutManager.monitors ?? [];
        if (this._monitorIndex < 0 || this._monitorIndex >= monitors.length)
            this._monitorIndex = this._resolveMonitorIndex();
        const index = this._monitorIndex >= 0
            ? this._monitorIndex
            : Main.layoutManager.primaryIndex;
        const workArea = this._workAreaForMonitor(index);
        if (!workArea)
            return;
        const offset = this._offset ?? currentOverlayOffset();
        const position = computePlacement(
            workArea,
            {width: this._box.width, height: this._box.height},
            {offset});
        this._box.set_position(position.x, position.y);
    }

    hide() {
        this._visible = false;
        this._monitorIndex = -1;
        this._stopTick();
        if (this._box) {
            this._box.hide();
            this._box.opacity = 0;
        }
    }
}

class OverlaySocket {
    constructor(path, onMessage) {
        this._path = path;
        this._onMessage = onMessage;
        this._cancellable = new Gio.Cancellable();
        this._conn = null;
        this._stream = null;
        this._retryId = 0;
        this._closed = false;
    }

    connect() {
        if (this._closed)
            return;
        const client = new Gio.SocketClient();
        const addr = new Gio.UnixSocketAddress({path: this._path});
        client.connect_async(addr, this._cancellable, (c, res) => {
            if (this._closed)
                return;
            let conn;
            try {
                conn = c.connect_finish(res);
            } catch (e) {
                this._scheduleRetry();
                return;
            }
            this._conn = conn;
            this._stream = new Gio.DataInputStream({
                base_stream: conn.get_input_stream(),
                close_base_stream: true,
            });
            this._readLine();
        });
    }

    _scheduleRetry() {
        if (this._closed || this._retryId)
            return;
        this._retryId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1000, () => {
            this._retryId = 0;
            this.connect();
            return GLib.SOURCE_REMOVE;
        });
    }

    _readLine() {
        const stream = this._stream;
        if (!stream || this._closed)
            return;
        stream.read_line_async(GLib.PRIORITY_DEFAULT, this._cancellable, (s, res) => {
            let line = null;
            try {
                [line] = s.read_line_finish_utf8(res);
            } catch (e) {
                this._onDisconnected();
                return;
            }
            if (line === null) {
                this._onDisconnected();
                return;
            }
            if (line.trim()) {
                try {
                    this._onMessage(JSON.parse(line));
                } catch (e) {
                    console.warn(`voxpop-overlay: bad message: ${e}`);
                }
            }
            if (this._stream)
                this._readLine();
        });
    }

    _onDisconnected() {
        try {
            this._stream?.close(null);
        } catch (e) {
            // already closed
        }
        try {
            this._conn?.close(null);
        } catch (e) {
            // already closed
        }
        this._stream = null;
        this._conn = null;
        this._scheduleRetry();
    }

    destroy() {
        this._closed = true;
        if (this._retryId) {
            GLib.source_remove(this._retryId);
            this._retryId = 0;
        }
        this._cancellable.cancel();
        try {
            this._stream?.close(null);
        } catch (e) {
            // ignore
        }
        try {
            this._conn?.close(null);
        } catch (e) {
            // ignore
        }
        this._stream = null;
        this._conn = null;
    }
}

export default class VoxPopOverlayExtension extends Extension {
    enable() {
        this._theme = St.ThemeContext.get_for_stage(global.stage).get_theme();
        this._css = this.dir.get_child('stylesheet.css');
        if (this._css.query_exists(null))
            this._theme.load_stylesheet(this._css);

        this._overlay = new VoxPopOverlay();
        const runtime = GLib.getenv('XDG_RUNTIME_DIR') || '/tmp';
        this._socketPath = GLib.build_filenamev([runtime, 'voxpop-overlay.sock']);
        this._client = new OverlaySocket(this._socketPath, msg => this._overlay?.handleMessage(msg));
        this._client.connect();
    }

    disable() {
        this._client?.destroy();
        this._client = null;
        this._overlay?.destroy();
        this._overlay = null;
        if (this._css && this._theme)
            this._theme.unload_stylesheet(this._css);
        this._css = null;
        this._theme = null;
        this._socketPath = null;
    }
}
