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

# Errors and Diagnostics

> Tier L4 Constraints | Prerequisites: [Quickstart](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) | Related: [Constraints](constraints.md) / [CLI](cli.md)

StrataConfig reports "cannot read" and "cannot compute" errors separately. All exceptions inherit
`StrataConfigError` and carry a stable `code`; type errors additionally have `ConfigTypeError`, and warnings use
`ConfigWarning`, which does not abort loading.

## Exceptions and warnings

| Name | Base class | `code` | Meaning |
|------|------|--------|------|
| `StrataConfigError` | `Exception` | `ERROR` | Base class of all errors |
| `ConfigParseError` | `StrataConfigError` | `PARSE` | File unreadable / YAML syntax error / invalid key / atom lexical error / `!if` syntax error / override syntax error |
| `ConfigIncludeError` | `StrataConfigError` | `INCLUDE` | `!include` target missing / sub-path does not exist / depth exceeded / true cycle |
| `ConfigCircularRefError` | `StrataConfigError` | `CIRCULAR_REF` | `${}` circular reference |
| `ConfigKeyError` | `StrataConfigError` | `KEY` | `${}` or `$ENV{}` not found and no default value |
| `ConfigExpressionError` | `StrataConfigError` | `EXPRESSION` | Expression is non-numeric / division by zero / wrong argument count / unknown function |
| `ConfigTypeError` | `ConfigExpressionError` | `TYPE` | Condition is not bool / comparison sides have different types / ordering is non-numeric / container comparison or container cond |
| `ConfigSerializeError` | `StrataConfigError` | `SERIALIZE` | `dump()` encountered a value YAML cannot represent |
| `ConfigWarning` | `UserWarning` | `type` | Non-fatal type diagnostic, currently used for non-bool operands of `and` / `or` |

`ConfigTypeError` is a subclass of `ConfigExpressionError`, so existing
`except ConfigExpressionError` handlers still catch type errors.

## Diagnostic fields

Every `StrataConfigError` instance may carry:

| Field | Meaning |
|------|------|
| `code` | `ConfigErrorCode` enum |
| `origin` | The original override string that triggered the error |
| `path` | Configuration key path, e.g. `("model", "lr")` |
| `stage` | `file` / `yaml` / `key` / `include` / `preoverride` / `resolve` / `override` / `dump` |
| `source_text` | The offending scalar / atom / expression source text |
| `expected` / `actual` | Expected type and actual type for type errors |

`ConfigWarning` uses the same set of fields. `with_context()` preserves these fields and can override them via arguments.

## Pipeline check matrix

| Stage | Check | What the message includes |
|------|------|--------------|
| File reading | Missing / permissions / encoding | Absolute path, errno |
| YAML parsing | Syntax, unknown tag | `file:line:column`, PyYAML problem, known tag list, `!!str` hint |
| key validation | Non-string / pure number / atom marker / `!if` tag | Original key, YAML type, line/column, quoting or renaming suggestion |
| atom scanning | Unclosed / empty atom / invalid path | Original atom, reason |
| include | Path, sub-path, depth, cycle | Requested path, resolved path, include chain, available keys |
| preoverride | token / path / value | `from preoverride '<raw>'`, `stage=preoverride` |
| resolve | Missing key / env / cycle / expression / condition | key path being resolved, original atom, did-you-mean |
| postoverride | token / path / value | `stage=override`; `!if` is not evaluated here |
| dump | Unserializable value | key path, type, `safe_mode=False` hint |

## Message format

Errors and warnings use the same structure:

```text
<summary: what was expected, what was found>
  at <key path> in <file>
  <source / condition / expression>
  hint / fallback: <how to fix>
```

### YAML syntax

```text
ConfigParseError: YAML parse error in 'train.ac' at line 1, column 10:
mapping values are not allowed here
  hint: if this is a ternary, write '!if a if cond else b'
```

### Unknown tag

```text
ConfigParseError: YAML parse error in 'train.ac' at line 3, column 8:
could not determine a constructor for the tag '!str'
  Known tags: !include, !expr, !text, !if. YAML's string tag is '!!str'.
```

### key

```text
ConfigParseError: Invalid key 'true': YAML reads it as a boolean.
Quote it ("'true': ...") to use it as text.
  at line 4, column 1 in 'train.ac'
  stage: key
```

### Missing key

```text
ConfigKeyError: Key 'mode' not found (referenced as ${mode};
while resolving 'x'); add a default (${mode:-<value>}) or define the key.
Did you mean 'model'?
  in train.ac
  stage: resolve
```

### List indexing

```text
ConfigKeyError: Index [2] out of range for 'sizes' (list length 2).
  in train.ac
  stage: resolve
```

```text
ConfigKeyError: Cannot index 'n' with [0]: expected list or tuple, got int.
  in train.ac
  stage: resolve
```

```text
ConfigKeyError: Cannot use key 'a' on list 'sizes'; use an integer index.
  in train.ac
  stage: resolve
```

```text
ConfigParseError: Invalid path 'sizes[1:2]' in '${sizes[1:2]}':
index '1:2' must be an integer.
```

```text
ConfigParseError: Invalid key 'a[0]': keys must not contain '['.
```

### include

```text
ConfigIncludeError: !include target not found: ./base.ac
(resolved to /data/base.ac; from '/data'; include chain: train.ac -> model.ac)
  stage: include
```

```text
ConfigIncludeError: !include sub-path 'data.nope' not found in './base.ac'
(resolved to /data/base.ac); available keys: a, b
  stage: include
```

### includeoverrides

```text
ConfigIncludeError: include override target not found: ./nope.ac
(matched './base.ac'; resolved to /data/nope.ac; from '/data')
  stage: include
```

```text
ConfigParseError: Invalid include override 'A'
  expected '<target>::<replacement>'.
  stage: include
```

```text
ConfigParseError: !include './base.ac': a list include override cannot be
combined with a sub-path ('data.model').
  stage: include
```

```text
ConfigWarning: include override target './nope.ac' matched no !include or root __base__.
  stage: include
```

`includeoverrides` errors happen before parse and do not carry `from preoverride`. Unmatched targets
only emit a warning and do not abort loading.

### Condition types

```text
ConfigTypeError: condition must be bool, got str 'qat'
  at 'model' in train.ac
  from '1 if ${key.params} else 0'
  expected: bool
  actual:   string
```

```text
ConfigTypeError: cannot compare int 1 with str '200' using '==':
both sides must have the same type
  at 'x' in train.ac
  from '1 if ${epochs} == "200" else 0'
```

```text
ConfigTypeError: comparison of list values is not supported yet
  at 'x' in train.ac
  from '1 if ${a} == ${b} else 0'
```

### Branch expressions

```text
ConfigParseError: expr() is empty.
```

```text
ConfigExpressionError: Non-numeric operand in expression: 'abc' from ${name}.
Only numbers and numeric-shaped strings can be operands.
```

`expr(...)` goes through the `!expr` channel and `text(...)` through the `!text` channel. Branch-level `!expr` / `!text`
prefixes are not supported, because writing another tag at the start of the then branch conflicts with `!if` (a YAML node can only have one tag).
Use `expr(...)` / `text(...)` uniformly.

### Numeric select

```text
ConfigExpressionError: Failed to parse expression
'select(${flag}, "a", "b")': unexpected token 'a'.
```

Numeric `select` only accepts numeric branches; for string branches write `!if select(...)`.

### `!if` syntax

```text
ConfigParseError: Invalid !if payload '1 if ${flag}': missing ' else '.
```

```text
ConfigParseError: Invalid !if payload 'select(${flag}, 1)':
select(...) takes exactly 3 arguments (condition, then, else), got 2.
```

```text
ConfigParseError: Branch-level !expr is not supported in this version;
use expr(...) or text(...) for branch-level expression control.
```

### override

```text
ConfigParseError: Invalid key '12': keys must not be pure numbers. ...
(from preoverride '12=x')
  stage: preoverride
```

```text
ConfigParseError: Invalid key '12': keys must not be pure numbers. ...
  stage: override
```

`overrides` / `apply_overrides` values are final YAML and are not re-evaluated. Writing `!if` is stored as plain
text and is not expanded; use `preoverrides` if you need expansion.

## Warning

Non-bool operands of `and` / `or` do not abort loading. They continue with Python truthiness while emitting
`ConfigWarning`:

```text
ConfigWarning: 'and' got non-bool operand int 1 on the right;
falling back to bool(1) = True
  at 'x' in train.ac
  from '1 if ${flag} and ${count} else 0'
  expected: bool
  actual:   number
```

Capturing:

```python
import warnings
from strata_config import StrataConfig, ConfigWarning

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    cfg = StrataConfig.load("train.ac")

for item in caught:
    if isinstance(item.message, ConfigWarning):
        print(item.message)
```

Promote to an exception:

```python
warnings.simplefilter("error", ConfigWarning)
```

`and` / `or` preserve short-circuiting: `false and ${missing}` and `true or ${missing}` do not evaluate the right side,
so neither a missing error nor a warning is produced.

## Troubleshooting order

1. Check `exc.code` / `exc.stage` to determine whether it is parsing, include, evaluation, or dumping.
2. Check `exc.path` to locate the key in the configuration.
3. Check `exc.source_text` against the original text.
4. For type errors check `expected` / `actual`, then inspect both sides of the comparison or the condition.
5. For `${}` missing-key errors check `Did you mean` and `while resolving`.
6. For `!if` syntax errors first check whether all three parts `then if cond else else` are present, and the YAML quote boundaries.
7. To attach extra values, use `exc.with_context(...)` or record `path` / `stage` in `try/except`.
