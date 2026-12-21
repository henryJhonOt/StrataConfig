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

"""Tests for :mod:`strata_config.strategies` - Strategy pattern.

The contract under test is the **classification cascade**: a scalar's
category is a function of its own ``(text, style, tag)`` and nothing else.
Data is never consulted, which is what makes these tests possible without
a tree: the classifier answers, and the strategies are then handed a
plain ``resolve_atom`` callable.
"""

import pytest

from strata_config import atoms
from strata_config.exceptions import ConfigExpressionError, ConfigParseError
from strata_config.scalar import TAG_EXPR, TAG_TEXT, make_scalar
from strata_config.strategies import (
    CATEGORY_EXPRESSION,
    CATEGORY_LITERAL,
    CATEGORY_REF,
    CATEGORY_TEMPLATE,
    DEFAULT_STRATEGIES,
    LiteralStrategy,
    RefStrategy,
    ValueClassifier,
)

PLAIN = None  # PyYAML node.style for an unquoted scalar
QUOTED = '"'

VALUES = {
    "a": 10,
    "b": 20,
    "lr": 0.001,
    "name": "resnet",
    "str_val": "hello",
    "op": "* 2",
    "nested": {"lv2": {"lv3": "deep"}},
    "list": [1, 2.5, "three"],
}


def resolve_atom(atom):
    """Stand-in for the resolver's lookup, for the strategy-level tests.

    Dotted paths are walked the way the resolver walks them, so the
    strategy-level tests see the same values an end-to-end load would.
    """
    if atom.kind == atoms.KIND_LITERAL:
        return atom.value
    if atom.kind == atoms.KIND_ENV:
        return "5"
    cursor = VALUES
    for segment in atom.path:
        cursor = cursor[segment]
    return cursor


def classify(value):
    return ValueClassifier().classify(value).category


def plain(text):
    return make_scalar(text, PLAIN)


def quoted(text):
    return make_scalar(text, QUOTED)


def tagged(text, tag):
    return make_scalar(text, PLAIN, tag)


def apply(value):
    """Classify *value* and run the strategy registered for its category."""
    classification = ValueClassifier().classify(value)
    strategy = DEFAULT_STRATEGIES[classification.category]
    return strategy.apply(classification, resolve_atom)


# ===================================================================
# Classification: the four categories
# ===================================================================


class TestClassification(object):
    """Text in, category out."""

    def test_non_strings_are_literals(self):
        for value in (42, 0.5, True, None, [1, 2], {"a": 1}):
            assert classify(value) == CATEGORY_LITERAL

    def test_plain_text_is_a_literal(self):
        assert classify(plain("hello world")) == CATEGORY_LITERAL
        assert classify(plain("resnet50")) == CATEGORY_LITERAL
        assert classify(plain("v1.4.4")) == CATEGORY_LITERAL
        assert classify(plain("a * b")) == CATEGORY_LITERAL
        assert classify(plain("100%")) == CATEGORY_LITERAL
        assert classify(plain("")) == CATEGORY_LITERAL

    def test_arithmetic_without_atoms_is_a_literal(self):
        """Expressions without atoms are literals by default: use !expr to evaluate (see 09_tags.ac)."""
        assert classify(plain("2 + 3")) == CATEGORY_LITERAL
        assert apply(plain("2 + 3")) == "2 + 3"

    def test_sole_atom_is_a_ref(self):
        assert classify(plain("${a}")) == CATEGORY_REF
        assert classify(plain("${nested.lv2.lv3}")) == CATEGORY_REF
        assert classify(plain("${12}")) == CATEGORY_REF
        assert classify(plain("$ENV{HOME}")) == CATEGORY_REF

    def test_atom_plus_fragment_is_a_template(self):
        assert classify(plain("run_${name}")) == CATEGORY_TEMPLATE
        assert classify(plain("${name}${b}")) == CATEGORY_TEMPLATE
        assert classify(plain("${a}${b}")) == CATEGORY_TEMPLATE
        assert classify(plain("${name}-x")) == CATEGORY_TEMPLATE

    def test_full_match_with_an_operation_is_an_expression(self):
        assert classify(plain("${a} + ${b}")) == CATEGORY_EXPRESSION
        assert classify(plain("min(${a}, ${b})")) == CATEGORY_EXPRESSION
        assert classify(plain("-${a}")) == CATEGORY_EXPRESSION
        assert classify(plain("1e5 * ${a}")) == CATEGORY_EXPRESSION

    def test_parens_alone_are_not_an_operation(self):
        assert classify(plain("(${a})")) == CATEGORY_TEMPLATE


# ===================================================================
# Quoting vetoes exactly one branch
# ===================================================================


class TestQuoting(object):
    """``style`` is consulted once, at the expression step."""

    def test_quoted_arithmetic_is_text(self):
        # Without atoms quoting is not required: it is already a literal
        assert classify(quoted("2 + 3")) == CATEGORY_LITERAL
        assert apply(quoted("2 + 3")) == "2 + 3"

    def test_quoted_expression_with_atoms_is_text(self):
        assert classify(quoted("${a} + ${b}")) == CATEGORY_TEMPLATE
        assert apply(quoted("${a} + ${b}")) == "10 + 20"

    def test_quoted_path_join_is_text(self):
        value = quoted("${name}/${b}")
        assert classify(value) == CATEGORY_TEMPLATE
        assert apply(value) == "resnet/20"

    def test_unquoted_path_join_is_division(self):
        # Unquoted ${dir}/${name} has division shape -> error at evaluation time (see errors/)
        value = plain("${name}/${b}")
        assert classify(value) == CATEGORY_EXPRESSION
        with pytest.raises(ConfigExpressionError, match="resnet"):
            apply(value)

    def test_quoted_sole_atom_is_still_a_type_preserving_ref(self):
        assert classify(quoted("${a}")) == CATEGORY_REF
        result = apply(quoted("${a}"))
        assert result == 10
        assert isinstance(result, int)

    def test_quoted_literal_keeps_its_characters(self):
        assert apply(quoted("10$")) == "10$"


# ===================================================================
# Tags outrank everything
# ===================================================================


class TestTags(object):
    """``!expr`` and ``!text`` are the explicit channel selectors."""

    def test_expr_tag_forces_an_expression(self):
        assert classify(tagged("2 + 3", TAG_EXPR)) == CATEGORY_EXPRESSION
        assert apply(tagged("2 + 3", TAG_EXPR)) == 5

    def test_expr_tag_outranks_quotes(self):
        value = make_scalar("2 + 3", QUOTED, TAG_EXPR)
        assert classify(value) == CATEGORY_EXPRESSION
        assert apply(value) == 5

    def test_expr_tag_on_a_non_expression_raises(self):
        with pytest.raises(ConfigExpressionError, match="Failed to parse"):
            apply(tagged("abc", TAG_EXPR))

    def test_expr_tag_with_atoms(self):
        assert apply(tagged("${a} * 2 + 1", TAG_EXPR)) == 21

    def test_text_tag_forces_a_template(self):
        assert classify(tagged("2 + 3", TAG_TEXT)) == CATEGORY_TEMPLATE
        assert apply(tagged("2 + 3", TAG_TEXT)) == "2 + 3"

    def test_text_tag_with_atoms(self):
        assert apply(tagged("${a} + 1", TAG_TEXT)) == "10 + 1"


# ===================================================================
# The escape
# ===================================================================


class TestEscape(object):
    """``$$`` is the one and only escape."""

    def test_escaped_atom_is_text(self):
        assert apply(plain("$${name}")) == "${name}"
        assert apply(plain("$$ENV{HOME}")) == "$ENV{HOME}"

    def test_escaped_atom_inside_a_template(self):
        assert apply(plain("prefix $${name} suffix")) == "prefix ${name} suffix"

    def test_escape_next_to_a_real_atom(self):
        assert apply(plain("$${name}_${name}")) == "${name}_resnet"

    def test_lone_dollar_is_ordinary(self):
        assert apply(plain("$HOME")) == "$HOME"

    def test_quotes_do_not_protect_the_dollar(self):
        assert apply(quoted("${name}")) == "resnet"


# ===================================================================
# Lexical failures
# ===================================================================


class TestLexicalErrors(object):
    """A malformed atom is a typo - even in a value that is "only text"."""

    def test_unclosed_atom_raises(self):
        with pytest.raises(ConfigParseError, match="Unclosed atom"):
            classify(plain("${a"))

    def test_unclosed_atom_in_quotes_raises(self):
        with pytest.raises(ConfigParseError, match="Unclosed atom"):
            classify(quoted("${a"))

    def test_empty_atom_raises(self):
        with pytest.raises(ConfigParseError, match="Empty atom"):
            classify(plain("${}"))

    def test_default_with_a_path_typo_raises(self):
        with pytest.raises(ConfigParseError):
            classify(plain("${a..b}"))


# ===================================================================
# Strategy behaviour
# ===================================================================


class TestLiteralStrategy(object):
    """Nothing to do: hand back what YAML produced."""

    def test_untouched(self):
        assert (
            LiteralStrategy().apply(
                ValueClassifier().classify(plain("hello")), resolve_atom
            )
            == "hello"
        )

    def test_non_string_untouched(self):
        assert apply(42) == 42
        assert apply([1, 2]) == [1, 2]
        assert apply(True) is True
        assert apply(None) is None


class TestRefStrategy(object):
    """Type preservation is the whole point of a bare reference."""

    def test_int(self):
        assert apply(plain("${a}")) == 10

    def test_float(self):
        assert apply(plain("${lr}")) == 0.001

    def test_str(self):
        assert apply(plain("${name}")) == "resnet"

    def test_container(self):
        assert apply(plain("${list}")) == [1, 2.5, "three"]
        assert apply(plain("${nested}")) == {"lv2": {"lv3": "deep"}}

    def test_dotted_path(self):
        assert apply(plain("${nested.lv2.lv3}")) == "deep"

    def test_literal_atom(self):
        assert apply(plain("${12}")) == 12
        assert apply(plain("${0.5}")) == 0.5
        assert isinstance(apply(plain("${12}")), int)

    def test_env_atom_is_a_string(self):
        assert apply(plain("$ENV{STRATA_TEST_NUM}")) == "5"

    def test_strategy_returns_the_value_itself(self):
        classification = ValueClassifier().classify(plain("${list}"))
        assert RefStrategy().apply(classification, resolve_atom) is VALUES["list"]


class TestTemplateStrategy(object):
    """Atoms become text here - and only here."""

    def test_prefix(self):
        assert apply(plain("run_${name}")) == "run_resnet"

    def test_suffix(self):
        assert apply(plain("${name}_v2")) == "resnet_v2"

    def test_two_atoms(self):
        assert apply(plain("bs${a}_lr${lr}")) == "bs10_lr0.001"

    def test_adjacent_atoms(self):
        assert apply(plain("${name}${a}")) == "resnet10"

    def test_path_like(self):
        assert apply(plain("cfg/${name}/${a}")) == "cfg/resnet/10"

    def test_container_becomes_flow_text(self):
        assert apply(plain("l=${list}")) == 'l=[1, 2.5, "three"]'

    def test_literal_escape_only(self):
        assert apply(plain("$${name}_x")) == "${name}_x"


class TestExpressionStrategy(object):
    """Values enter the AST's leaves, never the lexer."""

    def test_arithmetic(self):
        assert apply(plain("${a} + ${b}")) == 30

    def test_precedence(self):
        assert apply(plain("${a} + ${b} * 2")) == 50

    def test_function(self):
        assert apply(plain("min(${a}, ${b})")) == 10

    def test_literals_only(self):
        # Pure-literal arithmetic must explicitly declare !expr
        assert apply(tagged("2 * 3 + 1", TAG_EXPR)) == 7

    def test_numeric_shaped_env_is_coerced(self):
        assert apply(plain("$ENV{STRATA_TEST_NUM} * 2")) == 10

    def test_text_operand_raises(self):
        with pytest.raises(ConfigExpressionError, match="hello"):
            apply(plain("${str_val} + ${a}"))

    def test_injection_is_impossible(self):
        """The value of ${op} is "* 2": it is substituted as a value and cannot change the expression structure."""
        with pytest.raises(ConfigExpressionError, match="Non-numeric operand"):
            apply(plain("${a} + ${op}"))

    def test_expression_returns_a_number(self):
        result = apply(plain("${a} / ${b}"))
        assert result == 0.5
        assert isinstance(result, float)
