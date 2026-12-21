# -*- coding: utf-8 -*-
# Copyright 2026 HenryJhon
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Numeric expression layer - **Interpreter pattern**.

Lexer -> recursive-descent parser -> AST -> evaluator.  Parsing and
evaluation are separate phases on purpose: a value is parsed **once**, and
the values of its atoms are then substituted into the AST's leaves.  A
referenced value therefore never re-enters the lexer, which is what makes
injection structurally impossible (a value like ``"* 2"`` cannot change
the shape of the surrounding expression).

Grammar::

    expr    ::= add
    add     ::= mul   ( ("+" | "-") mul )*
    mul     ::= unary ( ("*" | "/" | "//" | "%") unary )*
    unary   ::= ("-" | "+") unary | power
    power   ::= primary [ "**" unary ]        # right-associative
    primary ::= number | atom | "(" expr ")" | call
    call    ::= ident "(" expr ( "," expr )* ")"

Precedence and associativity follow Python, including ``-2 ** 2 == -4``
and ``2 ** 3 ** 2 == 512``.

An expression evaluates to a **number**, or fails.  There is no third
outcome: a value classified as an expression never degrades silently into
text.
"""

import json
import math
import re
from collections.abc import Mapping
from datetime import date, datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from strata_config.atoms import (
    Atom,
    Part,
    describe,
    is_number_text,
    parse_number_text,
)
from strata_config.exceptions import (
    ConfigExpressionError,
    ConfigParseError,
)
from strata_config.typecheck import compare, require_bool, warn_non_bool

Number = Union[int, float]

#: Upper bound on ``**`` exponents.  A single line of config
#: (``2 ** 100000000``) would otherwise exhaust memory, so the operator
#: that can consume unbounded resources is capped.
MAX_POW_EXPONENT = 10000

# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------


class TokenType(Enum):
    """Token kinds produced by the expression lexer."""

    NUMBER = "NUMBER"
    STRING = "STRING"
    ATOM = "ATOM"
    IDENT = "IDENT"
    OP = "OP"
    LPAREN = "LPAREN"
    RPAREN = "RPAREN"
    COMMA = "COMMA"


class Token(object):
    """A single lexical token."""

    __slots__ = ("token_type", "value", "pos")

    def __init__(
        self,
        token_type: TokenType,
        value: Any = None,
        pos: int = 0,
    ) -> None:
        self.token_type = token_type
        self.value = value
        self.pos = pos

    def __eq__(self, other: Any) -> Any:
        if not isinstance(other, Token):
            return NotImplemented
        return (self.token_type == other.token_type) and (self.value == other.value)

    def __ne__(self, other: Any) -> Any:
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    def __hash__(self) -> int:
        return hash((self.token_type, str(self.value)))

    def __repr__(self) -> str:
        return "Token({}, {!r})".format(self.token_type.value, self.value)


# ---------------------------------------------------------------------------
# AST
# ---------------------------------------------------------------------------


class ExprNode(object):
    """Base class of the expression AST.

    :attr:`operation` marks a node as an actual *operation* - the thing
    that separates ``min(${a}, 2)`` (an expression) from ``(${a})``
    (parenthesised text) and from a bare ``${a}`` (a reference).
    """

    __slots__ = ()
    operation: bool = True


class NumberLit(ExprNode):
    """A number literal terminal."""

    __slots__ = ("value",)
    operation = False

    def __init__(self, value: Number) -> None:
        self.value = value


class AtomRef(ExprNode):
    """An ``${...}`` / ``$ENV{...}`` terminal - a value slot, not syntax."""

    __slots__ = ("atom",)
    operation = False

    def __init__(self, atom: Atom) -> None:
        self.atom = atom


class Unary(ExprNode):
    """A unary ``+`` / ``-``."""

    __slots__ = ("op", "operand")

    def __init__(self, op: str, operand: ExprNode) -> None:
        self.op = op
        self.operand = operand


class Binary(ExprNode):
    """A binary arithmetic operator."""

    __slots__ = ("op", "left", "right")

    def __init__(self, op: str, left: ExprNode, right: ExprNode) -> None:
        self.op = op
        self.left = left
        self.right = right


class Call(ExprNode):
    """A function call terminal."""

    __slots__ = ("name", "args")

    def __init__(self, name: str, args: List[ExprNode]) -> None:
        self.name = name
        self.args = args


class LiteralValue(ExprNode):
    """A non-numeric literal used by the condition language."""

    __slots__ = ("value",)
    operation = False

    def __init__(self, value: Any) -> None:
        self.value = value


class Compare(ExprNode):
    """A conditional comparison such as ``${mode} == "qat"``."""

    __slots__ = ("op", "left", "right")

    def __init__(self, op: str, left: ExprNode, right: ExprNode) -> None:
        self.op = op
        self.left = left
        self.right = right


class LogicalAnd(ExprNode):
    """Short-circuiting ``and``."""

    __slots__ = ("left", "right")

    def __init__(self, left: ExprNode, right: ExprNode) -> None:
        self.left = left
        self.right = right


class LogicalOr(ExprNode):
    """Short-circuiting ``or``."""

    __slots__ = ("left", "right")

    def __init__(self, left: ExprNode, right: ExprNode) -> None:
        self.left = left
        self.right = right


class LogicalNot(ExprNode):
    """Strict boolean ``not``."""

    __slots__ = ("operand",)

    def __init__(self, operand: ExprNode) -> None:
        self.operand = operand


class Select(ExprNode):
    """A numeric ``select(cond, then, else)`` special form."""

    __slots__ = ("condition", "then_node", "else_node")

    def __init__(
        self,
        condition: ExprNode,
        then_node: ExprNode,
        else_node: ExprNode,
    ) -> None:
        self.condition = condition
        self.then_node = then_node
        self.else_node = else_node


def has_operation(node: ExprNode) -> bool:
    """Return ``True`` if the tree contains at least one operation node."""
    return node.operation


# ---------------------------------------------------------------------------
# Functions available inside an expression
# ---------------------------------------------------------------------------

#: name -> (callable, min_args, max_args or None for variadic)
_FUNCTION_SPECS: Dict[str, Tuple[Any, int, Optional[int]]] = {
    "min": (min, 1, None),
    "max": (max, 1, None),
    "abs": (abs, 1, 1),
    "round": (round, 1, 2),
    "floor": (math.floor, 1, 1),
    "ceil": (math.ceil, 1, 1),
}

FUNCTION_NAMES = frozenset(_FUNCTION_SPECS.keys())


# ---------------------------------------------------------------------------
# Internal syntax error (never escapes this module)
# ---------------------------------------------------------------------------


class _SyntaxError(Exception):
    """Raised while lexing/parsing; converted by the public entry points."""


# ---------------------------------------------------------------------------
# Lexer: parts -> tokens
# ---------------------------------------------------------------------------

_IDENT_START = re.compile(r"[A-Za-z_]")
_IDENT_CHAR = re.compile(r"[A-Za-z0-9_]")
_WHITESPACE = " \t\r\n"


def tokenize_parts(parts: Sequence[Part]) -> List[Token]:
    """Tokenize *parts*, turning each atom into a single ``ATOM`` token.

    Atoms are terminals of the grammar: their *text* is never re-lexed, so
    a value such as ``"* 2"`` cannot turn into operators.
    """
    tokens: List[Token] = []
    pos = 0
    for part in parts:
        if isinstance(part, Atom):
            tokens.append(Token(TokenType.ATOM, part, pos))
            pos += 1
            continue
        _lex_fragment(part, tokens, pos)
        pos += len(part)
    return tokens


def _lex_fragment(text: str, tokens: List[Token], pos: int) -> None:
    """Lex one plain-text fragment into *tokens*."""
    index = 0
    length = len(text)

    while index < length:
        char = text[index]

        if char in _WHITESPACE:
            index += 1
            continue

        if char.isdigit():
            index = _lex_number(text, index, tokens, pos)
            continue

        if _IDENT_START.match(char):
            start = index
            while (index < length) and _IDENT_CHAR.match(text[index]):
                index += 1
            tokens.append(Token(TokenType.IDENT, text[start:index], pos + start))
            continue

        if char in "\"'":
            index = _lex_string(text, index, tokens, pos)
            continue

        if text.startswith("//", index):
            tokens.append(Token(TokenType.OP, "//", pos + index))
            index += 2
            continue

        if text.startswith("**", index):
            tokens.append(Token(TokenType.OP, "**", pos + index))
            index += 2
            continue

        if text.startswith("==", index):
            tokens.append(Token(TokenType.OP, "==", pos + index))
            index += 2
            continue

        if text.startswith("!=", index):
            tokens.append(Token(TokenType.OP, "!=", pos + index))
            index += 2
            continue

        if text.startswith("<=", index):
            tokens.append(Token(TokenType.OP, "<=", pos + index))
            index += 2
            continue

        if text.startswith(">=", index):
            tokens.append(Token(TokenType.OP, ">=", pos + index))
            index += 2
            continue

        if char in "<>":
            tokens.append(Token(TokenType.OP, char, pos + index))
            index += 1
            continue

        if char in "+-*/%":
            tokens.append(Token(TokenType.OP, char, pos + index))
            index += 1
            continue

        if char == "(":
            tokens.append(Token(TokenType.LPAREN, None, pos + index))
            index += 1
            continue

        if char == ")":
            tokens.append(Token(TokenType.RPAREN, None, pos + index))
            index += 1
            continue

        if char == ",":
            tokens.append(Token(TokenType.COMMA, None, pos + index))
            index += 1
            continue

        raise _SyntaxError("unexpected character {!r} in expression".format(char))


_STRING_ESCAPES = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "\\": "\\",
    "'": "'",
    '"': '"',
}


def _lex_string(
    text: str,
    index: int,
    tokens: List[Token],
    pos: int,
) -> int:
    """Lex one quoted string literal; return the index after the quote."""
    quote = text[index]
    start = index
    index += 1
    chunks: List[str] = []
    while index < len(text):
        char = text[index]
        if char == quote:
            tokens.append(
                Token(
                    TokenType.STRING,
                    "".join(chunks),
                    pos + start,
                )
            )
            return index + 1
        if char == "\\":
            index += 1
            if index >= len(text):
                break
            escaped = text[index]
            chunks.append(_STRING_ESCAPES.get(escaped, escaped))
            index += 1
            continue
        chunks.append(char)
        index += 1
    raise _SyntaxError(
        "unterminated string literal starting at {!r}".format(text[start:])
    )


def _lex_number(
    text: str,
    index: int,
    tokens: List[Token],
    pos: int,
) -> int:
    """Lex one number literal starting at *index*; return the new index."""
    start = index
    length = len(text)

    while (index < length) and (text[index].isdigit() or (text[index] == "_")):
        index += 1

    if (index + 1 < length) and (text[index] == ".") and (text[index + 1].isdigit()):
        index += 1
        while (index < length) and (text[index].isdigit() or (text[index] == "_")):
            index += 1

    if (index < length) and (text[index] in "eE"):
        probe = index + 1
        if (probe < length) and (text[probe] in "+-"):
            probe += 1
        if (probe < length) and text[probe].isdigit():
            index = probe
            while (index < length) and text[index].isdigit():
                index += 1

    literal = text[start:index]
    if not is_number_text(literal):
        raise _SyntaxError("invalid number literal {!r}".format(literal))

    tokens.append(Token(TokenType.NUMBER, parse_number_text(literal), pos + start))
    return index


# ---------------------------------------------------------------------------
# Parser: tokens -> AST
# ---------------------------------------------------------------------------


class _Parser(object):
    """Recursive-descent parser for the grammar in the module docstring."""

    def __init__(self, tokens: Sequence[Token]) -> None:
        self._tokens = list(tokens)
        self._index = 0

    # -- token helpers ------------------------------------------------

    def _peek(self) -> Optional[Token]:
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def _advance(self) -> Optional[Token]:
        token = self._peek()
        if token is not None:
            self._index += 1
        return token

    def _match_op(self, *ops: str) -> bool:
        token = self._peek()
        if (token is not None) and (token.token_type == TokenType.OP):
            if token.value in ops:
                self._index += 1
                return True
        return False

    def _match(self, token_type: TokenType) -> bool:
        token = self._peek()
        if (token is not None) and (token.token_type == token_type):
            self._index += 1
            return True
        return False

    def _expect(self, token_type: TokenType, what: str) -> Token:
        token = self._advance()
        if (token is None) or (token.token_type != token_type):
            raise _SyntaxError(
                "expected {} but found {}".format(
                    what, "end of expression" if token is None else repr(token.value)
                )
            )
        return token

    def _peek_next(self) -> Optional[Token]:
        if (self._index + 1) < len(self._tokens):
            return self._tokens[self._index + 1]
        return None

    def _match_ident(self, name: str) -> bool:
        token = self._peek()
        if (
            (token is not None)
            and (token.token_type == TokenType.IDENT)
            and (token.value == name)
        ):
            self._index += 1
            return True
        return False

    def _is_comp_op(self, token: Optional[Token]) -> bool:
        return (
            (token is not None)
            and (token.token_type == TokenType.OP)
            and (token.value in ("==", "!=", "<", "<=", ">", ">="))
        )

    # -- grammar ------------------------------------------------------

    def parse(self) -> ExprNode:
        """Parse the whole token stream, requiring end-of-input."""
        if not self._tokens:
            raise _SyntaxError("empty expression")
        node = self._add()
        leftover = self._peek()
        if leftover is not None:
            raise _SyntaxError("unexpected trailing input {!r}".format(leftover.value))
        return node

    def parse_condition(self) -> ExprNode:
        """Parse the whole token stream as a condition."""
        if not self._tokens:
            raise _SyntaxError("empty condition")
        node = self._cond_or()
        leftover = self._peek()
        if leftover is not None:
            raise _SyntaxError("unexpected trailing input {!r}".format(leftover.value))
        return node

    # -- condition grammar -------------------------------------------

    def _cond_or(self) -> ExprNode:
        node = self._cond_and()
        while self._match_ident("or"):
            node = LogicalOr(node, self._cond_and())
        return node

    def _cond_and(self) -> ExprNode:
        node = self._cond_not()
        while self._match_ident("and"):
            node = LogicalAnd(node, self._cond_not())
        return node

    def _cond_not(self) -> ExprNode:
        if self._match_ident("not"):
            return LogicalNot(self._cond_not())

        peeked = self._peek()
        if (peeked is not None) and (peeked.token_type == TokenType.LPAREN):
            saved = self._index
            try:
                self._advance()
                node = self._cond_or()
                self._expect(TokenType.RPAREN, "')'")
                if not self._is_comp_op(self._peek()):
                    return node
            except _SyntaxError:
                pass
            self._index = saved

        return self._cond_cmp()

    def _cond_cmp(self) -> ExprNode:
        left = self._cond_operand()
        token = self._peek()
        if (token is not None) and (self._is_comp_op(token)):
            self._advance()
            right = self._cond_operand()
            return Compare(str(token.value), left, right)
        return left

    def _cond_operand(self) -> ExprNode:
        token = self._peek()
        if token is None:
            raise _SyntaxError("unexpected end of condition")

        if token.token_type == TokenType.STRING:
            self._advance()
            return LiteralValue(token.value)

        if token.token_type == TokenType.IDENT:
            lowered = str(token.value).lower()
            if lowered in ("true", "false"):
                self._advance()
                return LiteralValue(lowered == "true")
            if lowered in ("null", "none"):
                self._advance()
                return LiteralValue(None)
            next_token = self._peek_next()
            if (next_token is None) or (next_token.token_type != TokenType.LPAREN):
                self._advance()
                return LiteralValue(token.value)

        return self._add()

    def _add(self) -> ExprNode:
        node = self._mul()
        while self._match_op("+", "-"):
            op = self._tokens[self._index - 1].value
            node = Binary(op, node, self._mul())
        return node

    def _mul(self) -> ExprNode:
        node = self._unary()
        while self._match_op("*", "/", "//", "%"):
            op = self._tokens[self._index - 1].value
            node = Binary(op, node, self._unary())
        return node

    def _unary(self) -> ExprNode:
        if self._match_op("+", "-"):
            op = self._tokens[self._index - 1].value
            return Unary(op, self._unary())
        return self._power()

    def _power(self) -> ExprNode:
        base = self._primary()
        if self._match_op("**"):
            # Right-associative, and the exponent may itself be unary:
            # ``2 ** 3 ** 2`` -> 512, ``2 ** -1`` -> 0.5.
            return Binary("**", base, self._unary())
        return base

    def _primary(self) -> ExprNode:
        token = self._advance()
        if token is None:
            raise _SyntaxError("unexpected end of expression")

        if token.token_type == TokenType.NUMBER:
            return NumberLit(token.value)

        if token.token_type == TokenType.ATOM:
            return AtomRef(token.value)

        if token.token_type == TokenType.IDENT:
            if token.value == "select":
                self._expect(TokenType.LPAREN, "'(' after select")
                condition = self._cond_or()
                self._expect(TokenType.COMMA, "',' after select condition")
                then_node = self._add()
                self._expect(TokenType.COMMA, "',' after select then branch")
                else_node = self._add()
                self._expect(TokenType.RPAREN, "')'")
                return Select(condition, then_node, else_node)

            self._expect(TokenType.LPAREN, "'(' after function name")
            args = [self._add()]
            while self._match(TokenType.COMMA):
                args.append(self._add())
            self._expect(TokenType.RPAREN, "')'")
            return Call(token.value, args)

        if token.token_type == TokenType.LPAREN:
            node = self._add()
            self._expect(TokenType.RPAREN, "')'")
            return node

        raise _SyntaxError("unexpected token {!r}".format(token.value))


# ---------------------------------------------------------------------------
# Public parse entry points
# ---------------------------------------------------------------------------


def parse_parts(parts: Sequence[Part]) -> Optional[ExprNode]:
    """Return the AST when *parts* is exactly one expression, else ``None``.

    ``None`` means "not an expression" - the caller falls back to a
    template.  Malformed *atoms* are not this function's business; they are
    reported by :func:`strata_config.atoms.scan` before parsing starts.
    """
    try:
        tokens = tokenize_parts(parts)
        if not tokens:
            return None
        return _Parser(tokens).parse()
    except _SyntaxError:
        return None


def parse_parts_strict(parts: Sequence[Part], source: str) -> ExprNode:
    """Parse *parts* as an expression, raising on any syntax problem.

    Used for ``!expr``, where the author has explicitly claimed that the
    value is an expression.
    """
    try:
        tokens = tokenize_parts(parts)
        return _Parser(tokens).parse()
    except _SyntaxError as exc:
        raise ConfigExpressionError(
            "Failed to parse expression {!r}: {}.".format(source, exc)
        )


def parse_condition_parts(
    parts: Sequence[Part],
    source: str,
) -> ExprNode:
    """Parse *parts* as a condition.

    Conditions are only reachable from ``!if`` and the ``select`` special
    form; a malformed condition is therefore a parse error, not a value
    that silently becomes text.
    """
    try:
        tokens = tokenize_parts(parts)
        if not tokens:
            raise _SyntaxError("empty condition")
        return _Parser(tokens).parse_condition()
    except _SyntaxError as exc:
        raise ConfigParseError("Invalid condition {!r}: {}.".format(source, exc))


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

AtomResolver = Callable[[Atom], Any]


def evaluate(
    node: ExprNode,
    resolve_atom: AtomResolver,
    source: str = "",
    path: Tuple[str, ...] = (),
) -> Number:
    """Evaluate *node*, asking *resolve_atom* for each atom's value."""
    if isinstance(node, NumberLit):
        return node.value

    if isinstance(node, AtomRef):
        return to_number(resolve_atom(node.atom), node.atom, source)

    if isinstance(node, Unary):
        operand = evaluate(node.operand, resolve_atom, source, path)
        if node.op == "-":
            return -operand
        return operand

    if isinstance(node, Call):
        args = [evaluate(arg, resolve_atom, source, path) for arg in node.args]
        return _apply_function(node.name, args, source)

    if isinstance(node, Binary):
        left = evaluate(node.left, resolve_atom, source, path)
        right = evaluate(node.right, resolve_atom, source, path)
        return _apply_binary(node.op, left, right)

    if isinstance(node, Select):
        condition = evaluate_condition(node.condition, resolve_atom, source, path)
        chosen = node.then_node if condition else node.else_node
        return evaluate(chosen, resolve_atom, source, path)

    raise ConfigExpressionError(
        "Internal error: unknown expression node {}.".format(type(node).__name__)
    )


def evaluate_value(
    node: ExprNode,
    resolve_atom: AtomResolver,
    source: str = "",
    path: Tuple[str, ...] = (),
) -> Any:
    """Evaluate *node* as a **value**, without numeric coercion.

    Used by comparisons: ``${mode} == "qat"`` needs the raw string, while
    an arithmetic subtree (``${a} + ${b}``) still evaluates numerically.
    """
    if isinstance(node, LiteralValue):
        return node.value
    if isinstance(node, NumberLit):
        return node.value
    if isinstance(node, AtomRef):
        return resolve_atom(node.atom)
    if isinstance(node, (Unary, Binary, Call, Select)):
        return evaluate(node, resolve_atom, source, path)
    raise ConfigExpressionError(
        "Internal error: {} is not a value node.".format(type(node).__name__)
    )


def evaluate_condition(
    node: ExprNode,
    resolve_atom: AtomResolver,
    source: str = "",
    path: Tuple[str, ...] = (),
) -> bool:
    """Evaluate a condition, returning a real ``bool``."""
    if isinstance(node, Compare):
        left = evaluate_value(node.left, resolve_atom, source, path)
        right = evaluate_value(node.right, resolve_atom, source, path)
        return compare(node.op, left, right, source, path)

    if isinstance(node, LogicalAnd):
        left = _bool_operand(node.left, "and", "left", resolve_atom, source, path)
        if not left:
            return False
        return _bool_operand(node.right, "and", "right", resolve_atom, source, path)

    if isinstance(node, LogicalOr):
        left = _bool_operand(node.left, "or", "left", resolve_atom, source, path)
        if left:
            return True
        return _bool_operand(node.right, "or", "right", resolve_atom, source, path)

    if isinstance(node, LogicalNot):
        operand = _strict_bool_operand(node.operand, "not", resolve_atom, source, path)
        return not operand

    value = evaluate_value(node, resolve_atom, source, path)
    return require_bool(value, source, path)


def _bool_operand(
    node: ExprNode,
    operator: str,
    side: str,
    resolve_atom: AtomResolver,
    source: str,
    path: Tuple[str, ...],
) -> bool:
    """Evaluate one ``and`` / ``or`` operand with W4 warning semantics."""
    if isinstance(node, (Compare, LogicalAnd, LogicalOr, LogicalNot)):
        return evaluate_condition(node, resolve_atom, source, path)
    value = evaluate_value(node, resolve_atom, source, path)
    return warn_non_bool(value, operator, side, source, path)


def _strict_bool_operand(
    node: ExprNode,
    operator: str,
    resolve_atom: AtomResolver,
    source: str,
    path: Tuple[str, ...],
) -> bool:
    """Evaluate a ``not`` operand; non-bool is a hard type error."""
    if isinstance(node, (Compare, LogicalAnd, LogicalOr, LogicalNot)):
        return evaluate_condition(node, resolve_atom, source, path)
    value = evaluate_value(node, resolve_atom, source, path)
    return require_bool(
        value,
        source,
        path,
        what="operand of '{}'".format(operator),
    )


def _apply_binary(op: str, left: Number, right: Number) -> Number:
    """Apply a binary operator, mapping runtime failures to config errors."""
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        if right == 0:
            raise ConfigExpressionError("Division by zero.")
        return left / right
    if op == "//":
        if right == 0:
            raise ConfigExpressionError("Floor division by zero.")
        return left // right
    if op == "%":
        if right == 0:
            raise ConfigExpressionError("Modulo by zero.")
        return left % right
    if op == "**":
        return _apply_power(left, right)
    raise ConfigExpressionError("Unknown operator '{}'.".format(op))


def _apply_power(left: Number, right: Number) -> Number:
    """``left ** right`` with an exponent bound and a real-result guarantee."""
    if isinstance(right, int) and (abs(right) > MAX_POW_EXPONENT):
        raise ConfigExpressionError(
            "Exponent {} is out of range (limit {}).".format(right, MAX_POW_EXPONENT)
        )
    try:
        result = left**right
    except ZeroDivisionError:
        raise ConfigExpressionError(
            "Zero cannot be raised to a negative power ({} ** {}).".format(left, right)
        )
    except OverflowError as exc:
        raise ConfigExpressionError(
            "Overflow in '{} ** {}': {}.".format(left, right, exc)
        )
    if isinstance(result, complex):
        raise ConfigExpressionError(
            "Result of '{} ** {}' is not a real number.".format(left, right)
        )
    return result


def _apply_function(name: str, args: List[Number], source: str) -> Number:
    """Call a whitelisted function, with arity and argument checks."""
    spec = _FUNCTION_SPECS.get(name)
    if spec is None:
        raise ConfigExpressionError(
            "Unknown function '{}'{}; known functions are {}.".format(
                name,
                " in expression {!r}".format(source) if source else "",
                ", ".join(sorted(FUNCTION_NAMES)),
            )
        )

    func, min_args, max_args = spec
    count = len(args)
    if count < min_args:
        raise ConfigExpressionError(
            "{}() takes at least {} argument{} ({} given).".format(
                name, min_args, "" if min_args == 1 else "s", count
            )
        )
    if (max_args is not None) and (count > max_args):
        raise ConfigExpressionError(
            "{}() takes exactly {} argument{} ({} given).".format(
                name, max_args, "" if max_args == 1 else "s", count
            )
        )

    if (name in ("min", "max")) and (count == 1):
        # Python's min()/max() take an iterable; a single operand is the
        # identity here (``min(${a})`` == ``${a}``).
        return args[0]

    if (name == "round") and (count == 2):
        digits = args[1]
        if isinstance(digits, bool) or not isinstance(digits, int):
            raise ConfigExpressionError(
                "round() needs an integer number of digits, got {!r}.".format(digits)
            )

    try:
        result = func(*args)
    except (TypeError, ValueError, OverflowError, ZeroDivisionError) as exc:
        raise ConfigExpressionError("{}() failed on {}: {}.".format(name, args, exc))

    if isinstance(result, complex):
        raise ConfigExpressionError("{}() returned a non-real number.".format(name))
    return result


# ---------------------------------------------------------------------------
# Value <-> number / text conversions
# ---------------------------------------------------------------------------


def to_number(
    value: Any,
    atom: Optional[Atom] = None,
    source: str = "",
) -> Number:
    """Coerce an operand to a number, or report why it cannot be one.

    Accepted: ``int``, ``float``, and **numeric-shaped strings** - the
    latter use the very same number production as literals, so ``"5"``
    (an environment variable) becomes the *integer* 5 and ``"1e-5"``
    becomes a float, exactly as the equivalent literal would.

    Rejected: ``bool`` (Python's ``True == 1`` is a wart, not a feature),
    ``None``, dates, containers, and non-numeric text.
    """
    if isinstance(value, bool):
        raise _operand_error(value, atom, source)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        if is_number_text(value):
            return parse_number_text(value)
        raise _operand_error(value, atom, source)
    raise _operand_error(value, atom, source)


def _operand_error(
    value: Any,
    atom: Optional[Atom],
    source: str,
) -> ConfigExpressionError:
    """Build the standard "this operand is not a number" error."""
    where = ""
    if atom is not None:
        where = " from {}".format(describe(atom))
    elif source:
        where = " in expression {!r}".format(source)
    return ConfigExpressionError(
        "Non-numeric operand in expression: {!r}{}.  Only numbers and "
        "numeric-shaped strings can be operands; quote the value to keep "
        "it as text.".format(value, where)
    )


def to_text(value: Any) -> str:
    """Render *value* as text - **only** used when an atom sits next to a
    fragment (a template), or when ``!text`` forces it.

    A bare reference keeps its type instead: ``"${n}"`` with ``n: 7``
    yields the integer ``7``, not ``"7"``.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(value)
    if value is None:
        return "null"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (Mapping, list, tuple, set, frozenset)):
        return _container_text(value)
    return str(value)


def _container_text(value: Any) -> str:
    """Render a container as JSON-ish flow text: ``[1, 2.5, "three"]``."""
    if isinstance(value, Mapping):
        pairs = [
            "{}: {}".format(_container_text(key), _container_text(item))
            for key, item in value.items()
        ]
        return "{" + ", ".join(pairs) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_container_text(item) for item in value) + "]"
    if isinstance(value, (set, frozenset)):
        return "[" + ", ".join(_container_text(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(str(value), ensure_ascii=False)
    if isinstance(value, (int, float)):
        return str(value)
    if value is None:
        return "null"
    if isinstance(value, (date, datetime)):
        return json.dumps(value.isoformat())
    return json.dumps(str(value), ensure_ascii=False)


# ---------------------------------------------------------------------------
# Backwards-compatible facade
# ---------------------------------------------------------------------------


class Calculator(object):
    """Evaluate a plain arithmetic string - **Interpreter pattern**.

    This is the standalone entry point used by tests and by anything that
    has an expression *text* rather than a value with atoms.  The value
    layer uses :func:`parse_parts` / :func:`evaluate` directly.

        >>> Calculator().calc("1 + 2 * 3")
        7
    """

    FUNCTION_MAP: Dict[str, Any] = {
        name: spec[0] for name, spec in _FUNCTION_SPECS.items()
    }

    def calc(self, expr: str) -> Number:
        """Parse and evaluate *expr*.

        Raises:
            ConfigExpressionError: On any syntax or runtime failure, and if
                *expr* contains ``${}`` / ``$ENV{}`` atoms (those need the
                resolver's scope, which this facade does not have).
        """
        from strata_config.atoms import scan

        parts = scan(expr)
        if any(isinstance(part, Atom) for part in parts):
            raise ConfigExpressionError(
                "Calculator.calc() cannot evaluate atoms; use the resolver "
                "pipeline instead (got {!r}).".format(expr)
            )
        node = parse_parts_strict(parts, expr)
        return evaluate(node, _no_atoms, expr)


def _no_atoms(atom: Atom) -> Any:
    """Atom resolver used by :meth:`Calculator.calc` (never called)."""
    raise ConfigExpressionError(
        "No scope available to resolve {}.".format(describe(atom))
    )
