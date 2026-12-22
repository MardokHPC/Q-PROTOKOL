# QMeasure — measurement provenance for `QSTATE.md`

> **QMeasure-1 · 17/12/2026.** One strict row schema, one local configuration file, one built-in
> check. QMeasure is an extension of the local `qp` layer for repositories with a **QDev-1**
> or **QHPC-1** memory core; it is refused on **QMath-1**, which already
> validates its own state file. It is added after the core with `qp add qmeasure` and owns only its
> own local configuration file (`QMEASURE.json`) and validates the rows of the core's local
> `QSTATE.md`. It never duplicates or writes core files (`QAGENTS.md`, `QHANDOFF.md`,
> `QPROJECT.json`, `QSTATE.md`), and its check is built into `qp`; no script or hook is copied into
> the project.

## The rule

**A measurement row without date, source, artifact/command link and configuration does not exist.**
Every measured number in `QSTATE.md` lives in one fixed table with five columns:

```text
| what | value | date | source | configuration |
```

Each data row must have exactly five non-empty cells, with no `|` inside a cell:

- `what`: the measured quantity, plain text, not a placeholder (`—` or `-`);
- `value`: the measured result; it must contain at least one digit (`\d`);
- `date`: a valid ISO date (`YYYY-MM-DD`) on which the measurement was taken;
- `source`: either a project-owned artifact at a repository-relative path **with its SHA-256
  hash**, or a command identifier declared in `QMEASURE.json`;
- `configuration`: an identifier defined in `QMEASURE.json`; a missing configuration identifier or
  an unknown configuration stops the check with exit `2`.

Source forms are fixed:

```text
<relative-path>#sha256=<64 hex digits>    # project-owned artifact, hash checked
cmd:<command-id>                          # command declared in QMEASURE.json
```

- The artifact path is relative to the repository root, with no `..`, drive, absolute path,
  symlink/junction/reparse component, hardlink or escape, and must be a regular non-empty project
  file. The cited SHA-256 is computed over the raw file bytes: from the git index when
  `--staged` is used (the commit being created) and from the working tree otherwise. A missing
  file, an empty file, a missing hash or a changed artifact violates the rule (exit `1`).
  Artifacts are project facts; the local layer never writes them.
- A `cmd:<command-id>` source resolves only against `commands` in `QMEASURE.json`. The check does
  not execute the command; the command is the declared reproducible procedure for the row.
- `QSTATE.md` and `QMEASURE.json` are local layer files, excluded and never staged or tracked.
  Both are read from the working tree even under `--staged`; only the cited project artifacts are
  read from the git index in that mode.

## Configuration definitions (`QMEASURE.json`)

Configuration and environment definitions live in a single QMeasure-owned local file at the
repository root, default `QMEASURE.json` (the resolved name already starts with `Q` and keeps it;
see the installation section):

```json
{
  "protocol": "QMeasure-1",
  "configurations": {
    "cpu-py312": "Linux x64, Python 3.12.4, CPU only, commit 2eb6edc"
  },
  "commands": {
    "pytest": "python -m pytest -q"
  }
}
```

- `configurations` maps each identifier used in the `configuration` column to a non-empty
  environment definition: the machine, runtime, toolchain, hardware and settings the number
  belongs to. The same number on another environment is another number; write the environment
  next to the number through this identifier.
- `commands` maps each identifier accepted after `cmd:` to its command line. Identifiers match
  `[A-Za-z0-9][A-Za-z0-9._-]*`.
- Both sections must be JSON objects. A missing or invalid `QMEASURE.json`, a missing protocol
  marker, an empty definition or an unknown configuration identifier is a configuration error
  (exit `2`), never a warning.
- Why here and not in `QPROJECT.json` or the contract: the core declaration owns machine state
  (version, branch, release, tag, manifest), while QMeasure owns measurement environments and
  declared commands. The contract stays the decision owner for suite conventions and can point to
  these identifiers without copying them. Keeping the definitions in QMeasure's own local file
  gives one owner, keeps the check deterministic from the working tree, and lets QMeasure stay
  independent of the core's state files.
- `QSTATE.md` stays owned by QDev/QHPC: it holds the rows, and this extension only validates their
  provenance. The file is local, its physical name resolves through the layer mapping (default
  `QSTATE.md`). A table with the fixed header is located anywhere in `QSTATE.md`; other tables
  (for example the Identity table) are ignored. More than one table with the fixed header is
  ambiguous and exits `2`.

## The check

The QMeasure check is built into `qp` and enabled for the worktree when QMeasure is added. It is a
deterministic local check using Python 3.8+ standard library and git only; it uses no network,
credentials or hardware, never runs a command and runs in the hook path through
`qp check --staged`.

```bash
qp check              # working tree
qp check --staged     # git index for artifacts, local declarations from the working tree
```

Exit codes follow the suite:

- `0`: the `QSTATE.md` table is valid, every artifact hash matches and every command and
  configuration identifier resolves; also when `QSTATE.md` is absent from the working tree;
- `1`: a rule is violated (missing or malformed table/row, empty or placeholder field, value
  without a digit, bad date, empty/malformed source, missing or empty artifact, artifact hash
  changed);
- `2`: no verdict can be supported (missing or invalid `QMEASURE.json`, missing protocol marker,
  missing or unknown configuration identifier, undefined/empty configuration definition, missing
  or unknown command identifier, multiple fixed-header tables, layer absent, usage or
  configuration error).

### If `QSTATE.md` is absent

QMeasure exits `0` and reports that there is no `QSTATE.md` to verify. QDev and QHPC state that
`QSTATE.md` **is not born with the project**: it appears the day the first measurement exists, and
an empty numbers file would be decorative. `qp add qmeasure` therefore never creates `QSTATE.md`,
and installing QMeasure on a project before its first measurement must not block commits. Once
`QSTATE.md` exists, it must contain the fixed table with at least one data row; an existing
`QSTATE.md` with a missing table or zero data rows exits `1` (missing row). Deleting the file is a
change to the core's state and is not silently prevented here, but the core rules and review still
apply.

When `QSTATE.md` exists, the table is:

```markdown
## What is measured

| what | value | date | source | configuration |
|---|---|---|---|---|
| matrix multiply throughput | 121.4 GFLOP/s | 2026-12-17 | reports/matmul.txt#sha256=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef | cpu-py312 |
| test suite wall time | 12.3 s | 2026-12-17 | cmd:pytest | cpu-py312 |
```

The check verifies provenance, not truth: it does not compare thresholds, execute commands,
prove that an artifact was produced by the cited command or judge whether a number is good.

## How to install

QMeasure is added to an existing local layer, after the core:

```bash
qp add qmeasure [--dry-run]
```

Prerequisites: the clone has a QDev-1 or QHPC-1 core layer installed with `qp init qdev` or
`qp init qhpc`; a QMath-1 project (`qp init qmath`) is refused with exit `2`, because QMath
validates its own state rows. A folder without a core layer or with an unsupported protocol is
refused with exit `2` and nothing is written.

- **local only**: `qp add` writes only QMeasure's local configuration file, default
  `QMEASURE.json` with the `"QMeasure-1"` protocol marker. Its physical name is resolved through
  the per-worktree mapping in `<gitdir>/qprotocol/names.json`: the default already starts with
  `Q` and stays `QMEASURE.json`; a collision prepends another `Q` and records the result. The
  file is excluded through the layer's anchored exclude block and is never staged or tracked; the
  leak guard fails `qp check` when a layer path is staged or tracked. `QSTATE.md` is a core state
  file and is not created by `qp add qmeasure`.
- **built-in check**: no check script is copied into the project; the QMeasure check lives in
  `qp` and is enabled for the worktree when QMeasure is added.
- **additive and idempotent**: a second run skips the existing QMeasure-1 file; a pre-existing
  file without the `"QMeasure-1"` marker at the resolved path is refused with exit `2` and
  nothing is written; links, junctions, hardlinks and escapes are refused with exit `2` and
  nothing is written; `--dry-run` shows without writing.
- `qp add qmeasure` never edits core files (`QAGENTS.md`, `QHANDOFF.md`, `QPROJECT.json`,
  `QSTATE.md`), the project's tracked files, `.gitignore` or the hook. There is no installer and
  no per-extension hook.

The folder is ready when `qp verify` is green, `qp status` shows the resolved names, and
`QMEASURE.json` defines at least the configuration identifiers used by `QSTATE.md`. The
pre-commit hook managed by `qp init` runs any pre-existing hook first (as the delegate, never
disabled) and, when that succeeds, `qp hook pre-commit`, which runs `qp check --staged` across
the core and every installed extension.

## Measuring in practice

1. Record the artifact as a project-owned file and commit it with the project data (or declare the
   reproducing command in `QMEASURE.json`).
2. Define the environment in `QMEASURE.json` under `configurations`.
3. Add the row to the fixed table in `QSTATE.md` with what, value containing the number, ISO
   date, source (project-relative artifact path with its SHA-256 hash, or `cmd:<id>`) and
   configuration identifier.
4. Stage the project files and commit. `QSTATE.md` and `QMEASURE.json` stay local and are never
   staged. The hook runs `qp check --staged`: the core check and the built-in QMeasure check read
   the local declarations from the working tree and hash the cited project artifacts from the
   staged index; a bad date, empty source, changed artifact hash or unknown configuration blocks
   the commit.

## Removing QMeasure

QMeasure installs no code in the project. `qp uninstall` removes this worktree's local layer (core
and extensions), including `QMEASURE.json`, without touching the project's tracked files. If
`QMEASURE.json` or `QSTATE.md` is deleted or lost to a clean, `qp restore` restores the local
copy from the layer mirror in `<gitdir>/qprotocol/layer/`.

## What QMeasure is not

- It is not a benchmark runner, threshold gate or performance comparator.
- It is not a second memory core and does not own version, branch, live state or `QPROJECT.json`.
- It does not prove that an artifact was produced by the declared command or that a number is
  correct; it checks the provenance structure and raw-byte hashes.
- It does not cover QMath projects; QMath validates its own state rows.
- It does not require any service, network access, credential or dependency beyond Python 3.8+
  and git.

QMeasure-1 — 17/12/2026.
