# Rehearsing the family workflow

Run the [offline check](../scripts/check_family_workflow.py) from the checkout with standard Python. It requires no installed SHINX package, checkpoint or network connection.

```sh
python -I -S -B scripts/check_family_workflow.py
```

The check uses the four **existing public** ten-trial logs and event descriptions from the [counting study](comprehension.md). For each family it tries all four combinations of first letter and flag letter. Each combination stays fixed across both report truths and both review cues. The [renderer](../scripts/family_renderer.py) must reproduce the exact public wording. The [decoder](../scripts/family_decoder.py) must recover the log, counts, assignment, letter rule, verdict and answer. The rehearsal also checks that each block of four prompts remains complete and in order.

Separately, the check uses 32 zero bytes as a demonstration seed. It verifies the [proposed presentation shuffle](independent-families.md) before reading any content. Each combination occurs twice across eight public slots and once across four private slots. All slots stay empty. The demonstration seed is public and unsuitable for study draws.

A successful run reports 4 public families, 16 presentation blocks, 64 checked prompts and the 8 and 4 unfilled slots. It writes no packets. This checks software compatibility only. It provides no evidence about recruitment, source independence, reader agreement or holdout eligibility.

## Score disposable reader and pair decisions

These public fixtures group pairs by family with the correct report first. Preserve this order for replay only. It gives away the verdict by row number. A future handoff needs a [separate pair shuffle](review-schedule.md#what-the-order-of-post-lock-pairs-reveals) and a new issue record.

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

## Replay a synthetic pair deadline

The [closure exercise](../scripts/family_closure.py) adds a separate check
around the disposable scorer. Run `python -m pytest -q tests/experiments/test_family_closure.py`.
It starts with four complete scripted rounds. An artificial clock counts
whole seconds from batch release. For this exercise the deadline is
exclusive. A return at 1,209,599 seconds counts. At 1,209,600 seconds
(14 days) it is late, even if the pair worksheets were issued much later
than the batch. Agree on the boundary before registering a real study.

With one late clear reply, all 32 individual decisions remain exact.
Only 15 of 16 pair replies count and three of four families meet the
numerical gate. Passing all 16 replies straight to the underlying scorer
would give four of four. That scorer has no time or receipt input.

Before each synthetic handoff, call `lock(n, rounds, retained)` with
all round records through round n, the original issue receipt and the
prior round receipts in order. Save the new receipt before advancing.
Only a successful round 4 lock permits the pair step. An explicit decline
with a reason can lock and earns no exact credit. An omitted row stops
the lock. With no shared decisions, agreement remains undefined.

Keep the synthetic issue and four round receipts separately. At or after
the cutoff, take one snapshot of both ordered pair records, including
arrival times and any late rows known then. Within each record use
arrival order, retaining the original order for ties. Retain both reader receipts
and the combined closure receipt independently. An explicit empty record
documents zero returns. Never create reader submissions to fill a gap.
An absent record, missing receipt or alteration stops replay. Keep any
new late correspondence separately and never rebuild a missing receipt
from the available records.

This in-memory test assumes trusted records, relative times and receipt
retention. The fixture repeats the same issue IDs. It cannot distinguish
identical runs, prove chronology or detect complete replacement of the
records and receipts together. It exercises no private intake, live clocks,
reader authentication, independent storage or crash recovery.

### When two copies give the same counts

The closure tests also save two disposable copies in separate directories.
Both replay successfully in isolation. Both show 15/16 timely clear replies
and 3/4 families meeting the numerical gate. They contain identical decisions
in identical order. Only two arrival times differ by one second, placing
**different families** at the cutoff. The aggregate cannot tell the
coordinator which family failed.

Before acting on a result, require agreement on the original issue, round,
reader and combined closure receipts. Verify both copies against the
receipts. Stop on missing, partial or conflicting records. Never combine
the most favourable rows from different copies. If a retained receipt
arrives later, check the original snapshot at its original cutoff. A delay
in forwarding evidence cannot move an answer across the deadline.

This test uses one local account, synthetic decisions and an artificial
clock. The two directories simulate separate copies. They cannot establish
independent custody, a trustworthy clock or a reader's identity.
