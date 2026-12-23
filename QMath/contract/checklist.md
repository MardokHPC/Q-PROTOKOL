# checklist.md — self-check before delivery

Pass every point. If one fails, fix the document — not the checklist.

## Contract, before delivery

1. **§0 is not empty**: literature gate outcome and at least one correction to the initial idea with reason and consequence; if the core is already a theorem, the target is moved.
2. **The question is quoted verbatim**: quoted text, source with URL, access date, and one line on what would count as an answer.
3. **§2 has at least three real works with an identifier** (arXiv/DOI); for those used as a basis, a verbatim quote plus theorem/section; labels `[declared]`, `[deduced]`, `[not found]` are used and distinct; no "it is known that" without a source.
4. **§2.1** says what is already a theorem and what remains open for the proposed object.
5. **Target and non-target are explicit** in §5.
6. **§4 fixes definitions and normalizations**: signs, factors of 2, units, intervals, rounding.
7. **The thesis has exact quantifiers**; lemmas carry `C-xx` existing in `QCLAIMS.md`, or are marked to register there.
8. **§6 separates the three levels** — proof (human or formal), certified computation, numerical evidence (never a proof) — and, where there is computation, has at least one negative test that must fail and an independent oracle.
9. **Every number** is a `QSTATE.md` data row or "measured in P-xx" until the row is added; no invented number, no "about".
10. **§7 has the complete M0** with exact commands in `<folder>`: `qp --version` prerequisite
    (`python <Q-PROTOKOL>/install_qp.py` once per user), `git init -b main` if needed, local
    `git config user.name` and `user.email`, `qp init qmath --name <project>`, `qp verify` exits 0
    (mapping and layer files present, layer ignored by the anchored block and not tracked or
    staged, hook active, state consistent via `qp check`); for an existing repository only
    `qp init qmath --name <project>` and `qp verify`; `qp init qmath` creates `QAGENTS.md`,
    `QPROJECT.json`, `QHANDOFF.md`, `QCLAIMS.md`, `QNEGATIVES.md`, `QPROBES.md` (plus `QVERSION`
    when there is no tracked `VERSION`) and not `QSTATE.md` or the contract; M0 makes no commit of
    its own — the first normal project commit, when there is something to commit, runs through
    the hook, never a protocol commit; planned probes listed as `P-xx` with gate/kill/budget owned
    by `QPROBES.md`, and at least one gate that changes the shape of the project; no duplicate
    `QPROBES.md` table.
11. **§8 has real conventions, who wins on contradiction and responsibilities**; `history/` is tracked; the local QMath layer is never tracked; nothing is copied from `QMath/core/core.md`.
12. **§9 has honest risks** including "already proved in the literature", "object too large / not certifiable", "proof with a hole"; **§10 has concrete prohibitions with a reason**, including publication, spending and registration.
13. **§11 is a copyable prompt** that includes the entry ritual (read `QMATHhandoff.md`, run `qp verify`, open `QAGENTS.md`) and M0 only if the local layer is missing: `git init -b main` if needed, local `git config user.name` and `user.email`, `qp init qmath --name <project>`, `qp verify` exits 0; for an existing repository only `qp init qmath --name <project>` and `qp verify`; states that `qp init qmath` may already be done before the contract prompt, that after the user's go the main session runs `qp verify` (and `qp init qmath` only if the layer is missing), that M0 makes no commit of its own (normal project commits through the hook when there is something to commit, never a protocol commit), and that a clone or a new worktree reruns `qp init qmath`.
14. **No "solves" or "proves" without `proved` in `QCLAIMS.md`** (or the claim marked to register there).
15. **§13 is a frozen snapshot** (not updated after signing); **§14 has the exact heading `## §14 — Amendments`**, and every item has date, superseded section, artifact and "what does not change".
16. **Language follows §8**; zero superlatives (guideline, not an automatic requirement).
17. **The adversarial review names a real reviewer**: §0 reports the reviewer slug/name, the date and the three answers, or exactly `adversarial review not performed` when no reviewer subagent is available or installed; self-answers never count or pass as a review.
18. **§8.1 lists the project subagents**: a table of 2-5 subagents chosen from the framework's user scope (or fewer with the reason; if none, §0 says so), with invocable slug, role, why this project and where it is installed in user scope; at least one can perform the adversarial review; no agent file is in the repository; a public catalog appears only as an optional example, never as a dependency (no app, corpus index or local path).
19. **Agent definitions stay out of the repository**: the contract says that subagents live in the user scope of the framework (OpenCode: `~/.config/opencode/agents/<name>.md`), never in the project, that whoever clones the repository installs their own agents and may use another framework, and that the repository contains no agent definitions.
20. **The contract contains exactly one `qp-criteria` block** in a fence tagged `qp-criteria`: valid JSON, schema version 1, root keys only `version`, `criteria`, `scope`; at least one criterion; unique `id` matching `[a-z0-9._-]{1,32}`; `cmd` a non-empty argv array of strings (no shell string, no NUL); `timeout_s` 1..3600; `scope` a list of POSIX patterns if present (`[]` admits no path, absent means no scope check). The commands are real local commands that check committed scripts or artifacts with the exact argv, not always-zero placeholders, and are not presented as proof of a mathematical claim. `qp prove` runs them and `qp check --staged` requires a fresh green proof for every criterion and staged paths inside `scope` (see `<Q-PROTOKOL>/docs/proof.md`).

## After M0, verified by the session

21. **M0 state is green**: `qp verify` exits 0 and `qp check` exits 0; `QPROJECT.json` is valid with `protocol` = `QMath-1`; the hook is active in the local git config; no QMath layer file is tracked or staged (`git ls-files` contains none); `QMATHhandoff.md` is ignored and not tracked (`git check-ignore QMATHhandoff.md`); registries are coherent — every status lives in `QCLAIMS.md`, every number in `QSTATE.md` (not created by init; rows are added with the first measured number); every layer name matches the map in `<gitdir>/qprotocol/names.json`; the first normal project commit, when there is something to commit, runs through the pre-commit hook.
