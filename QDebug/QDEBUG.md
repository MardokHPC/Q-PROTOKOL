# QDebug — the defect cycle of a software repo

> **QDebug-1 · 17/12/2026.** One local registry, one rule, one built-in check.
> QDebug is an extension of the local `qp` layer: it is added after a core (`QDev-1`, `QHPC-1` or
> `QMath-1`) with `qp add qdebug` and owns only its own local file (`QBUGS.md`, resolved through
> the layer mapping). It never duplicates or writes core files (`QAGENTS.md`, `QHANDOFF.md`,
> `QPROJECT.json`, the core registry files), and its check is built into `qp`; no script or hook
> is copied into the project.

## The rule

**A defect without status and evidence does not exist.** Every defect lives in `QBUGS.md` with an
ID, a status and the evidence that status promises: reproduction, evidence/test, state, closure
with a regression test.

| status | meaning | required fields |
|---|---|---|
| `open` | reported, not reproduced yet | `symptom` and `date`; `reproduction`, `evidence`, `regression` may be `—` |
| `reproduced` | reproduced with a visible test or artifact | `reproduction` (command or `path[:line]`) and `evidence` (`path[:line]`); `regression` may be `—` |
| `closed` | fix verified by a regression test | `reproduction`, `evidence` and `regression` (`path[:line]`); both pointers resolve |

The registry table is fixed:

```text
| id | symptom | status | reproduction | evidence | regression | date |
```

- `id`: `B-xx` (two or more digits), unique, never reused; rows are appended at the bottom.
- `status`: one of `open`, `reproduced`, `closed`.
- `date`: ISO date (`YYYY-MM-DD`) of the last status change.
- `reproduction`: the command or pointer that shows the defect; not `—` from `reproduced` on.
- `evidence`: a `path[:line]` pointer to a test or artifact; required from `reproduced` on.
- `regression`: a `path[:line]` pointer to the regression test; required when `closed`.
- No `|` inside table cells. Pointers are relative to the repository root, with no `..`, drive,
  symlink/junction/hardlink component or escape.
- `QBUGS.md` is a local layer file and is never staged or tracked. The pre-commit hook installed
  by `qp init` runs `qp check --staged`: the registry is read from the working tree and the
  pointers resolve in the git index of the commit. Run `qp check` without `--staged` to resolve
  the pointers in the working tree.

## The check

The QDebug check is built into `qp` and enabled for the worktree when QDebug is added. It is a
deterministic local check using Python 3.8+ standard library and git only; it uses no network,
credentials or hardware and runs in the hook path through `qp check --staged`.

```bash
qp check              # working tree
qp check --staged     # git index, as the pre-commit hook runs it
```

Exit codes follow the suite:

- `0`: `QBUGS.md` is a valid registry and every required pointer resolves;
- `1`: a rule is violated (bad ID, duplicate ID, invalid status, malformed row, bad date, missing
  required field, unresolved or out-of-range pointer);
- `2`: no verdict can be supported (missing `QBUGS.md`, missing QDebug marker or table, malformed
  layout, layer absent, usage or configuration error); configuration errors never warn.

The check validates the registry structure and the existence of the cited lines: it does not execute the
reproduction command, does not execute tests and does not prove that a bug is fixed. The test run
remains the project's own evidence; the check makes the evidence pointer and the cycle mechanical.

## How to install

QDebug is added to an existing local layer, after the core:

```bash
qp add qdebug [--dry-run]
```

Prerequisites: the clone has a core layer installed with `qp init qdev|qhpc|qmath` (so its
protocol is `QDev-1`, `QHPC-1` or `QMath-1`), and `qp verify` is green. QDebug supports all three
cores; a folder without a core layer or with an unsupported protocol is refused with exit `2` and
nothing is written.

- **local only**: `qp add` writes only QDebug's data file, the registry carrying the QDebug-1
  marker (`<!-- QDebug-1 -->`), default `QBUGS.md`. The physical name is resolved through the
  per-worktree mapping in `<gitdir>/qprotocol/names.json`: a collision prepends another `Q` and
  records the result. The file is excluded through the layer's anchored exclude block and is
  never staged or tracked; the leak guard fails `qp check` when a layer path is staged or tracked.
- **built-in check**: no check script is copied into the project; the QDebug check lives in `qp`
  and is enabled for the worktree when QDebug is added.
- **additive and idempotent**: a second run skips the existing QDebug-1 registry; a pre-existing
  file without the QDebug-1 marker at the resolved path is refused with exit `2` and nothing is
  written; `--dry-run` shows without writing.
- `qp add qdebug` never edits core files (`QAGENTS.md`, `QHANDOFF.md`, `QPROJECT.json`,
  `QSTATE.md`), the project's own files (`BUGS.md`, tracked documents, `.gitignore`) or the hook.
  There is no installer and no per-extension hook.

The folder is ready when `qp verify` is green and `qp status` shows the resolved registry name.
The pre-commit hook managed by `qp init` runs any pre-existing hook first (as the delegate,
never disabled) and, when that succeeds, `qp hook pre-commit`, which runs `qp check --staged`
across the core and every installed extension.

## The cycle in practice

1. Add an `open` row in `QBUGS.md` with the symptom and date; stage and commit the project change
   (the registry stays local and is never staged).
2. Reproduce the defect and add a test or artifact that shows it; change the row to `reproduced`
   with the reproduction command and `evidence` as `path[:line]`; stage the project files and
   commit. The hook blocks the commit if the evidence pointer does not resolve in the staged index.
3. Fix the defect and add a regression test; change the row to `closed` and point `regression` at
   the regression test; stage the project files and commit. The hook blocks a `closed` row without
   a resolving regression pointer.

If a later commit removes or breaks a cited line, the hook blocks it until `QBUGS.md` is updated.

## Removing QDebug

QDebug installs no code in the project. `qp uninstall` removes this worktree's local layer (core
and extensions), including the QDebug registry, without touching the project's tracked files. If
the registry is deleted or lost to a clean, `qp restore` restores the local copy from the layer
mirror in `<gitdir>/qprotocol/layer/`.

## What QDebug is not

- It is not a test runner, issue tracker, diary or changelog.
- It is not a second memory core and does not own version, branch, live state or measured numbers.
- It does not prove the truth of a symptom, the quality of a test or the correctness of a fix.
- It does not require any service, network access, credential or dependency beyond Python 3.8+ and
  git.

QDebug-1 — 17/12/2026.
