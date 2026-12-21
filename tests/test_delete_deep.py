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

"""Deep-nesting ``__delete__`` tests - 6+ levels, all value types.

Each nesting level carries a delete target of a different value type
(number, string, expression, dict, list).  A separate 6-level ``keep``
chain (plus a top-level 7th level) verifies that deletes do not touch
unrelated branches.
"""

import os
import tempfile

from strata_config import StrataConfig

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _with_delete(body):
    """Write a temp .ac file that includes deep_base.ac plus *body*."""
    fd, tmp = tempfile.mkstemp(suffix=".ac")
    with os.fdopen(fd, "w") as f:
        f.write(
            "__base__:\n"
            + "  - !include {}\n".format(os.path.join(FIXTURES, "deep_base.ac"))
            + body
        )
    return tmp


class TestDeepDelete(object):
    """``__delete__`` at every nesting level across all value types."""

    def test_delete_all_value_types_all_levels(self):
        tmp = _with_delete(
            "lv1:\n"
            + "  del_num: {__delete__: true}\n"
            + "  del_text: {__delete__: true}\n"
            + "  del_expr: {__delete__: true}\n"
            + "  del_dict: {__delete__: true}\n"
            + "  del_list: {__delete__: true}\n"
            + "  lv2:\n"
            + "    del_num: {__delete__: true}\n"
            + "    lv3:\n"
            + "      del_text: {__delete__: true}\n"
            + "      lv4:\n"
            + "        del_expr: {__delete__: true}\n"
            + "        lv5:\n"
            + "          del_dict: {__delete__: true}\n"
            + "          lv6:\n"
            + "            del_list: {__delete__: true}\n"
        )
        try:
            cfg = StrataConfig.load(tmp)
            d = cfg.to_dict()

            # Every del_* target is gone at its level.
            assert "del_num" not in d["lv1"]
            assert "del_text" not in d["lv1"]
            assert "del_expr" not in d["lv1"]
            assert "del_dict" not in d["lv1"]
            assert "del_list" not in d["lv1"]
            assert "del_num" not in d["lv1"]["lv2"]
            assert "del_text" not in d["lv1"]["lv2"]["lv3"]
            assert "del_expr" not in d["lv1"]["lv2"]["lv3"]["lv4"]
            assert "del_dict" not in d["lv1"]["lv2"]["lv3"]["lv4"]["lv5"]
            assert "del_list" not in d["lv1"]["lv2"]["lv3"]["lv4"]["lv5"]["lv6"]

            # Keep-chain survives and resolves (expr ${a}+${b} = 30).
            keep = d["lv1"]["keep2"]["keep3"]["keep4"]["keep5"]["keep6"]["keep7"]
            assert keep["num"] == 100
            assert keep["text"] == "hello"
            assert keep["expr"] == 30
            assert keep["d"] == {"x": 1, "y": 2}
            assert keep["lst"] == [1, 2, 3]

            # Per-level survivors preserved.
            assert d["lv1"]["lv2"]["text"] == "level2"
            assert d["lv1"]["lv2"]["lv3"]["expr"] == 30
            assert d["lv1"]["lv2"]["lv3"]["lv4"]["num"] == 40
            assert d["lv1"]["lv2"]["lv3"]["lv4"]["lv5"]["text"] == "level5"
            assert d["lv1"]["lv2"]["lv3"]["lv4"]["lv5"]["lv6"]["num"] == 30
            assert d["a"] == 10
            assert d["b"] == 20
        finally:
            os.unlink(tmp)

    def test_delete_whole_chain(self):
        tmp = _with_delete("lv1:\n  __delete__: true\n")
        try:
            cfg = StrataConfig.load(tmp)
            d = cfg.to_dict()
            assert "lv1" not in d
            assert d["a"] == 10
            assert d["b"] == 20
        finally:
            os.unlink(tmp)

    def test_delete_then_write_nested(self):
        tmp = _with_delete(
            "lv1:\n" + "  lv2:\n" + "    __delete__: true\n" + "    new_num: 99\n"
        )
        try:
            cfg = StrataConfig.load(tmp)
            d = cfg.to_dict()
            # lv2 cleared then re-written: only new_num remains.
            assert d["lv1"]["lv2"] == {"new_num": 99}
            # Keep-chain untouched.
            assert "keep2" in d["lv1"]
        finally:
            os.unlink(tmp)

    def test_merge_keeps_deep_siblings(self):
        tmp = _with_delete(
            "lv1:\n"
            + "  lv2:\n"
            + "    lv3:\n"
            + "      lv4:\n"
            + "        lv5:\n"
            + "          num: 41\n"
        )
        try:
            cfg = StrataConfig.load(tmp)
            lv5 = cfg.to_dict()["lv1"]["lv2"]["lv3"]["lv4"]["lv5"]
            # num overridden, siblings kept (including del_list branch).
            assert lv5["num"] == 41
            assert lv5["text"] == "level5"
            assert lv5["lv6"]["num"] == 30
            assert lv5["lv6"]["del_list"] == [9, 8]
        finally:
            os.unlink(tmp)
