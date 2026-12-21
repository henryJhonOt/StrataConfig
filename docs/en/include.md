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

# !include File Inclusion

> Level L2 reference | Prerequisites: [Quick Start](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) | Examples: [examples.md](examples.md)

## Top-Level Bulk Inclusion: `__base__`

```ac
__base__:
  - !include ./base_optimizer.ac
  - !include ./base_data.ac      # later includes override earlier ones with the same key

optimizer:
  type: SGD                      # write only the fields to change; all other fields are kept
```

> **Override rule**: the later one is **recursively merged** into the earlier one - only same-named child fields are overridden, and fields not mentioned are **all kept**. To delete a field or an entire key, use `__delete__: true` (see the next section). Lists are **replaced whole** on override; there is no per-element merge.

## Single-Key Inclusion

```ac
model: !include ./resnet50.ac     # all contents of resnet50.ac are attached under model
```

Returns the file content's dict directly and stores it under the corresponding key. Later overrides of `model` follow the same recursive merge rules.

### Sub-Key Inclusion

`!include [<path>, <dotted.key.path>]` **extracts only** a sub-structure from the included file:

```ac
backbone: !include [./mobilenetv2_heatmap-pretrain_2.yaml, model.args.backbone]
head:     !include [./mobilenetv2_heatmap-pretrain_2.yaml, model.args.head]
losses:   !include [./mobilenetv2_heatmap-pretrain_2.yaml, losses]
```

The same file can be included at **multiple different locations**, fully expanded each time (a missing subpath -> `ConfigIncludeError`).

## The include and `__delete__` Mechanism

### Recursive Merge (Default)

```ac
# base_optimizer.ac
optimizer:
  type: Adam
  lr: 0.001
  weight_decay: 0.0001
```

```ac
__base__:
  - !include ./base_optimizer.ac

optimizer:
  type: SGD          # change only type; all other fields are kept
```

Result:

```yaml
optimizer:
  type: SGD
  lr: 0.001
  weight_decay: 0.0001
```

### Deletion: `__delete__`

The `__delete__: true` control field (default `false`) deletes content brought in by include; it is automatically stripped after consumption and does not appear in the final configuration.

**case 1 - delete the entire key:**

```ac
optimizer:
  __delete__: true    # delete the entire optimizer included from the include
```

**case 2 - delete first, then write:**

```ac
optimizer:
  __delete__: true    # clear the included optimizer first, then write type
  type: SGD           # -> only {type: SGD} remains in the end
```

**case 3 - nested dict (works at any level):**

```ac
model:
  args:
    __delete__: true       # clear all fields of model.args
    head: {type: NewHead}  # keep only head
```

**case 4 - `__delete__` without an include is simply ignored:**

```ac
optimizer:
  __delete__: true    # no base to delete -> ignored
  type: SGD           # -> {type: SGD} (__delete__ is stripped)
```

**Consumption Timing and Macro Isolation**

`__delete__` belongs to the `__...__` macro family and is consumed at the moment of `__base__` merging / duplicate-key merging; after consumption it is automatically stripped:

- Applies only to included content in this file; it **does not** propagate outward across `!include`
- Even when written in a file with no include (and thus not consumed), it is still **recursively stripped** at the end and never remains in the resulting configuration
- Each dict recognizes only its own `__delete__` field; `__delete__` at nested levels do not affect each other

**Decision Rules**

| `__delete__` value | Behavior |
|-----------------|------|
| missing | recursive merge (keep all base fields) |
| `false` / `no` | same as above; redundant but harmless |
| `true` / `yes` | delete (clear the base node, then merge the remaining fields) |

> Only accepts YAML boolean truth values (`true` / `True` / `yes`); the string `"true"`, numbers, etc. do not trigger deletion.

### list: Whole Replacement (No Per-Element Merge)

Lists are **replaced whole** on override - the override's entire list directly replaces the base list, with no per-element merge.

**case 5 - changing one element in a list requires rewriting the whole list:**

```ac
# in base, transforms has two elements: [Resize, Normalize]
transforms:
  - {type: Resize, size: 512}   # only the size is changed
  - {type: Normalize}           # but Normalize must also be rewritten
```

If you write only `- {type: Resize, size: 512}` (a single element), the result is a list with one element and Normalize is dropped.

**case 6 - delete the whole list:**

```ac
transforms:
  __delete__: true
```

**case 7 - nested dicts in a list are not merged element by element:**

```ac
# base: losses has two elements
losses:
  - {type: SmoothL1, weight: 10}
  - {type: WingLoss, weight: 1.0}

# override writes only one -> the whole list becomes one element, not "change the 1st one"
losses:
  - {type: SmoothL1, weight: 20}
```

**Why no merge by index**: inserting/deleting elements makes indices drift, so the semantics of "change the Nth one" is unpredictable. Whole replacement is simple and predictable.

### Edge Case: Scalar vs `__delete__`

`__delete__` is a dict control field; when it overrides a **scalar**:

```ac
# base: lr: 5
lr: {__delete__: true}              # -> lr is deleted entirely
lr: {__delete__: true, v: 1}        # -> lr becomes {v: 1}
```

### Difference from `safe_delete`

| | `__delete__` | `safe_delete` |
|--|--------------|----------------|
| Scenario | declared in `.ac` files / dict values passed to `safe_set` | runtime Python call |
| Form | control field | method `cfg.safe_delete("a.b.c")` |
| Target | express "do not want the included content here"; delete any key | delete the key at the specified dot-path |
| Nonexistent key | ignored (no-op) | ignored (no-op) |

`__delete__` is **declarative** (express deletion intent while writing config, participating in merge semantics); `safe_delete` is **imperative** (directly delete a path while the program runs).

### Runtime (Python)

`safe_set` has exactly the same semantics as the file layer:

```python
cfg.safe_set("optimizer", {"type": "SGD"})                           # merge, keep other fields
cfg.safe_set("optimizer", {"__delete__": True})                       # delete the whole key
cfg.safe_set("optimizer", {"__delete__": True, "type": "SGD"})        # delete first, then write -> {type: SGD}
```

Executing a **pure** `__delete__` on a nonexistent key is a no-op (no error); when `__delete__` carries fields, those fields are still written.

## Macro Configuration: `__XXX__`

All `__...__`-style keys are **file-level macros**, valid only in the current file:

- When pulled in by `!include`, they **do not** propagate outward (each layer strips them before returning)
- They are **automatically deleted** after final resolution

```ac
__anchors__:
  default_lr: &default_lr 0.001
  adam: &adam
    type: Adam
    lr: *default_lr

optimizer: *adam
backbone_optimizer: *adam
```

## Path Resolution

| Syntax | Meaning |
|------|------|
| `!include base.ac` | relative to the directory containing the current `.ac` file (default) |
| `!include ./base.ac` | same as above - `./` is also relative to the current file's directory |
| `!include /etc/config.ac` | absolute path (global) |

> Any non-absolute path (with or without a `./` prefix) is relative to the directory of the **current configuration file**, independent of cwd.

## `includeoverrides` - Replacing include Targets

`includeoverrides` replaces the target of `!include` **before any file is read**; it does not modify the parse result after inclusion.
It and `preoverrides` are two separate stages:

```text
includeoverrides -> AcParser -> preoverrides -> Resolver -> overrides
```

### Syntax

```text
<target>::<replacement>
<target>::[<file1>, <file2>]
__base__::[<file1>, <file2>]
```

```python
cfg = StrataConfig.load(
    "train.ac",
    includeoverrides="./base.ac::/data/large/base.ac",
)
```

CLI style:

```bash
--includeoverride './base.ac::/data/large/base.ac'
--includeoverride './base.ac::[/data/a.ac, /data/b.ac]'
--includeoverride '__base__::[/data/base_large.ac, /data/base_common.ac]'
```

### Semantics

| Syntax | Result |
|------|------|
| `A::B` | the original `A` is no longer read; `B` is used instead |
| `A::[B, C]` | the original `A` is discarded; `B` / `C` are deep merged in order |
| `__base__::[B, C]` | the root file's `__base__` list is replaced whole; all original entries are discarded |

- The result of `A::[B, C]` is still a single dict, because `!include` has merge semantics.
- `__base__` only applies to the **root file**; a nested file's own `__base__` is unaffected.
- A list replacement cannot be combined with the subpath of `!include [file, sub.path]`; doing so raises `ConfigParseError`.

### Relative Paths

The resolution rules for replacement are exactly the same as for a normal `!include`:

| Syntax | Base |
|------|------|
| `A::./b.ac` | the directory of the file containing that `!include` |
| `A::/abs/b.ac` | absolute path |
| `__base__::[./a.ac, b.ac]` | the root configuration file's directory |

In a nested include, the replacement is relative to the file it appears in, not the main file.

`target` is matched by the original include text or by a normalized relative path (`./base.ac` and `base.ac` are equivalent); it is not resolved against cwd.

### Errors and Warnings

| Scenario | Behavior |
|------|------|
| replacement file does not exist | `ConfigIncludeError`, with the original target, replacement, and resolved path |
| malformed entry / empty target / empty replacement | `ConfigParseError` |
| list is empty or contains a non-string | `ConfigParseError` |
| list replacement + subpath | `ConfigParseError` |
| entry matches no include / root `__base__` | `ConfigWarning`, does not abort |
| same target appears multiple times | the later entry overrides the earlier one |

### Difference from `preoverrides`

- `includeoverrides`: swaps files; affects include expansion itself.
- `preoverrides`: changes values after include expansion and before resolve; derived values are recomputed.
- `overrides`: changes final values after resolve; derived values stay unchanged.

For example:

```ac
# main.ac
__base__:
  - !include ./base.ac
```

```python
# swap files
StrataConfig.load("main.ac", includeoverrides="./base.ac::./alt.ac")

# swap files, then change one value
StrataConfig.load(
    "main.ac",
    includeoverrides="./base.ac::./alt.ac",
    preoverrides="x=3",
)
```

## Depth Limit

Default maximum include depth: **6**; exceeding it -> `ConfigIncludeError`. To customize:

```python
StrataConfig.load("config.ac", max_depth=10)
```

## Cycle Detection

The same file repeated in the **current include chain** (nested recursion) -> a true cycle -> `ConfigIncludeError`:

```ac
# a.ac
b: !include ./b.ac
# b.ac
a: !include ./a.ac    # -> ConfigIncludeError: Circular !include
```

A **non-nested** repeated include (the same file attached to multiple different keys, as in the sub-key example above) is fully expanded every time; it is not deduplicated and does not error.
