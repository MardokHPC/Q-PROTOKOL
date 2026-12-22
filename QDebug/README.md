# QDebug

Defect-cycle extension for repositories that already have a core (QDev, QHPC or QMath). One local registry (`QBUGS.md`), one rule, one deterministic check executed by `qp`.

## What it does

A defect without status and evidence does not exist. Every defect lives in `QBUGS.md` with an ID (`B-xx`), symptom, status, reproduction, evidence, regression and date:

- `open`: reported, not reproduced yet; symptom and date required.
- `reproduced`: a reproduction command or pointer and an evidence pointer are required.
- `closed`: reproduction, evidence and a regression-test pointer are required, and every pointer resolves.

The check validates the registry schema and that required pointers resolve; in `--staged` mode the pointers resolve against the git index, as the pre-commit hook runs it. It does not run the reproduction, execute tests or prove a fix: the project keeps its own test evidence and QDebug makes the status and the evidence pointers mechanical. Pointers that leave the repository or pass through links are refused. It is never a second memory core and writes nothing outside its own local file.

## Compatibility

Works with all three cores: QDev, QHPC and QMath.

## Install and check

Install in the project folder after `qp init qdev|qhpc|qmath`:

```bash
qp add qdebug             # create QBUGS.md in the local layer
qp add qdebug --dry-run   # show without writing
```

`qp add` is additive and idempotent and records the file in this worktree's mapping. `QBUGS.md` is local: it is excluded from git by the layer's ignore block, never committed, and the leak guard blocks staging or tracking it.

The check runs through `qp`:

```bash
qp check                  # working tree
qp check --staged         # what the pre-commit hook runs
qp verify                 # installation integrity, including the installed extension
```

Exit codes: `0` valid registry and resolved pointers; `1` a rule is violated (bad or duplicate ID, invalid status, malformed row, bad date, missing required field, unresolved, out-of-range or escaping pointer); `2` no verdict can be supported (missing or malformed `QBUGS.md`, missing QDebug-1 marker or table, layer absent, usage or configuration error). Configuration errors never warn. The check uses Python 3.8+ standard library and git only, with no network.

`QDEBUG.md` is the full protocol document.
