"""
Console version: prints every table and the step-by-step simulation
for the expression  gnp + gg(nn + n + nnn)* + pn.

    python cli.py                          # automatic sample strings
    python cli.py --test gnp ggnn gnx pn   # your own test strings
    python cli.py --dot out_dir            # also write Graphviz .dot files
"""
import argparse
import os
import sys

from toalib import Pipeline, RegexError
from toalib.analysis import to_dot, analyze
from toalib.dfa import LimitError, simulate
from toalib.config import EXPRESSION
from toalib.thompson import EPS


def table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) if rows else len(str(h))
              for i, h in enumerate(headers)]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    out = [line, "| " + " | ".join(str(h).ljust(w) for h, w in zip(headers, widths)) + " |", line]
    for r in rows:
        out.append("| " + " | ".join(str(c).ljust(w) for c, w in zip(r, widths)) + " |")
    out.append(line)
    return "\n".join(out)


def mark(name, start, final):
    return ("→" if start else " ") + ("*" if final else " ") + str(name)


def fmt_set(xs):
    return "{" + ",".join(map(str, xs)) + "}" if xs else "∅"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--test", nargs="*", default=None, help="strings to simulate")
    ap.add_argument("--dot", metavar="DIR", help="write nfa/dfa/min .dot files into DIR")
    a = ap.parse_args()
    a.regex = EXPRESSION

    try:
        p = Pipeline(a.regex)
    except RegexError as e:
        sys.exit("Error: " + e.message)
    except LimitError as e:
        sys.exit("Error: " + str(e))

    print()
    print(f"Regular Expression : {a.regex}")
    print(f"Parsed as          : {p.parsed.normalized}      ({p.parsed.explicit})")
    print(f"Alphabet           : {{{', '.join(p.parsed.alphabet)}}}")
    for w in p.parsed.warnings:
        print("Warning:", w)

    # ---- Thompson -----------------------------------------------------
    print("\n=== STEP 1 - THOMPSON'S CONSTRUCTION (construction log) ===")
    for s in p.nfa.steps:
        print(f"{s['no']:>3}. {s['title']:<32} [{s['expression']}]  start={s['start']} accept={s['accept']}")
        print("     " + s["text"])
    cols = p.parsed.alphabet + [EPS]
    rows = []
    for st in range(p.nfa.n_states):
        rows.append([mark(st, st == p.nfa.start, st == p.nfa.accept)] +
                    [fmt_set(p.nfa.delta(st, c)) if p.nfa.delta(st, c) else "-" for c in cols])
    print(f"\nNFA transition table  ({p.nfa.n_states} states;  → start, * accept)")
    print(table(["State"] + cols, rows))

    # ---- subset construction -------------------------------------------
    print("\n=== STEP 2 - SUBSET CONSTRUCTION (NFA → DFA) ===")
    for s in p.subset_steps:
        print("  " + s["text"])
        for m in s.get("moves", []):
            print(f"      on {m['symbol']}: move={fmt_set(m['move'])}  ε-closure={fmt_set(m['closure'])}"
                  f"  → {m['target'] or '(dead)'}")
    rows = [[mark(s, s == p.dfa.start, s in p.dfa.finals), fmt_set(p.dfa.info[s])] +
            [p.dfa.delta[s].get(c, "-") for c in p.dfa.alphabet] for s in p.dfa.states]
    print(f"\nDFA transition table ({len(p.dfa.states)} states)")
    print(table(["State", "NFA subset"] + p.dfa.alphabet, rows))

    # ---- minimization ----------------------------------------------------
    print("\n=== STEP 3 - DFA MINIMIZATION (Hopcroft, implemented manually) ===")
    for st in p.min["hopcroft"]["steps"]:
        print("  " + st["text"])
        print("     P = " + "  ".join("{" + ",".join(b) + "}" for b in st["partition"]))
    print("\nTable-filling gives the same partition:", "YES" if p.min["agree"] else "NO (bug!)")
    m = p.min_dfa
    rows = [[mark(s, s == m.start, s in m.finals), "{" + ",".join(m.info[s]) + "}" ] +
            [m.delta[s][c] for c in m.alphabet] for s in m.states]
    print(f"\nMinimized DFA ({len(m.states)} states" + (f", incl. trap {m.trap}" if m.trap else "") + ")")
    print(table(["State", "Merged DFA states"] + m.alphabet, rows))

    # ---- simulation --------------------------------------------------------
    if a.test is not None:
        tests = a.test
    else:
        smp = analyze(a.regex)["samples"]
        tests = smp["accepted"][:2] + smp["rejected"][:2]
    print("\n=== STEP 4 - STRING SIMULATION on the DFA ===")
    for t in tests:
        r = simulate(p.dfa, t)
        print(f"\nTest string: {r['input']}")
        for line in r["lines"]:
            print("  " + line)

    if a.dot:
        os.makedirs(a.dot, exist_ok=True)
        res = analyze(a.regex)
        for kind, data in (("nfa", res["nfa"]), ("dfa", res["dfa"]),
                           ("min", res["minimization"]["min_dfa"])):
            path = os.path.join(a.dot, f"{kind}.dot")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(to_dot(kind, data))
            print("wrote", path)


if __name__ == "__main__":
    main()
