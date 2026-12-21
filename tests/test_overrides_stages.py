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

"""Two-stage overrides: ``preoverrides`` (before resolve) vs ``overrides``.

``preoverrides`` values are read as *source text*, so ``${}``, ``$ENV{}``,
``$$``, ``!expr`` and quoting behave exactly like values written in the
file.  ``overrides`` values are parsed as final YAML and never evaluated.
"""

import pytest

from strata_config import (
    StrataConfig,
    StrataConfigError,
    ConfigCircularRefError,
    ConfigErrorCode,
    ConfigExpressionError,
    ConfigParseError,
)

CONFIG = """\
base: 10
epochs: 300
name: resnet
losses: [mse, mae]
optimizer:
  type: Adam
  lr: 0.001
T_max: ${epochs} * 2
"""


@pytest.fixture
def ac(tmp_path):
    path = tmp_path / "cfg.ac"
    path.write_text(CONFIG, encoding="utf-8")
    return path


# ===================================================================
# preoverrides - merged before resolution
# ===================================================================


class TestPreResolve(object):
    """Values behave like the corresponding source text in the file."""

    def test_derived_value_is_recomputed(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="epochs=800")
        assert cfg.epochs == 800
        assert cfg.T_max == 1600

    def test_baseline_without_overrides(self, ac):
        cfg = StrataConfig.load(ac)
        assert cfg.T_max == 600

    def test_reference_value(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="name='${base}'")
        assert cfg.name == 10

    def test_environment_value(self, ac, monkeypatch):
        monkeypatch.setenv("STRATA_STAGE_N", "7")
        cfg = StrataConfig.load(ac, preoverrides="name=$ENV{STRATA_STAGE_N}")
        assert cfg.name == "7"

    def test_escape_is_literal(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="name='$${base}'")
        assert cfg.name == "${base}"

    def test_expression_tag(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="name='!expr 2 + 3'")
        assert cfg.name == 5

    def test_text_tag(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="name='!text ${base} + 1'")
        assert cfg.name == "10 + 1"

    def test_quoted_value_stays_text(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="name='\"${base} + 1\"'")
        assert cfg.name == "10 + 1"

    def test_plain_int_keeps_type(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="epochs=800")
        assert isinstance(cfg.epochs, int)

    def test_creates_missing_nested_path(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="model.backbone.depth=50")
        assert cfg.model.backbone.depth == 50

    def test_recursive_merge(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="optimizer='{type: SGD}'")
        assert cfg.optimizer.type == "SGD"
        assert cfg.optimizer.lr == 0.001

    def test_list_is_replaced(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="losses='[pck]'")
        assert cfg.losses == ["pck"]

    def test_delete_then_write(self, ac):
        cfg = StrataConfig.load(
            ac, preoverrides="optimizer='{__delete__: true, type: SGD}'"
        )
        assert cfg.optimizer.to_dict() == {"type": "SGD"}

    def test_delete_missing_key_is_noop(self, ac):
        cfg = StrataConfig.load(ac, preoverrides="ghost='{__delete__: true}'")
        assert "ghost" not in cfg


# ===================================================================
# overrides - applied after resolution
# ===================================================================


class TestPostResolve(object):
    """Values are final; nothing is evaluated a second time."""

    def test_derived_value_is_not_recomputed(self, ac):
        cfg = StrataConfig.load(ac, overrides="epochs=800")
        assert cfg.epochs == 800
        assert cfg.T_max == 600

    def test_reference_is_literal(self, ac):
        cfg = StrataConfig.load(ac, overrides="name='${base}'")
        assert cfg.name == "${base}"

    def test_environment_is_literal(self, ac):
        cfg = StrataConfig.load(ac, overrides="name='$ENV{HOME}'")
        assert cfg.name == "$ENV{HOME}"

    def test_recursive_merge(self, ac):
        cfg = StrataConfig.load(ac, overrides="optimizer='{type: SGD}'")
        assert cfg.optimizer.type == "SGD"
        assert cfg.optimizer.lr == 0.001

    def test_list_is_replaced(self, ac):
        cfg = StrataConfig.load(ac, overrides="losses='[pck]'")
        assert cfg.losses == ["pck"]

    def test_delete(self, ac):
        cfg = StrataConfig.load(ac, overrides="optimizer='{__delete__: true}'")
        assert "optimizer" not in cfg

    def test_apply_overrides_after_load(self, ac):
        cfg = StrataConfig.load(ac)
        cfg.apply_overrides("epochs=800")
        assert cfg.epochs == 800
        assert cfg.T_max == 600


class TestBothStages(object):
    """``preoverrides`` runs first; ``overrides`` has the final say."""

    def test_post_wins_value_but_not_derived(self, ac):
        cfg = StrataConfig.load(
            ac,
            preoverrides="epochs=800",
            overrides="epochs=400",
        )
        assert cfg.epochs == 400
        assert cfg.T_max == 1600

    def test_explicit_derived_override(self, ac):
        cfg = StrataConfig.load(
            ac,
            preoverrides="epochs=800",
            overrides="T_max=750",
        )
        assert cfg.T_max == 750


# ===================================================================
# Invalid override syntax and paths
# ===================================================================


BAD_ENTRIES = [
    "epochs",
    "epochs=",
    "=1",
    "12=x",
    "a..b=2",
    "__meta__.x=1",
]


class TestInvalidEntries(object):
    @pytest.mark.parametrize("raw", BAD_ENTRIES)
    def test_pre_rejects(self, ac, raw):
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(ac, preoverrides=raw)
        assert info.value.code is ConfigErrorCode.PARSE
        assert info.value.origin == raw

    @pytest.mark.parametrize("raw", BAD_ENTRIES)
    def test_post_rejects(self, ac, raw):
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(ac, overrides=raw)
        assert info.value.code is ConfigErrorCode.PARSE
        assert info.value.origin == raw

    def test_include_tag_rejected(self, ac):
        with pytest.raises(ConfigParseError):
            StrataConfig.load(ac, preoverrides="x='!include ./other.ac'")


# ===================================================================
# Errors carry the override origin and keep their type
# ===================================================================


class TestErrorContext(object):
    def test_pre_cycle_introduced_by_override(self, ac):
        with pytest.raises(ConfigCircularRefError) as info:
            StrataConfig.load(ac, preoverrides="a='${b}' b='${a}'")
        assert info.value.code is ConfigErrorCode.CIRCULAR_REF
        assert info.value.origin == "a='${b}' b='${a}'"

    def test_pre_expression_error_names_the_override(self, ac):
        with pytest.raises(ConfigExpressionError) as info:
            StrataConfig.load(ac, preoverrides="epochs=abc")
        assert info.value.code is ConfigErrorCode.EXPRESSION
        assert info.value.origin == "epochs=abc"
        assert "from preoverride" in str(info.value)

    def test_pre_missing_key_names_the_override(self, ac):
        with pytest.raises(StrataConfigError) as info:
            StrataConfig.load(ac, preoverrides="epochs='${nope}'")
        assert info.value.code is ConfigErrorCode.KEY
        assert info.value.origin == "epochs='${nope}'"


# ===================================================================
# API symmetry and error display
# ===================================================================


class TestApiSymmetry(object):
    """Both stages share one format; only the value semantics differ."""

    def test_both_are_keyword_only(self, ac):
        load = getattr(StrataConfig, "load")
        with pytest.raises(TypeError):
            load(ac, None, "epochs=800")

    def test_same_tokens_reach_the_same_target(self, ac):
        raw = "optimizer='{type: SGD}' losses='[pck]'"
        pre = StrataConfig.load(ac, preoverrides=raw)
        post = StrataConfig.load(ac, overrides=raw)
        assert pre.optimizer.to_dict() == post.optimizer.to_dict()
        assert pre.losses == post.losses

    def test_load_overrides_equals_apply_overrides(self, ac):
        raw = "epochs=7 name=cnn"
        direct = StrataConfig.load(ac, overrides=raw)
        manual = StrataConfig.load(ac)
        manual.apply_overrides(raw)
        assert direct == manual

    def test_apply_overrides_bad_path_has_origin(self, ac):
        cfg = StrataConfig.load(ac)
        with pytest.raises(ConfigParseError) as info:
            cfg.apply_overrides("__meta__.x=1")
        assert info.value.code is ConfigErrorCode.PARSE
        assert info.value.origin == "__meta__.x=1"


class TestErrorDisplay(object):
    """Every override error has a message, a code, and an origin."""

    CASES = [
        ("preoverrides", "no ="),
        ("preoverrides", "x="),
        ("preoverrides", "12=x"),
        ("preoverrides", "a..b=1"),
        ("preoverrides", "__meta__.x=1"),
        ("preoverrides", "epochs=abc"),
        ("preoverrides", "name='${nope}'"),
        ("preoverrides", "a='${b}' b='${a}'"),
        ("overrides", "no ="),
        ("overrides", "x="),
        ("overrides", "12=x"),
        ("overrides", "a..b=1"),
        ("overrides", "__meta__.x=1"),
    ]

    @pytest.mark.parametrize("stage,raw", CASES)
    def test_message_code_origin(self, ac, stage, raw):
        with pytest.raises(StrataConfigError) as info:
            StrataConfig.load(ac, **{stage: raw})
        exc = info.value
        assert str(exc).strip()
        assert isinstance(exc.code, ConfigErrorCode)
        assert exc.origin == raw

    def test_pre_error_names_the_override(self, ac):
        with pytest.raises(StrataConfigError) as info:
            StrataConfig.load(ac, preoverrides="epochs=abc")
        assert "from preoverride" in str(info.value)


# ===================================================================
# ConfigErrorCode and with_context
# ===================================================================


class TestErrorCodes(object):
    def test_codes_are_stable_strings(self):
        assert ConfigErrorCode.PARSE == "parse"
        assert ConfigErrorCode.KEY == "key"
        assert ConfigErrorCode.EXPRESSION == "expression"

    def test_each_class_has_its_code(self):
        from strata_config import (
            ConfigIncludeError,
            ConfigKeyError,
            ConfigSerializeError,
        )

        assert ConfigParseError("x").code is ConfigErrorCode.PARSE
        assert ConfigIncludeError("x").code is ConfigErrorCode.INCLUDE
        assert ConfigKeyError("x").code is ConfigErrorCode.KEY
        assert ConfigCircularRefError("x").code is ConfigErrorCode.CIRCULAR_REF
        assert ConfigExpressionError("x").code is ConfigErrorCode.EXPRESSION
        assert ConfigSerializeError("x").code is ConfigErrorCode.SERIALIZE
        assert StrataConfigError("x").code is ConfigErrorCode.ERROR

    def test_default_origin_is_none(self):
        assert ConfigParseError("x").origin is None

    def test_with_context_keeps_type_and_code(self):
        original = ConfigExpressionError("boom")
        original.origin = "epochs=abc"
        wrapped = original.with_context("in cfg.ac")
        assert type(wrapped) is ConfigExpressionError
        assert wrapped.code is ConfigErrorCode.EXPRESSION
        assert wrapped.origin == "epochs=abc"
        assert str(wrapped) == "boom (in cfg.ac)"

    def test_with_context_can_replace_origin(self):
        original = ConfigParseError("boom")
        wrapped = original.with_context("suffix", origin="raw")
        assert wrapped.origin == "raw"
