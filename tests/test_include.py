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

"""Tests for :mod:`strata_config.parser` - !include handling and deep merge."""

import os
import tempfile

import pytest

from strata_config.parser import AcParser
from strata_config.exceptions import ConfigParseError, ConfigIncludeError


FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _f(name):
    """Return the absolute path to a fixture file."""
    return os.path.join(FIXTURES, name)


class TestParseBasic(object):
    """Parsing files without !include."""

    def test_parse_simple_dict(self):
        result = AcParser().parse(_f("data.ac"))
        assert result == {
            "batch_size": 64,
            "num_workers": 8,
        }

    def test_parse_nonexistent_file_raises(self):
        with pytest.raises(ConfigParseError):
            AcParser().parse(_f("does_not_exist.ac"))


class TestIncludeRelative(object):
    """!include with ./ relative paths."""

    def test_include_merges_dicts(self):
        result = AcParser().parse(_f("with_includes.ac"))
        opt = result["optimizer"]
        # From base.ac - single !include, no duplicate key
        assert opt["type"] == "Adam"
        assert opt["weight_decay"] == 0.0001
        assert opt["betas"] == [0.9, 0.999]
        assert opt["lr"] == 0.01

    def test_top_level_keys_preserved(self):
        result = AcParser().parse(_f("with_includes.ac"))
        assert "training" in result
        assert result["training"]["epochs"] == 100
        assert result["training"]["seed"] == 42

    def test_include_missing_file_raises(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("key: !include ./nonexistent_xyz123.ac\n")
            with pytest.raises(ConfigIncludeError, match="not found"):
                AcParser().parse(tmp)
        finally:
            os.unlink(tmp)


class TestIncludeChained(object):
    """Recursive !include (file A includes file B which includes file C)."""

    def test_chained_include(self):
        result = AcParser().parse(_f("chained.ac"))
        # model includes with_includes.ac (which includes base.ac)
        mdl = result["model"]
        assert mdl["optimizer"]["type"] == "Adam"
        assert mdl["training"]["epochs"] == 100
        # extra includes data.ac (separate file, not in dedup set)
        assert result["extra"]["batch_size"] == 64
        assert result["extra"]["num_workers"] == 8


class TestIncludeAbsolute(object):
    """!include with absolute paths (not starting with ./)."""

    def test_absolute_path(self):
        abs_path = _f("data.ac")
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("included: !include {}\n".format(abs_path))
            result = AcParser().parse(tmp)
            assert result["included"]["batch_size"] == 64
        finally:
            os.unlink(tmp)


class TestEdgeCases(object):
    """Boundary conditions."""

    def test_empty_file(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("")
            result = AcParser().parse(tmp)
            assert result == {}
        finally:
            os.unlink(tmp)

    def test_whitespace_only_file(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("   \n  \n  ")
            result = AcParser().parse(tmp)
            assert result == {}
        finally:
            os.unlink(tmp)


class TestDuplicateKeyBehavior(object):
    """Duplicate keys: later value is recursively merged into earlier."""

    def test_duplicate_key_overwrites(self):
        import tempfile

        fi = os.path.join(FIXTURES, "base.ac")
        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(
                    "optimizer: !include {}\n".format(fi)
                    + "optimizer:\n"
                    + "  lr: 0.05\n"
                )
            result = AcParser().parse(tmp)
            opt = result["optimizer"]
            # Second optimizer merges: lr overridden, base fields kept.
            assert opt == {
                "type": "Adam",
                "lr": 0.05,
                "weight_decay": 0.0001,
                "betas": [0.9, 0.999],
            }
        finally:
            os.unlink(tmp)

    def test_duplicate_key_new_only(self):
        import tempfile

        fi = os.path.join(FIXTURES, "base.ac")
        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(
                    "optimizer: !include {}\n".format(fi)
                    + "optimizer:\n"
                    + "  new_key: added\n"
                )
            result = AcParser().parse(tmp)
            opt = result["optimizer"]
            # Second optimizer merges: base fields kept, new key added.
            assert opt == {
                "type": "Adam",
                "lr": 0.01,
                "weight_decay": 0.0001,
                "betas": [0.9, 0.999],
                "new_key": "added",
            }
        finally:
            os.unlink(tmp)


# ===================================================================
# __delete__ control-field tests
# ===================================================================


class TestDeleteKey(object):
    """``__delete__: true`` removes include content (recursive merge)."""

    def _write(self, body):
        """Write *body* to a temp .ac file and return its path."""
        fd, tmp = tempfile.mkstemp(suffix=".ac")
        with os.fdopen(fd, "w") as f:
            f.write(body)
        return tmp

    def test_pure_delete_removes_key(self):
        tmp = self._write(
            "model: !include {}\n".format(os.path.join(FIXTURES, "base.ac"))
            + "model:\n"
            + "  __delete__: true\n"
        )
        try:
            result = AcParser().parse(tmp)
            assert "model" not in result
        finally:
            os.unlink(tmp)

    def test_delete_then_write(self):
        tmp = self._write(
            "model: !include {}\n".format(os.path.join(FIXTURES, "base.ac"))
            + "model:\n"
            + "  __delete__: true\n"
            + "  lr: 0.05\n"
        )
        try:
            result = AcParser().parse(tmp)
            assert result["model"] == {"lr": 0.05}
        finally:
            os.unlink(tmp)

    def test_merge_keeps_other_fields(self):
        tmp = self._write(
            "model: !include {}\n".format(os.path.join(FIXTURES, "base.ac"))
            + "model:\n"
            + "  lr: 0.05\n"
        )
        try:
            result = AcParser().parse(tmp)
            assert result["model"]["lr"] == 0.05
            assert result["model"]["type"] == "Adam"
            assert result["model"]["weight_decay"] == 0.0001
        finally:
            os.unlink(tmp)

    def test_nested_delete(self):
        # base2.ac: model.args has two sub-keys; delete clears them.
        fd, base2 = tempfile.mkstemp(suffix=".ac")
        with os.fdopen(fd, "w") as f:
            f.write(
                "model:\n"
                + "  args:\n"
                + "    backbone: {type: MobileNetv2}\n"
                + "    head: {type: HeatmapXYHead}\n"
            )
        tmp = self._write(
            "__base__:\n"
            + "  - !include {}\n".format(base2)
            + "model:\n"
            + "  args:\n"
            + "    __delete__: true\n"
            + "    head: {type: NewHead}\n"
        )
        try:
            result = AcParser().parse(tmp)
            assert result["model"]["args"] == {"head": {"type": "NewHead"}}
        finally:
            os.unlink(tmp)
            os.unlink(base2)

    def test_delete_without_base_is_stripped(self):
        tmp = self._write("optimizer:\n" + "  __delete__: true\n" + "  type: SGD\n")
        try:
            result = AcParser().parse(tmp)
            assert result["optimizer"] == {"type": "SGD"}
        finally:
            os.unlink(tmp)

    def test_list_is_wholesale_replaced(self):
        # base3.ac: transforms is a list; override replaces the whole list.
        fd, base3 = tempfile.mkstemp(suffix=".ac")
        with os.fdopen(fd, "w") as f:
            f.write(
                "transforms:\n" + "  - {type: Resize}\n" + "  - {type: Normalize}\n"
            )
        tmp = self._write(
            "__base__:\n"
            + "  - !include {}\n".format(base3)
            + "transforms:\n"
            + "  - {type: ToTensor}\n"
        )
        try:
            result = AcParser().parse(tmp)
            # No element-wise merge - the whole list is replaced.
            assert result["transforms"] == [{"type": "ToTensor"}]
        finally:
            os.unlink(tmp)
            os.unlink(base3)

    def test_delete_whole_list(self):
        fd, base4 = tempfile.mkstemp(suffix=".ac")
        with os.fdopen(fd, "w") as f:
            f.write("transforms:\n" + "  - {type: Resize}\n")
        tmp = self._write(
            "__base__:\n"
            + "  - !include {}\n".format(base4)
            + "transforms:\n"
            + "  __delete__: true\n"
        )
        try:
            result = AcParser().parse(tmp)
            assert "transforms" not in result
        finally:
            os.unlink(tmp)
            os.unlink(base4)


# ===================================================================
# __base__ tests
# ===================================================================


class TestBaseMacro(object):
    """__base__ bulk include with deep merge."""

    def test_base_includes_and_overrides(self):
        """with_base.ac: __base__ merges base_optimizer + data, then lr override."""
        result = AcParser().parse(_f("with_base.ac"))
        # from base_optimizer.ac (kept)
        assert result["type"] == "Adam"
        assert result["weight_decay"] == 0.0001
        # overridden by with_base.ac
        assert result["lr"] == 0.001
        # from data.ac
        assert result["batch_size"] == 64
        assert result["num_workers"] == 8
        # explicit in with_base.ac
        assert result["training"]["epochs"] == 100
        # __base__ itself MUST be stripped
        assert "__base__" not in result

    def test_base_second_overrides_first(self):
        """In __base__: [A, B], B's values override A's for same keys."""
        import tempfile

        fd, a_file = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\ntype: Adam\n")
            fd2, b_file = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write("lr: 0.001\n")
                fd3, main = tempfile.mkstemp(suffix=".ac")
                try:
                    with os.fdopen(fd3, "w") as f:
                        f.write(
                            "__base__:\n"
                            + "  - !include {}\n".format(a_file)
                            + "  - !include {}\n".format(b_file)
                        )
                    result = AcParser().parse(main)
                    assert result["lr"] == 0.001  # B wins
                    assert result["type"] == "Adam"  # A's unique key kept
                finally:
                    os.unlink(main)
            finally:
                os.unlink(b_file)
        finally:
            os.unlink(a_file)

    def test_base_explicit_overrides_all(self):
        """Explicit keys in the file override __base__ includes."""
        import tempfile

        fd, a_file = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\ntype: Adam\n")
            fd2, main = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write(
                        "__base__:\n"
                        + "  - !include {}\n".format(a_file)
                        + "lr: 0.0001\n"
                    )
                result = AcParser().parse(main)
                assert result["lr"] == 0.0001  # explicit wins
                assert result["type"] == "Adam"  # from include
            finally:
                os.unlink(main)
        finally:
            os.unlink(a_file)

    def test_recursive_base(self):
        """recursive_base.ac -> mid.ac (has __base__) -> base_optimizer.ac."""
        result = AcParser().parse(_f("recursive_base.ac"))
        # from base_optimizer.ac (via mid.ac)
        assert result["type"] == "Adam"
        assert result["lr"] == 0.01
        # from mid.ac
        assert result["scheduler"] == "cosine"
        # from recursive_base.ac
        assert result["epochs"] == 200
        # no macros leak
        assert "__base__" not in result


# ===================================================================
# __XXX__ macro stripping tests
# ===================================================================


class TestMacroStripping(object):
    """__XXX__ keys are stripped and do NOT leak across include boundaries."""

    def test_macros_stripped_from_result(self):
        result = AcParser().parse(_f("with_macros.ac"))
        assert "__anchors__" not in result
        assert "optimizer" in result
        assert result["optimizer"]["lr"] == 0.001

    def test_macros_not_leaked_by_include(self):
        """When a file with __macros__ is included, macros are stripped."""
        import tempfile

        fd, main = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("training: !include {}\n".format(_f("with_macros.ac")))
            result = AcParser().parse(main)
            training = result["training"]
            assert "__anchors__" not in training
            assert "optimizer" in training
            assert "data" in training
        finally:
            os.unlink(main)


# ===================================================================
# Duplicate file skip tests
# ===================================================================


class TestDuplicateSkip(object):
    """Non-nested repeats expand fully; true include cycles raise."""

    def test_same_file_in_base_list_skipped(self):
        """Two includes of the same file merge cleanly (no infinite loop)."""
        import tempfile

        fd, base = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\n")
            fd2, main = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write(
                        "__base__:\n"
                        + "  - !include {}\n".format(base)
                        + "  - !include {}\n".format(base)
                    )
                result = AcParser().parse(main)
                assert result["lr"] == 0.01
            finally:
                os.unlink(main)
        finally:
            os.unlink(base)

    def test_same_file_across_chain_skipped(self):
        """main -> B -> A: A expands once, no cycle."""
        import tempfile

        fd, a_file = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\n")
            fd2, b_file = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write(
                        "__base__:\n"
                        + "  - !include {}\n".format(a_file)
                        + "scheduler: cosine\n"
                    )
                fd3, main = tempfile.mkstemp(suffix=".ac")
                try:
                    with os.fdopen(fd3, "w") as f:
                        f.write("__base__:\n" + "  - !include {}\n".format(b_file))
                    result = AcParser().parse(main)
                    assert result["lr"] == 0.01  # from A through B
                    assert result["scheduler"] == "cosine"  # from B
                finally:
                    os.unlink(main)
            finally:
                os.unlink(b_file)
        finally:
            os.unlink(a_file)

    def test_non_nested_repeat_expands_fully(self):
        """The same file included at two sibling keys expands both times."""
        import tempfile

        fd, shared = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("a: 1\nb: 2\n")
            fd2, main = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write(
                        "one: !include {}\n".format(shared)
                        + "two: !include {}\n".format(shared)
                    )
                result = AcParser().parse(main)
                assert result["one"] == {"a": 1, "b": 2}
                assert result["two"] == {"a": 1, "b": 2}
            finally:
                os.unlink(main)
        finally:
            os.unlink(shared)

    def test_circular_include_raises(self):
        """A -> B -> A is a true cycle -> ConfigIncludeError."""
        import tempfile

        fd, a_file = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("b: !include {}\n".format(a_file))
            fd2, main = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write("a: !include {}\n".format(a_file))
                with pytest.raises(ConfigIncludeError, match="Circular"):
                    AcParser().parse(main)
            finally:
                os.unlink(main)
        finally:
            os.unlink(a_file)


# ===================================================================
# Sub-key include tests
# ===================================================================


class TestSubKeyInclude(object):
    """``!include [path, dotted.key]`` extracts a sub-tree."""

    def _write_pair(self, shared_body):
        """Write a shared file + a consumer that extracts sub-paths."""
        import tempfile

        fd, shared = tempfile.mkstemp(suffix=".ac")
        with os.fdopen(fd, "w") as f:
            f.write(shared_body)
        return shared

    def test_extract_top_level_key(self):
        shared = self._write_pair("a: 1\nb: 2\n")
        fd2, main = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd2, "w") as f:
                f.write("x: !include [{}, a]\n".format(shared))
            result = AcParser().parse(main)
            assert result["x"] == 1
        finally:
            os.unlink(main)
            os.unlink(shared)

    def test_extract_nested_sub_path(self):
        shared = self._write_pair(
            "model:\n" + "  args:\n" + "    backbone:\n" + "      type: MobileNetv2\n"
        )
        fd2, main = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd2, "w") as f:
                f.write("bb: !include [{}, model.args.backbone]\n".format(shared))
            result = AcParser().parse(main)
            assert result["bb"] == {"type": "MobileNetv2"}
        finally:
            os.unlink(main)
            os.unlink(shared)

    def test_missing_sub_path_raises(self):
        shared = self._write_pair("a: 1\n")
        fd2, main = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd2, "w") as f:
                f.write("x: !include [{}, nonexistent.key]\n".format(shared))
            with pytest.raises(ConfigIncludeError, match="sub-path"):
                AcParser().parse(main)
        finally:
            os.unlink(main)
            os.unlink(shared)


# ===================================================================
# Relative-path include tests (bare paths resolve to the current file)
# ===================================================================


class TestIncludeRelativePath(object):
    """Bare paths (no ``./``) resolve relative to the current file."""

    def test_bare_path_relative_to_current_file(self):
        import tempfile

        fd, child = tempfile.mkstemp(suffix=".ac", dir=os.path.dirname(_f("data.ac")))
        try:
            with os.fdopen(fd, "w") as f:
                f.write("x: 1\n")
            fd2, parent = tempfile.mkstemp(
                suffix=".ac", dir=os.path.dirname(_f("data.ac"))
            )
            try:
                # Bare path (no ./) must resolve relative to parent.ac.
                with os.fdopen(fd2, "w") as f:
                    f.write("child: !include {}\n".format(os.path.basename(child)))
                result = AcParser().parse(parent)
                assert result["child"] == {"x": 1}
            finally:
                os.unlink(parent)
        finally:
            os.unlink(child)


# ===================================================================
# Max depth tests
# ===================================================================


class TestMaxDepth(object):
    """Include depth limit (default 6, configurable)."""

    def test_custom_max_depth_allows_valid(self):
        import tempfile

        fd, base = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\n")
            fd2, main = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write("__base__:\n" + "  - !include {}\n".format(base))
                # depth=1 (main -> base), max_depth=1 should be fine
                result = AcParser(max_depth=1).parse(main)
                assert result["lr"] == 0.01
            finally:
                os.unlink(main)
        finally:
            os.unlink(base)

    def test_max_depth_exceeded_raises(self):
        import tempfile

        fd, a_file = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\n")
            fd2, b_file = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write("__base__:\n" + "  - !include {}\n".format(a_file))
                fd3, main = tempfile.mkstemp(suffix=".ac")
                try:
                    with os.fdopen(fd3, "w") as f:
                        f.write("__base__:\n" + "  - !include {}\n".format(b_file))
                    # depth=2 (main -> B -> A), max_depth=1 should fail
                    with pytest.raises(
                        ConfigIncludeError, match="Maximum include depth"
                    ):
                        AcParser(max_depth=1).parse(main)
                finally:
                    os.unlink(main)
            finally:
                os.unlink(b_file)
        finally:
            os.unlink(a_file)

    def test_default_max_depth(self):
        """Default max_depth (6) allows normal use."""
        result = AcParser().parse(_f("recursive_base.ac"))
        assert result["epochs"] == 200
