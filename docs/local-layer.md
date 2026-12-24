# The local Q-PROTOKOL layer

`qp init <family>` creates a local, private layer of Q-prefixed files in the working tree of one clone or linked worktree. The files are ignored by git through a marked block in `<git-common-dir>/info/exclude`, never tracked or committed, and do not exist in other clones or for collaborators. `qp` itself is installed once per user from this checkout; the layer is created only when you run `qp init` in a repository.

## Files of the layer

The layer for a family is described by the table of logical names in `qp/names.py` and resolved to physical paths per worktree. The default names are:

| Logical name | Default file | Created by init? |
|---|---|---|
| `agents` | `QAGENTS.md` | yes (all families) |
| `project` | `QPROJECT.json` | yes (all families) |
| `live_state` | `QHANDOFF.md` | yes (all families) |
| `version_file` | `QVERSION` | yes when the project has no tracked `VERSION`; otherwise the tracked `VERSION` is used and no `QVERSION` is mapped |
| `contract` | `QDEVhandoff.md` (QDev), `QHPChandoff.md` (QHPC), `QMATHhandoff.md` (QMath) | no; resolved and ignored, written by the contract author |
| `state` | `QSTATE.md` | no; appears with the first measured number |
| `claims`, `negatives`, `probes` | `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md` | yes for QMath only |

Extensions add their own resolved paths after the core exists: QDebug adds `bugs` (`QBUGS.md`), QMeasure adds `measure` (`QMEASURE.json`), QBench adds the directory `bench_dir` (`Qbench/`) and `bench` (`Qbench/qbench.json`). Installed extension paths are added to the same mapping, exclude block and mirror.

The contract may declare a `qp-criteria` block with the criteria commands and the path scope of the commit gate (schema in [proof.md](proof.md)). `qp prove` records the outcome in `<gitdir>/qprotocol/proofs.json`: a local per-worktree file, not a mapped layer file, not in the mirror, written atomically, keeping the last 20 records and removed by `qp uninstall` together with `names.json`.

`QPROJECT.json` records the protocol (`QDev-1`, `QHPC-1` or `QMath-1`), project name, version, version file, branch, live state and agents paths, release metadata and the date. Templates for `QAGENTS.md` and the handoff file carry the protocol markers used to verify ownership.

## Ownership, names and collisions

Every layer file starts with `Q` to avoid clashing with files a project already has (for example its own `VERSION`, bug list or state notes). Resolution rules in `qp/layer.py` when a candidate path already exists:

- A taken name gets another `Q` prepended to its basename (`QBUGS.md` -> `QQBUGS.md`, `Qbench` -> `QQbench`); the resolved mapping is stored per worktree in `<gitdir>/qprotocol/names.json`.
- An existing file at the default contract path is accepted as the contract (it may be authored before `qp init` or copied in), without requiring a marker.
- For `version_file` and directory mappings, an existing path always pushes the layer to another `Q` name. If the project tracks `VERSION`, no `version_file` is mapped and `QPROJECT.json` points at the tracked `VERSION` as an external version file.
- For other files, an existing file that carries this protocol's ownership marker is kept as the mapped path; a foreign file forces the extra `Q`.
- Ownership is validated by the protocol marker, not by the name: HTML comment markers in Markdown layer files, the `protocol` field in JSON layer files, and the recorded mapping. The contract and version file have their own rules (the contract is tolerated without a marker; uninstall keeps a contract that lacks its marker).

## Exclude block

`qp init` and `qp add` merge the resolved paths into a marked block at the end of `<git-common-dir>/info/exclude` (or the existing block is extended):

```text
# --- qp layer (managed by qp; do not edit) ---
/QAGENTS.md
/QDEVhandoff.md
/QHANDOFF.md
/QPROJECT.json
/QSTATE.md
/QVERSION
# --- end qp layer ---
```

Files are listed as `/name`; directory mappings as `/dir/`. Other lines in `info/exclude` are left untouched. `qp verify` checks that the block exists, contains every mapped pattern, and that git reports each mapped path as ignored; it also checks that no mapped path is tracked or staged (the leak guard). There is no tracked `.gitignore` change.

## Hook chaining

`qp init` installs 16 shell wrapper hooks in `<git-common-dir>/qprotocol/hooks` and sets an absolute local `core.hooksPath` to that directory with `git config --local`. The wrappers are: `applypatch-msg`, `pre-applypatch`, `post-applypatch`, `pre-commit`, `pre-merge-commit`, `prepare-commit-msg`, `commit-msg`, `post-commit`, `pre-rebase`, `post-checkout`, `post-merge`, `pre-push`, `pre-auto-gc`, `post-rewrite`, `sendemail-validate` and `post-index-change`.

The previous hook setup is recorded as the delegate in `<git-common-dir>/qprotocol/config` (scope and raw path; if a local `core.hooksPath` was already set before init, it is saved as `previous_local` so the last uninstall can restore it). Each wrapper:

1. Resolves the delegate path (default: the repository's normal `.git/hooks` directory, or the previously configured scope).
2. Runs the delegate hook of the same name when it exists and is executable. For `pre-commit`, a non-zero delegate status blocks the commit immediately.
3. For `pre-commit` only, after the delegate succeeds, runs `qp hook pre-commit` through the launcher path recorded in `<git-common-dir>/qprotocol/qp-path` (with `qp` on `PATH` as fallback). That entry point reads the worktree mapping, skips silently when this worktree has no layer, blocks on a broken layer configuration, and otherwise runs `qp check --staged`; a non-zero check blocks the commit. When the contract declares a `qp-criteria` block, that check also enforces the path scope and a fresh green proof for every declared criterion (see [proof.md](proof.md)); without a block it keeps the v0.1 behaviour. If `qp` cannot be found, the commit is blocked.

The shared `<git-common-dir>/qprotocol/qp-path` must point to the current qp: if it is missing, points to another launcher, or the recorded launcher reports a different `qp --version`, `qp verify` fails (exit 1) with `recorded launcher is <path> (qp <version>); current is <version> (qp <version> at <path>); run: qp init <family>; qp-path self-healed to <path>, re-run qp verify` and rewrites `qp-path` to the current launcher (the repo-local runner for a source/zipapp run, or the installed launcher when invoked through it); `qp check` and `qp prove` refresh it silently. Rerunning `qp verify` then passes without a manual `qp init`.

The other 15 wrappers only run the delegate hook and return its status (or success when no delegate hook exists). Existing hooks are therefore chained, never disabled. If another tool overwrites `core.hooksPath`, `qp verify` reports the failure and rerunning `qp init <family>` re-chains the hooks and updates the wrappers.

## Mirror and qp restore

`qp init`, `qp add`, `qp check` and `qp verify` refresh a mirror of owned layer files under `<gitdir>/qprotocol/layer/`, preserving their relative paths (including mapped QBench files). The mirror lives inside the git dir, so it survives `git clean`.

`git clean -fdx` or `git clean -fdX` deletes the ignored layer files from the working tree because they are ignored. `qp restore` copies missing mapped files (and mapped directory files) from `<gitdir>/qprotocol/layer/` back into the worktree. It never overwrites a file that exists, reports what it restored (or that there is nothing to restore), returns 1 if writing a file fails, and returns 2 when no layer mapping exists. The mirror and the per-worktree mapping in `<gitdir>/qprotocol/names.json` are removed by `qp uninstall`.

## Worktree mapping

`names.json` lives in the worktree's own git dir (`<gitdir>/qprotocol/names.json`), the proof records in `<gitdir>/qprotocol/proofs.json` and the mirror in `<gitdir>/qprotocol/layer/`, while `info/exclude`, the hooks directory, the hook config and `qp-path` are shared in the common git dir (`<git-common-dir>/qprotocol/` and `<git-common-dir>/info/exclude`). Each clone or linked worktree therefore has its own layer files, name mapping and proof records, and `qp uninstall` removes only the current worktree's layer and proof records. While another installed worktree shares the repository, its exclude patterns and hook setup remain in place; when the last installed worktree removes its layer, the qp exclude block is cleared and the previous `core.hooksPath` setup is restored.

## Auto-discovery and removal

`install_qp.py` writes the Q-PROTOKOL auto-discovery rule into the user configs of OpenCode (`~/.config/opencode/AGENTS.md`), Claude Code (`~/.claude/CLAUDE.md`), Cursor (`~/.cursor/rules/q-protocol-auto-discovery.mdc`), Google Antigravity (`~/.gemini/config/rules/q-protocol.md`) and Grok Build (`~/.grok/rules/q-protocol.md`) as an additive, idempotent marked block:

```text
<!-- qp:auto-discovery:begin -->
...
<!-- qp:auto-discovery:end -->
```

The rule tells the agent to read `QAGENTS.md` at the repository root before touching any file and to follow its session protocol, routing and verification rules alongside the repository's own `AGENTS.md`. The Cursor and Antigravity dedicated rule files carry a YAML frontmatter header (`alwaysApply: true`; Antigravity `trigger: always_on` and a description); the Grok Build rule is plain Markdown. A foreign file without the qp marker at a dedicated rule path is skipped instead of overwritten.

`install_qp.py --no-agent-rules` skips writing the rule, and `install_qp.py --rules-only` writes only the rule without building or installing `qp` or the family commands. To remove the rule, delete the marked block from the config files. Without the rule, the entry ritual in a repository is: run `qp verify`, then open `QAGENTS.md`.

The same installer also generates the family contract commands `/qdev`, `/qhpc` and `/qmath` from `qp/data/<family>/prompt.txt` for OpenCode (`~/.config/opencode/commands/<family>.md`), Claude Code (`~/.claude/commands/<family>.md`), Cursor (`~/.cursor/skills/<family>/SKILL.md`), Google Antigravity (`~/.gemini/config/skills/<family>/SKILL.md`) and Grok Build (`~/.grok/skills/<family>/SKILL.md`), with the checkout path and the current session working directory resolved at install time. OpenCode, Claude Code and Grok Build take the idea from `$ARGUMENTS`; Cursor and Antigravity take the user message after the command and guard against an empty idea. They are user-scope files with YAML frontmatter and the qp marker, rewritten when changed and skipped when foreign (no marker); `--no-agent-commands` skips them, and `qp prompt <family>` stays the pasteable fallback.

## Limits

- The layer is per clone or linked worktree and is not shared; other clones and collaborators do not get it. It is not repo memory, a team policy, a CI gate, a ledger or a guarantee.
- `git clean -fdx` / `-fdX` removes the ignored layer; restore it from the mirror with `qp restore`.
- `git commit --no-verify` bypasses the hook; bypassing is a local choice and is not recorded.
- If another tool overwrites `core.hooksPath`, `qp verify` fails; rerun `qp init <family>`.
- One memory core per layer: a different family is refused until the layer is removed.
- QMeasure is not compatible with QMath; QMath validates its own `QSTATE.md` rows.
- To change family, run `qp uninstall --force`, then `qp init <new family>`.
- `qp uninstall` does not remove a handoff contract that lacks the protocol marker; it reports it as kept.
- The hook blocks commits on a failed staged check, but it cannot prevent a local user from bypassing it or from deleting the layer.
- The proof records in `<gitdir>/qprotocol/proofs.json` are plain local files: anyone with a shell can edit them, and `git commit --no-verify` skips the hook. A proof certifies that a declared command exited 0 on a given index tree, not that the command proves the requirement; see the limits in [proof.md](proof.md).

## Uninstall and --force

`qp uninstall` removes only owned layer files of the current worktree: files with the protocol marker, mapped directories owned by the protocol (for QBench, JSON files declaring `QBench-1`), the per-worktree mapping, the proof records (`<gitdir>/qprotocol/proofs.json`) and the mirror. Foreign files and a handoff without its marker are kept and reported. Without `--force` the command requires a terminal confirmation (`[y/N]`); with no TTY it refuses and leaves the layer in place (exit 2). `--force` removes the layer without asking. When other installed worktrees still exist, shared exclude patterns and the shared hook setup stay; when the last layer leaves, the qp exclude block is cleared, `core.hooksPath` is restored to its previous local value or unset, and the shared qp hook/config files are removed. To change family in a worktree: `qp uninstall --force`, then `qp init <new family>`.

## Historical archive

`_archive/repo-mode/` is the historical archive of the earlier tracked repository mode (tracked `PROJECT.json`, `tools/checks` and `tools/hooks` skeletons); it is not installed or used by `qp` or by the local layer.
