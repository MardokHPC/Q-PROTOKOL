# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-24

### Added

- `qp-criteria` block in the family contract (`QDEVhandoff.md`, `QHPChandoff.md`,
  `QMATHhandoff.md`): a JSON fence declaring the acceptance criteria (`id`, `cmd` as an argv
  array, optional `timeout_s`) and the path `scope` of the commit gate.
- `qp prove`: runs the declared criteria in order from the repository toplevel, records exit
  code, timeout, duration, output hash and output tail in the per-worktree
  `<gitdir>/qprotocol/proofs.json`, and binds the proof to the index tree with the state
  `sha256(criteria_hash + "\n" + index_tree)`. Refuses a worktree that differs from the index
  in staged or in-scope paths. `qp prove -- <cmd> [args]` records an informative ad-hoc run
  that never satisfies a declared criterion. The file is written atomically, keeps the last
  20 records and is removed by `qp uninstall`.
- Scope and proof gate in `qp check --staged` (and the chained pre-commit hook): when a
  `qp-criteria` block exists, a staged path outside `scope`, a missing or stale proof, or a
  criterion without a matching green run fails with exit 1; broken configuration exits 2.
  Scope patterns support exact paths, directory prefixes, `*`, `?` and `**`; renames are
  checked on the old and new path, copies on the new path. Without a block, `qp check
  --staged` keeps the v0.1 behaviour and prints `WARN no criteria declared`.
- `qp report [--staged]`: read-only report of the staged diff with scope, leak guard,
  declared criteria, proof age, stale reason and last ad-hoc run.
- Launcher check in `qp verify`: fails with exit 1 when the recorded `qp-path` is missing,
  points to another launcher or reports a different version, and rewrites `qp-path` to the
  current launcher; `qp check`, `qp prove` and `qp init` refresh it silently.
- `docs/proof.md`: schema, state formula, proof record format and limits of the proof.

### Changed

- README: quickstart in the first screen, chat example, family summary and a reproducible
  criteria/proof/scope demo.
- `docs/commands.md` and `docs/local-layer.md`: documented `qp prove`, `qp report`, the
  staged gate, `proofs.json` in the local layer and the launcher check.
- QDev, QHPC and QMath contracts (`contract.md`, `template.md`, `checklist.md`) now require
  one `qp-criteria` block, and the family prompts in `qp/data/*/prompt.txt` mention it.
- `qp verify` wording and behaviour for a stale or foreign launcher: detection and
  self-repair of `qp-path`; a running zipapp prefers its own path over a stale `qp` on `PATH`.

[0.2.0]: https://github.com/MardokHPC/Q-PROTOKOL/releases/tag/v0.2.0
