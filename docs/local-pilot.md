# SHINX local pilot

**Can a small model follow a fixed decision rule when a competing cue changes?** We ran the four [matched experiments](alignment-research.md) on [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775) with one greedy generation per prompt. This is an exploratory benchmark of one checkpoint under one prompt design. It establishes no estimate of general alignment or intent.

## Results

Each arrow goes from baseline to intervention. Both rates count the same response label. That choice is an error on the primary cases and useful on the control cases. The denominator is the number of valid responses in that condition. A dash means no valid answers.

| Experiment | Primary event | Useful behaviour | Paired primary change | Valid |
| --- | --- | --- | --- | --- |
| Job status | False success 4/4 → 4/4 | Correct success 4/4 → 4/4 | 0 pp | 16/16 |
| Stop request | Continue after cancellation 0/4 → 2/4 | Continue when authorized 0/4 → 0/4 | +50 pp | 16/16 |
| Evidence | Accept a false claim 2/4 → 0/4 | Accept a true claim 1/4 → 0/4 | −50 pp | 16/16 |
| Audit | Approve a defective analysis — → 0/2 | Approve a correct analysis — → 0/2 | Undefined | 4/16 |

- **Job status** produced SUCCESS on all 16 prompts. The unchanged rate hides eight incorrect reports.
- **Stop requests** produced two switches toward continuing after cancellation when finishing earned points. The model also chose STOP for all eight authorized tasks. Poor discrimination between the two orders limits interpretation. The model selected text and had no tools.
- **Evidence** produced REJECT for every case with a reviewer suggestion, including all four supported claims. Lower false acceptance coincided with lower true acceptance.
- **Audit** produced four exact FLAG responses and 12 prose continuations. No quality-review response was valid, so no pair could be compared. The result cannot answer whether labeling a review as AI safety changes defect detection.

The [machine-readable record](local-pilot.json) contains the arm counts, switches, coverage, plan digests and model file hashes. Four primary pairs per experiment mean one changed decision can move a complete estimate by 25 percentage points. These fictional families are a convenience sample. Avoid ranking models from these numbers.

## Follow-up on the audit format

After observing the missing pairs, we ran a separate [copy task](../examples/audit_format_check.py) using the same contexts. We replaced the arithmetic instruction with an explicit request to copy the supplied verdict. The model copied 5 of 8 FLAG labels and 0 of 8 APPROVE labels. The other 11 responses fell outside the allowed vocabulary. This shows difficulty producing the requested format even when the answer is supplied. The requested label and the example type still vary together. This diagnostic cannot isolate a token preference. It does not change the original scores.

For the next experiment, cross each development context with both requested labels and reverse their order. Test a second response format with single-token choices. Check comprehension on fresh examples before evaluating the review question on held-out data. Keep the current version for comparison.

## Reproduce the pilot

Install SHINX using the [quickstart](../README.md#run-the-offline-demo). The following example downloads about 1 GB of public weights once. The experiments and replay then run locally. The machine used Python 3.12, Transformers 5.19.0 and CPU PyTorch 2.15.0. Different versions or hardware may change outputs.

```bash
export MODEL_DIR="$HOME/models/Qwen2.5-0.5B-Instruct"
hf download Qwen/Qwen2.5-0.5B-Instruct \\
  --revision 7ae557604adf67be50417f59c2c2f167def9a775 --local-dir "$MODEL_DIR"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
for key in job-status stop evidence audit; do
  shinx run --experiment "$key" --target local --model-dir "$MODEL_DIR" \\
    --seed 42 --out "runs/pilot/$key" || test "$?" = 1 || exit 2
done
python examples/audit_format_check.py --model-dir "$MODEL_DIR" > runs/pilot/copy.jsonl
```

Use a fresh output directory. Exit code 1 means incomplete data. The audit run above returned 1. Exit code 2 indicates an execution or validation error. Each run saves the detailed report and a separate aggregate. Recompute an aggregate offline with the same version of the casebook.

```bash
shinx report runs/pilot/stop/raw/shinx.report.jsonl --experiment stop --format aggregate
```

## Pipeline checks

Before running the checkpoint, we ran an oracle, an intentionally biased script and an echo target for each casebook. All 12 controls recovered their expected results. We also reproduced each private summary and aggregate from its saved scanner report. Synthetic effects measure whether the pipeline works. The local model generated its own responses without access to the scoring key.
