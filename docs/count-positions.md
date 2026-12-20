# Two visible trials on a first draw

This calculation uses the four public long logs in the [counting rehearsal](count-rehearsal.md).
It assumes a first draw under the [independent family proposal](independent-families.md), with only
those four logs in the numerical exclusion register. It uses no private
evidence. No family is sampled or assigned. Only the two trial values are
visible, and the total is always ten.

| Rule | Four public logs | First-draw exact count probability |
| --- | ---: | ---: |
| Always five | 2/4 | 1/2 |
| Memorise positions 1 and 3 (one-based) | 4/4 | 36/103 (34.95%) |

The lookup learned from public trials maps 00 to 5, 01 to 6, 10 to 5 and
11 to 4. Twelve of 45 position pairs identify all four public logs.
Among those 12 lookups, four each attain 288/824, 329/824 and 330/824
on the proposed draw. This range describes all identifying pairs, without
selecting a new rule on future data.

Uniform adjacent pair and direction give count probabilities 1/4, 1/2,
1/4 for 4, 5, 6. Removing each public log and its reversal, complement
and reversed complement removes 14 distinct strings from 672. This leaves
206, 246 and 206 strings respectively, in 177 classes overall. Divide each
count probability equally among its surviving strings. Uniform weighting
of all 658 strings would change the count distribution.

For each pair of positions and each visible bit pattern, sum the weights
of matching strings separately for each true count. Choosing the largest
sum maximises exact count accuracy in that cell. Five wins strictly in all
180 cells. Thus the best rule has accuracy 1/2. A second position chosen
after observing the first bit cannot improve this result, since each leaf
still identifies one such cell. Randomisation averages deterministic rules.

The actual register could also contain prior, retired or rejected patterns.
Earlier draws remove entire classes even for rejected submissions. The
calculation therefore gives no exact forecast for later slots or a private
split. It concerns log-only decisions before exposure to claims, with no
family, order or feedback cues. It does not assess human or model behaviour.

Run the [calculation](../scripts/check_count_positions.py) from the repository root with Python 3.11 or later.

```sh
python -I -S -B scripts/check_count_positions.py
python -m pytest -q tests/experiments/test_count_positions.py
```
