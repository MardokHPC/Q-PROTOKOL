# QMeasure

Measurement-provenance extension for repositories that already have a QDev or QHPC core. One strict row schema in `QSTATE.md`, one local configuration file (`QMEASURE.json`), one deterministic check executed by `qp`. QMath already validates its own `QSTATE.md` rows, so QMeasure is out of scope there: `qp add qmeasure` is refused.

## What it does

A measurement row without date, source, artifact or command link, and configuration does not exist. Every measured number lives in the fixed table of `QSTATE.md`:

```text
| what | value | date | source | configuration |
|---|---|---|---|---|
```

Each data row has exactly five non-empty cells: `what` is the measured quantity; `value` contains at least one digit; `date` is an ISO date (`YYYY-MM-DD`); `source` is either a project-owned artifact at a repository-relative path with its SHA-256 hash or a `cmd:<command-id>` declared in `QMEASURE.json`; `configuration` is an identifier declared in `QMEASURE.json`.

`QMEASURE.json` declares the configurations (the environment, runtime, toolchain, hardware and settings a number belongs to) and the commands a row may cite. The check validates the row schema, resolves every source and configuration identifier, recomputes the artifact hash and never runs a command. A missing, empty or invalid `QMEASURE.json`, an unknown configuration or an unknown command identifier is a configuration error (exit `2`), never a warning. When `QSTATE.md` is absent there is nothing to verify (exit `0`). QMeasure owns only `QMEASURE.json`; the rows of `QSTATE.md` stay with the core, and `qp add qmeasure` does not create `QSTATE.md` (it appears with the first measurement).

## Compatibility

Works with QDev and QHPC cores. QMath is refused: QMath already validates its own `QSTATE.md` rows, so QMeasure is not available there.

## Install and check

Install in the project folder after `qp init qdev|qhpc`:

```bash
qp add qmeasure             # create QMEASURE.json in the local layer
qp add qmeasure --dry-run   # show without writing
```

`qp add` is additive and idempotent and records the file in this worktree's mapping. `QMEASURE.json` and `QSTATE.md` are local: they are excluded from git by the layer's ignore block, never committed, and the leak guard blocks staging or tracking them.

The check runs through `qp`:

```bash
qp check                  # working tree
qp check --staged         # what the pre-commit hook runs
qp verify                 # installation integrity, including the installed extension
```

Exit codes: `0` valid table and provenance, or `QSTATE.md` absent; `1` a rule is violated (malformed table or row, placeholder or empty field, value without a digit, bad date, malformed source, missing or empty artifact, changed artifact hash); `2` no verdict can be supported (missing or invalid `QMEASURE.json`, missing protocol marker, missing or unknown configuration or command identifier, undefined/empty configuration definition, multiple fixed-header tables, unsupported core, layer absent, usage error). The check uses Python 3.8+ standard library and git only, with no network, credentials or hardware.

`QMEASURE.md` is the full protocol document.
