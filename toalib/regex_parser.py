"""
regex_parser.py - Regular-expression front end (tokenizer, validator, parser).

THEORY
------
A regular expression over an alphabet S is built from three operations:

    union          r + s      (written "+" in this course, "|" is accepted too)
    concatenation  r s        (juxtaposition, no symbol)
    Kleene star    r*         (zero or more repetitions)

with the usual precedence   star  >  concatenation  >  union.

The grammar implemented by the recursive-descent parser below is:

    union   ->  concat ( '+' concat )*
    concat  ->  factor+
    factor  ->  atom '*'*
    atom    ->  SYMBOL | 'ε' | '(' union ')'

While parsing we also perform the *syntax check* that a compiler front end
would do (this is the "automata <-> compiler" connection asked for in the
course brief) and raise a RegexError with a friendly message and the exact
position of the problem (1-based, counted on the ORIGINAL text).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

EPSILON = "ε"          # the empty string
UNION_CHARS = "+|"
MAX_LENGTH = 200


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
class RegexError(Exception):
    """Raised for every invalid regular expression."""

    def __init__(self, message: str, position: Optional[int] = None,
                 end: Optional[int] = None, code: str = "syntax"):
        super().__init__(message)
        self.message = message
        self.position = position            # 1-based start of the problem
        self.end = end if end is not None else position
        self.code = code

    def to_dict(self):
        return {"message": self.message, "position": self.position,
                "end": self.end, "code": self.code}


# --------------------------------------------------------------------------
# AST
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Node:
    """AST node. kind is one of: sym, eps, cat, alt, star."""
    kind: str
    value: str = ""
    left: Optional["Node"] = None
    right: Optional["Node"] = None


_PREC = {"alt": 1, "cat": 2, "star": 3, "sym": 4, "eps": 4}


def _flatten(node: Node, kind: str) -> List[Node]:
    """Flatten a left/right nested chain of the same binary operator."""
    if node.kind == kind:
        return _flatten(node.left, kind) + _flatten(node.right, kind)
    return [node]


def to_string(node: Node, parent_prec: int = 0, explicit: bool = False) -> str:
    """Pretty-print an AST with the minimum parentheses needed.
    explicit=True shows concatenation with a middle dot (g·n·p)."""
    k = node.kind
    if k == "sym":
        return node.value
    if k == "eps":
        return EPSILON
    if k == "star":
        inner = to_string(node.left, _PREC["star"], explicit)
        if node.left.kind in ("alt", "cat", "star"):
            inner = "(" + to_string(node.left, 0, explicit) + ")"
        text = inner + "*"
    elif k == "cat":
        parts = [to_string(p, _PREC["cat"], explicit) for p in _flatten(node, "cat")]
        text = ("·" if explicit else "").join(parts)
    else:  # alt
        parts = [to_string(p, _PREC["alt"], explicit) for p in _flatten(node, "alt")]
        text = " + ".join(parts)
    if _PREC[k] < parent_prec:
        text = "(" + text + ")"
    return text


def collect_alphabet(node: Node) -> List[str]:
    out = set()

    def walk(n: Optional[Node]):
        if n is None:
            return
        if n.kind == "sym":
            out.add(n.value)
        walk(n.left)
        walk(n.right)

    walk(node)
    return sorted(out)


def to_tree(node: Node) -> dict:
    """Nested dict used by the UI to show the parse tree."""
    names = {"sym": "symbol", "eps": "ε", "cat": "concatenation (·)",
             "alt": "union (+)", "star": "star (*)"}
    d = {"kind": node.kind, "label": node.value if node.kind == "sym" else names[node.kind],
         "children": []}
    if node.kind in ("cat", "alt"):
        d["children"] = [to_tree(c) for c in _flatten(node, node.kind)]
    elif node.kind == "star":
        d["children"] = [to_tree(node.left)]
    return d


def to_python_re(node: Node) -> str:
    """Translate the AST into a Python `re` pattern (used ONLY to cross-check
    our own automata against an independent implementation)."""
    import re as _re
    k = node.kind
    if k == "sym":
        return _re.escape(node.value)
    if k == "eps":
        return "(?:)"
    if k == "star":
        return "(?:" + to_python_re(node.left) + ")*"
    if k == "cat":
        return "(?:" + to_python_re(node.left) + to_python_re(node.right) + ")"
    return "(?:" + to_python_re(node.left) + "|" + to_python_re(node.right) + ")"


# --------------------------------------------------------------------------
# Tokenizer
# --------------------------------------------------------------------------
@dataclass
class Token:
    kind: str      # SYM, EPS, UNION, STAR, LPAREN, RPAREN
    value: str
    pos: int       # 1-based position in the original text


def tokenize(text: str) -> List[Token]:
    tokens: List[Token] = []
    for i, ch in enumerate(text, start=1):
        if ch.isspace():
            continue
        if ch in UNION_CHARS:
            tokens.append(Token("UNION", ch, i))
        elif ch == "*":
            tokens.append(Token("STAR", ch, i))
        elif ch == "(":
            tokens.append(Token("LPAREN", ch, i))
        elif ch == ")":
            tokens.append(Token("RPAREN", ch, i))
        elif ch == EPSILON:
            tokens.append(Token("EPS", ch, i))
        elif ch.isascii() and ch.isalnum():
            tokens.append(Token("SYM", ch, i))
        else:
            raise RegexError(
                f"Invalid character '{ch}' at position {i}. "
                f"Use letters, digits and the operators  +  *  (  )  only.",
                i, code="invalid_char")
    return tokens


# --------------------------------------------------------------------------
# Recursive-descent parser
# --------------------------------------------------------------------------
class _Parser:
    def __init__(self, tokens: List[Token]):
        self.t = tokens
        self.i = 0
        self.warnings: List[str] = []

    # helpers ---------------------------------------------------------------
    def peek(self) -> Optional[Token]:
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self) -> Token:
        tok = self.t[self.i]
        self.i += 1
        return tok

    # grammar ---------------------------------------------------------------
    def parse(self) -> Node:
        if not self.t:
            raise RegexError("Regular expression is empty. Type something like (a + b)*abb.",
                             code="empty")
        node = self.union("start", None)
        tok = self.peek()
        if tok is not None:                  # only ')' can be left over here
            raise RegexError(
                f"Unmatched closing parenthesis ')' at position {tok.pos}: "
                f"there is no '(' to match it.", tok.pos, code="unmatched_close")
        return node

    def union(self, ctx: str, ctx_tok: Optional[Token]) -> Node:
        left = self.concat(ctx, ctx_tok)
        while self.peek() is not None and self.peek().kind == "UNION":
            op = self.next()
            right = self.concat("union", op)
            left = Node("alt", left=left, right=right)
        return left

    def concat(self, ctx: str, ctx_tok: Optional[Token]) -> Node:
        factors: List[Node] = []
        while self.peek() is not None and self.peek().kind in ("SYM", "EPS", "LPAREN"):
            factors.append(self.factor())
        if not factors:
            self.missing_operand(ctx, ctx_tok)
        node = factors[0]
        for f in factors[1:]:
            node = Node("cat", left=node, right=f)
        return node

    def factor(self) -> Node:
        node = self.atom()
        stars = []
        while self.peek() is not None and self.peek().kind == "STAR":
            stars.append(self.next())
        if stars:
            node = Node("star", left=node)
            if len(stars) > 1:
                self.warnings.append(
                    f"Repeated '*' at positions {stars[0].pos}-{stars[-1].pos} was "
                    f"collapsed into a single '*' (r** is the same language as r*).")
        return node

    def atom(self) -> Node:
        tok = self.next()
        if tok.kind == "SYM":
            return Node("sym", tok.value)
        if tok.kind == "EPS":
            return Node("eps")
        # LPAREN
        inner = self.union("open", tok)
        if self.peek() is None:
            self.unclosed(tok)
        self.next()                           # consume ')'
        return inner

    # errors ----------------------------------------------------------------
    def unclosed(self, open_tok: Token):
        last = self.t[-1].pos
        raise RegexError(
            f"Missing closing parenthesis at position {last}: "
            f"the '(' opened at position {open_tok.pos} is never closed.",
            open_tok.pos, last, code="missing_close")

    def missing_operand(self, ctx: str, ctx_tok: Optional[Token]):
        tok = self.peek()
        if ctx == "union":
            op = ctx_tok
            if tok is None:
                raise RegexError(
                    f"Operator '{op.value}' at position {op.pos} has no right operand "
                    f"(the expression ends right after it).", op.pos, code="no_right_operand")
            if tok.kind == "UNION":
                raise RegexError(
                    f"Invalid repetition of operator '{op.value}{tok.value}' at positions "
                    f"{op.pos}-{tok.pos}: every '+' needs an operand on both sides "
                    f"(write a+b, not a++b).", op.pos, tok.pos, code="double_operator")
            if tok.kind == "STAR":
                raise RegexError(
                    f"Nothing to repeat: '*' at position {tok.pos} follows the operator "
                    f"'{op.value}' and has no operand of its own.", tok.pos, code="nothing_to_repeat")
            raise RegexError(
                f"Operator '{op.value}' at position {op.pos} has no right operand "
                f"before the ')' at position {tok.pos}.", op.pos, tok.pos, code="no_right_operand")
        if ctx == "open":
            if tok is None:
                self.unclosed(ctx_tok)
            if tok.kind == "RPAREN":
                raise RegexError(
                    f"Empty parentheses at positions {ctx_tok.pos}-{tok.pos}: "
                    f"there is nothing inside the group.", ctx_tok.pos, tok.pos, code="empty_group")
        # start of expression or start of a group
        if tok is not None and tok.kind == "UNION":
            raise RegexError(
                f"Operator '{tok.value}' at position {tok.pos} has no left operand "
                f"(nothing before it to choose between).", tok.pos, code="no_left_operand")
        if tok is not None and tok.kind == "STAR":
            raise RegexError(
                f"Nothing to repeat: '*' at position {tok.pos} has no operand before it.",
                tok.pos, code="nothing_to_repeat")
        if tok is not None and tok.kind == "RPAREN":
            raise RegexError(
                f"Unmatched closing parenthesis ')' at position {tok.pos}: "
                f"there is no '(' to match it.", tok.pos, code="unmatched_close")
        raise RegexError("Missing operand in the expression.", code="syntax")


@dataclass
class ParseResult:
    ast: Node
    alphabet: List[str]
    warnings: List[str]
    normalized: str
    explicit: str


def parse(text: str) -> ParseResult:
    """Validate and parse a regular expression. Raises RegexError."""
    if text is None:
        raise RegexError("Regular expression is empty.", code="empty")
    if len(text) > MAX_LENGTH:
        raise RegexError(f"Expression is too long ({len(text)} characters). "
                         f"The limit is {MAX_LENGTH}.", code="too_long")
    tokens = tokenize(text)
    parser = _Parser(tokens)
    ast = parser.parse()
    return ParseResult(ast, collect_alphabet(ast), parser.warnings,
                       to_string(ast), to_string(ast, explicit=True))
