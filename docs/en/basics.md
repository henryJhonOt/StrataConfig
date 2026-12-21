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

# Basics

> Level L2 Basics | Previous: [Quick Start](quickstart.md) | Next: [Advanced](advanced.md)

This page covers the 80% of everyday usage: values, keys, references, templates, simple expressions, simple ternaries, include, and CLI.
For full edge cases and advanced features see [Advanced](advanced.md) and [Syntax Reference](syntax.md).

## 1. Mental model

```text
parse -> preoverrides -> resolve -> StrataConfig -> overrides
```

- **parse**: read the file, expand `!include`, merge duplicate keys, strip `__XXX__` macros.
- **preoverrides**: write CLI values before evaluation; derived values are recomputed.
- **resolve**: expand `${}`, `$ENV{}`, expressions, and `!if` once.
- **overrides**: write final values after evaluation; no further evaluation.

All `${}` are resolved during `load()`. Changing a key afterwards will not re-evaluate expressions that depend on it.

## 2. Values

Literal types are determined by YAML 1.1, and AC does not reinterpret them:

| Syntax | Result |
|------|------|
| `true` / `yes` / `on` | bool `True` |
| `false` / `no` / `off` | bool `False` |
| `~` / `null` | `None` |
| `42` / `-3` / `+3` | int |
| `010` / `0x10` / `0b101` / `1_000` / `1:30` | int (`8` / `16` / `5` / `1000` / `90`) |
| `0.5` / `1.0e-5` / `.inf` / `.nan` | float |
| `08` / `0o10` / `1e3` / `1e-5` | str |
| `2016-10-16` | date |
| `2 + 3` / `min(1, 2)` / `v1.4.4` | str |

For the full table see [Constraints](constraints.md#yaml-version-baseline-and-types).

## 3. Keys

A key's type is first determined by YAML, then its text is validated by AC:

1. It must be a string.
2. It must not be purely numeric.
3. It must not contain `${` / `$ENV{`.
4. It must not have an `!if` tag.

| Valid | Invalid |
|------|------|
| `name`, `n5`, `中文键` | `12` (int), `"12"` (numeric text) |
| `"true"`, `"null"`, `"2016-10-16"` | `true`, `null`, `2016-10-16` |
| `08`, `y`, `nan`, `"1:30"`, `"010"` | `010`, `0x10`, `1:30`, `1e3` |
| `a.b` (access via `safe_get(["a.b"])`) | `${a}`, `x$ENV{H}` |

For the full rules see [Constraints](constraints.md).

## 4. References `${}`

```ac
lr: 0.001
name: resnet50
model:
  args:
    dim: 64

alias: ${lr}                 # 0.001, type preserved
nested: ${model.args.dim}    # 64
fallback: ${nope:-5}         # 5 (int)
empty: ${nope:-}             # None
env: $ENV{HOME}              # environment variable, string
```

- `${key}`: fetch a value, preserving its type.
- `${a.b.c}`: a dotted path starting from the root, i.e. an absolute path.
- `${key:-default}`: use the default when missing; the default is parsed as a YAML value with its type.
- `$ENV{NAME}`: fetch an environment variable; there is no default-value syntax, and a missing variable raises `ConfigKeyError`.
- `list` / `tuple` elements can be accessed with `${list[0]}` / `${list[-1]}`; you must write `[0]`, not `.0`.
- Forward references are supported; circular references raise `ConfigCircularRefError`.

## 5. Templates and quoting

```ac
name: resnet
a: 10
b: 20

path: output/${name}_v2        # "output/resnet_v2"
msg: "Hello ${a} ${b}"         # "Hello 10 20"
sum_text: !text ${a} + ${b}    # "10 + 20"
show: $${name}                 # "${name}" ($$ is the only escape)
```

Key points:

- Quoting does **not** block `${}` expansion; it only declares "this is text."
- Quotes disable the expression channel: `"${a} + ${b}"` is the template `"10 + 20"`.
- When the whole string is a single atom, quotes do not stop it being a reference: `"${a}"` is still the int `10`.
- `2 + 3` without an atom is a string; to compute it, write `!expr 2 + 3` or `${2} + ${3}`.

## 6. Simple expressions

```ac
total: ${a} + ${b} * 2
steps: ${epochs} // ${per_epoch}
mod: ${n} % ${k}
power: ${2} ** ${10}
half: !expr 2 + 3
best: min(${warmup}, ${base})
```

- Operators: `+ - * / // % **` and unary `+ -`, with the same precedence as Python.
- Functions: `min` / `max` / `abs` / `round` / `floor` / `ceil`.
- **Numeric only**: non-numeric operands raise `ConfigExpressionError` and do not fall back to text.
- The absolute value of the `**` exponent is capped at `10000`; division by zero / modulo by zero / complex results raise errors.
- `!expr` forces the expression channel; a plain value is computed automatically only if it contains an atom and fully matches an expression.

For the full grammar and function table see [Syntax](syntax.md) and [Advanced](advanced.md#1-expressions-and-functions).

## 7. Simple ternary `!if`

```ac
large: true
batch: !if 256 if ${large} else 64
model: !if QATModel if ${key.params}==qat else FP32Model
workers: !if 16 if ${epochs} > 200 else 8
```

- One `!if` per value; nesting is allowed inside.
- The condition is a bool; both sides of a comparison must have the same type; `int` / `float` are both `number`.
- Branches are full AC values; only the selected branch is evaluated.
- Function form: `!if select(${large}, 256, 64)`.
- For an expression branch: `!if expr(2 + 3) if ${flag} else 0`.
- To force a text branch: `!if text(${a} + ${b}) if ${flag} else ""`.

There is no `if(...)` function. See [Syntax](syntax.md) for details.

## 8. include and merging

```ac
__base__:
  - !include ./base.ac
  - !include ./data.ac

model: !include ./resnet.ac
backbone: !include [./pretrain.ac, model.args.backbone]
```

- Non-absolute paths are relative to the **current config file** directory; only paths starting with `/` are global paths.
- Keys with the same name are merged **recursively**, overriding only same-named child fields.
- Lists are replaced as a whole, not merged element by element.
- `__delete__: true` deletes a key; when present together with other fields, the key is cleared first and then written.
- `__XXX__` macros are file-private and are not propagated through include.
- Repeating the same file in the include chain = a true cycle; raises `ConfigIncludeError`.
- To replace an include file from the CLI, use `load(includeoverrides="./base.ac::./alt.ac")`;
  see [include](include.md) for details.

For the full rules see [include](include.md).

## 9. CLI overrides

```python
cfg = StrataConfig.load("train.ac", preoverrides="epochs=800")
cfg = StrataConfig.load("train.ac", overrides="T_max=750")
cfg.apply_overrides("optimizer.lr=0.01")
```

| Phase | Syntax | Value semantics | Derived values |
|------|------|--------|--------|
| pre | `preoverrides="..."` | Source text: `${}` / `$ENV{}` / `!if` / quotes all apply | Recomputed |
| post | `overrides="..."` / `apply_overrides(...)` | Final YAML, no further evaluation | Unchanged |

- Space-separated `key=value`; values containing spaces use single quotes.
- Null must be written as `x=null`; `x=` raises an error.
- Path segments must not be empty, must not be `__XXX__` macros, and must not be purely numeric.

See [CLI](cli.md) for details.

## 10. How to diagnose common errors

| Symptom | Common cause |
|------|----------|
| `ConfigParseError` | Invalid key / unclosed `${` / YAML syntax error / `!if` missing `else` |
| `ConfigKeyError` | `${name}` or `$ENV{V}` does not exist and has no default |
| `ConfigExpressionError` | Non-numeric arithmetic operand / division by zero / unknown function |
| `ConfigTypeError` | Condition is not bool / comparison operands have different types / container comparison |
| `ConfigCircularRefError` | `${}` circular reference |
| `ConfigWarning` | Non-bool operands to `and` / `or`; does not abort loading |

Looking at `exc.code`, `exc.path`, `exc.stage`, `exc.source_text` usually locates the problem. For full message formats see
[Errors and Diagnostics](errors.md).

## 11. Next steps

| Want to know | Read |
|--------|----|
| Full expression / function / ternary / override edge cases | [Advanced](advanced.md) |
| All valid and invalid examples | [examples.md](examples.md) |
| Full syntax reference | [syntax.md](syntax.md) |
| Errors and warnings | [errors.md](errors.md) |
