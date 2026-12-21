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

"""Diagnostic context across the parse / include / resolve pipeline."""

import pytest

from strata_config import (
    StrataConfig,
    ConfigErrorCode,
    ConfigIncludeError,
    ConfigKeyError,
    ConfigParseError,
    ConfigTypeError,
)


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


class TestYamlErrors(object):
    def test_line_and_column(self, tmp_path):
        path = write(tmp_path, "cfg.ac", "x: a ? b : c\n")
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(path)
        message = str(info.value)
        assert "line 1" in message
        assert "column 10" in message
        assert info.value.stage == "yaml"

    def test_unknown_tag_hint(self, tmp_path):
        path = write(tmp_path, "cfg.ac", "x: !str 12\n")
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(path)
        message = str(info.value)
        assert "Known tags:" in message
        assert "!!str" in message
        assert info.value.stage == "yaml"


class TestKeyErrors(object):
    def test_key_error_has_position_and_type(self, tmp_path):
        path = write(tmp_path, "cfg.ac", "a: 1\ntrue: 2\n")
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(path)
        error = info.value
        assert "line 2" in str(error)
        assert "column 1" in str(error)
        assert error.stage == "key"
        assert error.source_text == "true"


class TestResolveErrors(object):
    def test_missing_key_names_the_asking_path(self, tmp_path):
        path = write(
            tmp_path,
            "cfg.ac",
            "model:\n  lr: 0.1\nx: ${model.nope}\n",
        )
        with pytest.raises(ConfigKeyError) as info:
            StrataConfig.load(path)
        error = info.value
        assert "while resolving 'x'" in str(error)
        assert error.stage == "resolve"
        assert error.path == ("x",)
        assert error.source_text == "${model.nope}"

    def test_missing_key_suggests_a_close_sibling(self, tmp_path):
        path = write(
            tmp_path,
            "cfg.ac",
            "model:\n  lr: 0.1\nx: ${mode}\n",
        )
        with pytest.raises(ConfigKeyError) as info:
            StrataConfig.load(path)
        assert "Did you mean 'model'?" in str(info.value)

    def test_missing_env_names_the_asking_path(self, tmp_path):
        path = write(
            tmp_path,
            "cfg.ac",
            "x: $ENV{STRATA_CONFIG_TEST_NOT_SET}\n",
        )
        with pytest.raises(ConfigKeyError) as info:
            StrataConfig.load(path)
        error = info.value
        assert "while resolving 'x'" in str(error)
        assert error.path == ("x",)
        assert error.source_text == "$ENV{STRATA_CONFIG_TEST_NOT_SET}"

    def test_type_error_fields(self, tmp_path):
        path = write(
            tmp_path,
            "cfg.ac",
            "flag: 1\nx: !if 1 if ${flag} else 0\n",
        )
        with pytest.raises(ConfigTypeError) as info:
            StrataConfig.load(path)
        error = info.value
        assert error.code is ConfigErrorCode.TYPE
        assert error.expected == "bool"
        assert error.actual == "number"
        assert error.path == ("x",)


class TestIncludeErrors(object):
    def test_missing_target_names_the_chain(self, tmp_path):
        path = write(tmp_path, "cfg.ac", "m: !include ./missing.ac\n")
        with pytest.raises(ConfigIncludeError) as info:
            StrataConfig.load(path)
        message = str(info.value)
        assert "resolved to" in message
        assert "include chain:" in message
        assert info.value.stage == "include"

    def test_subpath_lists_available_keys(self, tmp_path):
        write(tmp_path, "base.ac", "data:\n  a: 1\n  b: 2\n")
        path = write(
            tmp_path,
            "main.ac",
            "x: !include [./base.ac, data.nope]\n",
        )
        with pytest.raises(ConfigIncludeError) as info:
            StrataConfig.load(path)
        message = str(info.value)
        assert "available keys: a, b" in message
        assert info.value.stage == "include"


class TestOverrideStages(object):
    def test_preoverride_stage(self, tmp_path):
        path = write(tmp_path, "cfg.ac", "flag: true\n")
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(path, preoverrides="12=x")
        assert info.value.stage == "preoverride"
        assert info.value.origin == "12=x"

    def test_override_stage(self, tmp_path):
        path = write(tmp_path, "cfg.ac", "flag: true\n")
        with pytest.raises(ConfigParseError) as info:
            StrataConfig.load(path, overrides="12=x")
        assert info.value.stage == "override"
        assert info.value.origin == "12=x"


class TestContextPreservation(object):
    def test_with_context_keeps_type_fields(self):
        original = ConfigTypeError("boom")
        original.path = ("a", "b")
        original.stage = "resolve"
        original.source_text = "${x}"
        original.expected = "bool"
        original.actual = "string"
        wrapped = original.with_context("in cfg.ac")
        assert type(wrapped) is ConfigTypeError
        assert wrapped.path == ("a", "b")
        assert wrapped.stage == "resolve"
        assert wrapped.source_text == "${x}"
        assert wrapped.expected == "bool"
        assert wrapped.actual == "string"
