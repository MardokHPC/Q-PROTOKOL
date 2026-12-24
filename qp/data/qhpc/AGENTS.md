# QAGENTS — {{PROJECT}}
<!-- QHPC-1:agents -->

> Operating contract of the repository. Read at the start of every session. It does not say *what*
> we build (it has its own document): it says **where the truth lives**, **how we work** and
> **what must not be touched**. QAGENTS.md is local; agents read it automatically when the global
> Q-PROTOKOL auto-discovery rule is installed (install_qp.py wires OpenCode, Claude Code, Cursor,
> Google Antigravity and Grok Build); otherwise the entry ritual is `qp verify` then opening this
> file.

<to fill in: what the project does and for whom, in three lines.>

Scope: <to fill in — what is inside and what is outside, in one line>.

---

## Where the truth lives (routing)

| need | file | note |
|---|---|---|
| **direction, decisions, standards** | `{{CONTRACT}}` | if it exists it is gold: read it at session start, and it wins over any other document on decisions. Never duplicated here |
| **current state** | `{{LIVE_STATE}}` | one page, overwritten every session |
| **machine state** | `{{PROJECT_FILE}}` + `qp check` | verify, don't narrate |
| **measured numbers** | `{{STATE}}` | single source. A number that is not here does not exist |
| what changed | `CHANGELOG.md` | <to fill in or delete the row> |
| what comes next | `ROADMAP.md` | <to fill in or delete the row> |
| chronology | `history/YYYY-MM.md` | appended, never rewritten |
| decisions and lessons | a notes file outside the repo, if you use one | <to fill in or delete the row> |

<!-- The contract owns direction, this file owns routing and the session protocol. If they disagree
     on a decision, the contract wins. If they disagree on a number, the state file wins.
     One fact, one owner — that is the point of the split. -->

## Session protocol

1. **Start**: `git status -sb`, version, `{{CONTRACT}}` if it exists, `{{LIVE_STATE}}`, `qp verify`.
   That is enough.
2. **Before quoting a number**: it must be in `{{STATE}}` with date, source and configuration.
3. **Before measuring**: read the method (where the configuration lives) and the list of retired
   measurements, if there is one.
4. **End**: overwrite `{{LIVE_STATE}}`, run `qp verify`. When `{{CONTRACT}}` declares a
   `qp-criteria` block, run `qp prove` before the normal project commit: the pre-commit gate
   (`qp check --staged`) requires a fresh green proof for every criterion and staged paths inside
   `scope` (schema and limits: `docs/proof.md` in the Q-PROTOKOL checkout).

## Invariants (non-negotiable)

<!-- The real ones: things that, if violated, invalidate work already done or data already produced.
     If they are written in another document (the contract), this section is a pointer, not a copy. -->

- <to fill in>
- <to fill in>

## How it is verified

```bash
qp verify      # 0 = layer, ignore, hook and state consistent; 1 = violation; 2 = no layer
qp check       # working-tree state check
```

<!-- Add the commands that prove the project does what it says: build, test, hash of an artifact,
     an environment check. Three lines, not twenty. -->

## Traps already paid for

<!-- Only things that really cost time. One line each: symptom -> cause -> fix. -->

- <to fill in>
- The local layer is ignored through `.git/info/exclude`, not a tracked `.gitignore`; `git clean -fdx`
  or `git clean -fdX` deletes it. Restore it with `qp restore` (mirror in the git dir).

## Writing conventions

- **One fact, one owner.** Never two tables with the same numbers.
- **Nothing is deleted, things are moved**: chronology to `history/`, old files to `_archive/`.
- **Names do not carry versions**: a folder or a branch called `project-051` will end up holding
  version 0.6, and someone will work on it believing the opposite.
- **Language**: code, README, docs, commit messages and every tracked document are in English.
  The local contract follows the same rule and never ships.
- **The qp layer never ships**: `{{AGENTS}}`, `{{PROJECT_FILE}}`, `{{LIVE_STATE}}`, `{{CONTRACT}}`,
  `{{STATE}}` and the other local protocol files stay out of git; the leak guard fails the check if
  any layer path is staged or tracked.
- **Git identity is per repository**, never the global one: set `user.name` and `user.email` at init.
