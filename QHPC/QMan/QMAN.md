# QMan — the memory protocol of a GPU/HPC software repo

> **QMan-1 · 22/11/2026.** Five rules, a local Q layer, one automatic check.
> It depends on no other document: a project can use QMan alone, beside an initial contract, or on a
> repository that has already started. QMan lives in a local, untracked layer; it names and changes
> nothing that is not its own.

## The five rules

1. **One fact, one owner.** Every piece of information has one file that owns it. The others point
   to it. That is how drift starts: the same table in five places, and the oldest wins because
   nobody knows which one is true.
2. **A number without date, source and configuration is not quoted.** If it is not in `QSTATE.md`
   with those three elements, it does not exist. Measure it, or say it is not there.
3. **`QHANDOFF.md` is overwritten, not a diary.** One page: where we are, what is open, the next
   three moves. Chronology goes to the project's `history/`.
4. **The automatic check beats memory.** If a fact can be checked with a command, check it:
   `QPROJECT.json` declares the state, `qp check --staged` compares it with the index, and the
   pre-commit hook runs it by itself. `qp verify` checks that the layer and hook are intact.
5. **Nothing is deleted; things are moved.** Chronology to `history/`, retired measurements to a
   blacklist, old files to `_archive/`.

## Files and who owns what

The QMan layer is local: every file below lives in the working tree, excluded through a marked
block in `<git-common-dir>/info/exclude`, never tracked and never published. Physical names are
resolved per worktree in `<gitdir>/qprotocol/names.json`; when a default name collides with a
foreign file another `Q` is prepended. Project-owned files (`VERSION`, code, docs) are never
touched or renamed.

| file | owns | when it is written |
|---|---|---|
| `QAGENTS.md` (or the resolved name in the mapping) | routing, session protocol, invariants, traps | almost never: it is the operating contract; agents read it automatically when the global Q-PROTOKOL auto-discovery rule is installed (`install_qp.py`), otherwise the session runs `qp verify` and opens it |
| `QHPChandoff.md` (if it exists) | **direction, decisions, project standards** | when a decision changes: it is updated, and §0 says what changed; written by MrContract, then maintained as the contract |
| `QHANDOFF.md` (default `live_state`) | live state: version, done, open, next 3 moves | **at every end of session, overwritten** |
| `QPROJECT.json` | machine state: `protocol` (`QMan-1`), project name, version, branch, release commit, tag, manifest, image, `agents`, `live_state` | at init and every release |
| `QVERSION` | version string, only when the project has no tracked `VERSION` (`version_file` defaults to `VERSION` if present, else `QVERSION`) | with the layer |
| `QSTATE.md` | measured numbers | when a number is born to defend |
| `history/YYYY-MM.md` (project file) | chronology | appended, never rewritten |
| optional notes file (if you use one) | decisions and lessons | when a decision is born |

`QSTATE.md` **is not born with the project**: it appears the day the first measurement exists. An
empty numbers file is the first decorative thing one writes and the last one updated.

Extension files are owned by their extension: `QBUGS.md` (QDebug), `QMEASURE.json` (QMeasure), and
`Qbench/qbench.json` plus `Qbench/<id>/{baseline,candidate,comparison}.json` (QBench). They are
local too; a project's own `docs/bench/` files stay project-owned.

**`QHPChandoff.md` is gold.** If it exists, it is the first document to read: it says what we
build, with which conventions and in what order. QMan does not duplicate it and does not write it —
it is not QMan's — but it puts it at the top of the routing and in the session protocol. On
contradiction it wins on decisions; numbers stay with `QSTATE.md`. One fact, one owner: even when
the fact is big.

## How to install

`qp` is installed once per user/machine from a Q-PROTOKOL checkout (`python install_qp.py`; check
with `qp --version`) and writes nothing until run in a folder. For a new project run
`git init -b main` and set the local git identity first; on an existing clone go straight to
`qp init qhpc`. From the project repository root (or any subfolder; `qp` anchors to
`git rev-parse --show-toplevel`):

```bash
qp init qhpc
```

- **local layer only**: creates `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`, and `QVERSION` when
  the project has no tracked `VERSION`; writes the worktree mapping in
  `<gitdir>/qprotocol/names.json`, the copy mirror in `<gitdir>/qprotocol/layer/`, and the marked
  anchored pattern block in `<git-common-dir>/info/exclude`. It never creates or modifies a tracked
  file and never commits.
- **collisions**: a taken name gets another `Q`, recorded in the mapping; a file at an
  already-mapped destination that is not protocol-owned is refused (exit 2), never overwritten;
  ownership is validated by the protocol marker, not by the name.
- **hook, with chaining**: records the effective hooks setup Git would run without QMan (the prior
  `core.hooksPath` value and its scope, or the default `<common>/hooks` directory) as the delegate,
  then sets local `core.hooksPath` to the absolute normalized `<git-common-dir>/qprotocol/hooks/`.
  That directory holds proxy wrappers for every standard client hook (LF, executable on POSIX,
  shared by worktrees): each wrapper runs the delegate hook of the same name when present and
  runnable, with the original args and cwd, and keeps its exit status. Only `pre-commit` adds the
  QMan step after the delegate succeeds: `qp hook pre-commit`. Another tool's hook is never
  disabled or lost; if a tool overwrites `core.hooksPath` later, `qp verify` reports the failure
  and rerunning `qp init qhpc` re-chains.
- **idempotent**, with `--dry-run` showing what would be created or skipped; `--name <project>`
  sets the declared project name when the folder name is not the wanted one.
- **existing projects**: on an already-started or cloned repository `qp init qhpc` is additive and
  touches no project file. A tracked legacy protocol installation is refused with a message and is
  not migrated.
- **hook and gate**: the wrapper carries no logic of its own beyond the chain. The delegate
  `pre-commit` runs first; if it exits non-zero its status is returned and the QMan step is
  skipped. If it exits 0, `qp hook pre-commit` runs: with the layer present in the current worktree
  it runs `qp check --staged`, and any non-zero exit blocks the commit and prints the failing line;
  without a layer in that worktree it prints a notice and allows the commit. If `qp` is missing or
  fails, the step reports the failure and exits 1. `qp check --staged` reads local declarations
  (`QPROJECT.json`, `QSTATE.md`, extension files) from the working tree and project facts from the
  git index; it runs the QMan core check and every installed extension check. Exit `0` pass, `1`
  rule or threshold violated or leak guard (a layer path staged or tracked), `2` configuration,
  usage, unsupported protocol or missing layer.
- **verify and status**: `qp verify` checks installation integrity only: mapping coherent and layer
  files present; every layer path ignored by the anchored block and neither tracked nor staged;
  hook active (local `core.hooksPath` resolves to our hooks directory, the wrapper set is present
  and the delegate is recorded); state consistent with `qp check` on the working tree. Exit
  `0/1/2`. `qp status` is read-only and reports present (exit 0) or absent (exit 2).
- **clean, restore, uninstall**: `git clean -fdx` (and `git clean -fdX`) deletes ignored files, so
  the layer mirror exists for `qp restore` to bring the layer back. `qp uninstall [--force]` removes
  this worktree's layer and mapping after confirmation (`--force` is required without a TTY);
  shared exclude entries and the hook are removed only when no installed worktree remains, and the
  previous local `core.hooksPath` value is restored or unset.
- **entry ritual and contract flow**: run `qp verify`, then open `QAGENTS.md` (agents read it
  automatically when the global Q-PROTOKOL auto-discovery rule is installed; `install_qp.py` wires
  it for OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build). `qp prompt qhpc`
  prints the family prompt for the contract author: MrContract reads the spec and writes only
  `QHPChandoff.md`, then stops with a report of at most 10 lines. After the user's explicit go the
  main session runs `qp verify` (and `qp init qhpc` only if the layer is missing); M0 makes no
  commit of its own and the first normal project commit, when there is something to commit, goes
  through the pre-commit hook.

## The three ways to use it

| scenario | what changes |
|---|---|
| **QMan alone** | `QAGENTS.md` also holds the invariants. It is the default: nothing else is needed |
| **QMan + an initial contract** | `QHPChandoff.md` is gold and lives in the local layer (never tracked): `QAGENTS.md` points to it and does not copy it. The only possible overlap is the invariants: whoever owns them writes them. The decision belongs to the project, not the protocol |
| **already-started project** | `qp init qhpc --dry-run` shows what would be created or skipped; the installation writes only the local layer. Existing project files (`HANDOFF.md`, `STATE.md`, `BUGS.md`, docs) keep their names and are not touched; a default-name collision gets another `Q` |

## Extensions

QMan is the single memory core of a repository; specialist protocols are extensions, never a second
core. Extensions are built into `qp` and added on request:

```bash
qp add qdebug      # QDebug-1: QBUGS.md defect registry
qp add qmeasure    # QMeasure-1: QMEASURE.json measurement provenance
qp add qbench      # QBench-1: Qbench/qbench.json and local Qbench/<id> artifacts
```

`qp add <qdebug|qmeasure|qbench> [--dry-run]` is idempotent and additive: it writes only that
extension's local files and never rewrites `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`, `QSTATE.md`
or project files. Compatibility is enforced: QDebug and QBench work on `QBoy-1`, `QMan-1` and
`Qdinger-1`; QMeasure works on `QBoy-1` and `QMan-1` only and is refused (exit 2) on `Qdinger-1`.
`qp check` runs the core check first, then the check of every installed extension.

An extension:

- owns only its own Q-named files and never the core files, the hook or the exclude block;
- uses the suite exit codes: `0` pass, `1` violated rule or threshold, `2` verdict that cannot be
  supported; configuration errors are non-zero and never warnings;
- runs inside `qp check` without network, credentials or hardware, using Python 3.8+ standard
  library and git only;
- never writes the core's state files from the hook;
- has no checker script copied into the repository: the check is part of the `qp` engine.

## Maintenance

- The protocol has a **version** (`QMan-1`) and projects declare it in `QPROJECT.json["protocol"]`:
  that is how you know which projects are behind without guessing. `qp` dispatches the core check
  on that value (`QBoy-1`, `QMan-1`, `Qdinger-1`; an unknown protocol exits 2).
- **The engine is `qp`, installed once per user/machine.** No checker or hook script is copied into
  the project; updating `qp` updates every project's checks and hook chain. Differences are
  declared in `QPROJECT.json` and extension files, never by editing a copied script.
- **The layer mirror** in `<gitdir>/qprotocol/layer/` is refreshed by `qp init`, `qp add`, `qp check`
  and `qp verify`; `qp restore` restores the layer after `git clean -fdx` or accidental deletion.
  The mirror is a copy, not a ledger or history.
- **The `qp` self-test** runs against temporary folders and temporary repositories, touches no
  project, and covers init/add/check/verify/status/uninstall/restore, name collisions, linked
  worktrees, hook chaining and the leak guard.
- If the method changes, change it here and bump the version (`QMan-2`). No exceptions are appended.

## What QMan is not

- It is not a project contract and it does not say what to build: that is `QHPChandoff.md` if one
  exists.
- It is not a diary and not a changelog: chronology has its own file, decisions the contract.
- It is not tracked and gives no shared-memory guarantee: nothing in the repository depends on it
  and other collaborators are not forced into it. A bypass of the hook (`--no-verify`, hook
  disabled) is a local choice; there is no ledger, receipt or anti-skip apparatus.
- It does not require any notes system, nor git beyond any repository, nor Python beyond 3.8 for
  the installed engine.
- It does not touch the project's tracked files or anything outside the folder where it is invoked.
