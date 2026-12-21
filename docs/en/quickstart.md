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

# Quick Start

> Level L1 Getting Started | Next: [Basics](basics.md) | Examples: [examples.md](examples.md) | Rules: [syntax.md](syntax.md)

This page does just one thing: get you up and running with an `.ac` config in 5 minutes. Concepts and edge cases come later.

## 1. Installation

```bash
# From a local clone (editable development install)
pip install -e .

# From GitHub, tracking the release branch
pip install git+https://github.com/henryJhonOt/StrataConfig.git@release

# Optional: install a specific tag (check the repository tags first)
pip install git+https://github.com/henryJhonOt/StrataConfig.git@<tag>
```

Dependencies: `PyYAML >= 5.1`, `typing_extensions >= 3.7.4`.

## 2. Your first config

Create `hello.ac`:

```ac
lr: 0.001
epochs: 100
batch_size: 64
large: true

T_max: ${epochs} * 2
model: !if resnet101 if ${large} else resnet50
```

It does three things:

- `T_max` references `epochs` and evaluates to `200` on load.
- `model` is a ternary: `large` is true, so it picks `resnet101`.
- References can appear before their definitions; they are evaluated together on load.

## 3. Loading and reading

```python
from strata_config import StrataConfig

cfg = StrataConfig.load("hello.ac")

cfg.safe_get("T_max")        # -> 200
cfg.safe_get("model")        # -> "resnet101"
cfg.epochs                   # -> 100, attribute-style access
cfg.safe_get("missing", 42)  # -> 42
```

The string form of `safe_get` uses `.` to separate path segments:

```python
cfg.safe_get("optimizer.lr")
```

If the key itself contains `.`, use the list form:

```python
cfg.safe_get(["model.v2"])
```

## 4. Your first override

CLI overrides have two phases:

```python
# Written before resolve: derived values are recomputed
cfg = StrataConfig.load("hello.ac", preoverrides="epochs=800")
cfg.T_max                    # -> 1600

# Written after resolve: derived values stay unchanged
cfg = StrataConfig.load("hello.ac", overrides="T_max=750")
cfg.T_max                    # -> 750
```

Simple rule:

- `preoverrides`: change the inputs; expressions are recomputed.
- `overrides` / `apply_overrides`: change the final values; nothing is recomputed.

## 5. Your first ternary

```ac
batch_size: !if 256 if ${large} else 64
model: !if select(${large}, "resnet101", "resnet50")
```

- `!if` is a value-level tag; write it once per value.
- The condition must be a bool.
- Only the selected branch is evaluated.
- The function form is `select(cond, then, else)`; there is no `if(...)` function.
- Use `expr(...)` for an expression branch and `text(...)` to force text.

## 6. The three most common pitfalls

### 6.1 YAML 1.1 booleans

```ac
a: yes      # -> True
b: "yes"    # -> "yes"
c: 010      # -> 8 (octal)
d: 08       # -> "08" (string)
```

If you want text, quote it. For the full table see [Constraints](constraints.md#yaml-version-baseline-and-types).

### 6.2 Keys cannot be purely numeric

```ac
12: five        # ConfigParseError
"12": five      # ConfigParseError as well
n12: five       # Valid
```

Reason: `${12}` is a numeric literal atom, not a lookup. See [Constraints](constraints.md) for details.

### 6.3 `2 + 3` is a string

```ac
x: 2 + 3            # -> "2 + 3"
y: !expr 2 + 3      # -> 5
z: ${2} + ${3}      # -> 5
```

AC's rule is: an expression without an atom is not computed automatically. To compute it, explicitly write `!expr` or add atoms.

## 7. Next steps

| Want to know | Read |
|--------|----|
| 80% of everyday syntax | [Basics](basics.md) |
| Full expressions / ternaries / overrides / diagnostics | [Advanced](advanced.md) |
| All valid and invalid examples | [examples.md](examples.md) |
| Syntax details | [syntax.md](syntax.md) |
| Errors and warnings | [errors.md](errors.md) |
