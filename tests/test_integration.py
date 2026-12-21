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

"""End-to-end integration tests for StrataConfig."""

import math
import os
import tempfile

import pytest

from strata_config import StrataConfig, StrataConfigError

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


class TestEndToEnd(object):
    """Full pipeline: parse + resolve via StrataConfig.load()."""

    def test_all_features_combined(self):
        """e2e.ac exercises !include, ${}, $ENV{}, expressions, macros."""
        cfg = StrataConfig.load(os.path.join(FIXTURES, "e2e.ac"))

        # ---- from base_optimizer.ac (kept, not overridden) ----
        assert cfg["type"] == "Adam"

        # ---- overridden by e2e.ac ----
        assert cfg["lr"] == 0.001
        assert cfg["optimizer"]["weight_decay"] == 0.0

        # ---- from data.ac ----
        assert cfg["batch_size"] == 64
        assert cfg["num_workers"] == 8

        # ---- forward reference + expression ----
        assert cfg["effective_bs"] == 256  # 64 * 4

        # ---- expression with function + default ----
        # min(0.001, 0.01) * 0.1 = 0.0001
        assert math.isclose(cfg["min_lr"], 0.0001)

        # ---- string interpolation ----
        assert cfg["output_dir"] == "output/resnet50"

        # ---- scope: inner optimizer.lr references outer lr ----
        assert cfg["optimizer"]["lr"] == 0.001
        assert cfg["optimizer"]["type"] == "Adam"

        # ---- __macros__ stripped ----
        assert "__base__" not in cfg
        assert "__anchors__" not in cfg

        # ---- anchor resolved ----
        assert cfg["scheduler"]["momentum"] == 0.9

    def test_circular_error(self):
        """Circular references raise StrataConfigError."""
        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("a: ${b}\nb: ${a}\n")
            with pytest.raises(StrataConfigError):
                StrataConfig.load(tmp)
        finally:
            os.unlink(tmp)

    def test_missing_key_error(self):
        """Missing ${} key raises StrataConfigError."""
        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: ${nonexistent}\n")
            with pytest.raises(StrataConfigError):
                StrataConfig.load(tmp)
        finally:
            os.unlink(tmp)

    def test_include_depth_limit(self):
        """Max depth exceeded raises StrataConfigError."""
        import tempfile

        fd, base = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.01\n")
            fd2, mid = tempfile.mkstemp(suffix=".ac")
            try:
                with os.fdopen(fd2, "w") as f:
                    f.write("__base__:\n  - !include {}\n".format(base))
                fd3, main = tempfile.mkstemp(suffix=".ac")
                try:
                    with os.fdopen(fd3, "w") as f:
                        f.write("__base__:\n  - !include {}\n".format(mid))
                    # depth=2, limit=1 -> should fail
                    with pytest.raises(StrataConfigError):
                        StrataConfig.load(main, max_depth=1)
                finally:
                    os.unlink(main)
            finally:
                os.unlink(mid)
        finally:
            os.unlink(base)

    def test_safe_get_set_after_load(self):
        """Post-load safe_get/safe_set work on resolved config."""
        cfg = StrataConfig.load(os.path.join(FIXTURES, "data.ac"))
        assert cfg.safe_get("batch_size") == 64
        cfg.safe_set("new_key", 42, mode="default")
        assert cfg["new_key"] == 42


class TestManualCheck(object):
    """Quick sanity checks - mirrors the README example."""

    def test_readme_flow(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(
                    "lr: 0.001\n"
                    "bs: 64\n"
                    "optimizer:\n"
                    "  type: Adam\n"
                    "  lr: ${lr}\n"
                    "effective: ${bs} * 4\n"
                )
            cfg = StrataConfig.load(tmp)

            # Dot-path access
            assert cfg.safe_get("optimizer.lr") == 0.001

            # Dict-like access
            assert cfg["optimizer"]["type"] == "Adam"

            # safe_set with default mode
            cfg.safe_set("seed", 42, mode="default")
            assert cfg["seed"] == 42

            # Expression
            assert cfg["effective"] == 256

            # Serialization
            import json

            data = json.loads(json.dumps(cfg.to_dict()))
            assert data["lr"] == 0.001
        finally:
            os.unlink(tmp)
