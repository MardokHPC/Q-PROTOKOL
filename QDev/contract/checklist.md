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
10. **The stack is decided in §3** (language, runtime, storage, framework) — or the assumption is
    written in §0; it is not left implicit in the template.

## Form

11. **No superlative** and none of the words: viral, revolutionary, definitive, unique, best ever.
    Search for "!" in the document: if there is more than zero, look.
12. **The language is coherent**: English in the document, in code file names, in commands and in
    cited commit messages.
13. **Structure and standard come from `suite.md`**: repository layout, dependency and lockfile
    rules, quality gates, CI, exit codes, licence, docs, English, local Q-prefixed layer excluded via
    `<git-common-dir>/info/exclude`, git identity per repo. If you departed from it, is the reason
    written?
14. **§8 is a table of values, and every row has the source `file:line`.** If a row says "see
    `suite.md`", it is not a convention: it is a pointer whoever implements will not open.
15. **The rows of the table were copied, not remembered**: language, git author with name and email,
    the local layer names and exclude via `<git-common-dir>/info/exclude`, runtime and lockfile,
    lint/test commands, CI matrix. If one is missing because you did not find it, is it written
    "not declared"?
16. **M0 is executable without opening other files**: exact commands in `<folder>`: `qp --version`
    (if missing: `python <Q-PROTOKOL>/install_qp.py` once per user), `git init -b main` if the folder
    is not a repository, local `user.name` and noreply `user.email` with the values of §8,
    `qp init qdev --name <project>` (keeps an existing `QDEVhandoff.md`, never overwrites it; existing
    repository: `qp init qdev --name <project>` and `qp verify` only), `qp verify`; and
    verification: `qp verify` exits 0 and prints four group lines (`layer`, `ignore/leak`, `hook`,
    `state`) plus the summary (mapping coherent and files present;
    every layer path ignored by the anchored block and not tracked or staged; hook active — local
    `core.hooksPath` resolves to `<git-common-dir>/qprotocol/hooks` with the wrapper set and
    delegate recorded — and state consistent); `qp status` exits 0; M0 makes no commit of its own —
    the first normal project commit, when there is something to commit, passes the pre-commit hook
    (`qp check --staged` exits 0) and `git ls-files` contains no layer path. The contract author
    does not execute M0 or write anything but the contract; in the canonical flow `qp init qdev`
    may already be done before the prompt, and after the user's explicit go the main session runs
    `qp verify` (and `qp init qdev --name <project>` only if the layer is missing).
17. **The document says who wins on contradiction**: the contract (`QDEVhandoff.md`) on decisions,
    `QSTATE.md` on numbers, `QAGENTS.md` on routing.

## Delivery

18. The document is delivered **finished**. No "TODO" in the body, no "to be decided" without a line
    saying who decides and when. What remains open goes in §13, ticked or not — not left half done
    inside a section.
19. **The contract is local, not published**: `QDEVhandoff.md` is a layer file, never staged or
    tracked (`git ls-files -- QDEVhandoff.md` is empty). Once the layer is initialized, `qp verify`
    confirms every layer path is ignored by the anchored block in
    `<git-common-dir>/info/exclude` and untracked; the author never stages or commits it.
20. **No pointer to a local document in tracked files.** Search `§`, `QDEVhandoff`, `QAGENTS`,
    `QHANDOFF`, `QSTATE` and `QPROJECT` in every project file that will end up in the repo: a `§3.7`
    in a public source file or README points to a file the reader does not have, and the reader
    concludes the repo is incomplete. Citations to the docs of *other* public repos are legitimate
    and stay. **Local layer files are exempt** (routing and verification fields name local files)
    because they are themselves never tracked; a tracked project file never names them.
21. **Agent definitions stay out of the repository**: the contract says that subagents live in the
    user scope of the framework (OpenCode: `~/.config/opencode/agents/<name>.md`), never in the
    project, that whoever clones the repository installs their own agents and may use another
    framework, and that the repository contains no agent definitions.
22. **§8.1 lists the project subagents**: a table of 2-5 subagents chosen from the framework's user
    scope (or fewer with the reason; if none, §0 says so), with invocable slug, role, why this
    project and where it is installed in user scope; at least one can perform the adversarial
    review; no agent file is in the repository; a public catalog appears only as an optional
    example, never as a dependency (no app, corpus index or local path).
23. **The adversarial review names a real reviewer**: §0 reports the reviewer slug/name, the date
    and the verdict/answers, or exactly `adversarial review not performed` when no reviewer
    subagent is available or installed; self-answers never count or pass as a review.
24. **The contract ends with exactly one `qp-criteria` block** in a fence tagged `qp-criteria`:
    valid JSON, schema version 1, root keys only `version`, `criteria`, `scope`; at least one
    criterion; unique `id` matching `[a-z0-9._-]{1,32}`; `cmd` a non-empty argv array of strings
    (no shell string, no NUL); `timeout_s` 1..3600; `scope` a list of POSIX patterns if present
    (`[]` admits no path, absent means no scope check). The commands are real project commands with
    the exact argv, not always-zero placeholders. `qp prove` runs them and `qp check --staged`
    requires a fresh green proof for every criterion and staged paths inside `scope` (see
    `<Q-PROTOKOL>/docs/proof.md`).

## After M0, verified by the session

25. **M0 state is green**: `qp verify` exits 0 with its four group lines (`layer`, `ignore/leak`,
    `hook`, `state`) plus the summary — mapping coherent and layer files present; every layer path
    ignored by the anchored block and not tracked or staged; local `core.hooksPath` resolves to
    `<git-common-dir>/qprotocol/hooks` with the wrapper set and delegate recorded (executable on
    POSIX, no bit required on Windows) and `qp check` exits 0;
    `qp status` exits 0;
    `git ls-files` contains no layer path (none of `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`,
    `QSTATE.md`, `QDEVhandoff.md`, `QVERSION`, `QBUGS.md`, `QMEASURE.json`, `Qbench/` when present);
    the first normal project commit, when there is something to commit, ran through the pre-commit
    hook (`qp check --staged` exit 0); `qp` never commits; `QSTATE.md` is not created by init and
    appears with the first measured number; `QVERSION` exists only when the project has no tracked
    `VERSION`; project-owned files (`AGENTS.md`, `PROJECT.json`, `VERSION`, `docs/bench/`, code) are
    not touched.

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
