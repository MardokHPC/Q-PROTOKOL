# Q-PROTOKOL

Q-PROTOKOL is a local work protocol for coding agents: a written contract before code, a commit gate at commit time, and a private layer that never enters git. For developers working on repositories with coding agents.

> **Your agent is a smooth-talking corpo liar. Arm your Git to shoot down the BS. No proof, no commit.**

<img src="assets/badges/python-3-8-plus.svg" alt="Python 3.8+"> <img src="assets/badges/dependencies-0.svg" alt="dependencies 0"> <img src="assets/badges/no-network-in-checks.svg" alt="no network in checks"> <img src="assets/badges/mit.svg" alt="MIT"> <img src="assets/badges/version-0-1-0.svg" alt="version 0.1.0">

<img src="assets/hero/hero.gif" width="880" alt="Terminal recording of qp init, qp verify and git status in a temporary repository, showing the Q-prefixed protocol files staying out of git.">

*Recorded in a temporary repository: `qp init qdev` creates the ignored local layer, `qp verify` passes every check, and `git status --short` stays empty — clean, no `Q*` files tracked.*

## Lifecycle

<img src="assets/hero/lifecycle.gif" width="880" alt="Animated lifecycle flow: qp init (qdev | qhpc | qmath) → qp verify → qp check --staged; violation blocks the commit, fix and retry; ok runs git commit through the pre-commit hook, then next change or handoff, loop back to check.">

*The lifecycle: `qp init` → `qp verify` → `qp check --staged` → commit or blocked, on loop.*

## What it is / What it is not

| What it is | What it is not |
|---|---|
| A local work protocol for repositories maintained with coding agents | Repo memory |
| A written contract before code, authored by the family's contract author | A team policy |
| A local layer in ignored Q-prefixed files, private to one clone or linked worktree | A CI gate |
| A chained pre-commit hook running `qp check --staged` | A ledger or receipts of commits and decisions |
| Verification commands for the declared state | A multi-user guarantee |
| A tool that reports honest failures instead of narrating success | Non-bypassable: `git commit --no-verify` is a local choice |

## Bring your own swarm

*Zero lock-in, zero agent wrappers.*

Let's get one thing straight: Q-PROTOKOL isn't another bloated agent framework trying to cage you into its own ecosystem. There's no bundled LLM wrapper, no proprietary orchestration engine, and no leash telling you which model to run.

It's a pure, model-agnostic protocol layer — local markdown and json files, a stdlib-only `qp` CLI, and a cold-blooded Git `pre-commit` hook. Because it lives beside your execution stack instead of inside it, it breaks nothing in whatever agentic rig you're already running.

Most tools make you chain yourself to them and rewire your agents around them: an MCP server to run, an account and an API key to hand over, a wrapper around your CLI, a say in which model, agent or CLI you use. Q-PROTOKOL asks for none of it — no MCP server, no account, no API key, no wrapper, no requirement on your model, agent or CLI. It is not a memory or task manager, and it does not replace the `pre-commit` framework or your agent's memory: it is the local contract written before code and the deterministic gate that at commit time checks that the declared state still holds. It coexists with task tools and with `pre-commit` (install `pre-commit` before `qp init`). The layer is ignored by git, `qp` is a Python 3.8+ stdlib CLI, no network, MIT.

- **Bring your own swarm:** Whether you're running specialized personas from other repos, chaining multi-agent pipelines, or wiring up rogue bash scripts in the dark, any agent that can read `QAGENTS.md` and run `git commit` plays by the exact same rules.
- **Stack-agnostic execution:** OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build get auto-discovery out of the box from `install_qp.py` (plus the `/qdev`, `/qhpc`, `/qmath` commands) — and everything else in your stack works just by pointing it at `QAGENTS.md` and `qp verify`. The rule is optional and user-scope: `--no-agent-rules` skips it, deleting the marked block or the dedicated rule file removes it, and without it you enter with `qp verify` and open `QAGENTS.md`. Swap models, swap orchestrators, burn your whole agent setup to the ground and rebuild it; the protocol doesn't flinch.
- **Optional handoff:** A family handoff (`QDEVhandoff.md`, `QHPChandoff.md`, `QMATHhandoff.md`) can be written before code, left out entirely (`qp verify` does not require it, and `qp status` reports it present or missing), or requested on an existing repository just to outline the next phase of the work. If a handoff already exists, the contract author updates it instead of rewriting it from scratch.
- **Hard separation of concerns:** Your agents do the thinking, planning, and bleeding in the working tree. Q-PROTOKOL sits silently at the Git border with a loaded gun, making sure nothing crosses into a commit unless `qp check --staged` actually passes. Pull `--no-verify` yourself and it's your hand on the trigger — nobody logs it.

## Why it exists

| Agent failure mode | What Q-PROTOKOL adds |
|---|---|
| Skips verification and reports success | `qp verify` and `qp check` validate the installation and the declared state; failures return a non-zero exit code |
| Starts coding with no contract | `qp prompt <family>` gives the contract author prompt; the contract is written before code and checked after your go |
| No local gate at commit time | A chained pre-commit hook runs `qp check --staged` and blocks a violating commit |
| Protocol files end up in a commit | The layer is ignored through `<git-common-dir>/info/exclude`; the check reports any tracked or staged layer path |

## The local layer

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/local-layer-dark.svg">
  <img src="assets/diagrams/local-layer-light.svg" width="880" alt="Repository working tree with tracked project files and a dashed, ignored local layer of Q-prefixed files; index and commit contain no Q files; info/exclude ignores the layer; hooks run the delegate then qp check --staged before commit; a mirror restores the layer; three family cards QDev, QHPC and QMath.">
</picture>

Tracked project files live in the repository, while the Q-prefixed protocol files form the local layer, ignored through `<git-common-dir>/info/exclude`; the index and every commit contain no Q files.
Hooks in `<git-common-dir>/qprotocol/hooks` run the recorded delegate first and then `qp check --staged` before a commit, and a mirror in `<gitdir>/qprotocol/layer/` is what `qp restore` uses.
QDev, QHPC and QMath are three separate families, each with its own memory core, contract author and contract file.

## The commit gate

<img src="assets/hero/gate.gif" width="880" alt="Terminal recording of a git commit blocked by the pre-commit hook running qp check --staged, then passing after the declared state is fixed.">

*The gate bites: `git add -f QAGENTS.md` trips `qp check --staged` and the pre-commit hook blocks the commit (`FAIL layer path tracked`); after `git reset -q QAGENTS.md` and staging only `app.py`, the commit passes.*

## Proof

```bash
python tests/qp_selftest.py    # exit 0 = every check passes; exit 1 = failure; about 2 minutes on Windows
```

CI runs the same command on Linux, Windows and macOS, plus the declared minimum Python 3.8 on Ubuntu: `.github/workflows/selftest.yml`.

`qp check` and `qp verify` exit `0` when consistent, `1` on a violation, and `2` on a configuration error or a missing layer. `qp status` exits `0` when the layer is present and `2` when absent. The checks validate declarations, ignore/hook integrity and the declared state; they never run your tests or benchmarks.

## The doors

| Type of repository | Family: core + contract author | Q contract file | Start here |
|---|---|---|---|
| general software | QDev: QBoy + MrNavigator | `QDEVhandoff.md` | [QDev/README.md](QDev/README.md) |
| GPU / HPC software | QHPC: QMan + MrContract | `QHPChandoff.md` | [QHPC/README.md](QHPC/README.md) |
| mathematical and theoretical research | QMath: Qdinger + OpenAimer | `QMATHhandoff.md` | [QMath/README.md](QMath/README.md) |

Each family README is its front door: install `qp`, run `qp init <family>` in the clone, then type `/qdev`, `/qhpc` or `/qmath` with 2-3 sentences in your agent (the installer writes the user-scope commands), or paste the prompt printed by `qp prompt <family>`. Pick one family per repository; one memory core per layer. More families to come.

## Extensions after the core

Installed only after a core exists, on request with `qp add qdebug|qmeasure|qbench [--dry-run]`:

| Extension | Role | Local files | Compatible cores |
|---|---|---|---|
| [QDebug](QDebug/README.md) | defect cycle | `QBUGS.md` | QDev, QHPC, QMath |
| [QMeasure](QMeasure/README.md) | measurement provenance | `QMEASURE.json` | QDev, QHPC (not QMath) |
| [QBench](QBench/README.md) | local benchmark declaration and coherence check | `Qbench/qbench.json`, `Qbench/<id>/` | QDev, QHPC, QMath |

`qp` enforces compatibility; QMeasure is refused on QMath because Qdinger validates its own `QSTATE.md` rows. Every installed extension check runs in `qp check`.

## Auto-discovery and manual entry

`install_qp.py` adds an additive, idempotent rule to the user configs of OpenCode (`~/.config/opencode/AGENTS.md`), Claude Code (`~/.claude/CLAUDE.md`), Cursor (`~/.cursor/rules/q-protocol-auto-discovery.mdc`), Google Antigravity (`~/.gemini/config/rules/q-protocol.md`, `trigger: always_on`) and Grok Build (`~/.grok/rules/q-protocol.md`): if `QAGENTS.md` exists at the repository root, the agent reads it before touching a file. `--no-agent-rules` skips the write; delete the marked block (or the dedicated rule file) to remove it. Without the rule the entry ritual is: run `qp verify`, then open `QAGENTS.md`.

## Quickstart

```bash
git clone https://github.com/MardokHPC/Q-PROTOKOL.git
cd Q-PROTOKOL
python install_qp.py
qp --version
```

Then, inside your project's git repository (for a new project: `git init -b main`, then set the local git identity with `git config user.name` and `git config user.email`):

```bash
qp init qdev            # or omit the family in a terminal for the interactive menu
qp prompt qdev          # fallback: paste the printed prompt into your agent
# with the family commands installed, type in your agent in this project folder:
#   /qdev <2-3 sentences: the idea, or the state of an existing repository>
# after your go:
qp verify
```

The contract author writes the family contract and stops. After your go the main session runs `qp verify`, opens `QAGENTS.md`, and commits are normal project commits made through the pre-commit hook.

- **Windows:** the launcher is written to `~/.local/bin` as `qp.cmd`; add that folder to your `PATH`.
- **Auto-discovery:** `install_qp.py` writes the rule by default to the OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build user configs as a marked block (`<!-- qp:auto-discovery:begin -->` ... `<!-- qp:auto-discovery:end -->`), or as a dedicated marked rule file for Cursor, Antigravity and Grok Build. `--no-agent-rules` skips it; `--rules-only` applies only the rule; to remove it, delete the marked block or the dedicated rule file.
- **Family commands:** the same install writes `/qdev`, `/qhpc` and `/qmath` (user scope, OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build) so you can type `/<family> <2-3 sentences>` in the project folder instead of pasting the prompt; `--no-agent-commands` skips them, and `qp prompt <family>` remains the fallback.
- **Other installers:** `uv tool install .` and `pipx install .` work from this checkout, but may need network access for the build backend. "No network" applies to `install_qp.py` and the checks.

## Things to keep in mind

- This is your rig, not a shared mainframe. The layer lives per clone or linked worktree. Nobody else sees it, and your collaborators won't magically inherit your discipline.
- `git clean -fdx` and `git clean -fdX` will zero out your ignored files, layer included. A backup mirror sits in `<gitdir>/qprotocol/layer/` — run `qp restore` to drag your files back from the dead.
- `--no-verify` is always on the table. I put a gun in your hand, you pull the trigger. If you bypass the hook, it's your mess and nobody logs it.
- Another tool hijacks `core.hooksPath`? `qp verify` calls it out. Run `qp init <family>` again to re-chain the hook and take back control.
- One core per layer, period. Try to install a second family on top and `qp init` will slam the door until you wipe the first one.
- QMeasure doesn't touch QMath. Qdinger already polices its own `QSTATE.md` rows—no redundant middlemen.
- Want to switch families? Burn the old one down first. Run `qp uninstall --force`, then `qp init <new family>`.
- `qp uninstall` won't touch a handoff contract without the protocol marker. If I didn't stamp it, I'm not killing it.
- The self-test drags on for ~2 minutes on Windows. Grab a drink while it runs.

## Requirements, license and docs

Python 3.8+ standard library and git; no network and no third-party dependencies; the checks never run your tests or benchmarks. License: MIT ([LICENSE](LICENSE)).

Docs map: [Local layer model](docs/local-layer.md) and [Commands](docs/commands.md); family landings [QDev](QDev/README.md), [QHPC](QHPC/README.md), [QMath](QMath/README.md); extensions [QDebug](QDebug/README.md), [QMeasure](QMeasure/README.md), [QBench](QBench/README.md).
