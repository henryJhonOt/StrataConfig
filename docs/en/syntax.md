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

# Syntax Reference

> Level L2 reference | Prerequisites: [Quick Start](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) | Examples: [examples.md](examples.md)

## Variable References `${}`

### Simple References

```ac
lr: 0.001
my_lr: ${lr}                   # -> 0.001 (float, type preserved)
```

### Pure References (Type Preserved)

When a value is **exactly** a single `${key}`, the result is that value itself, with its **type unchanged**:

```ac
batch_size: 64
my_bs: ${batch_size}           # -> 64 (int)
cfg_alias: ${optimizer}        # -> the entire dict
```

### Numeric Literal Atom `${12}`

Keys are not allowed to be pure numbers (see [Key Syntax](#key-syntax)), so `${12}` is always the **literal** `12`, not a lookup:

```ac
n: ${12}                       # -> 12 (int)
f: ${0.5} * ${2}               # -> 1.0
```

Its purpose is to write a numeric literal inside an expression without breaking the "whole-string match" (`${a} + ${12}` is equivalent to `${a} + 12`).

### Nested Path References

A path with dots is an **absolute path**, starting from the root:

```ac
dim: ${model.backbone.dim}
```

When an intermediate node is itself a reference, its value is resolved first before continuing down:

```ac
block: {dim: 64}
alias: ${block}
d: ${alias.dim}                # -> 64
```

### List Indexing

Lists / tuples can use `[index]` to fetch an element:

```ac
data:
  input_size: [640, 480]

w: ${data.input_size[0]}       # -> 640
h: ${data.input_size[1]}       # -> 480
last: ${data.input_size[-1]}   # -> 480

matrix: [[1, 2], [3, 4]]
cell: ${matrix[1][0]}          # -> 3

model:
  layers:
    - dim: 64
    - dim: 128
dim: ${model.layers[1].dim}    # -> 128
```

- Only lists / tuples are supported; strings / dicts / slices are not supported.
- Negative indices are supported; `[-1]` is the last element.
- You must write `[0]`; **you cannot write `.0`**.
- Read-only; indexing is not supported in `safe_get` / `safe_set` / override paths for writing.
- Out-of-range indices or indexing a non-list raise `ConfigKeyError`.

`[` / `]` are reserved path characters; square brackets are not allowed in keys.

### Default Values

```ac
warmup_lr: ${optimizer.warmup_lr:-0.0001}   # use 0.0001 if not found
```

The default is parsed as **a single value** (through the YAML reading rules), so its type is carried over:

| Syntax | Result |
|------|------|
| `${nope:-5}` | int `5` |
| `${nope:-0.0}` | float `0.0` |
| `${nope:-}` | `None` (YAML null) |
| `${nope:-yes}` | `True` (YAML 1.1 bool) |
| `${nope:-010}` | int `8` (YAML 1.1 octal) |
| `${nope:-08}` | text `08` (YAML 1.1 string) |
| `${nope:-1e3}` | text `1e3` (no decimal point before the exponent) |
| `${nope:-[1, 2]}` | list `[1, 2]` |
| `${nope:-"1 + 2"}` | text `1 + 2` (quotes keep it as text) |
| `${nope:-${base} * 2}` | twice `base` (the default can itself contain references) |

### Forward References

Declaration order does not matter; resolution is done in one pass over the complete dict after all files are merged:

```ac
effective: ${batch_size} * ${grad_accum}
batch_size: 64
grad_accum: 4                  # -> effective = 256
```

### Scope

A single-segment name (`${lr}`) is looked up along the parent chain from **the node that asks for it** outward, **skipping the same-named node itself**:

```ac
lr: 0.1
optimizer:
  lr: ${lr}                    # -> 0.1 (read the outer one, not itself)
```

A dotted path (`${a.b}`) is absolute and does not use scoping. So writing `${optimizer.lr}` inside `optimizer.lr` is a **true self-reference** and reports a cycle.

### Circular References

`a: ${b}` / `b: ${a}` -> `ConfigCircularRefError`.
A same-name reference with no outer match and no default (such as `x: ${x}`) -> also reports a cycle.

---

## Environment Variables `$ENV{}`

```ac
data_dir: $ENV{DATA_ROOT}
```

If the environment variable does not exist -> `ConfigKeyError`. Default-value syntax is **not supported** (unlike `${}`).
The value is always a **string**; when used in an expression, its numeric form determines whether it can be used as a number (see below).

---

## Escaping `$$`

`$$` is the **only** escape; it produces a literal `$`. This layer is **lexical** and happens before classification:

```ac
show: $${lr}                   # -> "${lr}"  (a piece of text, not a reference)
tpl:  "$${a} 和 ${b}"          # -> "${a} 和 <value of b>"
dollar: "$$"                   # -> "$"
```

Quotes **cannot** protect `$`: references inside `"${lr}"` still expand; to keep literal text you can only use `$$`.

Conversely, `$` not followed by `{` is just an ordinary character (`$HOME` is kept as-is).

> **Known limitation**: `dump()` does not re-escape a literal `${` in the result back to `$${`, so "store a literal `${`, export, then import again" turns it into a reference. If you need round-trip fidelity, do not leave a literal `${` in the final configuration.

---

## Explicit Channels `!expr` / `!text`

| Syntax | Forces |
|------|------|
| `!expr` | This string **is an expression**; if it cannot be parsed, it errors immediately |
| `!text` | This string **is text**; only atom expansion is performed, never expression evaluation |

```ac
half: !expr 2 + 3              # -> 5   (without !expr, no atom = literal "2 + 3")
note: !text ${a} + ${b}        # -> "10 + 20"
```

They are especially important when there is **no atom**: in that case the default is "literal", and the only other option is quotes - and quotes can only push a value away from expressions, never toward them.

---

## Expressions

Only `!expr`, or a value that is **unquoted, matches the expression grammar as a whole, and contains an operation**, is evaluated as an expression.
Operands only accept numbers and **numeric-form strings** (`"5"` -> 5, `"1e-5"` -> float); `bool` / `null` / date / container / ordinary text -> `ConfigExpressionError`, with **no** fallback to text.

See [Section 5 of the semantics model](semantics.md#5-classification-rules-once-heuristics-now-a-total-function) for the decision rules (a nine-step cascade). The key point is "**look at syntax, not content**": if the shape does not match it is not an expression, so values like version numbers are not misclassified.

```ac
run_name: v1.4.4+${x}          # "1.4.4" followed by "+", whole string does not match grammar -> concatenation
```

### Operators and Precedence

Copied from Python: `**` > unary `+ -` > `* / // %` > `+ -`; same precedence is left-associative, `**` is right-associative.

```ac
total: ${a} + ${b} * 2         # -> a + (b * 2)
neg_pow: -2 ** 2               # -> -4    (under !expr)
chain: 2 ** 3 ** 2             # -> 512   (under !expr)
mod: ${n} % ${k}
step: ${epochs} // ${per_epoch}
```

Limits: the absolute value of a `**` exponent is capped at `10000`; division by zero / modulo by zero / complex values (`(-8) ** 0.5`) all error.

> An unquoted `${dir}/${name}` has the shape of **division**, and the operands are strings -> error.
> To concatenate a path, add quotes: `"${dir}/${name}"`.

### Function Calls

```ac
min_lr: min(${warmup_lr}, ${base_lr})   # minimum
max_val: max(${a}, ${b}, ${c})          # maximum (variadic)
abs_val: abs(${diff})                   # absolute value
rounded: round(${lr} * 100, 2)          # round (optional precision, must be an integer)
floored: floor(${val})                  # floor
ceiled: ceil(${val})                    # ceiling
```

| Function | Arguments | Returns |
|------|------|------|
| `min(...)` | 1+ | int / float |
| `max(...)` | 1+ | int / float |
| `abs(x)` | 1 | int / float |
| `round(x, n?)` | 1-2 | int / float |
| `floor(x)` | 1 | int |
| `ceil(x)` | 1 | int |

An unknown function name raises `ConfigExpressionError` at **evaluation time** (an empty argument list for `min()` is also an evaluation-time error).

### Unary Minus

```ac
neg: -${a}
neg_expr: -(${a} + ${b})
```

---

## String Interpolation

```ac
name: resnet
output_dir: output/${name}_v2          # -> "output/resnet_v2"
```

Mixing atoms and text is concatenation; the result is a string. When a container value is concatenated in, it uses JSON style:

```ac
l: "shape=${shape}"            # shape: [1, 2.5, "three"] -> "shape=[1, 2.5, \"three\"]"
```

### Quotes

Quotes (`"..."` / `'...'` / `|` / `>`) are a **declaration that "this is text"**, not part of the text: they make the expression branch never apply, but **do not affect** `${}` expansion or `$$`.

```ac
message: "Hello ${givenname} ${lastname}, welcome!"
text: "2 + 3"                  # -> text "2 + 3" (there is no atom anyway; the same without quotes)
mixed: "${a} + ${b}"           # -> "10 + 20" (quoted, so no addition)
path: "${dir}/${name}"         # -> path concatenation
```

The `\"` and `\\` inside quotes are YAML's own escapes and are unrelated to StrataConfig:

```ac
path: "C:\\data\\${name}"
```

---

## Literal Types (YAML 1.1)

StrataConfig performs no "secondary type inference": a scalar's type is exactly what PyYAML parses under YAML 1.1.
AC only recognizes `${}` / `$ENV{}` / `!expr` / `!text` on top of that result.

| Syntax | Type | Value |
|------|------|----|
| `true` / `yes` / `on` (case variants) | bool | `True` |
| `false` / `no` / `off` (case variants) | bool | `False` |
| `~` / `null` / `Null` / `NULL` / empty | null | `None` |
| `42` / `-3` / `+3` | int | decimal |
| `010` | int | octal `8` |
| `0x10` / `0b101` | int | hexadecimal / binary |
| `1_000` | int | `1000` |
| `1:30` | int | sexagesimal `90` |
| `0.5` / `1.0e-5` | float | |
| `.inf` / `-.inf` / `.nan` | float | |
| `2016-10-16` | date | |
| `2016-10-16 10:20:30` | datetime | |
| `08` / `0o10` / `1e3` / `1e-5` | str | kept as-is |
| `y` / `Y` / `n` / `N` | str | single letters are not YAML 1.1 booleans |
| `2 + 3` / `min(1, 2)` / `v1.4.4` | str | an expression with no atom is still a literal |

Key points:

- `%YAML 1.2` does **not** switch semantics. PyYAML implements only YAML 1.1, and the directive only validates the major version.
- To force text, use a YAML double-bang tag: `!!str 12` -> `"12"`. The single-bang `!str` is not a valid
  tag; StrataConfig registers only `!expr` / `!text` / `!include`.
- See [Constraints - YAML Version Baseline](constraints.md#yaml-version-baseline-and-types) for the complete value table, the differences between 1.1 and 1.2, and dump fidelity.

---

## Ternary Selection `!if`

`!if` is a value-level marker: it is written once per value, and nested branches do not repeat the tag. The syntax is the Python-style ternary:

```ac
model: !if QATModel if ${key.params}==qat else FP32Model
batch: !if 256 if ${large} else 64
workers: !if 16 if ${epochs} > 200 else 8
dtype: !if fp16 if ${precision} == "half" else fp32
```

- Right-associative: `A if c1 else B if c2 else C` = `A if c1 else (B if c2 else C)`.
- A bare nested `then` branch needs parentheses: `(A if c1 else B) if c2 else C`, consistent with Python.
- ` if ` / ` else ` require surrounding whitespace.
- Branches are complete AC values: YAML types, `${}` references, templates, or nested ternaries.
- Only the selected branch is evaluated; a missing key / division by zero in an unselected branch does not error.
- Conditions are strict: they must be bool; both sides of a comparison must have the same type; `int` / `float` both belong to `number`.
- There is no `if(...)` function. The function form is always written `select(cond, then, else)`.

### Function Form

```ac
model: !if select(${key.params}==qat, QATModel, FP32Model)
batch: !if select(${large}, 256, 64)
```

The argument order is `(cond, then, else)`, opposite to the infix Python order. The branches of
`select(...)` inside `!if` can be arbitrary AC values.

### Condition Grammar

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
- Both sides of `==` / `!=` must have the same type; a type mismatch raises `ConfigTypeError`.
- `<` `<=` `>` `>=` only accept numbers.
- `and` / `or` short-circuit; a non-bool operand gives a `ConfigWarning` and continues using Python truthiness.
- `not` only accepts bool.
- Containers (`list` / `dict`) currently cannot be compared or used as a cond; see [Constraints](constraints.md#ternary-selection-and-type-rules).

### `select` in Numeric Expressions

```ac
batch: !expr select(${large}, 256, 64)
workers: !expr select(${epochs} > 200, 16, 8)
mode_id: !expr select(${mode} == "qat", 1, 0)
```

- Branches can only be numbers.
- Conditions support the full condition grammar, including comparisons and `and` / `or` / `not`.
- When it contains an atom and is an expression, it can be written directly: `batch: select(${large}, 256, 64)`.
- For string branches use `!if select(...)`, not a numeric expression.

### Branch Expressions `expr()` / `text()`

Branches are parsed by default as complete AC values. If a branch is an "expression with no atom", or you need to force text, use a wrapper function:

```ac
sum: !if expr(${a} + ${b}) if ${flag} else 0
five: !if expr(2 + 3) if ${flag} else 0
label: !if text(${a} + ${b}) if ${flag} else ""
pick: !if select(${flag}, expr(2 + 3), 0)
```

- `expr(...)` is equivalent to `!expr`: the result must be a number, and functions and `select(...)` are supported.
- `text(...)` is equivalent to `!text`: forces template/text. `text(${a})` returns the string `"10"`,
  while `"${a}"` is still a type-preserving reference (int `10`).
- Both are usable in either position, including arguments to `select(...)`.
- Inside `text(...)` the content is taken as text as-is: quotes are not stripped. To expand an atom write `text(${a})`,
  not `text("${a}")`.
- An empty `expr()` raises `ConfigParseError`; an empty `text()` yields the empty string.
- When a literal begins with `expr(` / `text(`, protect it with quotes, or put it in a quoted branch of `select(...)`:
  ```ac
  x: !if 0 if ${flag} else "expr(2 + 3)"
  y: !if select(${flag}, "expr(2 + 3)", "")
  ```

**You cannot write `!if !expr ...`.** A YAML node can have only one tag; `!if` already tags the entire value.
`expr()` / `text()` are AC syntax inside the scalar, not a second YAML tag. Branch-level
`!expr` / `!text` prefixes are still unsupported; use `expr()` / `text()` uniformly.

### YAML Boundary

The `!if` payload must be a single YAML scalar. If the **then branch begins with a quote**, YAML treats it as
a quoted scalar and the following ` if ...` becomes a syntax error:

```ac
# Wrong: the then branch begins with a quote
model: !if "resnet101" if ${large} else "resnet50"

# Correct: wrap the entire payload in outer quotes
model: !if '"resnet101" if ${large} else "resnet50"'

# Clearer: use select
model: !if select(${large}, "resnet101", "resnet50")
```

The same applies when branch text contains `: ` or ` # `; use outer quotes or `select(...)`.
The then branch needs no quotes when it contains no spaces/special characters.

### Not Currently Supported

- Branch-level `!expr` / `!text` / `!include` / extra `!if` prefixes; use `expr(...)` / `text(...)` for
  expressions and forced text.
- Container comparison and container conds.
- The `if(...)` function.

These all have extension points in the parser; the syntax is not hard-coded. See
[Errors and Diagnostics](errors.md) for the complete messages for type errors and warnings.

---

## Key Syntax

A key must end up as a string. Validation has two steps: YAML determines the type first, then AC checks the text:

1. YAML 1.1 first determines the key's type. Any **non-string** key such as bool / int / float / null / date raises
   `ConfigParseError`.
2. String keys are then validated by StrataConfig's rules: they **must not be pure numbers**, and **must not contain**
   `${` / `$ENV{` or `[` / `]`.

### Valid Keys

| Syntax | Result | Notes |
|------|------|------|
| `name` / `n5` / `_x` / `中文键` | text key | the most common form |
| `"true"` / `"null"` / `"2016-10-16"` | text key | quotes prevent YAML from reading it as bool / null / date |
| `!!str true` | text key | explicit YAML tag, equivalent to `"true"` |
| `08` / `0o10` / `y` / `nan` | text key | YAML 1.1 already reads these as strings |
| `"1:30"` / `"+3"` / `"010"` | text key | after quoting it is a string, and it does not match AC's pure-number grammar |
| `a.b` | text key | `.` is allowed; access with the list form `safe_get(["a.b"])` |

### Invalid Keys

| Syntax | Reason |
|------|------|
| `true` / `yes` / `on` / `off` (case variants included) | YAML reads it as bool |
| `12` / `-3` / `+3` / `010` / `0x10` / `0b101` / `1_000` / `1:30` | YAML reads it as int |
| `3.5` / `.inf` / `.nan` / `1:30.5` | YAML reads it as float |
| `null` / `Null` / `NULL` / `~` | YAML reads it as null |
| `2016-10-16` | YAML reads it as date |
| `"12"` / `"0.5"` / `"1e3"` / `"1e-5"` / `"-0"` | YAML sees a string, but it matches AC's pure-number grammar |
| `!!str 12` | the explicit tag only turns it into text; the pure-number check still rejects it |
| `!if ...: 1` | `!if` is a value selector and cannot be a key |
| `a[0]` / `"a[0]"` | `[` / `]` are index syntax for `${}` paths and are not allowed in keys |
| `${a}` / `x$ENV{H}` | a key is a name; references can only be written in values |
| empty key (`: x`) | YAML syntax error, also reported as `ConfigParseError` |

> **The criterion for "pure number" is AC's own number grammar** (decimal integer / decimal fraction / scientific
> notation, optionally negative), not "looks like a number". So `"08"` / `"010"` / `"0o10"` / `"0x10"` / `"1:30"` / `"+3"`
> pass when written as strings; whereas `12` is first read by YAML as an int and rejected at step one.
>
> See [Constraints - Key Prohibitions](constraints.md#key-prohibitions) and
> [Examples](examples.md) for the full table and all examples.

---

## Deletion Control Field `__delete__`

`__delete__` is the **deletion control field** in override semantics (a macro, default `false`). When overriding (recursively merging) a dict, use it to delete content brought in by include:

```ac
optimizer:
  __delete__: true    # delete the entire optimizer included from the include
```

Three forms:

| Syntax | Effect |
|------|------|
| no `__delete__` | recursive merge; all fields not mentioned are kept |
| `__delete__: true` | delete that key |
| `__delete__: true` + other fields | delete first, then write; only the new fields remain |

```ac
optimizer:
  __delete__: true    # clear the included optimizer first
  type: SGD           # then write type -> only {type: SGD} remains
```

Rules:

- Meaningful only for **dict values**; when overriding a scalar, `{__delete__: true}` deletes that scalar
- Part of the macro family: **automatically stripped** after consumption and does not propagate across `!include`
- Lists are **replaced whole** on override; `__delete__` deletes the entire list (not element by element)
- Only accepts YAML boolean truth values (`true` / `yes`); the string `"true"` does not trigger deletion

See [The include and `__delete__` Mechanism](include.md) for the complete mechanism and all edge cases.
