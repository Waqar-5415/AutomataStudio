"""toalib - Theory of Automata engine: RE -> NFA -> DFA -> minimal DFA."""
from .analysis import Pipeline, analyze, gate, run_simulation, to_dot, verify  # noqa: F401
from .config import EXPRESSION  # noqa: F401
from .regex_parser import RegexError, parse  # noqa: F401

__all__ = ["Pipeline", "analyze", "gate", "run_simulation", "to_dot", "verify", "RegexError", "parse",
           "EXPRESSION"]
