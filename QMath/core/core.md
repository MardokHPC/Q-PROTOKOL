# QMath — the local memory protocol of a research repo

> **QMath-1 · 18/12/2026.** Five rules, three registries, one local layer.
> It depends on no other document: a project can use QMath alone, beside an initial
> contract, or on a repo that has already started. QMath names and changes nothing
> that is not its own: its files live in a local layer and never enter git.

## The five rules

1. **One fact, one owner.** Every piece of information has one file that owns it; the others
   point to it. A fact duplicated in two places has no owner: only a random winner.
2. **A claim without status and source does not exist.** Every proposition lives in `QCLAIMS.md`
   with one of the five statuses and a resolvable source; a number without date, source and
   configuration lives only in `QSTATE.md`. A mention elsewhere is a quotation, not a source.
3. **`QHANDOFF.md` is overwritten, not told.** One page: where we are, what is open, the next three
   moves. Chronology goes to `history/`, appended, never rewritten.
4. **The automatic check beats memory — and checks only the skeleton.** `QPROJECT.json` declares,
   `qp` compares, the `pre-commit` hook runs `qp check --staged` on the git index. It does not
   claim to verify the truth of a proof or a source.
5. **Nothing is deleted; what dies stays on the record.** Chronology in `history/`, refutations
   and dead routes in `QNEGATIVES.md`, probes in `QPROBES.md`, old files in `_archive/`.

## Files and who owns what

All layer files are local to one worktree, excluded from git through a marked block in
`<git-common-dir>/info/exclude`, and are never staged or tracked. The names below are the logical
defaults: `qp` resolves the physical name per worktree and stores the map in
`<gitdir>/qprotocol/names.json` (a collision prepends another `Q`); the resolved name is the one
on disk.

| file | owns | when | git |
|---|---|---|---|
| `QAGENTS.md` | routing, session protocol, invariants, traps | almost never | no (local, excluded) |
| `QMATHhandoff.md` (if it exists) | direction, decisions, standards; §14 amendments | written by the contract; then §14 only | no (local, excluded) |
| `QHANDOFF.md` (or the declared `live_state` path) | live state: where we are, open, next 3 | end of session, overwritten | no (local, excluded) |
| `QPROJECT.json` | machine state: `protocol` (`QMath-1`), `project`, `live_state`, `agents`, `version_file` (tracked `VERSION` if present, else `QVERSION`) | `qp init qmath` | no (local, excluded) |
| `QCLAIMS.md` | claim registry (`C-xx`, claim, status, date, source, notes) | whoever changes a status | no (local, excluded) |
| `QNEGATIVES.md` | negative registry (`N-xx`, what died, evidence, why it died, date) | when something dies | no (local, excluded) |
| `QPROBES.md` | probe registry (`P-xx`, question, claim, gate, kill, budget, status, outcome) | pre-registration and closure | no (local, excluded) |
| `QSTATE.md` | measured numbers, one row per measurement | with each new measurement | no (local, excluded) |
| `QVERSION` (only when the project has no tracked `VERSION`) | declared version source read by the check | `qp init qmath` | no (local, excluded) |
| `history/YYYY-MM.md` | chronology, appended, never rewritten | end of session | project file (tracked) |
| `qp` local state: `<git-common-dir>/qprotocol/hooks/`, `<gitdir>/qprotocol/names.json`, `<gitdir>/qprotocol/layer/` | hook chain (delegate proxies plus the pre-commit step), name map, layer mirror | `qp init qmath`, `qp add`, checks | never in git |

`QSTATE.md` is not born with the project: it is not created by `qp init qmath`, it appears the day
the first measurement exists, and rows are added with each measurement. Every data row needs an
ISO date, a value containing a digit, a source and a configuration; a pointer `QSTATE.md:line` must
name a data row, never the header.

**`QMATHhandoff.md` is gold.** If it exists, it is the first document to read: it says what we
build, with which conventions and in what order. QMath does not duplicate, write or declare it;
it lives as a local excluded file and must never be tracked (the leak guard fails if it is staged
or tracked). On contradiction the contract wins on decisions and scope (unless a more recent
§14); numbers stay with `QSTATE.md`, claim status with `QCLAIMS.md`, machine facts with
`QPROJECT.json` and `qp check`. A fresh clone has no layer until `qp init qmath` runs there.

## How to install

`qp` is the protocol engine, installed once per user/machine from a Q-PROTOKOL checkout
(`python install_qp.py`; check with `qp --version`); nothing is copied into a project, and there is
no package manager or PyPI requirement. In a project folder that is a git repository (`qp`
anchors to the repository toplevel and works from subfolders; outside a repository it refuses with
exit 2):

```bash
qp init qmath [--name <project>] [--dry-run]
```

- **Local layer and names.** `qp init qmath` creates the QMath layer files `QAGENTS.md`,
  `QPROJECT.json`, `QHANDOFF.md`, `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md` (plus `QVERSION`
  when the project has no tracked `VERSION`). `QSTATE.md` is not created by `qp init qmath` and
  appears with the first measurement; `QMATHhandoff.md` is written by the contract author. The
  physical name is resolved per worktree and recorded in `<gitdir>/qprotocol/names.json`; a taken
  name gets another `Q`. Ownership is validated by the protocol marker, not by the name; a file
  at an already-mapped destination that is not protocol-owned is refused (exit 2) and never
  overwritten. `qp init` is idempotent;
  `--dry-run` shows what would be written without writing.
- **Exclude.** The layer paths are added as root-anchored patterns to a marked block in
  `<git-common-dir>/info/exclude`. Tracked `.gitignore` and `.gitattributes` are never edited, and
  `qp` never commits.
- **Hook, with chaining.** One hooks directory lives in `<git-common-dir>/qprotocol/hooks/`
  (LF scripts; executable on POSIX), common to the worktrees, and local `core.hooksPath` is set
  to its absolute normalized path. `qp init` never disables another tool's hooks: it records the
  effective hooks setup Git would use without qp (a prior `core.hooksPath` value and scope, or
  the default `<common>/hooks` dir) as the delegate, then writes proxy wrappers for every
  standard client hook name. Each proxy runs the delegate's hook of the same name when present
  and runnable, with the original arguments and cwd, and keeps its exit status. Only `pre-commit`
  adds the QMath step after the delegate succeeds: `qp hook pre-commit` resolves the current
  worktree root; layer absent in this worktree means notice and exit 0; layer present means
  `qp check --staged`; `qp` missing or broken means message and exit 1. If another tool later
  overwrites `core.hooksPath`, `qp verify` reports the failure and rerunning `qp init qmath` re-chains.
  `qp uninstall` restores the previous local value (or unsets it) when the last worktree layer
  leaves. There is no other logic and no hooks of our own beyond this chain.
- **M0 and contract flow.** New project: `git init -b main`, local git identity (`user.name` and
  `user.email`), `qp init qmath`, `qp verify`; existing clone: `qp init qmath` only. M0 makes no
  commit of its own: the first normal project commit happens through the pre-commit hook when
  there is something to commit. The contract prompt sends QMath to write only `QMATHhandoff.md`
  and stop with a report of at most 10 lines; after the user's explicit go the main session runs
  `qp verify` (and `qp init qmath` only if the layer is missing). In every fresh clone or linked
  worktree run `qp init qmath` again: the layer and the local git config do not travel with the
  clone.
- **Check and verify.** `qp check [--staged]` validates the declared state and the installed
  extension registries, with exit `0` pass, `1` rule or threshold violated (including a leak),
  `2` configuration, usage, unsupported protocol or layer absent. In `--staged` mode the local
  declaration files are read from the working tree and project facts from the index; a missing
  index entry for a local-only file is skipped, not failed. The leak guard fails (exit 1) when any
  layer path is staged or tracked (exact resolved set, case-insensitive comparison against the
  index). `qp verify` (exit 0/1/2) checks installation integrity only: mapping coherent and layer
  files present; every layer path ignored by the anchored block and not tracked or staged; hook
  active (local `core.hooksPath` resolves to the qprotocol hooks dir, wrapper set present and
  delegate recorded; POSIX exec bit, no bit on Windows); state consistent via `qp check` on the
  working tree; reported as four group lines (`layer`, `ignore/leak`, `hook`, `state`) plus the
  summary. `qp status` is read-only (exit 0 installed, 2 absent).
  `--no-verify` and hook bypass are a local choice; nothing records them.
- **Safety and removal.** A mirror of the local layer is kept in `<gitdir>/qprotocol/layer/`
  (refreshed by init/add/check/verify); `qp restore` restores it after deletion or
  `git clean -fdx/-fdX` (git clean removes ignored files, and the layer is the only copy of
  contract and state). `qp uninstall [--force]` removes only this worktree's layer and mapping
  without touching project files; without a TTY it requires `--force` and lists the files.
  Shared exclude entries and the hook stay while another installed worktree exists; when the
  last layer leaves, the previous local `core.hooksPath` value is restored (or unset). `qp prompt
  qmath` prints the contract prompt for the family.
- **Entry ritual.** `QAGENTS.md` is local; agents read it automatically when the global Q-PROTOKOL
  auto-discovery rule is installed (`install_qp.py` wires OpenCode, Claude Code, Cursor, Google
  Antigravity and Grok Build). Without that rule, run `qp verify` and open `QAGENTS.md` at the
  start of a session; prompts and the family landing say so.

## The three ways to use it

| scenario | what changes |
|---|---|
| **QMath alone** | `QAGENTS.md` holds routing, protocol and invariants in the local layer. It is the default: nothing else is needed |
| **QMath + initial contract** | `QMATHhandoff.md` is gold and lives outside git: direction, decisions, standards. `QAGENTS.md` points to it and does not copy it; registries hold statuses, numbers and negatives. The contract is never declared in `QPROJECT.json` |
| **already-started project** | `qp init qmath --dry-run` shows the gaps; an existing project keeps its tracked files untouched. The layer is additive and excluded; a taken name gets another `Q`, and a file at an already-mapped destination that is not protocol-owned is refused (exit 2), never overwritten |

## Extensions

QMath is the single memory core of a worktree; specialist protocols are extensions, never a
second core. Extensions are installed with `qp add <name>` and their checks run inside
`qp check` from the same engine: there are no scripts copied into the project. The check runs the
QMath core check first, then the check of each installed extension; any non-zero exit blocks
the commit and names the failing check. An extension:

- owns only its own namespaced layer files and never `QAGENTS.md`, `QHANDOFF.md`, `QPROJECT.json`,
  `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md` or `QSTATE.md`;
- exits `0` pass, `1` violated rule or threshold, `2` verdict that cannot be supported or
  unsupported protocol/configuration; configuration errors are non-zero and never warnings;
- never writes the core's state files or registries from the hook;
- runs without network, credentials or hardware, using Python 3.8+ standard library and git only.

Compatibility on the QMath-1 core: `qp add qdebug` and `qp add qbench` are supported;
`qp add qmeasure` is refused (exit 2) because QMath itself already validates its own
`QSTATE.md` rows.

## Maintenance

- **Version and fields.** `QPROJECT.json` declares `protocol` = `QMath-1`; an unknown protocol
  value makes `qp` stop with exit 2. `live_state` points to `QHANDOFF.md` and must name the
  declared version; `agents` points to `QAGENTS.md`; `version_file` defaults to the tracked
  `VERSION` if the project has one, else local `QVERSION` (a tracked `VERSION` is never renamed or
  touched; extra fields in the declaration are ignored).
- **Names and ownership.** One table of logical names lives inside `qp`; the resolved physical
  names are stored per worktree in `<gitdir>/qprotocol/names.json`. Collision resolution prepends
  `Q` until the name is free. Layer files carry the `QMath-1` ownership marker in the form
  their format allows (`<!-- QMath-1 -->` in Markdown); `qp` identifies its own files by
  marker, not by name, so renamed or collision-prefixed files are still recognised. A file
  without the expected marker is foreign: `qp init`/`qp add` refuse it (exit 2) and never
  overwrite it. The leak guard uses only the exact resolved path set, never a `Q*` glob.
- **Registries (local, schemas and rules unchanged).** Registry and declaration files
  (`QPROJECT.json`, `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md`) cannot be cited as source or
  evidence pointers. Every record id is unique; every date is ISO.
  - `QCLAIMS.md`: header `id | claim | status | date | source | notes`; ids `C-<number>`; status
    one of `open`, `conditional`, `numerical-evidence`, `proved`, `refuted`. A source is empty or
    `—` only for `open`; `proved` needs a path or `ext:` source with substantial content;
    `conditional` at least one pointer; `numerical-evidence` a passed `P-xx` for the same claim
    and a `QSTATE.md:line` data row; `refuted` an existing `N-xx` whose evidence is free of
    registry references and of `C-xx`/`N-xx` citations.
  - `QNEGATIVES.md`: header `id | what died | evidence | why it died | date`; ids `N-<number>`;
    evidence is at least one path or `ext:` pointer, not a registry file and not an `N-xx`/`C-xx`
    citation.
  - `QPROBES.md`: header `id | question | claim | gate | kill | budget | status | outcome`; ids
    `P-<number>`; `claim` names an existing `C-xx`; gate, kill and budget are required and not
    `—`; status one of `planned`, `in-progress`, `passed`, `killed`, `withdrawn`. Outcome is
    empty or `—` while `planned`/`in-progress`; on `passed` a path with substantial content or
    `QSTATE.md:line`; on `killed` an existing `N-xx`; on `withdrawn` a one-line reason.
  - `QSTATE.md`: header `what | value | date | source | configuration`; every data row has an
    ISO date, a value containing a digit, a non-empty source and a non-empty configuration.
- **One engine only.** The checks live inside `qp`, installed once per user/machine; nothing is
  copied into the project and per-project overrides do not exist. `qp check` validates declared
  local state and installed extension registries only; it does no repo-wide author, language or
  personal-data scan and does not require a clean tree or a comparison against other people's
  commits. The anti-leak guard is the exception: a layer path staged or tracked fails.
- **Sources and truth.** The check verifies the format of `ext:` identifiers (`arXiv:id`,
  `DOI:10.x/y`, `http(s) URL`) and that internal pointers resolve to non-empty project content
  (project source files tracked; `QSTATE.md:line` names a valid data row); it does not check that a
  source exists online and a green run is not mathematical truth. The literature gate does that.
  The check cannot verify a proof or a status; a green run is a coherent skeleton, not a result.
- Registries are not filled for bureaucracy: rows are added before running probes and when
  something dies. A probe without gate, kill and budget does not pass the verifier.

## What QMath is not

- It is not a project contract and does not say what to build: that, if needed, is `QMATHhandoff.md`.
- It is not a diary or a changelog: chronology has `history/`, decisions the contract.
- It does not prove that a proof, a source, a number or a status is true: it checks the skeleton
  and its references; a green verifier is not mathematical truth. It cannot tell whether a
  valid-looking source exists online, only that `ext:` has a valid format.
- It is not a repo memory or a shared guarantee: the layer is local to a clone/worktree, excluded
  from git, and gives no guarantee to collaborators. It does not migrate a repo that still
  carries a tracked protocol installation from an earlier phase; `qp init` refuses and reports the
  tracked legacy files.
- It is not a software protocol: no hour milestones, MVP, release, tag, CI, README, badge,
  manifest, Docker, CHANGELOG or licence.
- It does not require any notes system or service, nor git beyond a repository, nor Python
  beyond 3.8.
- It changes no tracked project file: it writes only its local layer and the local git
  configuration (exclude block, hooks configuration, worktree state) of the repository where it
  is initialized.

QMath-1 — 18/12/2026.
