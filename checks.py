"""Small independent regression tests for the A268084 planning lemmas. Python 3.10+."""
from itertools import accumulate, product
from collections import defaultdict
from contextlib import redirect_stdout
from io import StringIO
import joins


def literal(w):
    """Use sorted strings for half equality. Types are (zeros, ones) per half."""
    out = defaultdict(list)
    for d in range(1, len(w)//2+1):
        for i in range(len(w)-2*d+1):
            a, b = w[i:i+d], w[i+d:i+2*d]
            if sorted(a) == sorted(b):
                out[a.count('0'), a.count('1')].append(i)
    return dict(out)


def intervals(w, left, right):
    """Union over all prefix columns for the substring w[left:right]."""
    h, s = [0], 0
    for bit in w:
        if bit == '1':
            s += 1
        else:
            h.append(s)
    r = len(h)-1
    h.append(s)
    result = set()
    for x in range(r//2+1):
        for i in range(r-2*x+1):
            for y in range(s//2+1):
                lo = max(h[i], h[i+x]-y, h[i+2*x]-2*y, left-i)
                hi = min(h[i+1], h[i+x+1]-y, h[i+2*x+1]-2*y, right-i-2*(x+y))
                if x+y > 0 and lo <= hi:
                    result.add((x, y))
    return result


def tight_join(w):
    p = [0, *accumulate(map(int, w))]
    marks = [i for i in range(0, len(w)+1, 2) if p[i]%2 == 0]
    m = len(marks)-2
    if marks[-1] != len(w) or m < 1:
        return None
    a, b = marks[1], marks[-2]
    s = literal(w[:b])
    return m if len(s) == m and s.keys() == literal(w[a:]).keys() else None


def test_joins():
    # Independent, unpruned enumeration of the entire joined word for m=1,2,3.
    full = defaultdict(set)
    for n in range(4, 17, 2):
        for bits in product('01', repeat=n):
            w = ''.join(bits)
            m = tight_join(w)
            if m and m <= 3 and n <= 4*(m+1):
                full[m].add(w)
    for m in (1, 2, 3):
        with redirect_stdout(StringIO()):
            assert full[m] == joins.search(m)
    # Note 2818974. Without the length cap, a join need not be a square.
    w = '0111000001111100000111110001'
    assert tight_join(w) == 5 and len(w) > 4*6
    assert sorted(w[:14]) != sorted(w[14:])


def test_paths():
    count = 0
    for n in range(1, 13):
        for bits in product('01', repeat=n):
            w = ''.join(bits)
            assert intervals(w, 0, n) == literal(w).keys()
            count += 1
            if n >= 7 and n%4 == 3:
                for d in range(5):
                    assert intervals(w, d, d+n-4) == literal(w[d:d+n-4]).keys()
    assert count == 8190
    # Disconnected row, repeated starts, and a trim-dependent witness.
    s = literal('110111000000011')
    assert {y for x,y in s if x == 1} == {0, 2} and len(s[1, 0]) == 6
    w = '1110001000011111000'
    s = literal(w)
    assert len(s) == 6 and s[2, 1] == [2, 6] and s[2, 0] == [7]
    assert all(intervals(w, d, d+15) == s.keys() for d in range(5))
    w = '100000110111001'
    assert (2, 3) in literal(w) and (2, 3) not in literal(w[:11])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit("Run without -O so assertions are active.")
    test_joins()
    print('PASS independent joins for m=1..3 and the overlength control')
    test_paths()
    print('PASS 8190 binary words through length 12, trim tests and regression examples')
