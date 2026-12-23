"""The companion's memory: what agents got done, and how that makes it grow.

Keeps one small file of counts and durations. The only things in it that identify an agent
are the ids of those running or ready right now, so that a restart of the feeder does not
lose track of them.
"""

import datetime
import functools
import json
import os
import threading
import time

import badges
from badges import BADGES, COATS

GAP = 15  # a longer pause between checks means the Mac slept or the feeder was off
SAVE_EVERY = 60  # seconds between saves when only durations have changed
KEEP_DAYS = 60  # or more, for as long as agents have finished something every day

# Hat numbers are shared with firmware/src/buddy.h. The last is only for the game.
BOW, HEADPHONES, BEANIE, WIZARD, CROWN, SANTA, PARTY, PROPELLER = range(1, 9)
HATS = [(20, CROWN), (15, WIZARD), (10, BEANIE), (6, HEADPHONES), (3, BOW)]  # from level


def level_for(finished):
    """(level, percent of the way to the next) after that many finished runs.

    Level 2 takes 5 runs, level 3 another 10, level 4 another 15, and so on.
    """
    level, need = 1, 5
    while finished >= need and level < 99:
        finished -= need
        level += 1
        need += 5
    return level, min(99, finished * 100 // need)


def earned_hat(level):
    return next((hat for at, hat in HATS if level >= at), 0)


def hat_for(level, day):
    """What the companion wears: something seasonal, or else the best hat it has earned."""
    if day.month == 12 and 10 <= day.day <= 26:
        return SANTA
    if (day.month, day.day) in ((12, 31), (1, 1)):
        return PARTY
    return earned_hat(level)


def write_json(path, data):
    """Replaces the file in one step, so nobody ever reads half of it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.tmp%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


class Settings:
    """What the user has chosen. Re-read whenever the file changes."""

    DEFAULTS = {
        "name": "Pip",  # the companion's
        "companion": True,  # whether it is shown at all
        "coat": COATS[0][0],
        "look": "rocket",  # the inside of one, or "plain" screens
        "case": False,  # whether the meter is in its case, which takes a brighter light
        "sounds": False,  # whether the Mac plays any
        "accounts": "auto",  # which to show: "claude", "openai", "both", or those used on this Mac
    }

    def __init__(self, path):
        self.path = path
        self.stamp = None
        self.values = dict(self.DEFAULTS)

    def get(self):
        try:
            stamp = os.stat(self.path).st_mtime_ns
        except OSError:
            stamp = None
        if stamp != self.stamp:
            self.stamp, self.values = stamp, dict(self.DEFAULTS)
            try:
                with open(self.path) as f:
                    saved = json.load(f)
                self.values.update((k, saved[k]) for k in self.DEFAULTS if k in saved)
            except (OSError, ValueError, TypeError):
                pass
        return self.values

    def set(self, **changes):
        write_json(self.path, dict(self.get(), **changes))


def printable(text, length):
    """As much of `text` as the meter's fonts can show and it has room for. May be empty."""
    return "".join(c for c in text if " " <= c <= "~").strip()[:length].strip()


def locked(method):
    """For what both the feeder and its thread that watches the agents call."""

    @functools.wraps(method)
    def call(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)

    return call


class History:
    """Follows every agent from one check to the next and adds up what they do.

    A run lasts from when an agent starts working until it is ready for another prompt.
    Time it spends waiting for the user, or that the Mac spends asleep, is not work.
    """

    def __init__(self, path=None):
        self.path = path  # None: keep nothing, for one-off commands
        self.total = 0
        self.days = {}  # "2026-12-22" -> {finished, worked, waited, longest}
        self.runs = {}  # agent id -> {since, paused, and asked while it waits for an answer}
        self.badges = {}  # name -> the day it was earned, oldest first
        self.unseen = []  # those that the meter has not shown yet
        self.seen = []  # ids of Claude sessions known to have worked, see agents.mark_ready
        self.finishes = []  # times of the latest finished runs since this program started
        self.year = 0  # the latest one that somebody has been there in
        self.at = 0.0  # time of the last check
        self.saved_at = 0.0
        self.dirty = False
        self.lock = threading.RLock()
        if path:
            self.load()

    def load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
            self.total = int(data["total"])
            self.days = {str(k): {f: int(v.get(f, 0)) for f in self.new_day()} for k, v in data["days"].items()}
            self.runs = {str(k): {"since": float(v["since"]), "paused": float(v["paused"])} for k, v in data["runs"].items()}
            self.seen = [str(s) for s in data.get("seen", [])]
            self.at = float(data.get("at", 0))
            self.year = int(data.get("year", 0)) or datetime.date.fromtimestamp(self.at).year
            self.badges = {b: str(day) for b, day in data.get("badges", {}).items() if b in BADGES}
            self.unseen = [b for b in data.get("unseen", []) if b in self.badges]
            self.award(badges.for_history(self.total, self.days, datetime.date.fromtimestamp(self.at)))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            # Unreadable. Set it aside rather than write over whatever is in it.
            self.total, self.days, self.runs, self.seen, self.at, self.year = 0, {}, {}, [], 0.0, 0
            self.badges, self.unseen = {}, []
            try:
                os.replace(self.path, self.path + ".unreadable")
            except OSError:
                pass

    def save(self, now):
        self.saved_at, self.dirty = now, False
        if self.path:
            keep = max(KEEP_DAYS, 1 + badges.streak(self.days, datetime.date.fromtimestamp(now)))
            data = {"total": self.total, "days": {k: self.days[k] for k in sorted(self.days)[-keep:]}}
            data.update(runs=self.runs, seen=self.seen, badges=self.badges, unseen=self.unseen)
            data.update(year=self.year, at=now)
            try:
                write_json(self.path, data)
            except OSError:
                self.dirty = True  # such as a full disk: carry on, and try again in a minute

    @staticmethod
    def new_day():
        return {"finished": 0, "worked": 0, "waited": 0, "longest": 0}

    @staticmethod
    def day_key(now, days_ago=0):
        return (datetime.date.fromtimestamp(now) - datetime.timedelta(days=days_ago)).isoformat()

    def award(self, names):
        """Notes the badges among `names` that are new. Returns whether any were."""
        new = [name for name in names if name not in self.badges]
        for name in new:
            self.badges[name] = self.day_key(self.at)
            self.unseen.append(name)
        return bool(new)

    @locked
    def record(self, by_provider, now, seen=()):
        """Takes the agents found by one check: a list for each provider."""
        passed = now - self.at if self.at else 0
        self.at = now
        if passed > GAP or passed < 0:
            for run in self.runs.values():
                run["paused"] += max(0, passed)
            passed = 0
        day = self.days.setdefault(self.day_key(now), self.new_day())
        present, asking, moved = set(), False, False
        won = badges.for_agents(by_provider)
        for a in (a for agents in by_provider for a in agents):
            present.add(a["id"])
            run = self.runs.get(a["id"])
            if a["state"] in ("run", "ask"):
                if run is None:
                    began = a.get("began") or now
                    run = self.runs[a["id"]] = {"since": min(began, now), "paused": 0}
                    moved = True
                if a["state"] == "run":
                    day["worked"] += passed
                    if "asked" in run:
                        won += badges.for_answer(now - run.pop("asked"))
                else:
                    run["paused"] += passed
                    run.setdefault("asked", now)
                    asking = True
            elif a["state"] == "ready" and run is not None:
                day["finished"] += 1
                self.total += 1
                self.finishes = self.finishes[-200:] + [now]
                day["longest"] = max(day["longest"], now - run["since"] - run["paused"])
                del self.runs[a["id"]]
                won += badges.for_hour(datetime.datetime.fromtimestamp(now).hour)
                won += badges.for_history(self.total, self.days, datetime.date.fromtimestamp(now))
                moved = True
        for gone in [k for k in self.runs if k not in present]:
            del self.runs[gone]  # closed or interrupted, so not finished
            moved = True
        if asking:
            day["waited"] += passed
        moved = self.award(won) or moved
        seen = sorted(seen)
        if seen != self.seen:
            self.seen, moved = seen, True
        self.dirty = self.dirty or passed > 0 and bool(self.runs)
        if moved or (self.dirty and now - self.saved_at >= SAVE_EVERY):
            self.save(now)

    @locked
    def played(self, floors, row):
        """The game on the meter is over: so many floors, so many perfect ones in a row."""
        if self.award(badges.for_game(floors, row)):
            self.save(self.at)

    @locked
    def badge_shown(self, number):
        """The meter has shown this one. Takes it off the news if that is what was offered."""
        if self.unseen and number == BADGES.index(self.unseen[0]):
            self.unseen.pop(0)
            self.save(self.at)

    @locked
    def new_year(self, now):
        """To be asked while somebody is there. Returns the year the first time in a new one."""
        year = datetime.date.fromtimestamp(now).year
        before, self.year = self.year, year
        if year != before:
            self.save(self.at)
        return year if 0 < before < year else None

    def badge_news(self):
        """All badges so far, one bit for each. If the meter has yet to show some, only the
        first of those is among them, along with its number and any coat it brings."""
        news = self.unseen[:1]
        earned = [name for name in self.badges if name not in self.unseen[1:]]
        out = {"m": sum(1 << BADGES.index(name) for name in earned)}
        if news:
            out["n"] = BADGES.index(news[0])
            out.update(("k", i) for i, (_, takes) in enumerate(COATS) if takes == len(earned))
        return out

    def finished_since(self, then):
        return sum(t > then for t in self.finishes)

    @locked
    def working_since(self):
        """For each unfinished run, when it would have started had it never paused."""
        return {k: int(run["since"] + run["paused"]) for k, run in self.runs.items()}

    @locked
    def snapshot(self, now):
        """The parts of the message to the meter that come from here."""
        date = datetime.date.fromtimestamp(now)
        level, progress = level_for(self.total)
        today = self.days.get(self.day_key(now), self.new_day())
        hat = earned_hat(level)
        return {
            "e": self.total,
            "b": {
                "l": level,
                "x": progress,
                "h": hat_for(level, date),
                "u": hat if hat != earned_hat(level - 1) else 0,  # unlocked by this level
            },
            # Whole minutes, so that a ticking number is not news worth sending.
            "y": {
                "f": today["finished"],
                "w": int(today["worked"]) // 60,
                "a": int(today["waited"]) // 60,
                "m": int(today["longest"]) // 60,
                "d": [self.days.get(self.day_key(now, ago), {}).get("finished", 0) for ago in range(6, -1, -1)],
                "s": badges.streak(self.days, date),
            },
            "a": self.badge_news(),
        }


def clock(now):
    """How far local time is ahead of UTC, for the clock on the meter."""
    return time.localtime(now).tm_gmtoff
