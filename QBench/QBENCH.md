# QBench — comparable local benchmark artifacts and local gate

> **QBench-1 · 17/12/2026.** One local declaration, local reports, one built-in check.
> QBench is an extension of the local `qp` layer: it is added after a core (`QDev-1`, `QHPC-1` or
> `QMath-1`) with `qp add qbench` and owns only its own local files under the resolved QBench
> directory (default `Qbench/qbench.json` and `Qbench/<id>/baseline.json`,
> `Qbench/<id>/candidate.json`, `Qbench/<id>/comparison.json`). It never duplicates or writes core
> files (`QAGENTS.md`, `QHANDOFF.md`, `QPROJECT.json`, `QSTATE.md`), and its check is built into
> `qp`; no script or hook is copied into the project.

## The rule

**A benchmark number without its local declaration and local artifacts does not exist.** Every
measured benchmark declares its input identity, schema version, units, pinned environment, metric,
direction and threshold in the local declaration (`Qbench/qbench.json` by default), and keeps the
raw reports it is compared on plus the comparison artifact as local files under the resolved
`Qbench/<id>/` directory. Two reports can be compared only when they describe the same input,
schema, units and environment: the same number on another environment is another number.

QBench is local to the worktree: the declaration and the reports live in the ignored local layer,
are never staged or tracked, and the check is not a shared reviewable gate. Project-owned files
under the project's own `docs/bench/` (if any) are not QBench artifacts and are never touched.
QBench does not own the provenance of the rows of `QSTATE.md`; that belongs to QMeasure. QBench
does not run benchmarks, does not import project code and does not write any artifact. A separate
runner produces the reports and the comparison artifact; the built-in check only validates them.

## Declaration — `Qbench/qbench.json`

The declaration is a local JSON object with the protocol marker and a list of benchmarks:

```json
{
  "protocol": "QBench-1",
  "benchmarks": [
    {
      "id": "parse-throughput",
      "input_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
      "schema": "1",
      "units": "ms",
      "environment": "ubuntu-24.04/python-3.12.4/cpu-x86_64",
      "metric": "p50_ms",
      "direction": "lower",
      "threshold": 12.0,
      "baseline": "Qbench/parse-throughput/baseline.json",
      "candidate": "Qbench/parse-throughput/candidate.json",
      "comparison": "Qbench/parse-throughput/comparison.json"
    }
  ]
}
```

- `id`: lowercase slug (`[a-z0-9][a-z0-9._-]*`), unique within the declaration.
- `input_sha256`: lowercase SHA-256 (64 hex digits) of the benchmark input, the identity of the
  input. Two runs on another input are not comparable.
- `schema`: non-empty schema version of the measured payload.
- `units`: non-empty unit of the measured value.
- `environment`: non-empty pinned environment identifier (for example OS, runtime version, device
  or CPU model — whatever makes the number reproducible). Write the same string in the reports.
- `metric`: non-empty name of the measured quantity.
- `direction`: `lower` (lower is better, threshold is the maximum allowed value) or `higher` (higher
  is better, threshold is the minimum required value).
- `threshold`: finite number, the local gate applied to the candidate value.
- `baseline`, `candidate`, `comparison`: distinct relative paths under the resolved local QBench
  directory (default `Qbench/`), with no `..`, drive, link, junction, hardlink component or
  escape.

An empty `benchmarks` list is valid (the day-zero declaration). Every declared path must exist as
a regular local file in the working tree; the local layer is never in the git index, so
`qp check --staged` reads the declaration and the reports from the working tree as well.

## Raw report — `Qbench/<id>/baseline.json` and `candidate.json`

A raw report is produced by a separate runner and kept as a local file beside the declaration. It
is a JSON object:

```json
{
  "protocol": "QBench-1",
  "benchmark": "parse-throughput",
  "input_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "schema": "1",
  "units": "ms",
  "environment": "ubuntu-24.04/python-3.12.4/cpu-x86_64",
  "metric": "p50_ms",
  "value": 10.5
}
```

`value` is a finite number. The baseline and candidate reports must match the declaration and each
other on `input_sha256`, `schema`, `units`, `environment` and `metric`; otherwise the check exits
`2` because no verdict can be supported.

## Comparison artifact — `Qbench/<id>/comparison.json`

The comparison artifact is kept beside the local reports and records the verdict computed against
the threshold:

```json
{
  "protocol": "QBench-1",
  "benchmark": "parse-throughput",
  "baseline": "Qbench/parse-throughput/baseline.json",
  "candidate": "Qbench/parse-throughput/candidate.json",
  "input_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "schema": "1",
  "units": "ms",
  "environment": "ubuntu-24.04/python-3.12.4/cpu-x86_64",
  "metric": "p50_ms",
  "baseline_value": 10.5,
  "candidate_value": 11.5,
  "delta": 1.0,
  "threshold": 12.0,
  "direction": "lower",
  "verdict": "pass"
}
```

The check recomputes `delta`, the threshold gate and `verdict` (`pass` or `regression`) from the
local reports and the declaration. A comparison artifact whose numbers, paths, direction or
verdict do not match is a rule violation (exit `1`); a comparison artifact with a different
identity is an unsupported comparison (exit `2`).

## The check

The QBench check is built into `qp` and enabled for the worktree when QBench is added. It is a
deterministic local check using Python 3.8+ standard library and git only; it uses no network,
credentials or hardware and runs in the hook path. It reads only the local JSON declaration and
artifacts and never executes a benchmark or project code.

```bash
qp check              # local declaration and artifacts in the working tree
qp check --staged     # pre-commit hook path; local layer files still come from the working tree
```

Exit codes follow the suite:

- `0`: the declaration is valid, every declared local artifact exists, the compared reports share
  input/schema/units/environment/metric and the candidate meets the threshold;
- `1`: regression against the declared threshold, or a comparison artifact that does not match the
  reports and the declaration (stale `delta`, `verdict`, `threshold`, `direction` or paths);
- `2`: no verdict can be supported: missing or invalid declaration, marker or JSON, missing local
  report or comparison artifact, path outside the resolved local QBench directory or
  escaping/links, reports or comparison with a different input hash, schema, units, environment or
  metric, layer absent, usage or configuration error.

Configuration errors are non-zero exits, never warnings.

## How to install

QBench is added to an existing local layer, after the core:

```bash
qp add qbench [--dry-run]
```

Prerequisites: the clone has a core layer installed with `qp init qdev|qhpc|qmath` (`QDev-1`,
`QHPC-1` or `QMath-1`; all three cores are supported). A folder without a core layer or with an
unsupported protocol is refused with exit `2` and nothing is written.

- **local only**: `qp add` writes only QBench's local declaration, default `Qbench/qbench.json`,
  carrying the `"QBench-1"` protocol marker and an empty `benchmarks` list. The physical paths are
  resolved through the per-worktree mapping in `<gitdir>/qprotocol/names.json`: a collision
  prepends another `Q` and records the result. The declaration and the reports under the resolved
  QBench directory are excluded through the layer's anchored exclude block and are never staged or
  tracked; the leak guard fails `qp check` when a layer path is staged or tracked.
- **built-in check**: no check script is copied into the project; the QBench check lives in `qp`
  and is enabled for the worktree when QBench is added.
- **additive and idempotent**: a second run skips the existing QBench-1 declaration; a pre-existing
  file without the `"QBench-1"` marker at the resolved path is refused with exit `2` and nothing
  is written; links, junctions, hardlinks and escapes are refused with exit `2` and nothing is
  written; `--dry-run` shows without writing.
- `qp add qbench` never edits core files (`QAGENTS.md`, `QHANDOFF.md`, `QPROJECT.json`,
  `QSTATE.md`), the project's tracked files (including a project-owned `docs/bench/`), `.gitignore`
  or the hook. There is no installer and no per-extension hook.

The folder is ready when `qp verify` is green and `qp status` shows the resolved local paths. The
pre-commit hook managed by `qp init` runs any pre-existing hook first (as the delegate, never
disabled) and, when that succeeds, `qp hook pre-commit`, which runs `qp check --staged` across
the core and every installed extension.

## The workflow in practice

1. Run `qp add qbench`; the empty local declaration (`benchmarks: []`) already passes `qp check`.
   The declaration and reports stay local and are never staged or committed.
2. A separate runner produces the baseline and candidate raw reports and the comparison artifact
   under the resolved QBench directory (`Qbench/<id>/` by default), pinned to the declared input
   hash, schema, units and environment.
3. Add the benchmark entry to the local declaration pointing at those local artifacts; run
   `qp check` and commit the project changes. The hook validates on every commit that the local
   artifacts are comparable and that the candidate meets the threshold; a regression or a
   stale/inconsistent comparison blocks the commit with exit `1`, a non-comparable or unconfigured
   comparison blocks it with exit `2`.
4. Update the numbers in `QSTATE.md` only through the core's provenance rules (QMeasure on QDev
   and QHPC; QMath validates its own); QBench does not touch `QSTATE.md`.

The pre-commit hook validates local artifacts and configuration only. It never runs a heavy
benchmark; the runner that produces reports stays outside the hook path.

## Removing QBench

QBench installs no code in the project. `qp uninstall` removes this worktree's local layer (core
and extensions), including the local QBench declaration and reports, without touching the
project's tracked files or its own `docs/bench/`. If the local QBench files are deleted or lost to
a clean, `qp restore` restores the local copy from the layer mirror in
`<gitdir>/qprotocol/layer/`.

## What QBench is not

- It is not a benchmark runner, profiling tool or CI service.
- It is not a shared reviewable gate, team policy or repository-level check: it validates local
  declaration-to-artifact coherence on one worktree for one user.
- It is not a second memory core and does not own version, branch, live state or `QSTATE.md` rows.
- It does not prove that a measurement was taken honestly or that the environment string is true;
  it makes the local declaration, comparability and threshold gate mechanical.
- It does not require any service, network access, credential or dependency beyond Python 3.8+ and
  git.

QBench-1 — 17/12/2026.
