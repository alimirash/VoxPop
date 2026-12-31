import assert from 'node:assert/strict';
import {
    BOTTOM_GAP,
    clampOverlayOffset,
    computePlacement,
    resolveMonitorIndex,
    shrinkWorkAreaForDock,
    offsetFromMessage,
} from '../extension/placement.js';

// Work area excludes a fixed bottom dock (e.g. monitor 1920x1080, dock 80px,
// top panel 32px): the capsule must sit above the work-area bottom edge.
const workArea = {x: 0, y: 32, width: 1920, height: 1080 - 32 - 80};
assert.deepEqual(
    computePlacement(workArea, {width: 360, height: 40}, {offset: 0}),
    {x: 780, y: 32 + 968 - 40 - BOTTOM_GAP},
);

// Extra user offset lifts the capsule without exceeding the work area top.
const lifted = computePlacement(workArea, {width: 360, height: 40}, {offset: 64});
assert.equal(lifted.y, computePlacement(workArea, {width: 360, height: 40}).y - 64);
assert.equal(
    computePlacement({x: 0, y: 0, width: 400, height: 100},
        {width: 360, height: 40}, {offset: 240}).y,
    0,
);

// A bottom auto-hide dock without struts shrinks the work area; a top dock
// or a fixed dock with real struts is left to the work area itself.
const base = {x: 0, y: 0, width: 1000, height: 800};
const bottomDock = {side: 4, x: 0, y: 730, width: 1000, height: 70, affectsStruts: false};
assert.deepEqual(shrinkWorkAreaForDock(base, bottomDock, 4),
    {x: 0, y: 0, width: 1000, height: 730});
assert.equal(shrinkWorkAreaForDock(base, {...bottomDock, affectsStruts: true}, 4), base);
assert.equal(shrinkWorkAreaForDock(base, {...bottomDock, side: 2}, 4), base);
assert.equal(shrinkWorkAreaForDock(base, null, 4), base);

// Focused monitor wins, pointer is next, primary is the fallback, invalid
// indices are ignored.
assert.equal(resolveMonitorIndex({
    focusMonitor: 1, pointerMonitor: 0, primaryIndex: 0, monitorCount: 2,
}), 1);
assert.equal(resolveMonitorIndex({
    focusMonitor: -1, pointerMonitor: 1, primaryIndex: 0, monitorCount: 2,
}), 1);
assert.equal(resolveMonitorIndex({
    focusMonitor: 9, pointerMonitor: -1, primaryIndex: 0, monitorCount: 2,
}), 0);
assert.equal(resolveMonitorIndex({monitorCount: 0}), -1);

assert.equal(clampOverlayOffset(-50), 0);
assert.equal(clampOverlayOffset(999), 240);
assert.equal(clampOverlayOffset('not a number'), 0);
assert.equal(clampOverlayOffset('on'), 0);
assert.equal(clampOverlayOffset(63.6), 64);

assert.equal(offsetFromMessage({type: 'offset', offset: 88}), 88);
assert.equal(offsetFromMessage({type: 'offset', offset: 999}), 240);
assert.equal(offsetFromMessage({type: 'level', level: 1}), null);
assert.equal(offsetFromMessage(null), null);

console.log('placement tests passed');
