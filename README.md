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

# Strata

A configuration framework built on YAML 1.1. Plain YAML works unchanged as the default and fallback behavior; on top of it, Strata adds variable references, numeric expressions, environment variables, file includes, ternary selection, and two-phase CLI overrides for writing complex configurations quickly. File extension: `.ac`.

Chinese documentation: [docs/zh_cn](docs/zh_cn/quickstart.md).

## 5-Minute Quick Start

```bash
pip install -e .
```

```ac
# hello.ac
lr: 0.001
epochs: 100
batch_size: 64
large: true

T_max: ${epochs} * 2
model: !if resnet101 if ${large} else resnet50
```

```python
from strata_config import StrataConfig

cfg = StrataConfig.load("hello.ac")
cfg.T_max                    # -> 200
cfg.model                    # -> "resnet101"
cfg.safe_get("lr")           # -> 0.001

cfg = StrataConfig.load("hello.ac", preoverrides="epochs=800")
cfg.T_max                    # -> 1600
```

- `${}` references are resolved once at `load()` time.
- `!if` is a value-level ternary; only the selected branch is evaluated.
- `preoverrides` changes inputs and recomputes derived values; `overrides` changes final values without recomputation.

For a fuller introduction see [Quick Start](docs/en/quickstart.md).

## Learning Path

Ordered as "get it running first, then everyday usage, then edge cases":

| Order | Document | Answers |
|------|------|----------|
| 1 | [Quick Start](docs/en/quickstart.md) | How to install, write your first config, read and override values |
| 2 | [Basics](docs/en/basics.md) | Everyday 80%: values, keys, `${}`, templates, simple expressions, simple ternaries, include, CLI |
| 3 | [Advanced](docs/en/advanced.md) | Full expressions/functions, advanced ternary forms, include edge cases, two-phase overrides, dump, diagnostics |
| 4 | [Semantics Model](docs/en/semantics.md) | Why it is designed this way, data flow, four semantic axes |
| 5 | [Examples](docs/en/examples.md) | All valid/invalid examples, in three tiers by commonality |
| 6 | [Errors and Diagnostics](docs/en/errors.md) | Error/warning classification, message fields, troubleshooting order |

Reference pages, look up as needed:

| Document | Content |
|------|------|
| [Syntax](docs/en/syntax.md) | Full reference for `${}` / expressions / `!if` / `select` / tags |
| [include](docs/en/include.md) | `!include` / `__base__` / merging / `__delete__` |
| [CLI](docs/en/cli.md) | preoverrides / overrides format and semantics |
| [Core API](docs/en/core-api.md) | Signatures of load / read / write / export |
| [Constraints](docs/en/constraints.md) | YAML 1.1 baseline, key prohibitions, type and ternary boundaries |
| [Maintenance Guide](docs/en/maintenance.md) | Design patterns, modules, extension points |

## Feature Overview

| Capability | Syntax | Result |
|------|------|------|
| Reference | `${lr}` / `${a.b.c}` / `${k:-default}` | Original value, type preserved |
| List indexing | `${sizes[0]}` / `${sizes[-1]}` / `${matrix[1][0]}` | Element value |
| Environment variable | `$ENV{HOME}` | String |
| Template | `output/${name}_v2` / `"Hello ${a}"` | String |
| Numeric expression | `${a} + ${b} * 2` / `!expr 2 + 3` | Number |
| Function | `min` / `max` / `abs` / `round` / `floor` / `ceil` | Number |
| Ternary | `!if 256 if ${large} else 64` | Value of the selected branch |
| Functional selection | `select(cond, then, else)` | Value of the selected branch |
| Branch expression | `expr(2 + 3)` / `text(${a} + ${b})` | Number / string |
| File include | `!include ./base.ac` / `!include [file, sub.path]` | Merged value |
| include replacement | `includeoverrides="./base.ac::./alt.ac"` | Replace file before parse |
| Merge/delete | recursive merge / `__delete__: true` | Override child fields / delete key |
| CLI override | `preoverrides` / `overrides` | Write before / after evaluation |
| Diagnostics | `ConfigTypeError` / `ConfigWarning` | Type error / non-fatal warning |

## Core Constraints

- **YAML 1.1 baseline**: `yes` / `on` / `off` are bool; `010` is octal `8`; `1_000` is `1000`;
  `1:30` is `90`; `1e3` / `08` are strings; `2016-10-16` is date.
  `%YAML 1.2` does not change the semantics. For the full table see [Constraints](docs/en/constraints.md#yaml-version-baseline-and-types).
- **Keys must ultimately be strings**: non-strings (`true: x`, `12: x`, `~: x`, `2016-10-16: x`) are rejected;
  a string must not be purely numeric (including `"12"`), must not contain `${` / `$ENV{`, must not carry an `!if` tag,
  and must not contain `[` / `]`. `.` is allowed, but access it with the list form `safe_get(["a.b"])`.
- **List indexing**: `${sizes[0]}` / `${sizes[-1]}` provide read-only access to list / tuple; `.0` and slicing are not supported,
  and `safe_get` / write paths do not support indexing either.
- **Expressions are numeric only**: non-numeric operands raise `ConfigExpressionError`; `2 + 3` without an atom is a string.
- **Ternary**: the condition is a bool; `int` / `float` are both `number`; only the selected branch is evaluated;
  non-bool operands to `and` / `or` emit `ConfigWarning`.
- **One-time resolution**: all `${}` are resolved during `load()`; changing a key afterwards does not recompute derived values.
- **Live nodes**: `safe_get` / attribute access returns the object itself in the tree without copying; for a copy use
  `copy.deepcopy` or `to_dict()`.
- **Currently not supported**: container comparison / containers as cond / `len` / `has`; branch-level `!expr` / `!text`
  prefixes; `if(...)` function. These leave extension points in the parser and type layer.

## Installation

```bash
# From a local clone (editable development install)
pip install -e .

# From GitHub, tracking the release branch
pip install git+https://github.com/henryJhonOt/StrataConfig.git@release

# Optional: install a specific tag (check the repository tags first)
pip install git+https://github.com/henryJhonOt/StrataConfig.git@<tag>
```

| Dependency | Version |
|------|------|
| `PyYAML` | >= 5.1 |
| `typing_extensions` | >= 3.7.4 |

Python 3.10-3.13. Type annotations use inline PEP 484 syntax, from `typing` + `typing_extensions`.

## Development

```bash
PYTHONPATH=src python -m pytest -q
```

- Test corpus is in `tests/samples/`.
- Doc examples are loaded and verified directly by `tests/test_docs_examples.py`.
- Code formatting: Black (`line-length = 88`), config in `pyproject.toml`.
- For environment, installation, and testing see [Development and Testing](docs/en/development.md).
