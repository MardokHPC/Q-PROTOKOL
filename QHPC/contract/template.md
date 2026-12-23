# template.md — skeleton of `QHPChandoff.md`

Skeleton of `QHPChandoff.md`. When a better one comes out, replace this file: do not append
sections.

General rule: **every section must be able to make someone go wrong if it is missing.** If a section
has no consequences, do not write it — a short, true document beats a long, decorative one.

Typical length: 400-600 lines. Under 300 something is missing; over 900 it is prose.

---

```markdown
# QHPChandoff — `<project>`

> Project direction. Read it in full before touching anything. It contains: objective, decisions
> already taken (do not reopen them without reason), architecture, semantics, milestones with hours,
> criteria of "done", standards, risks. **It is updated**: when a decision changes, the section is
> corrected and §0 records what changed and why. This file is local: it lives in the working tree
> excluded by the Q layer, never tracked or published. Last update: <YYYY-MM-DD> (<what changed>).
```

## §0 — What changed from the initial idea

**The section that distinguishes a handoff from a filled-in template.** 3-5 corrections, each with
the reason and the consequence if it had not been made. An empty §0 means you did not look enough:
every handoff finds something to correct (an incumbent that already did the work, an unreachable
target, a double source of truth).

If it is the first handoff of a new project, this is also where the assumptions made in its place and
the things you do not know about the domain go.

**Adversarial review.** Reviewer: `<slug or name>`; date: `<YYYY-MM-DD>`; verdict:
`<(1) which existing tool makes the pitch false, (2) which technical statement is wrong or
unverified, (3) which section is decorative and could disappear>`. If no reviewer subagent was
available or installed, write `adversarial review not performed`.

## §1 — Context

Reference repos with absolute paths (structure and tone, not code), development machine with
toolchain and GPU, work in parallel (what not to touch), state of the folder. If the folder already
has code, **say it with the tag and the number of commits verified with git**.

## §2 — Product objective

Pitch in a blockquote (4-6 lines, concrete). Then:

- **§2.1 the real gap** — table `what you want → tool` with the incumbents, and one line on what your
  product is NOT. Here goes the incumbent that could dismantle you: declaring it yourself is worth
  more than hiding it.
- **who looks for it** — the concrete audience, not "developers".
- **portfolio note** — what the repo demonstrates (competence, method) and which number demonstrates it.

## §3 — Decisions already taken (binding)

Numbered list. Each with: the decision, the reason, and what would have had to be redone without it.
They must be things a new session could question and must not. 8-13 items.

## §4 — Planned architecture

Commentated folder tree (every file one line on what it contains), then the public API in a code block
with the essential comments. The split decisions (header-only vs TU, INTERFACE vs STATIC) go here with
their reason.

## §5 — The technical core

The part that wins or loses the project: algorithms, semantics, assumptions, formulas, invariants.
Numbered subsections. Here you also say **what is impossible to know** and why: the limits of
observability are part of the project, not footnotes.

## §6 — Verification strategy (non-negotiable)

How you prove it works: reference data, testable properties, fixtures, what runs without a GPU and
what does not, which numbers are committed artifacts, which exit codes are tested at the boundaries.
The principle of the suite: the part that requires hardware is small and declared; everything else
runs on a free runner.

## §7 — Milestones

Table: `# | milestone | hours | Done when`. It must produce **a total** and **a publishable MVP** with
its subtotal. Explicit progress rule: no milestone is closed with red tests or unmeasured numbers. At
least one milestone is a *gate*: if it fails, the project changes shape.

The first row is always **M0 — install the protocol** (~15 min). In the canonical flow `qp init
qhpc` is run before the contract prompt (after `git init -b main` and local identity on a new
project, or directly in an existing clone); it may already be done, and if it is not, the main
session runs the commands below after the user's explicit go. `<Q-PROTOKOL>` is the path to the
Q-PROTOKOL checkout. The engine `qp` is installed once per user/machine (`python
<Q-PROTOKOL>/install_qp.py`; check with `qp --version`); nothing from Q-PROTOKOL is copied into the
repository. `qp init` chains to any existing hooks setup (previous `core.hooksPath` or the default
hooks directory) and never disables it. The contract author writes only `QHPChandoff.md` and stops,
and after the user's explicit go the main session runs `qp verify` (and `qp init qhpc` only if the
layer is missing). `QSTATE.md` is not created by M0: it appears the day the first measured number
exists. M0 makes no commit of its own: the first normal project commit, when there is something to
commit, goes through the pre-commit hook. For an already-started or cloned repository skip
`git init` and the identity lines (the repository keeps its own identity) and run `qp init qhpc`
and `qp verify` only.

```bash
cd <folder>
qp --version                          # prerequisite; if missing: python <Q-PROTOKOL>/install_qp.py
git init -b main                       # only if the folder is not a git repository
git config user.name "<Name>"
git config user.email "<id>+<handle>@users.noreply.github.com>"
qp init qhpc
qp verify
```

Verification: `qp init qhpc` exits 0 and creates the local layer (`QAGENTS.md`, `QPROJECT.json`,
`QHANDOFF.md`, and `QVERSION` only when the project has no tracked `VERSION`); `qp verify` exits 0
and reports mapping coherent and layer files present, every layer path ignored by the anchored block
and neither tracked nor staged, the hook active (local `core.hooksPath` points to our hooks
directory with wrapper set and delegate recorded), and state consistent with `qp check`. No Q layer
file appears in `git ls-files`. If M0 does not pass, no code is written: it is the cost that avoids
redoing everything later.

## §8 — Quality standards

**Here go the values, not pointers.** A table with the source of every row:

| convention | value | source |
|---|---|---|
| repo language | English (code, README, docs, commits, tracked documents) | `<repo>/README.md:1` |
| contract language | English (`QHPChandoff.md` is local, never published) | `suite.md` |
| git author | `<Name> <<id>+<handle>@users.noreply.github.com>` | `<repo> — git log -1 --format="%an <%ae>"` |
| local layer | `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`, `QHPChandoff.md`, `QVERSION` when no tracked `VERSION`, `QSTATE.md` from the first measurement; excluded by the marked block in `<git-common-dir>/info/exclude`, never tracked | `qp status` / `suite.md` |
| warnings | `<-Wall -Wextra -Wpedantic -Werror>`; `.cu` without `-Wpedantic` | `<repo>/CMakeLists.txt:<line>` |
| CI | `<OS + CUDA versions>` | `<repo>/.github/workflows/ci.yml:<line>` |
| gate exit codes | `0/1/2` for `qp check` and `qp verify` | `<repo>/README.md:<line>` |

Rows you do not find in the files are not invented: write "not declared" and flag it in §0.

Then, in short prose: who owns these rules — `QAGENTS.md`, installed as a local layer file by
`qp init qhpc` and opened at the start of the session after `qp verify` (frameworks do not auto-read
it) — and the conflict resolution rule: the contract (`QHPChandoff.md`) wins on decisions,
`QSTATE.md` on numbers, `QAGENTS.md` on routing. The local Q layer is never tracked or published;
tracked project files never point to it.

**Agent definitions stay outside the repository.** Subagents live in the user scope of the
framework, never inside the project: in OpenCode, `~/.config/opencode/agents/<name>.md`. Whoever
clones the repository installs their own agents and may use another framework; the repository
contains no agent definitions.

### §8.1 — Project subagents

> **Note.** Before writing this contract, look at the subagents available in the user scope of the
> framework (OpenCode: `~/.config/opencode/agents/*.md`; another framework: its user-scope agents
> folder). Read their `name` and `description`; do not copy or install anything into the
> repository. Propose 2-5 subagents suited to this project. If fewer are available, list those and
> say why; if none is available, state it in §0. The table is a proposal: the contract proposes,
> the user installs. No agent file lives in the repository, and the table is not closed: if a
> subagent is needed later, a row is added.

| slug (invocable) | role | why this project | where it is installed (user scope: OpenCode `~/.config/opencode/agents/<slug>.md`) |
|---|---|---|---|
| `<slug>` | `<role>` | `<reason>` | `~/.config/opencode/agents/<slug>.md` |

**Invocable:** `<slug>`, `<slug>`.

At least one proposed subagent can perform the adversarial review (`reviewer`, `Reality Checker` or
an available equivalent). A public catalog (for example Agency Agents or another) may be cited only
as an optional example, never as a dependency and never with an app, corpus index or local path.

## §9 — Risks and mitigations

Table `risk | probability | mitigation`. The probabilities must be honest: if the risk that kills the
project is "high", write it. A risk closed during a spike stays in the table with "closed" and the
number that closed it.

## §10 — What NOT to do

List of concrete prohibitions, each with the reason in one line. They are the things a new session,
full of good will, would do to "improve" the project and instead ruins it (scope creep, rewrites,
dependencies, premature optimizations, PRs).

## §11 — Startup prompt for the new session

Copyable block with: **M0 as the first step only if the local layer is absent** — the exact
commands of §7 (in `<folder>`: `qp --version` (installed once per user:
`python <Q-PROTOKOL>/install_qp.py`), `git init -b main` if needed, local `user.name` and noreply
`user.email` with the §8 values, `qp init qhpc`, `qp verify` must exit 0; existing repository:
`qp init qhpc` and `qp verify` only; in the canonical flow `qp init qhpc` may already be done
before the contract prompt). Then the **entry ritual** — run `qp verify` and open `QAGENTS.md`
(agent frameworks do not auto-read it) — and read `QHPChandoff.md` in full, the first action
(usually the spike), the stop criterion, the constraints in one line and the repos not to touch.
After the user's explicit go the main session runs `qp verify` (and `qp init qhpc` only if the
layer is missing). State that M0 makes no protocol commit: the first normal project commit, when
there is something to commit, runs through the pre-commit hook (`qp check --staged`). Whoever
pastes that block must be able to start without opening other files.

```text
Work in <folder> on <project>.
If the local layer is missing: cd <folder>; if the folder is not a git repository run `git init -b main` and set local
`git config user.name "<Name>"` and `git config user.email "<id>+<handle>@users.noreply.github.com>"`; then run
`qp init qhpc` and `qp verify` (must exit 0). An existing repository runs only `qp init qhpc` and `qp verify`,
without reinitializing it or changing its identity. M0 makes no commit of its own.
At every session start run `qp verify`; open `QAGENTS.md` and read `QHPChandoff.md` in full.
First action: <first action, usually the spike>. Stop when: <stop criterion>.
Constraints: <one line>. Do not touch: <repos not to touch>. Never track Q layer files; no PRs; commits are normal project commits through the hook, never a protocol commit.
```

## §12 — Relation to the suite

State verified with git (tags and CMake targets of the repos involved), what each one offers, and the
rule: no dependency in the library. If there is no relation, say so in one line instead of inventing
one.

## §13 — Current state

Checklist: what is decided (ticked), what is not done yet (empty), and the most important line —
whether the project has code or is only a document. This block is updated together with the document:
it is not a photo of day zero, it is the state of now.

## Criteria block (machine-read)

The contract ends with exactly one `qp-criteria` fenced JSON block, after the last section. Replace
the example commands and paths with the project's real ones and keep only the schema keys. `qp prove`
runs the criteria in order and records a proof bound to the index tree; `qp check --staged` (the
pre-commit hook) blocks a commit without a fresh green proof for every criterion or with a staged
path outside `scope`. Schema, state formula and limits: `<Q-PROTOKOL>/docs/proof.md`.

```qp-criteria
{
  "version": 1,
  "scope": ["src/", "include/", "tests/", "CMakeLists.txt"],
  "criteria": [
    {"id": "build", "cmd": ["cmake", "--build", "build"], "timeout_s": 600},
    {"id": "tests", "cmd": ["ctest", "--test-dir", "build", "--output-on-failure"], "timeout_s": 600}
  ]
}
```
