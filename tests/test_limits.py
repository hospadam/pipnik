#!/usr/bin/env python3
"""Tests for limits.py, and for statusline.py, which it hears from. Run:
python3 tests/test_limits.py"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

HOST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host")
sys.path.insert(0, HOST)
import limits as L
import statusline as S

NOW = 1_800_000_000
HOUR, DAY = 3600, 86400


def limit(used, resets):
    return {"used_percentage": used, "resets_at": resets}


def update(waited, five=None, week=None, session="a"):
    """What Claude Code tells of a session that has waited for so many milliseconds for answers."""
    limits = {name: limit for name, limit in (("five_hour", five), ("seven_day", week)) if limit}
    return dict({"session_id": session, "cost": {"total_api_duration_ms": waited}}, **({"rate_limits": limits} if limits else {}))


FIVE, WEEK = limit(24.4, NOW + 2 * HOUR + 180), limit(41, NOW + 3 * DAY + 5)
SESSION = dict(update(900, FIVE, WEEK), model={"display_name": "Opus"})


class Folder(unittest.TestCase):
    """With a folder for the state that is gone after the test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.state = os.path.join(self.tmp, "pipnik", "claude.json")

    def write(self, text):
        os.makedirs(os.path.dirname(self.state), exist_ok=True)
        with open(self.state, "w") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))

    def saved(self):
        with open(self.state) as f:
            return json.load(f)


class WhatClaudeCodeSays(unittest.TestCase):
    def after(self, *updates):
        """What is saved after these, a minute apart, as (5-hour limit, weekly limit, when)."""
        state = {}
        for i, details in enumerate(updates):
            state = S.to_save(details, state, NOW + 60 * i) or state
        used = [(state.get(name) or {}).get("used_percentage") for name in ("five_hour", "seven_day")]
        return (*used, (state["ts"] - NOW) // 60 if state.get("ts") else None)

    def test_both_limits_are_saved(self):
        state = S.to_save(SESSION, {}, NOW + 0.7)
        self.assertEqual({k: v for k, v in state.items() if k != "sessions"}, {"five_hour": FIVE, "seven_day": WEEK, "spend_limit": None, "ts": NOW})

    def test_a_limit_that_has_just_been_reset_is_not_forgotten(self):
        # Claude Code leaves it out until it is used again.
        before = {"five_hour": limit(90, NOW - HOUR), "seven_day": WEEK, "ts": NOW - 2 * HOUR}
        later = {"rate_limits": {"seven_day": limit(42, WEEK["resets_at"])}}
        self.assertEqual(S.to_save(later, before, NOW)["five_hour"], before["five_hour"])

    def test_a_limit_that_stays_away_is_no_longer_part_of_the_plan(self):
        before = {"five_hour": limit(90, NOW - DAY - 1), "seven_day": WEEK, "ts": NOW - 2 * DAY}
        self.assertIsNone(S.to_save({"rate_limits": {"seven_day": WEEK}}, before, NOW)["five_hour"])

    def test_before_the_first_answer_there_is_nothing_to_tell(self):
        self.assertFalse({"ts", "without", "five_hour"} & set(S.to_save(update(0), {}, NOW)))
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(0, session="b")), (24.4, 41, 0))

    def test_an_answer_without_limits_means_that_there_are_none(self):
        state = S.to_save(update(1200), {}, NOW)
        self.assertEqual((state["ts"], state["without"]), (0, NOW))
        # But not if there were some before: another session may be using an API key.
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(1200, session="b")), (24.4, 41, 0))
        self.assertNotIn("without", S.to_save(SESSION, state, NOW))  # nor once there are some

    def test_an_idle_session_does_not_bring_back_what_it_heard_long_ago(self):
        five, week = limit(60, FIVE["resets_at"]), limit(50, WEEK["resets_at"])
        idle, busy = update(9, FIVE, WEEK, "idle"), update(9, five, week, "busy")
        self.assertEqual(self.after(idle, busy, idle), (60, 50, 1))
        # Its 5-hour limit has been reset since, so it is left out.
        self.assertEqual(self.after(idle, busy, update(9, None, WEEK, "idle")), (60, 50, 1))
        # Nor does repeating the latest numbers make them any newer.
        self.assertEqual(self.after(idle, busy, busy, update(9, None, week, "busy")), (60, 50, 1))

    def test_nor_does_one_that_was_open_before_pipnik_came(self):
        busy = update(9, FIVE, WEEK, "busy")
        for five, week in ((limit(9, FIVE["resets_at"] + 1), WEEK), (FIVE, limit(9, WEEK["resets_at"] - 1)),
                           (limit(95, FIVE["resets_at"] - 5 * HOUR), WEEK), (None, limit(95, WEEK["resets_at"] - 7 * DAY))):
            self.assertEqual(self.after(busy, update(5, five, week, "open")), (24.4, 41, 0))
        # Unless it knows better.
        self.assertEqual(self.after(busy, update(5, limit(2, FIVE["resets_at"] + 5 * HOUR), WEEK, "open")), (2, 41, 1))
        self.assertEqual(self.after(busy, update(5, limit(25, FIVE["resets_at"] - 1), WEEK, "open")), (25, 41, 1))

    def test_a_session_that_was_cleared_has_had_no_answer(self):
        # It gets a new id, but still tells the limits from before.
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(0, FIVE, WEEK, "b")), (24.4, 41, 0))
        five = limit(30, FIVE["resets_at"])
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(0, FIVE, WEEK, "b"), update(3, five, WEEK, "b")), (30, 41, 2))

    def test_every_answer_counts(self):
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(10, FIVE, WEEK)), (24.4, 41, 1))
        # Less than before is possible too, such as with a bigger plan.
        less = limit(3, FIVE["resets_at"]), limit(8, WEEK["resets_at"])
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(10, *less)), (3, 8, 1))
        self.assertEqual(self.after(update(9, FIVE, WEEK), update(0, session="b"), update(5, *less, session="b")), (3, 8, 2))

    def test_it_does_not_remember_every_session_for_ever(self):
        state = {}
        for i in range(S.SESSIONS + 3):
            state = S.to_save(update(1, FIVE, WEEK, str(i)), state, NOW)
        self.assertEqual(list(state["sessions"]), [str(i) for i in range(3, S.SESSIONS + 3)])

    def test_the_line(self):
        self.assertEqual(S.line(SESSION, NOW), "Opus · 5h 24% (2h3m) · 7d 41% (3d)")
        self.assertEqual(S.line({"model": {"display_name": "Opus"}}, NOW), "Opus")
        self.assertEqual(S.line({"rate_limits": {"five_hour": limit(99.5, None)}}, NOW), "5h 100%")
        self.assertEqual([S.time_left(s) for s in (5, 60, 3 * HOUR, 47 * HOUR, 2 * DAY)], ["<1m", "1m", "3h0m", "47h0m", "2d"])


class AsTheStatusLine(Folder):
    """Runs the script the way Claude Code does."""

    def run_it(self, details, *args, **env):
        if not isinstance(details, bytes):
            details = json.dumps(details).encode()
        env = dict(os.environ, **dict({"HOME": self.tmp, "XDG_STATE_HOME": self.tmp}, **env))
        return subprocess.run([sys.executable, os.path.join(HOST, "statusline.py"), *args], input=details, capture_output=True, env=env)

    def test_it_saves_and_prints(self):
        done = self.run_it(SESSION, LC_ALL="C")  # a terminal that knows only ASCII
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertTrue(done.stdout.decode().startswith("Opus · 5h 24%"))
        self.assertEqual(self.saved()["seven_day"], WEEK)
        self.assertEqual(os.listdir(os.path.dirname(self.state)), ["claude.json"])  # nothing else is left behind

    def test_a_status_line_that_was_there_before_gets_everything(self):
        details = json.dumps(SESSION, ensure_ascii=False).encode() + b" \n"
        done = self.run_it(details, "cat; echo \"it's $((1 + 1))\" >&2; exit 3")
        self.assertEqual((done.stdout, done.stderr, done.returncode), (details, b"it's 2\n", 3))
        self.assertEqual(self.saved()["seven_day"], WEEK)
        self.assertEqual(os.listdir(os.path.dirname(self.state)), ["claude.json"])

    def test_it_gets_everything_even_if_there_is_nowhere_to_save_it(self):
        with open(os.path.join(self.tmp, "pipnik"), "w"):
            done = self.run_it(SESSION, "wc -c; exit 3")
        self.assertEqual((int(done.stdout), done.returncode), (len(json.dumps(SESSION)), 3))

    def test_it_can_stop_listening_to_itself(self):
        # What is written into a pipe that nobody reads any more has to end the one who writes, without a complaint.
        done = self.run_it(SESSION, "yes | head -1")
        self.assertEqual((done.stdout, done.stderr), (b"y\n", b""))

    def test_once_installed_it_saves_where_the_feeder_reads(self):
        os.makedirs(os.path.join(self.tmp, ".local/share/pipnik"))
        os.symlink(os.path.dirname(self.state), os.path.join(self.tmp, ".local/share/pipnik/state"))
        self.run_it(SESSION, XDG_STATE_HOME=self.tmp + "/elsewhere")
        self.assertEqual(self.saved()["seven_day"], WEEK)
        self.assertFalse(os.path.exists(self.tmp + "/elsewhere"))

    def test_whatever_comes_in_there_is_a_line(self):
        for junk in (b"", b"{oops", b"[1]", b'{"rate_limits": 5}', b'{"rate_limits": {"five_hour": "x"}}'):
            done = self.run_it(junk)
            self.assertEqual((done.stdout.count(b"\n"), done.returncode, done.stderr), (1, 0, b""), junk)
        for junk in ("[1, 2", "[1, 2]", '{"sessions": 5}', '{"five_hour": 5}', '{"sessions": {"a": 5}}'):
            self.write(junk)
            self.run_it(SESSION)
            self.assertEqual(self.saved()["five_hour"], FIVE, junk)

    def test_several_at_once(self):
        os.makedirs(os.path.dirname(self.state))
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda i: self.run_it(update(9, FIVE, WEEK, "session %d" % i)), range(24)))
        self.assertEqual(len(self.saved()["sessions"]), 24)


class Claude(Folder):
    def setUp(self):
        super().setUp()
        self.cache = os.path.join(self.tmp, ".claude.json")
        cache = mock.patch.object(L, "CLAUDE_CACHE", self.cache, create=True)
        cache.start()
        self.addCleanup(cache.stop)
        state = mock.patch.object(L, "CLAUDE_STATE", self.state)
        state.start()
        self.addCleanup(state.stop)

    def cached(self, age=10, account="me", used=96, five=None):
        with open(self.cache, "w") as f:
            json.dump({"oauthAccount": {"accountUuid": "me"}, "cachedUsageUtilization": {
                "accountUuid": account, "fetchedAtMs": (NOW - age) * 1000,
                "utilization": {"five_hour": five, "seven_day": {
                    "utilization": used, "resets_at": "2027-01-16T08:00:00+00:00"},
                    "limits": [{"kind": "weekly_scoped", "percent": 100}]}}}, f)

    def test_missing_cache_key_is_checked_once_per_revision(self):
        self.cached()
        with mock.patch.object(L.subprocess, "check_output", side_effect=L.subprocess.CalledProcessError(1, "plutil")) as read:
            L.read_claude(NOW)
            L.read_claude(NOW + 1)
            self.assertEqual(read.call_count, 1)

    def test_background_usage_refresh(self):
        self.cached()
        source = L.ClaudeSource()
        with mock.patch.object(L.time, "time", return_value=NOW):
            source.maybe_poll()
            source.thread.join(5)
        self.assertEqual(source.snapshot()["w"][0]["u"], 96)

    def test_newer_account_usage_replaces_old_status_line(self):
        self.write({"seven_day": limit(3, NOW + DAY), "ts": NOW - 4 * DAY})
        self.cached()
        got = L.read_claude(NOW)
        self.assertEqual(got["ts"], NOW - 10)
        self.assertEqual(got["w"], [{"l": "WEEK", "u": 96, "r": NOW + DAY, "d": 10080}])

    def test_expired_short_window_does_not_hide_weekly_usage(self):
        self.cached(five={"utilization": 80, "resets_at": "2027-01-15T07:00:00Z"})
        self.assertEqual(L.read_claude(NOW)["w"][0]["u"], 96)

    def test_cache_without_status_line(self):
        self.cached()
        self.assertEqual(L.read_claude(NOW)["w"][0]["u"], 96)

    def test_ignore_older_wrong_account_or_invalid_cache(self):
        self.write({"seven_day": WEEK, "ts": NOW - 30})
        for options in (dict(age=60), dict(account="other"), dict(used=None), dict(used=120)):
            self.cached(**options)
            self.assertEqual(L.read_claude(NOW)["w"][0]["u"], 41)

    def test_do_not_show_days_old_limits_as_current(self):
        self.write({"seven_day": limit(3, NOW + DAY), "ts": NOW - 4 * DAY})
        self.assertEqual(L.read_claude(NOW)["w"], [])

    def test_the_limits(self):
        self.write({"five_hour": FIVE, "seven_day": WEEK, "spend_limit": None, "ts": NOW - 5})
        got = L.read_claude(NOW)
        self.assertEqual([(w["l"], w["u"], w["r"], w["d"]) for w in got["w"]],
                         [("5 HR", 24.4, FIVE["resets_at"], 300), ("WEEK", 41.0, WEEK["resets_at"], 10080)])
        self.assertEqual((got["ts"], got.get("st")), (NOW - 5, None))

    def test_a_limit_that_has_been_reset_since(self):
        self.write({"five_hour": limit(97, NOW - 1), "seven_day": WEEK, "ts": NOW - HOUR})
        self.assertEqual([(w["u"], w["r"]) for w in L.read_claude(NOW)["w"]], [(0.0, 0), (41.0, WEEK["resets_at"])])

    def test_a_spending_limit(self):
        for period, label in (("daily", "DAY"), ("weekly", "WEEK"), ("monthly", "MONTH"), (None, "SPEND")):
            self.write({"spend_limit": dict(limit(12, NOW + DAY), period=period), "ts": NOW})
            self.assertEqual([w["l"] for w in L.read_claude(NOW)["w"]], [label])

    def test_what_it_says_when_there_are_none(self):
        with mock.patch.object(L.programs, "find", return_value=None):
            self.assertEqual(L.read_claude(NOW)["st"], "Claude Code\nnot found")
        with mock.patch.object(L.programs, "find", return_value="/x/claude"):
            self.assertEqual(L.read_claude(NOW)["st"], "open Claude Code\nto sync")
        for state, says in (({"ts": 0, "without": NOW}, "no plan limits\nreported"), ("{oops", "saved usage\nunreadable"),
                            ("[1]", "saved usage\nunreadable"), ({"five_hour": limit("x", 1)}, "saved usage\nunreadable")):
            self.write(state)
            got = L.read_claude(NOW)
            self.assertEqual((got["w"], got["st"]), ([], says))


class Codex(Folder):
    ANSWERS = '''#!%s
import json, sys
for line in sys.stdin:
    asked = json.loads(line)
    print("a line that is not JSON")
    print(json.dumps({"method": "something/happened"}))
    if asked["method"] == "initialize":
        assert asked["params"]["clientInfo"]["name"] == "pipnik"
        print(json.dumps({"id": asked["id"], "result": {}}))
    if asked["method"] == "account/rateLimits/read":
        print(json.dumps(dict({"id": asked["id"]}, **%r)))
    sys.stdout.flush()
'''
    LIMITS = {"rateLimits": {"planType": "prolite", "primary": {"usedPercent": 44, "windowDurationMins": 10080, "resetsAt": NOW + DAY},
                             "secondary": {"usedPercent": 3.26, "windowDurationMins": 300, "resetsAt": NOW + HOUR}}}

    def codex(self, script):
        path = os.path.join(self.tmp, "codex")
        with open(path, "w") as f:
            f.write(script)
        os.chmod(path, 0o755)
        return path

    def test_asking_it(self):
        path = self.codex(self.ANSWERS % (sys.executable, {"result": self.LIMITS}))
        self.assertEqual(L.query_codex(path), self.LIMITS)

    def test_a_refusal_says_why(self):
        refusal = "codex account authentication required to read rate limits"
        path = self.codex(self.ANSWERS % (sys.executable, {"error": {"code": 1, "message": refusal}}))
        with self.assertRaisesRegex(RuntimeError, "authentication required") as caught:
            L.read_codex(path, NOW)
        self.assertEqual(L.what_went_wrong(caught.exception), "sign in to\nCodex CLI")

    def test_one_that_is_gone_before_it_is_asked(self):
        def start(*args, **how):
            proc = popen(*args, **how)
            proc.wait()
            return proc

        popen, path = subprocess.Popen, self.codex("#!/bin/sh\necho '{\"id\": 0}'\n")
        with mock.patch.object(L.subprocess, "Popen", start), self.assertRaisesRegex(RuntimeError, "app-server exited"):
            L.query_codex(path)

    def test_an_api_key_has_no_limits(self):
        refusal = "chatgpt authentication required to read rate limits"
        path = self.codex(self.ANSWERS % (sys.executable, {"error": {"code": 1, "message": refusal}}))
        self.assertEqual(L.read_codex(path, NOW)["st"], "no plan limits\nreported")

    def test_one_that_does_not_answer(self):
        self.assertRaises(RuntimeError, L.query_codex, self.codex("#!/bin/sh\nread line\nexit 1\n"))
        started = time.time()
        self.assertRaises(TimeoutError, L.query_codex, self.codex("#!/bin/sh\nexec sleep 60\n"), 0.2)
        self.assertLess(time.time() - started, 5)

    def test_what_the_meter_gets(self):
        got = L.codex_provider(self.LIMITS, NOW)
        self.assertEqual((got["pl"], got["ts"]), ("Pro Lite", NOW))
        self.assertEqual([(w["l"], w["u"]) for w in got["w"]], [("5 HR", 3.3), ("WEEK", 44.0)])  # shortest first
        self.assertEqual(L.codex_provider({}, NOW)["st"], "no plan limits\nreported")
        self.assertEqual([L.window_label(m) for m in (45, 300, 180, 1440, 4320, 10080, 43200)],
                         ["45 MIN", "5 HR", "3 HR", "DAY", "3 DAY", "WEEK", "MONTH"])

    def test_whether_signing_in_would_help(self):
        for says, helps in (("401 Unauthorized; body={}", True), ("Please log out and sign in again.", True), ("not logged in", True),
                            ("502 Bad Gateway; body: <img alt='logo'> Sign in", False), ("503; content-type=text/html", False),
                            ("error sending request for url (https://auth.openai.com/oauth/token)", False),
                            ("ended by a signal, see the log", False)):
            self.assertEqual("sign in" in L.what_went_wrong(RuntimeError(says)), helps, says)

    def test_what_ends_up_in_a_bug_report(self):
        answer = ('failed to fetch rate limits: GET https://chatgpt.com/backend-api/usage failed: 401 Unauthorized; '
                  'content-type=application/json; body={"email": "me@example.com"}')
        self.assertEqual(L.in_short(RuntimeError(answer)), "failed to fetch rate limits: GET https://chatgpt.com/backend-api/usage "
                                                           "failed: 401 Unauthorized; content-type=application/json")
        self.assertEqual(L.in_short(RuntimeError("no plan for me@example.com in 1f3870be-274f-6c49\n of 3")), "no plan for ... in ... of 3")
        self.assertEqual(L.in_short(RuntimeError("body: x")), "RuntimeError")
        self.assertLessEqual(len(L.in_short(RuntimeError("so long " * 99))), 160)

    def test_the_last_numbers_stay_while_it_fails(self):
        logged, source = [], L.CodexSource()
        with mock.patch.object(L.programs, "find", return_value="/x/codex"), mock.patch.object(L, "log", logged.append), \
                mock.patch.object(L, "query_codex", side_effect=[OSError("no"), self.LIMITS, OSError("no"), OSError("no")]):
            source.poll()
            self.assertEqual(source.snapshot()["st"], "can't reach\nCodex")
            for _ in range(3):
                source.poll()
                self.assertEqual(len(source.snapshot()["w"]), 2)
                self.assertNotIn("st", source.snapshot())
        self.assertEqual(len(logged), 2)  # each trouble once, not every minute


if __name__ == "__main__":
    unittest.main()
