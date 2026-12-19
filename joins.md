# A direct attack using two overlapping windows

Write $S(V)$ for the set of pairs $(x,y)$ of counts of zeros and ones in a half of an abelian square in the binary word $V$, and $T(V)=|S(V)|$. The encoding $(d,u)=(x+y,y)$ used in [joins.py](joins.py) is equivalent. The target is $T(V)\ge\lfloor |V|/4\rfloor$. See the [solve plan](README.md) for how to finish both minima.

## P1 · Reduction on paper

This develops the parity observation in [main notes 2844872 and 2847725](https://lefttosolve.com/api/desk/board?problem=oeis-a268084&since=0) and the overlap argument in [lower-bound note 2818974](https://lefttosolve.com/api/desk/board?problem=oeis-a268084.R1.H2&since=0). Credit those arguments when formalizing.

Color each prefix, including the empty one, by the parities of its two letter counts. Aim to show that each color appears at most $T+1$ times. This stronger claim gives $n+1\le4(T+1)$, hence the target by integer rounding. Cut from first to last visit to a violating color. The resulting factor still violates the claim because all those visits become even-even and factor types persist in the larger word.

A **block** is a segment between consecutive even-even visits. The short possibilities are 00 and 11. Each longer block consists of a mixed pair, zero or more equal pairs, and a final mixed pair. Indeed at even positions the parities are equal, and a mixed pair toggles them. Take a shortest violating word $W$ across all colors. It starts and ends at even-even visits after the cut. One block cannot violate the claim. It has a repeated adjacent letter or it alternates with length a positive multiple of four.

Write $W=AUB$ with $m+1$ blocks, $m\ge1$, where $A,B$ are the outer blocks. Set $X=AU$ and $Y=UB$. The interior $U$ may be empty. Each proper factor with $b+1$ visits to one color has at least $b$ types by minimality. It follows that

$$m\le T(X),T(Y)\le T(W)\le m,\qquad S(X)=S(Y)=S(W).$$

Each other color has at most $m+1$ visits, since cutting first to last gives a proper factor. Counting all prefixes gives $|W|+1\le(m+2)+3(m+1)$, or $|W|\le4(m+1)$. Record the bounds on **every** proper factor for use if a stronger conjecture fails.

## P2 · The open join lemma

Take any $m\ge1$ and a word $AUB$ consisting of $m+1$ successive blocks as above, with $U$ containing $m-1$ blocks. Assume $|AUB|\le4(m+1)$, $S(AU)=S(UB)$ and $T(AU)=m$. **Prove there is a type in $S(AUB)\setminus S(AU)$.** Its occurrence has to use a letter from each outer block. This contradicts P1 and finishes the numerical lower bound. The following are increasingly weak proof goals.

1. Classify all such joins into the four families below.
2. Show $W$ is an abelian square. Its full half-length is too long to occur in either proper window.
3. Exhibit any new type. If this fails in general, add the proper-factor conditions from P1 and prove a contradiction for a shortest failure.

A word violating parity alone may satisfy the original bound. Test both before changing the main strategy.

### Families to explain, up to complement

| Joined word | Range | Length of each trim |
|---|---|---|
| $1^{2m+2}$ | $m\ge1$ | $2m$ |
| $11\,0^{2m-2}\,11$ | $m\ge2$ | $2m$ |
| $(1010)^{m+1}$ | $m\ge1$ | $4m$ |
| $1010\,0^{2m-2}\,0101$ | $m\ge1$ | $2m+2$ |

Each is a whole-word square. The first three have constant, two-run or alternating trims. In the fourth family the left trim is $101\,0^{2m-1}$. A mixed square must include both ones separated into different halves. Only the prefix 1010 works. The long zero run contributes $m-1$ types, and the other trim is its reversal. Directly counting blocks gives $m$ per trim. These families account for $2(26+25+13+25)=178$ shifts if the maximum **trim** length is 52, matching the reported count in note 2818974. Agreement of totals is evidence only. Our own run used a different cutoff.

### P3 · Work packages for arbitrary lengths

* **Equal and reversed trims.** If $X=Y$, the unique block decomposition makes all blocks identical. The average length bound gives block length 2 or 4. A block of length 4 consists of two mixed pairs. With an even number of blocks the halves agree literally. With an odd number the two halves each contain the same number of full blocks in counts and a half-block of the same weight. If $X$ is the reversal of $Y$, then $A$ is the reversal of $B$ by return positions, $U$ is a palindrome, and $W$ is an even palindrome. If either trim alternates, the other has no unary squares and alternates as well. They overlap for $m\ge2$. For $m=1$ both alternating blocks have length four and two ones. These cases already give the full square.
* **Long outer blocks.** Split by the ordered pair of outer lengths, starting with either exceeding four. A long block consumes excess length that must be paid by blocks of length two. For $p=m+1$ blocks one has $\sum_{|C|>4}(|C|-4)\le 2\#\{C:|C|=2\}$. Use the locations of those doubles in both alignments to force more types or different trim catalogues. A type lost in $U$ must have witnesses reaching both sides separately. Include $S(U)=S(X)$ as a separate case.
* **Short outer blocks.** Enumerate the six possible endpoint blocks of length two or four, reducing by reversal and bit swap. Keep $U$ arbitrary. Compare the first and last occurrence of each type which reaches a cut. Try proving any nonalternating pair has at most four constant runs per trim. A fifth run would have to give a differing type or a union with more than $m$ types. The four-run cap is **open**. If false, isolate the violating family, try any absolute run bound, or return directly to the new-type conclusion.
* **Fixed-run certificate.** A four-run bound on each trim gives at most eight runs in $W$. For a fixed number of runs, use their positive lengths as variables. Count even-even positions by segment, assigning each corner once. Choose three run segments for the three prefix points of a square. Two segments are parallel, fixing one displacement coordinate by division by one or two. Intersect the three shifted segments in each coordinate. This yields integer intervals in the other displacement, with only constant divisors. Merge intervals on each line and subtract horizontal–vertical intersections once. Split on parity and endpoint order to obtain linear integer cases. Prove $T(W)\ge m+1$ under the join assumptions or give explicit positive lengths breaking the proposed case. A fixed-run result for $\lfloor |W|/4\rfloor$ can be weaker when $|W|<4(m+1)$. Each certificate must replay in Lean or be replaced by a mathematical proof.

## P4 · How to falsify the shortcuts

Run `python3 joins.py 9`. The search takes all tight windows with $m$ blocks and length at most $4m+2$. The missing block is at least two letters long. It prunes only over-budget prefixes, length excess and excess returns. It joins on the **entire** shared substring and exact set, then checks the length cap and recomputes the types literally. The families are compared after the search. Observed window counts were 4, 10, 18, 36, 60, 98, 148, 220 and 302. There were 6 joins at $m=1$ and 8 at each subsequent $m$, all whole-word squares. [checks.py](checks.py) independently enumerates unpruned joined words for $m=1,2,3$.

Use `0111000001111100000111110001` from note 2818974 as a control. Its two trims share five types, yet the unequal halves have length 14. The word exceeds the six-block cap of 24. A search ignoring the cap must recover it.

For larger tests partition by $m$, outer lengths and endpoint bits. Enforce exact occurrence flags, each equivalent to the disjunction over all starts, and test for unequal whole halves first. Save the word, both cuts, all types and starting positions. A single unexpected join redirects the indicated lemma. An empty finite search cannot prove it.
