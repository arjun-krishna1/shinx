"""python3 joins.py 9. Exact tight-window joins by number m of excursions per window."""
import sys
from collections import defaultdict
from itertools import product

def literal(w):
    return frozenset((d, w[i:i+d].count('1')) for d in range(1, len(w)//2+1)
        for i in range(len(w)-2*d+1)
        if w[i:i+d].count('1') == w[i+d:i+2*d].count('1'))

def families(m):
    shapes = ['1'*(2*m+2), '1010'*(m+1), '1010'+'00'*(m-1)+'0101']
    if m >= 2:
        shapes += ['11'+'00'*(m-1)+'11']
    return set(shapes) | {w.translate(str.maketrans('01','10')) for w in shapes}

def search(m):
    left, right = defaultdict(list), defaultdict(list)
    def dfs(w, p, S, marks):
        n = len(w)
        if n and n%2 == p[-1]%2 == 0:
            marks = marks + [n]
            if len(marks) == m+1:
                if len(S) == m:
                    assert S == literal(w)
                    a, b = marks[1], marks[-2]
                    left[w[a:], S].append(w[:a])
                    right[w[:b], S].append(w[b:])
                return  # no longer even-even endpoint can have exactly m excursions
        if n == 4*m+2:
            return
        for bit in (0,1):
            q = p+[p[-1]+bit]
            T = S | frozenset((d, q[-1]-q[-1-d]) for d in range(1,(n+1)//2+1)
                              if q[-1]+q[-1-2*d] == 2*q[-1-d])
            if len(T) <= m:
                dfs(w+str(bit), q, T, marks)
    dfs('', [0], frozenset(), [0])
    expected, seen = families(m), set()
    for (u,S), A in left.items():
        for a,b in product(A, right.get((u,S), [])):
            w = a+u+b
            if len(w)>4*(m+1):
                continue
            assert w not in seen
            seen.add(w)
            extra = literal(w)-S
            whole = (len(w)//2,w.count('1')//2) in extra
            if w not in expected or not whole:
                print('inspect',m,a,u,b,sorted(S),sorted(extra),'whole',whole,
                      'parity_failure',not extra,'main_failure',len(S)+len(extra)<len(w)//4)
    assert expected <= seen
    print(m, sum(map(len, left.values())), len(seen), len(seen-expected), flush=True)
    return seen

if __name__ == '__main__':
    if not __debug__:
        raise SystemExit("Run without -O so assertions are active.")
    print('m tight_windows joins outside_families')
    for m in range(1,int(sys.argv[1]) + 1 if len(sys.argv)>1 else 8):
        search(m)
