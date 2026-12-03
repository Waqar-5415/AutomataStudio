"""
Automated tests for the expression   gnp + gg(nn + n + nnn)* + pn

Run:   python -m unittest discover -s tests -v

What is verified
  * every machine (simple NFA, subset DFA, completed DFA, minimized DFA) accepts EXACTLY the language
        L = { gnp, pn }  U  { g g n^k : k >= 0 }
    which is written below by hand, independently of the program and of Python's `re`
    (exhaustive over ALL strings of length 0..9 on {g,n,p}, plus strings with foreign symbols);
  * the same machines also agree with Python's `re` module;
  * Hopcroft and table-filling produce the same partition, the result is minimal (6 live states + 1 trap);
  * DFA and minimized DFA are exactly equivalent (product construction);
  * the application accepts ONLY this expression and gives friendly messages for malformed input;
  * the generic engine still handles other expressions correctly (used for error detection and as a self-check).
"""
import os
import sys
import unittest
from itertools import product

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from toalib import (EXPRESSION, Pipeline, RegexError, analyze, gate, parse, run_simulation)   # noqa: E402
from toalib.analysis import _dfa_equivalent                                                      # noqa: E402
from toalib.dfa import simulate                                                                  # noqa: E402
from toalib.minimize import hopcroft_partition, table_filling_partition                          # noqa: E402

RE50 = "gnp + gg(nn + n + nnn)* + pn"


def in_language(w: str) -> bool:
    """The language of the expression, written by hand:  gnp | pn | gg n*"""
    if w in ("gnp", "pn"):
        return True
    return w.startswith("gg") and set(w[2:]) <= {"n"}


def all_words(alphabet, maxlen):
    yield ""
    for n in range(1, maxlen + 1):
        for t in product(alphabet, repeat=n):
            yield "".join(t)


class TestExpression(unittest.TestCase):
    def test_configured_text(self):
        self.assertEqual(EXPRESSION, RE50)

    def test_structure_and_sizes(self):
        p = Pipeline(RE50)
        self.assertEqual(p.parsed.alphabet, ["g", "n", "p"])
        self.assertEqual(p.nfa.n_states, 14)  # one initial state + 13 symbol occurrences
        self.assertNotIn("ε", [symbol for _, symbol, _ in p.nfa.transitions])
        self.assertEqual(len(p.dfa.states), 10)
        live = [s for s in p.min_dfa.states if s != p.min_dfa.trap]
        self.assertEqual(len(live), 6)
        self.assertIsNotNone(p.min_dfa.trap)
        self.assertEqual(len(p.min_dfa.states), 7)
        self.assertEqual(len(p.min_dfa.finals), 2)                 # {gnp, pn} end-state and the gg n* state

    def test_position_nfa_has_one_state_per_symbol_occurrence(self):
        p = Pipeline(RE50)
        symbol_occurrences = sum(1 for ch in RE50 if ch.isalnum())
        self.assertEqual(p.nfa.n_states, symbol_occurrences + 1)
        self.assertEqual(p.nfa.start, 0)
        self.assertTrue(all(symbol != "ε" for _, symbol, _ in p.nfa.transitions))

    def test_epsilon_expression_becomes_epsilon_free_nfa(self):
        p = Pipeline("ε")
        self.assertFalse(any(symbol == "ε" for _, symbol, _ in p.nfa.transitions))
        self.assertTrue(p.nfa.accepts(""))
        self.assertFalse(p.nfa.accepts("a"))

    def test_exhaustive_language(self):
        p = Pipeline(RE50)
        count = 0
        for w in all_words(["g", "n", "p"], 9):
            exp = in_language(w)
            self.assertEqual(p.nfa.accepts(w), exp, ("NFA", w))
            self.assertEqual(p.dfa.accepts(w), exp, ("DFA", w))
            self.assertEqual(p.completed_dfa.accepts(w), exp, ("DFA-complete", w))
            self.assertEqual(p.min_dfa.accepts(w), exp, ("MIN", w))
            self.assertEqual(p.oracle(w), exp, ("python re", w))
            count += 1
        self.assertEqual(count, sum(3 ** n for n in range(10)))

    def test_foreign_symbols_rejected(self):
        p = Pipeline(RE50)
        for w in ["x", "gnx", "ggq", "gnp1", "ab", "GNP", "g n p", "gg-n", "ε"]:
            self.assertFalse(p.dfa.accepts(w) or p.min_dfa.accepts(w) or p.nfa.accepts(w), w)

    def test_partition_algorithms_agree(self):
        p = Pipeline(RE50)
        hb, _ = hopcroft_partition(p.completed_dfa)
        tb, _ = table_filling_partition(p.completed_dfa)
        self.assertEqual({frozenset(b) for b in hb}, {frozenset(b) for b in tb})
        self.assertEqual(len(hb), 7)
        # merged groups are exactly the ones expected by hand
        groups = sorted(sorted(b) for b in hb if len(b) > 1)
        self.assertEqual(groups, [["q3", "q6", "q8", "q9"], ["q5", "q7"]])

    def test_minimal_and_equivalent(self):
        p = Pipeline(RE50)
        self.assertTrue(_dfa_equivalent(p.completed_dfa, p.min_dfa))
        again, _ = hopcroft_partition(p.min_dfa)
        self.assertEqual(len(again), len(p.min_dfa.states))        # nothing left to merge
        seen, todo = {p.min_dfa.start}, [p.min_dfa.start]
        while todo:
            s = todo.pop()
            for t in p.min_dfa.delta[s].values():
                if t not in seen:
                    seen.add(t)
                    todo.append(t)
        self.assertEqual(len(seen), len(p.min_dfa.states))         # all states reachable

    def test_api_result(self):
        r = analyze(RE50)
        self.assertTrue(r["ok"])
        self.assertTrue(r["verification"]["all_agree"])
        self.assertEqual(r["stats"]["min_states"], 6)
        for w in r["samples"]["accepted"]:
            self.assertTrue(in_language("" if w == "ε" else w), w)
        for w in r["samples"]["rejected"]:
            self.assertFalse(in_language(w), w)

    def test_state_guide_keys(self):
        """The interface explains each minimized state by its shortest input; those inputs must be stable."""
        r = analyze(RE50)
        got = {s["access"] for s in r["minimization"]["min_dfa"]["states"]}
        self.assertEqual(got, {"", "g", "p", "gg", "gn", "pn", "n"})
        trap = [s for s in r["minimization"]["min_dfa"]["states"] if s["trap"]][0]
        self.assertEqual(trap["access"], "n")

    def test_dot_export_has_colours(self):
        from toalib.analysis import to_dot
        r = analyze(RE50)
        dot = to_dot("min", r["minimization"]["min_dfa"])
        self.assertIn("palegreen", dot)
        self.assertIn("doublecircle", dot)
        nfa_dot = to_dot("nfa", r["nfa"])
        self.assertNotIn("ε", nfa_dot)
        self.assertIn('"7" [shape=doublecircle', nfa_dot)


class TestOnlyThisExpression(unittest.TestCase):
    def test_accepts_expression_with_any_spacing(self):
        for t in [RE50, "gnp+gg(nn+n+nnn)*+pn", "  gnp + gg ( nn + n + nnn ) * + pn  "]:
            self.assertIsNone(gate(t), t)
            self.assertTrue(analyze(t)["ok"], t)

    def test_rejects_every_other_valid_expression(self):
        for t in ["(a + b)*abb", "a", "gnp", "gnp + pn", "gnp + gg(nn + n + nnn)*", "gnp + gg(nn + n + nnn)* + pn + pn",
                  "gnp | gg(nn + n + nnn)* | pn", "pn + gnp + gg(nn + n + nnn)*", "gnp + gg n* + pn", "ε"]:
            with self.subTest(text=t):
                r = analyze(t)
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["code"], "other_expression")
                self.assertIn("one expression", r["error"]["message"])
                self.assertFalse(run_simulation(t, ["gnp"])["ok"])

    CASES = {
        "(a+b": ("missing_close", "Missing closing parenthesis at position 4"),
        "a++b": ("double_operator", "Invalid repetition"),
        "a+": ("no_right_operand", "no right operand"),
        "+a": ("no_left_operand", "no left operand"),
        "*a": ("nothing_to_repeat", "Nothing to repeat"),
        "()": ("empty_group", "Empty parentheses"),
        "a)": ("unmatched_close", "Unmatched closing parenthesis"),
        "a$b": ("invalid_char", "Invalid character '$'"),
        "": ("empty", "empty"),
        "   ": ("empty", "empty"),
        "(a+)": ("no_right_operand", "no right operand"),
        "a+*b": ("nothing_to_repeat", "Nothing to repeat"),
        "(a(b)": ("missing_close", "Missing closing parenthesis"),
        "gnp + gg(nn + n + nnn)* + pn)": ("unmatched_close", "Unmatched closing parenthesis"),
        "gnp + gg(nn + n + nnn* + pn": ("missing_close", "Missing closing parenthesis"),
        "gnp ++ pn": ("double_operator", "Invalid repetition"),
    }

    def test_friendly_errors(self):
        for text, (code, frag) in self.CASES.items():
            with self.subTest(text=text):
                r = analyze(text)
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["code"], code)
                self.assertIn(frag, r["error"]["message"])
                with self.assertRaises(RegexError):
                    parse(text)

    def test_simulation_endpoint(self):
        r = run_simulation(RE50, ["gnp", "gnx", "gn", "", "ggnn", "pn", "pnn", "gg"], "dfa")
        self.assertTrue(r["ok"])
        got = [x["accepted"] for x in r["results"]]
        self.assertEqual(got, [True, False, False, False, True, True, False, True])
        self.assertEqual(r["results"][1]["reason"], "bad_symbol")
        self.assertTrue(all(x["nfa_agrees"] and x["oracle_agrees"] for x in r["results"]))
        self.assertEqual(r["results"][0]["lines"][0], "q0 --g--> q1")
        self.assertEqual(r["results"][0]["lines"][-1], "q7 is a Final State → String Accepted")
        for w, x in zip(["gnp", "gnx", "gn", "", "ggnn", "pn", "pnn", "gg"], r["results"]):
            self.assertEqual(x["accepted"], in_language(w), w)
        m = run_simulation(RE50, ["gnp", "ggnnn", "gp"], "min")
        self.assertEqual([x["accepted"] for x in m["results"]], [True, True, False])


class TestGenericEngine(unittest.TestCase):
    """The engine underneath is general (it is what powers error detection); sanity checks on other inputs."""

    def test_textbook_example(self):
        p = Pipeline("(a + b)*abb")
        self.assertTrue(p.dfa.accepts("aabb"))
        self.assertEqual(len(p.min_dfa.states), 4)
        self.assertEqual(simulate(p.dfa, "aabb")["lines"][-1], "q4 is a Final State → String Accepted")

    def test_valid_forms_parse(self):
        for text in ["a", "a*", "(a)", "((a))*", "a+b+c", "ab*c", "a**", "ε", "aε", "a | b", " ( a + b ) * a b b "]:
            with self.subTest(text=text):
                p = Pipeline(text)                      # builds NFA, DFA and minimal DFA without error
                self.assertTrue(all(symbol != "ε" for _, symbol, _ in p.nfa.transitions), text)
                for w in all_words(p.parsed.alphabet or ["a"], 4):
                    self.assertEqual(p.nfa.accepts(w), p.oracle(w), ("NFA", text, w))
                    self.assertEqual(p.min_dfa.accepts(w), p.oracle(w), (text, w))

    def test_double_star_warning(self):
        self.assertTrue(parse("a**").warnings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
