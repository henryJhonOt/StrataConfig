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

"""Tests for :mod:`strata_config.calculator` - Interpreter pattern.

The expression layer is a lexer, a recursive-descent parser and an
evaluator.  Public surfaces under test:

- :func:`tokenize_parts`      parts -> token stream (atoms become terminals)
- :func:`parse_parts`         shape check: "is this text an expression?"
- :func:`parse_parts_strict`  ``!expr``: parse or fail loudly
- :func:`evaluate`            AST + atom values -> number
- :class:`Calculator`         the standalone ``calc(text)`` facade
"""

import math

import pytest

from strata_config import atoms
from strata_config.calculator import (
    MAX_POW_EXPONENT,
    Binary,
    Calculator,
    evaluate,
    has_operation,
    parse_parts,
    parse_parts_strict,
    to_number,
    to_text,
    tokenize_parts,
)
from strata_config.exceptions import ConfigExpressionError


def parts_of(expr):
    """Scan *expr* the way the value layer does, then tokenize it."""
    return tokenize_parts(atoms.scan(expr))


def ast_of(expr):
    """Parse *expr* strictly (the ``!expr`` path)."""
    return parse_parts_strict(atoms.scan(expr), expr)


def calc(expr):
    """Evaluate a plain expression (no atoms) through the facade."""
    return Calculator().calc(expr)


# ===================================================================
# Tokenizer
# ===================================================================


class TestTokenize(object):
    """Lexer: text -> token stream."""

    def test_single_integer(self):
        tokens = parts_of("42")
        assert len(tokens) == 1
        assert tokens[0].token_type.name == "NUMBER"
        assert tokens[0].value == 42
        assert isinstance(tokens[0].value, int)

    def test_single_float(self):
        tokens = parts_of("3.14")
        assert len(tokens) == 1
        assert tokens[0].value == 3.14
        assert isinstance(tokens[0].value, float)

    def test_digit_separators(self):
        assert parts_of("1_000")[0].value == 1000

    def test_leading_dot_is_not_a_number(self):
        # The number production requires a non-empty integer part: .5 is not a number, so the whole string is not an expression
        assert parse_parts(atoms.scan(".5")) is None
        with pytest.raises(ConfigExpressionError):
            calc(".5")

    def test_simple_addition_tokens(self):
        tokens = parts_of("1 + 2")
        kinds = [token.token_type.name for token in tokens]
        assert kinds == ["NUMBER", "OP", "NUMBER"]
        assert [token.value for token in tokens] == [1, "+", 2]

    def test_all_binary_operators(self):
        for op in ("+", "-", "*", "/", "//", "%", "**"):
            tokens = parts_of("1 {} 2".format(op))
            assert len(tokens) == 3
            assert tokens[1].value == op

    def test_parentheses_and_comma(self):
        tokens = parts_of("(1, 2)")
        kinds = [token.token_type.name for token in tokens]
        assert kinds == ["LPAREN", "NUMBER", "COMMA", "NUMBER", "RPAREN"]

    def test_function_name_is_an_identifier_token(self):
        tokens = parts_of("min(1, 2)")
        assert tokens[0].token_type.name == "IDENT"
        assert tokens[0].value == "min"

    def test_atom_becomes_a_single_terminal(self):
        tokens = parts_of("${a} * 2")
        kinds = [token.token_type.name for token in tokens]
        assert kinds == ["ATOM", "OP", "NUMBER"]
        assert tokens[0].value.kind == atoms.KIND_CONFIG

    def test_whitespace_insensitivity(self):
        tokens = parts_of("  1\t+\n2  ")
        assert [token.value for token in tokens] == [1, "+", 2]


# ===================================================================
# Shape check: is this text an expression?
# ===================================================================


class TestShape(object):
    """``parse_parts`` answers "expression or plain text?" from text alone."""

    def test_arithmetic_text(self):
        assert parse_parts(atoms.scan("2 + 3")) is not None

    def test_bare_word_is_not_an_expression(self):
        assert parse_parts(atoms.scan("resnet50")) is None

    def test_path_like_text_is_not_an_expression(self):
        assert parse_parts(atoms.scan("foo/bar")) is None

    def test_version_string_is_not_an_expression(self):
        assert parse_parts(atoms.scan("v1.4.4")) is None

    def test_trailing_operator_is_not_an_expression(self):
        assert parse_parts(atoms.scan("1 +")) is None

    def test_empty_text_is_not_an_expression(self):
        assert parse_parts(atoms.scan("")) is None

    def test_parens_around_one_atom_are_not_an_operation(self):
        """``(${a})`` is syntactically valid, but has no operation node, so it is still text."""
        node = parse_parts(atoms.scan("(${a})"))
        assert node is not None
        assert has_operation(node) is False

    def test_unary_minus_on_an_atom_is_an_operation(self):
        node = parse_parts(atoms.scan("-${a}"))
        assert node is not None
        assert has_operation(node) is True

    def test_unknown_function_is_shape_valid(self):
        """A misspelled name is an **evaluation-time** error (I4: prefer loud failure over silent fallback)."""
        assert parse_parts(atoms.scan("foo(${a}) + 1")) is not None
        with pytest.raises(ConfigExpressionError, match="Unknown function"):
            calc("foo(1) + 1")

    def test_function_without_arguments_is_not_an_expression(self):
        assert parse_parts(atoms.scan("min()")) is None

    def test_strict_parse_reports_syntax_errors(self):
        with pytest.raises(ConfigExpressionError, match="Failed to parse"):
            parse_parts_strict(atoms.scan("1 +"), "1 +")

    def test_strict_parse_rejects_non_expressions(self):
        with pytest.raises(ConfigExpressionError, match="Failed to parse"):
            parse_parts_strict(atoms.scan("abc + 1"), "abc + 1")


# ===================================================================
# Evaluator: basic arithmetic
# ===================================================================


class TestBasicArithmetic(object):
    """+, -, *, /, //, %, ** operations."""

    def test_addition(self):
        assert calc("1 + 2") == 3

    def test_subtraction(self):
        assert calc("5 - 3") == 2

    def test_multiplication(self):
        assert calc("3 * 4") == 12

    def test_true_division(self):
        assert calc("6 / 2") == 3.0
        assert isinstance(calc("6 / 2"), float)

    def test_floor_division(self):
        assert calc("7 // 2") == 3
        assert isinstance(calc("7 // 2"), int)

    def test_floor_division_negative(self):
        assert calc("-7 // 2") == -4

    def test_modulo(self):
        assert calc("7 % 3") == 1
        assert calc("-7 % 3") == 2  # Python semantics

    def test_power(self):
        assert calc("2 ** 10") == 1024

    def test_negative_result(self):
        assert calc("3 - 10") == -7

    def test_mixed_int_float(self):
        result = calc("2 * 3.5")
        assert result == 7.0
        assert isinstance(result, float)


# ===================================================================
# Evaluator: precedence and associativity
# ===================================================================


class TestPrecedence(object):
    """Python's precedence table, copied deliberately."""

    def test_mul_before_add(self):
        assert calc("1 + 2 * 3") == 7

    def test_mul_before_sub(self):
        assert calc("10 - 2 * 3") == 4

    def test_div_before_add(self):
        assert calc("1 + 6 / 2") == 4.0

    def test_same_precedence_left_to_right(self):
        assert calc("10 - 3 + 2") == 9
        assert calc("12 / 3 * 2") == 8.0

    def test_floor_div_precedence(self):
        assert calc("7 // 2 + 1") == 4
        assert calc("1 + 7 // 2") == 4

    def test_power_binds_tighter_than_mul(self):
        assert calc("2 * 3 ** 2") == 18

    def test_power_is_right_associative(self):
        assert calc("2 ** 3 ** 2") == 512

    def test_unary_minus_binds_looser_than_power(self):
        # Same as Python: -2 ** 2 == -4
        assert calc("-2 ** 2") == -4

    def test_power_with_negative_exponent(self):
        assert calc("2 ** -1") == 0.5

    def test_unary_plus(self):
        assert calc("+5 - +2") == 3


# ===================================================================
# Evaluator: parentheses
# ===================================================================


class TestParentheses(object):
    """Parentheses override default precedence."""

    def test_simple_grouping(self):
        assert calc("(1 + 2) * 3") == 9

    def test_nested_parentheses(self):
        assert calc("((1 + 2)) * 3") == 9

    def test_deeply_nested(self):
        assert calc("(1 + (2 * (3 + 4)))") == 15

    def test_redundant_parens(self):
        assert calc("(((5)))") == 5

    def test_missing_close_paren_raises(self):
        with pytest.raises(ConfigExpressionError, match="Failed to parse"):
            calc("(1 + 2")

    def test_missing_open_paren_raises(self):
        with pytest.raises(ConfigExpressionError, match="Failed to parse"):
            calc("1 + 2)")


# ===================================================================
# Evaluator: functions
# ===================================================================


class TestFunctions(object):
    """min / max / abs / round / floor / ceil."""

    def test_min_two_args(self):
        assert calc("min(10, 20)") == 10

    def test_max_two_args(self):
        assert calc("max(10, 20)") == 20

    def test_min_three_args(self):
        assert calc("min(5, 10, 3)") == 3

    def test_max_three_args(self):
        assert calc("max(5, 10, 3)") == 10

    def test_min_single_arg(self):
        assert calc("min(42)") == 42

    def test_max_single_arg(self):
        assert calc("max(42)") == 42

    def test_nested_functions(self):
        assert calc("min(max(1, 5), 3)") == 3

    def test_deeply_nested_functions(self):
        assert calc("max(min(1, 2), min(3, 4))") == 3

    def test_function_with_expression_args(self):
        assert calc("min(1 + 2, 3 * 2)") == 3

    def test_expression_with_function(self):
        assert calc("min(10, 20) + 5") == 15

    def test_function_with_spaces_in_args(self):
        assert calc("max( 1 , 2 , 3 )") == 3

    def test_function_with_floats(self):
        result = calc("min(1.5, 2.3, 0.7)")
        assert result == 0.7
        assert isinstance(result, float)

    def test_abs(self):
        assert calc("abs(5)") == 5
        assert calc("abs(-5)") == 5
        assert calc("abs(-3.14)") == 3.14

    def test_round_default(self):
        assert calc("round(3.6)") == 4

    def test_round_is_bankers_rounding(self):
        assert calc("round(2.5)") == 2
        assert calc("round(0.625, 2)") == 0.62

    def test_round_with_ndigits(self):
        assert calc("round(3.14159, 2)") == 3.14

    def test_round_requires_integer_ndigits(self):
        with pytest.raises(ConfigExpressionError, match="integer number of digits"):
            calc("round(3.14159, 2.0)")

    def test_floor(self):
        assert calc("floor(3.9)") == 3
        assert isinstance(calc("floor(3.9)"), int)

    def test_floor_negative(self):
        assert calc("floor(-3.1)") == -4

    def test_ceil(self):
        assert calc("ceil(3.1)") == 4
        assert isinstance(calc("ceil(3.1)"), int)

    def test_ceil_negative(self):
        assert calc("ceil(-3.9)") == -3

    def test_unknown_function_names_the_function(self):
        with pytest.raises(ConfigExpressionError, match="foo"):
            calc("foo(1, 2)")

    def test_wrong_arity_names_the_function(self):
        with pytest.raises(ConfigExpressionError, match="abs"):
            calc("abs(1, 2)")

    def test_too_few_arguments(self):
        with pytest.raises(ConfigExpressionError, match="min"):
            calc("min()")


# ===================================================================
# Evaluator: runtime errors
# ===================================================================


class TestErrors(object):
    """Every failure is loud, and says which operation failed."""

    def test_division_by_zero(self):
        with pytest.raises(ConfigExpressionError, match="Division by zero"):
            calc("1 / 0")

    def test_floor_division_by_zero(self):
        with pytest.raises(ConfigExpressionError, match="Floor division by zero"):
            calc("1 // 0")

    def test_modulo_by_zero(self):
        with pytest.raises(ConfigExpressionError, match="Modulo by zero"):
            calc("1 % 0")

    def test_zero_to_negative_power(self):
        with pytest.raises(ConfigExpressionError, match="negative power"):
            calc("0 ** -1")

    def test_exponent_is_bounded(self):
        assert calc("2 ** {}".format(MAX_POW_EXPONENT)) > 0
        with pytest.raises(ConfigExpressionError, match="out of range"):
            calc("2 ** {}".format(MAX_POW_EXPONENT + 1))

    def test_negative_root_is_refused(self):
        with pytest.raises(ConfigExpressionError, match="not a real number"):
            calc("(-8) ** 0.5")

    def test_empty_expression(self):
        with pytest.raises(ConfigExpressionError):
            parse_parts_strict([], "")

    def test_whitespace_only_expression(self):
        with pytest.raises(ConfigExpressionError):
            calc("   ")


# ===================================================================
# Operand conversion
# ===================================================================


class TestOperands(object):
    """What may enter an expression, and what may become text."""

    def test_numbers_pass_through(self):
        assert to_number(7) == 7
        assert to_number(0.5) == 0.5

    def test_numeric_shaped_strings_become_numbers(self):
        assert to_number("5") == 5
        assert isinstance(to_number("5"), int)
        assert to_number("1e-5") == 1e-5
        assert isinstance(to_number("1e-5"), float)

    def test_bool_is_not_a_number(self):
        # Python's True == 1 is a trap, not a feature
        with pytest.raises(ConfigExpressionError, match="Non-numeric operand"):
            to_number(True)

    def test_text_is_not_a_number(self):
        with pytest.raises(ConfigExpressionError, match="resnet50"):
            to_number("resnet50")

    def test_none_is_not_a_number(self):
        with pytest.raises(ConfigExpressionError):
            to_number(None)

    def test_to_text_renders_scalars(self):
        assert to_text("x") == "x"
        assert to_text(7) == "7"
        assert to_text(0.1) == "0.1"
        assert to_text(True) == "true"
        assert to_text(False) == "false"
        assert to_text(None) == "null"

    def test_to_text_renders_containers_as_flow(self):
        assert to_text([1, 2.5, "three"]) == '[1, 2.5, "three"]'
        assert to_text({"a": 1, "b": "y"}) == '{"a": 1, "b": "y"}'


# ===================================================================
# Edge cases and complex nesting
# ===================================================================


class TestEdgeCases(object):
    """Boundary behaviour."""

    def test_single_number(self):
        assert calc("42") == 42

    def test_single_float(self):
        assert calc("3.14") == 3.14

    def test_large_integers(self):
        big = 10**18
        assert calc("{} + {}".format(big, big)) == big * 2

    def test_very_small_float(self):
        assert math.isclose(calc("1e-10 * 1e-10"), 1e-20)

    def test_scientific_notation(self):
        assert calc("1e3 + 2e2") == 1200.0
        assert calc("2 * 1e-3") == 0.002

    def test_many_operations(self):
        assert calc(" + ".join(["1"] * 100)) == 100

    def test_float_precision(self):
        assert math.isclose(calc("1.0 / 3.0"), 1.0 / 3.0)

    def test_multiple_paren_groups(self):
        assert calc("(1 + 2) * (3 + 4)") == 21
        assert calc("(10 - 3) * (5 + 2) / 7") == 7.0

    def test_two_functions_in_expression(self):
        assert calc("min(1, 2) + max(3, 4)") == 5
        assert calc("max(10, 5) - min(10, 5)") == 5

    def test_function_with_precedence(self):
        assert calc("1 + min(2, 3) * 4") == 9
        assert calc("max(1, 5) * min(2, 4) + 3") == 13

    def test_unary_minus_combined(self):
        assert calc("-5 + 3") == -2
        assert calc("min(-1, -2)") == -2
        assert calc("max(-1, -2)") == -1
        assert calc("-(1 + 2)") == -3
        assert calc("-min(5, 3)") == -3
        assert calc("-3 * -4") == 12

    def test_expression_inside_function_args(self):
        assert calc("min(1 + 2 * 3, max(4, 5) / 2)") == 2.5
        assert math.isclose(calc("max(min(1+1, 3*2), 10/3)"), 10.0 / 3.0)

    def test_deeply_nested_arithmetic(self):
        assert calc("((((1 + 2) * 3) - 4) / 5)") == 1.0

    def test_int_to_float_in_expression(self):
        result = calc("2 * 3.0")
        assert isinstance(result, float)
        assert result == 6.0

    def test_pure_int_expression_is_int(self):
        assert isinstance(calc("2 + 3"), int)

    def test_division_always_float(self):
        assert isinstance(calc("4 / 2"), float)

    def test_floor_division_always_int(self):
        assert isinstance(calc("4 // 2"), int)


# ===================================================================
# Atoms in expressions
# ===================================================================


class TestAtoms(object):
    """Atoms are values in leaf slots - never syntax."""

    @staticmethod
    def _resolve(atom):
        values = {
            "a": 10,
            "b": 4,
            "text": "resnet50",
            "op": "* 2",
            "num_text": "5",
        }
        if atom.kind == atoms.KIND_LITERAL:
            return atom.value
        if atom.kind == atoms.KIND_ENV:
            return values["num_text"]
        return values[atom.path[0]]

    def _eval(self, expr):
        node = parse_parts(atoms.scan(expr))
        assert node is not None
        return evaluate(node, self._resolve, expr)

    def test_atom_as_operand(self):
        assert self._eval("${a} + ${b}") == 14

    def test_numeric_shaped_value_is_coerced(self):
        assert self._eval("${num_text} * 2") == 10

    def test_literal_atom(self):
        assert self._eval("${12} + ${0.5}") == 12.5

    def test_value_cannot_change_the_expression_shape(self):
        """${op} has the value "* 2", but it is substituted as a **value**, so it cannot act as an operator."""
        with pytest.raises(ConfigExpressionError, match="Non-numeric operand"):
            self._eval("${a} + ${op}")

    def test_text_operand_is_refused(self):
        with pytest.raises(ConfigExpressionError, match="resnet50"):
            self._eval("${text} * 2")

    def test_ast_is_built_before_values_are_substituted(self):
        node = ast_of("${a} + ${b} * 2")
        # Structure is determined by text alone: the two atoms are leaves, the multiplication node is below
        assert isinstance(node, Binary)
        assert has_operation(node) is True
        assert node.op == "+"
        assert isinstance(node.right, Binary)
        assert node.right.op == "*"
