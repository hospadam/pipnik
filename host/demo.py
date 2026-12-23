"""Made-up situations for the meter, for trying out a screen without waiting for it to
happen: `pipnik demo NAME` shows one on the device, scripts/preview.py draws them all.

A scene is a list of lines for the meter. Those with "sim" are only for the emulator. The tour
is different: it shows one thing after another, and takes its time.
"""

from agents import APPROVAL, QUESTION
from badges import BADGES
from companion import HEADPHONES, SANTA, WIZARD

CLAUDE_COLOR = "D97757"
OPENAI_COLOR = "10A37F"
HOUR, DAY = 3600, 86400
LONG_NAME = "constellation-mapper-mobile"  # as long as they get, see agents.project_name


def claude(now, *windows, **more):
    return dict({"n": "Claude", "c": CLAUDE_COLOR, "pl": "Max", "ts": now, "a": 0, "f": 0, "w": list(windows)}, **more)


def openai(now, *windows, **more):
    return dict({"n": "OpenAI", "c": OPENAI_COLOR, "pl": "Pro Lite", "ts": now, "a": 0, "f": 0, "w": list(windows)}, **more)


def five(used, left, out=None):
    return {"l": "5 HR", "u": used, "r": left, "d": 300, **({"o": out} if out else {})}


def week(used, left, out=None):
    return {"l": "WEEK", "u": used, "r": left, "d": 10080, **({"o": out} if out else {})}


def job(prov, project, count=1, ready=0, since=0):
    return {"p": prov, "j": project, "n": count, "f": ready, "s": since}


def badges(*names):
    return sum(1 << BADGES.index(name) for name in names)


def scenes(now, upright=True):
    base = {
        "t": now,
        "z": -21600,
        "c": 12,
        "k": 1,
        "w": 0,
        "e": 100,
        "b": {"n": "Pip", "l": 7, "x": 40, "h": HEADPHONES, "u": 0, "c": 0},
        "a": {"m": badges("first", "house", "duet", "bee", "quick", "century")},
        "y": {"f": 23, "w": 252, "a": 14, "m": 48, "d": [9, 14, 3, 0, 18, 31, 23], "s": 3},
        "gm": 0,
    }

    def msg(*providers, **more):
        return dict(base, p=list(providers), **more)

    two = five(37, now + 2 * HOUR + 14 * 60), week(62, now + 3 * DAY + 5 * HOUR)
    one = week(44, now + 4 * DAY + 8 * HOUR)
    usage = msg(claude(now, *two), openai(now, one))
    busy = msg(
        claude(now, *two, a=3, f=1),
        openai(now, one, a=1),
        g=[
            job(0, "moon-lander-game", 2, since=now - 3900),
            job(0, "pipnik", since=now - 42),
            job(1, "recipe-box", since=now - 754),
            job(0, "tea-timer", ready=1),
        ],
    )
    crowd = msg(
        claude(now, week(100, now + 3 * DAY), a=14),
        openai(now, one),
        g=[
            job(0, LONG_NAME, 11, since=now - 40000),
            job(0, "inkwell", since=now - 5),
            job(0, "pipnik", since=now - 7265),
            job(0, "W" * len(LONG_NAME), since=now - 3599),
        ],
        gm=3,
    )
    solo = msg(claude(now, *two, a=1), openai(now, one), g=[job(0, "pipnik", since=now - 2)])
    pair = msg(claude(now, *two, a=1), openai(now, one, a=1), g=[job(0, "pipnik", since=now - 5000), job(1, "tea-timer", since=now - 300)])
    at = lambda hour: dict(usage, z=int((hour * HOUR - now) % DAY))  # local time, on the hour
    ask = {"p": 0, "j": "pipnik", "y": APPROVAL, "s": now - 200, "m": 0, "o": "Terminal"}
    ask_more = {"p": 1, "j": LONG_NAME, "y": QUESTION, "s": now - 20, "m": 2, "o": "T3 Code"}
    ready = msg(claude(now, *two, f=2), openai(now, one, f=1), g=[job(0, "pipnik", 2, 1), job(1, "tea-timer", 1, 1)])
    # For those with a single account, which has the meter to itself.
    only = msg(claude(now, *two, f=1), g=[job(0, "tea-timer", 1, 1)])
    only_week = msg(openai(now, one))
    only_busy = msg(claude(now, *two, a=2), g=[job(0, "moon-lander-game", since=now - 754), job(0, "pipnik", since=now - 42)])
    after = dict(ready, e=101, b=dict(base["b"], h=SANTA))
    level_up = dict(usage, e=101, b={"n": "Pip", "l": 15, "x": 0, "h": WIZARD, "u": WIZARD})
    long_day = {"f": 142, "w": 1902, "a": 76, "m": 668, "d": [9, 140, 38, 0, 18, 31, 142], "s": 123}
    owl = {"m": badges("first", "duet", "owl"), "n": BADGES.index("owl"), "k": 3}
    tower = {"m": badges("first", "duet", "owl", "tower"), "n": BADGES.index("tower")}
    tap = {"cmd": "press", "v": "tap"}
    wait = lambda ms: {"sim": "wait", "ms": ms}
    build = lambda floors, off: {"sim": "build", "n": floors, "off": off}
    twice = {"cmd": "press", "v": "double"}
    play = [tap, tap, tap, tap, twice]
    off_pad = [tap] if upright else []  # from the launch pad, which is there only upright, to the usage

    return {
        "parked": [usage, wait(300)],
        "dawn": [at(6), wait(300)],
        "noon": [at(12), wait(3000)],
        "night": [at(23), wait(300)],
        "liftoff": [usage, solo, wait(1500)],
        "climb": [usage, solo, wait(2200)],
        "solo": [solo, wait(300)],
        "pair": [pair, wait(300)],
        "jump": [msg(claude(now, *two, a=1), openai(now, one), g=[job(0, "pipnik", since=now - 1798)]), wait(4100)],
        "landing": [pair, dict(usage, e=101), wait(1700)],
        "stopped": [pair, usage, wait(1700)],
        "usage": [usage, *off_pad, wait(400)],
        "plain": [dict(usage, k=0)],
        "plainbusy": [dict(busy, k=0), wait(300)],
        "only": [only, *off_pad, wait(3000)],
        "onlyparked": [only, wait(300)],
        "onlybusy": [only_busy, wait(300)],
        "onlyask": [dict(only_busy, q=ask)],
        "onlyplain": [dict(only_busy, k=0), wait(300)],
        "onlyweek": [only_week, *off_pad, wait(3000)],
        "onlyweekparked": [only_week, wait(300)],
        "onlyweekbusy": [dict(only_week, p=[openai(now, one, a=1)], g=[job(0, "recipe-box", since=now - 754)]), wait(300)],
        "onlyweekplain": [dict(only_week, k=0, p=[openai(now, one, a=1)], g=[job(0, "recipe-box", since=now - 754)]), wait(300)],
        "onlyempty": [msg(claude(0, pl="", st="open Claude Code\nto sync")), *off_pad, wait(300)],
        "onlynopip": [{k: v for k, v in only.items() if k != "b"}, wait(300)],
        "onlyweeknopip": [{k: v for k, v in only_week.items() if k != "b"}, wait(300)],
        "single": [msg(claude(now, week(40, now + 15 * HOUR), pl=""), openai(now, one)), wait(11000)],
        "single2": [msg(claude(now, week(40, now + 15 * HOUR), pl=""), openai(now, one)), wait(3000)],
        "runsout": [
            msg(
                claude(now, five(61, now + 2 * HOUR, now + 74 * 60), week(62, now + 3 * DAY)),
                openai(now, week(44, now + 4 * DAY + 8 * HOUR, now + 3 * DAY)),
                t=now - now % 8 + 5,
            )
        ],
        "high": [
            msg(
                claude(now, five(100, now + 41 * 60), week(81, now + 26 * HOUR)),
                openai(now, week(93, now + 3 * DAY)),
            )
        ],
        "empty": [
            msg(
                claude(0, pl="", st="open Claude Code\nto sync"),
                openai(0, pl="", st="sign in to\nCodex CLI"),
            )
        ],
        "stale": [
            msg(
                claude(now - 3 * HOUR, five(0, 0), week(62, now + 3 * DAY), pl="", f=1),
                openai(now, week(100, now + 9 * HOUR)),
            )
        ],
        "ready": [ready],
        "away": [dict(ready, w=1)],
        "busy": [busy, wait(300)],
        "finish": [busy, dict(busy, e=101), wait(900)],
        "done": [busy, after, wait(900)],
        "crowd": [crowd, wait(1900)],
        "nopip": [{k: v for k, v in busy.items() if k != "b"}, wait(300)],
        "peek": [busy, tap, wait(5000)],
        "ask": [dict(busy, q=ask)],
        "askmore": [dict(busy, q=ask_more), wait(400)],
        "asknopip": [dict({k: v for k, v in busy.items() if k != "b"}, q=ask)],
        "opening": [dict(busy, q=ask), {"cmd": "toast", "v": "opening Terminal"}, wait(300)],
        "today": [usage, *off_pad, tap, wait(2000)],
        "todaybusy": [busy, tap, tap, wait(2000)],
        "todaybig": [dict(usage, y=long_day), *off_pad, tap, wait(2000)],
        "todaynopip": [{k: v for k, v in usage.items() if k != "b"}, tap, wait(2000)],
        "badges": [usage, *off_pad, tap, tap, wait(2600)],
        "badgesall": [dict(usage, a={"m": (1 << len(BADGES)) - 1}), *off_pad, tap, tap, wait(19000)],
        "newbadge": [dict(usage, a=tower), wait(1500)],
        "newcoat": [dict(usage, a=owl), wait(1500)],
        "party": [busy, {"cmd": "party", "v": "Shipped!"}, wait(1500)],
        "party2": [usage, {"cmd": "party", "v": "Happy 2027!"}, wait(2300)],
        "party3": [usage, {"cmd": "party", "v": "All 14 tests are green"}, wait(3000)],
        "badgescount": [usage, *off_pad, tap, tap, wait(8 * 2500 + 600)],
        "tower": [busy, tap, tap, tap, tap, wait(1400)],
        "oracle": [busy, *[tap] * 5, wait(1400)],
        "oraclegazes": [busy, *[tap] * 5, twice, wait(700)],
        "oracleknows": [busy, *[tap] * 5, wait(150), twice, wait(2900)],
        "towerlow": [busy, *play, build(4, 4), wait(500)],
        "towerperfect": [busy, *play, build(3, 6), build(2, 0), wait(80)],
        "towercut": [busy, *play, build(6, 14), wait(110)],
        "towermid": [busy, *play, build(15, 3), wait(700)],
        "towerhigh": [ready, *play[1:], build(33, 0), wait(300)],
        "towerspace": [busy, *play, build(56, 0), wait(900)],
        "towerover": [busy, *play, build(7, 7), wait(900), tap, wait(2200)],
        "towerfell": [busy, *play, build(12, 5), wait(700), tap, wait(420)],
        "towersunset": [busy, *play, build(22, 2), wait(200)],
        "towerpaused": [busy, *play, build(9, 3), dict(busy, q=ask), wait(500), busy, wait(300)],
        "levelup": [usage, level_up, wait(1500)],
        "back": [ready, {"cmd": "greet", "n": 3}, wait(1200)],
        "backbusy": [busy, {"cmd": "greet", "n": 12}, wait(1200)],
        "reset": [
            msg(claude(now, five(97, now + 1), week(62, now + 3 * DAY)), openai(now, week(80, now + 1))),
            wait(2300),
        ],
        "nolink": [usage, wait(60000)],
        "asleep": [dict(usage, b=dict(base["b"], h=0)), wait(200000)],
        "boot": [],
    }


# Not a situation to try out on the device, only a check that everything fits.
PREVIEW_ONLY = ("single2", "nopip", "asknopip", "todaynopip", "todaybig", "nolink", "asleep", "boot", "crowd",
                "badgesall", "badgescount", "party2", "party3", "oraclegazes")
PREVIEW_ONLY += tuple("only" + s for s in ("empty", "nopip", "week", "weekparked", "weekbusy", "weekplain", "weeknopip"))
PREVIEW_ONLY += tuple("tower" + s for s in ("low", "perfect", "cut", "mid", "sunset", "high", "space", "over", "fell", "paused"))


def names():
    return ["tour"] + [name for name in scenes(0) if name not in PREVIEW_ONLY]


def flight(now):
    """A flight from beginning to end, as [(line for the meter, seconds until the next)]."""
    usage = scenes(now)["usage"][0]
    game, cat, recipes = job(0, "moon-lander-game", since=now + 3), job(0, "pipnik", since=now + 8), job(1, "recipe-box", since=now + 8)

    def at_work(*jobs, **more):
        accounts = [dict(p, a=0, f=0) for p in usage["p"]]
        for j in jobs:
            accounts[j["p"]]["f" if j["f"] else "a"] += j["n"]
        return dict(usage, p=accounts, g=[j for j in jobs if not j["f"] or len(jobs) > 2], **more)

    question = {"p": 1, "j": "recipe-box", "y": QUESTION, "s": now + 12, "m": 0, "o": "Terminal"}
    done = dict(recipes, f=1)
    steps = [
        (usage, 2.5),
        (at_work(game), 5),
        (at_work(game, cat, recipes), 3.5),
        (at_work(game, cat, recipes, q=question), 3),
        (at_work(game, cat, recipes), 1.5),
        (at_work(game, cat, done, e=101), 2.5),
        (at_work(dict(game, s=now + 18 - 598), cat, done, e=101), 6),  # at the Moon after ten minutes
        (at_work(dict(game, f=1), dict(cat, f=1), e=103), 7),
    ]
    times = [sum(seconds for _, seconds in steps[:i]) for i in range(len(steps))]
    return [(dict(line, t=int(now + t)), seconds) for t, (line, seconds) in zip(times, steps)]


def tour(now, upright=True):
    """The flight, and then all that the button leads to."""
    tap, twice = {"cmd": "press", "v": "tap"}, {"cmd": "press", "v": "double"}
    pages = [(tap, 4), (tap, 4), (tap, 5), (tap, 4), (tap, 2), (twice, 5)]  # up to the crystal ball
    return flight(now) + pages[not upright:] + [({"cmd": "party", "v": "That's all!"}, 9)]
