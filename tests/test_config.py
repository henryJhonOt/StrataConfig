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

"""Tests for :mod:`strata_config.config` - StrataConfig Facade."""

import json
import os
import pickle
from collections.abc import MutableMapping

import pytest

from strata_config.config import StrataConfig
from strata_config.exceptions import StrataConfigError


FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


# ===================================================================
# Construction & basic access
# ===================================================================


class TestConstruction(object):
    """StrataConfig(UserDict) construction."""

    def test_from_dict(self):
        cfg = StrataConfig({"lr": 0.001, "bs": 64})
        assert cfg["lr"] == 0.001
        assert cfg["bs"] == 64

    def test_empty(self):
        cfg = StrataConfig()
        assert len(cfg) == 0

    def test_from_kwargs(self):
        cfg = StrataConfig(lr=0.001, bs=64)
        assert cfg["lr"] == 0.001

    def test_isinstance_mutable_mapping(self):
        cfg = StrataConfig({"a": 1})
        assert isinstance(cfg, MutableMapping)


# ===================================================================
# safe_get
# ===================================================================


class TestSafeGet(object):
    """Dot-path and list-path access."""

    def test_str_key_simple(self):
        cfg = StrataConfig({"optimizer": {"lr": 0.001}})
        assert cfg.safe_get("optimizer.lr") == 0.001

    def test_str_key_top_level(self):
        cfg = StrataConfig({"lr": 0.001})
        assert cfg.safe_get("lr") == 0.001

    def test_list_key(self):
        cfg = StrataConfig({"optimizer": {"lr": 0.001}})
        assert cfg.safe_get(["optimizer", "lr"]) == 0.001

    def test_missing_key_with_default(self):
        cfg = StrataConfig({"a": 1})
        assert cfg.safe_get("missing", default=42) == 42

    def test_missing_key_without_default(self):
        cfg = StrataConfig({"a": 1})
        assert cfg.safe_get("missing") is None

    def test_missing_nested_with_default(self):
        cfg = StrataConfig({"opt": {"lr": 0.001}})
        assert cfg.safe_get("opt.missing", default=0.01) == 0.01

    def test_deeply_nested(self):
        cfg = StrataConfig({"a": {"b": {"c": {"d": 42}}}})
        assert cfg.safe_get("a.b.c.d") == 42


# ===================================================================
# safe_set
# ===================================================================


class TestSafeSet(object):
    """Set values via dot-path."""

    def test_override_mode(self):
        cfg = StrataConfig({"lr": 0.1})
        cfg.safe_set("lr", 0.01, mode="override")
        assert cfg["lr"] == 0.01

    def test_default_mode_when_missing(self):
        cfg = StrataConfig({"lr": 0.1})
        cfg.safe_set("momentum", 0.9, mode="default")
        assert cfg["momentum"] == 0.9

    def test_default_mode_when_exists(self):
        cfg = StrataConfig({"lr": 0.1})
        cfg.safe_set("lr", 999, mode="default")
        assert cfg["lr"] == 0.1  # NOT overwritten

    def test_creates_intermediate_dicts(self):
        cfg = StrataConfig({})
        cfg.safe_set("optimizer.lr", 0.001)
        assert cfg["optimizer"]["lr"] == 0.001

    def test_str_keys_and_list_keys_equivalent(self):
        cfg1 = StrataConfig({})
        cfg2 = StrataConfig({})
        cfg1.safe_set("a.b.c", 42)
        cfg2.safe_set(["a", "b", "c"], 42)
        assert cfg1 == cfg2

    def test_default_mode_creates_intermediates(self):
        cfg = StrataConfig({})
        cfg.safe_set("a.b.c", 42, mode="default")
        assert cfg["a"]["b"]["c"] == 42

    def test_override_overwrites_deep(self):
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        cfg.safe_set("a.b.c", 2, mode="override")
        assert cfg["a"]["b"]["c"] == 2


# ===================================================================
# Recursive merge + __delete__ (runtime, safe_set)
# ===================================================================


class TestRuntimeMergeDelete(object):
    """safe_set recursive merge and ``__delete__`` deletion."""

    def test_merge_keeps_other_fields(self):
        cfg = StrataConfig(
            {"optimizer": {"type": "Adam", "lr": 0.001, "weight_decay": 0.0001}}
        )
        cfg.safe_set("optimizer", {"type": "SGD"})
        assert cfg["optimizer"].to_dict() == {
            "type": "SGD",
            "lr": 0.001,
            "weight_decay": 0.0001,
        }

    def test_delete_key(self):
        cfg = StrataConfig({"optimizer": {"type": "Adam"}, "keep": {"x": 1}})
        cfg.safe_set("optimizer", {"__delete__": True})
        assert "optimizer" not in cfg
        assert cfg["keep"]["x"] == 1

    def test_delete_then_write(self):
        cfg = StrataConfig({"optimizer": {"type": "Adam", "lr": 0.001}})
        cfg.safe_set("optimizer", {"__delete__": True, "type": "SGD"})
        assert cfg["optimizer"].to_dict() == {"type": "SGD"}

    def test_delete_missing_key_is_noop(self):
        cfg = StrataConfig({})
        cfg.safe_set("nonexistent", {"__delete__": True})
        assert "nonexistent" not in cfg

    def test_delete_missing_key_with_fields_writes(self):
        cfg = StrataConfig({})
        cfg.safe_set("opt", {"__delete__": True, "type": "SGD"})
        assert cfg["opt"].to_dict() == {"type": "SGD"}

    def test_apply_overrides_merges(self):
        cfg = StrataConfig({"opt": {"a": 1, "b": 2}})
        cfg.apply_overrides("opt='{a: 9}'")
        assert cfg["opt"].to_dict() == {"a": 9, "b": 2}

    def test_construction_strips_delete(self):
        cfg = StrataConfig({"x": {"__delete__": True, "y": 1}})
        assert cfg.to_dict() == {"x": {"y": 1}}

    def test_setitem_strips_delete(self):
        cfg = StrataConfig()
        cfg["x"] = {"__delete__": True, "y": 2}
        assert cfg.to_dict() == {"x": {"y": 2}}

    def test_nested_path_delete(self):
        cfg = StrataConfig({"m": {"args": {"bk": 1, "hd": 2}}})
        cfg.safe_set("m.args", {"__delete__": True, "hd": 9})
        assert cfg["m"]["args"].to_dict() == {"hd": 9}


# ===================================================================
# _merge_default / _merge_override
# ===================================================================


class TestMergeHelpers(object):
    """Private merge methods."""

    def test_merge_default_new_key(self):
        cfg = StrataConfig({"a": 1})
        cfg._merge_default(["b"], 2)
        assert cfg["b"] == 2

    def test_merge_default_existing_key_preserved(self):
        cfg = StrataConfig({"a": 1})
        cfg._merge_default(["a"], 999)
        assert cfg["a"] == 1  # preserved

    def test_merge_override_always_wins(self):
        cfg = StrataConfig({"a": 1})
        cfg._merge_override(["a"], 999)
        assert cfg["a"] == 999


# ===================================================================
# Serialization (free from UserDict)
# ===================================================================


class TestSerialization(object):
    """json, pickle, **unpacking."""

    def test_json_round_trip(self):
        cfg = StrataConfig({"lr": 0.001, "bs": 64})
        # UserDict stores data in .data - serialize that directly.
        dumped = json.dumps(cfg.data)
        loaded = json.loads(dumped)
        assert loaded == {"lr": 0.001, "bs": 64}

    def test_pickle_round_trip(self):
        cfg = StrataConfig({"lr": 0.001})
        data = pickle.dumps(cfg)
        cfg2 = pickle.loads(data)
        assert cfg2 == cfg
        assert cfg2["lr"] == 0.001

    def test_dict_unpacking(self):
        cfg = StrataConfig({"lr": 0.001, "bs": 64})

        def fn(**kwargs):
            return kwargs

        result = fn(**cfg)
        assert result == {"lr": 0.001, "bs": 64}

    def test_dict_conversion(self):
        cfg = StrataConfig({"lr": 0.001})
        assert dict(cfg) == {"lr": 0.001}


# ===================================================================
# load from file
# ===================================================================


class TestLoad(object):
    """StrataConfig.load() integration."""

    def test_load_simple_file(self):
        cfg = StrataConfig.load(os.path.join(FIXTURES, "data.ac"))
        assert cfg["batch_size"] == 64
        assert cfg["num_workers"] == 8

    def test_load_with_includes(self):
        cfg = StrataConfig.load(os.path.join(FIXTURES, "with_includes.ac"))
        opt = cfg["optimizer"]
        # Single !include - all keys from base.ac preserved
        assert opt["type"] == "Adam"
        assert opt["lr"] == 0.01
        assert opt["weight_decay"] == 0.0001

    def test_load_with_custom_max_depth(self):
        cfg = StrataConfig.load(os.path.join(FIXTURES, "data.ac"), max_depth=3)
        assert cfg["batch_size"] == 64

    def test_load_nonexistent_raises(self):
        with pytest.raises(StrataConfigError):
            StrataConfig.load("/nonexistent/path.ac")


# ===================================================================
# Error handling
# ===================================================================


class TestErrorHandling(object):
    """Config errors propagate properly."""

    def test_catch_all_with_strataconfigerror(self):
        try:
            StrataConfig.load("/nonexistent/path.ac")
        except StrataConfigError:
            pass  # expected
        else:
            pytest.fail("Expected StrataConfigError")

    def test_error_includes_source_path(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: ${missing_key}\n")
            with pytest.raises(StrataConfigError) as exc_info:
                StrataConfig.load(tmp)
            assert tmp in str(exc_info.value)
        finally:
            os.unlink(tmp)


# ===================================================================
# merge_cli
# ===================================================================


class TestApplyOverrides(object):
    """CLI-style override string parsing."""

    def test_override_scalar(self):
        cfg = StrataConfig({"optimizer": {"lr": 0.001, "type": "Adam"}})
        cfg.apply_overrides("optimizer.lr=0.01")
        assert cfg["optimizer"]["lr"] == 0.01
        assert cfg["optimizer"]["type"] == "Adam"

    def test_new_nested_key(self):
        cfg = StrataConfig({"training": {"epochs": 100}})
        cfg.apply_overrides("data.batch_size=64")
        assert cfg["data"]["batch_size"] == 64

    def test_multi_override(self):
        cfg = StrataConfig({"a": 1, "b": 2})
        cfg.apply_overrides("a=10  b=20")
        assert cfg["a"] == 10
        assert cfg["b"] == 20

    def test_quoted_string_value(self):
        cfg = StrataConfig({"name": "old"})
        cfg.apply_overrides("name='Henry Jhon'")
        assert cfg["name"] == "Henry Jhon"

    def test_dict_value_as_yaml(self):
        cfg = StrataConfig({"data": {}})
        cfg.apply_overrides("data='{batch_size: 64, num_workers: 8}'")
        assert cfg["data"] == {"batch_size": 64, "num_workers": 8}

    def test_list_value_as_yaml(self):
        cfg = StrataConfig({"sizes": []})
        cfg.apply_overrides("sizes='[256, 512]'")
        assert cfg["sizes"] == [256, 512]

    def test_mixed_types(self):
        cfg = StrataConfig({})
        cfg.apply_overrides(
            "optimizer.lr=0.001  training.epochs=200  model.backbone='MobileNetv2'"
        )
        assert cfg["optimizer"]["lr"] == 0.001
        assert cfg["training"]["epochs"] == 200
        assert cfg["model"]["backbone"] == "MobileNetv2"

    def test_returns_self(self):
        cfg = StrataConfig({"a": 1})
        result = cfg.apply_overrides("a=2")
        assert result is cfg

    def test_creates_intermediate_dicts(self):
        cfg = StrataConfig({})
        cfg.apply_overrides("optimizer.lr=0.001")
        assert cfg["optimizer"]["lr"] == 0.001


# ===================================================================
# Integration: full pipeline with ${} resolution
# ===================================================================


# ===================================================================
# Recursive StrataConfig wrapping
# ===================================================================


class TestRecursiveWrapping(object):
    """safe_get returns nested mappings as the live StrataConfig node."""

    def test_nested_dict_is_strataconfig(self):
        cfg = StrataConfig({"a": {"b": {"c": 42}}})
        inner = cfg.safe_get("a")
        assert isinstance(inner, StrataConfig)
        assert inner["b"]["c"] == 42

    def test_nested_safe_get_chain(self):
        cfg = StrataConfig({"a": {"b": {"c": 42, "d": 99}}})
        b = cfg.safe_get("a").safe_get("b")
        assert isinstance(b, StrataConfig)
        assert b.safe_get("c") == 42
        assert b.safe_get("d") == 99

    def test_deep_chain(self):
        cfg = StrataConfig({"x": {"y": {"z": {"w": "leaf"}}}})
        assert cfg.safe_get("x").safe_get("y").safe_get("z").safe_get("w") == "leaf"

    def test_scalar_terminal_not_wrapped(self):
        cfg = StrataConfig({"a": {"b": 42}})
        v = cfg.safe_get("a").safe_get("b")
        assert isinstance(v, int)
        assert v == 42

    def test_list_not_wrapped(self):
        cfg = StrataConfig({"a": [1, 2, 3]})
        v = cfg.safe_get("a")
        assert isinstance(v, list)
        assert v == [1, 2, 3]

    def test_none_returned_for_missing(self):
        cfg = StrataConfig({"a": 1})
        assert cfg.safe_get("missing") is None

    def test_default_not_wrapped_if_scalar(self):
        cfg = StrataConfig({"a": 1})
        v = cfg.safe_get("missing", default=42)
        assert v == 42
        assert isinstance(v, int)

    def test_root_cfg_is_strataconfig(self):
        cfg = StrataConfig({"a": 1})
        assert isinstance(cfg, StrataConfig)

    def test_json_serialization_still_works(self):
        """StrataConfig -> json via to_dict()."""
        cfg = StrataConfig({"a": {"b": 42}})
        inner = cfg.safe_get("a")
        import json

        assert json.dumps(cfg.to_dict()) == '{"a": {"b": 42}}'
        assert json.dumps(inner.to_dict()) == '{"b": 42}'

    def test_pickle_round_trip(self):
        import pickle

        cfg = StrataConfig({"a": {"b": 42}})
        data = pickle.dumps(cfg)
        cfg2 = pickle.loads(data)
        assert cfg2["a"]["b"] == 42
        # safe_get still recursive after unpickle
        inner = cfg2.safe_get("a")
        assert isinstance(inner, StrataConfig)
        assert inner.safe_get("b") == 42

    def test_to_dict_conversion(self):
        cfg = StrataConfig({"a": {"b": 42}})
        d = cfg.to_dict()
        assert d == {"a": {"b": 42}}
        assert isinstance(d, dict)

    def test_safe_set_on_inner_propagates_to_root(self):
        """safe_get returns the stored node, so writes are visible upstream."""
        cfg = StrataConfig({"a": {"b": 1}})
        inner = cfg.safe_get("a")
        assert inner is cfg["a"]
        inner.safe_set("c", 2)
        assert inner["c"] == 2
        # The root sees the change - no copy has to be written back.
        assert cfg["a"]["c"] == 2

    def test_apply_overrides_chain(self):
        cfg = StrataConfig({"opt": {"lr": 0.001, "type": "Adam"}})
        cfg.apply_overrides("opt.lr_new=0.01")
        assert cfg.safe_get("opt").safe_get("lr_new") == 0.01


# ===================================================================
# safe_delete
# ===================================================================


class TestSafeDelete(object):
    """Delete keys via dot-path."""

    def test_delete_top_level(self):
        cfg = StrataConfig({"a": 1, "b": 2})
        cfg.safe_delete("a")
        assert "a" not in cfg
        assert cfg["b"] == 2

    def test_delete_nested(self):
        cfg = StrataConfig({"opt": {"lr": 0.001, "type": "Adam"}})
        cfg.safe_delete("opt.lr")
        assert "lr" not in cfg["opt"]
        assert cfg["opt"]["type"] == "Adam"

    def test_delete_missing_noop(self):
        cfg = StrataConfig({"a": 1})
        cfg.safe_delete("missing")  # no error
        cfg.safe_delete("a.b.c")  # no error
        assert cfg["a"] == 1

    def test_delete_list_path(self):
        cfg = StrataConfig({"a": {"b": {"c": 42}}})
        cfg.safe_delete(["a", "b", "c"])
        assert "c" not in cfg["a"]["b"]

    def test_delete_last_key_empties_parent(self):
        cfg = StrataConfig({"a": {"b": 1}})
        cfg.safe_delete("a.b")
        assert cfg["a"] == {}


# ===================================================================
# Write-time wrapping
# ===================================================================


class TestWriteTimeWrapping(object):
    """Dict values auto-wrapped as StrataConfig on write."""

    def test_setitem_wraps_dict(self):
        cfg = StrataConfig({})
        cfg["opt"] = {"lr": 0.001}
        assert isinstance(cfg.data["opt"], StrataConfig)
        assert cfg["opt"]["lr"] == 0.001

    def test_setitem_does_not_wrap_scalar(self):
        cfg = StrataConfig({})
        cfg["lr"] = 0.001
        assert not isinstance(cfg.data["lr"], StrataConfig)
        assert cfg["lr"] == 0.001

    def test_init_from_dict_wraps(self):
        cfg = StrataConfig({"opt": {"lr": 0.001}, "bs": 64})
        assert isinstance(cfg.data["opt"], StrataConfig)
        assert not isinstance(cfg.data["bs"], StrataConfig)

    def test_init_from_kwargs_wraps(self):
        cfg = StrataConfig(opt={"lr": 0.001})
        assert isinstance(cfg.data["opt"], StrataConfig)

    def test_list_of_dicts_wrapped(self):
        cfg = StrataConfig({"schedules": [{"name": "cosine"}, {"name": "step"}]})
        inner = cfg.data["schedules"]
        assert isinstance(inner, list)
        for item in inner:
            assert isinstance(item, StrataConfig)

    def test_nested_list_of_lists(self):
        cfg = StrataConfig({"data": [[{"a": 1}], [{"b": 2}]]})
        outer = cfg.data["data"]
        for sublist in outer:
            for item in sublist:
                assert isinstance(item, StrataConfig)

    def test_update_wraps(self):
        cfg = StrataConfig({})
        cfg.update({"opt": {"lr": 0.001}})
        assert isinstance(cfg.data["opt"], StrataConfig)

    def test_safe_set_wraps(self):
        cfg = StrataConfig({})
        cfg.safe_set("opt.lr", {"nested": True})
        assert isinstance(cfg.data["opt"], StrataConfig)

    def test_apply_overrides_wraps(self):
        cfg = StrataConfig({})
        cfg.apply_overrides("data='{bs: 64}'")
        assert isinstance(cfg.data["data"], StrataConfig)

    def test_already_strataconfig_not_re_wrapped(self):
        inner = StrataConfig({"lr": 0.001})
        cfg = StrataConfig({"opt": inner})
        assert cfg.data["opt"] is inner


# ===================================================================
# Attribute-style access
# ===================================================================


class TestAttributeAccess(object):
    """cfg.key shorthands."""

    def test_simple_attr(self):
        cfg = StrataConfig({"lr": 0.001})
        assert cfg.lr == 0.001

    def test_chained_attr(self):
        cfg = StrataConfig({"opt": {"lr": 0.001}})
        assert cfg.opt.lr == 0.001

    def test_deep_chained_attr(self):
        cfg = StrataConfig({"a": {"b": {"c": 42}}})
        assert cfg.a.b.c == 42

    def test_attr_missing_raises(self):
        cfg = StrataConfig({"a": 1})
        with pytest.raises(AttributeError):
            _ = cfg.missing

    def test_attr_does_not_shadow_methods(self):
        cfg = StrataConfig.load  # classmethod should work
        cfg2 = StrataConfig({"safe_get": "shadow"})
        # Method takes priority over data key
        assert callable(cfg2.safe_get)

    def test_attr_set(self):
        cfg = StrataConfig({})
        cfg.lr = 0.001
        assert cfg["lr"] == 0.001

    def test_attr_set_wraps(self):
        cfg = StrataConfig({})
        cfg.opt = {"lr": 0.001}
        assert isinstance(cfg.data["opt"], StrataConfig)

    def test_private_attr_not_proxied(self):
        cfg = StrataConfig({"a": 1})
        # _private attributes go to instance, not data
        cfg._custom = 42
        assert cfg._custom == 42
        assert "_custom" not in cfg.data


# ===================================================================
# Equality
# ===================================================================


class TestEquality(object):
    """StrataConfig == dict comparison."""

    def test_eq_dict(self):
        cfg = StrataConfig({"a": 1, "b": 2})
        assert cfg == {"a": 1, "b": 2}

    def test_eq_dict_different(self):
        cfg = StrataConfig({"a": 1})
        assert not (cfg == {"a": 2})

    def test_eq_strataconfig(self):
        cfg1 = StrataConfig({"a": 1})
        cfg2 = StrataConfig({"a": 1})
        assert cfg1 == cfg2

    def test_eq_strataconfig_different(self):
        cfg1 = StrataConfig({"a": 1})
        cfg2 = StrataConfig({"a": 2})
        assert cfg1 != cfg2

    def test_eq_nested(self):
        cfg = StrataConfig({"opt": {"lr": 0.001}})
        assert cfg == {"opt": {"lr": 0.001}}

    def test_eq_nested_strataconfig(self):
        cfg1 = StrataConfig({"opt": {"lr": 0.001}})
        cfg2 = StrataConfig({"opt": {"lr": 0.001}})
        assert cfg1 == cfg2


# ===================================================================
# to_dict / dump
# ===================================================================


class TestToDictDump(object):
    """Serialization methods."""

    def test_to_dict_flat(self):
        cfg = StrataConfig({"a": 1, "b": 2})
        assert cfg.to_dict() == {"a": 1, "b": 2}
        assert isinstance(cfg.to_dict(), dict)

    def test_to_dict_nested(self):
        cfg = StrataConfig({"opt": {"lr": 0.001}})
        d = cfg.to_dict()
        assert d == {"opt": {"lr": 0.001}}
        assert isinstance(d["opt"], dict)
        assert not isinstance(d["opt"], StrataConfig)

    def test_to_dict_list_of_dicts(self):
        cfg = StrataConfig({"items": [{"a": 1}, {"b": 2}]})
        d = cfg.to_dict()
        assert d == {"items": [{"a": 1}, {"b": 2}]}
        for item in d["items"]:
            assert isinstance(item, dict)

    def test_to_dict_deep(self):
        cfg = StrataConfig({"a": {"b": {"c": {"d": 42}}}})
        d = cfg.to_dict()
        assert d == {"a": {"b": {"c": {"d": 42}}}}

    def test_dump_ac(self):
        import tempfile

        cfg = StrataConfig({"lr": 0.001, "bs": 64})
        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            cfg.dump(tmp)
            cfg2 = StrataConfig.load(tmp)
            assert cfg2.to_dict() == cfg.to_dict()
        finally:
            os.unlink(tmp)

    def test_dump_yaml(self):
        import tempfile
        import yaml as _yaml

        cfg = StrataConfig({"lr": 0.001})
        fd, tmp = tempfile.mkstemp(suffix=".yaml")
        try:
            cfg.dump(tmp)
            with open(tmp) as f:
                data = _yaml.safe_load(f)
            assert data == {"lr": 0.001}
        finally:
            os.unlink(tmp)

    def test_to_dict_idempotent(self):
        cfg = StrataConfig({"a": 1})
        assert cfg.to_dict() == cfg.to_dict()


# ===================================================================
# deepcopy
# ===================================================================


class TestDeepcopy(object):
    """copy.deepcopy support."""

    def test_deepcopy_independent(self):
        import copy

        cfg = StrataConfig({"a": {"b": 42}})
        cfg2 = copy.deepcopy(cfg)
        assert cfg2.to_dict() == cfg.to_dict()
        cfg2.a.b = 99
        assert cfg.a.b == 42  # original unchanged

    def test_deepcopy_attr_access(self):
        import copy

        cfg = StrataConfig({"opt": {"lr": 0.001}})
        cfg2 = copy.deepcopy(cfg)
        assert cfg2.opt.lr == 0.001

    def test_deepcopy_to_dict(self):
        import copy

        cfg = StrataConfig({"a": {"b": 1}})
        cfg2 = copy.deepcopy(cfg)
        assert cfg2.to_dict() == {"a": {"b": 1}}

    def test_pickle_round_trip_with_deepcopy(self):
        import pickle

        cfg = StrataConfig({"a": {"b": 42}})
        data = pickle.dumps(cfg)
        cfg2 = pickle.loads(data)
        assert cfg2.a.b == 42


# ===================================================================
# Recursive integration
# ===================================================================


class TestRecursiveIntegration(object):
    """End-to-end recursive wrapping."""

    def test_data_contains_strataconfig_not_dict(self):
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        assert isinstance(cfg.data["a"], StrataConfig)
        assert isinstance(cfg.data["a"].data["b"], StrataConfig)
        assert cfg.data["a"].data["b"].data["c"] == 1

    def test_attr_chain_on_deep(self):
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        assert cfg.a.b.c == 1

    def test_attr_eq_dict(self):
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        assert cfg.a.b == {"c": 1}

    def test_safe_get_works_on_wrapped(self):
        cfg = StrataConfig({"a": {"b": {"c": 42}}})
        assert cfg.safe_get("a.b.c") == 42

    def test_safe_delete_works_on_wrapped(self):
        cfg = StrataConfig({"a": {"b": 1, "c": 2}})
        cfg.safe_delete("a.c")
        assert cfg.a.to_dict() == {"b": 1}

    def test_merge_helpers_wrap(self):
        cfg = StrataConfig({})
        cfg.safe_set("a.b", {"c": 1})
        assert isinstance(cfg.a, StrataConfig)
        assert isinstance(cfg.a.data["b"], StrataConfig)


class TestIntegration(object):
    """End-to-end: parse + resolve via StrataConfig.load()."""

    def test_full_pipeline(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("lr: 0.001\nbs: 64\neffective: ${bs} * 2\n")
            cfg = StrataConfig.load(tmp)
            assert cfg["lr"] == 0.001
            assert cfg["bs"] == 64
            assert cfg["effective"] == 128  # 64 * 2
        finally:
            os.unlink(tmp)

    def test_forward_ref_in_file(self):
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".ac")
        try:
            with os.fdopen(fd, "w") as f:
                f.write("a: ${b}\n" "b: ${c}\n" "c: 42\n")
            cfg = StrataConfig.load(tmp)
            assert cfg["a"] == 42
            assert cfg["b"] == 42
        finally:
            os.unlink(tmp)
