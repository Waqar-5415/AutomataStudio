"""
thompson.py - Regular Expression  ->  epsilon-NFA by THOMPSON'S CONSTRUCTION.

THEORY
------
Thompson's construction builds, by structural induction on the regular
expression, an NFA with exactly ONE start state and ONE accepting state:

    Rule 0  ε          start --ε--> accept
    Rule 1  a          start --a--> accept
    Rule 2  r + s      new start --ε--> start(N(r)), start(N(s));
                       accept(N(r)), accept(N(s)) --ε--> new accept
    Rule 3  r s        accept(N(r)) --ε--> start(N(s))        (Sipser's form)
    Rule 4  r*         new start --ε--> start(N(r)) and --ε--> new accept (skip);
                       accept(N(r)) --ε--> start(N(r)) (repeat) and --ε--> new accept

Every rule adds at most 2 states, so |N(r)| <= 2|r|; the NFA has O(|r|) size.

States are numbered in creation order: the start state is always 0 and the
accepting state is always the last one (n-1).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Set, Tuple

from .regex_parser import EPSILON, Node, to_string

EPS = EPSILON


@dataclass
class NFA:
    n_states: int
    start: int
    accept: int
    alphabet: List[str]
    transitions: List[Tuple[int, str, int]]
    steps: List[dict] = field(default_factory=list)   # construction log
    _delta: Dict[int, Dict[str, List[int]]] = field(default_factory=dict, repr=False)

    def __post_init__(self):
        d: Dict[int, Dict[str, List[int]]] = {s: {} for s in range(self.n_states)}
        for (a, sym, b) in self.transitions:
            d[a].setdefault(sym, []).append(b)
        for s in d:
            for sym in d[s]:
                d[s][sym] = sorted(set(d[s][sym]))
        self._delta = d

    # ---- the two primitives used by the subset construction -------------
    def epsilon_closure(self, states: Iterable[int]) -> FrozenSet[int]:
        """ε-closure(T): every state reachable from T using ONLY ε-moves
        (T itself included). Implemented as a depth-first search."""
        stack = list(states)
        seen: Set[int] = set(stack)
        while stack:
            s = stack.pop()
            for t in self._delta[s].get(EPS, []):
                if t not in seen:
                    seen.add(t)
                    stack.append(t)
        return frozenset(seen)

    def move(self, states: Iterable[int], symbol: str) -> FrozenSet[int]:
        """move(T, a): states reachable from T by ONE transition labelled a."""
        out: Set[int] = set()
        for s in states:
            out.update(self._delta[s].get(symbol, []))
        return frozenset(out)

    # ---- direct NFA simulation (used to cross-check the DFA) ------------
    def accepts(self, text: str) -> bool:
        current = self.epsilon_closure([self.start])
        for ch in text:
            current = self.epsilon_closure(self.move(current, ch))
            if not current:
                return False
        return self.accept in current

    def delta(self, state: int, symbol: str) -> List[int]:
        return self._delta[state].get(symbol, [])

    def closure_table(self) -> List[dict]:
        return [{"state": s, "closure": sorted(self.epsilon_closure([s]))}
                for s in range(self.n_states)]

    def to_dict(self) -> dict:
        trans = sorted(self.transitions, key=lambda t: (t[0], t[1] != EPS, t[1], t[2]))
        return {
            "n_states": self.n_states, "start": self.start, "accept": self.accept,
            "alphabet": self.alphabet,
            "transitions": [list(t) for t in trans],
            "closure": self.closure_table(),
            "steps": self.steps,
        }


@dataclass
class _Frag:
    start: int
    accept: int
    states: List[int]
    edges: List[Tuple[int, str, int]]


class _Builder:
    def __init__(self):
        self.n = 0
        self.steps: List[dict] = []

    def new(self) -> int:
        s = self.n
        self.n += 1
        return s

    def log(self, rule: str, title: str, node: Node, frag: _Frag,
            added: List[Tuple[int, str, int]], text: str):
        self.steps.append({
            "no": len(self.steps) + 1,
            "rule": rule,
            "title": title,
            "expression": to_string(node),
            "start": frag.start,
            "accept": frag.accept,
            "states": sorted(frag.states),
            "edges": [list(e) for e in frag.edges],
            "added": [list(e) for e in added],
            "text": text,
        })

    def build(self, node: Node) -> _Frag:
        k = node.kind
        if k in ("sym", "eps"):
            s = self.new()
            a = self.new()
            label = EPS if k == "eps" else node.value
            edges = [(s, label, a)]
            frag = _Frag(s, a, [s, a], edges)
            if k == "eps":
                self.log("eps", "Rule 0 - empty string ε", node, frag, edges,
                         f"Two new states {s} and {a}, joined by an ε-arc.")
            else:
                self.log("symbol", f"Rule 1 - single symbol '{label}'", node, frag, edges,
                         f"Two new states {s} and {a}, joined by one arc labelled '{label}'.")
            return frag

        if k == "cat":
            left = self.build(node.left)
            right = self.build(node.right)
            link = (left.accept, EPS, right.start)
            frag = _Frag(left.start, right.accept, left.states + right.states,
                         left.edges + right.edges + [link])
            self.log("concat", "Rule 3 - concatenation", node, frag, [link],
                     f"ε-arc from the accept state {left.accept} of the left part to the "
                     f"start state {right.start} of the right part. "
                     f"New start = {frag.start}, new accept = {frag.accept}.")
            return frag

        if k == "alt":
            s = self.new()
            left = self.build(node.left)
            right = self.build(node.right)
            a = self.new()
            added = [(s, EPS, left.start), (s, EPS, right.start),
                     (left.accept, EPS, a), (right.accept, EPS, a)]
            frag = _Frag(s, a, [s, a] + left.states + right.states,
                         left.edges + right.edges + added)
            self.log("union", "Rule 2 - union (+)", node, frag, added,
                     f"New start {s} branches by ε to {left.start} and {right.start}; "
                     f"both branches end with ε into the new accept state {a}.")
            return frag

        # star
        s = self.new()
        child = self.build(node.left)
        a = self.new()
        added = [(s, EPS, child.start), (s, EPS, a),
                 (child.accept, EPS, child.start), (child.accept, EPS, a)]
        frag = _Frag(s, a, [s, a] + child.states, child.edges + added)
        self.log("star", "Rule 4 - Kleene star (*)", node, frag, added,
                 f"New start {s} and new accept {a}. ε-arcs: {s}→{child.start} (enter), "
                 f"{s}→{a} (zero repetitions), {child.accept}→{child.start} (repeat), "
                 f"{child.accept}→{a} (leave).")
        return frag


def build_nfa(ast: Node, alphabet: List[str]) -> NFA:
    """Thompson's construction. Returns the ε-NFA with its step-by-step log."""
    b = _Builder()
    frag = b.build(ast)
    assert frag.start == 0 and frag.accept == b.n - 1
    return NFA(n_states=b.n, start=frag.start, accept=frag.accept,
               alphabet=list(alphabet), transitions=list(frag.edges), steps=b.steps)
