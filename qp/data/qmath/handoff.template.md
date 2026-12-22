# QHANDOFF — {{PROJECT}}
<!-- QMath-1:live_state -->

> One page, **overwritten** at every end of session. It is not a diary: chronology goes to `history/`,
> numbers to `{{STATE}}`, claims to `{{CLAIMS}}`, negatives to `{{NEGATIVES}}`, direction to
> `{{CONTRACT}}`. Last update: {{DATE}}.

## State

| | |
|---|---|
| version | **{{VERSION}}** |
| branch | `{{BRANCH}}` |
| commit | <to fill in — branch tip> |
| layer | `qp verify` (local files are ignored, never tracked) |

## Last session ({{DATE}})

- <3-5 lines: what was done in this last session, with the files touched if they matter>

## Open

- <what is missing, in order of importance; if blocked, say so>

## Next three moves

1. <the next concrete thing>
2. <the second>
3. <the third>

## Today's traps

- <today's, not the permanent ones: the stable ones live in the QAGENTS contract>
- `git clean -fdx` removes the ignored local layer; `qp restore` copies missing files back from the
  mirror in the git dir.
