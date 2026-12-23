// The printed rocket, in the three layers that case/pictures.py has drawn, with the meter's screen in it
// and its light in the cloud.

const SCREEN = [0.38559, 0.3227, 0.22882, 0.23845];  // left, top, width and height; case/pictures.py prints them
const TRAVEL = 11;  // how far the fins go in, a little over a millimetre
const DARKER = 0.42;  // without the evening sun, in space

const load = async name => createImageBitmap(await (await fetch(name)).blob());

// What the light looks like: its blue has some green in it, as its green has blue, and twice the power
// does not look twice as bright. In red, green and blue, 0 to 255.
export function seen([r, g, b]) {
  const parts = [r + 0.02 * b, g + 0.05 * r + 0.16 * b, b + 0.18 * g];
  return parts.map(v => Math.round(255 * Math.min(1, v * 1.6 / 255) ** 0.6));
}

function blank(width, height) {
  const canvas = document.createElement('canvas');
  Object.assign(canvas, { width, height });
  return canvas.getContext('2d');
}

export class Rocket {
  #to;
  #body;
  #fins;
  #glow;  // how much of the light gets where, as the opacity of...
  #tint;  // ...a picture in its colour
  #squeezed = 0;

  static async load(canvas) {
    const rocket = new Rocket();
    const [body, fins, glow] = await Promise.all(['rocket.webp', 'fins.webp', 'glow.webp'].map(load));
    Object.assign(canvas, { width: body.width, height: body.height });
    rocket.#to = canvas.getContext('2d');
    rocket.#body = body;
    rocket.#fins = fins;
    rocket.#glow = blank(body.width, body.height);
    rocket.#tint = blank(body.width, body.height);
    rocket.#glow.drawImage(glow, 0, 0);
    const picture = rocket.#glow.getImageData(0, 0, body.width, body.height);
    for (let i = 0; i < picture.data.length; i += 4) picture.data[i + 3] = picture.data[i];
    rocket.#glow.putImageData(picture, 0, 0);
    return rocket;
  }

  // `screen` is a canvas with what the meter shows, `level` how bright that is, 0 to 1, and `color` that of
  // the light, see above. `height` goes from 0 on the pad to 1 in space.
  draw({ screen, level, color, height, squeezed }) {
    const to = this.#to, { width, height: tall } = to.canvas, half = width / 2;
    this.#squeezed += (squeezed - this.#squeezed) * 0.6;
    const inward = this.#squeezed * TRAVEL;
    to.clearRect(0, 0, width, tall);
    to.drawImage(this.#fins, 0, 0, half, tall, inward, 0, half, tall);
    to.drawImage(this.#fins, half, 0, half, tall, half - inward, 0, half, tall);
    to.drawImage(this.#body, 0, 0);
    to.globalCompositeOperation = 'source-atop';
    to.fillStyle = `rgb(8 10 40 / ${DARKER * height})`;
    to.fillRect(0, 0, width, tall);
    const strength = Math.max(...color) / 255;
    if (strength) {
      this.#paint('#000');
      to.globalAlpha = 0.6 * strength;
      to.drawImage(this.#tint.canvas, 0, 0);
      this.#paint(`rgb(${color.join(' ')})`);
      to.globalAlpha = 1;
      to.globalCompositeOperation = 'screen';
      to.drawImage(this.#tint.canvas, 0, 0);
    }
    // The screen goes behind all that, where there is a hole for it.
    const place = SCREEN.map((v, i) => v * (i % 2 ? tall : width));
    to.globalCompositeOperation = 'destination-over';
    to.globalAlpha = level;
    to.drawImage(screen, ...place);
    to.globalAlpha = 1;
    to.fillStyle = '#05060f';
    to.fillRect(...place);
    to.globalCompositeOperation = 'source-over';
  }

  // Where its screen is in the page.
  get window() {
    const { left, top, width, height } = this.#to.canvas.getBoundingClientRect(), [x, y, w, h] = SCREEN;
    return { left: left + x * width, top: top + y * height, right: left + (x + w) * width, bottom: top + (y + h) * height };
  }

  #paint(color) {
    const tint = this.#tint, { width, height } = tint.canvas;
    tint.globalCompositeOperation = 'copy';
    tint.drawImage(this.#glow.canvas, 0, 0);
    tint.globalCompositeOperation = 'source-in';
    tint.fillStyle = color;
    tint.fillRect(0, 0, width, height);
  }
}
