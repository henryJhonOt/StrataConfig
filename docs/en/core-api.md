<!--
Copyright 2026 HenryJhon

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
-->

# Core API

> Tier L2 Reference | Prerequisites: [Quickstart](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) | Examples: [examples.md](examples.md)

## Loading configuration

```python
from strata_config import StrataConfig

cfg = StrataConfig.load("config.ac")               # default max_depth=6
cfg = StrataConfig.load("config.ac", max_depth=10)  # custom depth
cfg = StrataConfig({"lr": 0.001})                   # construct from dict
```

`load()` internally executes in order:
**includeoverrides** -> **parse** -> **preoverrides** -> **resolve** -> wrap as `StrataConfig` -> **overrides**.

```python
# Three override stages (keyword arguments, can be used together)
cfg = StrataConfig.load(
    "config.ac",
    includeoverrides="./base.ac::./alt.ac",  # replace include files before parse
    preoverrides="epochs=800",               # write before resolve; derived values recomputed
    overrides="T_max=750",                   # write after resolve; final value
)
```

- `includeoverrides`: replace `!include` targets before reading any file; syntax `target::replacement` / `target::[file1, file2]`.
- Values of `preoverrides` are read as source text (`${}` / `$ENV{}` / `$$` / `!expr` / `!text` / quotes all take effect);
- Values of `overrides` are read as final YAML and not evaluated; equivalent to calling `apply_overrides` after `load()`.

See [CLI Override](cli.md) and [include](include.md) for details.

### Exceptions and error codes

All exceptions inherit `StrataConfigError`. Each exception class has a stable `code` (`ConfigErrorCode` enum),
and instances may also carry `origin` (the override string that triggered the error):

```python
from strata_config import StrataConfigError, ConfigErrorCode

try:
    StrataConfig.load("bad.ac", preoverrides="epochs=abc")
except StrataConfigError as exc:
    exc.code        # ConfigErrorCode.EXPRESSION
    exc.origin      # "epochs=abc"
```

| Exception | `code` |
|------|--------|
| `StrataConfigError` | `ERROR` |
| `ConfigParseError` | `PARSE` |
| `ConfigIncludeError` | `INCLUDE` |
| `ConfigCircularRefError` | `CIRCULAR_REF` |
| `ConfigKeyError` | `KEY` |
| `ConfigExpressionError` | `EXPRESSION` |
| `ConfigTypeError` | `TYPE` |
| `ConfigSerializeError` | `SERIALIZE` |

`ConfigTypeError` is a subclass of `ConfigExpressionError`. Instances may also carry `path`, `stage`,
`source_text`, `expected`, `actual`; see [Errors and Diagnostics](errors.md) for details.

`ConfigErrorCode` is a `str` enum, so `exc.code == "key"` is also true; for machine-readable categorization just compare `code`,
no need to parse message text.

### Warnings

Non-bool operands of `and` / `or` emit `ConfigWarning` (not an exception):

```python
import warnings
from strata_config import StrataConfig, ConfigWarning

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    cfg = StrataConfig.load("config.ac")

# Promote to an exception
warnings.simplefilter("error", ConfigWarning)
```

### select

`strata_config.select(cond, then, else)` is a public **eager** helper for programmatic selection:

```python
from strata_config import select

select(True, 1, 2)    # -> 1
select(False, 1, 2)   # -> 2
select(1, 1, 2)       # -> ConfigTypeError
```

Python evaluates arguments first, so it is not lazy like `!if`; for conditional selection in configuration use `!if` /
`select(...)` syntax. `if` is not a public function.

---

## safe_get - Read configuration

```python
cfg.safe_get("optimizer.lr")                   # -> 0.001
cfg.safe_get(["model", "v2.backbone", "depth"]) # list path
cfg.safe_get("missing.key", default=42)         # -> 42
```

**Parameters**: `keys: str | List[str]`, `default: Any = None`.

**Path separator**: In string form `.` is the separator, `"a.b.c"` is equivalent to `["a", "b", "c"]`. If a key itself contains `.` (e.g. `model.v2`), you must use the list form `safe_get(["model.v2"])`; otherwise it is split into `["model", "v2"]`.

> `safe_get` does not support list indexing; `safe_get("sizes[0]")` treats `sizes[0]` as a single key.
> List indexing only works in `${sizes[0]}` paths in `.ac` files.

### Recursive wrapping

If the value returned by `safe_get` is a **mapping**, the returned value is a `StrataConfig` and supports chaining. Here mapping means any `collections.abc.Mapping` implementation - `dict`, `OrderedDict`, `defaultdict`, `MappingProxyType`, and custom Mapping classes:

```python
cfg = StrataConfig({"model": {"backbone": {"type": "MobileNetV2"}}})

# Chained access
cfg.safe_get("model").safe_get("backbone").safe_get("type")  # -> "MobileNetV2"

# Equivalent in one step
cfg.safe_get("model.backbone.type")                          # -> "MobileNetV2"
```

| Value type | Return type |
|--------|---------|
| `Mapping` (any implementation) | `StrataConfig` (can keep chaining) |
| `list` / `tuple` / `int` / `float` / `str` / `bool` / `None` / other | Original type |

### The return value is a live node, not a copy

**`safe_get` returns the very object stored in the tree, without making any copy.** Writing through the returned value mutates the original configuration directly:

```python
cfg = StrataConfig({"optimizer": {"lr": 0.001, "momentum": 0.9}})

cfg.safe_get("optimizer").safe_set("lr", 0.01)
cfg.optimizer.lr        # -> 0.01   (top-level write propagates to root)

cfg.safe_get("optimizer").safe_set("momentum", 0.8)
cfg.optimizer.momentum  # -> 0.8    (writes at any depth also propagate)

cfg.optimizer is cfg.safe_get("optimizer")   # -> True
```

This design has two benefits: every read is **O(1)** (no per-read copy overhead), and its semantics match attribute access `cfg.optimizer` exactly - both paths get the same object.

**Request an independent copy explicitly when you need one:**

```python
import copy

snap = copy.deepcopy(cfg.safe_get("optimizer"))   # fully independent
plain = cfg.to_dict()                             # plain dict tree
```

> **Boundary of `to_dict()`**: it only unwraps mapping / `list` / `tuple`; for **opaque types** (dataclass, custom classes, `set`, etc.) it shares them as-is - modifying those objects still affects the configuration. Use `copy.deepcopy` to isolate them as well.

> **Meaning of "safe"**: it refers to **missing-key** semantics (consistent with `dict.get`: a missing path returns `default` instead of raising), not copy protection.

---

## safe_set - Write configuration

```python
cfg.safe_set("optimizer.lr", 0.01)                    # override (default)
cfg.safe_set("optimizer.lr", 0.01, mode="override")   # same as above, explicit
cfg.safe_set("training.seed", 42, mode="default")      # write only when key is missing
```

**Parameters**: `keys: str | List[str]`, `value: Any`, `mode: Literal["override", "default"] = "override"`.

Intermediate dicts are created automatically: in `cfg.safe_set("new.section.key", "val")`, if `new` and `section` do not exist, they are created automatically.

### override mode: recursive merge + `__delete__`

Assigning to a **dict** performs a **recursive merge** - only same-named subfields are overwritten, the rest are kept:

```python
cfg = StrataConfig({"optimizer": {"type": "Adam", "lr": 0.001, "weight_decay": 0.0001}})

cfg.safe_set("optimizer", {"type": "SGD"})
# -> optimizer = {type: SGD, lr: 0.001, weight_decay: 0.0001}  (lr/weight_decay kept)
```

`__delete__: True` controls field deletion:

```python
cfg.safe_set("optimizer", {"__delete__": True})                # -> optimizer disappears entirely
cfg.safe_set("optimizer", {"__delete__": True, "type": "SGD"})  # -> optimizer = {type: SGD}
```

Assigning to a **single-field path** (`"optimizer.lr"`) writes only that field and does not affect sibling fields:

```python
cfg.safe_set("optimizer.lr", 0.01)
# -> only lr changes; type / weight_decay are unaffected
```

> A **pure** `__delete__` on a nonexistent key is a no-op (no error); when `__delete__` carries fields, the fields are still written. This is exactly consistent with file-level (`!include` / `__base__`) semantics.

### default mode: write only when missing

```python
cfg.safe_set("training.seed", 42, mode="default")   # already exists -> keep original value
```

---

## safe_delete - Delete configuration

```python
cfg.safe_delete("optimizer.lr")              # delete a nested key
cfg.safe_delete(["a", "b", "c"])             # list form
cfg.safe_delete("missing.key")               # does not exist -> no-op
```

**Parameters**: `keys: str | List[str]`. Deletes the key the path points to. If an intermediate path or the final key does not exist, it is silently ignored.

### Compared with `__delete__`

| | `safe_delete` | `__delete__` |
|--|--------------|--------------|
| Invocation | Runtime method | `.ac` file field / `safe_set` dict value |
| Deletion target | Specified dot-path | dict node participating in the merge |
| Typical scenario | Deleting a key while the program runs | Expressing "do not want included content" when writing configuration |
| Failure semantics | Path does not exist -> no-op | key does not exist -> no-op |

The two are complementary: `safe_delete` is imperative runtime deletion, while `__delete__` is a declarative merge-control field.

---

## Attribute-style access

`StrataConfig` supports `cfg.key1.key2` attribute-style access as shorthand for `cfg["key1"]["key2"]`:

```python
cfg = StrataConfig({"optimizer": {"lr": 0.001, "type": "Adam"}})

cfg.optimizer.lr       # -> 0.001
cfg.optimizer.type     # -> "Adam"
cfg.optimizer          # -> StrataConfig({"lr": 0.001, "type": "Adam"})
```

**`_` prefix rule**: Attribute names starting with `_` are treated as **internal attributes** and are not proxied to configuration data:

```python
cfg._custom = 42       # sets an instance attribute, does not enter self.data
cfg._custom            # -> 42 (instance attribute)
cfg["_custom"]         # -> KeyError (not in self.data)
```

**`data` attribute**: `cfg.data` always points to the underlying storage of `UserDict` and is never proxied to key `"data"`.

**Method protection**: existing class methods (`load`, `safe_get`, `safe_set`, etc.) are read-only; assigning to them raises `AttributeError`.

**Assignment**: `cfg.key = value` is equivalent to `cfg["key"] = value`; mapping values are automatically wrapped as `StrataConfig`.

---

## Write-time wrapping

All write paths automatically wrap recursively, so unwrapped mappings never appear in `self.data`:

```python
cfg = StrataConfig({})
cfg["opt"] = {"lr": 0.001}          # auto-wrapped: StrataConfig({"lr": 0.001})
cfg.safe_set("a.b.c", {"d": 1})     # automatically wraps intermediate and leaf nodes
cfg.opt.lr                           # -> 0.001 (chained attribute access)
```

Affected paths: `__setitem__`, `update()`, `__init__`, `safe_set`, `apply_overrides`, `_merge_*`.

`_wrap()` is the single entry point shared by all write paths, dispatching by value type:

| Input | Stored as | Container |
|------|--------|------|
| `Mapping` (`dict` / `OrderedDict` / `defaultdict` / `MappingProxyType` / custom Mapping) | `StrataConfig` | New |
| `list` | `list` (elements recursively wrapped) | New |
| `tuple` / namedtuple | Original tuple type (elements recursively wrapped) | New |
| Other (number, `str`, `set`, `bytes`, dataclass, custom class, custom Sequence container) | As-is | **Shared by reference** |

> **Opaque types**: the last category is **stored by reference and never rewritten**. Therefore `to_dict()` shares rather than copies them, and `dump()` is only usable when YAML can represent the type (`dataclass`, custom classes, `frozenset`, etc. raise `ConfigSerializeError`, whose message points out which key path; `dump(safe_mode=False)` can write arbitrary objects at the cost of emitting `!!python/object` tags).

---

## Serialization and persistence

### to_dict

```python
cfg.to_dict()  # -> plain dict, recursively unwraps all StrataConfig
```

### dump

```python
cfg.dump("output.ac")                              # safe_dump (default)
cfg.dump("output.yaml", safe_mode=False)           # yaml.dump (supports arbitrary objects)
cfg.dump("output.ac", default_flow_style=True)     # passes yaml arguments through
```

**Parameters**: `path: str | Path`, `safe_mode: bool = True`, `**kwargs` are forwarded to the yaml dump function (with `default_flow_style=False`, `allow_unicode=True` injected by default).

**Failure is atomic**: serialization completes in memory first and only writes the file after success - an error never leaves a half-written file on disk.

**Type fidelity, not spelling fidelity**: `dump()` guarantees Python types and values match the loaded result, but **does not guarantee** preserving the source file's
literal spelling. For example `yes` / `on` / `TRUE` are all written as `true`, `010` as `8`, `0x10` as `16`,
`1_000` as `1000`, `1:30` as `90`, `~` as `null`, `"hello"` as `hello`;
the string `"12"` is still written as `'12'`, and the strings `"08"` / `"1e3"` are written as `08` / `1e3`.
Comments, blank lines, the original spelling of anchors and aliases, and quote styles are not preserved either.

By default PyYAML's `sort_keys=True` is kept, so keys are written in alphabetical order; pass
`sort_keys=False` to keep insertion order:

```python
cfg.dump("output.ac", sort_keys=False)
```

For the complete type and spelling comparison table see [Constraints - YAML Version Baseline and Types](constraints.md#yaml-version-baseline-and-types).

**Unserializable values**: under `safe_mode=True`, if the configuration contains values YAML cannot represent (dataclass, custom classes, `frozenset`, custom Sequence ...), `ConfigSerializeError` is raised, and the message includes the offending key path:

```
Cannot serialize to YAML: 1 value(s) in the config have no safe
representation [$.outer.k (HyperParams)].  Pass safe_mode=False to
write arbitrary Python objects, or replace them with plain data first.
```

Using `safe_mode=False` can write arbitrary Python objects, at the cost of emitting `!!python/object` tags in the file (loading such files requires `unsafe_load`; do not read untrusted sources).

### deepcopy

```python
import copy
cfg2 = copy.deepcopy(cfg)   # fully independent copy; modifications do not affect each other
```

### Equality comparison

```python
cfg == {"a": 1}             # -> True (content comparison, dict-compatible)
```

---

## apply_overrides - CLI command-line overrides

```python
cfg.apply_overrides("optimizer.lr=0.001  training.epochs=200  name='Henry Jhon'")

# Equivalent: pass overrides directly at load time
cfg = StrataConfig.load("config.ac", overrides="optimizer.lr=0.001  training.epochs=200")
```

The format is **space-separated** `key=value` pairs. See [CLI Override](cli.md).

dict / list values are parsed as YAML and then go through `safe_set(mode="override")`, so they also perform a **recursive merge**:

```python
cfg = StrataConfig({"opt": {"a": 1, "b": 2}})
cfg.apply_overrides("opt='{a: 9}'")
# -> opt = {a: 9, b: 2}   (b kept)
```

Value parsing happens after resolve, so `${}` / `$ENV{}` / expressions are **not** re-evaluated; when you need derived values to change as well;
write via `preoverrides` in `load()`.

Every segment of the path is validated: empty segments (`a..b`), `__XXX__` macro segments, and invalid keys (pure numbers, etc.) all raise
`ConfigParseError`, with `origin` on the exception set to the whole override string.

Returns `self`, supporting chaining.

---

## Bypass API: use `self.data` directly

`StrataConfig` inherits `UserDict`, and data is stored in `self.data`:

```python
import json, pickle

json.dumps(cfg.data)       # JSON serialization
dict(cfg)                   # convert to plain dict
pickle.dumps(cfg)           # pickle serialization (after unpickling, recursive safe_get still works)
```

> **Use the API for writes, not `self.data`.** Writing `cfg.data["k"] = {...}` directly bypasses write-time wrapping and stores an unwrapped `dict`,
> so read paths return inconsistent types: `cfg.k` and `cfg["k"]` get a plain `dict`; only `safe_get("k")` wraps on the fly and returns `StrataConfig`
> (`safe_get` is the only read path that does this, and it does not write back to storage). Use `cfg["k"] = ...` or `safe_set` to guarantee type consistency.
