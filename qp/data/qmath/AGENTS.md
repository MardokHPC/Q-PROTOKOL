# QAGENTS — {{PROJECT}}
<!-- QMath-1:agents -->

> Operating contract of the project: read at the start of every session. It does not say *what* we
> build (if needed, `{{CONTRACT}}` does): it says **where the truth lives**, **how we work** and
> **what must not be touched**. Protocol: **QMath-1**. QAGENTS.md is local; agents read it
> automatically when the global Q-PROTOKOL auto-discovery rule is installed (install_qp.py wires
> OpenCode, Claude Code, Cursor, Google Antigravity and Grok Build); otherwise the entry ritual is
> `qp verify` then opening this file.

<to fill in: the project in three lines.>

Scope: <to fill in: what is inside and what is outside, in one line.>

---

## Where the truth lives (routing)

| need | file | note |
|---|---|---|
| **direction, decisions, standards** | `{{CONTRACT}}` | if it exists it is gold: read at session start and wins on decisions. Never copied here |
| **live state** | `{{LIVE_STATE}}` | one page, overwritten at every end of session |
| **claims and statuses** | `{{CLAIMS}}` | single source for the status of a claim; quoted by ID `C-xx` |
| **measured numbers** | `{{STATE}}` | single source for numbers: date, source, configuration |
| **negatives** | `{{NEGATIVES}}` | what died, quoted by ID `N-xx` |
| **probes** | `{{PROBES}}` | pre-registration and closure, quoted by ID `P-xx` |
| **machine state** | `{{PROJECT_FILE}}` + `qp check` | verify, do not narrate |
| **chronology** | `history/YYYY-MM.md` | appended, never rewritten |

<!-- One fact, one owner: if a document contradicts the owner, fix the non-owner, never the owner.
     A mention elsewhere is a quotation, not a source. -->

## Session protocol

1. **Start**: `git status -sb`, `{{CONTRACT}}` if it exists, `{{LIVE_STATE}}`, `qp verify`, then
   `{{CLAIMS}}` and `{{PROBES}}`.
2. **Before quoting a number**: it must be in `{{STATE}}` with date, source and configuration.
3. **Before measuring**: read the probe in `{{PROBES}}` (gate, kill, budget) and check `{{NEGATIVES}}`.
4. **Before changing a status**: `{{CLAIMS}}` (status, date, resolvable source); what dies goes to
   `{{NEGATIVES}}`.
5. **End**: overwrite `{{LIVE_STATE}}` (not a diary), append to `history/`, run `qp verify`. When
   `{{CONTRACT}}` declares a `qp-criteria` block, run `qp prove` before the normal project commit:
   the pre-commit gate (`qp check --staged`) requires a fresh green proof for every criterion and
   staged paths inside `scope` (schema and limits: `docs/proof.md` in the Q-PROTOKOL checkout).

## Invariants (non-negotiable)

<!-- Things that, if violated, invalidate work already done or data already produced.
     If they are in the contract, here only a pointer. -->

- <to fill in>
- <to fill in>

## How it is verified

```bash
qp verify      # 0 = layer, ignore, hook and state consistent; 1 = violation; 2 = no layer
qp check       # working-tree state check
```

## Traps already paid for

<!-- Only things that really cost time. One line: symptom -> cause -> fix. -->

- <to fill in>
- The local layer is ignored through `.git/info/exclude`, not a tracked `.gitignore`; `git clean -fdx`
  or `git clean -fdX` deletes it. Restore it with `qp restore` (mirror in the git dir).

## Conventions

- **One fact, one owner.** Never two tables with the same numbers.
- **Nothing is deleted; what dies stays on the record**: chronology in `history/`, negatives in
  `{{NEGATIVES}}`, old files in `_archive/`.
- **Only the skeleton and its references are checked**: the verifier does not prove that a proof or
  a source is true.
- **The qp layer never ships**: `{{AGENTS}}`, `{{PROJECT_FILE}}`, `{{LIVE_STATE}}`, `{{CONTRACT}}`,
  `{{CLAIMS}}`, `{{NEGATIVES}}`, `{{PROBES}}`, `{{STATE}}` and the other local protocol files stay
  out of git; the leak guard fails the check if any layer path is staged or tracked.
- **Language**: code, README, docs, commit messages and every tracked document are in English.
  The local contract follows the same rule and never ships.
- **Git identity per repository**, never the global one: set `user.name` and `user.email` in the repo.
