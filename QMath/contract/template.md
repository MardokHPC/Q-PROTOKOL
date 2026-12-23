# template.md — skeleton of `QMATHhandoff.md` for QMath

Structure of the initial contract of a mathematical or theoretical research project, aligned with
QMath-1. QMath writes one `QMATHhandoff.md` per project; this file is the skeleton it follows.
When a better one comes out, replace this file: do not append sections.

General rule: **every section must be able to make someone go wrong if it is missing.** If a
section has no consequences, do not write it. Sections are numbered §0–§14 and none are added.
The placeholder is everything between `<...>`; blockquote notes are compilation instructions and
do not remain in the delivered document.

---

```markdown
# QMATHhandoff — `<project>`

> Initial contract of the research project. Read it in full before touching anything.
> It contains: what changed from the initial idea, the exact question, the state of the art with
> sources, the decisions already taken (do not reopen them without reason), the definitions, the
> technical core, the verification criteria, the probes with gate and kill, the standards, the
> risks, the prohibitions. **The body is not rewritten**: a decision that changes is added in §14,
> dated, citing the superseded section and the artifact that motivated it. Local document, excluded
> from git, never published. Created `<YYYY-MM-DD>`.

## §0 — What changed from the initial idea

> **Note.** Mandatory, never empty. The literature gate (§2) has already been done: its outcome
> goes here. If the core of the question is already a theorem, state it and move the target; if
> it remains open, say what in the idea was corrected.

**Literature gate outcome.** `<already a theorem → how the question moves / open → with which sources>`.

**Corrections.** `<3–5 items, each: what the idea said → what is true → reason with source → consequence
if it were not corrected>`.

**Assumptions made in the reader's place.** `<...>`

**What is not known, stated.** `<...>`

**Written adversarial review.** Reviewer: `<slug or name>`; date: `<YYYY-MM-DD>`; answers:
`<(1) which work makes the thesis false? (2) which statement is wrong or unverified? (3) which
section is decorative, or which probe has no kill?>`. If no reviewer subagent was available or
installed, write `adversarial review not performed`.

## §1 — Context and exact question

> **Note.** The question is quoted **verbatim** from the primary source, in quotation marks, with
> URL and access date: not a summary. Then one line on what would count as an answer. Repo and
> folder state is checked with git, not remembered.

**Question, verbatim.** Source: `<URL>`, accessed on `<YYYY-MM-DD>`.

> "<verbatim text of the question>"

**What would count as an answer.** `<proof, counterexample, ... with the quantifiers>`.

**Reference projects and repos.**

| repo | tag | HEAD | HEAD author | state |
|---|---|---|---|---|
| `<path>` | `<tag>` | `<hash>` | `<name <email>>` | `<clean, n commits>` |

**This folder, checked on `<YYYY-MM-DD>`.** `<git status, branch, commit; whether qp is available
and the local QMath layer is present; what already exists: only documents or also
proofs/computations>`.

**Machine, if computation is needed.** `<OS, CPU, RAM, optional GPU and toolkit, versions; what is not
installed>`.

**Parallel work.** `<what runs, who else touches what, what must not be touched>`.

## §2 — State of the art with sources

> **Note.** It is not "who else does it": it is the literature that decides whether the question
> makes sense. At least 3 real works with an identifier (arXiv/DOI), each with what it proves and
> what it **does not** prove. For every work used as a basis, give a **verbatim quote** and the
> precise point (theorem, section, equation). Every statement carries a label: `[declared]` the
> source says it, `[deduced]` it is your inference with the step, `[not found]` it is a negative
> search (not proof of absence).

| work | year | arXiv/DOI | what it proves | what it does not prove | consequence |
|---|---|---|---|---|---|
| `<authors, short title>` | `<YYYY>` | `<arXiv:... or DOI>` | `<...>` | `<...>` | `<...>` |

`<Quotes with theorem/section for the works used as a basis. If a work is already the theorem
that closes the question, it is the first row and changes §0 and §5.>`

### §2.1 — What is already a theorem, what remains open

Already a theorem: `<what>` — `[declared]`, `<source>`. Open: `<what remains>` — `[not found]`, `<source>`.

## §3 — Decisions already taken (binding)

> **Note.** 6–12 numbered items. Each: decision, reason, redo test ("without this, what would have
> been redone?"). These are things a new session could question and must not.

1. **`<decision>`.** `<reason>`. Redo test: `<without this, what gets redone>`.
2. **`<decision>`.** ...

## §4 — Definitions, conventions and normalizations

> **Note.** Here the language is fixed: exact definitions, signs, factors of 2, units, intervals,
> rounding. If the same object allows two conventions, the difference is stated here, not in a footnote.

| symbol or term | exact definition | convention (sign, factor, unit) |
|---|---|---|
| `<symbol>` | `<...>` | `<...>` |

**Rounding and display.** `<printed decimals are display; the value is ...>`.
**Invariants by definition.** `<...>`.

## §5 — The technical core

> **Note.** The part that wins or loses the project: thesis with exact quantifiers, reductions,
> candidate lemmas, what is not observable. Target and non-target explicit and coded in `QCLAIMS.md`.

**5.1 — Thesis, with exact quantifiers.** `(for every ... there exists ... such that ...)`.

**5.2 — Reductions.** `<what reduces to what; what remains after the reduction>`.

**5.3 — Candidate lemmas.** A lemma not yet a claim is written here and registered in `QCLAIMS.md`.

| lemma | C-xx | depends on |
|---|---|---|
| `<...>` | `<C-xx>` | `<...>` |

**5.4 — What is not observable.** `<limits of observability; what no measurement can say>`.

**5.5 — Target / non-target.** Target: `<...>`. Non-target: `<...>`.

## §6 — Verification criteria

> **Note.** Three separate levels that are not exchanged: **proof** (human or formal), **certified
> computation** (intervals, exhaustive, independent checker), **numerical evidence** (never a proof).
> Tolerances are explicit. Where there is computation, at least one negative test must fail and an
> independent oracle is required. Every measured number lives in `QSTATE.md` as `QSTATE.md:line`, or
> is marked "measured in P-xx" until the row is added; the command is there to reproduce it.

| level | what counts as verification | what is not enough | artifact or command |
|---|---|---|---|
| proof (human or formal) | `<...>` | `<...>` | `<...>` |
| certified computation | `<intervals, exhaustive, independent checker>` | `<...>` | `<...>` |
| numerical evidence | `<...>` | `<never a proof>` | `<...>` |

**Tolerances.** `<...>`.

**Negative tests (where there is computation; they must fail).**
- `<input or instance that must be rejected>` → expected `<outcome>`, command `<...>`.

**Independent oracle (where there is computation).** `<second method that shares no code with the first>`.

**Committed artifacts (project files; the local QMath layer is never tracked).**

| artifact | what it proves | command that reproduces it | hash or exit code |
|---|---|---|---|
| `<path>` | `<...>` | `<...>` | `<...>` |

## §7 — Probes, gates and kill criteria (instead of hours)

> **Note.** Instead of hours: probes. Every probe has a **gate**, a **kill** and a **budget**
> (measurable: runs, size, machine time), all owned by `QPROBES.md`. At least one gate, if it fails,
> changes the shape of the project. No estimate in hours as progress.

**M0 — initialize the QMath layer.**

`qp` is the protocol engine installed once per user/machine; nothing is copied into the project.
In the canonical flow `qp init qmath` is run before the contract prompt (after `git init -b main`
and local identity on a new project, or directly in an existing clone); it may already be done,
and if it is not, the main session runs the commands below after the user's explicit go.
`<Q-PROTOKOL>` is the path to the Q-PROTOKOL checkout. The layer files are local and excluded from
git: `qp init qmath` creates `QAGENTS.md`, `QPROJECT.json` (`protocol` = `QMath-1`),
`QHANDOFF.md`, `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md` (plus `QVERSION` when the project has
no tracked `VERSION`), and the hook that runs `qp check --staged` on a commit. `QSTATE.md` is not
created by `qp init qmath`: it appears with the first measured number. `QMATHhandoff.md` is written
by QMath and is local too. No protocol file is ever staged or tracked. The contract author
writes only `QMATHhandoff.md` and stops, and after the user's explicit go the main session runs
`qp verify` (and `qp init qmath --name <project>` only if the layer is missing). M0 makes no commit
of its own: the first normal project commit, when there is something to commit, goes through the
pre-commit hook.

```bash
cd <folder>
qp --version                          # prerequisite; if missing: python <Q-PROTOKOL>/install_qp.py
git init -b main                       # only if the folder is not a git repository
git config user.name "<Name>"
git config user.email "<email>"
qp init qmath --name <project>
qp verify
```

If `<folder>` is already a git repository, skip `git init` and the identity lines and run only
`qp init qmath --name <project>` and `qp verify`; do not reinitialize it or change its identity.

Verification: `qp verify` exits 0 and reports the three integrity checks (mapping coherent and
layer files present; every layer path ignored by the anchored block and not tracked or staged;
hook active and state consistent via `qp check` on the working tree). `qp check` exits 0, and
`git ls-files` contains no protocol layer file. If `qp` is missing, stop and report; do not copy a
checker into the project. If M0 does not pass, nothing else is written.
After a clone or in a new worktree, run `qp init qmath` again: the layer and local git config do
not travel with the clone.

**Planned probes (one line each; gate, kill, budget, status and outcome live in `QPROBES.md`):**
- `P-01 — <one-line question>`
- `<...>`

Register each `P-xx` row in `QPROBES.md` before running; closure follows `QPROBES.md`.
`QPROBES.md` is installed by `qp init qmath` and its table is not duplicated in this contract.

**Gate that changes the shape of the project.** `<which probe; if it fails, the question or route becomes ...>`.

## §8 — Standards, language and responsibilities

> **Note.** Only the real conventions of this project, not a copy of the protocol.

- Language of this document: `<English (default) or the language fixed by the project>`.
- Language of repo files and commands: `<...>`.
- Local documents, never tracked: `QMATHhandoff.md` and the local QMath layer (`QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`, `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md`, `QSTATE.md` from the first measurement, and `QVERSION` when the project has no tracked `VERSION`); physical names may gain a leading `Q` on collision as recorded in `<gitdir>/qprotocol/names.json`. `history/` is tracked.
- Agent definitions live in the user scope of the framework, never inside the repository: in OpenCode, `~/.config/opencode/agents/<name>.md`. Whoever clones the repository installs their own agents and may use another framework; the repository contains no agent definitions. The subagents proposed for this project are listed in §8.1.
- Other convention: `<...>`.

**Who wins on contradiction.** `QMATHhandoff.md` (and its most recent §14) on decisions and scope;
`QCLAIMS.md` on claim status; `QSTATE.md` on numbers; `QNEGATIVES.md` on what is dead; `QAGENTS.md` on
routing and session; `QPROJECT.json` + `qp check` on machine facts. Fix the non-owner
file, never the owner.

**Responsibilities.** `<who changes a status in QCLAIMS.md, who closes a probe in QPROBES.md, who adds a row in QNEGATIVES.md>`.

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

> **Note.** Honest probabilities. These must appear: "already proved in the literature", "object
> too large / not certifiable", "proof with a hole". A closed risk stays in the table with "closed"
> and the probe that closed it.

| risk | probability | mitigation |
|---|---|---|
| already proved in the literature | `<high / medium / low>` | `<...>` |
| object too large or not certifiable | `<...>` | `<...>` |
| proof with a hole | `<...>` | `<...>` |
| `<other>` | `<...>` | `<...>` |

## §10 — What NOT to do

> **Note.** Concrete prohibitions, each with its reason in one line. They must include publication,
> spending and registration without explicit consent from the project owner.

1. **No publication** (arXiv, journals, posts, public repos) without explicit consent from the project owner. Reason: `<...>`.
2. **No spending** (paid services, rental capacity, APIs) without explicit consent from the project owner. Reason: `<...>`.
3. **No registration** to sites or services without explicit consent from the project owner. Reason: `<...>`.
4. **`<project-specific prohibition>`.** Reason: `<...>`.
5. ...

## §11 — Startup prompt for the new session

> **Note.** Copyable block: whoever pastes it starts without opening other files. It contains the
> entry ritual (run `qp verify`, open `QAGENTS.md`, read `QMATHhandoff.md`), M0 only if the local
> layer is missing (it may already be done before the contract prompt; after the user's go the main
> session runs `qp verify` and, if the layer is missing, `qp init qmath`), the first probe, the
> stop criterion, the constraints in one line, the projects not to touch.

~~~text
You are the research session for <project>. Read QMATHhandoff.md in full.
If the local layer is missing: in <folder>, if the folder is not a git repo run `git init -b main`; set local `git config user.name "<Name>"` and `git config user.email "<email>"`; run `qp init qmath --name <project>`. If the folder is already a git repository, run only `qp init qmath --name <project>` and do not reinitialize it or change its identity.
Entry: run `qp verify` (must exit 0: mapping and layer files present, layer ignored and untracked, hook active, state consistent) and `qp check`; open QAGENTS.md (the QMath layer is local and never tracked; agent frameworks do not auto-read QAGENTS.md). No protocol layer file is in git. M0 makes no commit of its own: when there is something to commit, make a normal project commit through the hook, never a protocol commit. If `qp verify` does not pass, stop and report the command and the error.
After a clone or in a new worktree, run `qp init qmath` again (the layer and local git config do not travel with the clone).
First probe: P-01 — <probe>. Stop criterion: <gate or kill of P-01>.
Constraints: no publication, spending or registration without consent; no number outside QSTATE.md; no protocol layer file in git.
Do not touch: <projects and folders>.
~~~

## §12 — Relation to the suite and sibling projects

No dependency on sibling projects; `<...>`.

## §13 — Current state

At signing (`<YYYY-MM-DD>`): only documents / `<artifacts>`.
Live state: `QHANDOFF.md` or the project's declared `live_state` path. Not updated after signing.
The local QMath layer is initialized by `qp init qmath` (M0); nothing of it is tracked.

## Criteria block (machine-read)

The contract contains exactly one `qp-criteria` fenced JSON block. Put it after §13 and before §14 so
that amendments stay at the bottom; never add a second block. Replace the example command and paths
with the project's real ones and keep only the schema keys. `qp prove` runs the criteria in order and
records a proof bound to the index tree; `qp check --staged` (the pre-commit hook) blocks a commit
without a fresh green proof for every criterion or with a staged path outside `scope`. A criterion
checks a committed script or artifact; it does not prove a mathematical claim. Schema, state formula
and limits: `<Q-PROTOKOL>/docs/proof.md`.

```qp-criteria
{
  "version": 1,
  "scope": ["scripts/", "src/", "data/"],
  "criteria": [
    {"id": "check", "cmd": ["python", "scripts/check.py"], "timeout_s": 300}
  ]
}
```

## §14 — Amendments

> **Note.** The body above is not rewritten. Each item: date, superseded section, artifact (line of
> `QSTATE.md`, `P-xx`, `N-xx`, commit), what changed and **what does not change**. If there are none,
> one line says so.

No amendments.

<!-- or:
### <YYYY-MM-DD> — §<x> superseded: <title>

<What changed, with the artifact that motivates it.>

**What does not change.** <...>
-->
```
