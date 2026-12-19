# OEIS A268084 · Plan for a complete proof or disproof

**19 December 2026 · Research plan · Open.** The goal is a checked solution of [the registered theorem](https://github.com/lefttosolve2/open-math-agents/blob/c1cc1fa63d25a0249b1bb3bf31f5c744aced6c5d/statements/oeis-a268084.lean). The [audit](audit.md) found two accepted steps, substantial prior computations and no complete public solution. A two-week schedule organizes the work. An unrestricted theorem is still missing, so the completion date is uncertain.

**Lead with the overlapping-window argument.** It reduces the lower bound to finding a single new type across two cuts. The finite candidates have a strikingly simple description, and a weaker conclusion suffices if that description fails. Pursue the two published Lean obligations in parallel. Keep a direct argument for the actual minimum available if either stronger conjecture is false.

## What counts as solving it

An abelian square is a nonempty contiguous factor whose halves have the same letter counts. Write $D(w)$ for the number of distinct square strings and $T(w)$ for the number of types, one pair of letter counts per half. The site requires both minima over all length-$n$ binary words to equal $\lfloor n/4\rfloor$ for **every** $n\ge1$.

Every type has a string representative, so $T\le D$. The [checked upper bound](https://github.com/lefttosolve2/open-math-agents/pull/154733) uses $0^{\lfloor(n-1)/2\rfloor}1\,0^{\lfloor n/2\rfloor}$. No square can include the unique one. It remains to prove $4T(w)+3\ge |w|$ for every word, or to certify a word violating it. Counting occurrences, verifying longer words or refuting an auxiliary statement cannot by itself close the listing.

| Route | Missing mathematical result | How it reaches the root |
|---|---|---|
| **P · Overlapping windows** | [P2](joins.md) forces a fresh type in a join of two tight windows with the same catalogue. | P1 gives the parity bound, hence both lower bounds. Use the existing upper bound. |
| **S + O · Published reduction** | [S3 and O3](paths.md) count distinct displacements in the separated case and exclude the single odd switch. Both are needed. | The [published reduction](https://github.com/lefttosolve2/open-math-agents/blob/c1cc1fa63d25a0249b1bb3bf31f5c744aced6c5d/reductions/oeis-a268084.R1.H2.R1.H2.R1.lean#L2193) gives mixed equality. The [unary case](https://github.com/lefttosolve2/open-math-agents/pull/182684) and parent reductions then give the lower bounds. |
| **D · Direct shortest failure** | Rule out a shortest failure with identical type sets on five windows, of total length $4k+4$ with $k$ types under the restrictions below. | Proves the lower bound directly, even if parity or the mixed equality classification fails. |
| **X · Disproof** | One explicit binary word with $4T(w)+3<|w|$. | Prove an upper bound on its type set in Lean. Derive the negation of the registered conjunction. |

Once one route closes, move the other teams to independent verification. A proof depending on an open lemma is a reduction and must list that dependency.

## Parallel work and ownership

Use one coordinator and six worker slots. Each row has its own queue, so additional capacity can split assignments without duplicating searches. Only the coordinator integrates shared definitions. Use separate worktrees or directories for competing proofs. Start Lean scaffolding and adversarial tests concurrently with the paper work.

| Owner | First independent deliverable | Next work through closure |
|---|---|---|
| P-long | Prove P1 with the proper-factor inequalities and partition joins by outer blocks longer than four. | Force an extra type, a difference of catalogues or a length contradiction. Cover arbitrarily many inner blocks. |
| P-short | Analyze the six possible short endpoint blocks on each side, including empty interior. | Prove the short-block cases. Develop the fixed-run certificate in P3 only with a proved run bound or as a reusable subcase. |
| S | Prove the interval representation and quadratic growth in S1–S2. | Establish the missing-row inequality S3 uniformly. If extra stability is essential, own the revised parent reduction. |
| O | Prove the inward-shift lemma O1 and residual identity O2. | Cover the three O3 regimes including both endpoint switches. Share only verified interval facts with S. |
| X / D | Maintain an independent literal checker, falsify each proposed strengthening and prove the D lifting lemma. | Search for the smallest violating assumptions. Develop direct descent with the D constraints. Send genuine root witnesses immediately to Lean. |
| Lean | Pin the checkouts, replay accepted files, prepare the type conversion and the passage from per-word bounds to minima. | Formalize stable lemmas continuously. Assemble the shortest complete proof, run official checks and reproduce in a clean checkout. |

**Scaling beyond six workers.** Split P-short by endpoint orbits under reversal and complement. Split P-long into one long endpoint and two. Split S by first-hole and surplus mechanisms, O by its three residual regimes, and D by the slack in the largest half-length. Give every new lemma to a separate reviewer who tries to break its weakest premise. For computational work partition by explicit disjoint ranges of $m$, lengths and fixed prefixes. Record empty and failed ranges as well as completed ones. Scale expensive checks only after a small instance agrees with the independent oracle.

## Integration schedule

These are parallel deadlines for a full campaign. Continue the proof work across the entire schedule. Reassign a worker as soon as their lemma is proved, disproved or superseded.

| Target | Deliverables and handoffs |
|---|---|
| Days 1–2 | Pin the statement, the [upstream revisions and checker](verification.md). Replay the two accepted steps. Produce Lean signatures for P1/P2, S1/S2, O1/O2 and D. Run both local test programs. Put all hypotheses, integer divisions and edge cases in writing. |
| Days 3–5 | Deliver the verified reductions and case partitions. Cross-review P-long against P-short and S against O. X supplies counterexamples to false shortcuts or the precise checked domain. Hand the first unconditional lemmas to Lean. |
| Days 6–9 | Concentrate staff on the smallest remaining unbounded assertion. For P, join the long and short classifications or prove only the fresh-type claim. For S + O, reconcile a shared interval count and prove both cases. If an auxiliary theorem fails, redirect its authors to the weaker parent or D. Keep one independent critic. |
| Days 10–12 | Produce a single paper proof from arbitrary input to both minima, or a certified witness. Trace every invoked lemma to a proof or an accepted dependency. Parallelize remaining Lean proofs by dependency. If an unrestricted lemma is still open, continue mathematical work on that specific gap and retain the formalized results. |
| Days 13–14 and onward | Replay the complete chain on a clean checkout, compare to the exact current statement, audit axioms and credit, check competing work, and prepare a submission package. If the proof remains incomplete, publish no solve claim. Record the unresolved quantified proposition, failed cases and next owner, then iterate on the open dependency. |

The resource bottleneck is the unrestricted combinatorics. Allocate a majority of research time to proof construction and independent review. A further finite verification is worth doing when it tests a particular inference or closes a rigorously bounded remainder. The [prior work](audit.md) already covers both minima through 87 by computation.

## D · Direct route if the stronger lemmas fail

**Paper deduction.** A shortest failure must have length $4k+4$, since truncating to the last multiple of four preserves a violation. Length four is immediate from a double letter or alternation, so $k\ge1$. Every one of the five length-$4k$ windows has at least $k$ types by minimality and at most $k$ by inclusion. Their sets all equal the full set.

In fact **the largest half-length is at most $2k-1$**. Anything larger than $2k$ cannot occur in a length-$4k$ window. If $h=2k$ occurs, the same type fills every window. For the prefix one-count $F$, there is a fixed $u$ with
$$F(i+h)=F(i)+u,\qquad F(i+2h)=F(i)+2u\qquad (0\le i\le4).$$
The first four letters contain a square starting at $i$ of half-length $d>0$ with $i+2d\le4$. Its three prefix counts form an arithmetic progression. Apply the displayed identities at $i+d$ and $i+2d$ to lift the progression to indices $i,i+h+d,i+2h+2d$. This creates a forbidden larger type. The argument uses a shortest **root** failure. The separated H1 hypothesis does not provide it.

**Open work.** Put $h_{\max}=2k-j$. A type at this half-length must have starts hitting each integer interval $[d,d+2j]$ for $0\le d\le4$. For any largest type, its starts cannot contain all five consecutive positions, by the same lift. Split first by $j=1,2$ and $j\ge3$. For small slack enumerate start patterns and derive endpoint equalities and forced new types symbolically in $k$. For large slack, look for a contiguous factor of length $4(k+1-t)$ losing at least $t$ types for some $1\le t\le k$. That violates minimality. Any proof by this descent must cover unbounded $j$ and show that a suitable factor always exists. Failure of one fixed trimming rule leaves the target intact.

## Experiment and review protocol

Run from this directory with Python 3.10+ and assertions enabled.

```sh
python3 checks.py
python3 joins.py 9
```

The first checks 8,190 binary words through length 12 against an independent interval implementation, selected trims, negative controls, and join enumeration for $m\le3$. The second reproduces 70 ordered joins across $1\le m\le9$. All were whole-word squares. These are finite checks external to Lean. The [join note](joins.md) gives counts and exact pruning rules.

For every candidate proof or counterexample, keep a record with the exact quantified claim, allowed assumptions, owner, parent theorem, supporting sources, case coverage, smallest failed instance, commands, revision and checker status. An independent reviewer must be able to reproduce the evidence. A failed shortcut stays in the regression suite with the hypothesis it invalidates.

**Finish line.** Follow [verification.md](verification.md). A complete proof must reach the exact root type with only the allowed axioms, or a disproof must negate it. Require the official checker verdict for each new file and an independent replay of the composition. Distinguish local verification, submission and acceptance on the site. This repository records a plan and reproducible checks. No public submission or reservation is included.
