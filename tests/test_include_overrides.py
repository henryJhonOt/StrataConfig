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

"""Include target overrides: ``includeoverrides`` at the parse stage."""

import warnings

import pytest

from strata_config import (
    StrataConfig,
    ConfigIncludeError,
    ConfigParseError,
    ConfigWarning,
)
from strata_config.include_overrides import IncludeOverrides


def write(tmp_path, name, text):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def load(tmp_path, includeoverrides, main="main.ac", **kwargs):
    return StrataConfig.load(
        tmp_path / main,
        includeoverrides=includeoverrides,
        **kwargs,
    )


class TestParsing(object):
    def test_single_entry(self):
        overrides = IncludeOverrides.from_raw("A::B")
        assert overrides.unused() == ["A"]

    def test_list_entry(self):
        overrides = IncludeOverrides.from_raw("A::[B, C]")
        assert overrides.unused() == ["A"]

    @pytest.mark.parametrize(
        "raw",
        [
            "A",
            "A::",
            "::B",
            "A::[]",
            "A::[1, 2]",
            'A::[a, "b"',
            "A::[a, b] junk",
            'A::"unterminated',
        ],
    )
    def test_bad_entry(self, raw):
        with pytest.raises(ConfigParseError):
            IncludeOverrides.from_raw(raw)


class TestFileReplacement(object):
    def test_single_base_replacement(self, tmp_path):
        write(tmp_path, "main.ac", "__base__:\n  - !include ./base.ac\n")
        write(tmp_path, "base.ac", "model: resnet\n")
        write(tmp_path, "alt.ac", "model: qat\n")
        cfg = load(tmp_path, "./base.ac::./alt.ac")
        assert cfg.model == "qat"

    def test_key_include_replacement(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 1\n")
        write(tmp_path, "alt.ac", "a: 2\n")
        cfg = load(tmp_path, "./base.ac::./alt.ac")
        assert cfg.model.a == 2

    def test_original_file_need_not_exist(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./missing.ac\n")
        write(tmp_path, "alt.ac", "a: 1\n")
        cfg = load(tmp_path, "./missing.ac::./alt.ac")
        assert cfg.model.a == 1

    def test_absolute_replacement(self, tmp_path):
        alt = write(tmp_path, "alt.ac", "a: 2\n")
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 1\n")
        cfg = load(tmp_path, "./base.ac::{}".format(alt))
        assert cfg.model.a == 2

    def test_nested_relative_replacement(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "sub: !include ./sub/child.ac\n",
        )
        write(
            tmp_path,
            "sub/child.ac",
            "x: !include ./base.ac\n",
        )
        write(tmp_path, "sub/base.ac", "v: old\n")
        write(tmp_path, "sub/alt.ac", "v: new\n")
        cfg = load(tmp_path, "./base.ac::./alt.ac")
        assert cfg.sub.x.v == "new"

    def test_subpath_with_single_replacement(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "m: !include [./base.ac, data.model]\n",
        )
        write(tmp_path, "base.ac", "data:\n  model: old\n")
        write(tmp_path, "alt.ac", "data:\n  model: new\n")
        cfg = load(tmp_path, "./base.ac::./alt.ac")
        assert cfg.m == "new"

    def test_duplicate_target_last_wins(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 0\n")
        write(tmp_path, "a.ac", "a: 1\n")
        write(tmp_path, "b.ac", "a: 2\n")
        cfg = load(
            tmp_path,
            "./base.ac::./a.ac ./base.ac::./b.ac",
        )
        assert cfg.model.a == 2

    def test_list_replacement_merges_in_order(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 0\n")
        write(tmp_path, "one.ac", "a: 1\nb: 1\n")
        write(tmp_path, "two.ac", "a: 2\nc: 2\n")
        cfg = load(
            tmp_path,
            "./base.ac::[./one.ac, ./two.ac]",
        )
        assert cfg.model.a == 2
        assert cfg.model.b == 1
        assert cfg.model.c == 2

    def test_list_and_subpath_is_rejected(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "m: !include [./base.ac, data.model]\n",
        )
        write(tmp_path, "base.ac", "data:\n  model: old\n")
        write(tmp_path, "a.ac", "data:\n  model: a\n")
        write(tmp_path, "b.ac", "data:\n  model: b\n")
        with pytest.raises(ConfigParseError):
            load(tmp_path, "./base.ac::[./a.ac, ./b.ac]")

    def test_missing_replacement(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 1\n")
        with pytest.raises(ConfigIncludeError) as info:
            load(tmp_path, "./base.ac::./nope.ac")
        assert info.value.stage == "include"


class TestBaseReplacement(object):
    def test_base_list_replaces_original(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "__base__:\n  - !include ./old.ac\n",
        )
        write(tmp_path, "old.ac", "old: 1\n")
        write(tmp_path, "a.ac", "a: 1\n")
        write(tmp_path, "b.ac", "b: 2\n")
        cfg = load(
            tmp_path,
            "__base__::[./a.ac, ./b.ac]",
        )
        assert cfg.to_dict() == {"a": 1, "b": 2}
        assert "old" not in cfg

    def test_base_replacement_skips_missing_original(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "__base__:\n  - !include ./missing.ac\n",
        )
        write(tmp_path, "alt.ac", "x: 1\n")
        cfg = load(tmp_path, "__base__::[./alt.ac]")
        assert cfg.x == 1

    def test_base_single_file(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "__base__:\n  - !include ./old.ac\n",
        )
        write(tmp_path, "old.ac", "old: 1\n")
        write(tmp_path, "alt.ac", "alt: 2\n")
        cfg = load(tmp_path, "__base__::./alt.ac")
        assert cfg.to_dict() == {"alt": 2}

    def test_base_override_without_base_warns(self, tmp_path):
        write(tmp_path, "main.ac", "x: 1\n")
        write(tmp_path, "alt.ac", "x: 2\n")
        with pytest.warns(ConfigWarning):
            cfg = load(tmp_path, "__base__::./alt.ac")
        assert cfg.x == 1


class TestWarnings(object):
    def test_unused_target_warns(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 1\n")
        write(tmp_path, "alt.ac", "a: 2\n")
        with pytest.warns(ConfigWarning) as caught:
            cfg = load(tmp_path, "./nope.ac::./alt.ac")
        assert cfg.model.a == 1
        assert any("matched no !include" in str(item.message) for item in caught)

    def test_warning_can_be_promoted(self, tmp_path):
        write(tmp_path, "main.ac", "model: !include ./base.ac\n")
        write(tmp_path, "base.ac", "a: 1\n")
        write(tmp_path, "alt.ac", "a: 2\n")
        with pytest.raises(ConfigWarning):
            with warnings.catch_warnings():
                warnings.simplefilter("error", ConfigWarning)
                load(tmp_path, "./nope.ac::./alt.ac")


class TestCombinedStages(object):
    def test_preoverride_still_wins_over_values(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "__base__:\n  - !include ./base.ac\n",
        )
        write(tmp_path, "base.ac", "x: 1\n")
        write(tmp_path, "alt.ac", "x: 2\n")
        cfg = load(
            tmp_path,
            "./base.ac::./alt.ac",
            preoverrides="x=3",
        )
        assert cfg.x == 3

    def test_include_override_does_not_change_unmatched_include(self, tmp_path):
        write(
            tmp_path,
            "main.ac",
            "__base__:\n" "  - !include ./base.ac\n" "  - !include ./other.ac\n",
        )
        write(tmp_path, "base.ac", "a: 1\n")
        write(tmp_path, "alt.ac", "a: 2\n")
        write(tmp_path, "other.ac", "b: 3\n")
        cfg = load(tmp_path, "./base.ac::./alt.ac")
        assert cfg.a == 2
        assert cfg.b == 3
