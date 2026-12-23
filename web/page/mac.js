// The Mac that the meter in the page talks to. It is made up: there are two accounts, and agents that do
// what the visitor says. To the meter it says the same as host/feeder.py would, see docs/protocol.md.

const MINUTE = 60, HOUR = 60 * MINUTE, DAY = 24 * HOUR;
const DUSK = [19, 40];  // what its clock says at first, to go with the sky of the page
const CLAUDE = 0, OPENAI = 1;
const PROJECTS = [  // [whose, folder, what it asks]
  [CLAUDE, 'moon-lander-game', 'needs approval'],
  [CLAUDE, 'pipnik', 'needs approval'],
  [OPENAI, 'recipe-box', 'has a question'],
  [CLAUDE, 'tea-timer', 'has a question'],
  [OPENAI, 'garden-planner', 'needs approval'],
];
export const AGENTS = PROJECTS.length;
export const STOPS = [0, 10, 30, 75, 130].map(minutes => minutes * MINUTE);  // of work; stopFor in firmware/src/model.cpp

// By their numbers, as in host/badges.py and host/companion.py.
const BADGES = ['first', 'house', 'duet', 'marathon', 'owl', 'bird', 'quick', 'bee', 'roll', 'century', 'tower', 'bullseye'];
const COATS = [['cloud', 0], ['ginger', 0], ['midnight', 0], ['mint', 3], ['rose', 6], ['gold', 12]];  // badges they take
const HATS = [[20, 5], [15, 4], [10, 3], [6, 2], [3, 1]];  // [from level, hat]
const SANTA = 6;

function levelFor(finished) {
  let level = 1, need = 5;
  for (; finished >= need; need += 5) {
    finished -= need;
    level++;
  }
  return [level, Math.floor(finished * 100 / need)];
}

const hatFor = level => (HATS.find(([from]) => level >= from) ?? [0, 0])[1];

function isChristmas(day) { return day.getMonth() === 11 && day.getDate() >= 10 && day.getDate() <= 26; }

// What happens without anyone doing anything, to show what it is all about: [seconds until then, what],
// where that is a method of Mac, "squeeze" for the button, or nothing when it is the visitor's turn.
export const FLIGHT = [
  [3, 'begin'],
  [6.5, 'begin'], [0.7, 'begin'],
  [4.5, 'ask'], [3.5, 'squeeze'],
  [6, 'travel'],
  [6.5, 'finish'], [4, 'finish'], [0.7, 'finish'],
  [8, null],
];

export class Mac {
  #send;
  #started = Math.floor(Date.now() / 1000);
  #zone;  // how far its clock is ahead of UTC, in seconds
  #ms = 0;
  #sentAt = -Infinity;
  #sent = '';
  #later = [];  // [when, what to do], see `after`
  #limits;
  #finished = 221;  // four more, and there is a new hat
  #today = { f: 7, w: 96, a: 5, m: 34, d: [9, 14, 3, 0, 18, 31, 7], s: 3 };
  #badges = ['first', 'duet', 'marathon', 'quick', 'bee', 'century'];
  #news = [];  // badges that the meter has yet to show
  #coat = 'cloud';
  #party = [];
  agents = [];  // { whose, project, why, state: 'run', 'ask' or 'ready', since }

  // `send` takes a message for the meter.
  constructor(send) {
    this.#send = send;
    const now = this.now, today = new Date();
    this.#zone = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate(), ...DUSK) / 1000 - now;
    this.#limits = [
      { of: CLAUDE, l: '5 HR', u: 37, r: now + 2 * HOUR + 14 * MINUTE, d: 300 },
      { of: CLAUDE, l: 'WEEK', u: 62, r: now + 3 * DAY + 5 * HOUR, d: 10080 },
      { of: OPENAI, l: 'WEEK', u: 44, r: now + 4 * DAY + 8 * HOUR, d: 10080 },
    ];
  }

  get now() { return this.#started + Math.floor(this.#ms / 1000); }
  count(state) { return this.agents.filter(a => a.state === state).length; }

  // In how many minutes the meter gets to the next planet, or 0 if it does not.
  get toNextStop() {
    const longest = Math.max(-1, ...this.agents.filter(a => a.state === 'run').map(a => this.now - a.since));
    const next = longest < 0 ? undefined : STOPS.find(at => at > longest);
    return next ? Math.ceil((next - longest) / MINUTE) : 0;
  }

  // ------------------------------------------------------------------ what can happen

  // An agent starts: a new one, or one that had finished and has another prompt.
  begin() {
    const idle = PROJECTS.find(([, project]) => !this.agents.some(a => a.project === project && a.state !== 'ready'));
    if (!idle) return;
    const [whose, project, why] = idle;
    this.agents = this.agents.filter(a => a.project !== project);
    this.agents.push({ whose, project, why, state: 'run', since: this.now });
    if (this.count('run') + this.count('ask') === AGENTS) this.#earn('house');
  }

  // The one that started last needs input.
  ask() {
    const agent = this.agents.findLast(a => a.state === 'run');
    if (agent) Object.assign(agent, { state: 'ask', asked: this.now });
  }

  answer() {
    for (const agent of this.agents) if (agent.state === 'ask') agent.state = 'run';
  }

  // The one that has been at it for longest is done.
  finish() {
    const agent = this.agents.find(a => a.state === 'run');
    if (!agent) return;
    const minutes = Math.round((this.now - agent.since) / MINUTE);
    agent.state = 'ready';
    this.#finished++;
    this.#today.f = ++this.#today.d[6];
    this.#today.w += minutes;
    this.#today.m = Math.max(this.#today.m, minutes);
  }

  // Time goes by until the next planet, though not on the clock: all that is running started so much
  // earlier, and the limits are so much closer to starting again.
  travel() {
    const minutes = this.toNextStop;
    for (const agent of this.agents) agent.since -= minutes * MINUTE;
    for (const limit of this.#limits) {
      const busy = this.agents.filter(a => a.whose === limit.of && a.state === 'run').length;
      limit.r -= minutes * MINUTE;
      limit.u = Math.min(100, Math.round(limit.u + busy * minutes * 25 / limit.d));
      if (limit.r <= this.now) Object.assign(limit, { u: 0, r: limit.r + limit.d * MINUTE });
    }
  }

  celebrate() { this.#party.push('Shipped!'); }

  // ------------------------------------------------------------------ the meter

  // What it says when its button has been used, or it has shown a badge.
  hear({ ev, n, row }) {
    if (ev === 'open') {
      this.#send({ cmd: 'toast', v: 'opening Terminal' });
      this.#after(1800, () => this.answer());
    } else if (ev === 'coat') {
      const coats = COATS.filter(([, takes]) => this.#badges.length >= takes).map(([name]) => name);
      this.#coat = coats[(coats.indexOf(this.#coat) + 1) % coats.length];
      this.#send({ cmd: 'toast', v: `${this.#coat} coat` });
    } else if (ev === 'badge') {
      this.#news = this.#news.filter(name => BADGES.indexOf(name) !== n);
    } else if (ev === 'tower') {
      if (n >= 20) this.#earn('tower');
      if (row >= 5) this.#earn('bullseye');
    }
  }

  // Call often, with the same clock as the meter's.
  tick(ms) {
    this.#ms = ms;
    const due = this.#later.filter(([when]) => ms >= when);
    this.#later = this.#later.filter(([when]) => ms < when);
    for (const [, act] of due) act();
    for (const words of this.#party.splice(0)) this.#send({ cmd: 'party', v: words });
    const message = this.#message(), content = JSON.stringify({ ...message, t: 0 });
    if (content === this.#sent && ms - this.#sentAt < 10000) return;
    this.#send(message);
    this.#sent = content;
    this.#sentAt = ms;
  }

  #after(ms, act) { this.#later.push([this.#ms + ms, act]); }

  #earn(name) {
    if (this.#badges.includes(name)) return;
    this.#badges.push(name);
    this.#news.push(name);
  }

  #message() {
    const now = this.now, [level, progress] = levelFor(this.#finished);
    const news = BADGES.indexOf(this.#news[0]);
    const numbers = names => names.reduce((bits, name) => bits | 1 << BADGES.indexOf(name), 0);
    const account = (whose, n, c, pl) => ({
      n, c, pl, ts: now - now % MINUTE,
      a: this.agents.filter(a => a.whose === whose && a.state === 'run').length,
      f: this.agents.filter(a => a.whose === whose && a.state === 'ready').length,
      w: this.#limits.filter(limit => limit.of === whose).map(({ of, ...limit }) => limit),
    });
    const asking = this.agents.filter(a => a.state === 'ask');
    return {
      t: now, z: this.#zone, c: 12, k: 3, w: 0,
      p: [account(CLAUDE, 'Claude', 'D97757', 'Max'), account(OPENAI, 'OpenAI', '10A37F', 'Pro')],
      g: this.agents.filter(a => a.state !== 'ask')
        .sort((a, b) => (a.state === 'ready') - (b.state === 'ready') || (a.project < b.project ? -1 : 1))
        .map(a => ({ p: a.whose, j: a.project, n: 1, f: Number(a.state === 'ready'), s: a.state === 'ready' ? 0 : a.since })),
      gm: 0,
      ...(asking.length && {
        q: { p: asking[0].whose, j: asking[0].project, y: asking[0].why, s: asking[0].asked, m: asking.length - 1, o: 'Terminal' },
      }),
      e: this.#finished,
      b: {
        n: 'Pip', l: level, x: progress, c: COATS.findIndex(([name]) => name === this.#coat),
        h: isChristmas(new Date()) ? SANTA : hatFor(level), u: hatFor(level) === hatFor(level - 1) ? 0 : hatFor(level),
      },
      a: { m: numbers(this.#badges), ...(news >= 0 && { n: news }) },
      y: this.#today,
    };
  }
}
