# QBench

Local benchmark declaration and coherence-check extension for repositories that already have a core (QDev, QHPC or QMath). One local declaration (`Qbench/qbench.json`), local reports per benchmark (`Qbench/<id>/baseline.json`, `Qbench/<id>/candidate.json`, `Qbench/<id>/comparison.json`), one deterministic check executed by `qp`.

## What it does

A benchmark number without its local declaration and artifacts does not exist. `Qbench/qbench.json` lists each benchmark id with the input SHA-256, schema version, units, pinned environment, metric, direction, threshold and the paths of its three artifacts:

- `baseline.json` and `candidate.json` are raw reports produced by the project's own runner.
- `comparison.json` is the verdict artifact computed against the declared threshold.

The declaration and the reports are local files of the Q layer: excluded from git by the layer's ignore block, never committed, visible only in this clone or worktree. The check validates local coherence between the declaration and the local artifacts: the baseline and candidate reports must agree with the declaration and each other on input hash, schema, units, environment and metric; delta, threshold gate and verdict (`pass` or `regression`) are recomputed. A regression against the declared threshold or an inconsistent artifact exits `1`; a mismatched identity or unsupported artifact exits `2`.

This is not a shared or tracked gate: nothing is committed, published or shared with collaborators, and no one else relies on these numbers. The check does not run benchmarks, does not import project code, does not write artifacts and never touches the project's own benchmark files; the runner stays separate. It is never a second memory core.

## Compatibility

Works with all three cores: QDev, QHPC and QMath.

## Install and check

Install in the project folder after `qp init qdev|qhpc|qmath`:

```bash
qp add qbench             # create Qbench/qbench.json in the local layer (empty benchmarks list)
qp add qbench --dry-run   # show without writing
```

`qp add` is additive and idempotent and records the files in this worktree's mapping. `Qbench/qbench.json` and the three artifacts per benchmark are local: the leak guard blocks staging or tracking any of them.

The check runs through `qp`:

```bash
qp check                  # working tree
qp check --staged         # what the pre-commit hook runs (local declaration and artifacts from the working tree)
qp verify                 # installation integrity, including the installed extension
```

Exit codes: `0` valid declaration, every declared local artifact exists, the reports agree with the declaration and each other on input hash, schema, units, environment and metric, and the candidate meets the threshold; `1` regression against the declared threshold, or a comparison artifact that does not match the reports and the declaration (stale delta, verdict, threshold, direction or paths); `2` no verdict can be supported (missing or invalid declaration, marker or JSON, missing local report or comparison artifact, path outside the resolved `Qbench/` directory or escaping/links, reports or comparison with a different identity on input hash, schema, units, environment or metric, layer absent, configuration or usage error). The check uses Python 3.8+ standard library and git only, with no network, credentials, hardware or benchmark execution.

`QBENCH.md` is the full protocol document.
