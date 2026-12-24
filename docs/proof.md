# Proof of declared criteria

`qp prove` runs the criteria declared in the contract and records the outcome against the current
index tree. `qp check --staged` and the `pre-commit` hook then require a fresh green proof for every
declared criterion. This page documents the `qp-criteria` block, the recorded proof, how freshness is
computed and what the mechanism cannot show. Command syntax and exit codes are in
[commands.md](commands.md); where the proof file lives is in [local-layer.md](local-layer.md).

A proof is recorded evidence, not a guarantee: it certifies that the declared command exited 0 on a
given state. It does not certify that the command tests the right thing.

## The `qp-criteria` block

Criteria and scope live in the family contract (`QDEVhandoff.md`, `QHPChandoff.md` or
`QMATHhandoff.md`) as one JSON block in a fenced code block tagged `qp-criteria`, at the end of
the contract: after the last section in QDev and QHPC, and after §13 and before §14 Amendments in
QMath:

````markdown
```qp-criteria
{
  "version": 1,
  "scope": ["src/", "tests/", "pyproject.toml"],
  "criteria": [
    {"id": "unit", "cmd": ["python", "-m", "pytest", "-q"], "timeout_s": 300},
    {"id": "lint", "cmd": ["python", "-m", "ruff", "check", "."]}
  ]
}
```
````

The contract is read from the working tree by `qp prove`, `qp check --staged` and `qp report`.
Exactly one block is allowed per contract: a second `qp-criteria` block, an unterminated block,
invalid JSON, an unknown key or a wrong type is a configuration error (exit 2). Other fenced blocks
in the contract are ignored.

### Schema (version 1)

Root object, no keys other than these three:

| Key | Required | Value |
|---|---|---|
| `version` | yes | integer `1` |
| `criteria` | yes | non-empty array of criterion objects; `[]` is a configuration error (exit 2) |
| `scope` | no | array of path patterns; absent means no scope check, `[]` admits no path |

Criterion object, no keys other than these three:

| Key | Required | Value |
|---|---|---|
| `id` | yes | string matching `[a-z0-9._-]{1,32}` (whole string), unique in the block |
| `cmd` | yes | non-empty array of strings (argv, never a shell string); no NUL bytes; `cmd[0]` not blank |
| `timeout_s` | no | integer 1..3600, default 600 |

`cmd` is passed to the operating system as an argument vector: no shell parsing, same behaviour on
Windows and POSIX. For an explicit shell, write it as argv: `["sh", "-c", "..."]` or
`["cmd", "/c", "..."]`.

### Scope patterns

Scope patterns are repo-relative POSIX paths. The matcher is deliberately small:

- exact path: `src/app.py`;
- trailing `/`: directory prefix (`src/` matches `src/app.py`, not `src2/app.py`);
- `*`: any run of characters inside one path segment, never `/`;
- `?`: one character other than `/`;
- `**`: any run of characters across segments (`.*`); it is not a zero-segment wildcard:
  `src/**/a.py` does not match `src/a.py` because the slashes around `**` require at least one
  intermediate segment. `src/**` matches every path with a character after `src/`.

Patterns with a leading `/`, a backslash, an empty segment (`//`), a `.` or `..` segment, control
characters, `[`, `]` or `!` are rejected as configuration errors (exit 2). Matching is case-sensitive
on every platform, on the path string reported by git.

Paths staged for commit are read from `git diff --cached --name-status -z -M -C
--find-copies-harder` against `HEAD` (against the empty tree when `HEAD` does not exist yet):

- a rename (`R`) is evaluated on both the old and the new path;
- a copy (`C`) is evaluated on the new path only;
- a deletion is evaluated on its path;
- mapped layer paths are not evaluated by scope; they are reported by the leak guard.

## State and freshness

- `criteria_hash = sha256(canonical_json(block))`, where the canonical form is
  `json.dumps(obj, sort_keys=True, separators=(",", ":"))` over the parsed root object.
- `index_tree = git write-tree` for the current index. If `git write-tree` fails (for example
  unresolved conflicts), `qp prove`, `qp check --staged` and `qp report` exit 2.
- `state = sha256(criteria_hash + "\n" + index_tree)`; the first 12 hex characters are printed.

No file timestamp is used. A recorded proof is fresh when `proofs.json` contains a record with
`satisfies: true`, `id` other than `adhoc`, and the same `state`, `criteria_hash` and `index_tree`,
and every declared criterion has a run with the same `id`, the same `argv` and `exit == 0` without
timeout. An ad-hoc run never satisfies a criterion.

Consequences that follow from the hash-of-index design:

- `git add` after the proof changes `index_tree` and makes the proof stale (`index tree changed`).
- Editing the `qp-criteria` block changes `criteria_hash` and makes the proof stale
  (`criteria changed`).
- A checkout that rewrites files with identical content leaves the index tree unchanged: the proof
  stays fresh.
- A commit with an unchanged index keeps the same `index_tree` and `state`: the proof stays fresh.
- The age of a record (`started_at`) is shown by `qp report`; it does not affect freshness.

## Running `qp prove`

`qp prove` with no arguments runs every declared criterion in declaration order from the repository
toplevel. Preconditions, checked before any command runs:

1. the worktree has a readable qp layer mapping (otherwise exit 2);
2. the contract has a valid `qp-criteria` block (otherwise exit 2);
3. for every path in stage or matching `scope`, the worktree matches the index. `git status
   --porcelain=v1 -z --untracked-files=all` entries with an untracked, ignored or worktree-changed
   column (`??`, `!!`, any non-blank second column, e.g. unstaged edits, deletions or typechanges) or
   with an index status other than `M`, `A`, `D`, `R`, `C` block with exit 1 and a message naming the
   files. Staged changes are expected; worktree edits outside stage and scope are allowed.

Execution details:

- each command runs with `stdin` closed (`DEVNULL`), the inherited environment (no extra `QP_*`
  variables) and its `timeout_s`;
- a timeout kills the process: the run is recorded with `exit: null` and `timeout: true`;
- a command that cannot be started is recorded with `exit: 127` and a message naming `cmd[0]`;
- stdout and stderr are merged and captured, not streamed; the record keeps `output_sha256` over the
  full merged output, `duration_ms` and `output_tail` (the last 4096 bytes, UTF-8 with replacement);
- red runs are recorded too, so `qp report` can distinguish "not proven" from "proven and failed";
- `qp prove` writes only `proofs.json`: it does not stage, commit, modify tracked files or touch the
  index.

Exit codes: `0` when every criterion is green (for an ad-hoc run, exit 0), `1` when a criterion is
red or timed out, when the run is refused for a dirty worktree, or when an ad-hoc run exits non-zero,
`2` for configuration errors, a missing layer or a failed `git write-tree`.

### Ad-hoc runs

`qp prove -- <cmd> [args]` records one informational run with `id: "adhoc"` and `satisfies: false`,
using the default timeout of 600 seconds. It never satisfies a declared criterion, and `qp check
--staged` ignores it. When the contract has no `qp-criteria` block, an ad-hoc run is allowed and
records `null` for `state`, `criteria_hash` and `index_tree`.

## `proofs.json`

Records are stored per worktree in `<gitdir>/qprotocol/proofs.json`, alongside `names.json`; they are
not in the mirror under `<gitdir>/qprotocol/layer/`, not shared between worktrees and never tracked.
The file is written atomically (temporary file then replace) and keeps the last 20 records. `qp
uninstall` removes it with the per-worktree mapping. The file is plain JSON:

```json
{
  "format": 1,
  "records": [
    {
      "id": "declared",
      "satisfies": true,
      "state": "<sha256 hex>",
      "criteria_hash": "<sha256 hex>",
      "index_tree": "<git tree id>",
      "started_at": "2026-12-23T10:00:00Z",
      "duration_ms": 1200,
      "runs": [
        {
          "id": "unit",
          "argv": ["python", "-m", "pytest", "-q"],
          "exit": 0,
          "timeout": false,
          "duration_ms": 1200,
          "output_sha256": "<sha256 hex>",
          "output_tail": "..."
        }
      ]
    }
  ]
}
```

A declared record has `id: "declared"` and `satisfies: true`. An ad-hoc record has
`id: "adhoc"`, `satisfies: false`, one run whose `id` is `"adhoc"`, and `state`, `criteria_hash`,
`index_tree` set to `null` when no block is declared. A missing file is read as an empty record list;
an unreadable or malformed file is a configuration error (exit 2).

## Gate and report

`qp check --staged` runs the core and extension checks first, then the staged gate:

1. with no staged entries against `HEAD`: prints `OK nothing staged` and skips the scope and
   criteria checks;
2. with no `qp-criteria` block: prints `WARN no criteria declared` and keeps the v0.1 behaviour
   (exit 0);
3. with a block: evaluates scope (`FAIL out of scope <path>` and `FAIL scope: n/m inside`, exit 1)
   and criteria (`OK criteria: n/m green (proof <state>)`, or `FAIL no fresh proof for criterion
   <id>` / `FAIL criterion <id>: ...`, exit 1);
4. broken configuration (invalid block, unreadable proofs file, failed `git write-tree`) exits 2.

`qp check` without `--staged` does not run the staged gate. Neither `qp check` nor `qp check
--staged` executes project commands: they compare declarations and records. Only `qp prove` runs the
commands.

`qp report [--staged]` is read-only and always describes the staged diff against `HEAD`. It prints
the diffstat, the scope result, the leak guard result, the criteria status and proof age, the stale
reason and the last ad-hoc run. Its `files:` count is the number of paths evaluated by the scope
gate when `scope` is declared (rename = old and new, copy = new only, layer paths excluded); the
`+added -deleted` figures come from `git diff --cached --numstat -M` over all staged files, so the
two parts measure slightly different sets. Without `scope` (or without a block), `files:` is the
numstat file count. `qp report` exits 0 when it prints a report and 2 on a configuration error,
missing layer, unreadable proofs file or failed `git write-tree`.

## Limits

What the mechanism observes and what it does not:

- A green criterion means only that the declared command exited 0 on `state`. The proof cannot show
  that the command tests the requirement, that tests are deterministic, or that they use no
  network; choosing meaningful criteria is the contract's job.
- Files outside stage and `scope` are not covered. A test that reads a modified untracked fixture
  outside `scope` can still leave a formally fresh proof; put those paths in `scope`.
- Submodules, generated files outside scope, caches and other environment effects are not observed.
- The `criteria_hash` binds the declared block, not the implementation of the command it names: if
  an executable or a script outside the index changes behaviour, the state does not see it.
- The proof file is a local file. Anyone with a shell can edit `proofs.json`, delete the layer or
  bypass the hook with `git commit --no-verify`; bypassing is a local choice and is not recorded. The
  gate raises the cost of a false claim; it does not make it impossible.
- `qp prove` uses the working-tree contract as the declaration source; a modification to the block
  itself changes `criteria_hash`, but the block is not part of the committed tree.
