// Runs the meter's firmware, which web/build.py has made into WebAssembly. It knows nothing of the page
// around it, so that web/test.mjs can fly it as well.

export const WIDTH = 172, HEIGHT = 320;

export class Meter {
  #wasm;
  #said = '';
  #hear;
  #down = false;
  #pressed = false;  // since the last tick, even if it is up again
  #downAt = 0;
  squeezed = false;  // whether the last tick found the button down
  light = [0, 0, 0];  // how bright its red, green and blue are, 0 to 255

  // `bytes` is the firmware. What the meter says to the Mac goes to `hear`, an object at a time.
  static async load(bytes, hear) {
    const meter = new Meter();
    const nothing = () => 0;
    const { instance } = await WebAssembly.instantiate(bytes, {
      page: {
        hear: (at, length) => { meter.#said += new TextDecoder().decode(meter.#memory(Uint8Array, at, length)); },
        light: (...rgb) => { meter.light = rgb; },
      },
      wasi_snapshot_preview1: { fd_close: nothing, fd_seek: nothing, fd_write: nothing },  // it has no files
    });
    meter.#wasm = instance.exports;
    meter.#hear = hear;
    meter.#wasm._initialize();
    return meter;
  }

  start(ms) { this.#wasm.start(ms); }

  // A line from the Mac: an update, or a command. See docs/protocol.md.
  send(message) {
    const line = new TextEncoder().encode(JSON.stringify(message) + '\0');
    if (line.length > 2048) throw new Error('that is more than the meter takes in one line');
    this.#memory(Uint8Array, this.#wasm.inbox(), line.length).set(line);
    this.#wasm.handleLine();
  }

  // The button goes down, or up again. A tap on a trackpad can be over before the next tick, so it is
  // noted until then, as it is on the board.
  press(down, ms) {
    this.#down = down;
    if (!down) return;
    this.#pressed = true;
    this.#downAt = ms;
  }

  // Call often. Returns whether there is a new picture.
  tick(ms) {
    this.squeezed = this.#down || this.#pressed;
    this.#pressed = false;
    const drawn = this.#wasm.tick(ms, this.squeezed, this.#downAt);
    // Only now, as whoever hears it may have an answer.
    const lines = this.#said.split('\n');
    this.#said = lines.pop();
    for (const line of lines) this.#hear(JSON.parse(line));
    return Boolean(drawn);
  }

  // What is on the screen: red, green, blue and alpha of each pixel, for a canvas.
  get picture() { return this.#memory(Uint8ClampedArray, this.#wasm.picture(), WIDTH * HEIGHT * 4); }
  get brightness() { return this.#wasm.brightness(); }  // of the screen, 0 to 255

  get height() { return this.#wasm.height(); }  // from 0 on the pad to 1 in space
  get stop() { return this.#wasm.stop(); }  // the planet it has got to: 0 for the Earth, 4 for Saturn
  get screen() {  // the name of what it shows, such as "parked"
    const bytes = new Uint8Array(this.#wasm.memory.buffer, this.#wasm.screen(), 16);
    return new TextDecoder().decode(bytes.subarray(0, bytes.indexOf(0)));
  }

  // One of those planets in the middle of a picture of that size, `r` pixels from there to its edge.
  planet(stop, r, width, height) {
    return this.#memory(Uint8ClampedArray, this.#wasm.planet(stop, r, width, height), width * height * 4);
  }

  // It may have moved since last time.
  #memory(Kind, at, length) { return new Kind(this.#wasm.memory.buffer, at, length); }
}
