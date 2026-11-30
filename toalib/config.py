"""
config.py - the one regular expression this analyzer is built for.

Everything (parser, NFA, DFA, minimization, diagrams, simulation, report) is generated
from this expression; any other expression is reported as unsupported by analysis.gate().
"""
EXPRESSION = "gnp + gg(nn + n + nnn)* + pn"


def squash(text: str) -> str:
    """Remove all white space so that 'gnp+gg(nn+n+nnn)*+pn' equals the expression above."""
    return "".join(str(text).split())


def is_supported(text: str) -> bool:
    return squash(text) == squash(EXPRESSION)
