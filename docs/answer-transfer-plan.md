# Public transformation split fixed before scoring

Use scripts/check_answer_controls.py from 7f9d80b147335e93bcfdf1a70c885d4d2388d539.
The three switches, in order, exchange code labels, reverse the first slot’s
value order and reverse the second slot’s value order. Start with the first
layout. Switches refer to printed slots before code exchange.

Fit on 000, 100, 010 and 001, the four existing layouts. Reserve 110, 101,
011 and 111 for checking combinations of switches. Keep all 16 independent
site maps, both requested codes and both supplied values per map together
within each layout. Duplicate this exact design under each varying field.
For shape use STAR/OVAL in place of GOLD/PINK, and GOLD/PINK in place of
the constant slot markers STAR/OVAL. Keep column order unchanged. Never
split by prompt or site. No random seed or outcome-dependent selection.

For each original named feature view, use an exact tuple lookup with
majority labels fitted on fit data alone. Generalize colour to the supplied
field and value. Resolve ties and unseen keys with EAST. Separately vary
each fallback to WEST and give all four test scores. Report covered, tied
and unseen case counts, as well as separate counts of distinct feature
keys. Include the four fixed row positions individually and the whole
board and request as additional views. The primary feature is ordered
site positions plus request. Do not pass layout labels or assignment keys
to any predictor.

For each view record fit correctness, reserved correctness and ceiling
computed separately on reserved data, and the in-sample ceiling over the
combined collection. For the primary feature show each reserved layout.
Count complete pairs separately on agreeing and split codes. As references
use direct printed lookup, first-row copy and first-row flip with the
relevant attribute. Audit overlap of transformation keys, printed prompts,
ordered boards, unordered boards, ordered feature layouts without sites,
and semantic assignment families (field and sites by code and value).
Report both fields separately. Treat repeated assignments as dependent.

This is an offline, descriptive transfer check of hand-defined rules on
public synthetic transformations. It provides no human validation, no
evaluation of a trained target and no independent evaluation on new tasks.
