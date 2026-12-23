// The sky behind the rocket. It does what the one in the rocket's own window does, see
// firmware/src/ui_ship.cpp: on the way up the evening turns into space, the hills drop away, clouds go by
// and the stars start to stream, and at every stop there is another planet.

const PACES = [7, 20, 90];  // of the stars, far and near, in pixels a second
const JUMP = 2.4;  // seconds from one planet to the next
const SIZES = [1, 0.72, 0.78, 1, 0.6];  // of the planets, from the Earth to Saturn
const WIDE = 4.4, TALL = 2.4;  // their pictures, for a planet of 1; Saturn's ring needs the room
const DIM = 28;  // pixels around words in which a star fades, as it would look like a full stop among them

// Always the same numbers, from 0 to 1.
function* numbers(seed) {
  for (;;) {
    seed = Math.imul(seed ^ seed >>> 15, 0x2c1b3c6d) + 0x6d2b79f5 | 0;
    yield ((seed ^ seed >>> 14) >>> 0) / 2 ** 32;
  }
}

export class Sky {
  words = [];  // where there are any, as { left, top, right, bottom }

  #element;
  #meter;
  #still;
  #stars;
  #planet;
  #planets = new Map();
  #stop = 0;  // the planet that is there...
  #jump = 1;  // ...and how far it has come from the one before
  #flown = 0;
  #height = -1;

  // With `still`, nothing moves: one sky fades into the other.
  constructor(element, meter, still) {
    this.#element = element;
    this.#meter = meter;
    this.#still = still;
    this.#stars = element.querySelector('.stars').getContext('2d');
    this.#planet = element.querySelector('.planet');
    const next = numbers(7);
    const some = (count, make) => Array.from({ length: count }, (_, i) => make(i, () => next.next().value));
    this.stars = some(170, (i, one) => ({ x: one(), y: one(), depth: i % 7 === 0 ? 2 : i % 2, twinkle: one() * 9 }));
    this.clouds = some(8, (i, one) => ({ x: one(), radii: [one(), one(), one()] }));
  }

  // `passed` is in seconds.
  draw(passed, height, stop) {
    const { clientWidth: width, clientHeight: tall } = this.#element, sharp = Math.min(2, devicePixelRatio);
    const canvas = this.#stars.canvas;
    if (canvas.width !== Math.round(width * sharp) || canvas.height !== Math.round(tall * sharp)) {
      Object.assign(canvas, { width: Math.round(width * sharp), height: Math.round(tall * sharp) });
      this.#planets.clear();
    }
    const climbing = Math.abs(height - this.#height) / Math.max(passed, 0.001);
    this.#height = height;
    this.#travel(passed, height, stop);
    const jumping = this.#jump < 1 ? 4 * this.#jump * (1 - this.#jump) : 0;
    const speed = this.#still ? 0 : height * (1 + 9 * jumping) + 6 * climbing;
    this.#flown += passed * speed;
    this.#stars.setTransform(sharp, 0, 0, sharp, 0, 0);
    this.#stars.clearRect(0, 0, width, tall);
    this.#drawStars(width, tall, height, speed);
    if (!this.#still && height > 0 && height < 1) this.#drawClouds(width, tall, height);
  }

  #drawStars(width, tall, height, speed) {
    const g = this.#stars, now = performance.now() / 1000;
    for (const { x, y, depth, twinkle } of this.stars) {
      const at = (y + this.#flown * PACES[depth] / tall) % 1;
      const dusk = Math.max(0, 0.85 - at * 1.7);  // on the pad, only high up
      const left = x * width, top = at * (tall + 60) - 60;
      const alpha = (dusk + (1 - dusk) * height) * [0.45, 0.75, 1][depth] * this.#clear(left, top);
      if (alpha < 0.02) continue;
      g.globalAlpha = !this.#still && Math.floor(now * 2.5 + twinkle * 9) % 9 === 0 ? alpha * 0.4 : alpha;
      g.fillStyle = depth === 2 ? '#e8ecff' : '#c3c8ee';
      const long = 1 + PACES[depth] * Math.min(speed, 8) / 45;
      g.fillRect(left, top, depth === 2 ? 2 : 1.4, Math.max(1.4, depth === 2 ? long : 0));
    }
    g.globalAlpha = 1;
  }

  // 0 among the words, and 1 well away from them.
  #clear(x, y) {
    const away = this.words.map(({ left, top, right, bottom }) => Math.max(left - x, x - right, top - y, y - bottom));
    return Math.min(1, Math.max(0, Math.min(...away) / DIM));
  }

  // Eight puffs, one after the other.
  #drawClouds(width, tall, height) {
    const g = this.#stars;
    this.clouds.forEach(({ x, radii }, i) => {
      const y = (height * 3.2 - 0.7 - 0.2 * i) * tall;
      g.fillStyle = `rgb(${240 - 150 * height} ${222 - 160 * height} ${238 - 90 * height} / ${0.5 - 0.2 * height})`;
      g.beginPath();
      radii.forEach((r, k) => {
        const radius = 34 + 46 * r - 12 * Math.abs(k - 1), cx = x * width + (k - 1) * 62, cy = y + Math.abs(k - 1) * 16;
        g.moveTo(cx + radius, cy);
        g.arc(cx, cy, radius, 0, 7);
      });
      g.fill();
    });
  }

  // Brings the planet of this stop, and takes away the one before.
  #travel(passed, height, stop) {
    if (stop !== this.#stop && (this.#jump >= 1 || height === 0)) {
      this.#jump = this.#still || height < 1 ? 1 : 0;
      if (this.#jump) this.#show(stop);
      this.#stop = stop;
    }
    if (!this.#planet.dataset.stop) this.#show(this.#stop);
    this.#jump = Math.min(1, this.#jump + passed / JUMP);
    const arriving = this.#jump > 0.45, left = (1 - this.#jump) / 0.55;
    if (arriving && Number(this.#planet.dataset.stop) !== this.#stop) this.#show(this.#stop);
    // In planets: below its place on the way out, and above it on the way in.
    const off = this.#still ? 0 : arriving ? -(left * left) - (1 - height) : this.#jump / 0.45;
    this.#planet.style.setProperty('--off', off);
  }

  #show(stop) {
    if (!this.#planets.has(stop)) {
      const size = this.#planet.clientHeight / TALL * SIZES[stop] * Math.min(2, devicePixelRatio) * 1.5;  // drawn larger, for smooth edges
      const r = Math.max(8, Math.round(size)), width = Math.ceil(r * WIDE / SIZES[stop]), height = Math.ceil(r * TALL / SIZES[stop]);
      const pixels = this.#meter.planet(stop, r, width, height);
      this.#planets.set(stop, new ImageData(new Uint8ClampedArray(pixels), width, height));
    }
    const picture = this.#planets.get(stop);
    Object.assign(this.#planet, { width: picture.width, height: picture.height });
    this.#planet.getContext('2d').putImageData(picture, 0, 0);
    this.#planet.dataset.stop = stop;
  }
}
