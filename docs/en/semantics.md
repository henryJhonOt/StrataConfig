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

# Semantic Model

> Tier L1 Concepts | Entry: [README](../../README.md) | Examples: [examples.md](examples.md)
>
> **Start here to understand StrataConfig.** This page only explains "how it works" and "how the parts relate", not the full signature of every API.
> For concrete syntax, parameters, and edge conditions, see the topic documents linked from the [Document Map](#6-document-map) at the end.

StrataConfig looks scattered - references, expressions, environment variables, includes, merges, deletions, attribute access, serialization.
But they are essentially different projections of **four semantic axes**; remember the four axes and everything else is syntax.

---

## 1. Data flow: how an `.ac` file becomes a configuration object

Four main stages, plus an optional include-replacement pre-step; each stage answers exactly one question:

```
experiment.ac
     |
     |  (0) includeoverrides (optional)  -- "which include files to swap"
     |     - target::replacement / target::[file1, file2]
     |     - __base__::[...] replaces root file only
     v
     |  (1) AcParser  -- "how the files are assembled"
     |     - !include / __base__ recursively fetch and merge other files
     |     - same-named keys merge recursively
     |     - YAML 1.1 first determines scalar types, then validates keys (non-string / pure number / atom marker / !if tag -> error)
     |     - strip __XXX__ macros
     |     - each scalar remembers its own (text, style, tag)
     v
  raw dict        <- still contains "${lr}", "$ENV{HOME}", expressions
     |
     |  (2) preoverrides (optional)  -- "what CLI wants to change before evaluation"
     |     - values read as source text, same semantics as values written in files
     |     - written before Resolver, so derived values are recomputed
     v
  raw dict        <- CLI values merged in, still contains "${}" and expressions
     |
     |  (3) Resolver  -- "how ${} is computed"
     |     - builds a node tree; each scalar gets its category **when the tree is built** (based only on text/style/tag)
     |     - depth-first evaluation, node states pending -> busy -> done
     |     - atom values are substituted into AST leaves; reaching a busy node again = circular reference
     v
  resolved dict      <- all final values, no "${}" remains
     |
     |  (4) StrataConfig  -- "how to read and write"
     |     - on write, wraps mappings as StrataConfig
     |     - reads return live nodes (no copy)
     |     - overrides (optional) written last here, not evaluated again
     v
  cfg.safe_get("optimizer.lr")
```

| Stage | Module | Responsibility | Detailed docs |
|------|------|------|----------|
| (0) include replacement | `include_overrides.py` + `parser.py` | replace include targets | [include.md](include.md) |
| (1) parsing | `parser.py` + `scalar.py` + `tokens.py` | `.ac` text -> raw dict | [include.md](include.md) |
| (2) pre-overrides | `overrides.py` + `pipeline.py` | CLI values -> raw dict (source-text semantics) | [cli.md](cli.md) |
| (3) evaluation | `resolver.py` + `strategies.py` + `atoms.py` + `calculator.py` | raw dict -> resolved dict | [syntax.md](syntax.md) |
| (4) hosting | `config.py` | read/write, wrapping, serialization, post-overrides | [core-api.md](core-api.md) |
| - | `pipeline.py` | chains (0)->(3) | [maintenance.md](maintenance.md) |
| - | `exceptions.py` | unified exception hierarchy + `ConfigErrorCode` | [core-api.md](core-api.md) |

> **YAML 1.1 is the single source of literal types.** AC does not reinterpret types YAML has already read:
> `yes` / `on` / `off` are bool, `010` is octal `8`, `1_000` is `1000`, `1:30` is `90`,
> `1e3` is a string, `08` is a string. The `%YAML 1.2` directive does not change this behavior.
> Full table in [Constraints - YAML Version Baseline and Types](constraints.md#yaml-version-baseline-and-types).

Exceptions all inherit `StrataConfigError`, divided by the stage where they occur:

| Exception | `code` | Raised by | When |
|------|--------|------|------|
| `ConfigParseError` | `PARSE` | `parser.py` / `overrides.py` / `atoms.py` / `tokens.py` | File unreadable / YAML syntax error / invalid key / override syntax error / unclosed atom |
| `ConfigIncludeError` | `INCLUDE` | `parser.py` | `!include` target missing, sub-path does not exist, depth exceeded, true cycle |
| `ConfigCircularRefError` | `CIRCULAR_REF` | `resolver.py` | `${}` circular reference |
| `ConfigKeyError` | `KEY` | `resolver.py` | `${}` or `$ENV{}` not found and no default value |
| `ConfigExpressionError` | `EXPRESSION` | `calculator.py` | Expression is non-numeric, division by zero, wrong argument count, unknown function |
| `ConfigTypeError` | `TYPE` | `typecheck.py` / `calculator.py` | Condition is not bool, comparison sides have different types, ordering is non-numeric, container comparison/container cond |
| `ConfigSerializeError` | `SERIALIZE` | `config.py` | `dump()` encountered a value YAML cannot represent |

> The dividing line is "**lexical/structural**" versus "**evaluation**": things that cannot be read are `ConfigParseError`,
> things that can be read but cannot be computed are `ConfigExpressionError`. Neither line degrades silently.
> Each exception instance may also carry `origin` (the override string that triggered the error), see [CLI](cli.md).

`ConfigWarning` is not an exception and does not abort loading. It is currently only used for non-bool operands of `and` / `or`:
continue with Python truthiness while emitting a warning carrying `path` / `stage` / `source_text` / `expected` / `actual`.
Use `warnings.simplefilter("error", ConfigWarning)` to promote it to an exception.
Full diagnostic table in [Errors and Diagnostics](errors.md).

> **Stages are one-way.** After (3) there are no more `${}`; after (4) there is no more parsing.
> This means `safe_set` / `apply_overrides` changing a key **does not** re-evaluate expressions that depend on it;
> to change a value before evaluation, use `load(..., preoverrides=...)`.

---

## 2. The four semantic axes

### Axis (1) When evaluation happens - computed once at `load()` time

All `${}`, `$ENV{}`, expressions, and interpolations are fully evaluated during `StrataConfig.load()`. Afterwards:

- Referrers receive the **snapshot value at that time**, not a live link
- `cfg.safe_set("lr", 0.5)` **does not** update `warmup: ${lr} * 2`

Forward references are supported (reference before definition); circular references raise `ConfigCircularRefError`.

`load(..., preoverrides="k=v")` writes **before** evaluation; values are read as source text, so references/expressions expand as usual
and derived values are recomputed as well. `load(..., overrides=...)` and `apply_overrides(...)` write **after** evaluation;
values land as-is and are not recomputed. See [CLI](cli.md).

| Form | Meaning |
|------|------|
| `${key}` / `${a.b.c}` | Take a value, **preserving the original type** |
| `${key:-default}` | Use the default when missing; the default is parsed as a **value** and carries a type (`:-5` is int, `:-0.0` is float) |
| `${12}` | Numeric literal atom (since pure-number keys are forbidden, it is never a lookup) |
| `${list[0]}` / `${list[-1]}` | list / tuple indexing, read-only |
| `$ENV{VAR}` | Take an environment variable; the value is a string, there is no default mechanism, missing raises an error |
| `${a} + ${b} * 2` | Numeric expression; the result is always a number |
| `output/${name}_v2` | Concatenation; the result is a string |
| `$$` | Escape: `$${x}` is the literal `${x}` |
| `!expr` / `!text` | Explicitly select a channel (the only way to trigger arithmetic/force text when there is no atom) |
| `!if A if C else B` | Ternary selection; the condition is bool, returns the **original type** of the selected branch |
| `select(C, A, B)` | Function form; inside `!if`, branches can be any value; in numeric expressions only numbers are accepted |

> Expressions **only do numeric computation**. Non-numeric operands raise `ConfigExpressionError` and never degrade to text.
> **Quotes** (`'`/`"`/`|`/`>`) declare "this is text": they ensure the arithmetic branch never applies,
> but **do not affect** `${}` expansion (nor `$$` escaping).

### Axis (2) Who wins a conflict - recursive merge

No matter where the conflict comes from, the rule is the same: **the latter is recursively merged into the former, overwriting only same-named subfields.**

| Conflict source | Rule |
|----------|------|
| YAML duplicate keys | The latter is recursively merged into the former |
| `__base__` list entries | Recursively merged from left to right |
| Content expanded from `!include` | Same as above (include just means "put that file's content here") |
| `safe_set(..., mode="override")` | Same as above |
| `safe_set(..., mode="default")` | Written **only** when the key is missing |
| `load(..., preoverrides="k=v")` | First written into the raw dict with source-text semantics, then resolved |
| `apply_overrides("k=v")` | Equivalent to `safe_set(mode="override")` |
| `load(..., overrides="k=v")` | Equivalent to calling `apply_overrides` after `load()` |

Three exceptions/additions:

- **`list` is always replaced as a whole**, never merged element by element - the only non-recursive place
- **`__delete__: true`** deletes the whole key; when it appears together with other fields, it "clears first, then writes"
- **`__XXX__` macros** are **scope boundaries**: they belong only to the current file and do not propagate across `!include`

> File-level and runtime share the same `utils.deep_merge`. To change merge behavior, change that one place.

### Axis (3) Copy or reference - what you read is a live node

`safe_get` and attribute access return **the very object stored in the tree**, without any copy.

```python
cfg.safe_get("opt").safe_set("lr", 0.5)   # propagates to root at any depth
cfg.opt is cfg.safe_get("opt")            # -> True
```

Request an independent copy explicitly: `copy.deepcopy(...)` or `to_dict()`.

| What you want to do | Use |
|----------|--------|
| Read a value/subtree | `safe_get` / `cfg.a.b` (live node) |
| Get an independent copy you can modify | `copy.deepcopy(...)` |
| Get a plain dict (to feed another library) | `to_dict()` |

> `to_dict()` only unwraps mapping / `list` / `tuple`; for opaque types it **shares** rather than copies, and only `deepcopy` fully isolates.

### Axis (4) Which types are recognized - mappings navigable, the rest as-is

On write, `_wrap()` dispatches by type; this is the **only** wrapping entry point:

| Input | Stored as | Notes |
|------|--------|------|
| `Mapping` (any implementation: `dict` / `OrderedDict` / `defaultdict` / `MappingProxyType` / custom) | `StrataConfig` | Navigable by dot-path |
| `list` | New `list` | Elements recursively wrapped |
| `tuple` / namedtuple | New container of the same type | Elements recursively wrapped; other tuple subclasses have no general constructor and are stored as-is |
| Other (number / `str` / `set` / `bytes` / dataclass / custom class / custom Sequence) | As-is | **Opaque**: stored by reference, never rewritten |

Two corollaries:

- Opaque types are **shared** in `to_dict()`; modifying them modifies the configuration
- If an opaque type cannot be represented in YAML (dataclass / custom class / `frozenset`), `dump()` raises `ConfigSerializeError` (the error points out which key); `dump(safe_mode=False)` can write it, but emits `!!python/object` tags

---

## 3. Feature -> axis mapping

When unsure which axis owns a feature, consult this table:

| Feature | Essence | Axis |
|------|------|-----|
| `${key}` / `${a.b}` / `${k:-default}` | Reference value retrieval | (1) |
| `+ - * / // % **` / unary `+ -` / `min` `max` `abs` `round` `floor` `ceil` | Reference + numeric evaluation | (1) |
| `$ENV{VAR}` | Reference value retrieval (source is the environment) | (1) |
| `"text ${a} ${b}"` | Reference value retrieval + concatenation | (1) |
| `$$` | Lexical escaping (**before** category determination) | (1) |
| `!expr` / `!text` | Explicitly select a channel | (1) |
| `!include` / `__base__` | File-level merge | (2) |
| YAML duplicate keys | File-level merge (same mechanism) | (2) |
| `__delete__` | Deletion directive | (2) |
| `__XXX__` macros | Scope boundary (file-private) | (2) |
| `safe_set` / `apply_overrides` / `load(overrides=...)` | Runtime merge | (2) |
| `load(preoverrides=...)` | Pre-evaluation merge (source-text semantics) | (1) |
| `safe_get` / `cfg.a.b` | Reading | (3) |
| `to_dict` / `dump` / `deepcopy` / `==` | Explicit export and isolation | (3) |
| `_wrap` / `_unwrap` | Type normalization | (4) |

---

## 4. The six most easily confused things

1. **"Parse once" != configuration is read-only.** `${}` is computed only once at `load()`, but keys themselves can be changed at any time.
   The difference is: changing a key **does not** re-evaluate expressions depending on it.

2. **File-level merge and runtime merge use the same rules.** `__base__` merging, YAML duplicate keys, and `safe_set`
   all share `deep_merge`. Learn one and you learn all three.

3. **"safe" in `safe_get` means key absence, not copy protection.** Like `dict.get`: a missing path returns
   `default` instead of raising. Reading itself makes no copy.

4. **`__XXX__` macros are scope boundaries, not syntax sugar.** They guarantee "this key belongs only to this file", so
   anchors defined in `__anchors__` do not pollute files that include it.

5. **`__delete__` is a control field, not data.** It is consumed during merging and never appears in the result.

6. **`list` is the only container not merged recursively.** Mappings deep-merge; `list` replaces as a whole.

---

## 5. Classification rules (once heuristics, now a total function)

A scalar's **category** is determined only by its own three attributes: `(text, style, tag)`.
Values it references **do not participate** in the decision - data cannot change syntax.

| Category | Result |
|------|------|
| `literal` | Whatever YAML gives, as-is |
| `ref` | The referenced value itself, **type preserved** |
| `template` | Fragments and atoms concatenated into a string |
| `expression` | Numeric: a number if computable, otherwise an error |
| `ternary` | Conditional selection: strict condition, only the selected branch is evaluated |

Decision order (stop on first match):

1. Not a string -> `literal`
2. Scan atoms (lexical errors at this step directly raise `ConfigParseError`)
3. `!text` -> `template`
4. `!expr` -> `expression` (parse failure raises)
5. `!if` -> `ternary` (payload parse failure raises)
6. No atoms at all -> `literal`
7. The whole string is one atom -> `ref`
8. Unquoted AND fully matches expression grammar AND has at least one operator node -> `expression`
9. Otherwise -> `template`

Key points: **`style` is only looked at in step 8**, and quotes only veto that branch. Therefore

- `"${a}"` is still a type-preserving reference
- `2 + 3` is a **literal** (step 6 matches first); to make it equal 5 you must write `!expr 2 + 3`
- `"${dir}/${name}"` is path concatenation; the same value without quotes has the shape of division, and the operands are strings, so it raises an error

"Whatever YAML gives" in step 1 refers to the result of **YAML 1.1**, not StrataConfig guessing again:
`yes` / `on` are already bool, `010` is already int `8`, `1e3` / `08` are already strings.
AC only continues to scan `${}` / `$ENV{}` and expressions on strings, and never rewrites a YAML string into a number.

`!if` conditions are strict and branches are lazy: the condition must be bool, both sides of a comparison must have the same type, with `int` / `float` both belonging to
`number`; only the selected branch is evaluated. Branch-level `expr(...)` / `text(...)` reuse the
`expression` / `template` channels respectively. `and` / `or` preserve short-circuiting; non-bool operands produce
`ConfigWarning` without aborting loading. Details in [Constraints](constraints.md#ternary-selection-and-type-rules).

**No heuristics, no "guessing".** To force text, add quotes or `!text`; to force an expression, add `!expr`.
If an "expression did not take effect", check steps 6 / 7 / 8 above; no need to read the code.
Full grammar in [syntax.md](syntax.md).

---

## 6. Document map

Documents are ordered by **learning order**: get running first, then daily use, then edge cases; reference pages are consulted as needed:

| Order | Document | Answers |
|------|------|----------|
| 1 | [README](../../README.md) | What this is, how to install, 5-minute quickstart |
| 2 | [quickstart.md](quickstart.md) | First config, load, read, override, first ternary |
| 3 | [basics.md](basics.md) | Daily 80%: values, keys, `${}`, templates, simple expressions, simple ternaries, include, CLI |
| 4 | [advanced.md](advanced.md) | Full expressions/functions, advanced ternary forms, include edge cases, overrides, dump, diagnostics |
| 5 | **this page** | Why it is designed this way, data flow, four semantic axes |
| 6 | [examples.md](examples.md) | Valid/invalid examples, in three tiers by commonality |
| 7 | [syntax.md](syntax.md) | Complete syntax reference |
| 8 | [include.md](include.md) / [cli.md](cli.md) / [core-api.md](core-api.md) | include / overrides / API reference |
| 9 | [constraints.md](constraints.md) / [errors.md](errors.md) | Edge cases, errors and warnings |
| 10 | [maintenance.md](maintenance.md) | Changing code: design patterns, modules, extension points |

All examples in `examples.md` are loaded and verified directly by tests, so they can be copied verbatim. When unsure which document to read, start from
`quickstart.md` and read in order; when you need details, jump to the corresponding reference page.

> One-sentence division of labor: **this page explains "why and relationships"; all other documents explain "how exactly to write it".**
