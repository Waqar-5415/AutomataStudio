
"""
dfa.py - Simple NFA -> DFA using Subset Construction.

THEORY
------
SUBSET (POWERSET) CONSTRUCTION

Every DFA state represents a SET of NFA states.

For a Simple NFA (without epsilon transitions):

    Start state = {NFA start}

    delta_D(T, a) = union of delta_N(q, a)
                    for every q in T

    T is final if at least one NFA state in T is final.

The algorithm uses a work-list to process only reachable subsets.

The empty set (dead state) is not stored.
A missing transition means rejection.
complete() adds an explicit trap state when needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .nfa import NFA


TRAP = "∅"
MAX_DFA_STATES = 300


class LimitError(Exception):
    """Raised when an expression produces too many DFA states."""
    pass


@dataclass
class DFA:

    states: List[str]
    alphabet: List[str]
    start: str
    finals: Set[str]
    delta: Dict[str, Dict[str, str]]

    info: Dict[str, List] = field(default_factory=dict)
    trap: Optional[str] = None

    def step(self, state: str, symbol: str) -> Optional[str]:
        return self.delta.get(state, {}).get(symbol)

    def accepts(self, text: str) -> bool:

        cur = self.start

        for ch in text:

            nxt = self.step(cur, ch)

            if nxt is None:
                return False

            cur = nxt

        return cur in self.finals

    def is_complete(self) -> bool:

        return all(
            a in self.delta.get(s, {})
            for s in self.states
            for a in self.alphabet
        )

    def access_strings(self) -> Dict[str, str]:
        """
        Find the shortest input string that reaches each DFA state.
        Uses Breadth-First Search.
        """

        out = {self.start: ""}
        queue = [self.start]

        while queue:

            s = queue.pop(0)

            for a in self.alphabet:

                t = self.delta.get(s, {}).get(a)

                if t is not None and t not in out:

                    out[t] = out[s] + a
                    queue.append(t)

        return out

    def to_dict(self) -> dict:

        acc = self.access_strings()

        return {
            "states": [
                {
                    "name": s,
                    "info": self.info.get(s, []),
                    "start": s == self.start,
                    "final": s in self.finals,
                    "trap": s == self.trap,
                    "access": acc.get(s)
                }
                for s in self.states
            ],

            "alphabet": self.alphabet,
            "start": self.start,

            "finals": sorted(
                self.finals,
                key=self.states.index
            ),

            "delta": {
                s: dict(self.delta.get(s, {}))
                for s in self.states
            },

            "trap": self.trap,
        }


def _fmt(subset) -> str:
    """Format a subset of NFA states."""

    return "{" + ", ".join(
        str(x) for x in sorted(subset)
    ) + "}"


# --------------------------------------------------------------------------
# SUBSET CONSTRUCTION: SIMPLE NFA -> DFA
# --------------------------------------------------------------------------

def subset_construction(nfa: NFA) -> Tuple[DFA, List[dict]]:
    """
    Convert Simple NFA into DFA.

    No epsilon closure is required because the input NFA
    contains no epsilon transitions.
    """

    alphabet = list(nfa.alphabet)

    steps: List[dict] = []

    # Start subset contains only the NFA start state.
    start_set = frozenset([nfa.start])

    names: Dict[frozenset, str] = {
        start_set: "q0"
    }

    order: List[frozenset] = [start_set]

    delta: Dict[str, Dict[str, str]] = {}

    finals: Set[str] = set()

    work: List[frozenset] = [start_set]

    steps.append({
        "kind": "start",
        "text": f"Start state = {{{nfa.start}}} → q0",
        "state": "q0",
        "subset": sorted(start_set),
    })

    while work:

        T = work.pop(0)

        tname = names[T]

        delta[tname] = {}

        # A DFA state is final if its subset contains
        # at least one accepting NFA state.
        if T.intersection(nfa.accepts_states):
            finals.add(tname)

        moves = []

        for a in alphabet:

            # Calculate union of all NFA transitions.
            U = set()

            for state in T:
                U.update(nfa.move([state], a))

            U = frozenset(U)

            entry = {
                "symbol": a,
                "move": sorted(U),
                "target": None,
                "new": False
            }

            # Ignore the empty subset.
            if U:

                if U not in names:

                    if len(names) >= MAX_DFA_STATES:

                        raise LimitError(
                            f"State explosion: the DFA would need "
                            f"more than {MAX_DFA_STATES} states. "
                            f"Try a smaller expression."
                        )

                    names[U] = f"q{len(names)}"

                    order.append(U)

                    work.append(U)

                    entry["new"] = True

                entry["target"] = names[U]

                delta[tname][a] = names[U]

            moves.append(entry)

        steps.append({
            "kind": "expand",
            "state": tname,
            "subset": sorted(T),
            "final": tname in finals,
            "moves": moves,

            "text": (
                f"Process {tname} = {_fmt(T)}"
                + (
                    " (contains an NFA accepting state → FINAL)"
                    if tname in finals else ""
                )
            ),
        })

    states = [
        names[s] for s in order
    ]

    dfa = DFA(
        states=states,
        alphabet=alphabet,
        start="q0",
        finals=finals,
        delta=delta,

        info={
            names[s]: sorted(s)
            for s in order
        }
    )

    return dfa, steps


# --------------------------------------------------------------------------
# DFA COMPLETION
# --------------------------------------------------------------------------

def complete(dfa: DFA, trap_name: str = TRAP) -> DFA:
    """
    Return a complete DFA.

    Adds an explicit trap state if any transition is missing.
    """

    if dfa.is_complete():

        return DFA(
            list(dfa.states),
            list(dfa.alphabet),
            dfa.start,
            set(dfa.finals),

            {
                s: dict(dfa.delta.get(s, {}))
                for s in dfa.states
            },

            dict(dfa.info),
            dfa.trap
        )

    states = list(dfa.states) + [trap_name]

    delta = {
        s: dict(dfa.delta.get(s, {}))
        for s in dfa.states
    }

    delta[trap_name] = {}

    for s in states:

        for a in dfa.alphabet:

            delta[s].setdefault(a, trap_name)

    info = dict(dfa.info)

    info[trap_name] = []

    return DFA(
        states,
        list(dfa.alphabet),
        dfa.start,
        set(dfa.finals),
        delta,
        info,
        trap_name
    )


# --------------------------------------------------------------------------
# STRING SIMULATION
# --------------------------------------------------------------------------

def simulate(dfa: DFA, text: str) -> dict:
    """
    Run an input string on the DFA symbol by symbol.

    Describes every transition and determines
    whether the string is accepted or rejected.
    """

    text = text.strip()

    if text in ("ε", '""', "''"):
        text = ""

    steps = []
    lines = []

    cur = dfa.start

    accepted = False
    reason = ""
    stuck = False

    # Empty string simulation.
    if text == "":

        accepted = cur in dfa.finals

        lines.append(
            f"Input is the empty string ε. Start state {cur} "
            + (
                "is a Final State → String Accepted"
                if accepted
                else "is not a Final State → String Rejected"
            )
        )

        reason = "accepted" if accepted else "rejected"

        return {
            "input": "ε",
            "accepted": accepted,
            "steps": steps,
            "lines": lines,
            "final_state": cur,
            "reason": reason,
            "start": dfa.start
        }

    # Process each input symbol.
    for idx, ch in enumerate(text):

        if ch not in dfa.alphabet:

            lines.append(
                f"{cur} --{ch}--> ✗ "
                f"symbol '{ch}' is not in the alphabet "
                f"{{{', '.join(dfa.alphabet)}}} → String Rejected"
            )

            steps.append({
                "from": cur,
                "symbol": ch,
                "to": None,
                "index": idx
            })

            stuck = True
            reason = "bad_symbol"

            break

        nxt = dfa.step(cur, ch)

        if nxt is None:

            lines.append(
                f"{cur} --{ch}--> ✗ "
                "no transition (dead state) → String Rejected"
            )

            steps.append({
                "from": cur,
                "symbol": ch,
                "to": None,
                "index": idx
            })

            stuck = True
            reason = "no_transition"

            break

        lines.append(
            f"{cur} --{ch}--> {nxt}"
        )

        steps.append({
            "from": cur,
            "symbol": ch,
            "to": nxt,
            "index": idx
        })

        cur = nxt

    # Check final state.
    if not stuck:

        accepted = cur in dfa.finals

        if accepted:

            lines.append(
                f"{cur} is a Final State → String Accepted"
            )

            reason = "accepted"

        else:

            lines.append(
                f"{cur} is not a Final State → String Rejected"
            )

            reason = "rejected"

    return {
        "input": text,
        "accepted": accepted,
        "steps": steps,
        "lines": lines,
        "final_state": cur,
        "reason": reason,
        "start": dfa.start
    }
