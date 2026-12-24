# Q-PROTOKOL

Q-PROTOKOL is a local work protocol for repositories where coding agents commit: a written contract before code, a commit gate at commit time, and a private layer that never enters git.

> **No proof, no commit.**

## Quickstart

```bash
git clone https://github.com/MardokHPC/Q-PROTOKOL.git && cd Q-PROTOKOL && python install_qp.py
cd <your-repo>
qp init qdev
qp verify
```

`install_qp.py` writes the `qp` and `qp.cmd` launchers to `~/.local/bin` (or `--bin-dir`); add that folder to your `PATH`. For a new project run `git init -b main` and set the local git identity first. In a terminal, `qp init` without a family opens the family menu. Once the contract declares a `qp-criteria` block, `qp prove` runs the declared criteria and records the proof the gate requires before the commit (see the demo below).

**Chat example:**

```text
You:   Install Q-PROTOKOL in this repo and start: <idea>
Agent: reads QAGENTS.md, writes the family contract, and stops for your go
You:   go
Agent: runs qp verify, opens QAGENTS.md, runs qp prove, then commits through the pre-commit hook
```

**Families:** [QDev](QDev/README.md) (`qdev`, software) · [QHPC](QHPC/README.md) (`qhpc`, GPU/HPC) · [QMath](QMath/README.md) (`qmath`, mathematical research). Commands and options: [docs/commands.md](docs/commands.md). Layer model: [docs/local-layer.md](docs/local-layer.md).

## What it is / What it is not

| What it is | What it is not |
|---|---|
| A local work protocol for repositories maintained with coding agents | A task tracker or an agent wrapper |
| A written contract before code, authored by the family's contract author | A replacement for `pre-commit` or your test runner |
| A local layer in ignored Q-prefixed files, private to one clone or linked worktree | A shared configuration for collaborators |
| A chained pre-commit hook running `qp check --staged` | A guarantee that every agent follows the protocol |
| Checks for the declared state that report failures with non-zero exit codes | A record of commits or decisions; `git commit --no-verify` is a local choice and is not recorded |

Q-PROTOKOL is model- and agent-agnostic: local markdown and JSON files, a stdlib-only `qp` CLI, and a git `pre-commit` hook. Any agent that can read `QAGENTS.md` and run `git commit` plays by the same rules. It installs alongside `pre-commit`, not in its place: install `pre-commit` before `qp init` and Q-PROTOKOL chains onto the existing hook. There is no MCP server, no account, no API key, and no wrapper around your agent or CLI; the layer is ignored by git, `qp` is a Python 3.8+ standard-library CLI, and the checks use no network.

## Lifecycle

<img src="assets/hero/lifecycle.gif" width="880" alt="Animated lifecycle flow: qp init (qdev | qhpc | qmath) → qp verify → qp check --staged; violation blocks the commit, fix and retry; ok runs git commit through the pre-commit hook, then next change or handoff, loop back to check.">

*The lifecycle: `qp init` → `qp verify` → `qp check --staged` → commit or blocked, on loop.*

When the contract declares a `qp-criteria` block, `qp prove` records the proof the gate requires before a commit (see the demo below).

<img src="assets/hero/hero.gif" width="880" alt="Terminal recording of qp init, qp verify and git status in a temporary repository, showing the Q-prefixed protocol files staying out of git.">

*Recorded in a temporary repository: `qp init qdev` creates the ignored local layer, `qp verify` passes every check, and `git status --short` stays empty — clean, no `Q*` files tracked.*

## The local layer

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/local-layer-dark.svg">
  <img src="assets/diagrams/local-layer-light.svg" width="880" alt="Repository working tree with tracked project files and a dashed, ignored local layer of Q-prefixed files; index and commit contain no Q files; info/exclude ignores the layer; hooks run the delegate then qp check --staged before commit; a mirror restores the layer; three family cards QDev, QHPC and QMath.">
</picture>

Tracked project files live in the repository, while the Q-prefixed protocol files form the local layer, ignored through `<git-common-dir>/info/exclude`; the index and every commit contain no Q files. The `pre-commit` wrapper in `<git-common-dir>/qprotocol/hooks` runs the recorded delegate first and then `qp check --staged` before a commit; the other 15 wrappers run only the delegate. A mirror in `<gitdir>/qprotocol/layer/` is what `qp restore` uses. QDev, QHPC and QMath are three separate families, each with its own memory core, contract author and contract file.

## The commit gate

<img src="assets/hero/gate.gif" width="880" alt="Terminal recording of a git commit blocked by the pre-commit hook running qp check --staged, then passing after the declared state is fixed.">

*The gate bites: `git add -f QAGENTS.md` trips `qp check --staged` and the pre-commit hook blocks the commit (`FAIL layer path tracked`); after `git reset -q QAGENTS.md` and staging only `app.py`, the commit passes.*

## Demo: criteria, proof and scope

Run this in an empty folder with a git identity configured. It creates a tiny project whose contract declares the `unit` criterion and a two-file scope; the pre-commit hook blocks the first commit for a missing proof, `qp prove` records the proof, and the same commit then passes. The last commit stages a file outside the declared scope and is blocked.

````bash
git init -b main qp-demo && cd qp-demo
qp init qdev
cat > QDEVhandoff.md <<'EOF'
# QDEV handoff — demo

```qp-criteria
{
  "version": 1,
  "scope": ["app.py", "test_app.py"],
  "criteria": [
    {"id": "unit", "cmd": ["python", "-m", "unittest", "-q"], "timeout_s": 60}
  ]
}
```
EOF
cat > app.py <<'EOF'
def add(a, b):
    return a + b
EOF
cat > test_app.py <<'EOF'
import unittest

from app import add


class AddTest(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
EOF
git add app.py test_app.py
git commit -m "Add add()"        # blocked: no proof yet
qp prove                         # runs unit and records the proof
git commit -m "Add add()"        # passes
echo note > notes.txt
git add notes.txt
git commit -m "Add notes"        # blocked: out of scope
````

Observed output (paths, commit hash and full core lines trimmed):

```text
$ git commit -m "Add add()"
pre-commit: qp check --staged failed; commit blocked (bypass knowingly with: git commit --no-verify).
...
OK scope: 2/2 inside
FAIL no fresh proof for criterion unit (no proof recorded; run: qp prove)

$ qp prove
OK unit: exit 0 (0.1s)
qp prove: 1/1 criteria green, state 7ab65c5436d8

$ git commit -m "Add add()"
...
OK scope: 2/2 inside
OK criterion unit: exit 0
OK criteria: 1/1 green (proof 7ab65c5436d8)
[main (root-commit) <sha>] Add add()
 2 files changed, 10 insertions(+)
 create mode 100644 app.py
 create mode 100644 test_app.py

$ echo note > notes.txt && git add notes.txt && git commit -m "Add notes"
pre-commit: qp check --staged failed; commit blocked (bypass knowingly with: git commit --no-verify).
...
FAIL out of scope notes.txt
FAIL scope: 0/1 inside
FAIL no fresh proof for criterion unit (stale proof: index tree changed; run: qp prove)
```

`python -m unittest` leaves an untracked `__pycache__/` directory in the demo repository; it is outside the declared `scope` and harmless: it does not change the gate result.

The `qp-criteria` schema, state hash and limits are in [docs/proof.md](docs/proof.md).

## Why it exists

| Agent failure mode | What Q-PROTOKOL adds |
|---|---|
| Skips verification and reports success | `qp verify` and `qp check` validate the installation and the declared state; failures return a non-zero exit code |
| Declares done without running anything, or edits outside what was agreed | The contract's `qp-criteria` block declares `criteria` and `scope`; `qp prove` records a proof bound to the index tree; `qp check --staged` blocks a missing or stale proof, a red criterion, or a staged path outside `scope` |
| Starts coding with no contract | `qp prompt <family>` gives the contract author prompt; the contract is written before code and the gate reads its `qp-criteria` block at every commit |
| No local gate at commit time | A chained pre-commit hook runs `qp check --staged` and blocks a violating commit |
| Protocol files end up in a commit | The layer is ignored through `<git-common-dir>/info/exclude`; the check reports any tracked or staged layer path |

## Proof

```bash
python tests/qp_selftest.py    # exit 0 = every check passes; exit 1 = failure; about 4–5 minutes on Windows
```

CI runs the same command on Linux, Windows and macOS, plus the declared minimum Python 3.8 on Ubuntu: `.github/workflows/selftest.yml`.

`qp check` and `qp verify` exit `0` when consistent, `1` on a violation or a broken setup, and `2` on a configuration error or a missing or unreadable layer mapping. After `git clean -fdx` the mapping still exists while the layer files are gone, so `qp verify` exits `1` and `qp restore` copies the files back from the mirror. `qp status` exits `0` when the layer mapping is present and `2` when absent or unreadable. The checks validate declarations, ignore/hook integrity and the declared state; they never run your tests or benchmarks. Only `qp prove` runs the commands declared in the contract's `qp-criteria` block and records the outcome as a proof ([docs/proof.md](docs/proof.md)).

## Families and extensions

Families: [QDev](QDev/README.md) (`qdev`, software), [QHPC](QHPC/README.md) (`qhpc`, GPU/HPC), [QMath](QMath/README.md) (`qmath`, mathematical research). Pick one family per repository; one memory core per layer.

Installed only after a core exists, on request with `qp add qdebug|qmeasure|qbench [--dry-run]`:

| Extension | Role | Local files | Compatible cores |
|---|---|---|---|
| [QDebug](QDebug/README.md) | defect cycle | `QBUGS.md` | QDev, QHPC, QMath |
| [QMeasure](QMeasure/README.md) | measurement provenance | `QMEASURE.json` | QDev, QHPC (not QMath) |
| [QBench](QBench/README.md) | local benchmark declaration and coherence check | `Qbench/qbench.json`, `Qbench/<id>/` | QDev, QHPC, QMath |

`qp` enforces compatibility; QMeasure is refused on QMath because QMath validates its own `QSTATE.md` rows. Every installed extension check runs in `qp check`.

## Auto-discovery and manual entry

`install_qp.py` adds an additive, idempotent rule to the user configs of OpenCode (`~/.config/opencode/AGENTS.md`), Claude Code (`~/.claude/CLAUDE.md`), Cursor (`~/.cursor/rules/q-protocol-auto-discovery.mdc`), Google Antigravity (`~/.gemini/config/rules/q-protocol.md`, `trigger: always_on`) and Grok Build (`~/.grok/rules/q-protocol.md`): if `QAGENTS.md` exists at the repository root, the agent reads it before touching a file. `--no-agent-rules` skips the write; delete the marked block (or the dedicated rule file) to remove it. Without the rule the entry ritual is: run `qp verify`, then open `QAGENTS.md`.

## Notes

- **Inside your project:** `qp init qdev` creates the layer; `qp prompt qdev` prints the contract prompt as a fallback; with the family commands installed (user scope, OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build), type `/qdev <2-3 sentences: the idea, or the state of an existing repository>` in your agent. The contract author writes the family contract and stops; after your go the main session runs `qp verify`, opens `QAGENTS.md`, runs `qp prove`, and commits through the pre-commit hook.
- **Commit gate:** the `pre-commit` wrapper runs the recorded delegate hook first and then `qp check --staged`; the other 15 wrappers run only the delegate ([docs/local-layer.md](docs/local-layer.md)). When the contract has no `qp-criteria` block, `qp check --staged` keeps the v0.1 behaviour and prints `WARN no criteria declared`; no proof is required.
- **Windows:** `install_qp.py` writes both `qp` (POSIX shell launcher, usable from Git Bash) and `qp.cmd` (for cmd and PowerShell) to `~/.local/bin` (or `--bin-dir`); add that folder to your `PATH`.
- **Auto-discovery details:** `install_qp.py` writes the rule by default to the OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build user configs as a marked block (`<!-- qp:auto-discovery:begin -->` ... `<!-- qp:auto-discovery:end -->`), or as a dedicated marked rule file for Cursor, Antigravity and Grok Build. `--no-agent-rules` skips it; `--rules-only` applies only the rule; to remove it, delete the marked block or the dedicated rule file. Grok Build's Agents Window does not read rule files: paste the rule body into Customize → Rules ([docs/commands.md](docs/commands.md)).
- **Family commands:** the same install writes `/qdev`, `/qhpc` and `/qmath` (user scope, OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build) so you can type `/<family> <2-3 sentences>` in the project folder instead of pasting the prompt; `--no-agent-commands` skips them, and `qp prompt <family>` remains the fallback. Grok Build skills load from `~/.agents/skills/` rather than `~/.grok/skills/`.
- **Other installers:** `uv tool install .` and `pipx install .` are expected to work from this checkout but were not tested; they may need network access for the build backend. "No network" applies to `install_qp.py` and the checks.
- **Things to keep in mind:** the layer lives per clone or linked worktree and is not shared with collaborators. `git clean -fdx` and `git clean -fdX` remove ignored files, layer included; run `qp restore` to copy them back from the mirror. `git commit --no-verify` bypasses the hook; bypassing is a local choice and is not recorded. If another tool overwrites `core.hooksPath`, `qp verify` reports it; rerun `qp init <family>` to re-chain the hook. One core per layer: to switch families run `qp uninstall --force`, then `qp init <new family>`. `qp uninstall` keeps a handoff contract that lacks the protocol marker.

## Requirements, license and docs

Python 3.8+ standard library and git; no network and no third-party dependencies; the checks never run your tests or benchmarks — only `qp prove` runs the commands declared in the contract's `qp-criteria` block ([docs/proof.md](docs/proof.md)). License: MIT ([LICENSE](LICENSE)).

Docs map: [Commands](docs/commands.md) and [Local layer model](docs/local-layer.md); family landings [QDev](QDev/README.md), [QHPC](QHPC/README.md), [QMath](QMath/README.md); extensions [QDebug](QDebug/README.md), [QMeasure](QMeasure/README.md), [QBench](QBench/README.md).

<img src="assets/badges/python-3-8-plus.svg" alt="Python 3.8+"> <img src="assets/badges/dependencies-0.svg" alt="dependencies 0"> <img src="assets/badges/no-network-in-checks.svg" alt="no network in checks"> <img src="assets/badges/mit.svg" alt="MIT"> <img src="assets/badges/version-0-2-0.svg" alt="version 0.2.0">
