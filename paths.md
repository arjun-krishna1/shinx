# Closing the published path reduction

The [pinned reduction by LRC07](https://github.com/lefttosolve2/open-math-agents/blob/c1cc1fa63d25a0249b1bb3bf31f5c744aced6c5d/reductions/oeis-a268084.R1.H2.R1.H2.R1.lean#L1891-L1944) needs **both** H1 and H2. Here S denotes the separated case and O the odd switch. These notes give starting paper deductions. The global estimates in S3 and O3 remain open. The [Lean instructions](verification.md) explain where to file each result.

## I · One counting library

Orient the word with $r$ zeros and $s\le r$ ones, $r+s=4k+3$. The prefix path moves one unit right on zero and up on one. Column $i$ runs from $h(i)$ to $h(i+1)$, with $h(0)=0,h(r+1)=s$. A type $(x,y)$ is a nonzero displacement between three equally spaced path points. Vertical and horizontal types both count.

For $0\le i\le r-2x$, let $I(i,x)$ contain the integers $y\ge0$, excluding $x=y=0$, such that

$$\max_{j=0,1,2}\{h(i+jx)-jy\}\le\min_{j=0,1,2}\{h(i+jx+1)-jy\}.$$

The maximum is a valid starting height. Conversely any witness height lies between those bounds. For the length-$(4k-1)$ window starting at $d$ include $d-i$ in the maximum and $d+4k-1-i-2(x+y)$ in the minimum. Use signed arithmetic. Each constraint is linear for fixed columns, so each $I$ is an integer interval, possibly empty. Compare [interval_hit](https://github.com/lefttosolve2/open-math-agents/blob/c1cc1fa63d25a0249b1bb3bf31f5c744aced6c5d/reductions/oeis-a268084.R1.H2.R1.H2.R1.lean#L1294).

Define $B_x=\bigcup_i I(i,x)$, $C_x=|B_x|$, $R=\lfloor r/2\rfloor$ and $G=\max_i(h(i+1)-h(i))$. We have $C_0=\lfloor G/2\rfloor$ and every $y\le\lfloor s/2\rfloor$. Use the sum of $C_x$ over $0\le x\le R$. Merge before counting. For five-window stability compare **unions** for each window. Starts may vary.

## S · Strict separation, hypothesis H1

H1 supplies a positive $a\le k$ with $2h(i+a+1)<h(i)+h(i+2a)$ at every eligible $i$, constraints on stretches of equal gaps, and a repeated gap separated by another value. It does **not** assume five-window stability, minimality of $a$ or the second projection's first hole. The required bound is more than $k$ distinct pairs.

**S1. Exact accounting.** Let $M$ count empty positive rows through $R$. Since every other such row contributes one plus its excess, the goal is equivalent to

$$M\le R-k-1+\lfloor G/2\rfloor+\sum_{x=1}^{R}\max(0,C_x-1).$$

The first term is nonnegative since $r\ge2k+2$. This closes profiles with $M\le R-k-1+\lfloor G/2\rfloor$. If $m$ is the first empty positive row then $m-1+\lfloor G/2\rfloor>k$ also suffices. Separation at $a$ need not hold at $m$.

**S2. Growth and disjointness on paper.** For $q\ge1$ and $i+2qa\le r$, choose arbitrary heights in columns $i,i+a,\ldots,i+2qa$. Consecutive differences increase by at least one by strict separation. Each of the last $q$ differences exceeds its partner in the first $q$ by at least $q$. Choose the two lowest endpoints and highest middle point to get

$$h(i)+h(i+2qa)\ge 2h(i+qa+1)+q^2.$$

Thus each multiple $qa\le R$ is missing. For $d=qa=2x$, $u\in I(i,x)$ and $v\in I(i+d,x)$, the endpoint inequalities imply

$$2(v-u)\ge h(i+2d)+h(i)-2h(i+d+1)\ge q^2.$$

These intervals are ordered and disjoint. This supplies extra count only when the intervals are populated. For neighboring $x$ use the direct lower bound $h(i+d+2x)-h(i+d+1)-h(i+2x+1)+h(i)$ for $2(v-u)$, checking both index ranges.

**S3. Open allocation theorem.** Try to assign the missing rows to the $R-k-1$ free positions, vertical types and surplus labels $(x,j)$ with $2\le j\le C_x$. Construct a restricted neighborhood around half of each hole using S2, then prove enough distinct positions for every subset of holes, or supply a greedy assignment with an invariant. Prove existence of the intervals before charging them. Apply the sign analysis to other holes individually. Reflection can normalize a uniform negative sign. A sign switch requires its own treatment. A complete bipartite matching formulation by itself is the original inequality.

Search for failures of each local allocation on weak compositions of $s$ into $r+1$ column gaps. Check the exact H1 predicates, including the longest permitted stretch of each gap under each cutoff. Record a failing allocation separately from a failing cardinality bound. If stability is essential, replace the reduction at [eliminate_stable](https://github.com/lefttosolve2/open-math-agents/blob/c1cc1fa63d25a0249b1bb3bf31f5c744aced6c5d/reductions/oeis-a268084.R1.H2.R1.H2.R1.lean#L2110) and prove the mixed parent, carrying all stronger hypotheses through reversal. This changes the theorem to be filed.

## O · Odd switch, hypothesis H2

At the exceptional start $z$ the two endpoint columns are singletons with heights $L=h(z)$ and $U=h(z+2a)=L+2u+1$. Column $z+a$ contains $L+u,L+u+1$. H2 supplies both first holes $a,b$, five-window stability, a type set of size $k$ and additional constraints. Allow $z=0$ and $z+2a=r$. Neither arm on its own is guaranteed to satisfy H1.

**O1. Forced row on paper.** Put $P(d)=h(z+d+1)-L$ and $Q(d)=U-h(z+2a-d)$ for $0\le d\le a$. Both start at zero and reach at least $u+1$. Take the first $D$ with $P(D)+Q(D)>0$. At this offset the two columns are $[L,L+P(D)]$ and $[U-Q(D),U]$. If the left column rose, take endpoints at heights $L+1,U$. Otherwise take $L,U-1$. The midpoint lies in the central column. Hence $(a-D,u)$ is a type whenever nonzero. This excludes $b=u$ since $b>0$.

More generally, move both endpoint heights toward each other by $j$, then one of them by one extra unit. This gives distinct $(a-D,u-j)$ whenever $0\le j\le\min(u,P(D),Q(D))$, $j<\max(P(D),Q(D))$ and the type is nonzero. The midpoint remains one of the two central heights. When $D=a$ these types were already counted in the vertical row.

**O2. Exact residual.** Since $a$ is the first empty positive row, a size-$k$ set forces

$$\sum_{1\le x<a}(C_x-1)+\sum_{a<x\le R} C_x=k-a+1-\lfloor G/2\rfloor=:E.$$

Negative $E$ is impossible. When $D<a$, O1 contributes at least $\min(u,P(D),Q(D),\max(P(D),Q(D))-1)$ extra types to this sum. More than $E$ gives a contradiction.

**O3. Open contradiction.** Split into $D=a$ (two horizontal arms meeting a vertical column), $D<a,E=0$ and $D<a,E>0$. For each, seek a union of extra intervals of size at least $E+1$ or a type absent from one of the five trims. On each strict side use S2 only where all the needed comparisons stay on that side. Compute exact overlap with O1. Use the second missing count to reject any forced row hitting $b$. When relaxing $|T|=k$ in diagnostics, measure the actual left side minus $E$. Keep the odd singleton and both boundary switches. No bound of $E+1$ is known here.

## Regression fixtures

[checks.py](checks.py) compares interval unions with literal enumeration. The following examples constrain any proof.

* `110111000000011` has $B_1=\{0,2\}$. The type $(1,0)$ occurs six times. Filling holes or adding per-start counts overcounts.
* `1110001000011111000` has the same six types in each length-15 window. The starts for $(2,1)$ are 2 and 6. Neither lies in all five windows as a valid witness. Here $k=4$ and the size condition fails.
* `100000110111001` satisfies H1 at $a=3$ and loses $(2,3)$ in its first length-11 window. It tests accidental import of stability.
* `110000011100001` at $a=3$ gives two strict positive comparisons, an odd singleton and a strict negative comparison. The singleton has endpoint sum 7 and doubled middle values 4, 6, 8, 10. A real-valued relaxation would incorrectly accept it.
