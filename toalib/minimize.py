"""
minimize.py - DFA MINIMIZATION, implemented by hand (no library used).

THEORY
------
Two states p, q of a complete DFA are EQUIVALENT (p ≡ q) when, for every
string w, δ*(p, w) is final  <=>  δ*(q, w) is final.  Equivalence is an
equivalence relation, so it splits the states into disjoint classes; the
minimal DFA has exactly one state per class.  Both algorithms below compute
the same partition:

  1. HOPCROFT'S ALGORITHM  (partition refinement, O(n·|Σ|·log n))
        P = { F, Q \\ F };   W = { smaller of the two }
        while W not empty:
            A = remove one set from W
            for each symbol c:
                X = { s : δ(s, c) ∈ A }
                for each block Y in P that X splits (Y∩X ≠ ∅ and Y\\X ≠ ∅):
                    replace Y by Y∩X and Y\\X
                    if Y was in W: replace it there by both halves
                    else         : add the SMALLER half to W

  2. TABLE-FILLING (Myhill-Nerode / Moore, O(n²·|Σ|))
        mark (p,q) when exactly one of them is final            (distinguished by ε)
        repeat: mark (p,q) if some symbol c sends it to an already-marked pair
        unmarked pairs are equivalent  ->  merge them.

The DFA from the subset construction may be PARTIAL (the dead state is not
stored), so it is first completed with an explicit trap state "∅".
"""
from __future__ import annotations

from itertools import combinations
from typing import Dict, FrozenSet, List, Set, Tuple

from .dfa import DFA, complete


def _names(block) -> List[str]:
    return sorted(block, key=_natkey)


def _natkey(name: str):
    """Sort q2 before q10."""
    digits = "".join(ch for ch in name if ch.isdigit())
    return (0, int(digits), name) if digits else (1, 0, name)


# ==========================================================================
# 1. Hopcroft
# ==========================================================================
def hopcroft_partition(dfa: DFA) -> Tuple[List[FrozenSet[str]], List[dict]]:
    """Partition the states of a COMPLETE dfa. Returns (blocks, log)."""
    states = list(dfa.states)
    alphabet = dfa.alphabet
    log: List[dict] = []

    F = frozenset(s for s in states if s in dfa.finals)
    N = frozenset(s for s in states if s not in dfa.finals)
    P: List[FrozenSet[str]] = [b for b in (F, N) if b]          # current partition
    W: List[FrozenSet[str]] = []                                # work-list (splitters)
    if len(P) == 2:
        W.append(F if len(F) <= len(N) else N)
    elif len(P) == 1:
        W.append(P[0])

    # inverse transition function: inv[c][t] = { s : δ(s,c) = t }
    inv: Dict[str, Dict[str, Set[str]]] = {c: {s: set() for s in states} for c in alphabet}
    for s in states:
        for c in alphabet:
            inv[c][dfa.delta[s][c]].add(s)

    def show(part):
        return [_names(b) for b in sorted(part, key=lambda b: _natkey(_names(b)[0]))]

    log.append({"kind": "init", "partition": show(P),
                "text": f"Initial partition P = {{ F, Q∖F }} with F = {{{', '.join(_names(F))}}}"
                        f" and Q∖F = {{{', '.join(_names(N))}}}. "
                        f"Work-list W starts with the smaller block."})

    iteration = 0
    while W:
        A = W.pop(0)
        iteration += 1
        splits_this_round = []
        for c in alphabet:
            X: Set[str] = set()
            for t in A:
                X |= inv[c][t]
            newP: List[FrozenSet[str]] = []
            for Y in P:
                inter = Y & X
                diff = Y - X
                if inter and diff:
                    newP.extend([inter, diff])
                    if Y in W:
                        W.remove(Y)
                        W.extend([inter, diff])
                    else:
                        W.append(inter if len(inter) <= len(diff) else diff)
                    splits_this_round.append({
                        "symbol": c, "block": _names(Y),
                        "into": [_names(inter), _names(diff)]})
                else:
                    newP.append(Y)
            P = newP
        log.append({
            "kind": "round", "no": iteration, "splitter": _names(A),
            "splits": splits_this_round, "partition": show(P),
            "text": f"Round {iteration}: take splitter A = {{{', '.join(_names(A))}}} from W. "
                    + (f"{len(splits_this_round)} block(s) split."
                       if splits_this_round else "No block is split.")})

    blocks = sorted(P, key=lambda b: _natkey(_names(b)[0]))
    log.append({"kind": "done", "partition": show(blocks),
                "text": f"W is empty → the partition is stable: {len(blocks)} equivalence class(es)."})
    return blocks, log


# ==========================================================================
# 2. Table-filling
# ==========================================================================
def table_filling_partition(dfa: DFA) -> Tuple[List[FrozenSet[str]], dict]:
    """Myhill-Nerode table-filling on a COMPLETE dfa."""
    states = sorted(dfa.states, key=_natkey)
    alphabet = dfa.alphabet
    marked: Dict[Tuple[str, str], int] = {}           # pair -> round in which it was marked
    reason: Dict[Tuple[str, str], str] = {}

    def key(a, b):
        return (a, b) if _natkey(a) <= _natkey(b) else (b, a)

    rounds: List[dict] = []
    first = []
    for p, q in combinations(states, 2):
        if (p in dfa.finals) != (q in dfa.finals):
            marked[(p, q)] = 0
            reason[(p, q)] = "one is final, the other is not (distinguished by ε)"
            first.append([p, q])
    rounds.append({"round": 0, "marked": first,
                   "text": "Round 0: mark every pair made of one final and one non-final state."})

    changed = True
    r = 0
    while changed:
        changed = False
        r += 1
        newly = []
        for p, q in combinations(states, 2):
            if (p, q) in marked:
                continue
            for c in alphabet:
                a, b = dfa.delta[p][c], dfa.delta[q][c]
                if a != b and key(a, b) in marked:
                    marked[(p, q)] = r
                    reason[(p, q)] = f"on '{c}' it goes to ({a}, {b}), already distinguished"
                    newly.append([p, q])
                    changed = True
                    break
        if newly:
            rounds.append({"round": r, "marked": newly,
                           "text": f"Round {r}: mark pairs that reach an already-marked pair on some symbol."})
    rounds.append({"round": r + 1, "marked": [],
                   "text": "No new pair can be marked → every UNMARKED pair is equivalent."})

    # union-find over the unmarked pairs
    parent = {s: s for s in states}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for p, q in combinations(states, 2):
        if (p, q) not in marked:
            parent[find(p)] = find(q)
    groups: Dict[str, Set[str]] = {}
    for s in states:
        groups.setdefault(find(s), set()).add(s)
    blocks = sorted((frozenset(g) for g in groups.values()), key=lambda b: _natkey(_names(b)[0]))

    matrix = [{"a": p, "b": q, "round": marked.get((p, q)),
               "reason": reason.get((p, q), "equivalent (never marked)")}
              for p, q in combinations(states, 2)]
    return blocks, {"states": states, "rounds": rounds, "matrix": matrix}


# ==========================================================================
# Build the minimized DFA from a partition
# ==========================================================================
def build_minimized(full: DFA, blocks: List[FrozenSet[str]]) -> Tuple[DFA, List[dict]]:
    """Merge every block of equivalent states into ONE state m0, m1, ..."""
    block_of: Dict[str, FrozenSet[str]] = {s: b for b in blocks for s in b}

    # number the blocks in BFS order from the start block so m0 is the start state
    order: List[FrozenSet[str]] = []
    queue = [block_of[full.start]]
    while queue:
        b = queue.pop(0)
        if b in order:
            continue
        order.append(b)
        rep = _names(b)[0]
        for c in full.alphabet:
            nb = block_of[full.delta[rep][c]]
            if nb not in order:
                queue.append(nb)
    for b in blocks:                      # unreachable blocks (none expected) go last
        if b not in order:
            order.append(b)

    def is_trap(b):                       # non-final block that only loops to itself
        rep = _names(b)[0]
        return rep not in full.finals and all(block_of[full.delta[rep][c]] == b
                                              for c in full.alphabet) and bool(full.alphabet)

    order = [b for b in order if not is_trap(b)] + [b for b in order if is_trap(b)]   # trap last

    name = {b: f"m{i}" for i, b in enumerate(order)}
    delta: Dict[str, Dict[str, str]] = {}
    finals: Set[str] = set()
    info: Dict[str, List] = {}
    trap = None
    for b in order:
        n = name[b]
        rep = _names(b)[0]
        delta[n] = {c: name[block_of[full.delta[rep][c]]] for c in full.alphabet}
        if rep in full.finals:
            finals.add(n)
        info[n] = _names(b)
    for b in order:                       # trap block: non-final and only loops to itself
        n = name[b]
        if n not in finals and all(t == n for t in delta[n].values()):
            trap = n
    states = [name[b] for b in order]
    mdfa = DFA(states, list(full.alphabet), name[block_of[full.start]], finals, delta, info, trap)
    groups = [{"name": name[b], "members": _names(b), "merged": len(b) > 1} for b in order]
    return mdfa, groups


def minimize(dfa: DFA) -> dict:
    """Run BOTH algorithms, check they agree, and return everything the UI needs."""
    full = complete(dfa)
    h_blocks, h_log = hopcroft_partition(full)
    t_blocks, t_info = table_filling_partition(full)
    agree = {frozenset(b) for b in h_blocks} == {frozenset(b) for b in t_blocks}
    mdfa, groups = build_minimized(full, h_blocks)
    return {
        "completed_dfa": full,
        "added_trap": not dfa.is_complete(),
        "min_dfa": mdfa,
        "groups": groups,
        "hopcroft": {"steps": h_log, "partition": [_names(b) for b in h_blocks]},
        "table_filling": dict(t_info, partition=[_names(b) for b in t_blocks]),
        "agree": agree,
    }
