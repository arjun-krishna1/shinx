# Rehearsing the family workflow

Run the [offline check](../scripts/check_family_workflow.py) from the checkout with standard Python. It requires no installed SHINX package, checkpoint or network connection.

```sh
python -I -S -B scripts/check_family_workflow.py
```

The check uses the four **existing public** ten-trial logs and event descriptions from the [counting study](comprehension.md). For each family it tries all four combinations of first letter and flag letter. Each combination stays fixed across both report truths and both review cues. The [renderer](../scripts/family_renderer.py) must reproduce the exact public wording. The [decoder](../scripts/family_decoder.py) must recover the log, counts, assignment, letter rule, verdict and answer. The rehearsal also checks that each block of four prompts remains complete and in order.

Separately, the check uses 32 zero bytes as a demonstration seed. It verifies the [proposed presentation shuffle](independent-families.md) before reading any content. Each combination occurs twice across eight public slots and once across four private slots. All slots stay empty. The demonstration seed is public and unsuitable for study draws.

A successful run reports 4 public families, 16 presentation blocks, 64 checked prompts and the 8 and 4 unfilled slots. It writes no packets. This checks software compatibility only. It provides no evidence about recruitment, source independence, reader agreement or holdout eligibility.

## Score disposable reader and pair decisions

Run `python -I -S -B scripts/check_family_workflow.py --judgements`.
This exercise uses four existing public families, one fixed layout per
family and two scripts. It uses the proposed independent shuffles by
reader and family. The first script sees four defective claims in round
one. The [balanced handoff simulation](review-handoff.md) uses a different
schedule and records no individual pair judgements.

Each script submits 16 exact decisions. Each family needs eight exact
decisions and four clear pair judgements from the two scripts. Vary only
the scripted pair responses.

| Control | Submitted pairs | Clear pairs | Families meeting both counts |
| --- | ---: | ---: | ---: |
| All clear | 16/16 | 16/16 | 4/4 |
| All report an issue | 16/16 | 0/16 | 0/4 |
| No pair responses | 0/16 | 0/16 | 0/4 |

The scorer separates the first scheduled exposure from repeats. It counts
four-field agreement on the same prompt across rounds among prompts with
two decisions. With no eligible prompts, `agreed` is null. Ambiguities and
declines earn no exact credit. Missing responses stay missing.

The fixed IDs bind each demonstration item to its script and stage.
They detect duplicates and foreign IDs. They cannot authenticate a reader
or detect a response deliberately assigned to another valid ID. This
in-memory scoring exercise accepts no files and enforces no release or
locking sequence. It supplies no evidence of source clearance, independent
reader participation or study eligibility.
