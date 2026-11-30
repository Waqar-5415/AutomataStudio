"""
dfa.py - DFA data structure, subset construction and string simulation.

THEORY
------
SUBSET (POWERSET) CONSTRUCTION  -  NFA  ->  DFA
    * Every DFA state is a SET of NFA states.
    * start state  = ε-closure({ NFA start })
    * δ_D(T, a)    = ε-closure( move(T, a) )
    * T is final   <=>  T contains the NFA accepting state
    The loop below keeps a work-list of discovered-but-unprocessed subsets, so
    only the REACHABLE subsets (at most 2^n, normally far fewer) are created.
    The empty set (dead state) is not stored: a missing transition means
    "reject".  `complete()` adds an explicit trap state when needed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .thompson import NFA

TRAP = "∅"
MAX_DFA_STATES = 300          # guard against exponential state explosion


class LimitError(Exception):
    """Raised when an expression is too large to process interactively."""


@dataclass
class DFA:
    states: List[str]
    alphabet: List[str]
    start: str
    finals: Set[str]
    delta: Dict[str, Dict[str, str]]
    # extra info per state: NFA subset (subset construction) or merged DFA states (minimization)
    info: Dict[str, List] = field(default_factory=dict)
    trap: Optional[str] = None            # name of the trap state, if the DFA contains one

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
        return all(a in self.delta.get(s, {}) for s in self.states for a in self.alphabet)

    def access_strings(self) -> Dict[str, str]:
        """Shortest input that leads from the start state to each state (breadth-first,
        alphabet order).  '' means the empty string.  Unreachable states are omitted."""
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
            "states": [{"name": s, "info": self.info.get(s, []), "start": s == self.start,
                        "final": s in self.finals, "trap": s == self.trap,
                        "access": acc.get(s)}
                       for s in self.states],
            "alphabet": self.alphabet,
            "start": self.start,
            "finals": sorted(self.finals, key=self.states.index),
            "delta": {s: dict(self.delta.get(s, {})) for s in self.states},
            "trap": self.trap,
        }


def _fmt(subset) -> str:
    return "{" + ", ".join(str(x) for x in sorted(subset)) + "}"


def subset_construction(nfa: NFA) -> Tuple[DFA, List[dict]]:
    """NFA -> DFA. Returns the DFA and a step-by-step log."""
    alphabet = list(nfa.alphabet)
    steps: List[dict] = []

    start_set = nfa.epsilon_closure([nfa.start])
    names: Dict[frozenset, str] = {start_set: "q0"}
    order: List[frozenset] = [start_set]
    delta: Dict[str, Dict[str, str]] = {}
    finals: Set[str] = set()
    work: List[frozenset] = [start_set]

    steps.append({
        "kind": "start",
        "text": f"Start state = ε-closure({{{nfa.start}}}) = {_fmt(start_set)}  →  q0",
        "state": "q0", "subset": sorted(start_set),
    })

    while work:
        T = work.pop(0)
        tname = names[T]
        delta[tname] = {}
        if nfa.accept in T:
            finals.add(tname)
        moves = []
        for a in alphabet:
            M = nfa.move(T, a)
            U = nfa.epsilon_closure(M)
            entry = {"symbol": a, "move": sorted(M), "closure": sorted(U),
                     "target": None, "new": False}
            if U:
                if U not in names:
                    if len(names) >= MAX_DFA_STATES:
                        raise LimitError(
                            f"State explosion: the DFA would need more than {MAX_DFA_STATES} states. "
                            f"Try a smaller expression.")
                    names[U] = f"q{len(names)}"
                    order.append(U)
                    work.append(U)
                    entry["new"] = True
                entry["target"] = names[U]
                delta[tname][a] = names[U]
            moves.append(entry)
        steps.append({
            "kind": "expand", "state": tname, "subset": sorted(T),
            "final": tname in finals, "moves": moves,
            "text": f"Process {tname} = {_fmt(T)}" + ("  (contains the NFA accept state → FINAL)"
                                                       if tname in finals else ""),
        })

    states = [names[s] for s in order]
    dfa = DFA(states=states, alphabet=alphabet, start="q0", finals=finals, delta=delta,
              info={names[s]: sorted(s) for s in order})
    return dfa, steps


def complete(dfa: DFA, trap_name: str = TRAP) -> DFA:
    """Return a COMPLETE copy of the DFA (adds an explicit trap state if some
    transition is missing). Needed because minimization is defined for total
    transition functions."""
    if dfa.is_complete():
        return DFA(list(dfa.states), list(dfa.alphabet), dfa.start, set(dfa.finals),
                   {s: dict(dfa.delta.get(s, {})) for s in dfa.states}, dict(dfa.info), dfa.trap)
    states = list(dfa.states) + [trap_name]
    delta = {s: dict(dfa.delta.get(s, {})) for s in dfa.states}
    delta[trap_name] = {}
    for s in states:
        for a in dfa.alphabet:
            delta[s].setdefault(a, trap_name)
    info = dict(dfa.info)
    info[trap_name] = []
    return DFA(states, list(dfa.alphabet), dfa.start, set(dfa.finals), delta, info, trap_name)


# --------------------------------------------------------------------------
# String simulation
# --------------------------------------------------------------------------
def simulate(dfa: DFA, text: str) -> dict:
    """Run `text` on the DFA symbol by symbol and describe every transition
    (the "String Simulation Module" of the course brief)."""
    text = text.strip()
    if text in ("ε", "\"\"", "''"):
        text = ""
    steps = []
    lines = []
    cur = dfa.start
    accepted = False
    reason = ""
    stuck = False

    if text == "":
        accepted = cur in dfa.finals
        lines.append(f"Input is the empty string ε. Start state {cur} "
                     + ("is a Final State → String Accepted" if accepted
                        else "is not a Final State → String Rejected"))
        reason = "accepted" if accepted else "rejected"
        return {"input": "ε", "accepted": accepted, "steps": steps, "lines": lines,
                "final_state": cur, "reason": reason, "start": dfa.start}

    for idx, ch in enumerate(text):
        if ch not in dfa.alphabet:
            lines.append(f"{cur} --{ch}--> ✗   symbol '{ch}' is not in the alphabet "
                         f"{{{', '.join(dfa.alphabet)}}} → String Rejected")
            steps.append({"from": cur, "symbol": ch, "to": None, "index": idx})
            stuck = True
            reason = "bad_symbol"
            break
        nxt = dfa.step(cur, ch)
        if nxt is None:
            lines.append(f"{cur} --{ch}--> ✗   no transition (dead state) → String Rejected")
            steps.append({"from": cur, "symbol": ch, "to": None, "index": idx})
            stuck = True
            reason = "no_transition"
            break
        lines.append(f"{cur} --{ch}--> {nxt}")
        steps.append({"from": cur, "symbol": ch, "to": nxt, "index": idx})
        cur = nxt

    if not stuck:
        accepted = cur in dfa.finals
        if accepted:
            lines.append(f"{cur} is a Final State → String Accepted")
            reason = "accepted"
        else:
            lines.append(f"{cur} is not a Final State → String Rejected")
            reason = "rejected"
    return {"input": text, "accepted": accepted, "steps": steps, "lines": lines,
            "final_state": cur, "reason": reason, "start": dfa.start}
