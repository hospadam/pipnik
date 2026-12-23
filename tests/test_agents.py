#!/usr/bin/env python3
"""Tests for agents.py. Run with: python3 tests/test_agents.py"""

import json
import os
import shlex
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import agents as A

NOW = 1_800_000_000


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))


def entry(kind, payload, t=NOW):
    return {"timestamp": stamp(t), "type": kind, "payload": payload}


def started(t=NOW):
    return entry("event_msg", {"type": "task_started"}, t)


def context(policy, reviewer="user"):
    return entry("turn_context", {"approval_policy": policy, "approvals_reviewer": reviewer, "cwd": "/x/Repo"})


def call(name, cid, text="", t=NOW, **more):
    return entry("response_item", dict({"type": "custom_tool_call", "name": name, "call_id": cid, "input": text}, **more), t)


def done(cid, kind="CommandExecution", t=NOW, began=None):
    """Codex logs this as soon as it is done with something."""
    return entry("event_msg", {"type": "item_completed", "item": {"id": cid, "type": kind}, "started_at_ms": (began or t) * 1000}, t)


def output(cid, t=NOW):
    return entry("response_item", {"type": "custom_tool_call_output", "call_id": cid, "output": "ok"}, t)


def answered(t=NOW):
    """The model has said all that it wants to for now."""
    return entry("token_usage_record", {}, t)


ESCALATED = '{"cmd":"make","sandbox_permissions":"require_escalated"}'
DONE = entry("event_msg", {"type": "task_complete"})
ABORTED = entry("event_msg", {"type": "turn_aborted"})
USER = entry("response_item", {"type": "message", "role": "user", "content": []})


class Claude(unittest.TestCase):
    def states(self, **fields):
        return [(a["state"], a.get("why")) for a in A.parse_claude([dict({"pid": 1, "cwd": "/a/b"}, **fields)])]

    def test_statuses(self):
        self.assertEqual(self.states(status="busy"), [("run", None)])
        self.assertEqual(self.states(status="idle"), [("idle", None)])
        self.assertEqual(self.states(status="waiting", waitingFor="permission prompt"), [("ask", A.APPROVAL)])
        self.assertEqual(self.states(status="waiting", waitingFor="input needed"), [("ask", A.QUESTION)])
        self.assertEqual(self.states(status="waiting", waitingFor="dialog open"), [])

    def test_background_sessions(self):
        self.assertEqual(self.states(state="blocked"), [("ask", A.QUESTION)])
        self.assertEqual(self.states(state="working"), [("run", None)])
        self.assertEqual(self.states(state="working", status="idle"), [("run", None)])  # such as between two rounds of a /loop
        self.assertEqual(self.states(state="done", status="idle"), [("idle", None)])
        self.assertEqual(self.states(state="done"), [])

    def test_ready_only_after_working(self):
        worked = set()

        def step(**sessions):
            listed = [{"sessionId": k, "cwd": "/a/b", "status": v} for k, v in sessions.items()]
            return {a["id"][7:]: a["state"] for a in A.mark_ready(A.parse_claude(listed), worked)}

        self.assertEqual(step(new="idle", job="busy"), {"job": "run"})
        self.assertEqual(step(new="idle", job="idle"), {"job": "ready"})
        self.assertEqual(step(new="idle", job="idle"), {"job": "ready"})
        self.assertEqual(step(new="busy", job="busy"), {"new": "run", "job": "run"})
        self.assertEqual(step(new="waiting", job="idle"), {"new": "ask", "job": "ready"})
        self.assertEqual(step(new="idle"), {"new": "ready"})
        self.assertEqual(step(), {})
        self.assertEqual(worked, set())

    def test_project_names(self):
        self.assertEqual(A.project_name("/u/Website/"), "Website")
        self.assertEqual(A.project_name("/u/Repo/.claude/worktrees/fix-1"), "Repo")
        self.assertEqual(A.project_name("/u/caf\u00e9"), "caf")
        self.assertEqual(A.project_name(None), "agent")
        self.assertEqual(len(A.project_name("/u/" + "x" * 90)), 27)


class FakeCodex(unittest.TestCase):
    PID = 500

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "2026", "12", "22", "rollout-a.jsonl")
        os.makedirs(os.path.dirname(self.path))
        self.source = A.CodexAgents(self.tmp.name)
        self.mtime = NOW
        self.codexes = {self.PID: NOW - 60}  # those that run -> since when
        self.open = {}  # log -> which of them have it open, see focus.open_logs
        self.commands = {}  # process id of a command -> which of them runs it, and since when
        self.folders = {}  # likewise -> its folder
        self.looks = self.stand_in("open_logs", lambda: {name: {pid: self.codexes[pid] for pid in pids if pid in self.codexes}
                                                         for name, pids in self.open.items()})
        self.asks = self.stand_in("commands_of", lambda codexes: {codex: {pid: since for pid, (by, since) in self.commands.items() if by == codex}
                                                                  for codex in codexes if codex in self.codexes})
        self.stand_in("folder_of", self.folders.get)

    def stand_in(self, name, function):
        patch = mock.patch.object(A, name, side_effect=function)
        self.addCleanup(patch.stop)
        return patch.start()

    def write(self, *entries, raw=None, path=None):
        with open(path or self.path, "ab") as f:
            for e in entries:
                f.write(json.dumps(e, separators=(",", ":")).encode() + b"\n")
            f.write(raw or b"")
        os.utime(path or self.path, (self.mtime, self.mtime))

    def meta(self, source="vscode"):
        return entry("session_meta", {"cwd": "/x/Start", "source": source})

    def state(self, now=NOW):
        return [(a["state"], a.get("why"), a["project"]) for a in self.source.poll(now)]


class Codex(FakeCodex):
    def test_run_start_comes_from_the_log(self):
        self.write(self.meta(), started(NOW - 500), context("never"))
        self.assertEqual(self.source.poll(NOW)[0]["began"], NOW - 500)

    def test_turn_runs_and_ends(self):
        self.write(self.meta())
        self.assertEqual(self.state(), [])
        self.write(started(), context("never"))
        self.assertEqual(self.state(), [("run", None, "Repo")])
        self.write(DONE)
        self.assertEqual(self.state(), [("ready", None, "Repo")])
        self.write(started())
        self.assertEqual(self.state(), [("run", None, "Repo")])

    def test_ready_expires(self):
        self.write(self.meta(), started(), context("never"), DONE)
        self.assertEqual(len(self.state(NOW + A.READY_LIMIT - 5)), 1)
        self.assertEqual(self.state(NOW + A.READY_LIMIT + 5), [])

    def test_one_shot_run_is_never_ready(self):
        self.write(self.meta("exec"), started(), context("never"))
        self.assertEqual(self.state(), [("run", None, "Repo")])
        self.write(DONE)
        self.assertEqual(self.state(), [])

    def test_async_question_outlives_the_turn_until_answered(self):
        self.write(self.meta(), started(), context("never"), call("request_user_input_async", "q1"), output("q1"))
        self.assertEqual(self.state(), [("ask", A.QUESTION, "Repo")])
        self.write(DONE)
        self.assertEqual(self.state(), [("ask", A.QUESTION, "Repo")])
        self.write(USER)
        self.assertEqual(self.state(), [])

    def test_ignored_question_expires(self):
        self.write(self.meta(), started(), call("request_user_input_async", "q1"), DONE)
        self.assertEqual(len(self.state(NOW + A.QUESTION_LIMIT - 5)), 1)
        self.assertEqual(self.state(NOW + A.QUESTION_LIMIT + 5), [])

    def test_interrupt_clears_everything(self):
        self.write(self.meta(), started(), context("on-request"), call("exec", "c1", ESCALATED), call("request_user_input_async", "q"))
        self.assertEqual(self.state(NOW + 60), [("ask", A.QUESTION, "Repo")])
        self.write(ABORTED)
        self.assertEqual(self.state(NOW + 61), [])

    def test_a_turn_lasts_as_long_as_its_codex(self):
        self.write(self.meta(), started(), context("never"), call("request_user_input", "q"))
        self.open["rollout-a.jsonl"] = {self.PID}
        for hours in (0.01, 1, 9):
            self.assertEqual(self.state(NOW + 3600 * hours), [("ask", A.QUESTION, "Repo")])
        self.source = A.CodexAgents(self.tmp.name)  # started again
        self.assertEqual(self.state(NOW + 10 * 3600), [("ask", A.QUESTION, "Repo")])
        self.looks.side_effect = OSError("no")
        self.assertEqual(len(self.state(NOW + 11 * 3600)), 1)  # not known, which changes nothing
        self.looks.side_effect = lambda: {}
        self.assertEqual(self.state(NOW + 12 * 3600), [])

    def test_a_codex_that_is_closed_in_the_middle_of_a_turn(self):
        self.write(self.meta(), started(), context("never"))
        self.open["rollout-a.jsonl"] = {self.PID}
        self.assertEqual(len(self.state()), 1)
        self.open.clear()
        self.assertEqual(len(self.state(NOW + 30)), 1)
        self.assertEqual(self.state(NOW + A.CODEX_QUIET), [])
        self.mtime = NOW + 200
        self.write(output("c1"))
        self.assertEqual(len(self.state(NOW + 200)), 1)  # it was there all along

    def test_one_that_was_gone_before_anyone_looked(self):
        self.write(self.meta(), started(), context("never"))
        self.assertEqual(len(self.state(NOW + 5)), 1)  # such as `codex exec`, killed soon after its start
        self.assertEqual(self.state(NOW + 65), [])
        self.source = A.CodexAgents(self.tmp.name)
        self.assertEqual(self.state(NOW + 70), [])

    def test_where_there_is_no_telling_a_turn_lasts_for_a_while(self):
        self.looks.side_effect = OSError("no")
        self.write(self.meta(), started(), context("never"))
        self.assertEqual(len(self.state(NOW + A.CODEX_SILENT_LIMIT - 5)), 1)
        self.assertEqual(self.state(NOW + A.CODEX_SILENT_LIMIT + 5), [])

    def test_picking_up_a_conversation_does_not_bring_its_last_turn_back(self):
        self.write(self.meta(), started(), context("never"))
        self.codexes = {7: NOW + 600}
        self.open["rollout-a.jsonl"] = {7}
        self.assertEqual(self.state(NOW + 605), [])
        self.mtime = NOW + 610
        self.write(started(NOW + 610))
        self.assertEqual(len(self.state(NOW + 3600)), 1)  # but the next one is its own

    def test_a_conversation_that_two_have_open(self):
        self.write(self.meta(), started(), context("never"))
        self.codexes[7] = NOW + 600
        self.open["rollout-a.jsonl"] = {self.PID, 7}
        self.assertEqual(len(self.state(NOW + 3600)), 1)

    def test_a_log_that_is_written_anew(self):
        self.write(self.meta(), started(), context("never"), call("exec", "c", "x" * 999))
        self.assertEqual(self.state(), [("run", None, "Repo")])
        os.remove(self.path)
        self.write(self.meta(), started(), context("never"), DONE)
        self.assertEqual(self.state(), [("ready", None, "Repo")])

    def test_entries_of_a_kind_that_nobody_knows(self):
        self.write(self.meta(), started(), context("never"))
        for payload in ({"type": "item_completed", "item": "x"}, {"type": "item_completed", "started_at_ms": None}, {"type": ["item_completed"]}):
            self.write(entry("event_msg", payload), entry("token_usage_record", payload))
        self.write(DONE)
        self.assertEqual(self.state(), [("ready", None, "Repo")])

    def test_open_logs_are_not_looked_up_every_second(self):
        self.write(self.meta(), started(), context("never"))
        self.open["rollout-a.jsonl"] = {self.PID}
        for t in range(0, 600, 10):
            self.state(NOW + t)
        self.assertEqual(self.looks.call_count, 10)
        self.write(DONE)
        for t in range(600, 1200, 10):
            self.state(NOW + t)
        self.assertEqual(self.looks.call_count, 10)

    def test_subagent_is_not_counted_twice(self):
        self.write(self.meta({"subagent": {}}), started(), context("never"))
        self.assertEqual(self.state(), [])
        self.write(DONE)
        self.assertEqual(self.state(), [])

    def test_half_written_line_is_read_once_complete(self):
        self.write(self.meta(), started(), context("never"))
        line = json.dumps(DONE, separators=(",", ":")).encode() + b"\n"
        self.write(raw=line[:20])
        self.assertEqual(len(self.state()), 1)
        self.write(raw=line[20:])
        self.assertEqual(self.state(), [("ready", None, "Repo")])

    def test_first_read_starts_at_the_current_turn(self):
        self.write(self.meta(), started(), context("on-request"), call("exec", "old", ESCALATED), DONE)
        self.write(started(), context("never"))
        self.assertEqual(self.state(), [("run", None, "Repo")])

    def test_what_there_can_be_thousands_of_is_not_listed_every_second(self):
        now = time.time()
        self.mtime = now
        old = os.path.join(self.tmp.name, "2020", "01", "01", "rollout-old.jsonl")
        today = os.path.join(self.tmp.name, time.strftime("%Y/%m/%d", time.localtime(now)), "rollout-new.jsonl")
        for path in (old, today):
            os.makedirs(os.path.dirname(path))
        turn = self.meta(), started(now), context("never")
        self.assertEqual(self.state(now), [])
        self.write(*turn, path=today)
        self.assertEqual(len(self.state(now + 1)), 1)  # a new session is noticed at once
        self.write(*turn, path=old)
        self.assertEqual(len(self.state(now + 2)), 1)  # one taken up again takes a moment longer...
        self.assertEqual(len(self.state(now + A.CodexAgents.LOOK_AT_ALL)), 2)
        self.write(DONE, path=old)
        self.assertEqual(sorted(s[0] for s in self.state(now + 21)), ["ready", "run"])  # ...and is followed from then on

    def test_quoted_log_text_is_not_mistaken_for_an_event(self):
        self.write(self.meta(), started(), context("never"), DONE)
        self.write(entry("response_item", {"type": "message", "role": "assistant", "content": json.dumps(started(), separators=(",", ":"))}))
        self.assertEqual(self.state(), [("ready", None, "Repo")])


class Approval(FakeCodex):
    """Codex does not log that it waits for approval, see agents.Call."""

    def setUp(self):
        super().setUp()
        self.second = 0
        self.open["rollout-a.jsonl"] = {self.PID}
        self.write(self.meta(), started(), context("on-request"))

    def call(self, name, cid, text="", at=0, path=None, over=True, **more):
        self.write(call(name, cid, text, NOW + at, **more), *([answered(NOW + at)] if over else []), path=path)

    def command(self, pid, at=0, folder="/x/Repo"):
        self.commands[pid] = (self.PID, NOW + at)
        self.folders[pid] = folder

    def watch(self, until, project="Repo"):
        """Looks once a second up to that one. Returns [(second, state)] for the first and for each change."""
        told = []
        while self.second <= until:
            state = {p: s for s, _, p in self.state(NOW + self.second)}.get(project)
            if not told or told[-1][1] != state:
                told.append((self.second, state))
            self.second += 1
        return told

    def test_what_asks_to_leave_the_sandbox_waits_until_it_has_a_process(self):
        for name in ("exec_command", "exec", "shell"):
            self.second = 0
            self.call(name, "c", ESCALATED)
            self.assertEqual(self.watch(9), [(0, "run"), (5, "ask")], name)
            self.command(1, at=10)
            self.assertEqual(self.watch(20), [(10, "ask"), (11, "run")], name)
            self.write(output("c"))
            self.commands.clear()

    def test_what_you_have_allowed_for_good_does_not_wait(self):
        for i, name in enumerate(("exec_command", "exec", "shell")):
            self.second = 0
            self.call(name, "c", ESCALATED)
            self.command(i)
            self.assertEqual(self.watch(12), [(0, "run")], name)
            self.write(output("c"))

    def test_what_takes_longer_than_it_may_waits(self):
        for name, text, seconds in (
            ("exec_command", '{"cmd":"rm -rf build"}', 10),
            ("exec_command", '{"cmd":"rm -rf build","yield_time_ms":20000}', 20),
            ("exec_command", '{"cmd":"rm -rf build","yield_time_ms":120000}', 30),  # which is all it gets
            ("write_stdin", '{"session_id":1,"chars":"y\\n"}', 10),
            ("apply_patch", "*** Begin Patch", 10),
            ("exec", 'await tools.exec_command({"cmd":"rm -rf build","yield_time_ms":1000})', 30),
            ("exec", '// @exec: {"yield_time_ms": 5000}\nawait tools.apply_patch(p)', 5),
            ("exec", '// @exec: {"yield_time_ms": 60000}\nawait tools.apply_patch(p)', 60),
            ("wait", '{"cell_id":"1"}', 10),
        ):
            self.second = 0
            self.call(name, "c", text)
            self.assertEqual(self.watch(90), [(0, "run"), (seconds + A.CODEX_PATIENCE + 2, "ask")], text)
            self.write(output("c"))
            self.assertEqual(self.watch(91), [(91, "run")])

    def test_what_nobody_knows_the_time_of_does_not_wait(self):
        for i, (name, text) in enumerate((
            ("shell", '{"command":["make"]}'),
            ("wait", '{"ids":["a"]}'),  # for subagents, in an older Codex
            ("write_stdin", '{"session_id":1,"chars":"","yield_time_ms":9000}'),  # which types nothing
            ("spawn_agent", ESCALATED),
        )):
            self.call(name, "c%d" % i, text, at=self.second)
            self.assertEqual(self.watch(self.second + 300)[-1][1], "run", name)
            self.write(output("c%d" % i, NOW + self.second))

    def test_tools_of_an_mcp_server_can_have_any_name(self):
        for i, name in enumerate(("exec", "wait", "exec_command", "shell", "write_stdin", "apply_patch", "request_user_input")):
            self.call(name, "c%d" % i, ESCALATED[:-1] + ',"cell_id":1,"chars":"y"}', at=200 * i, namespace="mcp__notes")
            self.assertEqual(self.watch(200 * i + 190), [(200 * i, "run")], name)
            self.write(output("c%d" % i))
            self.second = 200 * (i + 1)

    def test_nothing_waits_that_need_not_ask(self):
        for policy, reviewer in (("never", "user"), ({"granular": {"sandbox_approval": False}}, "user"), ("on-request", "auto_review")):
            self.second = 0
            self.write(context(policy, reviewer))
            self.call("exec", "c", ESCALATED)
            self.assertEqual(self.watch(60), [(0, "run")], policy)
        self.write(context({"granular": {"sandbox_approval": False, "mcp_elicitations": True}}))
        self.assertEqual(self.watch(62)[-1][1], "ask")  # it may be an MCP server that has a question

    def test_one_shot_runs_have_nobody_to_ask(self):
        os.remove(self.path)
        self.write(self.meta("exec"), started(), context("on-request"))
        self.call("exec_command", "c", ESCALATED)
        self.assertEqual(self.watch(60), [(0, "run")])

    # ---- several calls in one answer. Commands run side by side, and results are logged in the order of the calls

    def test_one_that_waits_next_to_one_that_runs(self):
        for i, (first, second) in enumerate(((ESCALATED, '{"cmd":"make"}'), ('{"cmd":"make"}', ESCALATED))):
            self.second = 0
            self.commands.clear()
            self.call("exec_command", "a", first, over=False)
            self.call("exec_command", "b", second)
            self.command(2 * i)
            self.assertEqual(self.watch(8), [(0, "run"), (5, "ask")])
            self.command(2 * i + 1, at=9)
            self.assertEqual(self.watch(20), [(9, "run")])
            self.write(output("a"), output("b"))

    def test_a_result_that_is_held_back_by_one_that_waits(self):
        self.call("exec_command", "a", '{"cmd":"make"}', over=False)
        self.call("exec_command", "b", '{"cmd":"rm -rf build"}')
        self.write(done("a", t=NOW + 1))
        self.assertEqual(self.watch(20), [(0, "run"), (15, "ask")])

    def test_what_is_done_no_longer_waits_even_if_its_result_does(self):
        self.call("exec_command", "a", ESCALATED)
        self.assertEqual(self.watch(9), [(0, "run"), (5, "ask")])
        self.write(done("a", t=NOW + 10))  # with a yes from you, and what follows is a slow hook
        self.assertEqual(self.watch(60), [(10, "run")])

    def test_what_is_done_does_not_wait_even_if_its_result_does(self):
        self.call("exec_command", "a", '{"cmd":"make"}', over=False)
        self.call("exec_command", "b", ESCALATED)
        self.write(done("b"))
        self.command(1)
        self.assertEqual(self.watch(60), [(0, "run")])

    def test_a_patch_waits_for_its_turn_before_it_can_wait_for_you(self):
        self.call("exec_command", "a", '{"cmd":"make","yield_time_ms":30000}', over=False)
        self.call("apply_patch", "b", "*** Begin Patch", over=False)
        self.call("exec_command", "c", ESCALATED)
        self.command(1)
        self.assertEqual(self.watch(29), [(0, "run")])
        self.commands.clear()
        self.write(done("a", t=NOW + 30), output("a", NOW + 30))
        self.assertEqual(self.watch(50), [(30, "run"), (45, "ask")])  # the patch
        self.write(done("b", "FileChange", t=NOW + 51), output("b", NOW + 51))
        self.assertEqual(self.watch(60), [(51, "run"), (56, "ask")])  # and then the command

    def test_a_patch_that_fails_is_only_known_by_its_result(self):
        self.call("apply_patch", "a", "nonsense", over=False)
        self.call("exec_command", "b", ESCALATED)
        self.write(output("a", NOW + 1))
        self.assertEqual(self.watch(20), [(0, "run"), (6, "ask")])

    def test_with_a_result_all_earlier_calls_are_over(self):
        self.call("exec_command", "a", ESCALATED, over=False)
        self.call("exec_command", "b", '{"cmd":"make"}')
        self.write(output("b"))
        self.assertEqual(self.watch(60), [(0, "run")])

    def test_nothing_is_late_while_the_model_is_still_writing(self):
        self.call("exec_command", "a", ESCALATED, over=False)
        self.assertEqual(self.watch(40), [(0, "run")])
        self.write(answered(NOW + 41))
        self.assertEqual(self.watch(60), [(41, "run"), (46, "ask")])

    def test_nor_is_a_script_that_gets_somewhere_meanwhile(self):
        self.call("exec", "c", "await tools.exec_command(c)", over=False)
        self.step(2)
        self.assertEqual(self.watch(60), [(0, "run")])

    def test_some_providers_do_not_tell_when_an_answer_is_over(self):
        self.call("exec_command", "a", '{"cmd":"make"}', over=False)
        self.write(output("a"))
        self.call("exec_command", "b", ESCALATED, over=False)  # so now it is known that this one does not
        self.assertEqual(self.watch(9), [(0, "run"), (5, "ask")])
        self.write(output("b"), answered(NOW + 9))
        self.call("exec_command", "c", ESCALATED, at=10, over=False)
        self.assertEqual(self.watch(30), [(10, "run")])

    def test_what_starts_no_commands_gets_no_credit_for_one(self):
        self.call("exec_command", "a", ESCALATED, over=False)
        self.call("spawn_agent", "b", '{"message":"go"}', over=False)
        self.call("apply_patch", "c", "*** Begin Patch")
        self.assertEqual(self.watch(6), [(0, "run"), (5, "ask")])
        self.command(1, at=7)
        self.assertEqual(self.watch(9), [(7, "run")])

    # ---- scripts

    def script(self, *tools, at=0, cid="c"):
        """One that uses these tools one after another. Those with a ! ask to leave the sandbox."""
        lines = ["await tools.%s(%s)" % (tool.strip("!"), ESCALATED if "!" in tool else "{}") for tool in tools]
        self.call("exec", cid, "\n".join(lines), at=at)

    def step(self, at, kind="CommandExecution", began=None):
        self.write(done("exec-1", kind, NOW + at, None if began is None else NOW + began))

    def test_a_script_can_wait_with_any_of_its_steps(self):
        self.script("update_plan", "exec_command", "apply_patch", "mcp__notes__find", "exec_command!", "exec_command!")
        self.assertEqual(self.watch(19), [(0, "run")])
        self.step(20, "McpToolCall")
        self.step(20)
        self.assertEqual(self.watch(25), [(20, "run")])  # that was the first command, and there is no patch yet
        self.step(26, "FileChange")
        self.assertEqual(self.watch(39), [(26, "run"), (31, "ask")])
        self.step(40)
        self.assertEqual(self.watch(49), [(40, "run"), (45, "ask")])
        self.command(1, at=50)
        self.assertEqual(self.watch(60), [(50, "ask"), (51, "run")])

    def test_what_a_script_may_do_can_be_followed_by_something_slow(self):
        self.script("exec_command!", "mcp__notes__find")
        self.step(0)
        self.assertEqual(self.watch(34), [(0, "run")])

    def test_the_steps_of_a_script_can_overtake_each_other(self):
        self.script("mcp__notes__find", "exec_command!", "exec_command")
        self.step(1)  # which was allowed
        self.assertEqual(self.watch(30), [(0, "run")])

    def test_only_a_command_can_leave_the_sandbox(self):
        self.script("mcp__notes__find!", "apply_patch")
        self.assertEqual(self.watch(30), [(0, "run")])

    def test_steps_of_an_earlier_script_do_not_count(self):
        self.script("exec_command", at=0, cid="a")
        self.write(output("a", NOW + 9))  # it goes on in the background
        self.second = 10
        self.script("exec_command!", at=10)
        self.assertEqual(self.watch(20), [(10, "run"), (15, "ask")])
        self.step(21, began=3)
        self.assertEqual(self.watch(25), [(21, "ask")])
        self.step(26, began=11)
        self.assertEqual(self.watch(30), [(26, "run")])

    def test_what_happens_in_a_script_counts_for_the_one_who_waits_for_it(self):
        self.call("wait", "w", '{"cell_id":"1"}')
        self.assertEqual(self.watch(9), [(0, "run")])
        self.step(10, began=-3)
        self.assertEqual(self.watch(40), [(10, "run"), (25, "ask")])

    def test_a_script_that_does_not_say_which_tools_it_uses(self):
        self.call("exec", "c", 'await eval(load("run"))("make", %s)' % ESCALATED)
        self.assertEqual(self.watch(9), [(0, "run"), (5, "ask")])
        self.step(10)
        self.assertEqual(self.watch(50), [(10, "run"), (45, "ask")])  # only its time is left to go by

    def test_a_script_can_wait_with_its_second_command(self):
        self.call("exec", "c", ESCALATED + ESCALATED)
        self.command(1, at=2)
        self.assertEqual(self.watch(45), [(0, "run"), (37, "ask")])  # its time after the last sign of life
        self.command(2, at=46)  # while the first is still at it
        self.assertEqual(self.watch(60), [(46, "ask"), (47, "run")])

    # ---- processes

    def test_what_was_running_before_does_not_count(self):
        self.command(1)
        self.call("exec_command", "c", ESCALATED, at=5)
        self.assertEqual(self.watch(12), [(0, "run"), (10, "ask")])

    def test_a_slow_hook_is_no_reason_to_worry(self):
        self.call("exec_command", "a", '{"cmd":"make"}', over=False)
        self.call("apply_patch", "b", "*** Begin Patch")
        self.write(done("a", t=NOW + 1))
        self.command(1, at=2)  # it holds the result back, and with that whatever comes next
        self.assertEqual(self.watch(300), [(0, "run")])
        self.commands.clear()
        self.assertEqual(self.watch(330)[-1][1], "ask")

    def test_a_process_id_that_is_used_again(self):
        self.call("exec_command", "a", ESCALATED)
        self.command(1)
        self.watch(20)
        self.write(output("a", NOW + 21))
        self.call("exec_command", "b", ESCALATED, at=30)
        self.command(1, at=30)
        self.assertEqual(self.watch(60), [(21, "run")])

    def test_a_command_that_ends_just_now(self):
        """The log is read first, and then the processes are listed. Something can happen in between."""
        self.call("exec_command", "c", ESCALATED)
        self.watch(3)
        self.asks.side_effect = lambda codexes: self.write(done("c", t=NOW + 4)) or {self.PID: {}}
        self.assertEqual(self.watch(20), [(4, "run")])

    def test_a_command_that_begins_just_now(self):
        other = self.path.replace("rollout-a", "rollout-b")
        self.open["rollout-b.jsonl"] = {self.PID}
        self.write(self.meta(), started(), entry("turn_context", {"approval_policy": "on-request", "cwd": "/x/Other"}), path=other)
        self.call("exec_command", "b", ESCALATED, at=10, path=other)
        self.assertEqual(self.watch(24, "Other")[-1][1], "ask")  # which has the processes listed all the time
        self.command(1, at=25)
        self.watch(26)
        self.call("exec_command", "c", ESCALATED, at=25)  # and only then this shows up in the log
        self.assertEqual(self.watch(40), [(27, "run")])

    def test_with_several_conversations_in_one_app_the_folder_counts(self):
        other = self.path.replace("rollout-a", "rollout-b")
        self.open["rollout-b.jsonl"] = {self.PID}
        self.write(self.meta(), started(), entry("turn_context", {"approval_policy": "on-request", "cwd": "/x/Other"}), path=other)
        self.call("exec_command", "a", ESCALATED)
        self.call("exec_command", "b", ESCALATED, path=other)
        self.command(1, folder="/x/Other/src")
        self.assertEqual(self.watch(6), [(0, "run"), (5, "ask")])
        self.second = 0
        self.assertEqual(self.watch(6, "Other"), [(0, "run")])
        self.command(2, at=6, folder="/x/Elsewhere")
        self.assertEqual(self.watch(12), [(7, "ask")])  # not from here, as far as anyone can tell
        self.command(3, at=13)
        self.assertEqual(self.watch(20)[-1][1], "run")
        self.write(output("a", NOW + 21))
        self.call("exec_command", "c", ESCALATED, at=21)
        self.command(4, at=21, folder="/x/Elsewhere")  # but there is no reason yet to think that it waits
        self.assertEqual(self.watch(30), [(21, "run")])

    def test_nothing_is_late_because_the_mac_was_asleep(self):
        self.call("exec", "a", "await tools.exec_command(c)")
        self.watch(10)
        self.second = 3600
        self.assertEqual(self.watch(3640), [(3600, "run"), (3635, "ask")])
        self.second = 7200
        self.assertEqual(self.watch(7205), [(7200, "ask")])  # but it still waits
        self.command(1, at=7206)
        self.assertEqual(self.watch(7210), [(7206, "run")])

    # ---- and Codex itself, which has to be there to wait for you

    def test_nothing_waits_once_its_codex_is_gone(self):
        self.call("exec_command", "c", ESCALATED)
        self.assertEqual(self.watch(9), [(0, "run"), (5, "ask")])
        self.codexes.clear()
        self.assertEqual(self.watch(70), [(10, "ask"), (11, "run"), (60, None)])
        self.source = A.CodexAgents(self.tmp.name)  # started again, such as after a power cut
        self.assertEqual(self.watch(200), [(71, None)])

    def test_a_codex_that_has_just_been_started(self):
        self.open.clear()
        self.assertEqual(self.watch(9), [(0, "run")])
        self.open["rollout-a.jsonl"] = {self.PID}
        self.call("exec_command", "c", ESCALATED, at=10)
        self.assertEqual(self.watch(20), [(10, "run"), (15, "ask")])

    def test_where_it_is_not_known_who_has_the_log_open_the_turn_goes_on(self):
        self.looks.side_effect = OSError("no")
        self.call("exec_command", "c", ESCALATED)
        self.assertEqual(self.watch(300), [(0, "run")])

    def test_nothing_waits_if_nobody_has_the_log_open(self):
        self.open.clear()
        self.call("exec_command", "c", ESCALATED)
        self.assertEqual(self.watch(80), [(0, "run"), (60, None)])
        self.assertLess(self.looks.call_count, 6)

    def test_nothing_waits_in_a_turn_that_another_codex_has_left(self):
        self.call("exec_command", "c", ESCALATED)
        self.codexes = {7: NOW + 20}
        self.open["rollout-a.jsonl"] = {7}
        self.second = 21
        self.assertEqual(self.watch(80), [(21, "run"), (60, None)])

    def test_it_stays_quiet_if_the_processes_cannot_be_listed(self):
        self.asks.side_effect = OSError("no")
        self.call("exec_command", "c", ESCALATED)
        self.assertEqual(self.watch(20), [(0, "run")])

    def test_processes_are_only_listed_if_something_is_late(self):
        self.call("exec", "a", "await tools.exec_command(c)")
        self.watch(33)
        self.assertEqual(self.asks.call_count, 0)
        self.assertEqual(self.watch(94)[-1][1], "ask")
        self.assertLessEqual(self.asks.call_count, 32)
        self.write(output("a", NOW + 95))
        self.asks.reset_mock()
        self.watch(300)
        self.assertEqual(self.asks.call_count, 0)

    def test_it_tells_since_when_it_waits(self):
        self.call("exec_command", "c", ESCALATED, at=7)
        self.watch(20)
        self.assertEqual(self.source.poll(NOW + 21)[0]["since"], NOW + 7)


class Summary(unittest.TestCase):
    def test_longest_waiting_is_shown_and_held(self):
        seen = {}
        a = {"id": "a", "state": "ask", "project": "A", "why": A.APPROVAL}
        b = {"id": "b", "state": "ask", "project": "B", "why": A.QUESTION}
        run = {"id": "r", "state": "run", "project": "R"}
        ready = {"id": "d", "state": "ready", "project": "D"}
        got = A.summarize([[a, run], [ready]], seen, NOW)
        self.assertEqual((got["running"], got["ready"]), ([1, 0], [0, 1]))
        got = A.summarize([[a], [b]], seen, NOW + 60)["ask"]
        self.assertEqual((got["j"], got["s"], got["m"], got["p"]), ("A", NOW, 1, 0))
        got = A.summarize([[], [b]], seen, NOW + 90)["ask"]
        self.assertEqual((got["j"], got["s"], got["m"], got["p"]), ("B", NOW + 60, 0, 1))
        self.assertIsNone(A.summarize([[run], []], seen, NOW + 99)["ask"])
        self.assertEqual(seen, {})

    def test_running_screen_lines(self):
        def agent(project, state="run"):
            return {"id": project + state, "state": state, "project": project}

        def lines(*by_provider):
            jobs, more = A.list_jobs(by_provider, {})
            return [(j["j"], j["p"], j["n"], j["f"]) for j in jobs], more

        self.assertEqual(lines([], []), ([], 0))
        got = lines([agent("zoo"), agent("Bar"), agent("zoo"), agent("abc", "ready"), agent("q", "ask")], [agent("zoo")])
        self.assertEqual(got, ([("Bar", 0, 1, 0), ("zoo", 0, 2, 0), ("zoo", 1, 1, 0), ("abc", 0, 1, 1)], 0))
        names = ["a", "b", "c", "d", "e", "f"]
        self.assertEqual(len(lines([agent(n) for n in names[:5]])[0]), 5)
        shown, more = lines([agent(n) for n in names] + [agent("f")])
        self.assertEqual(([s[0] for s in shown], more), (["a", "b", "c", "d"], 3))

    def test_a_line_tells_the_longest_running_agent(self):
        agents = [{"id": i, "state": "run", "project": "P"} for i in "abc"]
        agents.append({"id": "d", "state": "ready", "project": "P"})
        jobs, _ = A.list_jobs([agents], {"a": 500, "b": 300, "d": 100})
        self.assertEqual([(j["n"], j["s"], j["f"]) for j in jobs], [(3, 300, 0), (1, 0, 1)])


class Watcher(unittest.TestCase):
    class Source:
        def __init__(self, agents):
            self.agents = agents

        def poll(self, now):
            if isinstance(self.agents, Exception):
                raise self.agents
            return self.agents

    def test_a_brief_failure_does_not_clear_the_screen(self):
        logged = []
        w = A.AgentWatcher(logged.append)
        claude = self.Source([{"id": "a", "state": "run", "project": "P"}])
        w.sources = [("claude", claude), ("codex", self.Source([]))]
        with mock.patch.object(A.time, "time") as clock:
            clock.return_value = NOW
            self.assertEqual(w.check()["running"], [1, 0])
            claude.agents = OSError("no answer")
            clock.return_value = NOW + A.AgentWatcher.FORGIVE - 1
            self.assertEqual(w.check()["running"], [1, 0])
            clock.return_value = NOW + A.AgentWatcher.FORGIVE + 1
            self.assertEqual(w.check()["running"], [0, 0])
        self.assertEqual(len(logged), 1)

    def test_an_agent_that_has_not_been_heard_of_yet_is_not_gone(self):
        w = A.AgentWatcher()
        claude = self.Source(None)  # it takes its time after a restart
        w.sources = [("claude", claude), ("codex", self.Source([]))]
        w.history.runs = {"a": {"since": NOW - 60, "paused": 0}}
        with mock.patch.object(A.time, "time", return_value=NOW):
            self.assertEqual(w.check()["running"], [0, 0])
            claude.agents = [{"id": "a", "state": "ready", "project": "P"}]
            w.check()
            self.assertEqual(w.history.total, 1)  # it finished in the meantime
            w.history.runs = {"b": {"since": NOW - 60, "paused": 0}}
            claude.agents = OSError("no")
            w.good.clear()
            w.check()
        self.assertEqual(w.history.runs, {})  # nor does it wait for one that fails

    def test_changes_wake_the_feeder_once(self):
        w = A.AgentWatcher()
        w.sources = [("claude", self.Source([{"id": "a", "state": "run", "project": "P"}])), ("codex", self.Source([]))]
        with mock.patch.object(A.time, "time", return_value=NOW):
            w.check()
            self.assertEqual(os.read(w.wake, 100), b"!")
            os.set_blocking(w.wake, False)
            w.check()
            self.assertRaises(BlockingIOError, os.read, w.wake, 100)

    def test_sessions_started_by_another_session_are_left_out(self):
        table = {1: (0, "launchd"), 5: (1, "Ghostty"), 10: (5, "claude"), 11: (10, "python"), 12: (11, "claude"),
                 20: (5, "claude"), 30: (99, "claude")}
        source = A.ClaudeAgents()
        listed = lambda *pids: [{"id": str(p), "pid": p, "state": "run", "project": "P"} for p in pids]
        with mock.patch.object(A, "processes", return_value=table) as ps:
            for _ in range(3):
                self.assertEqual([a["pid"] for a in source.without_helpers(listed(10, 12, 20, 30))], [10, 20, 30])
            self.assertEqual(ps.call_count, 1)  # only looked up when someone new turns up
            self.assertEqual([a["pid"] for a in source.without_helpers(listed(12, None))], [12, None])
            table[40] = (12, "claude")
            self.assertEqual([a["pid"] for a in source.without_helpers(listed(12, 40))], [12])


class AskingClaude(unittest.TestCase):
    ONE_BUSY = '[{"sessionId": "s", "pid": 1, "cwd": "/x/P", "status": "busy"}]'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "claude")
        self.source = A.ClaudeAgents(os.path.join(tmp.name, "sessions"))
        finds = mock.patch.object(A.programs, "find", side_effect=lambda name: self.path)
        finds.start()
        self.addCleanup(finds.stop)

    def answer(self, script, wait=5):
        """Has a stand-in for the `claude` command do this from now on."""
        with open(self.path, "w") as f:
            f.write("#!/bin/sh\n%s\n" % script)
        os.chmod(self.path, 0o755)
        self.source.WAIT = wait

    def test_a_failure_lasts_until_there_is_an_answer(self):
        self.answer("echo >> %s; echo oops" % shlex.quote(self.path + ".log"))
        for t in (0, 1, 2):
            self.assertRaises(ValueError, self.source.poll, NOW + t)
        with open(self.path + ".log") as f:
            self.assertEqual(len(f.readlines()), 1)  # asked only once
        self.answer("echo '%s'" % self.ONE_BUSY)
        self.assertEqual([a["state"] for a in self.source.poll(NOW + A.CLAUDE_RECHECK)], ["run"])

    def test_a_slow_answer_holds_nothing_up(self):
        self.answer("echo '%s'" % self.ONE_BUSY)
        self.assertEqual(len(self.source.poll(NOW)), 1)
        self.answer("while [ ! -e %s ]; do sleep 0.02; done; echo '[]'" % shlex.quote(self.path + ".go"), wait=0.05)
        for t in (10, 20, 30):
            started = time.time()
            self.assertEqual(len(self.source.poll(NOW + t)), 1)  # what it said last
            self.assertLess(time.time() - started, 2)
        open(self.path + ".go", "w").close()
        self.source.WAIT = 5
        self.assertEqual(self.source.poll(NOW + 31), [])

    def test_no_answer_at_all(self):
        self.answer("exec sleep 60", wait=0.05)
        self.assertIsNone(self.source.poll(NOW))
        first = self.source.asking
        self.assertRaises(TimeoutError, self.source.poll, NOW + A.CLAUDE_PATIENCE)
        self.assertIsNotNone(first.poll())  # it has been stopped
        # Still a failure while the next one is on its way, so that old news gets dropped.
        self.assertRaises(TimeoutError, self.source.poll, NOW + A.CLAUDE_PATIENCE + 1)
        self.source.give_up()

    def test_no_claude_here(self):
        self.path = None
        self.assertEqual(self.source.poll(NOW), [])


if __name__ == "__main__":
    unittest.main()
