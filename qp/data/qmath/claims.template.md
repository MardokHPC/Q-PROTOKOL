# QCLAIMS — {{PROJECT}}
<!-- QMath-1:claims -->

> Registry of claims. **A claim without status and source does not exist.**
> Statuses: `open` · `conditional` · `numerical-evidence` · `proved` · `refuted`.
> `date`: ISO, last status change. `source`: tokens separated by `;` — `path[:line]`, `ext:<DOI|arXiv|URL>`, `N-xx`, `P-xx`; `—` only if `open`.
> Rules: `proved` → path[:line] or ext: · `conditional` → one pointer · `numerical-evidence` → `P-xx` in status `passed` for this claim + `QSTATE.md:line` · `refuted` → `N-xx`.
> IDs are never reused; rows are appended at the bottom. No `|` inside cells.

| id | claim | status | date | source | notes |
|---|---|---|---|---|---|
