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

"""Ternary selection: ``!if`` values and the ``select(...)`` special form."""

import warnings

import pytest

from strata_config import (
    StrataConfig,
    ConfigCircularRefError,
    ConfigErrorCode,
    ConfigExpressionError,
    ConfigKeyError,
    ConfigParseError,
    ConfigTypeError,
    ConfigWarning,
    select,
)


def load(tmp_path, text):
    path = tmp_path / "cfg.ac"
    path.write_text(text, encoding="utf-8")
    return StrataConfig.load(path)


# ===================================================================
# Value-level !if
# ===================================================================


class TestInfix(object):
    def test_true_branch(self, tmp_path):
        cfg = load(
            tmp_path,
            "large: true\nbatch: !if 256 if ${large} else 64\n",
        )
        assert cfg.batch == 256

    def test_false_branch(self, tmp_path):
        cfg = load(
            tmp_path,
            "large: false\nbatch: !if 256 if ${large} else 64\n",
        )
        assert cfg.batch == 64

    def test_string_comparison(self, tmp_path):
        cfg = load(
            tmp_path,
            "key:\n  params: qat\n"
            "model: !if QATModel if ${key.params}==qat else FP32Model\n",
        )
        assert cfg.model == "QATModel"

    def test_numeric_comparison(self, tmp_path):
        cfg = load(
            tmp_path,
            "epochs: 300\nworkers: !if 16 if ${epochs} > 200 else 8\n",
        )
        assert cfg.workers == 16

    def test_int_and_float_are_numbers(self, tmp_path):
        cfg = load(
            tmp_path,
            "epochs: 300.0\nworkers: !if 16 if ${epochs} > 200 else 8\n",
        )
        assert cfg.workers == 16

    def test_logical_condition(self, tmp_path):
        cfg = load(
            tmp_path,
            "use: true\ndebug: false\n"
            "x: !if 1 if ${use} and (not ${debug}) else 0\n",
        )
        assert cfg.x == 1

    def test_right_associative_nesting(self, tmp_path):
        cfg = load(
            tmp_path,
            "huge: false\nlarge: true\n"
            "size: !if 64 if ${huge} else 32 if ${large} else 16\n",
        )
        assert cfg.size == 32

    def test_then_branch_parentheses(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: true\nb: true\n" "x: !if (1 if ${a} else 2) if ${b} else 3\n",
        )
        assert cfg.x == 1

    def test_one_tag_per_value(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: !if 1 if ${c1} else 2\n"
            "b: !if 3 if ${c2} else 4\n"
            "x: !if ${a} if ${c3} else ${b}\n"
            "c1: true\nc2: false\nc3: true\n",
        )
        assert cfg.a == 1
        assert cfg.b == 4
        assert cfg.x == 1

    def test_branch_types(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: false\n"
            "n: !if 1 if ${flag} else 2\n"
            "f: !if 1.5 if ${flag} else 2.5\n"
            "s: !if yes_text if ${flag} else no_text\n"
            "b: !if true if ${flag} else false\n"
            "z: !if 1 if ${flag} else null\n"
            "xs:\n"
            "  - !if 1 if ${flag} else 2\n"
            "  - 3\n",
        )
        assert cfg.n == 2
        assert cfg.f == 2.5
        assert cfg.s == "no_text"
        assert cfg.b is False
        assert cfg.z is None
        assert cfg.xs == [2, 3]

    def test_reference_branch_preserves_type(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\na: [1, 2]\nb: [3]\n" "x: !if ${a} if ${flag} else ${b}\n",
        )
        assert cfg.x == [1, 2]

    def test_template_branch(self, tmp_path):
        cfg = load(
            tmp_path,
            "root: /data\nflag: true\n"
            'x: !if select(${flag}, "${root}/qat", "${root}/fp32")\n',
        )
        assert cfg.x == "/data/qat"

    def test_branch_scope_is_the_enclosing_mapping(self, tmp_path):
        cfg = load(
            tmp_path,
            "lr: 1\nflag: true\n" "optimizer:\n  lr: !if ${lr} if ${flag} else 0\n",
        )
        assert cfg.optimizer.lr == 1

    def test_self_reference_in_condition_is_a_cycle(self, tmp_path):
        with pytest.raises(ConfigCircularRefError):
            load(tmp_path, "x: !if 1 if ${x} else 0\n")


class TestBranchWrappers(object):
    def test_expr_in_then(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 1\nb: 2\nflag: true\n" "x: !if expr(${a} + ${b}) if ${flag} else 0\n",
        )
        assert cfg.x == 3

    def test_expr_in_else(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 1\nb: 2\nflag: false\n" "x: !if 0 if ${flag} else expr(${a} + ${b})\n",
        )
        assert cfg.x == 3

    def test_expr_without_atoms(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\nx: !if expr(2 + 3) if ${flag} else 0\n",
        )
        assert cfg.x == 5

    def test_expr_with_numeric_function(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 1\nb: 2\nflag: true\n"
            "x: !if expr(min(${a}, 2) + ${b}) if ${flag} else 0\n",
        )
        assert cfg.x == 3

    def test_expr_in_select(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\nx: !if select(${flag}, expr(2 + 3), 0)\n",
        )
        assert cfg.x == 5

    def test_expr_in_parentheses(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\nx: !if (expr(2 + 3)) if ${flag} else 0\n",
        )
        assert cfg.x == 5

    def test_text_expands_atoms(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 10\nb: 20\nflag: true\n"
            'x: !if text(${a} + ${b}) if ${flag} else ""\n',
        )
        assert cfg.x == "10 + 20"

    def test_text_forces_string_for_sole_atom(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 10\nflag: true\n" "x: !if text(${a}) if ${flag} else 0\n",
        )
        assert cfg.x == "10"
        assert isinstance(cfg.x, str)

    def test_text_can_be_empty(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\nx: !if text() if ${flag} else 0\n",
        )
        assert cfg.x == ""

    def test_quoted_expr_is_literal_in_else(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: false\n" 'x: !if 0 if ${flag} else "expr(2 + 3)"\n',
        )
        assert cfg.x == "expr(2 + 3)"

    def test_expr_empty_is_parse_error(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(
                tmp_path,
                "flag: true\nx: !if expr() if ${flag} else 0\n",
            )

    def test_expr_result_must_be_numeric(self, tmp_path):
        with pytest.raises(ConfigExpressionError):
            load(
                tmp_path,
                "name: abc\nflag: true\n" "x: !if expr(${name}) if ${flag} else 0\n",
            )


class TestSelectInIf(object):
    def test_select_form(self, tmp_path):
        cfg = load(
            tmp_path,
            "large: true\nbatch: !if select(${large}, 256, 64)\n",
        )
        assert cfg.batch == 256

    def test_select_with_quoted_branches(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\n" 'x: !if select(${flag}, "big model", "small model")\n',
        )
        assert cfg.x == "big model"

    def test_select_then_infix(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: true\nb: false\n" "x: !if select(${a}, 1, 2) if ${b} else 3\n",
        )
        assert cfg.x == 3


# ===================================================================
# Numeric select
# ===================================================================


class TestNumericSelect(object):
    def test_expr_form(self, tmp_path):
        cfg = load(
            tmp_path,
            "large: true\nbatch: !expr select(${large}, 256, 64)\n",
        )
        assert cfg.batch == 256

    def test_plain_expression_form(self, tmp_path):
        cfg = load(
            tmp_path,
            "large: false\nbatch: select(${large}, 256, 64)\n",
        )
        assert cfg.batch == 64

    def test_comparison_argument(self, tmp_path):
        cfg = load(
            tmp_path,
            "epochs: 300\n" "workers: !expr select(${epochs} > 200, 16, 8)\n",
        )
        assert cfg.workers == 16

    def test_int_float_comparison(self, tmp_path):
        cfg = load(
            tmp_path,
            "epochs: 300.0\n" "workers: !expr select(${epochs} > 200, 16, 8)\n",
        )
        assert cfg.workers == 16

    def test_string_comparison(self, tmp_path):
        cfg = load(
            tmp_path,
            "mode: qat\n" 'x: !expr select(${mode} == "qat", 1, 0)\n',
        )
        assert cfg.x == 1

    def test_string_branch_is_parse_error(self, tmp_path):
        with pytest.raises(ConfigExpressionError):
            load(
                tmp_path,
                'flag: true\nx: !expr select(${flag}, "a", "b")\n',
            )

    def test_wrong_arity(self, tmp_path):
        with pytest.raises(ConfigExpressionError):
            load(tmp_path, "flag: true\nx: !expr select(${flag}, 1)\n")

    def test_non_bool_condition(self, tmp_path):
        with pytest.raises(ConfigTypeError):
            load(tmp_path, "flag: 1\nx: !expr select(${flag}, 1, 2)\n")

    def test_if_function_is_not_exposed(self, tmp_path):
        with pytest.raises(ConfigExpressionError):
            load(tmp_path, "flag: true\nx: !expr if(${flag}, 1, 2)\n")


# ===================================================================
# Strict condition types
# ===================================================================


class TestConditionTypes(object):
    def test_non_bool_condition(self, tmp_path):
        with pytest.raises(ConfigTypeError) as info:
            load(
                tmp_path,
                "key:\n  params: qat\n" "x: !if 1 if ${key.params} else 0\n",
            )
        assert info.value.code is ConfigErrorCode.TYPE
        assert info.value.expected == "bool"
        assert info.value.actual == "string"
        assert info.value.path == ("x",)

    def test_equality_type_mismatch(self, tmp_path):
        with pytest.raises(ConfigTypeError):
            load(
                tmp_path,
                'epochs: 1\nx: !if 1 if ${epochs} == "200" else 0\n',
            )

    def test_bool_and_number_do_not_match(self, tmp_path):
        with pytest.raises(ConfigTypeError):
            load(
                tmp_path,
                "flag: true\nx: !if 1 if ${flag} == 1 else 0\n",
            )

    def test_ordering_requires_numbers(self, tmp_path):
        with pytest.raises(ConfigTypeError):
            load(tmp_path, 'x: !if 1 if "a" < "b" else 0\n')

    def test_container_comparison_is_rejected(self, tmp_path):
        with pytest.raises(ConfigTypeError) as info:
            load(
                tmp_path,
                "a: [1, 2]\nb: [1, 2]\n" "x: !if 1 if ${a} == ${b} else 0\n",
            )
        assert "not supported yet" in str(info.value)

    def test_container_condition_is_rejected(self, tmp_path):
        with pytest.raises(ConfigTypeError):
            load(tmp_path, "a: [1, 2]\nx: !if 1 if ${a} else 0\n")

    def test_not_requires_bool(self, tmp_path):
        with pytest.raises(ConfigTypeError):
            load(
                tmp_path,
                "count: 1\nx: !if 1 if not ${count} else 0\n",
            )

    def test_type_error_is_expression_error(self):
        assert issubclass(ConfigTypeError, ConfigExpressionError)
        assert ConfigTypeError("x").code is ConfigErrorCode.TYPE


# ===================================================================
# Warnings for and / or
# ===================================================================


class TestWarnings(object):
    def test_and_non_bool_right_warns(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text(
            "flag: true\ncount: 1\n" "x: !if 1 if ${flag} and ${count} else 0\n",
            encoding="utf-8",
        )
        with pytest.warns(ConfigWarning) as caught:
            cfg = StrataConfig.load(path)
        assert cfg.x == 1
        warning = caught[0].message
        assert warning.path == ("x",)
        assert warning.stage == "resolve"
        assert warning.expected == "bool"
        assert warning.actual == "number"

    def test_and_non_bool_left_warns(self, tmp_path):
        with pytest.warns(ConfigWarning):
            cfg = load(
                tmp_path,
                "count: 1\nflag: true\n" "x: !if 1 if ${count} and ${flag} else 0\n",
            )
        assert cfg.x == 1

    def test_or_non_bool_warns(self, tmp_path):
        with pytest.warns(ConfigWarning):
            cfg = load(
                tmp_path,
                "count: 0\nflag: true\n" "x: !if 1 if ${count} or ${flag} else 0\n",
            )
        assert cfg.x == 1

    def test_and_short_circuits_before_missing_key(self, tmp_path):
        cfg = load(
            tmp_path,
            "x: !if 1 if false and ${missing} else 2\n",
        )
        assert cfg.x == 2

    def test_or_short_circuits_before_missing_key(self, tmp_path):
        cfg = load(
            tmp_path,
            "x: !if 1 if true or ${missing} else 2\n",
        )
        assert cfg.x == 1

    def test_warning_can_be_promoted(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text(
            "flag: true\ncount: 1\n" "x: !if 1 if ${flag} and ${count} else 0\n",
            encoding="utf-8",
        )
        with pytest.raises(ConfigWarning):
            with warnings.catch_warnings():
                warnings.simplefilter("error", ConfigWarning)
                StrataConfig.load(path)


# ===================================================================
# Laziness
# ===================================================================


class TestLaziness(object):
    def test_unselected_missing_key(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\nx: !if 1 if ${flag} else ${missing}\n",
        )
        assert cfg.x == 1

    def test_unselected_expression_error(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\nzero: 0\n" "x: !if 1 if ${flag} else 1 / ${zero}\n",
        )
        assert cfg.x == 1

    def test_selected_missing_key_still_errors(self, tmp_path):
        with pytest.raises(ConfigKeyError):
            load(
                tmp_path,
                "flag: false\nx: !if 1 if ${flag} else ${missing}\n",
            )

    def test_nested_condition_is_lazy(self, tmp_path):
        cfg = load(
            tmp_path,
            "flag: true\n" "x: !if 1 if ${flag} else 2 if ${missing} else 3\n",
        )
        assert cfg.x == 1


# ===================================================================
# Parse and tag errors
# ===================================================================


class TestErrors(object):
    def test_missing_else(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, "flag: true\nx: !if 1 if ${flag}\n")

    def test_missing_condition(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, "x: !if 1\n")

    def test_empty_payload(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, "x: !if\n")

    def test_select_wrong_arity_inside_if(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(
                tmp_path,
                "flag: true\nx: !if select(${flag}, 1)\n",
            )

    def test_tag_on_mapping(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, "x: !if {a: 1}\n")

    def test_tag_on_sequence(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, "x: !if [true, 1, 2]\n")

    def test_tag_on_key(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(
                tmp_path,
                "flag: true\n!if 1 if ${flag} else 0: x\n",
            )

    def test_branch_level_tag_is_rejected(self, tmp_path):
        with pytest.raises(ConfigParseError) as info:
            load(
                tmp_path,
                "flag: true\nx: !if 1 if ${flag} else !expr 1 + 2\n",
            )
        assert "Branch-level" in str(info.value)


# ===================================================================
# Public select helper and preoverrides
# ===================================================================


class TestPublicApi(object):
    def test_select_helper(self):
        assert select(True, 1, 2) == 1
        assert select(False, 1, 2) == 2

    def test_select_helper_requires_bool(self):
        with pytest.raises(ConfigTypeError):
            select(1, 1, 2)

    def test_preoverride_can_set_if(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text("flag: true\n", encoding="utf-8")
        cfg = StrataConfig.load(
            path,
            preoverrides="x='!if 1 if ${flag} else 2'",
        )
        assert cfg.x == 1

    def test_preoverride_changes_a_condition(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text(
            "flag: false\nx: !if 1 if ${flag} else 2\n",
            encoding="utf-8",
        )
        cfg = StrataConfig.load(path, preoverrides="flag=true")
        assert cfg.x == 1

    def test_preoverride_changes_a_select_condition(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text(
            'flag: false\nx: !if select(${flag}, "a", "b")\n',
            encoding="utf-8",
        )
        cfg = StrataConfig.load(path, preoverrides="flag=true")
        assert cfg.x == "a"

    def test_preoverride_is_path_scoped_inside_include(self, tmp_path):
        base = tmp_path / "base.ac"
        base.write_text(
            "flag: false\ny: !if 10 if ${flag} else 20\n",
            encoding="utf-8",
        )
        path = tmp_path / "cfg.ac"
        path.write_text("x: !include ./base.ac\n", encoding="utf-8")
        cfg = StrataConfig.load(path, preoverrides="x.flag=true")
        assert cfg.x.y == 10

    def test_preoverride_recomputes_expression(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text("base: 10\ny: ${base} * 2\n", encoding="utf-8")
        cfg = StrataConfig.load(path, preoverrides="base=20")
        assert cfg.y == 40

    def test_postoverride_keeps_if_as_text(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text("flag: true\n", encoding="utf-8")
        cfg = StrataConfig.load(
            path,
            overrides="x='!if 1 if ${flag} else 2'",
        )
        assert cfg.x == "!if 1 if ${flag} else 2"
