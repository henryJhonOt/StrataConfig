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

# CLI Command-Line Overrides

> Tier L2 Reference | Prerequisites: [Quickstart](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) | Examples: [examples.md](examples.md)

Overrides are applied in three stages, differing in **when they take effect**:

```
includeoverrides -> parse -> preoverrides -> resolve -> StrataConfig -> overrides
```

| Argument | Stage | How the value is read | Derived values |
|------|------|----------|--------|
| `load(..., includeoverrides="...")` | **before parse** | `target::replacement` / `target::[file1, file2]` | replace include files |
| `load(..., preoverrides="...")` | **before resolve** | read as **source text**: `${}` / `$ENV{}` / `$$` / `!expr` / `!text` / `!if` / `select(...)` / quotes all take effect | recomputed |
| `load(..., overrides="...")` | **after resolve** | read as **final value**: parsed as YAML, not evaluated | keeps the result from load |
| `apply_overrides("...")` | **after resolve** | same as `overrides` | same as above |

All these parameters are keyword arguments and can be used together; `overrides` is written last, so it wins.

## includeoverrides - replace include files before parse

```python
cfg = StrataConfig.load(
    "train.ac",
    includeoverrides="./base.ac::/data/large/base.ac",
)
```

Syntax:

```text
<target>::<replacement>
<target>::[<file1>, <file2>]
__base__::[<file1>, <file2>]
```

- `A::B`: the original `A` is no longer read; use `B` instead.
- `A::[B, C]`: the original `A` is discarded; `B` / `C` are deep-merged in order.
- `__base__::[B, C]`: replaces only the root file's `__base__` list; all original entries are discarded.
- A replacement is relative to the file that contains the `!include`; a leading `/` means absolute.
- An unmatched target emits a `ConfigWarning`.

See the `includeoverrides` section of [include](include.md) for details.

## preoverrides - write before resolve

Values are treated as **the text written in the file**, so anything you can write in a file can be written here:

```python
cfg = StrataConfig.load(
    "train.ac",
    preoverrides="epochs=800  optimizer='{type: SGD}'",
)
```

```ac
# train.ac
epochs: 300
T_max: ${epochs} * 2
optimizer: {type: Adam, lr: 0.001}
```

Result: `epochs == 800`, `T_max == 1600`, `optimizer == {type: SGD, lr: 0.001}`.

| Form | Written value | Notes |
|------|----------|------|
| `epochs=800` | `800` (int) | Plain numbers stay numbers |
| `name='${base}'` | the value of `base` | References expand normally |
| `name='$${base}'` | text `${base}` | `$$` escapes |
| `name=$ENV{VAR}` | the environment variable's value | Same as writing it in a file |
| `name='!expr 2 + 3'` | `5` | Explicit expression channel |
| `name='!text ${base} + 1'` | text `"10 + 1"` | Forces text |
| `name='"${base} + 1"'` | text `"10 + 1"` | YAML quotes veto the expression |
| `optimizer='{type: SGD}'` | recursive merge, keeps `lr` | dict values use the same merge |
| `losses='[pck]'` | `["pck"]` | list replaced as a whole |
| `optimizer='{__delete__: true, type: SGD}'` | `{type: SGD}` | Clear first, then write |
| `x='!if 1 if ${flag} else 2'` | `1` / `2` | `!if` evaluates normally in the pre stage |
| `x='!if select(${flag}, 1, 2)'` | `1` / `2` | `select(...)` also works |

> To preserve the quoted style, you need **two layers of quotes**: the shell's `shlex` strips one layer first, and only the remaining YAML quotes decide the category.
> For example `name='"${base}"'` is text, while `name='${base}'` is a reference.

## overrides / apply_overrides - write after resolve

```python
cfg = StrataConfig.load("train.ac", overrides="epochs=800")

cfg = StrataConfig.load("train.ac")
cfg.apply_overrides("epochs=800")
```

The two are completely equivalent (the former is just syntactic sugar for the latter). Values are read as final YAML and **are no longer evaluated**:

| Form | Written value | Notes |
|------|----------|------|
| `epochs=800` | `800` | Written directly |
| `name='${base}'` | text `${base}` | References do not expand |
| `name='$ENV{HOME}'` | text `$ENV{HOME}` | Environment variables do not expand |
| `name='!expr 2 + 3'` | text `!expr 2 + 3` | Tag not recognized |
| `name='!include a.ac'` | text `!include a.ac` | Tag not recognized; degrades to a string |
| `optimizer='{type: SGD}'` | recursive merge | dict values are still merged |
| `optimizer='{__delete__: true}'` | delete key | `__delete__` still takes effect |
| `x='!if 1 if ${flag} else 2'` | text `!if 1 if ${flag} else 2` | Tag not recognized; use `preoverrides` if you need `!if` |

`!if` / `select(...)` are only evaluated in the `preoverrides` stage. Values of `overrides` / `apply_overrides`
are final YAML; writing `!if` only produces text. Use `preoverrides` when you need conditional selection.

**Derived values are not recomputed.** The `overrides="epochs=800"` above only changes `epochs`; `T_max` remains `600` from load time.
To change derived values, use `preoverrides`, or override them explicitly:

```python
cfg = StrataConfig.load(
    "train.ac",
    preoverrides="epochs=800",     # T_max -> 1600
    overrides="T_max=750",         # final T_max -> 750
)
```

## Format rules

| Rule | Example |
|------|------|
| Space-separated key/value pairs | `"lr=0.01  epochs=200"` |
| Use single quotes for string values containing spaces | `"name='Henry Jhon'"` |
| Use single quotes + YAML syntax for dict values | `"data='{bs: 64, lr: 0.01}'"` |
| Use single quotes + YAML syntax for list values | `"sizes='[256, 512]'"` |
| Numbers are automatically recognized as int/float | `"lr=0.001"` -> `float` |
| `true` / `false` recognized as bool | `"debug=true"` -> `True` |
| Values cannot be empty | `"x="` raises `ConfigParseError`; write `"x=null"` for `None` |
| **Always written in override mode** | Unconditionally overwrites existing values |

- Tokenization uses `shlex.split()` (spaces inside single quotes are preserved)
- post-stage values are parsed with `yaml.safe_load()`; on failure they remain strings
- pre-stage values are parsed by the source-text loader; failure raises `ConfigParseError`

Both pre and post stage values follow **YAML 1.1**, with the same rules as values written in files (includeoverrides only handles paths):

| Form | Written value | Notes |
|------|----------|------|
| `x=yes` | `True` | YAML 1.1 boolean |
| `x=010` | `8` | Octal |
| `x=1_000` | `1000` | Underscore separator |
| `x=1:30` | `90` | Sexagesimal |
| `x=1e3` | text `"1e3"` | No decimal point before the exponent |
| `x=08` | text `"08"` | Invalid octal, falls back to string |
| `x='"yes"'` | text `"yes"` | Two layers of quotes: shlex strips one, YAML quotes veto the type |
| `x='!!str yes'` | text `"yes"` | Explicit YAML tag |

For the complete value table see [Constraints - YAML Version Baseline and Types](constraints.md#yaml-version-baseline-and-types).

## Key path rules

Both stages share the same validation (`overrides.split_override_path`):

| Rule | Invalid example |
|------|----------|
| Separated by `.`; segments cannot be empty | `a..b=1`, `.a=1` |
| Must not contain `__XXX__` macro segments | `__meta__.x=1` |
| key must be a valid key (pure numbers / containing atom markers are rejected) | `12=x`, `1e3=x`, `a${b}=1`, `a$ENV{H}=1` |

> The override path itself is a string and **does not go through YAML 1.1 type parsing**. So `yes=x` / `0x10=x` /
> `010=x` / `1:30=x` / `08=x` all create the corresponding text keys and are not read as bool or int;
> only paths matching AC's pure-number grammar (`12=x`, `1e3=x`) are rejected.

## Errors

All errors inherit `StrataConfigError` and carry a category code; errors triggered by an override also carry `origin`:

| Attribute | Meaning |
|------|------|
| `code` | `ConfigErrorCode` enum, e.g. `PARSE` / `EXPRESSION` / `KEY` / `CIRCULAR_REF` |
| `origin` | The original override string that triggered the error; `None` for non-override errors |

| Scenario | Exception | code |
|------|------|------|
| Override syntax error / invalid path / value is not valid YAML | `ConfigParseError` | `PARSE` |
| A pre-stage value causes expression evaluation to fail | `ConfigExpressionError` | `EXPRESSION` |
| A pre-stage value references a nonexistent key | `ConfigKeyError` | `KEY` |
| A pre-stage value introduces a circular reference | `ConfigCircularRefError` | `CIRCULAR_REF` |

Pre-stage error messages append `(from preoverride '<raw>')` and preserve the original exception type:

```python
try:
    StrataConfig.load("train.ac", preoverrides="epochs=abc")
except StrataConfigError as exc:
    exc.code                    # ConfigErrorCode.EXPRESSION
    exc.origin                  # "epochs=abc"
```

## Typical scenarios

```bash
# In a training script: change values only, don't care about derived values
python train.py --override "optimizer.lr=0.001  training.epochs=100  data.batch_size=64"

# Need derived values to change too (e.g. the scheduler's T_max)
python train.py --preoverride "training.epochs=800"
```
