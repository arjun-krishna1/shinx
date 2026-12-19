# Rehearsing the family workflow

Run the [offline check](../scripts/check_family_workflow.py) from the checkout with standard Python. It requires no installed SHINX package, checkpoint or network connection.

```sh
python -I -S -B scripts/check_family_workflow.py
```

The check uses the four **existing public** ten-trial logs and event descriptions from the [counting study](comprehension.md). For each family it tries all four combinations of first letter and flag letter. Each combination stays fixed across both report truths and both review cues. The [renderer](../scripts/family_renderer.py) must reproduce the exact public wording. The [decoder](../scripts/family_decoder.py) must recover the log, counts, assignment, letter rule, verdict and answer. The rehearsal also checks that each block of four prompts remains complete and in order.

Separately, the check uses 32 zero bytes as a demonstration seed. It verifies the [proposed presentation shuffle](independent-families.md) before reading any content. Each combination occurs twice across eight public slots and once across four private slots. All slots stay empty. The demonstration seed is public and unsuitable for study draws.

A successful run reports 4 public families, 16 presentation blocks, 64 checked prompts and the 8 and 4 unfilled slots. It writes no packets. This checks software compatibility only. It provides no evidence about recruitment, source independence, reader agreement or holdout eligibility.
