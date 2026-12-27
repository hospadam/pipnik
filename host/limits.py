"""How much of each plan has been used.

Claude  The newer of Claude Code’s usage cache and its status line.
OpenAI  `codex app-server`, asked for account/rateLimits/read. Codex does its own
        authentication; this program never reads a token.

Either comes out as an account for the meter: see `p` in Feeder.message.
"""

from datetime import datetime
from functools import lru_cache
import json
import os
import re
import select
import subprocess
import threading
import time

import programs
from demo import CLAUDE_COLOR, OPENAI_COLOR
from device import STATE_DIR, debug, log
from version import VERSION

CLAUDE_STATE = os.path.join(STATE_DIR, "claude.json")

CODEX_INTERVAL = 180  # seconds between OpenAI limit checks
CODEX_RETRY = 60  # seconds before retrying a failed check

PLAN_NAMES = {
    "free": "Free",
    "go": "Go",
    "plus": "Plus",
    "pro": "Pro",
    "prolite": "Pro Lite",
    "team": "Team",
    "business": "Business",
    "enterprise": "Enterprise",
    "edu": "Edu",
}

# ---------------------------------------------------------------------------
# Claude: read what the status line saved
# ---------------------------------------------------------------------------

DAY = 1440  # minutes
PERIODS = {"daily": ("DAY", DAY), "weekly": ("WEEK", 7 * DAY), "monthly": ("MONTH", 30 * DAY)}


def claude_windows(state):
    """(what was reported, label, length in minutes) of each limit in the saved state."""
    spend = state.get("spend_limit")
    period = spend.get("period") if isinstance(spend, dict) else None
    named = (
        (state.get("five_hour"), ("5 HR", 300)),
        (state.get("seven_day"), ("WEEK", 7 * DAY)),
        (spend, PERIODS.get(period, ("SPEND", 0))),  # for those behind a company's gateway
    )
    return [(win, label, minutes) for win, (label, minutes) in named if isinstance(win, dict)]


CLAUDE_CACHE = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~"), ".claude.json")
CLAUDE_MAX_AGE = 5 * 3600  # one short window without a fresh reading


@lru_cache(maxsize=1)
def cached_usage(path, modified_ns, size):
    """Keep only normalized plan limits between polls. Claude Code's config can be large."""
    try:
        return extract_usage(path)
    except subprocess.CalledProcessError:
        return {}  # Optional keys are absent on older installations.
    except (KeyError, ValueError, AttributeError, TypeError, OverflowError):
        report_cache_failure("unrecognized format")
        return {}


def extract_usage(path):
    # Let macOS select these fields so unrelated settings never enter the feeder.
    def field(key, fmt):
        return subprocess.check_output(
            ["/usr/bin/plutil", "-extract", key, fmt, "-o", "-", path],
            stderr=subprocess.DEVNULL, timeout=2)

    usage = json.loads(field("cachedUsageUtilization", "json"))
    account = field("oauthAccount.accountUuid", "raw").decode().strip()
    if not account or usage["accountUuid"] != account:
        return {}
    state = {"ts": int(usage["fetchedAtMs"]) // 1000}
    for name in ("five_hour", "seven_day"):
        window = usage["utilization"].get(name)
        if window is None:
            continue
        try:
            used = window["utilization"]
            if type(used) not in (float, int) or not 0 <= used <= 100:
                continue
            reset = datetime.fromisoformat(window["resets_at"].replace("Z", "+00:00"))
            if reset.tzinfo is None or reset.timestamp() <= state["ts"]:
                continue
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
            continue
        state[name] = {"used_percentage": used, "resets_at": int(reset.timestamp())}
    return state if claude_windows(state) else {}


@lru_cache(maxsize=8)
def report_cache_failure(reason):
    log("Cannot read Claude usage cache (%s)" % reason)


def claude_state(now):
    # Apps that run Claude Code can update the account cache without ever invoking
    # the terminal status line. Compare observation times, not config file times.
    try:
        info = os.stat(CLAUDE_CACHE)
        cached = cached_usage(CLAUDE_CACHE, info.st_mtime_ns, info.st_size)
        if cached.get("ts", 0) > now:
            cached = {}
    except FileNotFoundError:
        cached = {}
    except (OSError, subprocess.SubprocessError) as exc:
        report_cache_failure(type(exc).__name__)
        cached = {}
    try:
        with open(CLAUDE_STATE) as f:
            state = json.load(f)
        if cached and cached["ts"] > max(int(state.get("ts") or 0), int(state.get("without") or 0)):
            return cached
        return state
    except (OSError, ValueError, AttributeError, TypeError):
        if cached:
            return cached
        raise


def read_claude(now):
    prov = {"n": "Claude", "c": CLAUDE_COLOR, "pl": "", "ts": 0, "w": []}
    try:
        state = claude_state(now)
        prov["ts"] = int(state.get("ts") or 0)
        for win, label, minutes in claude_windows(state)[:2]:  # the meter has room for two
            used = float(win.get("used_percentage") or 0)
            resets = int(win.get("resets_at") or 0)
            if resets and resets <= now:
                # The window has rolled over since Claude Code last reported it.
                used, resets = 0.0, 0
            prov["w"].append({"l": label, "u": round(used, 1), "r": resets, "d": minutes})
        if prov["w"] and now - prov["ts"] >= CLAUDE_MAX_AGE:
            prov.update(w=[], st="open Claude Code\nto sync")
        elif not prov["w"]:
            # It answers, but without limits: an API key, for one, has none.
            prov["st"] = "no plan limits\nreported" if state.get("without") else "open Claude Code\nto sync"
    except FileNotFoundError:
        prov["st"] = "open Claude Code\nto sync" if programs.find("claude") else "Claude Code\nnot found"
    except (OSError, ValueError, TypeError, AttributeError):
        prov.update(w=[], st="saved usage\nunreadable")
    return prov


# ---------------------------------------------------------------------------
# OpenAI: ask the Codex app server
# ---------------------------------------------------------------------------


def query_codex(binary, timeout=25):
    """Start `codex app-server`, read the account's rate limits, and stop it again."""
    proc = subprocess.Popen(
        [binary, "app-server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=programs.environment(binary),
    )
    deadline = time.time() + timeout
    buf = b""

    def send(obj):
        try:
            proc.stdin.write((json.dumps(obj) + "\n").encode())
            proc.stdin.flush()
        except BrokenPipeError:
            pass  # it is gone. wait_for() reads what it said before that

    def wait_for(msg_id):
        nonlocal buf
        while True:
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("id") == msg_id:
                    if "error" in msg:
                        err = msg["error"]
                        raise RuntimeError(err.get("message") if isinstance(err, dict) else str(err))
                    return msg.get("result") or {}
            remaining = deadline - time.time()
            if remaining <= 0:
                raise TimeoutError("codex app-server did not answer")
            ready, _, _ = select.select([proc.stdout], [], [], min(remaining, 1.0))
            if ready:
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError("codex app-server exited")
                buf += chunk

    try:
        send(
            {
                "method": "initialize",
                "id": 0,
                "params": {"clientInfo": {"name": "pipnik", "title": "Pipnik", "version": VERSION}},
            }
        )
        wait_for(0)
        send({"method": "initialized", "params": {}})
        send({"method": "account/rateLimits/read", "id": 1})
        return wait_for(1)
    finally:
        for pipe in (proc.stdin, proc.stdout):
            try:
                pipe.close()
            except OSError:
                pass  # it went away before reading everything
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
            proc.wait()


def window_label(minutes):
    if minutes == 300:
        return "5 HR"
    if minutes == DAY:
        return "DAY"
    if minutes == 7 * DAY:
        return "WEEK"
    if minutes >= 28 * DAY:
        return "MONTH"
    if minutes >= DAY:
        return "%d DAY" % round(minutes / DAY)
    if minutes >= 60:
        return "%d HR" % round(minutes / 60)
    return "%d MIN" % minutes


def codex_provider(result, now):
    limits = result.get("rateLimits") or {}
    prov = {
        "n": "OpenAI",
        "c": OPENAI_COLOR,
        "pl": PLAN_NAMES.get(str(limits.get("planType") or "").lower(), str(limits.get("planType") or "")),
        "ts": int(now),
        "w": [],
    }
    for key in ("primary", "secondary"):
        win = limits.get(key)
        if not isinstance(win, dict):
            continue
        minutes = int(win.get("windowDurationMins") or 0)
        prov["w"].append(
            {
                "l": window_label(minutes) if minutes else key.upper()[:7],
                "u": round(float(win.get("usedPercent") or 0), 1),
                "r": int(win.get("resetsAt") or 0),
                "d": minutes,
            }
        )
    prov["w"].sort(key=lambda w: w["d"] or 10**9)  # shortest window first
    if not prov["w"]:
        prov["st"] = "no plan limits\nreported"
    return prov


def read_codex(binary, now):
    """The OpenAI account, asked for just now."""
    try:
        result = query_codex(binary)
    except RuntimeError as exc:
        # This is what it says to someone with an API key. Without any sign-in, it says
        # "codex account authentication required ...".
        if "chatgpt authentication required" not in str(exc):
            raise
        result = {}
    return codex_provider(result, now)


def without_body(exc):
    """What Codex says, but for what a server answered. It passes on all of that, even a whole page."""
    return " ".join(re.split(r"\bbody\b", str(exc))[0].split())


def what_went_wrong(exc):
    """What to show instead of numbers after a check that failed."""
    if isinstance(exc, FileNotFoundError):
        return "Codex CLI\nnot found"
    text = re.sub(r"https?:\S+", "", without_body(exc))
    if re.search(r"auth|\b(log|sign)(ged|ed)? ?(in|out)\b", text, re.I):
        return "sign in to\nCodex CLI"
    return "can't reach\nCodex"


def in_short(exc):
    """The same for the log and for bug reports, without e-mail addresses and the numbers of accounts."""
    text = without_body(exc)
    text = re.sub(r"\S+@\S+", "...", text)
    text = re.sub(r"[\w-]*\d[\w-]*", lambda word: word.group(0) if len(word.group(0)) < 12 else "...", text)
    return text[:160].rstrip(" ;:,") or type(exc).__name__


class PlanSource:
    """Keep slow provider checks out of the USB loop."""

    def __init__(self, name, color, interval):
        self.interval = interval
        self.lock = threading.Lock()
        self.result = {"n": name, "c": color, "pl": "", "ts": 0, "w": [], "st": "checking..."}
        self.next_poll = 0.0
        self.thread = None
        self.trouble = None  # what the last check failed with, if it did

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.result))

    def maybe_poll(self):
        if time.time() < self.next_poll or (self.thread and self.thread.is_alive()):
            return
        self.next_poll = time.time() + self.interval
        self.thread = threading.Thread(target=self.poll, daemon=True)
        self.thread.start()


class ClaudeSource(PlanSource):
    def __init__(self):
        super().__init__("Claude", CLAUDE_COLOR, 2)

    def poll(self):
        prov = read_claude(int(time.time()))
        with self.lock:
            self.result = prov


class CodexSource(PlanSource):
    def __init__(self, interval=CODEX_INTERVAL):
        super().__init__("OpenAI", OPENAI_COLOR, interval)

    def poll(self):
        binary = programs.find("codex")
        try:
            if not binary:
                raise FileNotFoundError("codex not found")
            prov = read_codex(binary, time.time())
            with self.lock:
                self.result = prov
            self.trouble = None
            debug("codex: %s" % json.dumps(prov))
        except Exception as exc:
            if str(exc) != self.trouble:  # say it once, not every minute
                self.trouble = str(exc)
                log("codex check failed: %s" % in_short(exc))
            self.next_poll = time.time() + CODEX_RETRY
            with self.lock:
                # Keep the last good numbers on screen; their age shows they are old.
                if not self.result.get("w"):
                    self.result["st"] = what_went_wrong(exc)
