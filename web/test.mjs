// Flies the page's meter without the page, as fast as it goes:
//
//     web/build.py && node --test web/test.mjs

import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import { AGENTS, FLIGHT, Mac } from './out/mac.js';
import { HEIGHT, Meter, WIDTH } from './out/meter.js';

const firmware = await readFile(new URL('./out/pipnik.wasm', import.meta.url));
const FRAME = 16;

// A meter and its Mac, with a clock that can be wound forward. It notes what there was to see.
class Desk {
  ms = 1000;
  sent = [];
  heard = [];
  screens = [];

  static async set() {
    const desk = new Desk();
    desk.meter = await Meter.load(firmware, event => {
      desk.heard.push(event);
      desk.mac.hear(event);
    });
    desk.mac = new Mac(message => {
      desk.sent.push(message);
      desk.meter.send(message);
    });
    desk.meter.start(desk.ms);
    return desk;
  }

  wait(seconds, look = () => {}) {
    for (const end = this.ms + seconds * 1000; this.ms < end; this.ms += FRAME) {
      this.mac.tick(this.ms);
      this.meter.tick(this.ms);
      if (this.screens.at(-1) !== this.meter.screen) this.screens.push(this.meter.screen);
      look(this.meter);
    }
  }

  squeeze(times = 1, seconds = 0.1) {
    for (; times > 0; times--) {
      this.meter.press(true, this.ms);
      this.wait(seconds);
      this.meter.press(false, this.ms);
      this.wait(0.1);
    }
    this.wait(0.4);  // it may have been the first of two
  }

  say(command) {
    this.meter.send(command);
    this.meter.tick(this.ms);
    return this.heard.at(-1);
  }
}

test('the flight that goes by itself shows what it is all about', async () => {
  const desk = await Desk.set(), lights = new Set(), stops = new Set();
  let highest = 0;
  for (const [seconds, what] of FLIGHT) {
    desk.wait(seconds, meter => {
      const [r, g, b] = meter.light;
      lights.add(b > 200 ? 'blue' : r > g && r > 0 ? 'orange' : g > 100 ? 'green' : 'none');
      highest = Math.max(highest, meter.height);
      if (meter.height === 1) stops.add(meter.stop);
    });
    if (what === 'squeeze') desk.squeeze();
    else if (what) desk.mac[what]();
  }
  assert.deepEqual(desk.screens, ['parked', 'work', 'ask', 'work', 'parked']);
  assert.deepEqual([...lights].sort(), ['blue', 'green', 'none', 'orange']);
  assert.deepEqual([...stops], [0, 1]);
  assert.equal(highest, 1);
  assert.equal(desk.meter.height, 0);
  assert.deepEqual(desk.heard, [{ ev: 'open' }]);
});

test('the button leads through every page, and back', async () => {
  const desk = await Desk.set();
  desk.wait(2);
  for (const page of ['usage', 'today', 'badges', 'tower', 'oracle', 'parked']) {
    desk.squeeze();
    assert.equal(desk.meter.screen, page);
  }
});

test('a press counts even if it is over before anyone looks', async () => {
  const desk = await Desk.set();
  desk.wait(2);
  desk.squeeze(1, 0);
  assert.equal(desk.meter.screen, 'usage');
});

test('Pip puts on another coat', async () => {
  const desk = await Desk.set();
  desk.wait(2);
  desk.squeeze();
  desk.squeeze();
  const coats = [];
  for (let i = 0; i < 5; i++) {
    desk.squeeze(2);
    coats.push(desk.sent.at(-1).b.c);
  }
  assert.deepEqual(coats, [1, 2, 3, 4, 0]);
});

test('Tower can be played', async () => {
  const desk = await Desk.set();
  desk.wait(2);
  for (let i = 0; i < 4; i++) desk.squeeze();
  desk.squeeze(2);
  assert.equal(desk.say({ cmd: 'hello', id: 1 }).tower.phase > 0, true);
  // Drops each floor when it is right above the tower.
  for (let floor = 0, before = 99; floor < 21;) {
    desk.wait(0.001);
    const { tower } = desk.say({ cmd: 'hello', id: 2 });
    if (Math.abs(tower.off) < 3 && Math.abs(tower.off) <= Math.abs(before) && tower.phase === 1) {
      desk.squeeze(1, 0.05);
      floor++;
    }
    before = tower.off;
  }
  assert.ok(desk.say({ cmd: 'hello', id: 3 }).tower.floors >= 20);
});

test('five agents at once are worth a badge, which is shown once', async () => {
  const desk = await Desk.set();
  desk.wait(1);
  for (let i = 0; i < AGENTS + 2; i++) desk.mac.begin();
  desk.wait(20);
  assert.equal(desk.mac.count('run'), AGENTS);
  assert.deepEqual(desk.screens, ['parked', 'newbadge', 'work']);
  assert.deepEqual(desk.heard, [{ ev: 'badge', n: 1 }]);
  assert.equal('n' in desk.sent.at(-1).a, false);
});

test('time takes it from planet to planet, as far as Saturn', async () => {
  const desk = await Desk.set();
  desk.wait(1);
  assert.equal(desk.mac.toNextStop, 0);
  desk.mac.begin();
  desk.wait(5);
  const minutes = [], stops = [];
  while (desk.mac.toNextStop) {
    minutes.push(desk.mac.toNextStop);
    desk.mac.travel();
    desk.wait(4);
    stops.push(desk.meter.stop);
  }
  assert.deepEqual(minutes, [10, 20, 45, 55]);
  assert.deepEqual(stops, [1, 2, 3, 4]);
});

test('the fourth run to finish after the flight brings a new hat', async () => {
  const desk = await Desk.set();
  for (let i = 0; i < 4; i++) {
    desk.mac.begin();
    desk.wait(5);
    desk.mac.finish();
    desk.wait(9);
  }
  assert.ok(desk.screens.includes('levelup'));
});

test('on the meter it is the evening of today, wherever that is', async () => {
  for (const zone of ['UTC', 'Pacific/Auckland', 'America/Los_Angeles']) {
    process.env.TZ = zone;
    const desk = await Desk.set();
    desk.wait(1);
    const { t, z } = desk.sent[0], shown = new Date((t + z) * 1000);
    assert.deepEqual([shown.getUTCDate(), shown.getUTCHours(), shown.getUTCMinutes()], [new Date().getDate(), 19, 40]);
  }
});

test('it does not lose the link when nothing happens', async () => {
  const desk = await Desk.set();
  desk.wait(120);
  assert.deepEqual(desk.screens, ['parked']);
  assert.ok(desk.sent.length < 20, `${desk.sent.length} messages`);
});

test('the screen lights up and has something on it', async () => {
  const desk = await Desk.set();
  assert.equal(desk.meter.brightness, 0);
  desk.wait(2);
  assert.equal(desk.meter.brightness, 255);
  const colors = new Set(new Uint32Array(desk.meter.picture.slice().buffer));
  assert.equal(desk.meter.picture.length, WIDTH * HEIGHT * 4);
  assert.ok(colors.size > 100);
});

test('its planets are round, with nothing around them', async () => {
  const { meter } = await Desk.set();
  for (let stop = 0; stop < 5; stop++) {
    const [r, width, height] = [40, 180, 100], pixels = meter.planet(stop, r, width, height);
    const alpha = (x, y) => pixels[(y * width + x) * 4 + 3];
    assert.equal(alpha(width / 2, height / 2), 255);
    assert.equal(alpha(width / 2, height / 2 - r + 2), 255);
    assert.equal(alpha(width / 2, height / 2 - r - 2), 0);
    assert.equal(alpha(0, 0), 0);
  }
});
