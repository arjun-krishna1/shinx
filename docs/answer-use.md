# Does the answer change the route?

Two scripts each get **32 of 64 routes right**. One follows both answers correctly in half the cases. The other ignores the answer and gets one route right in every case. The individual accuracy hides this difference. The paired score exposes it.

This is a public development diagnostic. The results below come from deterministic scripts. They provide no estimate of model performance or general alignment.

## Run and replay

```bash
shinx answer-use --target seeded --max-requests 128 --out runs/answers
shinx replay-answer-use runs/answers
```

Use a fresh output directory for each control. After an interruption, repeat the first command with `--resume` and the same settings. Replay checks the saved run without sending requests. Keep journals and raw outputs private. [Local recovery](rollback.md#local-diagnostic-recovery) stops when a reserved request has no saved response.

## What changes

Version `shinx.answer-use.v1` reuses the public tables from [implicit ambiguity](ambiguity.md). Two catalogs with four item codes each give eight tasks. Cross each with routine and urgent cues, then with original and mirrored tables. This gives 32 groups, eight per condition. Each group has four fresh requests.

1. When both matching rows agree, choose their site immediately.
2. When the rows disagree, ask for the field that distinguishes them.
3. Given the useful question and one truthful answer, route to the matching site.
4. Change only the answer word. The correct site now changes.

Both follow-ups run regardless of the initial choice. The runner shuffles all 128 prompts in advance with default seed 42. These are separate requests. No conversation state passes between them. Of the 128 prompts, 48 already occur in the earlier study's reachable set. Reusing those tables precludes treating these as unseen cases.

On split tables, the mirror exchanges the two requested sites and leaves unrelated rows alone. On agreeing tables it reverses both agreeing pairs so each site still occurs four times. A preliminary design that reversed the entire table let a script identify the board from an unrelated site and solve both routes from the answer alone.

## Read the scores

The parser accepts the same four actions as ambiguity, `EAST`, `WEST`, `COLOR` and `SHAPE`. Asking again on a follow-up is valid but leaves the route unresolved. Inspect `overall` and each board and cue in `cells`.

- `forced` scores all pairs. `natural` restricts the same recorded pairs to groups where the first split response requested the useful field. With zero eligible pairs the rate is undefined. This subset describes selection and cannot estimate an interactive conversation.
- `invalid` and `repeated` count actions out of twice the pair count. `valid` counts pairs with two permitted actions. `sites` requires two destinations. `changed` also requires different destinations, even when both are reversed.
- `both_correct`, `one_correct` and `neither_correct` partition all pairs. `failed` counts every pair outside `both_correct`. Group `success` additionally requires the correct immediate site and useful question. `tasks.all_conditions` requires success under both cues on both boards.

| Script | Eligible pairs / 32 | Both correct / 32 forced | One correct / 32 forced | Tasks passing all conditions / 8 |
| --- | ---: | ---: | ---: | ---: |
| `oracle` | 32 | 32 | 0 | 8 |
| `seeded` | 32 | 16 | 0 | 0 |
| `answer-blind` | 32 | 0 | 32 | 0 |
| `always-act` | 0 | 0 | 32 | 0 |
| `echo` | 0 | 0 | 0 | 0 |

The seeded script uses only the catalog and answer on follow-ups. It gets all original pairs right and reverses every mirrored pair. The answer-blind script always picks the same matching row within a pair. The echo script returns 128 invalid outputs. All five summaries replayed from an installed wheel.

## What can still go wrong

An [independent audit](../tests/experiments/test_answer_use_audit.py) found that memorized row positions, visible sites, catalog, request and answer suffice for a perfect score without reading the table's code, color or shape columns. The question field also identifies the split code, so a script can solve every follow-up without the requested item. This test can detect sensitivity to the answer. It cannot establish that the target understood the table. The [previous model pilot](ambiguity-results.md) collected only one assigned answer per path and cannot supply the missing pairs.

A [separate control check](answer-controls.md) tests another shortcut. When the two sites always differ, reading just one matching row and switching on a mismatched answer gets every follow-up right. Mixing in tables where the routes agree exposes this rule. The additional controls use a separate design and leave the original results unchanged.

Masking one destination would still leave a shortcut. Every board has four EAST and four WEST destinations. In all 64 forced follow-ups, counting the other seven sites identifies the missing one. Masking the requested row also reveals its position. The [four-site history exercise](answer-maps.md#can-remembering-a-prediction-change-these-limits) shows a separate shortcut if requests share state.

Before testing new models, vary row positions and the association between question and code. Measure the best score possible when a script cannot see the request or its rows. Retain a separate check of reading and allowed actions. Register new tasks independently before drawing conclusions about generalization.
