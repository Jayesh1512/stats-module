#!/usr/bin/env python3
"""Behaviour tests for orgmap.stats.

Spawns the module as a process per call, exactly like the app runtime will:
one JSON request on stdin, one JSON envelope on stdout, exit code checked.
Conformance is proven by tools/lego_conform.py; this file proves the module
actually counts the snapshot the way the module README claims.

The walkthrough fixture below is copied from
modules/org-project-module/tests/test_projection.py (never imported across
modules) and the sample Org is the org that fixture projects, per that test's
expected literal. Its expected stats were checked by eye against the frontend
Header component, src/components/Header.tsx. See the module README,
"Output fields and the Header".
"""
from __future__ import annotations

import json
import os
import subprocess
import unittest

MODULE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(MODULE_DIR, "src", "main.py")
MODULE_ID = "orgmap.stats"
TODAY = "2026-12-27"


def call(payload: dict, call_id: str = "test-1") -> tuple[int, dict, bytes]:
    """One contract invocation: one request in, one envelope out."""
    request = {
        "contract": "1.0",
        "callId": call_id,
        "moduleId": MODULE_ID,
        "op": "run",
        "input": payload,
        "context": {"cwd": MODULE_DIR, "env": {}},
    }
    proc = subprocess.run(
        ["python3", MAIN],
        input=json.dumps(request).encode("utf-8"),
        capture_output=True,
        cwd=MODULE_DIR,
        timeout=60,
    )
    body = json.loads(proc.stdout.decode("utf-8"))
    return proc.returncode, body, proc.stdout


def task(task_id: str, status: str, **extra) -> dict:
    """A task the way org-project renders one, status and id first."""
    return {
        "id": task_id,
        "title": extra.pop("title", f"Task {task_id}"),
        "progress": extra.pop("progress", 0),
        "status": status,
        "priority": extra.pop("priority", "medium"),
        "due": extra.pop("due", ""),
        "owner": extra.pop("owner", "mem_a"),
        **extra,
    }


def member(member_id: str, member_type: str, tasks: list, **extra) -> dict:
    """A member the way org-project renders one."""
    done = extra.pop("dailyDone", 0)
    goal = extra.pop("dailyGoal", len(tasks))
    return {
        "id": member_id,
        "type": member_type,
        "name": extra.pop("name", member_id),
        "handle": "@" + member_id,
        "role": extra.pop("role", "worker"),
        "status": extra.pop("status", "active"),
        "currentFocus": extra.pop("currentFocus", ""),
        "dailyGoal": goal,
        "dailyDone": done,
        "tasks": tasks,
    }


def walkthrough_org() -> dict:
    """The Org that org-project's walkthrough fixture projects: one team, one
    person lead, one agent, three tasks, one done today, one in progress."""
    return {
        "name": "org-fractal",
        "teams": [
            {
                "id": "team_outbound",
                "name": "Outbound",
                "tagline": "Fills the pipeline",
                "color": "#6366f1",
                "lead": "mem_ravi",
                "members": [
                    member(
                        "mem_ravi", "person",
                        [
                            task("task_1", "done", title="Draft outreach sequence",
                                 priority="high", progress=100),
                            task("task_2", "in-progress",
                                 title="Research target account", progress=30,
                                 due="2h"),
                            task("task_3", "todo", title="Score new leads",
                                 priority="low", due="Fri"),
                        ],
                        name="Ravi", role="lead", status="busy",
                        currentFocus="Research target account",
                        dailyDone=1, dailyGoal=3,
                    ),
                    member("mem_sourcer", "agent", [],
                           name="Sourcer"),
                ],
            },
        ],
    }


class ZeroTeamsTest(unittest.TestCase):
    def test_an_org_with_zero_teams_gives_all_zero_stats(self):
        code, body, _ = call({"org": {"name": "org-fractal", "teams": []},
                              "today": TODAY})
        self.assertEqual(code, 0, body)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["output"], {
            "totalTeams": 0,
            "people": 0,
            "agents": 0,
            "totalMembers": 0,
            "totalTasks": 0,
            "running": 0,
            "blocked": 0,
            "doneToday": 0,
            "doneTodayRatio": 0.0,
        })


class WalkthroughTest(unittest.TestCase):
    def test_the_full_sample_org_from_the_org_project_fixture(self):
        """The expected stats below mirror the Org that org-project's
        walkthrough fixture projects, checked by eye against
        src/components/Header.tsx. See the README section
        'Output fields and the Header'."""
        code, body, _ = call({"org": walkthrough_org(), "today": TODAY})
        self.assertEqual(code, 0, body)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["output"], {
            "totalTeams": 1,       # Header: org.teams.length
            "people": 1,           # Header: members with type 'person'
            "agents": 1,           # Header: members with type 'agent'
            "totalMembers": 2,
            "totalTasks": 3,
            "running": 1,          # Header: tasks with status 'in-progress'
            "blocked": 0,
            "doneToday": 1,        # sum of member.dailyDone
            "doneTodayRatio": 0.3333,  # 1/3, rounded to 4 decimals
        })


class CountingRulesTest(unittest.TestCase):
    def test_tasks_are_counted_by_status(self):
        """One task in each of the five statuses. running counts only
        'in-progress', blocked only 'blocked', and 'done' counts for no
        live-status bucket."""
        tasks = [
            task("t1", "todo"),
            task("t2", "in-progress"),
            task("t3", "review"),
            task("t4", "done"),
            task("t5", "blocked"),
        ]
        org = {"name": "org-fractal", "teams": [
            {"id": "team_x", "name": "X", "tagline": "", "color": "#6366f1",
             "lead": "", "members": [member("mem_a", "person", tasks)]},
        ]}
        code, body, _ = call({"org": org, "today": TODAY})
        self.assertEqual(code, 0, body)
        stats = body["output"]
        self.assertEqual(stats["totalTasks"], 5)
        self.assertEqual(stats["running"], 1)
        self.assertEqual(stats["blocked"], 1)
        self.assertEqual(stats["doneToday"], 0)

    def test_running_and_blocked_count_across_teams_and_members(self):
        org = {"name": "org-fractal", "teams": [
            {"id": "team_x", "name": "X", "tagline": "", "color": "#6366f1",
             "lead": "", "members": [
                 member("mem_a", "person",
                        [task("t1", "in-progress"), task("t2", "blocked")]),
             ]},
            {"id": "team_y", "name": "Y", "tagline": "", "color": "#22d3ee",
             "lead": "", "members": [
                 member("mem_b", "agent", [task("t3", "in-progress")]),
                 member("mem_c", "person", [task("t4", "blocked"),
                                            task("t5", "todo")]),
             ]},
        ]}
        code, body, _ = call({"org": org, "today": TODAY})
        self.assertEqual(code, 0, body)
        stats = body["output"]
        self.assertEqual(stats["totalTeams"], 2)
        self.assertEqual(stats["people"], 2)
        self.assertEqual(stats["agents"], 1)
        self.assertEqual(stats["totalMembers"], 3)
        self.assertEqual(stats["running"], 2)
        self.assertEqual(stats["blocked"], 2)


class DoneTodayTest(unittest.TestCase):
    def test_done_today_counts_daily_done_not_status_done(self):
        """Today-only counting, from the snapshot's point of view: a task with
        status 'done' finished on some earlier day, so org-project stamped it
        done but left dailyDone at 0. The stats module must sum dailyDone --
        which carries the today-only rule -- and must not count status 'done'
        tasks, or yesterday's work would inflate today's number."""
        org = {"name": "org-fractal", "teams": [
            {"id": "team_x", "name": "X", "tagline": "", "color": "#6366f1",
             "lead": "", "members": [
                 # finished yesterday: status 'done' but not today's work
                 member("mem_a", "person", [task("t1", "done")],
                        dailyDone=0),
                 # finished two tasks today, one still running
                 member("mem_b", "person",
                        [task("t2", "done"), task("t3", "in-progress")],
                        dailyDone=2),
             ]},
        ]}
        code, body, _ = call({"org": org, "today": TODAY})
        self.assertEqual(code, 0, body)
        stats = body["output"]
        self.assertEqual(stats["doneToday"], 2)  # only mem_b's dailyDone
        self.assertEqual(stats["totalTasks"], 3)

    def test_a_negative_or_non_integer_daily_done_counts_as_zero(self):
        org = {"name": "org-fractal", "teams": [
            {"id": "team_x", "name": "X", "tagline": "", "color": "#6366f1",
             "lead": "", "members": [
                 member("mem_a", "person", [], dailyDone=-3),
                 member("mem_b", "person", [], dailyDone="many"),
                 member("mem_c", "person", [], dailyDone=2),
             ]},
        ]}
        code, body, _ = call({"org": org, "today": TODAY})
        self.assertEqual(code, 0, body)
        self.assertEqual(body["output"]["doneToday"], 2)


class DeterminismTest(unittest.TestCase):
    def test_the_same_input_gives_byte_identical_output(self):
        request = {"org": walkthrough_org(), "today": TODAY}
        _, _, first = call(request, call_id="idem-1")
        _, _, second = call(request, call_id="idem-1")
        self.assertEqual(first, second)


class ToleranceTest(unittest.TestCase):
    def test_missing_optional_fields_are_treated_as_zero_or_empty(self):
        """A member without dailyDone or tasks, a team without members, an org
        without teams: none of these may throw. Mirrors org-project's
        tolerance style -- absent optional fields are zero or empty."""
        org = {
            "name": "org-fractal",
            "teams": [
                {"id": "team_x", "name": "X", "tagline": "", "color": "#6366f1",
                 "lead": ""},
                {"id": "team_y", "name": "Y", "tagline": "", "color": "#22d3ee",
                 "lead": "", "members": [
                     {"id": "mem_a", "type": "person", "name": "A"},
                 ]},
            ],
        }
        code, body, _ = call({"org": org, "today": TODAY})
        self.assertEqual(code, 0, body)
        stats = body["output"]
        self.assertEqual(stats["totalTeams"], 2)
        self.assertEqual(stats["people"], 1)
        self.assertEqual(stats["totalTasks"], 0)
        self.assertEqual(stats["doneToday"], 0)

    def test_a_member_with_an_unknown_type_is_ignored_but_its_tasks_count(self):
        """Mirrors org-project: an out-of-vocabulary member_type is skipped.
        Its tasks are still work in the org, so they count."""
        org = {"name": "org-fractal", "teams": [
            {"id": "team_x", "name": "X", "tagline": "", "color": "#6366f1",
             "lead": "", "members": [
                 member("mem_a", "robot", [task("t1", "in-progress")]),
                 member("mem_b", "agent", []),
             ]},
        ]}
        code, body, _ = call({"org": org, "today": TODAY})
        self.assertEqual(code, 0, body)
        stats = body["output"]
        self.assertEqual(stats["people"], 0)
        self.assertEqual(stats["agents"], 1)
        self.assertEqual(stats["totalMembers"], 1)
        self.assertEqual(stats["totalTasks"], 1)
        self.assertEqual(stats["running"], 1)


class BadInputTest(unittest.TestCase):
    def test_an_org_that_is_not_an_object_fails_with_bad_input(self):
        code, body, _ = call({"org": "not-an-object", "today": TODAY})
        self.assertEqual(code, 1, body)
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["error"]["code"], "BAD_INPUT")

    def test_an_org_that_is_not_a_list_of_teams_fails_with_bad_input(self):
        code, body, _ = call({"org": {"name": "o", "teams": "nope"},
                              "today": TODAY})
        self.assertEqual(code, 1, body)
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["error"]["code"], "BAD_INPUT")

    def test_a_team_that_is_not_an_object_fails_with_bad_input(self):
        code, body, _ = call({"org": {"name": "o", "teams": ["not-a-team"]},
                              "today": TODAY})
        self.assertEqual(code, 1, body)
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["error"]["code"], "BAD_INPUT")

    def test_a_missing_today_fails_as_bad_input(self):
        """A missing required field is caught by the boundary schema check,
        which is a usage refusal: exit 2, code BAD_INPUT (CONVENTIONS 9.4)."""
        code, body, _ = call({"org": {"name": "o", "teams": []}})
        self.assertEqual(code, 2, body)
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["error"]["code"], "BAD_INPUT")


if __name__ == "__main__":
    unittest.main()
