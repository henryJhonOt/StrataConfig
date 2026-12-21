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

# Advanced

> Level L2 Advanced | Previous: [Basics](basics.md) | Reference: [Syntax](syntax.md) / [Constraints](constraints.md) / [Errors](errors.md)

This page covers the remaining 20%: full expressions, advanced ternary forms, include edge cases, two-phase overrides,
types and dump, diagnostics, and a quick reference for all functions and methods.

## 1. Expressions and Functions

### 1.1 Grammar

```text
expr    ::= add
add     ::= mul   ( ("+" | "-") mul )*
mul     ::= unary ( ("*" | "/" | "//" | "%") unary )*
unary   ::= ("-" | "+") unary | power
power   ::= primary [ "**" unary ]        # right-associative
primary ::= number | atom | "(" expr ")" | call
call    ::= ident "(" expr ( "," expr )* ")"
```

- Precedence and associativity match Python: `-2 ** 2 == -4`, `2 ** 3 ** 2 == 512`.
- The absolute value of the `**` exponent is capped at `10000`.
- Division by zero / modulo by zero / complex results (`(-8) ** 0.5`) raise `ConfigExpressionError`.
- Expressions produce numbers only; non-numeric operands raise an error directly and do not fall back to text.

### 1.2 Functions

| Function | Arguments | Description |
|------|------|------|
| `min(a, b, ...)` | at least 1 | Minimum; a single argument is the identity |
| `max(a, b, ...)` | at least 1 | Maximum; a single argument is the identity |
| `abs(x)` | 1 | Absolute value |
| `round(x[, n])` | 1 or 2 | The second argument must be an integer |
| `floor(x)` | 1 | Round down |
| `ceil(x)` | 1 | Round up |

Examples:

```ac
best: min(${warmup}, ${base})
clamped: max(0, ${lr} * ${scale})
rounded: round(${loss}, 3)
half: !expr 2 + 3
```

Numeric `select` is a special form, not an ordinary function:

```ac
batch: !expr select(${large}, 256, 64)
workers: !expr select(${epochs} > 200, 16, 8)
mode_id: !expr select(${mode} == "qat", 1, 0)
```

- The first argument is the condition, supporting comparisons and `and` / `or` / `not`.
- The last two arguments must be numbers.
- Only the selected branch is evaluated.
- For string branches use `!if select(...)`.

### 1.3 List indexing

```ac
sizes: [640, 480]
w: ${sizes[0]}
last: ${sizes[-1]}
cell: ${matrix[1][0]}
dim: ${model.layers[1].dim}
```

- Read-only access: `${}` paths support list / tuple indexing; `safe_get` / `safe_set` / override paths do not yet support indexing.
- Only `[0]` is allowed, not `.0`; slicing is not supported.
- Negative indexes are supported.
- An out-of-range index or indexing a non-list raises `ConfigKeyError`.
- `[` / `]` are reserved path characters; square brackets are not allowed in keys.
- Indexing can appear in expressions, default values, and ternary conditions:
  ```ac
  total: ${sizes[0]} + ${sizes[1]}
  w: ${nope:-${sizes[0]}}
  x: !if 1 if ${sizes[0]} > 0 else 0
  ```

## 2. Full Ternary Rules

### 2.1 Infix and nesting

```ac
model: !if QATModel if ${key.params}==qat else FP32Model
size: !if 64 if ${huge} else 32 if ${large} else 16
```

- One `!if` per value.
- Right-associative: `A if c1 else B if c2 else C` = `A if c1 else (B if c2 else C)`.
- A bare nested `then` branch needs parentheses: `(A if c1 else B) if c2 else C`.

### 2.2 Function form

```ac
model: !if select(${key.params}==qat, QATModel, FP32Model)
batch: !if select(${large}, 256, 64)
```

Argument order is `(cond, then, else)`. There is no `if(...)` function.

### 2.3 Branch expressions

```ac
sum: !if expr(${a} + ${b}) if ${flag} else 0
five: !if expr(2 + 3) if ${flag} else 0
label: !if text(${a} + ${b}) if ${flag} else ""
pick: !if select(${flag}, expr(2 + 3), 0)
```

- `expr(...)` is equivalent to `!expr`: the result must be a number.
- `text(...)` is equivalent to `!text`: forces a template/text.
- `text(${a})` returns the string `"10"`, while `"${a}"` is still a type-preserving reference.
- You cannot write `!if !expr ...`: one YAML node can have only one tag.
- Branch-level `!expr` / `!text` / `!include` / additional `!if` prefixes are not supported; use `expr()` / `text()`.

### 2.4 Condition grammar

```text
cond    ::= or
or      ::= and ("or" and)*
and     ::= not ("and" not)*
not     ::= "not" not | "(" cond ")" | cmp
cmp     ::= operand [ ("==" | "!=" | "<" | "<=" | ">" | ">=") operand ]
operand ::= number | quoted-string | true | false | null
          | bare-word | atom | arithmetic
```

- Bare words are strings: `qat`, `fp16` need no quotes.
- A condition result must be a bool; no `0/1` or string truthiness conversion.
- Both sides of `==` / `!=` must have the same type; different types raise `ConfigTypeError`.
- `<` `<=` `>` `>=` accept numbers only.
- `int` / `float` are both `number` and can be compared.
- `and` / `or` short-circuit; non-bool operands emit `ConfigWarning` and continue using Python truthiness.
- `not` accepts bool only.
- Containers (`list` / `dict`) cannot currently be compared or used as a cond.
- For the fields of type errors and warnings see [Errors and Diagnostics](errors.md).

### 2.5 YAML boundaries

The `!if` payload is a YAML scalar:

```ac
# Error: the then branch starts with a quote
model: !if "resnet101" if ${large} else "resnet50"

# Correct: wrap the whole payload in outer quotes
model: !if '"resnet101" if ${large} else "resnet50"'

# Clearer: use select
model: !if select(${large}, "resnet101", "resnet50")
```

When a branch text contains `: ` or ` # `, the same applies. The then branch needs no quotes when it contains no spaces or special characters.

## 3. include and merge boundaries

```ac
__base__:
  - !include ./base.ac
  - !include ./data.ac

model: !include ./resnet.ac
backbone: !include [./pretrain.ac, model.args.backbone]
```

- Non-absolute paths are relative to the current file; only paths starting with `/` are global paths.
- `[file, sub.path]` extracts only a subtree of the included file; if the sub-path does not exist, the available keys are listed.
- Same-named keys are merged recursively; lists are replaced as a whole.
- `__delete__: true` deletes a key; when present together with other fields, the key is cleared first and then written.
- `__XXX__` macros are file-private, stripped after evaluation, and do not propagate across include.
- Repeating the same file in the include chain = a true cycle; the same file attached to multiple keys is expanded separately for each.
- The maximum include depth is 6 by default and can be adjusted via `max_depth`.

### Replacing include targets

`includeoverrides` replaces include targets before any file is read:

```python
StrataConfig.load(
    "train.ac",
    includeoverrides="./base.ac::/data/large/base.ac",
)
```

```text
A::B                 # replace A with B
A::[B, C]            # drop original A; merge B/C in order
__base__::[B, C]     # replace only the root file's __base__ list
```

- replacement is relative to the file containing that `!include`; a leading `/` is absolute.
- List replacement deep-merges, and the result is still a dict.
- `__base__` applies only to the root file.
- Unmatched targets emit `ConfigWarning`.

For the full mechanism see [include](include.md).

## 4. Two-phase overrides

```python
cfg = StrataConfig.load(
    "train.ac",
    preoverrides="epochs=800",
    overrides="T_max=750",
)
```

| Phase | How values are read | Derived values | Can write `!if`? |
|------|----------|--------|----------------|
| `preoverrides` | Source text (`${}` / `$ENV{}` / `!expr` / `!if` / quotes) | Recomputed | Yes |
| `overrides` / `apply_overrides` | Final YAML, no further evaluation | Unchanged | No, stored as text |

Key points:

- Paths apply at exact paths: `x.flag=true` overrides only `flag` in the `x` subtree.
- A root-level `flag=true` does not automatically override `x.flag` inside an included subtree.
- preoverride can change the condition, thus changing the `!if` selection.
- Errors carry `origin` and `stage`; pre-phase error messages include `(from preoverride ...)`.
- Path segments must not be empty, must not be `__XXX__` macros, and must not be purely numeric.

See [CLI](cli.md) for details.

## 5. Types and dump

`to_dict()` returns a plain dict; `dump()` writes back YAML.

- `load` -> `dump` guarantees **Python types and values**, not **source spelling**:
  - `yes` / `on` / `TRUE` -> `true`
  - `010` -> `8`; `0x10` -> `16`; `1_000` -> `1000`; `1:30` -> `90`
  - `~` -> `null`; `"hello"` -> `hello`
  - `!!str 12` -> `'12'`; `08` / `1e3` stay strings
- By default dump uses `sort_keys=True`, sorting keys alphabetically; pass `sort_keys=False` to preserve insertion order.
- Comments, blank lines, the original spelling of anchors/aliases, and quote styles are not preserved.
- Non-serializable values (dataclass / custom class / `frozenset`) raise `ConfigSerializeError`,
  with the key path in the message; `dump(safe_mode=False)` can write arbitrary objects, but adds `!!python/object`.

## 6. Diagnostics

```python
from strata_config import (
    StrataConfigError,
    ConfigErrorCode,
    ConfigTypeError,
    ConfigWarning,
)
```

- `ConfigTypeError` (`TYPE`) is a subclass of `ConfigExpressionError`.
- `ConfigWarning` is a `UserWarning` and does not abort loading; currently used for non-bool operands to `and` / `or`.
- Error fields: `code`, `origin`, `path`, `stage`, `source_text`, `expected`, `actual`.
- Escalate warnings:
  ```python
  warnings.simplefilter("error", ConfigWarning)
  ```
- For message formats, the pipeline check matrix, and troubleshooting order see [Errors and Diagnostics](errors.md).

## 7. One-time Resolution and Live Nodes

- All `${}` are resolved once during `load()`, and are not re-evaluated afterwards.
- `safe_get` / attribute access returns **live nodes** in the tree, without copying.
- Modifying the returned value modifies the config; for an independent copy use `copy.deepcopy` or `to_dict()`.
- `safe_set` is copy-on-write wrapping + recursive merge; lists are replaced as a whole.
- To modify values and recompute derived values, you must `load()` again or use `preoverrides`.

## 8. Feature and Function Quick Reference

| Category | Syntax | Result |
|------|------|------|
| Reference | `${key}` / `${a.b}` / `${k:-default}` | Value, type preserved |
| Environment variable | `$ENV{NAME}` | String; error if missing |
| Template | `prefix_${name}` / `"${a} ${b}"` | String |
| Force text | `!text ...` / `text(...)` | String |
| Expression | `${a} + ${b}` / `!expr 2 + 3` / `expr(...)` | Number |
| Function | `min` / `max` / `abs` / `round` / `floor` / `ceil` | Number |
| Ternary | `!if A if cond else B` | Value of the selected branch |
| Functional selection | `select(cond, then, else)` | Value of the selected branch |
| File include | `!include file` / `!include [file, sub.path]` | Merged value |
| Delete | `__delete__: true` | Deletes the key |
| Macro | `__XXX__` | File-private, stripped after evaluation |

Currently not supported:

- Container comparison, containers as cond, container functions such as `len` / `has` / `is_empty`.
- Branch-level `!expr` / `!text` / `!include` / additional `!if` prefixes.
- `if(...)` function.

These all leave extension points in the parser and type layer; see [Maintenance Guide](maintenance.md).

## 9. Next steps

| Want to know | Read |
|--------|----|
| All valid and invalid examples, tiered by commonality | [examples.md](examples.md) |
| Full syntax reference | [syntax.md](syntax.md) |
| Forbidden syntax and edge cases | [constraints.md](constraints.md) |
| Error and warning classification | [errors.md](errors.md) |
| Modify source code | [maintenance.md](maintenance.md) |
