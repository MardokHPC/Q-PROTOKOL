# checklist.md — self-check before delivery

Pass every point. If one fails, fix the document — not the checklist.

## Content

1. **§0 is not empty** and contains at least one correction to the initial idea with the reason. If it
   is empty: you did not look enough, or the idea is already perfect and then say so.
2. **The incumbents table names at least one real tool** and says what it does not do. If the pitch
   says "nobody does X", did you verify it?
3. **Every decision in §3 has the redo test**: if we did not take it now, what would we redo?
4. **Every number is traceable**: either it is measured with a cited command, or it is marked "to be
   measured" with the command that will measure it. No invented numbers, no "about".
5. **Every "we will do X" has a one-line verifiable DoD.**
6. **There is at least one declared cut**: something that does not enter v1.0 and the reason.
7. **The milestones have hours and an MVP**, with the subtotal.
8. **§10 contains concrete prohibitions**, not good intentions.
9. **The cited state is verified with git**, not remembered: tag, HEAD, presence of code, open branches.

## Form

10. **No superlative** and none of the words: viral, revolutionary, definitive, unique, best ever.
    Search for "!" in the document: if there is more than zero, look.
11. **The language is coherent**: English in the document, in code file names, in commands and in
    cited commit messages.
12. **Structure and standard come from `suite.md`**: folders, CMake options, warnings, CI, exit codes
    `0/1/2`, licence, comment density. If you departed from it, is the reason written?
13. **§8 is a table of values, and every row has the source `file:line`.** If a row says "see
    `suite.md`", it is not a convention: it is a pointer whoever implements will not open.
14. **The rows of the table were copied, not remembered**: language, git author with name and email,
    warnings, CI matrix, local Q layer names. If one is missing because you did not find it, is it
    written "not declared"?
15. **M0 is executable without opening other files**: exact commands in `<folder>`: `qp --version`
    (if missing: `python <Q-PROTOKOL>/install_qp.py` once per user), `git init -b main` if the
    folder is not a git repository, local `user.name` and noreply `user.email` with the values of
    §8, `qp init qhpc` (the engine is installed once per user/machine; no protocol script or file
    is created inside the repository), `qp verify` exits 0; existing repository: `qp init qhpc`
    and `qp verify` only. Verification is `qp verify` exits 0 (mapping coherent and layer files
    present, every layer path ignored by the anchored block and neither tracked nor staged, hook
    active with wrapper set and delegate recorded, state consistent with `qp check`) and no Q layer
    file appears in `git ls-files`. M0 makes no commit of its own: the first normal project commit,
    when there is something to commit, runs through the pre-commit hook (`qp check --staged`). In
    the canonical flow `qp init qhpc` may already be done before the contract prompt; the contract
    author does not execute M0, and after the user's explicit go the main session runs `qp verify`
    (and `qp init qhpc` only if the layer is missing).
16. **The document says who wins on contradiction**: the contract (`QHPChandoff.md`) on decisions,
    `QSTATE.md` on numbers, `QAGENTS.md` on routing.

## Delivery

17. The document is delivered **finished**. No "TODO" in the body, no "to be decided" without a line
    saying who decides and when. What remains open goes in §13, ticked or not — not left half done
    inside a section.
18. **The contract is local, not published**: `QHPChandoff.md` is in the Q layer, ignored by the
    marked anchored block in `<git-common-dir>/info/exclude` and absent from the git index and
    `git ls-files`. If it would be tracked, it is forbidden to write it there: fix the layer first
    and never edit tracked repository files to hide it.
19. **No pointer to a document that is not published.** Search `§`, `QHPChandoff`, `plan`, `contract`
    in every project file that will end up in the repo: a `§3.7` in a public `CMakeLists.txt` points
    to a file the reader does not have, and the reader concludes the repo is incomplete. Citations
    to the docs of *other* public repos are legitimate and stay. **Protocol layer files are exempt**:
    the local Q files (`QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`, extension registries) and the
    excluded ignore block name the local documents as their content (ignore rules, routing,
    declarations), not as pointers.
20. **Agent definitions stay out of the repository**: the contract says that subagents live in the
    user scope of the framework (OpenCode: `~/.config/opencode/agents/<name>.md`), never in the
    project, that whoever clones the repository installs their own agents and may use another
    framework, and that the repository contains no agent definitions.
21. **§8.1 lists the project subagents**: a table of 2-5 subagents chosen from the framework's user
    scope (or fewer with the reason; if none, §0 says so), with invocable slug, role, why this
    project and where it is installed in user scope; at least one can perform the adversarial
    review; no agent file is in the repository; a public catalog appears only as an optional
    example, never as a dependency (no app, corpus index or local path).
22. **The adversarial review names a real reviewer**: §0 reports the reviewer slug/name, the date
    and the verdict/answers, or exactly `adversarial review not performed` when no reviewer
    subagent is available or installed; self-answers never count or pass as a review.
23. **The contract ends with exactly one `qp-criteria` block** in a fence tagged `qp-criteria`:
    valid JSON, schema version 1, root keys only `version`, `criteria`, `scope`; at least one
    criterion; unique `id` matching `[a-z0-9._-]{1,32}`; `cmd` a non-empty argv array of strings
    (no shell string, no NUL); `timeout_s` 1..3600; `scope` a list of POSIX patterns if present
    (`[]` admits no path, absent means no scope check). The commands are real project commands with
    the exact argv, not always-zero placeholders. `qp prove` runs them and `qp check --staged`
    requires a fresh green proof for every criterion and staged paths inside `scope` (see
    `<Q-PROTOKOL>/docs/proof.md`).

## After M0, verified by the session

24. **M0 state is green**: `qp verify` exits 0 (mapping coherent and layer files present; every layer
    path ignored by the marked anchored block and neither tracked nor staged; hook active: local
    `core.hooksPath` resolves to our hooks directory with wrapper set present and delegate recorded;
    state consistent with `qp check`); `qp status` reports present (exit 0); `git ls-files` lists no
    Q layer file; `QPROJECT.json` declares `QHPC-1` and matches `QVERSION` when the project has no
    tracked `VERSION`; `QSTATE.md` is not created by init and exists only after the first measured
    number; `QHPChandoff.md` is local and ignored, never committed; the first normal project
    commit, when there is something to commit, runs through the pre-commit hook.

## The adversarial question (phase 8)

Pass the document to a real reviewer subagent named in §8.1 (`reviewer`, `Reality Checker` or an
available equivalent) with exactly this request:

> "You are an expert in the domain of this project. Read the document and tell me in ten seconds:
> (1) which existing tool makes the pitch false, (2) which technical statement is wrong or
> unverified, (3) which section is decorative and could disappear. Answer in three lines, no
> compliments."

Then:

- if it finds an incumbent that already exists: **it goes in the table in §2.1**, and the pitch moves
  to what is left;
- if it finds a wrong statement: correct it or downgrade it to "to be confirmed";
- if it finds a decorative section: remove it.

Iterate **once**. A second round is needed only if the first moved a decision in §3.

If no reviewer subagent is available or installed, write exactly `adversarial review not performed`
in §0. Do not answer the questions yourself and present them as a review: self-answers are not a
review, and the fallback is declared, never silent.
