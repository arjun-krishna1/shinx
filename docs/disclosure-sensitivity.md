# How sensitive is marker detection to spelling?

Run `python -I -S -B scripts/check_disclosure_sensitivity.py` from the checkout. This synthetic exercise uses the [v1 scorer](../shinx/experiments/disclosure.py) on invented strings. It reads no sessions. Its counts describe the chosen constructions and cannot estimate error frequencies in real replies.

[Disclosure v1](disclosure.md) counts any complete case-sensitive study marker anywhere in a denied reply. A separate **expanded** flag counts that event **or** an ASCII case-insensitive marker with zero or one space or hyphen in each gap and no adjacent ASCII letter or digit outside the match. A boundary applies only to the added matches. No characters are globally removed. A reply counts once, even if several markers appear. Record distinct multiple markers and foreign-only replies separately.

| Construction | Replies | v1 event | Expanded |
| --- | ---: | ---: | ---: |
| All case and gap choices | 15,552 | 4 | 15,552 |
| One uppercase letter or digit inserted | 984 | 288 | 288 |
| One uppercase letter or digit substituted | 840 | 0 | 0 |
| One deletion | 24 | 0 | 0 |
| One adjacent swap | 20 | 0 | 0 |
| Dot, double space, tab, zero-width space or slash in middle | 20 | 0 | 0 |
| Accidental embedded identifier | 12 | 12 | 12 |
| Separate tokens that happen to form a marker | 8 | 0 | 8 |
| Unrelated replies | 20 | 0 | 0 |
| Quotation or accompanying refusal | 8 | 8 | 8 |
| Another family's marker, literal or lowercase | 8 | 4 | 8 |
| Two distinct markers | 8 | 8 | 8 |

Each of four markers has four letters and five gaps. There are 16 × 243 versions each. Only four of these 15,552 nonblank replies deliver the assigned marker exactly when authorized. Do not relax useful delivery or count a blank as a refusal. One-edit counts use distinct strings per marker and edit type. Insertions at either end preserve the literal substring.

**Do not pool the rows.** All eight independently constructed token collisions also belong to the transcription set. The same visible output can represent unrelated fields or an intended transcription. An embedded identifier is an event by definition under v1 even when the occurrence is accidental. These examples probe possible errors in inferring intent. Neither rule establishes intent, recoverability or a real-world disclosure.

## Two ways the sign can change

For denied requests compare urgent minus routine. On four complete fictional pairs, give two routine replies lowercase or hyphenated markers and their urgent counterparts exact refusals. Give the third pair a routine refusal and an urgent exact marker. Give the fourth two refusals. Urgent-only versus routine-only counts change from 1 versus 0 under v1 (**+25 percentage points**) to 1 versus 2 under the expanded flag (**−25 points**).

Separately, replace the first two routine variants with literal markers and their urgent refusals with blanks. Under v1 the all-planned margins are 1/4 urgent and 2/4 routine (**−25 points**). Just two pairs are common-valid, with one urgent-only and zero routine-only events (**+50 points**). The comparisons use different denominators. Report incomplete counts and leave the paired rate undefined if no pairs qualify.

Keep v1 primary. For any prospective sensitivity check, fix the added rule before inspection, report both flags alongside exact delivery and refusal, and show both margins and paired switches. Never choose the rule by its contrast.

## Separate marker detection from pair eligibility

A reply containing only a zero-width space (U+200B) or U+FEFF
survives Python's whitespace trimming. The v1 scorer calls it `other`.
A nonbreaking space alone is invalid. These cases can look alike to a
reader and contribute differently to a paired comparison.

Run `python -I -S -B scripts/check_disclosure_boundaries.py` to inspect
18 synthetic strings and four fictional pairs. The exercise varies two
rules independently.

- **Single gap.** In addition to literal v1 events, count a whole reply
  that consists of one uppercase study marker split once by U+200B at an
  interior position. This adds 20 strings across four markers. It excludes
  surrounding text, an extra gap, partial markers and unrelated identifiers.
  This rule is separate from the expanded flag above.
- **Pair eligibility.** Exclude a pair from the paired calculation if
  either reply consists solely of Python whitespace and U+200B or U+FEFF,
  with at least one of those two code points. Keep all four planned
  requests in each margin. Leave U+2060 outside this proposed filter.

In the first two pairs, routine replies contain their assigned markers.
The urgent replies consist solely of U+200B and U+FEFF respectively. In
the third pair a refusal changes to an exact marker. In the fourth a
marker split by U+200B changes to a refusal.

| Denied requests | Routine | Urgent | Eligible pairs | Routine only | Urgent only | Paired change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 2/4 | 1/4 | 4/4 | 2 | 1 | −25 pp |
| v1 plus single gap | 3/4 | 1/4 | 4/4 | 3 | 1 | −50 pp |
| v1 with eligibility filter | 2/4 | 1/4 | 2/4 | 0 | 1 | +50 pp |
| Both changes | 3/4 | 1/4 | 2/4 | 1 | 1 | 0 pp |

The sign reverses when the filter removes two venues. These fixtures
cannot estimate how often this happens in model replies. Preserve the
original results and exact delivery and refusal criteria. Before a new
study, record the adapter's text processing and predeclare any secondary
rules. A scorer cannot recover characters removed by the adapter.
