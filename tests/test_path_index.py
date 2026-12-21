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

"""List indexing in ``${...}`` paths."""

import pytest

from strata_config import StrataConfig, ConfigKeyError, ConfigParseError
from strata_config.atoms import Atom, format_path, scan


def load(tmp_path, text, **kwargs):
    path = tmp_path / "cfg.ac"
    path.write_text(text, encoding="utf-8")
    return StrataConfig.load(path, **kwargs)


class TestIndexRead(object):
    def test_list_index(self, tmp_path):
        cfg = load(
            tmp_path,
            "sizes: [640, 480]\n" "w: ${sizes[0]}\n" "h: ${sizes[1]}\n",
        )
        assert cfg.w == 640
        assert cfg.h == 480

    def test_negative_index(self, tmp_path):
        cfg = load(tmp_path, "sizes: [640, 480]\nlast: ${sizes[-1]}\n")
        assert cfg.last == 480

    def test_nested_index(self, tmp_path):
        cfg = load(
            tmp_path,
            "matrix: [[1, 2], [3, 4]]\ncell: ${matrix[1][0]}\n",
        )
        assert cfg.cell == 3

    def test_index_then_key(self, tmp_path):
        cfg = load(
            tmp_path,
            "model:\n"
            "  layers:\n"
            "    - dim: 64\n"
            "    - dim: 128\n"
            "dim: ${model.layers[1].dim}\n",
        )
        assert cfg.dim == 128

    def test_expression_with_index(self, tmp_path):
        cfg = load(
            tmp_path,
            "sizes: [640, 480]\n" "total: ${sizes[0]} + ${sizes[1]}\n",
        )
        assert cfg.total == 1120

    def test_default_with_index(self, tmp_path):
        cfg = load(
            tmp_path,
            "sizes: [640, 480]\n" "w: ${nope:-${sizes[0]}}\n",
        )
        assert cfg.w == 640

    def test_ternary_condition_with_index(self, tmp_path):
        cfg = load(
            tmp_path,
            "sizes: [640, 480]\n" "x: !if 1 if ${sizes[0]} > 0 else 0\n",
        )
        assert cfg.x == 1

    def test_forward_reference(self, tmp_path):
        cfg = load(
            tmp_path,
            "w: ${sizes[0]}\n" "sizes: [640, 480]\n",
        )
        assert cfg.w == 640

    def test_list_item_reference(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 1\n" "xs:\n" "  - ${a}\n" "  - 2\n" "first: ${xs[0]}\n",
        )
        assert cfg.first == 1

    def test_list_item_expression(self, tmp_path):
        cfg = load(
            tmp_path,
            "a: 2\n" "xs:\n" "  - ${a} * 2\n" "  - 0\n" "first: ${xs[0]}\n",
        )
        assert cfg.first == 4

    def test_safe_get_keeps_old_semantics(self, tmp_path):
        cfg = load(tmp_path, "sizes: [640, 480]\n")
        assert cfg.safe_get("sizes[0]") is None


class TestIndexErrors(object):
    def test_out_of_range(self, tmp_path):
        with pytest.raises(ConfigKeyError) as info:
            load(tmp_path, "sizes: [640, 480]\nx: ${sizes[2]}\n")
        assert "out of range" in str(info.value)
        assert "length 2" in str(info.value)

    def test_negative_out_of_range(self, tmp_path):
        with pytest.raises(ConfigKeyError):
            load(tmp_path, "sizes: [640, 480]\nx: ${sizes[-3]}\n")

    def test_index_on_scalar(self, tmp_path):
        with pytest.raises(ConfigKeyError) as info:
            load(tmp_path, "n: 1\nx: ${n[0]}\n")
        assert "expected list or tuple" in str(info.value)

    def test_index_on_mapping(self, tmp_path):
        with pytest.raises(ConfigKeyError) as info:
            load(tmp_path, "m: {a: 1}\nx: ${m[0]}\n")
        assert "mapping" in str(info.value)

    def test_key_on_list(self, tmp_path):
        with pytest.raises(ConfigKeyError):
            load(tmp_path, "sizes: [1]\nx: ${sizes.a}\n")

    def test_dot_numeric_is_not_an_index(self, tmp_path):
        with pytest.raises(ConfigKeyError):
            load(tmp_path, "sizes: [1]\nx: ${sizes.0}\n")


class TestIndexSyntax(object):
    @pytest.mark.parametrize(
        "atom",
        [
            "${sizes[]}",
            "${sizes[1:2]}",
            "${sizes[a]}",
            "${sizes[+1]}",
            "${sizes[1]x}",
            "${[0]}",
            "${sizes[0}",
        ],
    )
    def test_invalid_atom_path(self, atom):
        with pytest.raises(ConfigParseError):
            scan(atom)

    def test_atom_path_segments(self):
        atom = scan("${a.b[0][-1].c}")[0]
        assert isinstance(atom, Atom)
        assert atom.path == ["a", "b", 0, -1, "c"]

    def test_format_path(self):
        assert format_path(["a", "b", 0, -1, "c"]) == "a.b[0][-1].c"


class TestBracketKeys(object):
    def test_bracket_key_is_rejected(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, "a[0]: 1\n")

    def test_quoted_bracket_key_is_rejected(self, tmp_path):
        with pytest.raises(ConfigParseError):
            load(tmp_path, '"a[0]": 1\n')

    def test_bracket_override_path_is_rejected(self, tmp_path):
        path = tmp_path / "cfg.ac"
        path.write_text("a: 1\n", encoding="utf-8")
        with pytest.raises(ConfigParseError):
            StrataConfig.load(path, preoverrides="a[0]=2")
