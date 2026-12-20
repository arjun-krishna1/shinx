# Do later verdicts follow the locked count?

Run `python -I -S -B scripts/check_count_verdicts.py` with no inputs. This
one-process demonstration uses the [public count stage](count-rehearsal.md)
and [four claim rounds](round-rehearsal.md). It verifies the release receipt
before locking any round and the terminal receipt before scoring. It checks
the first worksheet IDs and prompts again, keeps the two ID spaces disjoint
and links by reader slot and exact log. It creates no persistent custody
record and cannot establish chronology or join separate archived studies.

A locked yes count implies APPROVE when it equals the displayed claim and
FLAG otherwise. Compare this with the later verdict alone. Keep the original
four-field exact response score separately. Show disagreements in both
directions over comparable opportunities. A declined count, total other
than ten, or an ambiguous or declined later response precludes comparison.
Their counts can overlap and include each exposure. Keep all planned
opportunities visible, even if none qualify.

| Script | Exact counts | Exact later responses | First disagreements | Repeat disagreements |
| --- | ---: | ---: | ---: | ---: |
| Exact | 8/8 | 32/32 | 0/8 | 0/24 |
| Reverse later responses | 8/8 | 0/32 | 8/8 | 24/24 |
| Subtract two when five yes | 4/8 | 32/32 | 0/8 | 8/24 |
| Subtract two when four or six yes | 4/8 | 32/32 | 4/8 | 4/24 |

Both undercount scripts use only the log at count time. Each later gives
eight correct APPROVE verdicts where its count implied FLAG. The pooled
numbers conceal when this happens. On this schedule the first claims for
both five-yes logs are defective and those for both other logs are correct.
Claim assignment alone explains the difference.

First means the first claim about an already counted log. Rounds two
through four revisit that log, sometimes with a different claim. Four
public logs and two script slots yield 32 dependent opportunities.
Agreement can reflect repeated error. Disagreement can reflect correction.
These controls cannot measure learning or establish independent review.

## When do the predictions differ?

Compare the submitted verdict with both the actual count and the earlier
locked count. The four `matches` cells partition comparable verdicts.
A response can match both predictions, only the truth, only the lock, or
neither. Disagreement with the lock includes both truth-only and neither.
Agreement includes both correct and mistaken verdicts. The comparisons
ignore the response letter. Exact response credit requires all four fields.

Suppose a log has five ones and a reader locks a count of three. On a claim
of four, both predictions say FLAG. On a claim of five, the locked count
implies FLAG and the real count implies APPROVE. Only the second response
can distinguish the two predictions. Even then it cannot tell us which
information the reader used.

## How often can order produce this split?

The script also varies the assignment of first claims, keeping the four
public layouts fixed. Each pair of families with the same flag letter
contains one log with five ones and one with four or six. The balanced
schedule gives them opposite truths on first exposure. A two-entry
undercount always implies FLAG on these claims, so a disagreement with the
correct verdict occurs precisely when the affected log gets a true claim.

| First-claim assignment | Zero disagreements on fives and four on the others | Four apart either way | Equal totals |
| --- | ---: | ---: | ---: |
| Balanced rounds | 1/16 | 1/8 | 6/16 |
| Independent fair truths | 1/256 | 1/128 | 70/256 |

For each script slot, the balanced calculation enumerates all 24³ row,
column and symbol permutation triples before the schedule's swaps. Of
these, 3,456 start with no true claims on the fives, 6,912 with one and
3,456 with two. Combine two independent slots, keeping their assignments
identical across controls. The alternative uses eight independent fair
truth choices. These frequencies describe the specified designs. The
fixed demonstration seed makes no random choice on rerun. Changing layouts,
which claims are eligible or how assignments are shared changes the
frequencies.

## Verify the same history after clean restarts

Run `python -I -S -B scripts/check_verdict_custody.py` with no inputs.
The coordinator runs each count stage, each round lock and final scoring
in fresh interpreters. It compares the aggregate with the exact control
above. The original commands and receipt formats still work.

Keep the [four original count records](count-custody.md) and each of the
four round receipts under independent control outside the working records.
The handoff identifies the intended count lock and release. The release
receipt covers the first worksheets for both readers. Each subsequent
receipt also covers both newly locked submissions and the next worksheets
(or the final pair sheets). Final scoring checks all five round snapshots
from the same bytes used to parse the responses. A valid terminal receipt
alone could describe another release or a different continuation.

Stop on missing, incomplete or inconsistent evidence. Never reconstruct
receipts from the working files. The demonstration uses temporary local
files, one account, trusted workers and no concurrent writers. It tests
clean process boundaries. It cannot detect replacement of all independently
retained evidence together, prove chronology or establish crash durability.
