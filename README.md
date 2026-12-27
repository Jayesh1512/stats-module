> This module is one lego block of the [org-fractal](https://github.com/Jayesh1512/org-fractal-backend) system. It is developed and composed in the runtime monorepo [Jayesh1512/org-fractal-backend](https://github.com/Jayesh1512/org-fractal-backend); the system design doc lives at [docs/ARCHITECTURE.md](https://github.com/Jayesh1512/org-fractal-backend/blob/main/docs/ARCHITECTURE.md).

# orgmap.stats — Org Stats

Python, standard library only. Contract: lego 1.0.

Computes the header statistics for the frontend map from an Org snapshot —
the exact object `orgmap.org-project` produces. The caller projects the
ledger, passes the snapshot in, and gets back nine flat numbers. The module
is pure: it touches no store, reads no clock, uses no randomness. Same
snapshot in, same numbers out, byte for byte.

## The op

One op: `run`.

Input:

```json
{
  "org": { "name": "org-fractal", "teams": [ "…the Org object from orgmap.org-project…" ] },
  "today": "2026-12-27"
}
```

- `org` — the Org snapshot as produced by `orgmap.org-project`. Only the
  counting-relevant fields are read: `teams[].members[].type`,
  `teams[].members[].tasks[].status` and `teams[].members[].dailyDone`.
  Everything else (`name`, `tagline`, `color`, `handle`, …) is ignored.
- `today` — the caller's date, `YYYY-MM-DD`, the same value the caller passed
  to `orgmap.org-project` when it built the snapshot. Required for contract
  symmetry between the read-path modules; the module itself never reads a
  clock.

Output: a flat stats object. See the field table below.

## Output fields

| Field | Type | Meaning |
|---|---|---|
| `totalTeams` | integer ≥ 0 | Number of teams in the snapshot. |
| `people` | integer ≥ 0 | Members with `type: "person"` across all teams. |
| `agents` | integer ≥ 0 | Members with `type: "agent"` across all teams. |
| `totalMembers` | integer ≥ 0 | `people + agents`. |
| `totalTasks` | integer ≥ 0 | Task objects across all members of all teams, any status. |
| `running` | integer ≥ 0 | Tasks with `status: "in-progress"`. |
| `blocked` | integer ≥ 0 | Tasks with `status: "blocked"`. |
| `doneToday` | integer ≥ 0 | Tasks completed today: the sum of each member's `dailyDone`. |
| `doneTodayRatio` | number 0..1 | `doneToday / totalTasks`, rounded to 4 decimals; `0` when there are no tasks. |

### Counting rules

1. **`doneToday` sums `dailyDone`, never status counts.** The snapshot's Task
   carries no completion date, so a task finished yesterday still shows
   `status: "done"`. Counting statuses would inflate today's number with
   every prior day. `dailyDone` is the projection's today count, computed by
   `orgmap.org-project` against the same `today`, so summing it is the only
   sound source. See the "What the module cannot verify" note below.
2. **An unknown member type counts nobody.** A member with a missing or
   out-of-vocabulary `type` is not counted in `people`, `agents` or
   `totalMembers` — mirroring org-project's rule that an out-of-vocabulary
   `member_type` is skipped. Its tasks are still work in the org, so they
   count in `totalTasks`, `running` and `blocked`.
3. **Missing optional fields are zero or empty, never an error.** An org
   without `teams`, a team without `members`, a member without `tasks` or
   `dailyDone`: all tolerated as empty or zero. This mirrors org-project's
   tolerance style.
4. **Malformed shape is `BAD_INPUT`.** A present-but-wrong-typed value —
   `org` not an object, `teams` not an array, a team or member or task not an
   object — is a handled error with code `BAD_INPUT` and exit 1, never a
   crash and never a guessed number.

### What the module cannot verify

`doneToday` trusts the snapshot's `dailyDone` values. The Org shape has no
per-task completion date, so this module cannot recompute the today-only rule
itself; it inherits it from `orgmap.org-project`, which applied it with the
`today` the caller also passes here. If a caller builds a snapshot by hand,
a wrong `dailyDone` produces a wrong `doneToday` — garbage in, counted
garbage out. Nothing else in the output depends on caller-computed values.

## Output fields and the Header

Cross-checked by eye against `src/components/Header.tsx` in the frontend
repo (`orgs-map` app), which renders five stats: the org name, `focusLabel`
and four numbers.

| Header.tsx | Source |
|---|---|
| `org.teams.length` — label "teams" | `totalTeams` |
| person-member count — label "people" | `people` |
| agent-member count — label "agents" | `agents` |
| in-progress task count, accented — label "running" | `running` |
| `org.name`, `focusLabel` | not stats: the name is a passthrough of the snapshot and `focusLabel` is app state, not derivable from the Org |

`totalMembers`, `totalTasks`, `blocked`, `doneToday` and `doneTodayRatio` are
not rendered by Header.tsx today. They are trivially consumable numbers for
downstream dashboards and future header changes, and they cost nothing to
compute in the same pass. No stat Header.tsx needs is missing from the
output, and none was invented that the Org shape cannot support.

## Errors

- `BAD_INPUT` (exit 2) — the input failed the schema check at the boundary:
  a missing `today` or extra fields.
- `BAD_INPUT` (exit 1) — malformed shape the schema cannot express: `org`
  not an object, `teams` not an array, a team, member or task not an object,
  `today` empty. Missing optional fields are never an error; malformed ones are.
- `INTERNAL` (exit 1) — the output failed the module's own schema. A bug,
  not a caller problem.

## Structure

Ports and adapters, per spec/CONVENTIONS.md section 7. `src/main.py` is the
boundary, `src/service.py` holds `OrgStatsService`, the one class with the
one `run` method. `src/ports.py` is empty on purpose — the module is pure
and needs no port; the file is kept so the structure matches every other
module. `src/adapters.py` is empty for the same reason. `src/wire.py` is
generated from the schemas by `tools/lego_types.py`; regenerate it whenever
the schemas change, in the same commit.

## Run the tests

```sh
cd modules/stats-module
python3 -m unittest discover
```

Thirteen tests spawn the module as a process per call: an org with zero
teams, the full sample org copied from org-project's walkthrough fixture,
status counting, cross-team counting, today-only `doneToday`, bad `dailyDone`
tolerance, byte-identical determinism, missing-field tolerance, unknown
member types, and `BAD_INPUT` codes.

Conformance, from the lego-tools checkout:

```sh
python3 /tmp/lego-tools/tools/lego_conform.py modules/stats-module
```
