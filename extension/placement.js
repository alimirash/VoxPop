// Pure overlay placement math shared by the GNOME Shell extension.
//
// The extension imports this module from extension.js; unit tests also load it
// directly with Node, so it must not import GNOME/gi modules.

export const BOTTOM_GAP = 24;
export const OVERLAY_OFFSET_MIN = 0;
export const OVERLAY_OFFSET_MAX = 240;

/**
 * Clamp the user's extra-lift setting (pixels above the safe bottom edge).
 * @param {unknown} value
 * @returns {number}
 */
export function clampOverlayOffset(value) {
    const number = Number(value);
    if (!Number.isFinite(number))
        return OVERLAY_OFFSET_MIN;
    return Math.max(OVERLAY_OFFSET_MIN,
        Math.min(OVERLAY_OFFSET_MAX, Math.round(number)));
}

/**
 * Read a live offset update from an overlay socket message. Returns null for
 * any other message so callers can leave the current offset untouched.
 * @param {unknown} message
 * @returns {number|null}
 */
export function offsetFromMessage(message) {
    if (!message || typeof message !== 'object' || message.type !== 'offset')
        return null;
    return clampOverlayOffset(message.offset);
}

/**
 * Pick the monitor showing the focused window, then the pointer monitor, then
 * the primary monitor. Returns -1 when no usable monitor exists.
 * @param {{focusMonitor?: number, pointerMonitor?: number, primaryIndex?: number, monitorCount?: number}} sources
 * @returns {number}
 */
export function resolveMonitorIndex({
    focusMonitor = -1,
    pointerMonitor = -1,
    primaryIndex = -1,
    monitorCount = 0,
} = {}) {
    const usable = index =>
        Number.isInteger(index) && index >= 0 && index < monitorCount;
    for (const candidate of [focusMonitor, pointerMonitor, primaryIndex]) {
        if (usable(candidate))
            return candidate;
    }
    return -1;
}

/**
 * Shrink a work area for an overlay dock (auto-hide dash-to-dock) that claims
 * no strut and therefore does not appear in getWorkAreaForMonitor().
 * @param {{x: number, y: number, width: number, height: number}} workArea
 * @param {{side: number, x: number, y: number, width: number, height: number, affectsStruts?: boolean}|null} dockExtent
 * @param {number} bottomSide St.Side.BOTTOM
 * @returns {{x: number, y: number, width: number, height: number}}
 */
export function shrinkWorkAreaForDock(workArea, dockExtent, bottomSide) {
    if (!dockExtent || dockExtent.side !== bottomSide || dockExtent.affectsStruts)
        return workArea;
    const reservedTop = dockExtent.y;
    const workAreaBottom = workArea.y + workArea.height;
    if (reservedTop >= workAreaBottom)
        return workArea;
    return {
        x: workArea.x,
        y: workArea.y,
        width: workArea.width,
        height: Math.max(0, reservedTop - workArea.y),
    };
}

/**
 * Center the capsule horizontally in the work area and place it above the
 * panel/dock at the bottom, plus the user's configured extra lift.
 * @param {{x: number, y: number, width: number, height: number}} workArea
 * @param {{width: number, height: number}} capsuleSize
 * @param {{offset?: number, bottomGap?: number}} [options]
 * @returns {{x: number, y: number}}
 */
export function computePlacement(workArea, capsuleSize, options = {}) {
    const bottomGap = options.bottomGap ?? BOTTOM_GAP;
    const offset = clampOverlayOffset(options.offset ?? 0);
    const x = workArea.x + Math.round((workArea.width - capsuleSize.width) / 2);
    const y = workArea.y + workArea.height - capsuleSize.height -
        bottomGap - offset;
    return {
        x: Math.max(workArea.x, x),
        y: Math.max(workArea.y, y),
    };
}
