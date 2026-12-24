# QDev — the local memory protocol of a software repository

> **QDev-1 · 18/12/2026.** Five rules, one local layer, one check.
> The protocol engine is `qp`, installed once per user; in each clone `qp init qdev` creates a
> local layer of Q-prefixed files in the working tree, excluded from git and never tracked.
> It depends on no other document: a project can use QDev alone, beside an initial contract
> (`QDEVhandoff.md`), or on a repository that has already started. QDev names and changes nothing
> that is not its own and never commits.

## The five rules

1. **One fact, one owner.** Every piece of information has one file that owns it. The others point
   to it. That is how drift starts: the same table in five places, and the oldest wins because
   nobody knows which one is true.
2. **A number without date, source and configuration is not quoted.** If it is not in `QSTATE.md`
   with those three elements, it does not exist. Measure it, or say it is not there.
3. **`QHANDOFF.md` is overwritten, not a diary.** One page: where we are, what is open, the next
   three moves. Chronology goes to the project's `history/`.
4. **The automatic check beats memory.** If a fact can be checked with a command, check it:
   `QPROJECT.json` declares the state, `qp check --staged` compares the local declarations with
   the project facts in the git index, and the `pre-commit` hook runs it by itself.
5. **Nothing is deleted; things are moved.** Chronology to `history/`, retired measurements to a
   blacklist, old files to `_archive/`.

## Local layer and who owns what

`qp init qdev` creates the layer in the working tree; every protocol file is local, ignored and
never tracked.

| file (default physical name) | owns | when it is written |
|---|---|---|
| `QAGENTS.md` (or the name in `"agents"`) | routing, session protocol, invariants, traps | almost never: it is the operating contract |
| `QDEVhandoff.md` (if it exists) | **direction, decisions, project standards** | when a decision changes: it is updated, and §0 says what changed |
| `QHANDOFF.md` (the `"live_state"`) | live state: version, done, open, next 3 moves | **at every end of session, overwritten** |
| `QPROJECT.json` | machine state: protocol version `QDev-1`, version, branch, release commit, tag, manifest, agents, live state | at every release |
| `QSTATE.md` | measured numbers | when a number is born to defend |
| `QVERSION` | the declared version, only when the project has no tracked `VERSION` | when the version is set; a project `VERSION` is never touched |
| `history/YYYY-MM.md` | chronology (project-owned, not part of the layer) | appended, never rewritten |
| optional notes file (if you use one) | decisions and lessons | when a decision is born |

A number enters `QSTATE.md` only with date, source and configuration. `QSTATE.md` **is not born
with the project**: it appears the day the first measurement exists, and an empty numbers file
would be decorative.

Physical names: every protocol file carries a `Q` prefix by default, so it never collides with the
project's own `AGENTS.md`, `PROJECT.json`, `HANDOFF.md`, `VERSION` or future upstream files.
`qp` resolves the names from one table and records them per worktree in
`<gitdir>/qprotocol/names.json`; a name already taken gets another `Q`; a file at an
already-mapped destination that is not protocol-owned is refused (exit 2), never overwritten.
Project-owned files are never renamed or touched. The layer
is excluded through a marked block with root-anchored patterns in
`<git-common-dir>/info/exclude`; no tracked ignore or attributes file is edited. A mirror of the
layer is kept in `<gitdir>/qprotocol/layer/`; `qp restore` restores the layer after deletion or
`git clean` (warning: `git clean -fdx`/`-fX` deletes ignored files).

**`QDEVhandoff.md` is gold.** If it exists, it is the first project document to read after
`qp verify`: it says what we build, with which conventions and in what order. QDev does not
duplicate it and does not write it — the contract author (QDev) writes only that single file
and never runs git — but it is the first pointer in the routing and in the session protocol. On
contradiction it wins on decisions; numbers stay with `QSTATE.md`; `QAGENTS.md` wins on routing.
`QAGENTS.md` is local; agents read it automatically when the global Q-PROTOKOL auto-discovery rule is
installed (`install_qp.py` wires OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build);
otherwise the entry ritual is running `qp verify` and opening `QAGENTS.md`.

## How to install

`qp` is installed once per user or machine from the Q-PROTOKOL checkout root:

```bash
python install_qp.py
```

It installs the zipapp and its launchers in the user bin (no pip, no PyPI, Python 3.8+ standard
library and git only) and does nothing until run in a folder. For a new project run
`git init -b main` and set the local git identity first; on an existing clone go straight to
`qp init qdev`. Then, from any folder inside each clone:

```bash
qp init qdev [--name <project>] [--dry-run]
```

- **anchored to the repository**: `qp` resolves the git toplevel and works from subfolders; outside
  a repository it refuses (exit 2);
- **additive and idempotent**: it creates `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md` (plus
  `QVERSION` only when the project has no tracked `VERSION`), the per-worktree mapping, exclude
  block and hook; it overwrites nothing, keeps an existing `QDEVhandoff.md`, and refuses a foreign
  file at a layer name (exit 2);
- **`--dry-run`** prints what would be created or skipped and writes nothing;
- **no git write**: `qp` never stages, commits or edits tracked ignore or attributes files;
- **tracked legacy protocol refused**: tracked `PROJECT.json`, `tools/check_memory.py` or
  `core.hooksPath=tools/hooks` stop `init` with a message; there is no auto-migration;
- **hook chaining**: local `core.hooksPath` is set to the absolute normalized path of
  `<git-common-dir>/qprotocol/hooks/`, which holds LF proxy wrappers for every standard Git client
  hook. `qp init` records the effective hooks setup Git would run without qp (the previous
  `core.hooksPath` value with its scope, or the default `<common>/hooks` directory) as the
  delegate: each wrapper runs the delegate hook of the same name with the original arguments and
  cwd and keeps its exit status; `pre-commit` runs the delegate first and, only if it succeeds,
  runs `qp hook pre-commit`. Existing setups are chained, never disabled or replaced. If another
  tool overwrites `core.hooksPath`, `qp verify` reports the failure and rerunning `qp init qdev`
  re-chains.
  `qp uninstall` restores the previous local value (or unsets it) when the last layer leaves;
- **worktrees**: hook and `core.hooksPath` are common to the repository; layer, mapping and mirror
  are per worktree.
- **contract flow**: the contract prompt sends QDev to read the spec and write only
  `QDEVhandoff.md`, then stop with a report of at most 10 lines. After the user's explicit go the
  main session runs `qp verify` (and `qp init qdev` only if the layer is missing); M0 makes no
  commit of its own and the first normal project commit, when there is something to commit, goes
  through the pre-commit hook.

## Hook, check and verify

- The `pre-commit` chain carries no check logic of its own: after the delegated `pre-commit` hook
  (if any) succeeds, the wrapper runs `qp hook pre-commit`, which resolves the current worktree. No
  layer in this worktree → notice and allow; layer present → `qp check --staged`; `qp` missing or
  broken → message and block (exit 1). If the delegate exits non-zero, its status is returned and
  the qp step is skipped.
- `qp check [--staged]` validates the local declarations (`QPROJECT.json`, `QSTATE.md`, `QBUGS.md`,
  `QMEASURE.json`, `Qbench/…`) against project facts read from the git index (`--staged`;
  working tree otherwise). Exit codes: **0** pass, **1** rule or threshold violated or leak, **2**
  configuration, usage, unsupported protocol or missing layer. The leak guard fails (exit 1) if any
  layer path is staged or tracked (exact resolved names, case-insensitive). `--no-verify` and a
  disabled hook are a local choice; nothing records or polices them.
- `qp verify` checks installation integrity only (exit 0/1/2), printed as four group lines (`layer`,
  `ignore/leak`, `hook`, `state`) plus the summary: mapping coherent and files present; every layer
  path ignored by the anchored block and not tracked or staged; hook active (local `core.hooksPath`
  resolves to the protocol hooks directory, wrapper set present and delegate recorded; exec bit on
  POSIX, none on Windows) and state consistent (`qp check` on the working tree).
- `qp status` is read-only (exit 0 present, 2 absent); `qp restore` brings the layer back from the
  mirror; `qp uninstall [--force]` removes this worktree's layer and nothing else — shared proxy
  wrappers and exclude block stay while another installed worktree exists, and the last uninstall
  restores the previous hooks setup; without a TTY it requires `--force`; `qp prompt qdev` prints
  the family prompt.

## The three ways to use it

| scenario | what changes |
|---|---|
| **QDev alone** | `qp init qdev` creates the local layer; `QAGENTS.md` also holds the invariants. It is the default: nothing else is needed |
| **QDev + an initial contract** | `QDEVhandoff.md` is gold and lives in the local layer: `QAGENTS.md` points to it in one line and does not copy it. The only possible overlap is the invariants: whoever owns them writes them. The decision belongs to the project, not the protocol |
| **already-started project** | `qp init qdev` only adds the local Q-prefixed layer: the project's own `AGENTS.md`, `PROJECT.json`, `HANDOFF.md`, `VERSION`, docs and code are not renamed or touched. `--dry-run` shows what would be created |

## Extensions (`qp add`)

QDev is the single memory core of a repository; specialist protocols are extensions, never a
second core. After the core:

```bash
qp add qdebug|qmeasure|qbench [--dry-run]
```

Compatibility: QDebug on all cores; QMeasure on QDev and QHPC only (refused on QMath, exit 2);
QBench on all cores. Extension files are local Q-prefixed layer files under the same exclude block
and mirror (QDebug `QBUGS.md`, QMeasure `QMEASURE.json` validating the rows of `QSTATE.md` when it
exists, QBench `Qbench/qbench.json` and `Qbench/<id>/{baseline,candidate,comparison}.json`).
`qp check` and the pre-commit hook run the core check and the installed extensions.

An extension:

- owns only its own namespaced files and never `QAGENTS.md`, `QHANDOFF.md`, `QPROJECT.json`,
  `QDEVhandoff.md` or `QSTATE.md`;
- exits `0` pass, `1` violated rule or threshold, `2` verdict that cannot be supported;
  configuration errors are non-zero and never warnings;
- never writes the core's state files from the hook;
- runs without network, credentials or hardware, using Python 3.8+ standard library and git only.

## Maintenance

- The protocol has a **version** (`QDev-1`) and projects declare it in `QPROJECT.json`
  (`"protocol": "QDev-1"`): an unknown protocol version is refused with exit 2.
- **No script is copied into the project.** The engine is `qp`, installed once per user/machine:
  a fix reaches every project with the next `qp` installation; project differences are declared in
  `QPROJECT.json` and the other Q files, never by editing a copy.
- **The engine tests itself**: the `qp` self-test mounts temporary repositories, fixtures and
  worktrees and touches no project.
- If the method changes, change it here and bump the protocol version. No exceptions are appended.

## What QDev is not

- It is not a project contract and it does not say what to build.
- It is not a repository memory: the layer is local to each clone or worktree, never tracked or
  published, and it gives no guarantee to collaborators or across machines.
- It is not a history proof, a CI gate, a server gate or a team policy: a hook bypass is a local
  choice and nothing records it.
- It is not a diary and not a changelog: those have their own files.
- It does not require a notes system, a package manager, network access or Python beyond 3.8.
- It does not touch any project-owned file (`AGENTS.md`, `PROJECT.json`, `VERSION`, `docs/bench/`,
  code) and never commits.
