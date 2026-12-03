"""
nfa.py - Regular Expression -> Simple NFA (without epsilon transitions).

The NFA is built directly with Glushkov's position construction.
Each occurrence of an input symbol in the regular expression receives one
state, plus one initial state.  The construction uses nullable, firstpos,
lastpos and followpos, so no intermediate Thompson states or epsilon edges
are created.

The module name is retained for compatibility with the rest of the project.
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
    finals: Set[int]
    alphabet: List[str]
    transitions: List[Tuple[int, str, int]]
    steps: List[dict] = field(default_factory=list)
    _delta: Dict[int, Dict[str, List[int]]] = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.n_states < 1 or not 0 <= self.start < self.n_states:
            raise ValueError("NFA must contain a valid start state")
        if any(not 0 <= state < self.n_states for state in self.finals):
            raise ValueError("NFA accepting state is out of range")

        d = {state: {} for state in range(self.n_states)}
        for source, symbol, target in self.transitions:
            if not (0 <= source < self.n_states and 0 <= target < self.n_states):
                raise ValueError("NFA transition references an invalid state")
            if symbol == EPS:
                raise ValueError("Simple NFA cannot contain epsilon transitions")
            d[source].setdefault(symbol, []).append(target)
        for state in d:
            for symbol in d[state]:
                d[state][symbol] = sorted(set(d[state][symbol]))
        self._delta = d

    def move(self, states: Iterable[int], symbol: str) -> FrozenSet[int]:
        """Return all states reachable by one input-symbol transition."""
        result: Set[int] = set()
        for state in states:
            if state not in self._delta:
                raise ValueError(f"Unknown NFA state: {state}")
            result.update(self._delta[state].get(symbol, []))
        return frozenset(result)

    def accepts(self, text: str) -> bool:
        """Simulate this nondeterministic finite automaton."""
        current = {self.start}
        for symbol in text:
            current = set(self.move(current, symbol))
            if not current:
                return False
        return bool(current & self.finals)

    @property
    def accepts_states(self) -> Set[int]:
        return self.finals

    @property
    def accept(self) -> int:
        """Compatibility accessor for code expecting one accepting state."""
        return min(self.finals) if self.finals else -1

    def delta(self, state: int, symbol: str) -> List[int]:
        return self._delta[state].get(symbol, [])

    def to_dict(self) -> dict:
        return {
            "n_states": self.n_states,
            "start": self.start,
            "accepts": sorted(self.finals),
            "alphabet": self.alphabet,
            "transitions": [list(edge) for edge in sorted(self.transitions)],
            "steps": self.steps,
        }


def _position_data(node: Node):
    """Annotate the syntax tree with Glushkov position information."""
    next_position = 1
    symbols: Dict[int, str] = {}
    followpos: Dict[int, Set[int]] = {}

    def visit(current: Node):
        nonlocal next_position
        kind = current.kind

        if kind == "sym":
            position = next_position
            next_position += 1
            symbols[position] = current.value
            followpos[position] = set()
            return False, {position}, {position}

        if kind == "eps":
            return True, set(), set()

        if kind == "alt":
            nullable_l, first_l, last_l = visit(current.left)
            nullable_r, first_r, last_r = visit(current.right)
            return (nullable_l or nullable_r,
                    first_l | first_r,
                    last_l | last_r)

        if kind == "cat":
            nullable_l, first_l, last_l = visit(current.left)
            nullable_r, first_r, last_r = visit(current.right)
            for position in last_l:
                followpos[position].update(first_r)
            first = first_l | first_r if nullable_l else first_l
            last = last_l | last_r if nullable_r else last_r
            return nullable_l and nullable_r, first, last

        if kind == "star":
            nullable_child, first_child, last_child = visit(current.left)
            for position in last_child:
                followpos[position].update(first_child)
            return True, first_child, last_child

        raise ValueError(f"Unknown syntax-tree node: {kind}")

    nullable, firstpos, lastpos = visit(node)
    return nullable, firstpos, lastpos, symbols, followpos


def build_nfa(ast: Node, alphabet: List[str]) -> NFA:
    """Build an epsilon-free NFA directly from a regular-expression AST.

    State 0 is the initial state. Every symbol occurrence in the expression
    is assigned a distinct state (1..m). Transitions from state 0 go to
    firstpos; transitions from a symbol-position state go to its followpos.
    The initial state is accepting exactly when the expression is nullable.
    """
    nullable, firstpos, lastpos, symbols, followpos = _position_data(ast)
    transitions: Set[Tuple[int, str, int]] = set()

    for position in firstpos:
        transitions.add((0, symbols[position], position))

    for position, destinations in followpos.items():
        for destination in destinations:
            transitions.add((position, symbols[destination], destination))

    finals = set(lastpos)
    if nullable:
        finals.add(0)

    nfa = NFA(
        n_states=len(symbols) + 1,
        start=0,
        finals=finals,
        alphabet=list(alphabet),
        transitions=sorted(transitions),
    )

    nfa.steps.append({
        "no": 1,
        "rule": "glushkov_position_construction",
        "title": "Build the simple NFA (position construction)",
        "expression": to_string(ast),
        "start": nfa.start,
        "accept": ", ".join(map(str, sorted(nfa.finals))),
        "states": list(range(nfa.n_states)),
        "edges": [list(edge) for edge in nfa.transitions],
        "text": (
            f"Glushkov construction: nullable={str(nullable).lower()}, "
            f"firstpos={sorted(firstpos)}, lastpos={sorted(lastpos)}. "
            f"Each symbol occurrence has one state; followpos determines "
            f"the transitions. The resulting NFA has {nfa.n_states} states "
            "and no epsilon transitions."
        ),
    })
    return nfa
