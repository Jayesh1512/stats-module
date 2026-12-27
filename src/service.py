"""The domain. One class, one public method per op.

Spec: spec/CONVENTIONS.md section 7.

This is the only file you should need to change to make the module do its job. It
receives its collaborators already constructed, depends only on the Protocols in
ports.py, and raises typed errors. It never touches stdin, stdout, or the exit code.

The count, in one paragraph: the request carries the Org snapshot exactly as
orgmap.org-project produced it. One pass over teams, then members, then tasks,
bumps nine counters. Two rules decide everything. First, the snapshot's Task
carries no completion date, so 'done today' is the sum of each member's dailyDone
-- the projection already applied the today-only rule with the same date -- and
never the count of status 'done' tasks, which includes every day. Second,
malformed shape is BAD_INPUT, but missing optional field is zero or empty: a
member without a 'tasks' key simply owns no tasks, mirroring org-project's
tolerance style. Nothing here reads a clock: 'today' arrives in the request,
which is what keeps the count deterministic (spec/CONTRACT.md section 5).
"""
from __future__ import annotations

from errors import LegoError
from wire import RunInput, RunOutput


class OrgStatsService:
    def __init__(self, log) -> None:
        self._log = log

    # -- ops ---------------------------------------------------------------

    def run(self, payload: RunInput) -> RunOutput:
        """The 'run' op: count the Org snapshot. Pure and deterministic."""
        self._log.info("run started")
        org = self._org(payload)
        self._today(payload)

        counts = {
            "totalTeams": 0,
            "people": 0,
            "agents": 0,
            "totalTasks": 0,
            "running": 0,
            "blocked": 0,
            "doneToday": 0,
        }

        teams = org.get("teams")
        if teams is None:
            teams = []
        if not isinstance(teams, list):
            raise self._malformed("org.teams", "array", teams)
        for index, team in enumerate(teams):
            if not isinstance(team, dict):
                raise self._malformed(f"org.teams[{index}]", "object", team)
            counts["totalTeams"] += 1
            self._count_team(team, counts)

        counts["totalMembers"] = counts["people"] + counts["agents"]
        total_tasks = counts["totalTasks"]
        ratio = round(counts["doneToday"] / total_tasks, 4) if total_tasks else 0.0

        self._log.info("org counted", teams=counts["totalTeams"],
                       people=counts["people"], agents=counts["agents"],
                       tasks=total_tasks, running=counts["running"],
                       blocked=counts["blocked"], doneToday=counts["doneToday"])
        # Field order matches schemas/run.output.json and the README table.
        return {
            "totalTeams": counts["totalTeams"],
            "people": counts["people"],
            "agents": counts["agents"],
            "totalMembers": counts["totalMembers"],
            "totalTasks": total_tasks,
            "running": counts["running"],
            "blocked": counts["blocked"],
            "doneToday": counts["doneToday"],
            "doneTodayRatio": ratio,
        }

    # -- input checks ------------------------------------------------------
    # These live in the service, not in the JSON Schema, so a malformed org is
    # reported as BAD_INPUT with exit 1 -- a handled error, not a crash and not
    # a usage refusal.

    @staticmethod
    def _malformed(where: str, expected: str, value) -> LegoError:
        return LegoError(
            "BAD_INPUT",
            f"{where} must be an {expected}, got {type(value).__name__}",
            retryable=False,
            details={"field": where})

    def _org(self, payload: RunInput) -> dict:
        org = payload.get("org")
        if not isinstance(org, dict):
            raise LegoError(
                "BAD_INPUT",
                f"org must be an object, got {type(org).__name__}",
                retryable=False)
        return org

    def _today(self, payload: RunInput) -> str:
        today = payload.get("today")
        if not isinstance(today, str) or not today:
            raise LegoError(
                "BAD_INPUT",
                "today must be a non-empty string such as '2026-12-27'",
                retryable=False)
        return today

    # -- the count ---------------------------------------------------------

    def _count_team(self, team: dict, counts: dict) -> None:
        members = team.get("members")
        if members is None:
            members = []
        if not isinstance(members, list):
            raise self._malformed("team.members", "array", members)
        for index, member in enumerate(members):
            if not isinstance(member, dict):
                raise self._malformed(f"team.members[{index}]", "object", member)
            self._count_member(member, counts)

    def _count_member(self, member: dict, counts: dict) -> None:
        member_type = member.get("type")
        if member_type == "person":
            counts["people"] += 1
        elif member_type == "agent":
            counts["agents"] += 1
        # An unknown or missing type counts nobody: org-project never emits one,
        # and guessing a bucket would turn a bad snapshot into a wrong number.

        daily_done = member.get("dailyDone")
        if isinstance(daily_done, int) and not isinstance(daily_done, bool) \
                and daily_done > 0:
            counts["doneToday"] += daily_done

        tasks = member.get("tasks")
        if tasks is None:
            tasks = []
        if not isinstance(tasks, list):
            raise self._malformed("member.tasks", "array", tasks)
        for task in tasks:
            if not isinstance(task, dict):
                raise self._malformed("member.tasks[i]", "object", task)
            counts["totalTasks"] += 1
            status = task.get("status")
            if status == "in-progress":
                counts["running"] += 1
            elif status == "blocked":
                counts["blocked"] += 1
