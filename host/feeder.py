"""Gathers everything the meter shows and sends it there, for as long as the Mac is on.

How much of each plan is used comes from limits.py, which agents are running, waiting for you or
finished from agents.py, and what they got done, along with the companion that grows with it,
from companion.py. The meter answers with what its button asks for.
"""

import json
import os
import re
import select
import stat
import subprocess
import time

import programs
from agents import AgentWatcher
from badges import COATS, coat_number, next_coat
from companion import History, Settings, clock, write_json
from device import STATE_DIR, Finder, Lender, debug, log, started
from focus import AWAY_AFTER, BREAK, GONE_AFTER, idle_seconds, open_agent
from limits import ClaudeSource, CodexSource
from pace import Pace
from sounds import Ear, play

SEND_INTERVAL = 10  # seconds between updates to the device (it drops the link after 45)
LOG_LIMIT = 1024 * 1024  # bytes

HISTORY = os.path.join(STATE_DIR, "history.json")
SETTINGS = os.path.join(STATE_DIR, "settings.json")
PACE = os.path.join(STATE_DIR, "pace.json")

CLAUDE, OPENAI = 0, 1  # the accounts, in the order of AgentWatcher.sources
CHOICES = {"claude": [CLAUDE], "openai": [OPENAI], "both": [CLAUDE, OPENAI]}  # see Settings


REGIONS_12H = "US CA AU NZ IN PK BD PH MY EG SA CO".split()


def clock_hours():
    """12 or 24, whichever this Mac shows the time in."""

    def setting(key):
        return subprocess.run(["defaults", "read", "-g", key], capture_output=True, timeout=5).stdout.decode().strip()

    try:
        if setting("AppleICUForce24HourTime") == "1":
            return 24
        if setting("AppleICUForce12HourTime") == "1":
            return 12
        return 12 if re.split("[_@]", setting("AppleLocale") + "_")[1] in REGIONS_12H else 24
    except (OSError, subprocess.SubprocessError):
        return 24


def short_app_name(app):
    """"T3 Code (Nightly)" -> "T3 Code"; "" when there is no app."""
    return re.sub(r"\s*\(.*\)", "", app or "").encode("ascii", "ignore").decode()[:15]


class Accounts:
    """Decides which accounts the meter shows. One that it has all to itself gets more room."""

    def __init__(self):
        self.used = [False, False]

    def shown(self, choice, agents):
        """Their numbers. `agents` says how many there are of each at the moment."""
        if choice in CHOICES:
            return CHOICES[choice]
        now = [programs.used("claude"), programs.used("codex")]
        # Once seen, it stays: a program is gone for a moment while it is being updated.
        self.used = [bool(was or is_ or n) for was, is_, n in zip(self.used, now, agents)]
        return [i for i in (CLAUDE, OPENAI) if self.used[i]] or [CLAUDE, OPENAI]


class Feeder:
    """Gathers everything the meter shows, and does what its button asks for."""

    def __init__(self):
        self.claude = ClaudeSource()
        self.codex = CodexSource()
        self.agents = AgentWatcher(log, History(HISTORY))
        self.settings = Settings(SETTINGS)
        self.accounts = Accounts()
        self.shown = [CLAUDE, OPENAI]
        self.pace = Pace(PACE)
        self.hours = clock_hours()
        self.away = 0  # 1: nobody has been at the Mac for a while, 2: for hours
        self.last_used = 0.0  # when somebody last was
        self.next_idle_check = 0.0
        self.orders = []  # commands to send to the meter
        self.app = (None, "")  # id of the agent waiting for input, and the app it is in
        self.menu = Menu()
        self.ear = Ear()

    def look_for_user(self, now):
        """Works out whether anyone is at the Mac, and has them welcomed after a break."""
        self.next_idle_check = now + 10
        idle = idle_seconds()
        if idle is None:
            return  # not known, which is no reason to think that anything has changed
        used = now - idle
        if self.last_used and used - self.last_used >= BREAK:
            self.orders.append({"cmd": "greet", "n": self.agents.history.finished_since(self.last_used)})
        self.last_used = max(self.last_used, used)
        self.away = 2 if idle >= GONE_AFTER else 1 if idle >= AWAY_AFTER else 0
        if idle >= 30:
            self.next_idle_check = now + 3  # so that a welcome comes promptly

    def festivities(self, now):
        """Fireworks for the new year, once somebody is there to see them."""
        if self.away or not self.last_used:
            return []
        year = self.agents.history.new_year(now)
        return [{"cmd": "party", "v": "Happy %d!" % year}] if year else []

    def app_of(self, agent, dry_run=True):
        try:
            return open_agent(agent, dry_run) or ""
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            log("cannot find the app of %s: %s" % (agent.get("project"), exc))
            return ""

    def choose_accounts(self):
        """Works out which accounts to show, and leaves alone those that are not wanted."""
        choice, status = self.settings.get()["accounts"], self.agents.snapshot()
        agents = [running + ready for running, ready in zip(status["running"], status["ready"])]
        self.shown = self.accounts.shown(choice, agents)
        self.agents.wanted = CHOICES.get(choice, [CLAUDE, OPENAI])
        if CLAUDE in self.shown:
            self.claude.maybe_poll()
        if OPENAI in self.shown and self.away < 2:  # or Codex would ask OpenAI all night, for nobody
            self.codex.maybe_poll()

    def message(self, now):
        """One update for the meter, in short keys to keep it small:

        t  Unix time      z  seconds ahead of UTC      c  12 or 24-hour clock
        k  1 for the inside of a rocket, 0 for plain screens, plus 2 when the meter is in its case
        w  1 while nobody is at the Mac, 2 once that has been so for hours
        p  one or two accounts: n name, c colour, pl plan, ts when its numbers were fetched, st
           text to show instead of numbers, a agents running, f agents finished and ready for
           another prompt, and w its limits: l label, u percent used, r when it resets, d length
           in minutes, o when it will run out if that is sooner
        g  lines for the running screen: p place of the account in `p`, j project, n agents, f 1
           if finished, s when the first of them started; gm counts agents left out
        q  the agent waiting for input, if any: p account, j project, y why, s since when, m
           how many others wait, o the app it is in
        e  runs ever finished
        b  the companion, unless switched off: n name, l level, x percent to the next level,
           h hat, u hat unlocked by this level, c coat
        a  badges, also only with the companion: m all of them, one bit each, n one that the
           meter has yet to show, k the coat that comes with that
        y  today: f runs finished, w minutes worked, a minutes agents were kept waiting, m
           minutes of the longest run, d runs finished on each of the last seven days, s days
           in a row with any
        """
        if now >= self.next_idle_check:
            self.look_for_user(now)
        status = self.agents.snapshot()
        providers = []
        for i in self.shown:
            prov = self.claude.snapshot() if i == CLAUDE else self.codex.snapshot()
            providers.append(dict(prov, a=status["running"][i], f=status["ready"][i]))
        self.pace.annotate(providers, now)
        place = {i: n for n, i in enumerate(self.shown)}
        msg = {"t": int(now), "z": clock(now), "c": self.hours, "w": self.away, "p": providers}
        if status["jobs"]:
            msg["g"] = [dict(job, p=place.get(job["p"], 0)) for job in status["jobs"]]
            msg["gm"] = status["more"]
        if status["ask"]:
            asking = status["asking"]
            if asking["id"] != self.app[0]:
                self.app = (asking["id"], self.app_of(asking))
            msg["q"] = dict(status["ask"], p=place.get(status["ask"]["p"], 0), o=short_app_name(self.app[1]))
        companion = status["companion"]
        msg["e"], msg["y"] = companion["e"], companion["y"]
        settings = self.settings.get()
        msg["k"] = (settings["look"] == "rocket") + 2 * bool(settings["case"])
        if settings["companion"]:
            coat = coat_number(settings["coat"], len(self.agents.history.badges))
            msg["b"], msg["a"] = dict(companion["b"], n=settings["name"], c=coat), companion["a"]
        sound = self.ear.hear(msg["e"], self.app[0] if status["ask"] else None)
        if sound and settings["sounds"] and self.away < 2:
            play(sound)
        return msg

    def publish_menu(self, msg, port):
        board = port.info.get("board", "unknown") if port else None
        self.menu.publish(msg, board, self.settings.get(), len(self.agents.history.badges), self.app[1])

    def handle(self, line, port):
        """Acts on a line from the meter: something that its button did, or a badge it has shown."""
        debug("device: %s" % line)
        try:
            event = json.loads(line) if line.startswith("{") else {}
        except ValueError:
            return
        kind, history = event.get("ev"), self.agents.history
        if kind == "tower":
            history.played(event.get("n", 0), event.get("row", 0))
        elif kind == "badge":
            history.badge_shown(event.get("n", -1))
        elif kind == "coat":
            coat = next_coat(self.settings.get()["coat"], len(history.badges))
            try:
                self.settings.set(coat=coat)
            except OSError as exc:
                log("cannot save the settings: %s" % exc)
                coat = "no other"
            port.send({"cmd": "toast", "v": "%s coat" % coat})
        elif kind == "open":
            asking = self.agents.snapshot()["asking"]
            app = short_app_name(self.app_of(asking, dry_run=False)) if asking else ""
            port.send({"cmd": "toast", "v": "opening %s" % app if app else "can't find its app"})


def trim_log():
    """Empties the log once it has grown long. launchd has it open for this program to write to."""
    log_file = os.fstat(2)
    if stat.S_ISREG(log_file.st_mode) and log_file.st_size > LOG_LIMIT:
        os.ftruncate(2, 0)
        os.lseek(2, 0, os.SEEK_SET)


class Menu:
    """Share a small local snapshot without project names, prompts, paths or USB identifiers."""

    def __init__(self):
        self.mac_only = os.environ.get("PIPNIK_MAC_ONLY") == "1"
        self.previous = None
        self.updated = 0
        self.failed = False

    def publish(self, msg, board, settings, badges, app):
        providers = []
        for p in msg["p"]:
            providers.append(dict(name=p["n"], fetched=p["ts"], status=p.get("st", "").replace("\n", " "),
                                  active=p["a"], windows=[
                                      dict(label=w["l"], used=w["u"], reset=w["r"]) for w in p["w"]]))
        data = dict(board=board, macOnly=self.mac_only, providers=providers, waiting="q" in msg, app=app if "q" in msg else "",
                    runs=msg["y"]["f"], minutes=msg["y"]["w"], streak=msg["y"]["s"],
                    level=msg.get("b", {}).get("l"), progress=msg.get("b", {}).get("x"),
                    hat=msg.get("b", {}).get("h"),
                    coats=[name for name, needed in COATS if needed <= badges],
                    preferences={k: settings[k] for k in Settings.DEFAULTS})
        if data == self.previous and 0 <= msg["t"] - self.updated < SEND_INTERVAL:
            return
        try:
            write_json(os.path.join(STATE_DIR, "menu.json"), dict(data, updated=msg["t"]))
        except OSError as exc:
            if not self.failed:
                self.failed = True
                try:
                    log("cannot update the menu: %s" % exc.strerror)
                except OSError:
                    pass  # the log may be on the same full disk
            return
        self.failed = False
        self.previous, self.updated = data, msg["t"]


def run_forever(explicit_port=None):
    feeder = Feeder()
    feeder.agents.start()
    finder = None if feeder.menu.mac_only else Finder(explicit_port)
    lender = Lender()
    port = None
    last_send = 0.0
    last_connect_try = 0.0
    last_sent = None
    waiting_logged = False
    log("feeder started")
    while True:
        trim_log()
        feeder.choose_accounts()
        now = time.time()
        if lender.lent():
            if port:
                port.close()
                port = None
            lender.hand_over()
            last_connect_try = 0.0  # take it back without delay
        elif finder is not None and port is None and now - last_connect_try >= 3:
            last_connect_try = now
            port = finder.connect(quiet=waiting_logged)
            if port:
                log("connected to %s (firmware %s%s)" % (port.path, port.info.get("fw"), started(port.info)))
                last_send, last_sent, waiting_logged = 0.0, None, False
                feeder.orders.insert(0, {"cmd": "fresh"})  # what it shows may be from a demo
                feeder.agents.history.played(port.info.get("best", 0), 0)  # in case nobody was listening
            elif not waiting_logged:
                log("waiting for the display to be plugged in")
                waiting_logged = True
        # Built even with no meter attached, which keeps the pace estimates going.
        msg = feeder.message(now)
        orders, feeder.orders = feeder.orders, []
        if port:
            try:
                for line in port.read_lines(0):
                    feeder.handle(line, port)
                # Before the update: a level gained in the meantime is shown after the welcome.
                for order in orders + feeder.festivities(now):
                    port.send(order)
                    debug("sent: %s" % json.dumps(order))
                content = {k: v for k, v in msg.items() if k != "t"}
                if content != last_sent or now - last_send >= SEND_INTERVAL:
                    port.send(msg)
                    last_send, last_sent = now, content
                    debug("sent: %s" % json.dumps(msg))
            except OSError as exc:
                log("lost the display: %s" % exc)
                port.close()
                port = None
        feeder.publish_menu(msg, port)
        # Sleep for a second, or until an agent changes state, the button is pressed or
        # someone wants the meter.
        wake = feeder.agents.wake
        ready, _, _ = select.select([wake] + ([port.fd] if port else []) + lender.watch(), [], [], 1)
        if wake in ready:
            os.read(wake, 4096)
