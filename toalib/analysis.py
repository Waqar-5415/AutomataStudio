"""
analysis.py - Runs the complete pipeline  RE -> NFA -> DFA -> minimal DFA
and packages everything (tables, logs, verification) as plain JSON-able dicts.

    parse (regex_parser)  ->  simple NFA (Glushkov position construction)  ->  subset construction (dfa)
    ->  Hopcroft / Table-filling (minimize)  ->  verification (this file)
"""
from __future__ import annotations

import itertools
import re
from typing import Dict, List, Optional

from .config import EXPRESSION, is_supported
from .dfa import DFA, LimitError, complete, simulate, subset_construction
from .minimize import minimize
from .regex_parser import RegexError, parse, to_python_re, to_tree
from .nfa import EPS, NFA, build_nfa



# --------------------------------------------------------------------------
# Gate: this analyzer is built for ONE expression (config.EXPRESSION)
# --------------------------------------------------------------------------
def gate(regex: str):
    """Return None when `regex` may be processed, otherwise an error dict.
    1. malformed expressions get their normal friendly syntax message
       (missing parenthesis, a++b, ...), with the exact position;
    2. well-formed but DIFFERENT expressions are rejected as 'other_expression'."""
    try:
        parse(regex)
    except RegexError as e:
        d = e.to_dict()
        if e.code == "empty":
            d["message"] = f"Regular expression is empty. This analyzer works on: {EXPRESSION}"
        return d
    if not is_supported(regex):
        return {"message": (f"This analyzer is built for one expression: {EXPRESSION}. "
                            f"What you typed is a valid expression, but a different one, so it is not supported."),
                "position": None, "end": None, "code": "other_expression"}
    return None

# --------------------------------------------------------------------------
# Pipeline object (kept in Python for reuse by the CLI and the tests)
# --------------------------------------------------------------------------
class Pipeline:
    def __init__(self, regex: str):
        self.regex = regex
        self.parsed = parse(regex)                                   # may raise RegexError
        self.nfa: NFA = build_nfa(self.parsed.ast, self.parsed.alphabet)
        self.dfa, self.subset_steps = subset_construction(self.nfa)
        self.min = minimize(self.dfa)
        self.completed_dfa: DFA = self.min["completed_dfa"]
        self.min_dfa: DFA = self.min["min_dfa"]
        self._oracle = re.compile(to_python_re(self.parsed.ast), re.DOTALL)

    def oracle(self, text: str) -> bool:
        """Independent check with Python's own regex engine."""
        return self._oracle.fullmatch(text) is not None


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------
def _all_strings(alphabet: List[str], cap: int, max_len: int = 10):
    """Yield (string, length) in shortlex order until `cap` strings were produced
    or the length would exceed `max_len` (important for 1-letter alphabets,
    where there is only one string of every length)."""
    count = 1
    yield "", 0
    length = 1
    while count < cap and length <= max_len and alphabet:
        for tup in itertools.product(alphabet, repeat=length):
            yield "".join(tup), length
            count += 1
            if count >= cap:
                return
        length += 1


def _dfa_equivalent(a: DFA, b: DFA) -> bool:
    """Exact equivalence test: BFS over the product automaton of two COMPLETE
    DFAs; they are equivalent iff no reachable pair has different finality."""
    seen = {(a.start, b.start)}
    queue = [(a.start, b.start)]
    while queue:
        p, q = queue.pop(0)
        if (p in a.finals) != (q in b.finals):
            return False
        for c in a.alphabet:
            nxt = (a.delta[p][c], b.delta[q][c])
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return True


def verify(p: Pipeline, cap: int = 12000) -> dict:
    alphabet = p.parsed.alphabet
    checked = 0
    maxlen = 0
    accepted = 0
    mismatches: List[str] = []
    for s, ln in _all_strings(alphabet, cap):
        expected = p.oracle(s)
        results = (p.nfa.accepts(s), p.dfa.accepts(s), p.min_dfa.accepts(s))
        checked += 1
        maxlen = max(maxlen, ln)
        accepted += 1 if expected else 0
        if any(r != expected for r in results):
            mismatches.append(s)
            if len(mismatches) > 5:
                break
    exact = _dfa_equivalent(p.completed_dfa, p.min_dfa)
    return {
        "strings_checked": checked, "max_length": maxlen, "accepted_count": accepted,
        "mismatches": mismatches,
        "all_agree": not mismatches and exact and p.min["agree"],
        "exact_equivalence": exact,
        "algorithms_agree": p.min["agree"],
        "oracles": ["Simple NFA simulation", "DFA (subset construction)",
                    "Minimized DFA (Hopcroft)", "Python re.fullmatch (independent)"],
    }


def samples(p: Pipeline, want: int = 6) -> dict:
    """Shortest accepted strings and some 'near-miss' rejected strings."""
    acc: List[str] = []
    rej: List[str] = []
    for s, _ in _all_strings(p.parsed.alphabet, 6000):
        if p.min_dfa.accepts(s):
            if len(acc) < want:
                acc.append(s)
        if len(acc) >= want:
            break
    for s in acc:
        if s:
            cut = s[:-1]
            if cut and not p.min_dfa.accepts(cut) and cut not in rej:
                rej.append(cut)
    for s, _ in _all_strings(p.parsed.alphabet, 400):
        if len(rej) >= 4:
            break
        if s and not p.min_dfa.accepts(s) and s not in rej:
            rej.append(s)
    return {"accepted": ["ε" if a == "" else a for a in acc], "rejected": rej[:5]}


# --------------------------------------------------------------------------
# JSON packaging
# --------------------------------------------------------------------------
def analyze(regex: str, algorithm: str = "hopcroft") -> dict:
    bad = gate(regex)
    if bad:
        return {"ok": False, "error": bad, "regex": regex}
    try:
        p = Pipeline(regex)
    except RegexError as e:
        return {"ok": False, "error": e.to_dict(), "regex": regex}
    except LimitError as e:
        return {"ok": False, "regex": regex,
                "error": {"message": str(e), "position": None, "end": None, "code": "too_large"}}

    mn = p.min
    before_n = len(p.dfa.states)
    after_n = len([s for s in p.min_dfa.states if s != p.min_dfa.trap])
    return {
        "ok": True,
        "regex": regex,
        "normalized": p.parsed.normalized,
        "explicit": p.parsed.explicit,
        "alphabet": p.parsed.alphabet,
        "warnings": p.parsed.warnings,
        "tree": to_tree(p.parsed.ast),
        "nfa": p.nfa.to_dict(),
        "dfa": p.dfa.to_dict(),
        "subset_steps": p.subset_steps,
        "dfa_complete": p.completed_dfa.to_dict(),
        "added_trap": mn["added_trap"],
        "minimization": {
            "algorithm": algorithm,
            "hopcroft": mn["hopcroft"],
            "table_filling": mn["table_filling"],
            "agree": mn["agree"],
            "groups": mn["groups"],
            "min_dfa": p.min_dfa.to_dict(),
        },
        "stats": {
            "nfa_states": p.nfa.n_states,
            "nfa_transitions": len(p.nfa.transitions),
            "dfa_states": before_n,
            "dfa_states_complete": len(p.completed_dfa.states),
            "min_states": after_n,
            "min_states_complete": len(p.min_dfa.states),
            "merged": before_n - after_n if before_n >= after_n else 0,
        },
        "samples": samples(p),
        "verification": verify(p),
    }


def run_simulation(regex: str, strings: List[str], automaton: str = "dfa") -> dict:
    """Simulate several strings on the DFA (automaton='dfa') or the minimized
    DFA (automaton='min'). Each result also reports whether the NFA agrees."""
    bad = gate(regex)
    if bad:
        return {"ok": False, "error": bad}
    try:
        p = Pipeline(regex)
    except RegexError as e:
        return {"ok": False, "error": e.to_dict()}
    except LimitError as e:
        return {"ok": False, "error": {"message": str(e), "position": None, "end": None, "code": "too_large"}}
    machine = p.dfa if automaton == "dfa" else p.min_dfa
    out = []
    for s in strings:
        r = simulate(machine, s)
        raw = "" if r["input"] == "ε" else r["input"]
        r["nfa_agrees"] = p.nfa.accepts(raw) == r["accepted"]
        r["oracle_agrees"] = p.oracle(raw) == r["accepted"]
        out.append(r)
    return {"ok": True, "automaton": automaton, "results": out}


# --------------------------------------------------------------------------
# Graphviz DOT export (text only - no graphviz install needed to produce it)
# --------------------------------------------------------------------------
def to_dot(kind: str, data: dict) -> str:
    """kind: 'nfa' | 'dfa' | 'min'.  `data` is the matching dict from analyze()."""
    lines = ["digraph G {", "  rankdir=LR;", '  node [shape=circle, style=filled, fillcolor=white, fontname="Helvetica"];',
             '  edge [fontname="Helvetica"];', '  __start [shape=point, style=invis, width=0];']
    if kind == "nfa":
        names = [str(i) for i in range(data["n_states"])]
        start, finals = str(data["start"]), {str(s) for s in data["accepts"]}
        edges: Dict = {}
        for a, sym, b in data["transitions"]:
            edges.setdefault((str(a), str(b)), []).append(sym)
    else:
        names = [s["name"] for s in data["states"]]
        start, finals = data["start"], set(data["finals"])
        edges = {}
        for s, row in data["delta"].items():
            for sym, t in row.items():
                edges.setdefault((s, t), []).append(sym)
    for n in names:
        shape = "doublecircle" if n in finals else "circle"
        fill = "palegreen" if n == start else ("lightblue" if n in finals else "white")
        lines.append(f'  "{n}" [shape={shape}, fillcolor={fill}];')
    lines.append(f'  __start -> "{start}";')
    for (a, b), syms in edges.items():
        lines.append(f'  "{a}" -> "{b}" [label="{", ".join(syms)}"];')
    lines.append("}")
    return "\n".join(lines)
