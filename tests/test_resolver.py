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

"""Tests for :mod:`strata_config.resolver` - tree walker + reference resolution.

The resolver consumes values that carry their **source style** (see
:mod:`strata_config.scalar`), so a quoting test has to hand it a
:class:`QuotedStr` - the quote characters are YAML syntax and never reach
the text.
"""

import math
import os
from pathlib import Path

import pytest

from strata_config.exceptions import (
    ConfigCircularRefError,
    ConfigExpressionError,
    ConfigKeyError,
    ConfigParseError,
)
from strata_config.resolver import Resolver
from strata_config.scalar import make_scalar


def plain(text):
    """A value as the parser would hand it over: unquoted."""
    return make_scalar(text, None)


def quoted(text):
    """A value as the parser would hand it over: quoted."""
    return make_scalar(text, '"')


# ===================================================================
# Basic resolution
# ===================================================================


class TestBasicResolution(object):
    """Simple ${key} resolution."""

    def test_simple_ref(self):
        raw = {"lr": 0.001, "my_lr": "${lr}"}
        result = Resolver().resolve_all(raw)
        assert result["lr"] == 0.001
        assert result["my_lr"] == 0.001
        assert isinstance(result["my_lr"], float)  # type preserved

    def test_int_type_preserved(self):
        raw = {"bs": 64, "my_bs": "${bs}"}
        result = Resolver().resolve_all(raw)
        assert result["my_bs"] == 64
        assert isinstance(result["my_bs"], int)

    def test_plain_string_passthrough(self):
        raw = {"name": "hello"}
        result = Resolver().resolve_all(raw)
        assert result["name"] == "hello"

    def test_non_string_passthrough(self):
        raw = {"lr": 0.001, "flag": True, "count": 42}
        result = Resolver().resolve_all(raw)
        assert result == raw


# ===================================================================
# Nested paths
# ===================================================================


class TestNestedPaths(object):
    """${a.b.c} dotted key resolution."""

    def test_nested_path_ref(self):
        raw = {
            "optimizer": {"type": "Adam", "lr": 0.01},
            "lr": "${optimizer.lr}",
        }
        result = Resolver().resolve_all(raw)
        assert result["lr"] == 0.01

    def test_nested_path_in_expression(self):
        raw = {
            "optimizer": {"lr": 0.01, "momentum": 0.9},
            "effective": "${optimizer.lr} * 10",
        }
        result = Resolver().resolve_all(raw)
        assert result["effective"] == 0.1


# ===================================================================
# Default values
# ===================================================================


class TestDefaultValues(object):
    """${key:-default} syntax."""

    def test_default_keeps_its_type(self):
        """Defaults are parsed as a **value**, not a raw string."""
        raw = {
            "int_default": "${missing:-5}",
            "float_default": "${missing:-0.001}",
            "str_default": "${missing:-hello}",
            "list_default": "${missing:-[1, 2]}",
        }
        result = Resolver().resolve_all(raw)
        assert result["int_default"] == 5
        assert isinstance(result["int_default"], int)
        assert result["float_default"] == 0.001
        assert isinstance(result["float_default"], float)
        assert result["str_default"] == "hello"
        assert result["list_default"] == [1, 2]

    def test_empty_default_is_null(self):
        assert Resolver().resolve_all({"x": "${missing:-}"})["x"] is None

    def test_default_with_an_atom(self):
        raw = {"base": 10, "x": "${missing:-${base}}", "y": "${missing:-${base} * 2}"}
        result = Resolver().resolve_all(raw)
        assert result["x"] == 10
        assert result["y"] == 20

    def test_default_ignored_when_found(self):
        raw = {"lr": 0.01, "my_lr": "${lr:-0.001}"}
        result = Resolver().resolve_all(raw)
        assert result["my_lr"] == 0.01  # key exists, default ignored

    def test_default_of_a_missing_nested_path(self):
        raw = {"optimizer": {"lr": 0.01}, "x": "${optimizer.missing:-0.5}"}
        result = Resolver().resolve_all(raw)
        assert result["x"] == 0.5


# ===================================================================
# Environment variables
# ===================================================================


class TestEnvVars(object):
    """$ENV{VAR} resolution."""

    def test_env_var_resolved(self):
        os.environ["_STRATA_TEST_VAR_"] = "/test/path"
        try:
            raw = {"root": "$ENV{_STRATA_TEST_VAR_}"}
            result = Resolver().resolve_all(raw)
            assert result["root"] == "/test/path"
        finally:
            del os.environ["_STRATA_TEST_VAR_"]

    def test_missing_env_var_raises(self):
        raw = {"root": "$ENV{_STRATA_NONEXISTENT_}"}
        with pytest.raises(ConfigKeyError, match="not set"):
            Resolver().resolve_all(raw)

    def test_env_var_in_interpolation(self):
        os.environ["_STRATA_TEST_DIR_"] = "/data"
        try:
            raw = {"output": "$ENV{_STRATA_TEST_DIR_}/subdir"}
            result = Resolver().resolve_all(raw)
            assert result["output"] == "/data/subdir"
        finally:
            del os.environ["_STRATA_TEST_DIR_"]


# ===================================================================
# Expressions
# ===================================================================


class TestExpressions(object):
    """Arithmetic expressions with ${} references."""

    def test_simple_expression(self):
        raw = {"a": 10, "b": 20, "c": "${a} + ${b}"}
        result = Resolver().resolve_all(raw)
        assert result["c"] == 30

    def test_expression_with_literals(self):
        raw = {"a": 10, "result": "${a} * 2 + 1"}
        result = Resolver().resolve_all(raw)
        assert result["result"] == 21

    def test_function_in_expression(self):
        raw = {"a": 10, "b": 20, "c": "min(${a}, ${b})"}
        result = Resolver().resolve_all(raw)
        assert result["c"] == 10


# ===================================================================
# String interpolation
# ===================================================================


class TestInterpolation(object):
    """String interpolation with ${} mixed with literal text."""

    def test_simple_interpolation(self):
        raw = {"name": "resnet", "output": "output_${name}_v2"}
        result = Resolver().resolve_all(raw)
        assert result["output"] == "output_resnet_v2"

    def test_multi_ref_interpolation(self):
        raw = {"givenname": "Henry", "lastname": "Jhon"}
        raw["full"] = "${givenname} ${lastname}"
        result = Resolver().resolve_all(raw)
        assert result["full"] == "Henry Jhon"

    def test_quoted_interpolation(self):
        raw = {"a": plain("hello"), "b": plain("world")}
        raw["msg"] = quoted("${a} ${b}")
        result = Resolver().resolve_all(raw)
        assert result["msg"] == "hello world"

    def test_quote_characters_in_the_text_are_kept(self):
        """Quoting is YAML style. When it comes in as a **character**, it is just an ordinary character."""
        raw = {"a": plain("hello"), "msg": plain('"${a}"')}
        result = Resolver().resolve_all(raw)
        assert result["msg"] == '"hello"'

    def test_quoted_path_join(self):
        raw = {"dir": plain("/data"), "name": plain("resnet")}
        raw["out"] = quoted("${dir}/${name}")
        result = Resolver().resolve_all(raw)
        assert result["out"] == "/data/resnet"

    def test_unquoted_path_join_is_division(self):
        raw = {"dir": plain("/data"), "name": plain("resnet")}
        raw["out"] = plain("${dir}/${name}")
        with pytest.raises(ConfigExpressionError, match="data"):
            Resolver().resolve_all(raw)


# ===================================================================
# Forward references
# ===================================================================


class TestForwardReferences(object):
    """Key defined after it is referenced still resolves correctly."""

    def test_forward_ref(self):
        raw = {
            "lr": "${base_lr} * ${momentum}",
            "base_lr": 0.1,
            "momentum": 0.9,
        }
        result = Resolver().resolve_all(raw)
        assert math.isclose(result["lr"], 0.09)

    def test_chained_forward_refs(self):
        raw = {
            "a": "${b}",
            "b": "${c}",
            "c": 42,
        }
        result = Resolver().resolve_all(raw)
        assert result["a"] == 42
        assert result["b"] == 42
        assert result["c"] == 42


# ===================================================================
# Nested dicts (scope stack)
# ===================================================================


class TestNestedDicts(object):
    """Scope bubbling: inner scope shadows outer."""

    def test_inner_shadows_outer(self):
        raw = {
            "lr": 0.1,
            "optimizer": {
                "lr": 0.01,
                "my_lr": "${lr}",  # should resolve to 0.01 (inner scope)
            },
        }
        result = Resolver().resolve_all(raw)
        assert result["optimizer"]["my_lr"] == 0.01

    def test_outer_visible_from_inner(self):
        raw = {
            "global_lr": 0.001,
            "optimizer": {
                "type": "Adam",
                "lr": "${global_lr}",  # outer scope, not in optimizer
            },
        }
        result = Resolver().resolve_all(raw)
        assert result["optimizer"]["lr"] == 0.001

    def test_same_name_reads_the_enclosing_scope(self):
        """``optimizer.lr: ${lr}`` reads the outer lr: the same-named key itself must be skipped."""
        raw = {"lr": 0.1, "optimizer": {"lr": "${lr}"}}
        result = Resolver().resolve_all(raw)
        assert result["lr"] == 0.1
        assert result["optimizer"]["lr"] == 0.1

    def test_dotted_path_is_absolute(self):
        """Dotted paths start from the root, so ${optimizer.lr} inside optimizer.lr is self-referential."""
        raw = {"optimizer": {"lr": 0.01, "alias": "${optimizer.lr}"}}
        result = Resolver().resolve_all(raw)
        assert result["optimizer"]["alias"] == 0.01

    def test_path_through_a_reference(self):
        """When an intermediate node is itself a reference, resolve its value before walking further down."""
        raw = {
            "c": {"x": 1},
            "a": "${c}",
            "b": "${a.x}",
        }
        result = Resolver().resolve_all(raw)
        assert result["b"] == 1


# ===================================================================
# Circular reference detection
# ===================================================================


class TestCircularDetection(object):
    """Circular ${} references raise ConfigCircularRefError."""

    def test_direct_circular(self):
        raw = {
            "a": "${b}",
            "b": "${a}",
        }
        with pytest.raises(ConfigCircularRefError):
            Resolver().resolve_all(raw)

    def test_self_reference(self):
        raw = {"a": "${a}"}
        with pytest.raises(ConfigCircularRefError):
            Resolver().resolve_all(raw)

    def test_indirect_circular(self):
        raw = {"a": "${b}", "b": "${c}", "c": "${a}"}
        with pytest.raises(ConfigCircularRefError, match="Circular"):
            Resolver().resolve_all(raw)

    def test_message_names_the_cycle(self):
        raw = {"a": "${b}", "b": "${a}"}
        with pytest.raises(ConfigCircularRefError) as excinfo:
            Resolver().resolve_all(raw)
        message = str(excinfo.value)
        assert "a" in message
        assert "b" in message

    def test_self_address_by_dotted_path(self):
        raw = {"optimizer": {"lr": "${optimizer.lr}"}}
        with pytest.raises(ConfigCircularRefError):
            Resolver().resolve_all(raw)

    def test_self_reference_with_a_default(self):
        """When a same-name reference finds no outer key, the default is where it lands."""
        assert Resolver().resolve_all({"x": "${x:-1}"})["x"] == 1

    def test_cycle_inside_a_list(self):
        raw = {"a": "${b}", "b": ["${a}"]}
        with pytest.raises(ConfigCircularRefError):
            Resolver().resolve_all(raw)


# ===================================================================
# Errors: type, text, and where they happened
# ===================================================================


class TestErrors(object):
    """Every failure is loud and names the thing that failed."""

    def test_missing_key_names_the_key(self):
        with pytest.raises(ConfigKeyError, match="nope"):
            Resolver().resolve_all({"out": "${nope}"})

    def test_missing_nested_path_names_the_path(self):
        with pytest.raises(ConfigKeyError, match="optimizer.nope"):
            Resolver().resolve_all({"optimizer": {"lr": 1}, "x": "${optimizer.nope}"})

    def test_text_operand_reports_the_value(self):
        raw = {"name": plain("resnet50"), "out": "${name} * 2"}
        with pytest.raises(ConfigExpressionError, match="resnet50"):
            Resolver().resolve_all(raw)

    def test_binary_operand_reports_the_atom(self):
        raw = {"name": plain("resnet"), "bs": 64, "out": "${name}-${bs}"}
        with pytest.raises(ConfigExpressionError, match="resnet"):
            Resolver().resolve_all(raw)

    def test_injection_is_refused(self):
        raw = {"a": 10, "op": plain("* 2"), "out": "${a} + ${op}"}
        with pytest.raises(ConfigExpressionError, match="Non-numeric operand"):
            Resolver().resolve_all(raw)

    def test_unclosed_atom_raises_at_build_time(self):
        with pytest.raises(ConfigParseError, match="Unclosed atom"):
            Resolver().resolve_all({"a": plain("${b")})

    def test_source_path_is_appended(self):
        raw = {"out": "${nope}"}
        with pytest.raises(ConfigKeyError, match="config.ac"):
            Resolver(source_path=Path("/tmp/config.ac")).resolve_all(raw)

    def test_error_type_survives_decoration(self):
        with pytest.raises(ConfigExpressionError):
            Resolver(source_path="/tmp/config.ac").resolve_all(
                {"x": 1, "out": "${x} / 0"}
            )


# ===================================================================
# Lists
# ===================================================================


class TestLists(object):
    """References inside list values."""

    def test_refs_in_list(self):
        raw = {
            "lr": 0.001,
            "values": [1, "${lr}", 3],
        }
        result = Resolver().resolve_all(raw)
        assert result["values"] == [1, 0.001, 3]

    def test_nested_list_of_dicts(self):
        raw = {
            "lr": 0.01,
            "schedules": [
                {"name": "cosine", "inner_lr": "${lr}"},
                {"name": "step", "inner_lr": "${lr} * 10"},
            ],
        }
        result = Resolver().resolve_all(raw)
        assert result["schedules"][0]["inner_lr"] == 0.01
        assert result["schedules"][1]["inner_lr"] == 0.1
