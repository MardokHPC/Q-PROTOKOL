# QHPC

## Who it is for / when not

For GPU / HPC software repositories maintained with AI agents: one memory core (QHPC), a written contract before code, and a local working layer with a commit gate. The layer is private to one clone or worktree, is excluded from git, and is not repo memory or a guarantee for collaborators.
When not: general software repositories use [QDev](../QDev/README.md); mathematical and theoretical research repositories use [QMath](../QMath/README.md).

## Start here

`qp` is installed once per user or machine from a Q-PROTOKOL checkout (`python install_qp.py`; check with `qp --version`). For a new project, run `git init -b main` and set the local git identity first; on an existing clone go straight to `qp init`.

In the project clone:

```bash
qp init qhpc
```

In a terminal, `qp init` with no family shows the menu for the three families and then for the compatible sub-protocols (`q` installs all compatible); `qp init qhpc` skips the menu.

`qp init` writes only the local, ignored Q layer and its hook; it touches no tracked file and makes no commit. Existing hooks and an existing `core.hooksPath` are chained, not disabled: the hooks directory in `<git-common-dir>/qprotocol/hooks` is set by absolute local `core.hooksPath`, proxies the standard hooks to what Git would run without qp, and runs `qp check --staged` after the delegate `pre-commit` succeeds.

Then, in the project folder, type this command in your agent (OpenCode, Claude Code, Cursor, Google Antigravity or Grok Build; installed once by `install_qp.py`):

```text
/qhpc <2-3 sentences: the idea, or the state of an existing repository>
```

`qp prompt qhpc` prints the full prompt; paste it into your agent when the command is not installed:

```text
Read the QHPC family spec at <Q-PROTOKOL>/QHPC/contract/contract.md (read-only; ask me for its
path if you cannot find it) and follow its method for this project (folder: <folder>): <2-3 sentences:
the idea, or the state of an existing repository>. Write ONLY QHPChandoff.md in the project folder
(no git writes, no commit, no code); stop and report in <=10 lines the contract path and the 2-3
heaviest decisions, then wait for my explicit go.

The contract ends with exactly one fenced `qp-criteria` block (JSON, schema version 1) declaring
the criteria commands and the path scope of the commit gate. After my go, the main session (not the
contract author) runs `qp verify`, opens QAGENTS.md and runs `qp prove` before a normal project
commit. If qp verify reports a missing layer, run `qp init qhpc` first. The pre-commit hook runs
`qp check --staged` and blocks a criterion without a fresh green proof or a staged file outside
scope. The local layer is ignored through the git exclude block: never force-add Q-prefixed protocol
files to git.
```

## What comes back

`QHPChandoff.md` (the QHPC family handoff) and its report of at most 10 lines with the contract path and the 2-3 heaviest decisions. The local Q layer created by `qp init qhpc` (`QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`, plus `QVERSION` only when the project has no tracked `VERSION`; never tracked) is already in the clone; `QSTATE.md` is not created by init and appears with the first measured number. After your go the main session runs `qp verify`; commits are normal project commits when there is something to commit, never a protocol commit.

## Entry ritual

`QAGENTS.md` is local and is not auto-read by frameworks unless the global Q-PROTOKOL auto-discovery rule is installed: `install_qp.py` adds it to the OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build user configs (`--no-agent-rules` skips it). Without that rule the entry ritual is: run `qp verify`, then open `QAGENTS.md`.

## Existing repository

`qp init qhpc` is local: it does not touch tracked files, rewrite history or rename project files. If the clone carries a tracked legacy protocol installation from an earlier phase, `qp init` stops with a message; there is no automatic adoption. `--dry-run` lists what would be created.

## Extensions after the core

Install after `qp init qhpc`, on request; `qp` enforces compatibility and `--dry-run` shows without writing:

- [QDebug](../QDebug/README.md) -- defect cycle with the local registry `QBUGS.md`: `qp add qdebug`
- [QMeasure](../QMeasure/README.md) -- measurement provenance for `QSTATE.md` rows, with `QMEASURE.json`: `qp add qmeasure`
- [QBench](../QBench/README.md) -- local benchmark declaration and coherence check under `Qbench/`: `qp add qbench`

QHPC supports all three extensions.

## Manual commands

```bash
qp check                  # validate the local state on the working tree
qp check --staged         # what the pre-commit hook runs (declarations local, project facts from the index)
qp verify                 # check layer, ignore, hook and state coherence
qp prove                  # run the declared qp-criteria commands and record the proof tied to the index tree
qp report                 # read-only report: staged diff, scope, criteria status and proof freshness
qp status                 # read-only summary; exit 0 present, 2 absent
qp uninstall [--force]    # remove this worktree's layer (confirmation; --force without a TTY)
qp restore                # restore this worktree's layer from its mirror after git clean or deletion
qp prompt qhpc            # print the contract prompt
```

The contract ends with one `qp-criteria` block declaring the criteria (`id`, `cmd` as an argv array,
optional `timeout_s`) and the `scope` glob patterns of the commit gate. `qp prove` runs the criteria
and records the proof tied to the index tree; `qp check --staged` (the pre-commit hook) blocks a
staged path outside `scope` or a criterion without a fresh green proof. Schema and limits:
[proof.md](../docs/proof.md).

The hook lives in `<git-common-dir>/qprotocol/hooks` with an absolute local `core.hooksPath`; if another tool overwrites that configuration, `qp verify` reports the failure and rerunning `qp init qhpc` re-chains. `git clean -fdx` / `-fdX` deletes ignored files, including the layer; `qp restore` brings it back from the mirror in `<gitdir>/qprotocol/layer/`. `qp uninstall` removes only this worktree's layer, leaves shared ignore and hook entries while another installed worktree exists, and restores the previous hooks setup when the last layer leaves.

Docs: [Local layer](../docs/local-layer.md) and [Commands](../docs/commands.md).

To change family, remove this worktree's layer with `qp uninstall --force`, then run `qp init <new family>`.
