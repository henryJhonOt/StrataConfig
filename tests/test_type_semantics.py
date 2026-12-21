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

"""Storage and read semantics of :class:`StrataConfig` across value types.

Two behaviours are pinned here, because both are easy to get subtly wrong:

1. **Type coverage** - which values get rewritten on write and which are
   stored **opaquely**:

   ==========================  ==========================  ==============
   input                       stored as                   container
   ==========================  ==========================  ==============
   ``Mapping`` (any impl)      ``StrataConfig``              new
   ``list``                    ``list`` (wrapped items)    new
   ``tuple`` / namedtuple      same tuple type             new
   anything else               unchanged                   aliased
   ==========================  ==========================  ==============

   A ``Mapping`` means ``collections.abc.Mapping`` - ``dict``,
   ``OrderedDict``, ``defaultdict``, ``MappingProxyType`` and custom
   mapping classes all qualify.

2. **Aliasing** - reads (:meth:`StrataConfig.safe_get`, attribute access)
   hand back the *live* node rather than a copy, so a mutation made
   through any container propagates to the root.  :func:`copy.deepcopy`
   and :meth:`StrataConfig.to_dict` are the ways to detach.
"""

import collections
import collections.abc
import copy
import dataclasses
import types

import pytest

from strata_config import StrataConfig
from strata_config.exceptions import ConfigSerializeError


# ---------------------------------------------------------------------------
# Helper types used across the cases below
# ---------------------------------------------------------------------------


NamedPair = collections.namedtuple("NamedPair", "left right")


class TupleSubclass(tuple):
    """A tuple subclass with no general-purpose constructor."""


class CustomMapping(collections.abc.Mapping):
    """Dict-like but deliberately **not** a ``dict``."""

    def __init__(self, data):
        self._data = dict(data)

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)


class CustomSequence(collections.abc.Sequence):
    """List-like but deliberately **not** a ``list``."""

    def __init__(self, items):
        self._items = list(items)

    def __getitem__(self, index):
        return self._items[index]

    def __len__(self):
        return len(self._items)


class PlainObject(object):
    """An arbitrary class - opaque to the config."""

    def __init__(self, value=1):
        self.value = value


@dataclasses.dataclass
class HyperParams(object):
    lr: float = 0.1
    name: str = "adam"


@dataclasses.dataclass(frozen=True)
class FrozenParams(object):
    """Hashable (so it can live in a ``set``) but not YAML-representable."""

    lr: float = 0.1


# ---------------------------------------------------------------------------
# 1. Mapping values are wrapped, whatever the implementation
# ---------------------------------------------------------------------------


MAPPING_FACTORIES = [
    ("dict", lambda: {"a": 1}),
    ("ordered", lambda: collections.OrderedDict([("a", 1)])),
    ("defaultdict", lambda: collections.defaultdict(int, {"a": 1})),
    ("mappingproxy", lambda: types.MappingProxyType({"a": 1})),
    ("custom", lambda: CustomMapping({"a": 1})),
]


class TestMappingValuesAreWrapped(object):
    """Every ``Mapping`` implementation becomes an ``StrataConfig``."""

    @pytest.mark.parametrize(
        "factory",
        [f for _, f in MAPPING_FACTORIES],
        ids=[name for name, _ in MAPPING_FACTORIES],
    )
    def test_mapping_becomes_strataconfig(self, factory):
        cfg = StrataConfig({"k": factory()})
        assert isinstance(cfg.data["k"], StrataConfig)
        assert cfg.data["k"]["a"] == 1

    @pytest.mark.parametrize(
        "factory",
        [f for _, f in MAPPING_FACTORIES],
        ids=[name for name, _ in MAPPING_FACTORIES],
    )
    def test_mapping_becomes_traversable(self, factory):
        """The wrapped mapping is navigable by dot-path and attribute."""
        cfg = StrataConfig({"k": factory()})
        assert cfg.safe_get("k.a") == 1
        assert cfg.k.a == 1

    @pytest.mark.parametrize(
        "factory",
        [f for _, f in MAPPING_FACTORIES],
        ids=[name for name, _ in MAPPING_FACTORIES],
    )
    def test_mapping_is_converted_not_aliased(self, factory):
        """A new ``StrataConfig`` is built - the source object is not kept."""
        source = factory()
        cfg = StrataConfig({"k": source})
        assert cfg.data["k"] is not source

    def test_mappingproxy_loses_read_onlyness(self):
        """Wrapping normalises a read-only proxy into a mutable node."""
        proxy = types.MappingProxyType({"a": 1})
        cfg = StrataConfig({"k": proxy})
        cfg.safe_set("k.a", 2)
        assert cfg.k.a == 2
        assert proxy["a"] == 1  # the original proxy is untouched

    def test_nested_mapping_is_wrapped_at_every_level(self):
        cfg = StrataConfig({"a": {"b": {"c": {"d": 1}}}})
        assert isinstance(cfg.data["a"], StrataConfig)
        assert isinstance(cfg.data["a"].data["b"], StrataConfig)
        assert isinstance(cfg.data["a"].data["b"].data["c"], StrataConfig)

    def test_init_from_pairs_wraps_values(self):
        """``StrataConfig`` built from an iterable of pairs wraps too."""
        cfg = StrataConfig([("a", {"b": 1})])
        assert isinstance(cfg.data["a"], StrataConfig)
        assert cfg.safe_get("a.b") == 1

    def test_init_from_mapping_subclass_wraps_values(self):
        cfg = StrataConfig(CustomMapping({"a": {"b": 1}}))
        assert isinstance(cfg.data["a"], StrataConfig)
        assert cfg.safe_get("a.b") == 1

    def test_delete_marker_is_stripped_from_wrapped_mapping(self):
        cfg = StrataConfig({"k": {"__delete__": True, "a": 1}})
        assert cfg.k.to_dict() == {"a": 1}


# ---------------------------------------------------------------------------
# 2. Sequence values are rebuilt element-wise
# ---------------------------------------------------------------------------


class TestSequenceValues(object):
    """``list`` and ``tuple`` are copied; their mappings are wrapped."""

    def test_list_is_rebuilt_not_aliased(self):
        source = [1, 2]
        cfg = StrataConfig({"k": source})
        assert isinstance(cfg.data["k"], list)
        assert cfg.data["k"] is not source

    def test_list_elements_that_are_mappings_are_wrapped(self):
        cfg = StrataConfig({"k": [{"a": 1}, [{"b": 2}]]})
        assert isinstance(cfg.data["k"][0], StrataConfig)
        assert isinstance(cfg.data["k"][1][0], StrataConfig)
        assert cfg.data["k"][0].a == 1
        assert cfg.data["k"][1][0].b == 2

    def test_list_of_scalars_keeps_scalar_identity(self):
        marker = PlainObject()
        cfg = StrataConfig({"k": [marker]})
        assert cfg.data["k"][0] is marker

    def test_tuple_is_rebuilt_and_type_preserved(self):
        source = (1, {"a": 1})
        cfg = StrataConfig({"k": source})
        assert isinstance(cfg.data["k"], tuple)
        assert cfg.data["k"] is not source
        assert isinstance(cfg.data["k"][1], StrataConfig)

    def test_namedtuple_keeps_its_type_and_field_names(self):
        cfg = StrataConfig({"k": NamedPair(1, {"a": 1})})
        stored = cfg.data["k"]
        assert isinstance(stored, NamedPair)
        assert stored.left == 1
        assert isinstance(stored.right, StrataConfig)
        assert stored.right.a == 1

    def test_tuple_subclass_is_left_opaque(self):
        """No general constructor exists, so it is stored by reference."""
        source = TupleSubclass(({"a": 1},))
        cfg = StrataConfig({"k": source})
        assert cfg.data["k"] is source
        # Documented consequence: the mapping inside stays unwrapped.
        assert not isinstance(cfg.data["k"][0], StrataConfig)

    def test_custom_sequence_is_left_opaque(self):
        source = CustomSequence([1, {"a": 1}])
        cfg = StrataConfig({"k": source})
        assert cfg.data["k"] is source
        assert not isinstance(cfg.data["k"][1], StrataConfig)

    def test_empty_containers(self):
        cfg = StrataConfig({"l": [], "t": (), "d": {}})
        assert cfg.data["l"] == []
        assert cfg.data["t"] == ()
        assert isinstance(cfg.data["d"], StrataConfig)
        assert cfg.data["d"].to_dict() == {}

    def test_deeply_mixed_container_tree(self):
        cfg = StrataConfig({"k": [({"a": [{"b": ({"c": 1},)}]},)]})
        # list > tuple > dict > list > dict > tuple > dict
        assert isinstance(cfg.data["k"][0], tuple)
        assert isinstance(cfg.data["k"][0][0], StrataConfig)
        node = cfg.data["k"][0][0]
        assert isinstance(node.a[0], StrataConfig)
        assert isinstance(node.a[0].b[0], StrataConfig)
        assert node.a[0].b[0].c == 1


# ---------------------------------------------------------------------------
# 3. Opaque values are stored by reference
# ---------------------------------------------------------------------------


OPAQUE_FACTORIES = [
    ("int", lambda: 42),
    ("float", lambda: 3.5),
    ("bool", lambda: True),
    ("str", lambda: "text"),
    ("none", lambda: None),
    ("bytes", lambda: b"raw"),
    ("set", lambda: {1, 2}),
    ("frozenset", lambda: frozenset([1, 2])),
    ("dataclass", HyperParams),
    ("object", PlainObject),
    ("sequence", lambda: CustomSequence([1])),
]


class TestOpaqueValues(object):
    """Non-container values are never rewritten."""

    @pytest.mark.parametrize(
        "factory",
        [f for _, f in OPAQUE_FACTORIES],
        ids=[name for name, _ in OPAQUE_FACTORIES],
    )
    def test_stored_by_identity(self, factory):
        value = factory()
        cfg = StrataConfig({"k": value})
        assert cfg.data["k"] is value
        assert cfg.safe_get("k") is value


# ---------------------------------------------------------------------------
# 4. Deep nesting - every mapping level is navigable
# ---------------------------------------------------------------------------


def _deep_config():
    return StrataConfig(
        {
            "model": {
                "backbone": [
                    {"name": "stem", "spec": ({"dims": [1, 2]},)},
                    {"name": "block", "spec": ({"dims": [3, 4]},)},
                ],
                "head": {"num_classes": 10},
            }
        }
    )


class TestDeepNesting(object):
    """Multi-level trees stay navigable and correctly typed."""

    def test_every_mapping_level_is_strataconfig(self):
        cfg = _deep_config()
        assert isinstance(cfg.data["model"], StrataConfig)
        assert isinstance(cfg.data["model"].data["backbone"], list)
        assert isinstance(cfg.data["model"].data["backbone"][0], StrataConfig)
        spec = cfg.data["model"].data["backbone"][0].data["spec"]
        assert isinstance(spec, tuple)
        assert isinstance(spec[0], StrataConfig)
        assert isinstance(spec[0].data["dims"], list)

    def test_dot_path_across_container_boundaries(self):
        cfg = _deep_config()
        assert cfg.safe_get("model.head.num_classes") == 10
        assert cfg.safe_get("model.backbone")[1].safe_get("name") == "block"

    def test_attribute_chain_across_container_boundaries(self):
        cfg = _deep_config()
        assert cfg.model.head.num_classes == 10
        assert cfg.model.backbone[1].name == "block"

    def test_nine_level_scalar(self):
        cfg = StrataConfig({"a": {"b": [{"c": ({"d": {"e": [{"f": {"g": 9}}]}},)}]}})
        assert cfg.a.b[0].c[0].d.e[0].f.g == 9

    def test_safe_set_creates_deep_intermediates(self):
        cfg = StrataConfig({})
        cfg.safe_set("a.b.c.d.e", 1)
        assert cfg.a.b.c.d.e == 1


# ---------------------------------------------------------------------------
# 5. Reads are live references
# ---------------------------------------------------------------------------


class TestReadAliasing(object):
    """``safe_get`` hands back the stored node; writes propagate."""

    def test_safe_get_matches_other_access_paths(self):
        cfg = StrataConfig({"a": {"b": 1}})
        assert cfg.safe_get("a") is cfg["a"]
        assert cfg.safe_get("a") is cfg.a
        assert cfg.safe_get("a") is cfg.data["a"]

    def test_repeated_reads_return_the_same_node(self):
        cfg = StrataConfig({"a": {"b": 1}})
        assert cfg.safe_get("a") is cfg.safe_get("a")

    def test_write_through_returned_node_reaches_root(self):
        cfg = StrataConfig({"a": {"b": 1}})
        node = cfg.safe_get("a")
        node.safe_set("c", 2)
        assert cfg.a.c == 2

    def test_nested_path_write_reaches_root(self):
        """The old shallow-copy behaviour stopped this one level down."""
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        cfg.safe_get("a").safe_set("b.c", 99)
        assert cfg.a.b.c == 99

    def test_attribute_write_reaches_root(self):
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        cfg.a.b.c = 99
        assert cfg.data["a"].data["b"].data["c"] == 99

    def test_write_through_list_element_reaches_root(self):
        cfg = StrataConfig({"opts": [{"lr": 0.1}, {"lr": 0.2}]})
        cfg.safe_get("opts")[0].safe_set("lr", 0.9)
        assert cfg.opts[0].lr == 0.9

    def test_write_inside_tuple_reaches_root(self):
        cfg = StrataConfig({"spec": ({"dims": [1]},)})
        cfg.safe_get("spec")[0].safe_set("dims", [7])
        assert cfg.data["spec"][0].data["dims"] == [7]

    def test_delete_through_returned_node_reaches_root(self):
        cfg = StrataConfig({"a": {"b": 1, "c": 2}})
        cfg.safe_get("a").safe_delete("b")
        assert cfg.a.to_dict() == {"c": 2}

    def test_leaf_list_is_shared(self):
        """A list leaf is the stored object - in-place edits stick."""
        cfg = StrataConfig({"tags": ["x"]})
        cfg.safe_get("tags").append("y")
        assert cfg.data["tags"] == ["x", "y"]

    def test_leaf_mapping_is_shared(self):
        cfg = StrataConfig({"m": {"a": 1}})
        cfg.safe_get("m")["b"] = 2
        assert cfg.m.to_dict() == {"a": 1, "b": 2}

    def test_missing_key_returns_default_by_identity(self):
        sentinel = PlainObject()
        cfg = StrataConfig({"a": 1})
        assert cfg.safe_get("nope", default=sentinel) is sentinel
        assert cfg.safe_get("a.b.c", default=sentinel) is sentinel

    def test_apply_overrides_visible_through_earlier_read(self):
        cfg = StrataConfig({"opt": {"lr": 0.1}})
        node = cfg.safe_get("opt")
        cfg.apply_overrides("opt.lr=0.5")
        assert node.lr == 0.5


# ---------------------------------------------------------------------------
# 6. Detaching on purpose
# ---------------------------------------------------------------------------


class TestExplicitIsolation(object):
    """``deepcopy`` and ``to_dict`` are the ways to get an independent copy."""

    def test_deepcopy_detaches_a_subtree(self):
        cfg = StrataConfig({"a": {"b": {"c": 1}}})
        snap = copy.deepcopy(cfg.safe_get("a"))
        snap.safe_set("b.c", 99)
        assert snap.b.c == 99
        assert cfg.a.b.c == 1

    def test_deepcopy_detaches_whole_config(self):
        cfg = StrataConfig({"a": {"b": 1}})
        snap = copy.deepcopy(cfg)
        snap.safe_set("a.b", 99)
        assert cfg.a.b == 1

    def test_to_dict_detaches_mappings(self):
        cfg = StrataConfig({"a": {"b": 1}})
        plain = cfg.to_dict()
        assert isinstance(plain, dict)
        assert not isinstance(plain["a"], StrataConfig)
        plain["a"]["b"] = 99
        assert cfg.a.b == 1

    def test_to_dict_detaches_lists_and_tuples(self):
        cfg = StrataConfig({"l": [{"a": 1}], "t": ({"b": 2},)})
        plain = cfg.to_dict()
        assert type(plain["l"]) is list
        assert type(plain["t"]) is tuple
        assert type(plain["l"][0]) is dict
        assert type(plain["t"][0]) is dict
        plain["l"][0]["a"] = 99
        assert cfg.l[0].a == 1

    def test_to_dict_shares_opaque_values(self):
        """Opaque values cannot be detached by ``to_dict`` - they alias."""
        params = HyperParams()
        cfg = StrataConfig({"p": params})
        assert cfg.to_dict()["p"] is params
        # Mutating through the plain dict reaches the config.
        cfg.to_dict()["p"].lr = 0.9
        assert cfg.p.lr == 0.9

    def test_deepcopy_detaches_opaque_values(self):
        """``deepcopy`` is the one that detaches opaque values too."""
        params = HyperParams()
        cfg = StrataConfig({"p": params})
        snap = copy.deepcopy(cfg)
        snap.p.lr = 0.9
        assert params.lr == 0.1

    def test_dump_then_load_round_trip(self, tmp_path):
        cfg = StrataConfig(
            {
                "model": {"backbone": [{"name": "stem"}]},
                "opt": {"lr": 0.001},
                "nested": {"list": [1, 2], "scalar": "x"},
            }
        )
        out = tmp_path / "out.ac"
        cfg.dump(out)
        reloaded = StrataConfig.load(out)
        assert reloaded.to_dict() == cfg.to_dict()
        assert reloaded.safe_get("opt.lr") == 0.001
        assert reloaded.safe_get("model.backbone")[0].name == "stem"

    def test_tuple_round_trips_as_list(self, tmp_path):
        """YAML has no tuple type - it comes back as a list."""
        cfg = StrataConfig({"t": (1, 2)})
        out = tmp_path / "out.ac"
        cfg.dump(out)
        assert StrataConfig.load(out).safe_get("t") == [1, 2]

    @pytest.mark.parametrize(
        "value, label",
        [
            (HyperParams(), "HyperParams"),
            (PlainObject(), "PlainObject"),
            (CustomSequence([1]), "CustomSequence"),
            (frozenset([1]), "frozenset"),
        ],
        ids=["dataclass", "object", "sequence", "frozenset"],
    )
    def test_dump_names_the_offending_key_path(self, value, label, tmp_path):
        """Opaque types survive in memory but are not YAML-representable."""
        cfg = StrataConfig({"outer": {"k": value}})
        out = tmp_path / "out.ac"
        with pytest.raises(ConfigSerializeError) as excinfo:
            cfg.dump(out)
        message = str(excinfo.value)
        assert "$.outer.k" in message
        assert label in message
        assert not out.exists()  # nothing half-written

    def test_dump_points_at_the_leaf_not_its_container(self, tmp_path):
        cfg = StrataConfig({"lst": [1, 2, HyperParams()]})
        with pytest.raises(ConfigSerializeError) as excinfo:
            cfg.dump(tmp_path / "out.ac")
        assert "$.lst[2]" in str(excinfo.value)

    def test_dump_finds_offenders_inside_a_set(self, tmp_path):
        """A ``set`` is representable; an element inside it may not be."""
        cfg = StrataConfig({"s": {FrozenParams()}})
        with pytest.raises(ConfigSerializeError) as excinfo:
            cfg.dump(tmp_path / "out.ac")
        assert "$.s[*]" in str(excinfo.value)

    def test_dump_safe_mode_false_writes_opaque_values(self, tmp_path):
        cfg = StrataConfig({"p": HyperParams()})
        out = tmp_path / "out.ac"
        cfg.dump(out, safe_mode=False)
        assert "!!python/object" in out.read_text()

    def test_dump_failure_leaves_an_existing_file_untouched(self, tmp_path):
        """Serialization is in-memory first, so a failure is atomic."""
        out = tmp_path / "out.ac"
        out.write_text("previous contents\n")
        cfg = StrataConfig({"k": HyperParams()})
        with pytest.raises(ConfigSerializeError):
            cfg.dump(out)
        assert out.read_text() == "previous contents\n"

    def test_dump_of_plain_data_still_works(self, tmp_path):
        cfg = StrataConfig({"a": {"b": [1, {"c": 2}]}, "t": (3,)})
        out = tmp_path / "out.ac"
        cfg.dump(out)
        assert StrataConfig.load(out).safe_get("a.b")[1].c == 2


# ---------------------------------------------------------------------------
# 8. The merge criterion matches the wrap criterion
# ---------------------------------------------------------------------------


class TestMergeAcceptsAnyMapping(object):
    """``deep_merge`` uses the same ``Mapping`` test as ``_wrap``.

    Before this was aligned, a custom mapping *replaced* the target node
    while an equivalent ``dict`` *merged* into it - the same concept with
    two different definitions.
    """

    def test_custom_mapping_merges_into_an_existing_node(self):
        cfg = StrataConfig({"opt": {"lr": 0.1, "type": "Adam"}})
        cfg.safe_set("opt", CustomMapping({"type": "SGD"}))
        assert cfg.opt.to_dict() == {"lr": 0.1, "type": "SGD"}

    def test_custom_mapping_behaves_like_a_plain_dict(self):
        def merged_with(value):
            cfg = StrataConfig({"opt": {"lr": 0.1, "type": "Adam"}})
            cfg.safe_set("opt", value)
            return cfg.opt.to_dict()

        assert merged_with(CustomMapping({"type": "SGD"})) == merged_with(
            {"type": "SGD"}
        )

    def test_mapping_proxy_merges_too(self):
        cfg = StrataConfig({"opt": {"lr": 0.1, "type": "Adam"}})
        cfg.safe_set("opt", types.MappingProxyType({"type": "SGD"}))
        assert cfg.opt.to_dict() == {"lr": 0.1, "type": "SGD"}

    def test_non_mapping_still_replaces_wholesale(self):
        cfg = StrataConfig({"opt": {"lr": 0.1}})
        cfg.safe_set("opt", [1, 2])
        assert cfg.opt == [1, 2]

    def test_mapping_delete_marker_merges_like_a_dict(self):
        cfg = StrataConfig({"opt": {"lr": 0.1, "type": "Adam"}})
        cfg.safe_set("opt", CustomMapping({"__delete__": True, "t": "x"}))
        assert cfg.opt.to_dict() == {"t": "x"}


# ---------------------------------------------------------------------------
# 7. Cross-checks on the modified contract
# ---------------------------------------------------------------------------


class TestWrapperContract(object):
    """Regression guards for the invariants the refactor relies on."""

    def test_storage_holds_no_unwrapped_mapping(self):
        cfg = StrataConfig(
            {
                "d": {"a": 1},
                "l": [{"b": 2}],
                "t": ({"c": 3},),
                "custom": CustomMapping({"e": 4}),
            }
        )
        assert isinstance(cfg.data["d"], StrataConfig)
        assert isinstance(cfg.data["l"][0], StrataConfig)
        assert isinstance(cfg.data["t"][0], StrataConfig)
        assert isinstance(cfg.data["custom"], StrataConfig)

    def test_write_paths_all_wrap(self):
        """Every documented mutation API keeps the storage invariant."""
        cfg = StrataConfig({})
        cfg["a"] = {"x": 1}
        cfg.safe_set("b", {"x": 1})
        cfg.safe_set("c", {"x": 1}, mode="default")
        cfg.update({"d": {"x": 1}})
        cfg.apply_overrides("e='{x: 1}'")
        for key in ("a", "b", "c", "d", "e"):
            assert isinstance(cfg.data[key], StrataConfig), key

    def test_safe_get_normalises_a_mapping_written_to_data(self):
        """Bypassing the write API is still healed on read."""
        cfg = StrataConfig({"a": 1})
        cfg.data["bypass"] = {"x": 1}  # noqa: deliberately unwrapped
        got = cfg.safe_get("bypass")
        assert isinstance(got, StrataConfig)
        assert got.x == 1

    def test_equality_still_compares_by_content(self):
        cfg = StrataConfig({"a": {"b": 1}})
        assert cfg == {"a": {"b": 1}}
        assert cfg.safe_get("a") == {"b": 1}

    def test_pickle_round_trip_preserves_navigation(self):
        import pickle

        cfg = StrataConfig({"a": {"b": [{"c": 1}]}})
        restored = pickle.loads(pickle.dumps(cfg))
        assert isinstance(restored.safe_get("a"), StrataConfig)
        assert restored.safe_get("a.b")[0].c == 1
