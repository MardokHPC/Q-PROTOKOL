# QHANDOFF — {{PROJECT}}
<!-- QDev-1:live_state -->

> One page, **overwritten** every session. It is not a diary: chronology goes to `history/`,
> decisions to the contract (if one exists), numbers to `{{STATE}}`, direction to the contract.
> Last update: {{DATE}}.

## State

| | |
|---|---|
| version | **{{VERSION}}** |
| branch | `{{BRANCH}}` |
| commit | <to fill in — branch tip> |
| layer | `qp verify` (local files are ignored, never tracked) |

## Last session ({{DATE}})

- <3-5 lines: what was done, with the files touched if they matter>

## Open

- <what is missing, in order of importance. If it is blocked, say so>

## Next three moves

1. <the next concrete thing>
2. <the second>
3. <the third>

## Current traps

- <today's, not the permanent ones: the stable ones live in the QAGENTS contract>
- `git clean -fdx` removes the ignored local layer; `qp restore` copies missing files back from the
  mirror in the git dir.
