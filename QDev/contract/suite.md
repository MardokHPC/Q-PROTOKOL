# suite.md — invariants of the QDev suite

**If a value here contradicts a file, the file wins**: verify with `read`, do not trust this
document. It exists to stop reinventing the conventions, not to replace them.

QDev does not choose the language, the runtime or the repository layout: each project decides its
stack in §3 of `QDEVhandoff.md`. The invariants below hold across stacks; the concrete values for
the chosen stack (paths, commands, versions) go in §8 with their source.

---

## Repository layout

```text
<project>/
├── <source>/                 # code, in the layout of the language
├── tests/                    # unit / integration / end-to-end tests
├── docs/                     # one file per subsystem; raw data in docs/bench/ if measured
├── tools/ or scripts/        # CLIs and development scripts
├── examples/                 # the README example, run by tests or CI when feasible
├── README.md  CHANGELOG.md  CONTRIBUTING.md  LICENSE
├── <manifest + lockfile>     # one dependency manifest and one lockfile
└── .github/workflows/ci.yml
```

Follow the canonical layout of the language when it has one and write the mapping in §4 of the
contract. Never keep two sources for the same configuration: no second lockfile, no duplicated
command.

## Build and dependencies

- Dependencies are declared in a manifest and pinned in a committed lockfile; nothing resolves a
  floating version at install time. A lockfile conflict blocks the merge.
- One command installs/builds; one runs the tests; one runs lint/format; one runs the app or CLI.
  They are in the README quickstart or a pinned script, and CI uses the same commands.
- Runtime and tool versions are pinned in CI and declared in §8 and in the Environment section.
- No generated artifact is edited by hand: regenerate it, or mark it generated.
- Half a build is a failed build: the command exits non-zero and says what is missing.

## Quality gates

- Formatter, linter and type checker (when the language has them) are configured and run in CI with
  the same command as locally. No warning in a gate is hidden by lowering the level: fix it or
  declare the exception next to it.
- Errors go to stderr with a non-zero exit; no swallowed exception.
- A test suite that requires a credential, a live service or hardware is marked as such (§6) and does
  not silently pass when it should have run.

## Exit codes of gates

- **0** pass/improvement, **1** regression, violated threshold or leak, **2** verdict that cannot be
  supported (invalid comparison: different input, different schema, incompatible units) or a
  configuration, usage, unsupported-protocol or missing-layer error.
- The **2** is what separates a gate from a grep: when you cannot decide, you say so.
- Same schema in every repo; configuration errors are non-zero exits, not warnings.
- The protocol gate uses the same codes: the pre-commit hook first runs the delegated `pre-commit`
  hook (when one exists) and, only if it succeeds, runs `qp check --staged` (0 pass, 1 violated
  rule/threshold or staged/tracked layer leak, 2 configuration/usage/unsupported protocol/missing
  layer); any non-zero result blocks the commit.

## Testing

- Tests are deterministic: no wall-clock time, no unseeded randomness, no network call and no live
  external service in a unit test. What needs them lives in an integration/e2e test, declared and
  skipped with its reason when it cannot run (never a green that hides a test that did not run).
- Every test asserts an observable result: no test without a failing condition.
- Cover the boundaries: empty, one, many, invalid input, error paths, and concurrency if there is any.
- Every fixed bug gets a regression test.
- One test (or a command in CI) for every number quoted in README or docs, with the committed
  artifact in `docs/bench/` or the command that reproduces it.

## CI

Three jobs, shape:

1. `check` — format, lint, type check and docs/link check, with the commands of §8. No secrets.
2. `test` — matrix `<OS + runtime versions>`; runs the full test suite on a free runner without
   credentials. Everything that can run without a live service must run here.
3. `e2e` / `integration` — only what needs a live service, device or credential, with the trigger and
   the cost; if missing, say so and why. A commented-out job with the explanation is worth more than
   an absent one.

Conventions: pin action versions, `concurrency` with `cancel-in-progress`, no `latest`, cache only
after the lockfile is committed.

## API and CLI

- A public API and a CLI are contracts: stable names, one way to report errors, exit codes as above.
- `--help` exists and lists the commands and what each does; invalid configuration exits non-zero.
- Input crossing a trust boundary is validated; messages do not echo secrets or untrusted input.

## Licence, author, language

- MIT. First line: `Copyright (c) <year> <copyright holder>`.
- In README and docs use only the public handle, **never** the legal name.
- **Git identity per repo, never the global one**: `<Name> <<id>+<handle>@users.noreply.github.com>`
  (the GitHub noreply address of the account). Set it with `git config user.name` / `user.email`
  right after `git init`. A personal email must not appear in any commit: the author is public data.
- **Local protocol layer, never published**: `qp init qdev` creates Q-prefixed local files in the
  working tree — `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md` and `QVERSION` (only when the project
  has no tracked `VERSION`). The contract author writes `QDEVhandoff.md`; `QSTATE.md` is not created
  by init and appears with the first measured number; extensions add files such as `QBUGS.md`,
  `QMEASURE.json` and `Qbench/`. They are excluded through a marked block with root-anchored
  patterns in `<git-common-dir>/info/exclude`; no tracked ignore or attributes file is edited,
  nothing in the layer is tracked or committed, and `qp` never commits. The layer is per worktree;
  project-owned files (`AGENTS.md`, `PROJECT.json`, `VERSION`, `docs/bench/`, code) are not
  touched.
- **English everywhere**: code, README, docs, commit messages, CHANGELOG and **every tracked
  document** are in **English**. The local layer (`QAGENTS.md` and `QDEVhandoff.md` included) is
  never published; keep it in English too. Do not mix: the file people find is the one they read.

## README

Mandatory sections, in order:

1. badge (CI, license, release, language/runtime) + one sentence saying what it does;
2. **honesty on the first screen**: if the project loses against something, the table with the defeat
   inside it (the incumbent that beats it, with its number);
3. `What it is` with the table piece → command → question it answers;
4. copyable quickstart;
5. `What it is not` / `When to use it` with the incumbents;
6. `Limits` — what does not work, verified on what, and why;
7. `Quality` — number of tests, green CI jobs, type checks/sanitizers;
8. `Repository structure`.

Every number in the README is traceable to a file committed in `docs/bench/` or to a command that
reproduces it. **No number without an artifact.**

## Docs

- One file per subsystem in `docs/`, plus `docs/bench/` with raw reports when there are measurements
  (project-owned and tracked; the local `Qbench/` files are a local declaration, not a shared
  reviewable gate).
- `docs/` explains the *why*; the code holds only invariants, platform traps and "why it is not
  obvious". Comment density in the code: ~3% of lines as a guide, no comment block over 3 lines.
  Prose goes in the docs, not in the sources.
- The changelog follows Keep a Changelog; a change of decision is §0/§3 of `QDEVhandoff.md`, never a
  second decision log.

## Security and data

- No secret, token, key or personal data in a tracked file. `.env` files are never committed; a
  committed `.env.example` lists names only.
- The pre-commit hook runs `qp check --staged`: its leak guard fails (exit 1) if any local layer
  path is staged or tracked, and `qp verify` confirms every layer path is ignored by the anchored
  block and not tracked or staged. Nothing is scanned repo-wide across other people's history.
- Logs and error messages do not contain credentials or personal data.
- Runtime dependencies are minimal and declared; adding one is a decision (§3) with its reason.

## Process

- **Verification:** after initialization and at the start of every session, `qp verify` exits 0 and
  prints its four group lines (`layer`, `ignore/leak`, `hook`, `state`) plus the summary (mapping
  coherent and files present; every layer path ignored and untracked; hook active with the wrapper
  set and delegate recorded, and state consistent). `qp`
  is installed once per user/machine; the project carries no copy of the protocol scripts.
  `QAGENTS.md` is not auto-read: the startup prompt runs `qp verify` and opens `QAGENTS.md`.
- **Contract flow:** new project: `git init -b main` with local identity, then `qp init qdev`;
  existing clone: `qp init qdev` only. The contract prompt sends QDev to write only
  `QDEVhandoff.md` and stop; after the user's explicit go the main session runs `qp verify` (and
  `qp init qdev` only if the layer is missing). M0 makes no commit of its own: commits are normal
  project commits, through the pre-commit hook, when there is something to commit.
- **Never PRs.** Software is published with direct pushes to `main`.
- Publish at the MVP, not at the idea: tag `v1.0.0` + Release with the notes, only when the CI is
  green **on the published commit**; notes contain no unmeasured promises.
- Imperative, specific commits, one per logical unit; no "wip". Fixes and rethinks stay in the
  commits and in the docs.
- SemVer + `CHANGELOG.md` in Keep a Changelog format.
- Tracked text files use LF line endings; build output stays out of git. The protocol layer is
  excluded through `<git-common-dir>/info/exclude`, never tracked.
- A repo of the suite does not depend on another **in the library**: only tools, bench and demos may
  use it via a pinned version. Integration is a separate demo repo, not a merge.

## Environment

<to fill in for each project, before the first measurement or release.>

- OS and runtime: `<...>`
- Package manager and lockfile: `<...>`
- Services or external systems: `<...>`
- Toolchain and pinned versions: `<...>`
- Other pinned versions: `<...>`

The same number on another environment is another number: write the environment next to the number.
