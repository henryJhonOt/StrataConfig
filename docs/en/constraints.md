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

# Constraints and Limitations

> Level L4 constraints | Prerequisites: [Quick Start](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) | Examples: [examples.md](examples.md)

## One-Time Resolution (Immutable)

All `${}` references are resolved **in one pass** during `load()`. Hot-updating referenced fields after resolution is **forbidden** - modifying a key does not propagate to other keys that reference it.

Overrides are therefore split into two stages:

| Write Method | Timing | Derived Values |
|----------|------|--------|
| `load(..., preoverrides="k=v")` | **before** evaluation | recomputed |
| `load(..., overrides="k=v")` / `apply_overrides(...)` / `safe_set(...)` | **after** evaluation | keep original value |

Values in the post stage are final and do not expand `${}` / `$ENV{}` / expressions; to change a derived value you can only override it explicitly, or use `preoverrides` instead.

---

## Override Semantics

**All** dict override operations in StrataConfig follow unified rules, with two modes:

| Mode | Behavior |
|------|------|
| **override** | the later one is **recursively merged** into the earlier one - only same-named child fields are overridden, and fields not mentioned are all kept; delete with `__delete__: true`; lists are replaced whole |
| **default** | if the earlier one already exists, it is **preserved in full** with no modification |

`__delete__` is a control field with default `false` (a macro, automatically stripped after consumption) that appears in an override dict value:

| Syntax | Effect |
|------|------|
| `key: {__delete__: true}` | delete that key (ignored when there is no include) |
| `key: {__delete__: true, x: 1}` | clear first, then write `x: 1` -> only `{x: 1}` remains |
| `key: {x: 1}` | recursive merge; keep the other fields of that key |

Applicable scenarios:

| Operation | Mode |
|------|------|
| `!include` with the same key name | override (recursive merge) |
| `__base__` list merge | override (recursive merge, later overrides earlier) |
| `safe_set(mode="override")` | override (recursive merge) |
| `safe_set(mode="default")` | default |
| `load(preoverrides="k=v")` | override (source-text semantics, before evaluation) |
| `apply_overrides(...)` | override (recursive merge) |
| `load(overrides="k=v")` | override (equivalent to calling `apply_overrides` after load) |

> Lists are **replaced whole** on override, with no per-element merge - to change one element in a list you must rewrite the whole list. See [The include and `__delete__` Mechanism](include.md) for detailed cases.

### `__delete__` Constraints

| Constraint | Description |
|------|------|
| Value type | only accepts YAML boolean truth values (`true` / `True` / `yes`); the string `"true"`, numbers, etc. **do not trigger** deletion |
| Target | meaningful only for **dict values**; when overriding a scalar, `{__delete__: true}` deletes that scalar |
| list | lists are replaced whole; `__delete__` can only delete the entire list and **cannot** delete a single element |
| Reserved macro name | `__delete__` is a reserved macro name and cannot be used as a business field name (it is stripped/consumed after writing) |
| After consumption | automatically stripped; does not propagate across `!include`; does not remain in the final configuration |

> **Uniformity**: `!include`, `__base__`, `safe_set`, and `apply_overrides` all execute the same "recursive merge + `__delete__`" semantics, with no exceptions.

---

## Reserved Characters

### StrataConfig Extensions

| Character | Role | Key | Value |
|------|------|:---:|:---:|
| `!` | Tag prefix (`!include` / `!expr` / `!text`) | ❌ | ✅ (ordinary character; only the `!name` combination is reserved) |
| `${` / `$ENV{` | atom start | ❌ | ✅ (this is a reference; use `$$` for literal text) |
| `}` | atom end | ❌ | ✅ (used in pairs) |
| `:-` | default-value separator in `${key:-default}` | ✅ | ✅ (meaningful only inside `${}`) |
| `.` | path separator in the string form of `safe_get`/`safe_set` | ✅ | ✅ |
| `"` | string quote | ❌ | ✅ (needs `\"` escaping) |
| `\` | escape character (valid only inside `"..."`) | ❌ | ✅ (needs `\\` escaping) |
| `$$` | **the only escape**: outputs a literal `$` | ❌ | ✅ |

### Inherited from YAML

| Character | Role | Key | Value |
|------|------|:---:|:---:|
| `#` | line comment (`value#tag` is usable; only `: #comment` is treated as a comment) | ❌ | ✅ |
| `&` / `*` | anchors and aliases | ❌ | ✅ (resolved at the YAML layer; the value layer sees the expanded value) |
| `{` `}` / `[` `]` | flow collections | ❌ | ✅ (must be quoted, otherwise parsed as a YAML dict/list) |
| `>` / `\|` | block scalars | ❌ | ❌ |

> To write a literal `$` / `${` / `$ENV{`: **`$$` is the only way**; quoting does not help (atoms inside `"${x}"` still expand).
>
> **Known limitation**: the dump side does not re-escape `$$`. `show: $${name}` loads as the text `${name}`,
> but `dump()` writes `show: ${name}`, which becomes a reference when loaded again. If you need round-trip
> fidelity, do not store a literal `${` in the final configuration.
> The characters `/ * ( ) , + - { }` themselves need no escaping - they are operators only when in the
> expression channel, and whether they enter that channel is decided by the [classification rules](semantics.md#5-classification-rules-once-heuristics-now-a-total-function).

---

## YAML Version Baseline and Types

### Parser

- Uses PyYAML, which implements only **YAML 1.1** and has no YAML 1.2 mode.
- The `%YAML 1.2` directive **does not** change semantics: PyYAML only checks that the major version is 1.x, then continues using YAML 1.1 implicit resolution rules.
- StrataConfig does not replace PyYAML's implicit resolvers, so YAML 1.1's behavior of reading strings as numbers / booleans / dates is fully preserved.
- Real YAML 1.2 requires switching parsers (for example ruamel.yaml); it is not a configuration switch.

### Values (YAML 1.1)

| Syntax | Reads as | Type |
|------|------|------|
| `true` / `True` / `TRUE` | `True` | bool |
| `yes` / `Yes` / `YES` | `True` | bool |
| `on` / `On` / `ON` | `True` | bool |
| `false` / `False` / `FALSE` | `False` | bool |
| `no` / `No` / `NO` | `False` | bool |
| `off` / `Off` / `OFF` | `False` | bool |
| `y` / `Y` / `n` / `N` | as-is | str |
| `~` / `null` / `Null` / `NULL` / empty | `None` | null |
| `0` / `42` / `-3` / `+3` | corresponding integer | int |
| `010` | `8` | int (octal) |
| `0x10` | `16` | int (hexadecimal) |
| `0b101` | `5` | int (binary) |
| `1_000` | `1000` | int (underscore readability separator) |
| `1:30` | `90` | int (sexagesimal) |
| `1:30.5` | `90.5` | float (sexagesimal) |
| `08` | `"08"` | str (invalid octal, falls back to string) |
| `0o10` | `"0o10"` | str (the 1.2 form, not recognized by 1.1) |
| `0.5` / `.5` / `1.0e-5` | corresponding floating-point number | float |
| `1e3` / `1e-5` | as-is | str (no decimal point before the exponent) |
| `.inf` / `-.inf` / `.nan` | infinity / NaN | float |
| `2016-10-16` | corresponding date | date |
| `2016-10-16 10:20:30` | corresponding time | datetime |
| `2 + 3` / `min(1, 2)` / `v1.4.4` | as-is | str |

Standard YAML tags can be used directly: `!!str 12` -> `"12"`, `!!int "12"` -> `12`,
`!!bool "true"` -> `True`, `!!float "12"` -> `12.0`.
The single-bang `!str` is **not** a YAML tag and is not in StrataConfig's registry; it raises `ConfigParseError`;
AC's own tags are only `!expr` / `!text` / `!include`.

### dump Fidelity

`load` -> `dump` guarantees **Python types and values**, not **source-file spelling**:

| Source File | After load | Dump Output |
|--------|---------|-----------|
| `yes` / `on` / `TRUE` | `True` | `true` |
| `010` | `8` | `8` |
| `0x10` | `16` | `16` |
| `0b101` | `5` | `5` |
| `1_000` | `1000` | `1000` |
| `1:30` | `90` | `90` |
| `~` / `NULL` | `None` | `null` |
| `"hello"` | `"hello"` | `hello` |
| `!!str 12` | `"12"` | `'12'` |
| `08` | `"08"` | `08` |
| `1e3` | `"1e3"` | `1e3` |
| `1.0e-5` | `1e-05` | `1.0e-05` |
| `2016-10-16` | date | `2016-10-16` |
| key `"true"` | `"true"` | `'true'` |
| key `"1:30"` | `"1:30"` | `'1:30'` |
| key `"08"` | `"08"` | `08` |

- Comments, blank lines, the original form of anchors / aliases, quote style, and numeric spelling are all not preserved.
- By default `sort_keys=True` (PyYAML's default), so keys are written in alphabetical order; pass `sort_keys=False` to keep insertion order.
- Values containing a literal `${` have another known limitation: dump does not re-escape `$$`; see the Reserved Characters section above.

### Differences Between YAML 1.1 and 1.2 (Informational)

| Syntax | Current (YAML 1.1) | YAML 1.2 core |
|------|-----------------|---------------|
| `yes` / `on` | bool | str |
| `010` | int `8` | str |
| `0o10` | str | int `8` |
| `1_000` | int `1000` | str |
| `1:30` | int `90` | str |
| `1e3` | str | float |
| `08` | str | str |
| `2016-10-16` | date | str |

> This library does not emulate YAML 1.2. The table above only explains why `%YAML 1.2` cannot change behavior.

---

## Keys Containing a Dot

PyYAML **allows** `.` in keys (such as `model.v2: 42`). However, the **string form** of `safe_get` / `safe_set` treats `.` as a path separator:

```python
cfg = StrataConfig({"model.v2": 42})

cfg.safe_get("model.v2")          # -> None  (split into ["model", "v2"], neither exists)
cfg.safe_get(["model.v2"])        # -> 42    (list form, literal key)
```

**Rule**: When accessing a key containing `.`, always use the list form. For a plain string key (without `.`), both forms are equivalent.

---

## Expression Restrictions

- **Numeric operations only** - operands only accept numbers and "numeric-form strings" (`"5"` -> 5, `"1e-5"` -> float);
  other types (bool, null, date, container, ordinary text) -> `ConfigExpressionError`. There is no implicit fallback to text
- Operators: `+ - * / // % **` and unary `+ -`; precedence and associativity are copied from Python (`-2 ** 2 == -4`, `2 ** 3 ** 2 == 512`)
- Functions: `min()` / `max()` (variadic, at least one), `abs()` / `floor()` / `ceil()` (one), `round()` (one or two; the second must be an integer)
- The absolute value of a `**` exponent is capped at `10000`; a complex result (such as `(-8) ** 0.5`) errors
- An unquoted `${dir}/${name}` has the shape of **division** (two atoms divided), and the operands are strings -> error.
  To concatenate a path, add quotes: `"${dir}/${name}"`
- Values like version numbers are not misclassified: whether something is an expression is decided by syntax, not content.
  In `v1.4.4+${x}`, `1.4.4` is followed by `+` and the whole string does not match the expression grammar -> concatenation

## Ternary Selection and Type Rules

An `!if` condition is a strict bool. Both sides of a comparison must have the same type; `int` / `float` both belong to `number`, so they are comparable.
A type mismatch raises `ConfigTypeError`; it does not silently become false.

| Operation | Rule | On Violation |
|------|------|--------|
| whole `cond` | must be bool | `ConfigTypeError` |
| first argument of `select` | must be bool | `ConfigTypeError` |
| `==` / `!=` | both sides belong to the same one of `bool` / `number` / `string` / `null` / `date` / `datetime` | `ConfigTypeError` |
| `<` `<=` `>` `>=` | both sides are `number` | `ConfigTypeError` |
| `not` | operand is bool | `ConfigTypeError` |
| `and` / `or` | operands should be bool | `ConfigWarning`; continues using Python truthiness |
| `list` / `dict` comparison | not supported yet | `ConfigTypeError` |
| `list` / `dict` as cond | not supported yet | `ConfigTypeError` |

```ac
# valid
!if 16 if ${epochs} > 200 else 8
!if 16 if ${epochs} > 200.0 else 8          # int vs float, both belong to number
!if true if ${use_cache} and (not ${debug}) else false

# ConfigTypeError
!if 1 if ${epochs} == "200" else 0          # number vs string
!if 1 if ${flag} == 1 else 0                # bool vs number
!if 1 if "a" < "b" else 0                   # ordering only accepts number
!if 1 if ${list} == ${other} else 0         # container comparison not supported yet
```

### `and` / `or` Warnings

`and` / `or` keep short-circuiting; only the side actually evaluated is type-checked. A non-bool operand does not abort loading:

```text
ConfigWarning: 'and' got non-bool operand int 1 on the right
  at 'model' in train.ac
  expression: ${flag} and ${count}
  fallback: used bool(1) = True
```

- The result is always bool.
- `false and ${missing}` / `true or ${missing}` do not evaluate the right side and do not report the missing key.
- You can promote warnings to exceptions with `warnings.simplefilter("error", ConfigWarning)`.

### Branch Restrictions

- Branches are AC values, not arbitrary Python expressions: bare `2 + 3` is a string; for an expression write `expr(2 + 3)`
  or `${2} + ${3}`.
- `expr(...)` is equivalent to `!expr` and the result must be a number; `text(...)` is equivalent to `!text` and forces text.
- Branch-level `!expr` / `!text` / `!include` / extra `!if` prefixes are currently unsupported; use
  `expr(...)` / `text(...)`, because a YAML value can have only one tag.
- Numeric `select` only accepts numeric branches; for string branches use `!if select(...)`.
- One `!if` tag per value; different keys write their own tags.
- `!if` is at the value layer and cannot control `!include` targets, `__base__`, `__delete__`, or whether a key exists.
- Container comparison / container conds are currently unsupported; they will be extended in the type table of `typecheck.py` later.

See sections 25-29 of [examples.md](examples.md) for valid examples and sections 61-67 for type errors; see
[Errors and Diagnostics](errors.md) for complete messages.

## List Indexing

`${}` paths support `[index]`:

```ac
sizes: [640, 480]
w: ${sizes[0]}
last: ${sizes[-1]}
cell: ${matrix[1][0]}
dim: ${model.layers[1].dim}
```

- Only lists / tuples are supported; strings, dicts, and slices are not supported.
- Negative indices are supported; `[-1]` is the last element.
- You must write `[0]`; you cannot write `.0`.
- Read-only; `safe_get` / `safe_set` / override paths do not support indexing.
- Out-of-range index or indexing a non-list -> `ConfigKeyError`.
- `[` / `]` are reserved path characters; square brackets are not allowed in keys.

## Key Prohibitions

Key validation has two steps; failure in either step raises `ConfigParseError`:

1. YAML 1.1 first determines the key's type. **Non-strings** (bool / int / float / null / date / datetime)
   are rejected outright.
2. String keys are then checked by StrataConfig's rules: they **must not be pure numbers** and **must not contain** `${` / `$ENV{`.

### Step 1: YAML Must Read It as a String

| Prohibited | Example | Reason |
|------|------|------|
| bool | `true: x`, `yes: x`, `on: x`, `off: x`, `YES: x` | YAML reads it as `True` / `False` |
| int | `12: x`, `-3: x`, `+3: x`, `010: x`, `0x10: x`, `0b101: x`, `1_000: x`, `1:30: x` | YAML reads it as an integer |
| float | `3.5: x`, `.inf: x`, `.nan: x`, `1:30.5: x` | YAML reads it as a float |
| null | `null: x`, `Null: x`, `NULL: x`, `~: x` | YAML reads it as `None` |
| date | `2016-10-16: x` | YAML reads it as `date` |
| empty key | `: x` | YAML syntax error |

Note the YAML 1.1 edge cases: `08` / `0o10` / `y` / `nan` **are strings**, so they are valid as keys;
`010` / `0x10` / `1:30` / `.nan` **are not strings**, so they are invalid as keys.

### Step 2: Strings Must Not Be Pure Numbers or Contain Atom Markers

| Prohibited | Example | Reason |
|------|------|------|
| pure number | `"12": x`, `"0.5": x`, `"1e3": x`, `"1e-5": x`, `"-0": x`, `"1_000": x` | `${12}` is a literal, not a lookup. The mutual exclusivity of the three atom syntaxes relies on "keys cannot be numbers" |
| still a pure number after an explicit tag | `!!str 12: x` | the tag only changes the type to string; the pure-number check still rejects it |
| with a `!if` tag | `!if 1 if ${flag} else 0: x` | `!if` is a value selector and cannot be a key |
| contains square brackets | `a[0]: x`, `"a[0]": x` | `[` / `]` are index syntax for `${}` paths |
| contains atom markers | `${a}: 1`, `x$ENV{H}: 1`, `x${a}: 1` | a key is a name, not a value; references can only be written on the right side of the colon |

The criterion for "pure number" is `atoms.NUMBER_RE`, i.e. AC's own number grammar: optional minus sign, decimal integer,
optional decimal fraction, optional exponent; it does not accept `+`, leading-zero multi-digit numbers, hex / octal prefixes, or colons. Therefore:

| String Key | Result | Reason |
|------------|------|------|
| `"12"` / `"3.5"` / `"1e3"` / `"1e-5"` / `"-0"` / `"1_000"` | rejected | matches the number grammar |
| `"08"` / `"010"` / `"0o10"` / `"0x10"` / `"1:30"` / `"+3"` | allowed | does not match the number grammar |

### Valid Keys

| Syntax | Notes |
|------|------|
| `name` / `n5` / `_x` / `中文键` | ordinary string |
| `"true"` / `"null"` / `"2016-10-16"` | quotes prevent YAML from reading it as bool / null / date |
| `!!str true` / `!!str null` | explicit tag forces a string |
| `08` / `0o10` / `y` / `nan` | YAML 1.1 already treats these as strings |
| `"1:30"` / `"+3"` / `"010"` | after quoting, it does not match AC's number grammar |
| `a.b` | allowed; access using the list form `["a.b"]` |

See sections valid 22-24 and invalid 1-7, 45-60 of [examples.md](examples.md) for all runnable examples.

### Additional Restrictions on Override Paths

Key paths (`a.b.c`) for `preoverrides` / `overrides` / `apply_overrides` are validated as a whole before writing;
the following cases raise `ConfigParseError`:

| Prohibited | Example | Reason |
|------|------|------|
| empty segment | `a..b=1`, `.a=1` | the dot is a separator; an empty segment is not a valid key |
| macro segment | `__meta__.x=1` | `__XXX__` is file-private metadata configuration, not configuration data |
| invalid key | `12=x`, `a${b}=1` | the same key validation as during file parsing |

## Python Versions

Python 3.10-3.13. Type annotations come from `typing` + `typing_extensions`.
