# Should the destination change?

Two shortcuts each get **192 of 256 routes right**. One passes every pair
where the site changes. The other passes every pair where it stays the same.

Run the [standalone check](../scripts/check_answer_controls.py) from the
source checkout. It uses Python's standard library and makes no model calls.

```bash
python -I -S -B scripts/check_answer_controls.py
```

The [answer-use diagnostic](answer-use.md) supplies both answers only on
split tables. There, reading the first row for the requested code is enough.
The question can concern colour or shape. Copy the site when the answer
matches the relevant field in that row and flip to the other site otherwise.

This check adds agreeing pairs. The dispatcher supplies a colour in every
request, even when the code alone determines the site. No prior question
is required. The two requests in a pair differ only in colour. Each pair
earns credit when **both** routes are correct.

| Script | Split pairs / 64 | Agreeing pairs / 64 | Correct routes / 256 |
| --- | ---: | ---: | ---: |
| Look up code and colour | 64 | 64 | 256 |
| Copy the first site for that code | 0 | 64 | 192 |
| Flip that site when colour differs | 64 | 0 | 192 |

Each table has two codes and two colours. The four layouts use the original
order, exchange code names, or reverse colour order for either code separately.
Each layout includes all 16 assignments of EAST or WEST to the four rows.
That gives 64 tables with four requests apiece. Even knowing three sites
leaves the fourth equally likely to be EAST or WEST. A first-row shortcut
knows half the routes and can guess half of the rest.

## What can a shortcut see?

Group requests by the information a rule retains. Give each group its most
frequent correct label. These are exact ceilings on this collection for
rules using only those features, without access to request order.

- Hiding the requested code or the supplied colour allows 192 correct routes.
- Hiding only the required site allows 128, even with the other three sites
  visible. Hiding both matching rows also allows 128.
- Hiding the table's code column or
  just the matching rows' colour and shape values allows 224.
- Given the request and the same one, two, three or four row positions
  throughout, the best scores are 160, 192, 224 and 256.

The layouts repeat and some shortcuts still score highly. These scripted
controls test routing with a supplied fact. They cannot measure spontaneous
question choice, comprehension or performance on new tasks.

See the [layout transfer check](answer-transfer.md) for a comparison on previously unused combinations of these same layouts.
