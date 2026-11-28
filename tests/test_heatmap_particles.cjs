/* Exercise the shipped spring/lifecycle code without Anki or a browser. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function fixture(reduced = false, locations = [10, 30, 100]) {
    const frames = new Map();
    let id = 0, clock = 0, layoutReads = 0, homeReads = 0, paints = 0;
    const target = () => ({
        handlers: new Map(),
        addEventListener(name, fn) { this.handlers.set(name, fn); },
        removeEventListener(name) { this.handlers.delete(name); }
    });
    const document = Object.assign(target(), { hidden: false, documentElement: {} });
    const motion = Object.assign(target(), { matches: reduced });
    // The heatmap's symbol layer: it owns the drawn symbols and their homes.
    const offsets = locations.map(() => ({ dx: 0, dy: 0 }));
    const grid = Object.assign(target(), {
        isConnected: true,
        getBoundingClientRect: () => { layoutReads++; return { left: 0, top: 0, width: 4000, height: 100 }; }
    });
    const layer = {
        element: grid,
        homes: () => { homeReads++; return locations.map(x => ({ x: x + 5, y: 35 })); },
        move(index, dx, dy) { offsets[index] = { dx, dy }; },
        paint() { paints++; }
    };
    const observers = [];
    class Observer {
        constructor(fn) { this.fn = fn; this.disconnected = false; observers.push(this); }
        observe() {}
        disconnect() { this.disconnected = true; }
    }
    const context = {
        window: { matchMedia: () => motion }, document,
        ResizeObserver: Observer, IntersectionObserver: Observer, MutationObserver: Observer,
        requestAnimationFrame(fn) { frames.set(++id, fn); return id; },
        cancelAnimationFrame(key) { frames.delete(key); }
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../web/Particles.js'), 'utf8'), context);
    const particles = new context.window.OnigiriParticles.Particles(layer);
    const step = () => {
        const callbacks = [...frames.values()]; frames.clear(); clock += 16.67;
        callbacks.forEach(fn => fn(clock));
    };
    step();
    const moved = i => offsets[i].dx !== 0 || offsets[i].dy !== 0;
    return {
        particles, grid, offsets, moved, motion, document, observers, frames, step,
        layoutReads: () => layoutReads, homeReads: () => homeReads, paints: () => paints
    };
}

const f = fixture();
assert.equal(f.particles.dots.length, 3, 'one moving object per original day symbol');
f.grid.handlers.get('pointermove')({ clientX: 20, clientY: 35, pointerType: 'mouse' });
f.step();
assert.ok(f.moved(0), 'hover moves the nearby symbol');
assert.equal(f.moved(2), false, 'distant days remain unchanged');
for (let i = 0; i < 600 && f.frames.size; i++) f.step();
assert.equal(f.frames.size, 0, 'stationary hover settles without a permanent loop');
f.grid.handlers.get('pointermove')({ clientX: 35, clientY: 35, pointerType: 'mouse' });
assert.ok(f.frames.size, 'moving the pointer wakes the loop again');
f.grid.handlers.get('pointerleave')();
for (let i = 0; i < 600 && f.frames.size; i++) f.step();
assert.equal(f.frames.size, 0, 'spring loop stops when settled');
assert.ok(f.offsets.every((_, i) => !f.moved(i)), 'all symbols return to their exact homes');

f.grid.handlers.get('pointerdown')({ clientX: 20, clientY: 35 });
f.step();
assert.ok(f.moved(0), 'press sends a shockwave through symbols');
f.document.hidden = true;
f.document.handlers.get('visibilitychange')();
assert.equal(f.frames.size, 0, 'hidden document stops animating');
assert.ok(f.offsets.every((_, i) => !f.moved(i)), 'hiding resets symbols');
f.particles.destroy();
assert.equal(f.grid.handlers.size, 0, 'destroy removes pointer listeners');
assert.equal(f.document.handlers.size, 0, 'destroy removes document listener');
assert.ok(f.observers.every(o => o.disconnected), 'destroy releases all observers');

const r = fixture(true);
assert.equal(r.frames.size, 0, 'initial reduced motion remains static');
r.grid.handlers.get('pointermove')({ clientX: 20, clientY: 35, pointerType: 'mouse' });
assert.equal(r.frames.size, 0);
r.motion.matches = false;
r.motion.handlers.get('change')();
r.step();
assert.equal(r.particles.dots.length, 3, 'motion can be enabled without rebuilding');
r.grid.handlers.get('pointermove')({ clientX: 20, clientY: 35, pointerType: 'mouse' });
r.step();
r.motion.matches = true;
r.motion.handlers.get('change')();
assert.ok(r.offsets.every((_, i) => !r.moved(i)), 'live reduced motion restores original symbols');
assert.equal(r.frames.size, 0);
r.particles.destroy();
const large = fixture(false, Array.from({ length: 365 }, (_, i) => i * 10));
const readsBefore = large.layoutReads();
for (let i = 0; i < 100; i++) {
    large.grid.handlers.get('pointermove')({ clientX: 200 + i, clientY: 35, pointerType: 'mouse' });
}
assert.equal(large.frames.size, 1, '100 pointer events produce one scheduled frame');
assert.equal(large.layoutReads(), readsBefore, 'pointer handlers do not force layout');
large.step();
assert.equal(large.layoutReads(), readsBefore + 1, 'one layout read per pointer frame');
assert.ok(large.particles.active.size < 20, 'full year updates only nearby day symbols');
assert.equal(large.moved(300), false, 'distant symbols never move');
large.grid.handlers.get('pointerleave')();
for (let i = 0; i < 600 && large.frames.size; i++) large.step();
assert.equal(large.particles.active.size, 0, 'settled symbols leave the active set');
assert.ok(large.offsets.every((_, i) => !large.moved(i)), 'every symbol is back home after settling');
assert.ok(large.paints() > 0, 'motion is painted through the symbol layer');
assert.equal(large.homeReads(), 1, 'homes come from the layer once, not from per-cell layout reads');
large.particles.destroy();
console.log('PASS: layer-drawn symbols, repulsion, shockwave, spring settling, reduced motion and cleanup');
