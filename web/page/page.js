// Puts the meter in the page: its picture into the rocket and next to it, its light into the cloud, its
// button into the fins, and its flight into the sky.

import { AGENTS, FLIGHT, Mac } from './mac.js';
import { HEIGHT, Meter, WIDTH } from './meter.js';
import { Rocket, seen } from './rocket.js';
import { Sky } from './sky.js';

const LARGER = 4;  // pixels of the close-up for each of the display, so that they stay sharp
const TAP = 140;  // milliseconds

const find = selector => document.querySelector(selector);
const flight = find('.flight'), stage = find('.stage'), closeup = find('.closeup'), caption = find('.caption');
const buttons = [...document.querySelectorAll('[data-do]')], fins = find('.fins'), picture = find('.rocket canvas');
const words = [...document.querySelectorAll('.flight :is(h1, h2, p, a)')];
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

let meter, mac, rocket, sky;
let ms = 0;  // on the clock of the meter and its Mac, which stops when nobody can see them
let before;
let running = true, visible = true;
let script = [];  // what still happens by itself, as [when, what]
let yours = false;  // all of that has happened, and nobody has touched anything yet
let letGo = Infinity;  // when a tap that nobody holds is over
let down = false;
let shown = {};  // see `draw`...
let said = '';  // ...and `describe`

const display = document.createElement('canvas');
Object.assign(display, { width: WIDTH, height: HEIGHT });
Object.assign(closeup, { width: WIDTH * LARGER, height: HEIGHT * LARGER });

// ------------------------------------------------------------------ what is going on, in words

const STOPS = [
  'Every project gets a deck, with a kitten at work and how long it has been going.',
  'Ten minutes of work, and there is the Moon. The longer it takes, the further out it gets.',
  'Half an hour, and it is at Mars.',
  'An hour and a quarter: Jupiter.',
  'More than two hours: Saturn, and that is as far as it goes.',
];

const NUMBERS = ['', 'One agent is', 'Two agents are', 'Three agents are', 'Four agents are', 'Five agents are'];

const WORDS = {
  parked: () => yours ? 'Your turn. What happens on the Mac next?'
    : mac.count('ready') ? `${NUMBERS[mac.count('ready')]} done, and ready for another prompt.`
      : 'Nothing is running. The tanks show how much is left of each plan.',
  work: () => !mac.count('run') ? 'All done, so it lands.'
    : meter.height === 1 ? STOPS[meter.stop]
      : mac.agents.some(a => a.state === 'run' && a.asked) ? 'It has its answer, and off it goes again.'
        : 'An agent has started, and off it goes.',
  ask: () => 'An agent needs you. Squeeze the fins, and its app comes to the front.',
  usage: () => 'Every limit in numbers. A bar that is past its white tick is being spent faster than it refills.',
  today: () => 'What your agents got done today. Squeeze twice, and Pip puts on another coat.',
  badges: () => 'Badges, for things worth doing at least once. Five agents at the same time, say.',
  tower: () => 'A game for while the agents work. Squeeze twice to start, and then once for each floor.',
  oracle: () => 'A crystal ball. Think of a question that takes a yes or a no, and squeeze twice.',
  party: () => 'For whenever something works out. It can go at the end of any script.',
  levelup: () => 'Pip gains a level as your agents finish their work, and with some of them comes a hat.',
  newbadge: () => 'A new badge.',
};

function describe() {
  if (!said && !meter.brightness) return;  // the display is only just coming on
  const line = meter.brightness ? WORDS[meter.screen]?.() ?? '' : 'The display is off. Any press brings it back.';
  const minutes = mac.toNextStop;
  const can = {
    begin: mac.count('run') + mac.count('ask') < AGENTS,
    ask: mac.count('run') > 0 && !mac.count('ask'),
    finish: mac.count('run') > 0,
    travel: minutes > 0,
    celebrate: true,
  };
  const now = JSON.stringify([line, minutes, can]);
  if (now === said) return;
  said = now;
  if (caption.textContent !== line) {
    caption.textContent = line;
    arrange();
  }
  for (const button of buttons) button.ariaDisabled = !can[button.dataset.do];
  if (minutes) find('[data-do=travel]').textContent = `${minutes} minutes pass`;
  fins.classList.toggle('wanted', meter.screen === 'ask');
}

// ------------------------------------------------------------------ what can be done

function press(isDown) {
  if (isDown === down) return;
  down = isDown;
  letGo = Infinity;
  meter.press(down, ms);
}

function happen(what) {
  if (what === 'squeeze') {
    press(false);
    press(true);
    letGo = ms + TAP;
  } else if (what) {
    mac[what]();
  }
}

function listen() {
  const takeOver = () => {
    script = [];
    yours = false;
  };
  for (const button of buttons) {
    button.addEventListener('click', () => {
      takeOver();
      if (button.ariaDisabled !== 'true') happen(button.dataset.do);
    });
  }
  for (const grip of [fins, picture]) {
    grip.addEventListener('pointerdown', event => {
      if (event.button || (grip === picture && event.pointerType === 'touch')) return;  // that may be a scroll
      takeOver();
      grip.setPointerCapture(event.pointerId);
      press(true);
    });
    for (const end of ['pointerup', 'pointercancel', 'lostpointercapture']) grip.addEventListener(end, () => press(false));
    grip.addEventListener('contextmenu', event => event.preventDefault());  // which holding it brings up on a phone
  }
  let touched = false;  // Safari says that the click which a touch ends in comes from a mouse
  picture.addEventListener('pointerdown', event => { touched = event.pointerType === 'touch'; });
  picture.addEventListener('click', () => {
    if (!touched) return;
    takeOver();
    happen('squeeze');
  });
  const isKey = event => event.key === ' ' || event.key === 'Enter';
  fins.addEventListener('keydown', event => {
    if (!isKey(event)) return;
    event.preventDefault();
    takeOver();
    if (!event.repeat) press(true);
  });
  fins.addEventListener('keyup', event => {
    if (!isKey(event)) return;
    event.preventDefault();  // or Firefox makes a click of it
    press(false);
  });
  fins.addEventListener('blur', () => press(false));
  // From a screen reader comes a click and nothing else.
  fins.addEventListener('click', event => {
    if (event.detail || down) return;
    takeOver();
    happen('squeeze');
  });
  find('.pause').addEventListener('click', event => {
    running = !running;
    event.target.textContent = running ? 'Pause' : 'Go on';
  });
}

// ------------------------------------------------------------------ what there is to see

function draw(passed) {
  const fresh = meter.tick(ms), color = seen(meter.light), level = (meter.brightness / 255) ** 0.45;
  if (fresh) {
    display.getContext('2d').putImageData(new ImageData(meter.picture, WIDTH, HEIGHT), 0, 0);
    const g = closeup.getContext('2d');
    g.imageSmoothingEnabled = false;
    g.drawImage(display, 0, 0, closeup.width, closeup.height);
  }
  const { height, squeezed } = meter, now = { level, color: String(color), height, squeezed };
  const changed = Object.keys(now).some(key => now[key] !== shown[key]);
  if (fresh || changed) rocket.draw({ screen: display, level, color, height, squeezed });
  if (changed) {
    stage.style.setProperty('--level', level);
    stage.style.setProperty('--light', `rgb(${color.join(' ')})`);
    stage.style.setProperty('--strength', Math.max(...color) / 255);
    document.body.style.setProperty('--height', height);
    shown = now;
  }
  sky.draw(passed, height, meter.stop);
}

function frame(now) {
  requestAnimationFrame(frame);
  const passed = Math.min(now - (before ?? now), 250);
  before = now;
  if (!running || !visible) return;
  ms += passed;
  while (script.length && ms >= script[0][0]) {
    const [, what] = script.shift();
    yours = !what;
    happen(what);
    // As if somebody had used it.
    const button = what === 'squeeze' ? fins : buttons.find(b => b.dataset.do === what);
    button?.animate([{ filter: 'brightness(1.7)' }, { filter: 'none' }], 800);
  }
  if (ms >= letGo) press(false);
  mac.tick(ms);
  draw(passed / 1000);
  describe();
}

// The ground goes to where the rocket stands, the beam from its display to the close-up, and the stars around
// the words.
function arrange() {
  const base = find('.rocket').getBoundingClientRect(), all = flight.getBoundingClientRect(), here = stage.getBoundingClientRect();
  flight.style.setProperty('--ground', `${all.bottom - base.bottom}px`);
  const from = rocket.window, to = closeup.getBoundingClientRect();
  const corners = [[from.right, from.top], [to.left, to.top + 14], [to.left, to.bottom - 14], [from.right, from.bottom]];
  find('.beam polygon').setAttribute('points', corners.map(([x, y]) => `${x - here.left},${y - here.top}`).join(' '));
  sky.words = words.map(element => {
    const text = document.createRange();
    text.selectNodeContents(element);
    const { left, top, right, bottom } = text.getBoundingClientRect();
    return { left: left - all.left, top: top - all.top, right: right - all.left, bottom: bottom - all.top };
  });
}

async function begin() {
  const firmware = fetch('pipnik.wasm').then(r => r.arrayBuffer());
  [meter, rocket] = await Promise.all([
    firmware.then(bytes => Meter.load(bytes, event => mac.hear(event))),
    Rocket.load(picture),
  ]);
  mac = new Mac(message => meter.send(message));
  sky = new Sky(find('.sky'), meter, still);
  meter.start(ms);
  if (!still) FLIGHT.reduce((at, [seconds, what]) => (script.push([at + seconds * 1000, what]), at + seconds * 1000), 0);
  listen();
  new ResizeObserver(arrange).observe(flight);
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; }).observe(stage);
  flight.classList.add('ready');
  requestAnimationFrame(frame);
}

begin().catch(error => {
  caption.textContent = 'It does not start in this browser. The repository has a film of it.';
  throw error;
});
