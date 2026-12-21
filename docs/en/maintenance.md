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

# Maintenance Guide

> Level L5 Maintenance | Prerequisites: [Quick Start](quickstart.md) / [Basics](basics.md) / [Advanced](advanced.md) / [Semantics Model](semantics.md) | This page is for people who change code.

This document is for developers and explains the design pattern, core logic, and extension points of each module.

## Table of Contents

- [Module Overview](#module-overview)
- [Calculator - Interpreter Pattern](#calculator---interpreter-pattern)
- [Parser - Builder Pattern](#parser---builder-pattern)
- [Strategies - Strategy Pattern](#strategies---strategy-pattern)
- [Resolver - Visitor Pattern](#resolver---visitor-pattern)
- [Pipeline - Chain of Responsibility Pattern](#pipeline---chain-of-responsibility-pattern)
- [StrataConfig - Facade Pattern](#strataconfig---facade-pattern)
- [Common Extension Tasks](#common-extension-tasks)

---

## Module Overview

```
StrataConfig.load("config.ac")
        |
        v
+----------------------------------------------------+
| Pipeline (Chain of Responsibility)                 |
|                                                    |
|  +----------+    +-----------+                     |
|  | AcParser | -> | Resolver  | -> StrataConfig       |
|  | (Builder)|    | (Visitor) |   (Facade)          |
|  +----------+    +-----------+                     |
|       |               |                            |
|       v               v                            |
|  PyYAML          node tree: _ScalarNode ...        |
|  _AcLoader        each scalar node is classified once |
|  scalar.py              |                          |
|  (text/style/tag)       v                          |
|                    ValueClassifier                 |
|                  +---------+---------+             |
|                  |         |         |             |
|              Literal      Ref     Template         |
|             Strategy   Strategy   Strategy         |
|                           \         /              |
|                       ExpressionStrategy           |
|                              |                     |
|                              v                     |
|                         Calculator                 |
|                        (Interpreter)               |
+----------------------------------------------------+
```

| Module | Pattern | One-line summary |
|--------|---------|------------------|
| `scalar.py` | - | Scalar `(text, style, tag)` carrier (the foundation of the value layer) |
| `atoms.py` | - | `${}` / `$ENV{}` lexing: scanning, `Part` / `Atom`, numeric literals |
| `calculator.py` | Interpreter | `Part` sequence -> AST -> number; conditional subgrammar and the `select` special form |
| `textscan.py` | - | Shared character-level scanning: atom spans, quote skipping, bracket depth (used by `ternary`) |
| `typecheck.py` | - | Type grouping, strict comparison, `ConfigTypeError` / `ConfigWarning` |
| `select.py` | - | `SelectSpec` and the shared lazy selection core |
| `ternary.py` | - | `!if` payload: infix / `select(...)` / nesting / branch parsing |
| `include_overrides.py` | - | include target replacement: parsing, matching, path resolution, unused state |
| `parser.py` | Builder | `.ac` file -> raw dict |
| `strategies.py` | Strategy | Classification (total function) + evaluation by category |
| `resolver.py` | Visitor | Build node tree, assign categories, evaluate depth-first |
| `tokens.py` | - | Key validation and macro detection |
| `overrides.py` | - | CLI override string parsing, path validation, writing into the raw dict |
| `pipeline.py` | Chain of Responsibility | Chain parse -> preoverrides -> resolve |
| `serialize.py` | - | YAML dump and safe-mode scan for unrepresentable paths |
| `config.py` | Facade | The single public entry point (+ post-overrides) |

The dependency direction is unidirectional: `scalar` / `atoms` know nothing about the layers above, `calculator` / `textscan` only know `atoms`, `strategies` only know `calculator` + `atoms`, `resolver` assembles them, and `serialize` only depends on `exceptions`. Every step of the value layer can be tested on its own without a real tree (see `tests/test_calculator.py`, `tests/test_strategies.py`).

> The pattern names in the table describe the role each module plays; the implementation is intentionally lightweight. `Pipeline` is a sequence of helper calls rather than an abstract handler chain; `AcParser` is a PyYAML Loader subclass with recursive include handling rather than a separate builder API; `Resolver` is a demand-driven node tree with a three-state machine rather than classic Visitor double dispatch.

---

## Calculator - Interpreter Pattern

### Design Philosophy

Four-stage pipeline: **lexing -> recursive descent -> AST -> evaluation**. Parsing and evaluation are **deliberately split into two phases**: a value is parsed only once, and afterwards the atom's **value** is substituted into the leaves of the AST. Referenced values never re-enter the lexer; this is why injection is structurally impossible - a value such as `"* 2"` cannot change the shape of the surrounding expression.

```
"abs(-5) + 3 * 2"                 ${a} + ${b} * 2
        |                                |
        v                                v
  tokenize_parts()                tokenize_parts()
        |                          each atom takes one ATOM token
        v                                |
  _Parser.parse()   <- recursive descent, see module docstring for the grammar
        |                                |
        v                                v
      AST ---------------------------> evaluate(node, resolve_atom)
                                             |
                                             |-- to_number(value, atom)  value substituted into leaf
                                             |-- _apply_binary / _apply_power
                                             |-- _apply_function
```

The benefit of separating them is direct: syntax errors can be reported **at parse time** (independently of data), so classification is decidable; evaluation only needs to handle "can this value act as a number?".

### How to Add a New Function

Only **one place** needs to change - the `_FUNCTION_SPECS` dictionary:

```python
# calculator.py
# name -> (callable, min_args, max_args or None for variadic)
_FUNCTION_SPECS: Dict[str, Tuple[Any, int, Optional[int]]] = {
    "min": (min, 1, None),
    "max": (max, 1, None),
    "abs": (abs, 1, 1),
    "round": (round, 1, 2),
    "floor": (math.floor, 1, 1),
    "ceil": (math.ceil, 1, 1),
    # new: a single line is enough
    "sqrt": (math.sqrt, 1, 1),
}
```

`FUNCTION_NAMES` and `Calculator.FUNCTION_MAP` are both derived from this table, and argument count checking applies automatically; **no other code needs to change**.

### Special Case: Single-Argument Identity Functions

`min(x)` and `max(x)` with a single argument are equivalent to the identity function `x`, but Python's `min(5)` tries to iterate over `5`, causing `TypeError`. Therefore `_apply_function` short-circuits these two names separately (see the `count == 1` branch).

### How to Add a New Operator

Change the grammar layer, four places in total:

1. `_lex_fragment` - turn the character (or two-character sequence) into `TokenType.OP`
2. `_add` / `_mul` / `_unary` / `_power` - insert it at the right precedence level
   (`_power` is right-associative; the exponent position calls `_unary` to support `2 ** -1`)
3. `_apply_binary` - implement the operation and **handle degenerate cases explicitly** (division by zero, etc.)
4. `test_calculator.py` - add cases for precedence and degenerate cases

### Key Constraints

- **Numeric operations only**: operands are normalized by `to_number`, which accepts only `int` / `float` / strings in numeric form; `bool` is **explicitly rejected** (Python's `True == 1` is a trap, not a feature)
- **No implicit fallback**: if the expression cannot be evaluated, `ConfigExpressionError` is raised; "treat it as text when it cannot be evaluated" does not exist
- An unquoted `${dir}/${name}` shape is division with string operands -> it errors **at evaluation time**.
  There is no room to "guess intent from content": quote the value to concatenate a path; the criterion lives in `strategies.py`

---

## Parser - Builder Pattern

### Design Philosophy

`AcParser` **incrementally builds** a `.ac` file into a raw dict. Each step is an independent transformation with a fixed order:

```
read file -> YAML parse -> __base__ merge -> macro strip -> return
```

### Architecture

```
parse_ac(path)
    |
    v
_parse_file(path, _depth, _max_depth)
    |
    |-- 1. cycle detection (_include_stack)
    |-- 2. read file
    |-- 3. YAML parse (_AcLoader + !include constructor)
    |-- 4. __base__ handling (deep_merge recursive merge)
    |-- 5. macro stripping + __delete__ stripping
    |-- return
```

### PyYAML Integration

- `_AcLoader` inherits from `yaml.SafeLoader` and holds a back-reference to `AcParser` (`loader._parser`)
- `_construct_mapping` overrides the default mapping constructor: keys first pass through `tokens.validate_key` (non-string / pure numeric / contains atom marker -> `ConfigParseError`), duplicate keys are **recursively merged** (`deep_merge`)
- `_construct_str` is the scalar constructor: it turns every scalar into `scalar.make_scalar(value, node.style)`, so **style is preserved into the value layer**. This is the foundation of the entire refactoring - the value layer looks at this to decide quoting, instead of guessing whether quote characters appear in the text
- `_make_tag_constructor(tag)` generates constructors for `!expr` / `!text`: they accept only **scalar** nodes; all other shapes raise directly
- `_include_constructor` is the tag handler for `!include`, recursively calling `_parse_file`; it supports two forms:
  - `!include <path>` - attach the whole file
  - `!include [<path>, <dotted.key.path>]` - extract only a substructure (`_extract_sub_path`)

### YAML Version Baseline (1.1)

- **PyYAML implements only YAML 1.1.** It has no YAML 1.2 mode; the `%YAML 1.2` directive only passes the major version check, and YAML 1.1 implicit resolvers are still used afterwards.
- Therefore `yes` / `on` / `off` are bool, `010` is octal `8`, `1_000` is `1000`, `1:30` is `90`, `1e3` / `08` are strings, and `2016-10-16` is a date. The AC layer does not reinterpret these types.
- **Do not "fix" this to 1.2 by replacing implicit resolvers.** That is simulation, not compliance; it would also invalidate the contracts of `tests/samples/01_literals.ac`, `tests/test_value_spec.py`, and `docs/en/examples.md` together.
- When YAML 1.2 is genuinely needed, the approach is to switch parsers (e.g. ruamel.yaml) and re-audit the scalar / key contracts; this is not a configuration option, nor a local patch.
- When changing key rules, four places must be updated in sync: `tokens.validate_key`, `tests/samples/errors/`, `docs/en/constraints.md`, `docs/en/examples.md`; the latter two are directly verified by `tests/test_docs_examples.py`.

### `parse_scalar_text` - YAML Round-Trip for Default Values

The default in `${key:-default}` is **a value**, not a string. It is run through YAML again using `_ScalarTextLoader` (a `SafeLoader` subclass, also with `_construct_str` registered):

| default text | parse result |
|--------------|--------------|
| `5` | `int` 5 |
| `0.0` | `float` 0.0 |
| (empty) | `None` |
| `[1, 2]` | `list` `[1, 2]` |
| `"1 + 2"` | quoted **text** `1 + 2` |

So `${nope:-5}` and `${nope:-0.0}` have different types, while `${nope:-"1 + 2"}` is not evaluated.


### Paths and Cycle Detection

- **Paths**: `_resolve_include_path` resolves every non-absolute path (with or without `./`) relative to the **current config file**; only paths starting with `/` are global, independent of cwd
- **Cycle detection**: `_include_stack` records the current include chain; if a file is already in the chain -> `ConfigIncludeError`. Non-nested duplicate includes (the same file attached under multiple different keys) are each fully expanded and are not deduplicated

### How to Add a New YAML Custom Tag

```python
# 1. define the constructor
def _my_tag_constructor(loader: _AcLoader, node):
    value = loader.construct_scalar(node)
    return process(value)

# 2. register
_AcLoader.add_constructor("!mytag", _my_tag_constructor)
```

### Macro Isolation Mechanism

`__XXX__` keys are removed by `_strip_macros` before each `_parse_file` level returns. The filter function is `tokens.is_macro_key()`. A key is treated as a macro if it matches `__*__` and has length >= 4.

---

## Strategies - Strategy Pattern

### Design Philosophy

Different values need different evaluation algorithms, but the caller (Resolver) should not care about the details. `ValueClassifier.classify(value)` returns a `Classification` that already holds the category, text, `Part` sequence, AST, and atoms; `DEFAULT_STRATEGIES[category]` (a read-only mapping) picks the corresponding strategy to execute.

**Key property: classification is a total function and depends only on `(text, style, tag)`.**
It does not consult scope, does not look at referenced values, and does not guess anything. Therefore classification can be computed once **when building the tree**, and the same text has the same category in every configuration.

### Classification Rules (in order, first match wins)

| # | Condition | Category | Strategy |
|---|-----------|----------|----------|
| 1 | Not a string | `literal` | `LiteralStrategy` |
| 2 | Scan atoms (lexical errors are reported here as `ConfigParseError`) | - | - |
| 3 | `!text` | `template` | `TemplateStrategy` |
| 4 | `!expr` | `expression` | `ExpressionStrategy` (parse failure raises immediately) |
| 5 | `!if` | `ternary` | `TernaryStrategy` (payload parse failure raises immediately) |
| 6 | No atoms at all | `literal` | `LiteralStrategy` |
| 7 | The whole string is one atom | `ref` | `RefStrategy` (type-preserving) |
| 8 | Unquoted and fully matches the expression grammar and has at least one operation node | `expression` | `ExpressionStrategy` |
| 9 | Everything else | `template` | `TemplateStrategy` |

Three easy pitfalls:

- **`style` is consulted only at step 8** - quoting only vetoes the expression branch, not the reference at step 7 (`"${a}"` is still a type-preserving reference)
- **Step 6 comes before step 8** - `2 + 3` has no atom, so it is a **literal**; to make it equal 5 you must write `!expr`
- **Lexical errors at step 2 are never exempted** - `"${a"` is `ConfigParseError` even inside quotes; a misspelled atom is a typo, not text

### How to Add a New Strategy

1. Subclass `BaseValueStrategy` and implement `apply(self, classification, resolve_atom)`
2. Add a new `CATEGORY_*` constant and add a decision branch in `ValueClassifier.classify()`
3. Call `strategies.register_strategy(category, strategy)` and add cases to `test_strategies.py`
   (`DEFAULT_STRATEGIES` is a read-only mapping updated through that function)

### Escaping and Escape Sequences

`$$` is the **only** escape and is handled lexically in `atoms.scan` (that is, **before** classification):

| input | after scanning | result |
|-------|----------------|--------|
| `$${name}` | `$` + `{name}` text | literal `${name}` |
| `$$ENV{H}` | `$` + `ENV{H}` text | literal `$ENV{H}` |
| `$HOME` | as-is | ordinary characters (`{` does not follow) |

Escaping also applies to `literal`: step 5 returns `"".join(parts)` rather than the raw text, so `$${name}` (no atom) yields `${name}` rather than `$${name}`.

---

## Resolver - Visitor Pattern

### Design Philosophy

First **build the raw dict into a node tree** (`_MapNode` / `_SeqNode` / `_ScalarNode`), then evaluate depth-first.
The **visitor** (Resolver) is separated from the visited elements (nodes): nodes only manage their own state, while the Resolver provides scope, strategies, and atom lookup.

When the tree is built, every scalar is **already classified** (`_ScalarNode` holds a `Classification`) and is not reclassified afterwards.

### Node State Machine

```
_PENDING --resolve()--> _BUSY --done--> _DONE
                          |
                          | a second resolve() arrives here
                          v
                 ConfigCircularRefError
```

| State | Meaning |
|-------|---------|
| `_PENDING` | Not computed yet. Forward references work by computing a node on demand when it is reached |
| `_BUSY` | Being computed. Reaching a `_BUSY` node means a cycle (including self-reference) |
| `_DONE` | Finished; `_value` is the result; asking again yields the same result |

On evaluation failure the node **reverts to `_PENDING`** (see the `except` branch of `_Node.resolve`), so a failed attempt does not leave an error state permanently in the tree.

### Lookup Rules

Scope is not a dict stack but "**the node making the request + its parent chain**":

```python
# scopes = [asking_scalar, asking_scalar.parent, ..., root]

# lookup ${name} (single segment):
#   1. Starting from asking.parent, walk the parent chain inside -> out for a map child with the same name
#   2. If the matching candidate is asking itself, record self_only = True and skip it, continuing outward
#      (this is how optimizer.lr: ${lr} can read an outer lr)
#   3. If nothing matches: use default if present; otherwise report a cycle if self_only, else ConfigKeyError

# lookup ${a.b.c} (dotted):
#   absolute path, walk from the root, do not use the scope chain
```

On a dotted path, when an intermediate node is itself a reference, its value is resolved first and the walk continues in the resolved container (`_DoneNode`). Therefore `optimizer.lr: ${optimizer.lr}` is a **true self-reference** and reports a cycle.

### Environment Variable Snapshot

At the start of `resolve_all()`, `dict(os.environ)` is captured once and shared by the whole tree. The same variable cannot be inconsistent within one load (I5 determinism).

### Error Messages

- `_decorate` appends the source file path to any `StrataConfigError` (`... (in /path/config.ac)`) and **preserves the exception type**. It is implemented with `exc.with_context(...)`, which keeps both `code` and `origin`; re-raising uses `raise ... from exc` to preserve the original traceback chain
- Diagnostic fields (`stage` / `path` / `source_text` / `expected` / `actual` / `origin`) are passed as keyword arguments to the exception constructors, never assigned after construction; the same applies to `ConfigWarning`
- Errors from pre-overrides (`preoverrides`) get `(from preoverride '<raw>')` appended by `Pipeline`, and `origin` is set to the original override string
- The path is passed in by `Pipeline` via `Resolver(source_path=...)`
- `to_number` errors point out **which atom supplied the value**, instead of merely saying "illegal operand"

---

## Pipeline - Chain of Responsibility Pattern

### Design Philosophy

Each Stage is an independent processing unit: input -> output -> next Stage. Adding a new Stage only requires inserting it into the call chain.

### Current Stages

```
AcParser.parse(path)
  -> overrides.apply_to_raw(raw, preoverrides)      # optional, source-text semantics; resolving happens afterwards
  -> resolve_all(raw)
  -> return resolved dict

# after resolve, handled by StrataConfig.load:
StrataConfig(resolved) -> apply_overrides(raw)   # optional, final-value semantics
```

`preoverrides` must run before `Resolver`; this is the only reason it can make derived values recompute: once `resolve_all` starts, source text has become values, and anything written later can never be evaluated again.

### How to Add a New Stage

```python
class Pipeline:
    def run(self, path):
        raw = self._parser.parse(path)
        resolver = Resolver(source_path=path)
        resolved = resolver.resolve_all(raw)
        validated = self._validate(resolved)   # new
        return validated
```

---

## StrataConfig - Facade Pattern

### Design Philosophy

Users only touch `StrataConfig`; internally `Pipeline` -> `AcParser` -> `Resolver` -> `Strategies` -> `Calculator` are all hidden. API design principles:

- **Read**: `safe_get` or `cfg.key1.key2` attribute-style access; when hitting a mapping, returns **the same `StrataConfig` stored in the tree** (no copy, see "Alias semantics of reads" below)
- **Write**: `safe_set` / `cfg.key = value` - override / default modes; assigning to a dict in override mode **recursively merges** (see `deep_merge` below); deletion uses `__delete__: true`
- **Delete**: `safe_delete` - silent no-op; `safe_set("k", {"__delete__": true})` - delete an entire key at runtime
- **CLI**: `apply_overrides` - string parse -> YAML -> `safe_set`
- **Serialization**: `to_dict()` -> plain dict; `dump(path)` -> write to file; `deepcopy` supported

### Wrapping on Write

All write paths (`__setitem__`, `update`, `__init__`, `safe_set`, `apply_overrides`, `_merge_*`) automatically call `_wrap` for recursive wrapping. An unwrapped mapping never appears in `self.data`.

`_wrap` is the **only** wrapping entry point (new write APIs must go through it), and dispatches by type:
- `StrataConfig` -> returned as-is (already wrapped)
- `Mapping` (`dict` / `OrderedDict` / `defaultdict` / `MappingProxyType` / custom Mapping) -> `StrataConfig(value)`, **recursively stripping `__delete__` fields** (a safety net against leftover `__delete__` not consumed during merging)
- `list` / `tuple` -> new container of the same type, elements recursively wrapped; namedtuple keeps its type; other tuple subclasses are returned as-is because they have no generic constructor
- Everything else (number, `str`, `set`, `bytes`, dataclass, custom class, custom Sequence container) -> returned as-is, **stored by reference, never rewritten**

`_unwrap` / `_unwrap_value` are its inverse, used by `to_dict()`, with rules corresponding one-to-one (mapping -> `dict`, `list` / `tuple` -> original type, everything else as-is).

> The criterion is uniformly `collections.abc.Mapping` rather than `dict` - using `dict` would let custom Mapping implementations leak out in an unwrapped state.

### Alias Semantics of Reads

`safe_get` returns **the live node** without copying. This is a deliberate choice for these reasons:

- **Reads stay O(1)**. An early implementation constructed `StrataConfig(cursor)` on every read; on a node with 2000 direct child keys this measured about 383 us per read, whereas attribute access was about 0.5 us - pure overhead, and more expensive as width grows.
- **Consistent with attribute-style access** - `cfg.x` and `cfg.safe_get("x")` return the same object; the two paths should not behave differently.
- **Predictable write semantics** - writes at any depth propagate to the root. An earlier "top-level independent only" shallow copy let nested writes propagate while top-level writes did not, depending on path depth and impossible to judge intuitively.

When an independent copy is needed, the caller must **request it explicitly**: `copy.deepcopy(...)` or `to_dict()`.

> `to_dict()` only unwraps mappings / `list` / `tuple`; for opaque types it shares rather than copies, and only `deepcopy` can fully isolate.

### Recursive Merge and `__delete__` (utils.deep_merge)

All dict overrides (duplicate keys in parser `_construct_mapping`, `__base__` merging, config `_merge_override`) share `utils.deep_merge(base, override)`:

- Both sides are mappings -> **recursive merge**; override wins for same-name subfields, the rest are kept
- Override contains `__delete__: true` -> clear base first, then merge; if only `__delete__` remains -> return the `_DELETE` sentinel and the caller deletes the entire key
- list / scalar / type mismatch -> **replace as a whole** (lists are not merged element-wise)
- Does not mutate inputs; compatible with `UserDict` / `StrataConfig`

When changing merge behavior, **only change `utils.deep_merge` in one place**; all three call sites inherit it automatically.

### Attribute-Style Access

`__getattr__` / `__setattr__` proxy to `self.data`, with these rules:
- `_` prefix -> instance attribute, **not** proxied
- `data` -> `UserDict` backing storage, **not** proxied to key `"data"`
- Existing class methods -> read-only (`AttributeError`)
- Everything else -> `self.data[name]`

### Equality Comparison

`__eq__` is overridden to support content comparison such as `StrataConfig == dict`.

### UserDict Inheritance

- `self.data` stores `StrataConfig` objects (not bare dicts)
- Serialization: `cfg.to_dict()` -> plain dict; `pickle` unchanged
- `__deepcopy__` supports `copy.deepcopy(cfg)`

---

## Common Extension Tasks

### Adding a New Expression Function

1. Add a line `name: (callable, min_args, max_args)` to `_FUNCTION_SPECS`
   (write `None` for variadic); `FUNCTION_NAMES` and `Calculator.FUNCTION_MAP` update automatically
2. If the function needs special short-circuiting (such as single-argument identity for `min` / `max`), add a check in `_apply_function`
3. Add tests

### Adding a New Operator

1. `_lex_fragment` lexical rule (single character or a two-character sequence such as `//` / `**`)
2. Insert it at the right precedence level in `_add` / `_mul` / `_unary` / `_power`
3. Implement it in `_apply_binary`, handling degenerate cases explicitly
4. Add tests

> No "detector" needs to change: whether something is an expression is decided by a **full grammar match**, so adding an operator takes effect automatically.

### Adding a New YAML Custom Tag

1. Write a constructor function; if only scalars are allowed, wrap with `_make_tag_constructor`
2. `_AcLoader.add_constructor("!tagname", constructor)`
3. If the new tag changes categories, give it a position in the cascade of `ValueClassifier.classify()`
   (note the order: tag checks come after "scan atoms" and before "are there any atoms")
4. Add tests

### Adding a New Pipeline Stage

1. Implement the processing function / class
2. Insert the call in `Pipeline.run()`

### Changing Reserved Characters / Key Rules

1. `atoms.py`: atom lexing (`ATOM_MARKERS`, escaping and errors in `scan`), typed segments in `_parse_path` (`str` key / `int` index), `format_path`
2. `tokens.py`: `validate_key` (forbidden items for keys, including `[` / `]`) and `is_macro_key`
3. `docs/en/constraints.md`: update the "Reserved Characters" and "Forbidden Key Items" tables
4. Add tests: put corpus in `tests/samples/`, contracts in `tests/test_value_spec.py`

### Adding a New Category or New Strategy

1. Add a `CATEGORY_*` constant and a `BaseValueStrategy` subclass in `strategies.py`
   (implement `apply(self, classification, resolve_atom, context)`)
2. Insert the decision into the cascade of `ValueClassifier.classify()` and register it with `register_strategy()`
3. If the new category needs new node behavior, handle it in `_resolve_config` / `_resolve_default` in `resolver.py`; to resolve an ordinary value branch, use `_StrategyContext.resolve_value`
4. Add cases to `tests/test_strategies.py` (pure classification) and `tests/test_resolver.py` (end-to-end)

> When changing category decisions, be sure to sync the nine-step table in section 5 of `docs/en/semantics.md` - that is the sole textual source for this specification.

### Extending Ternary Selection

- The conditional grammar is in `calculator.py`; type rules are concentrated in `typecheck.py`, so adding container comparison only requires changing `type_group` / `compare`.
- Branch parsing is in `_parse_branch` of `ternary.py`; `expr(...)` / `text(...)` construct `!expr` / `!text` scalars respectively and then go through the existing classifier. Branch-level `!expr` / `!text` / `!include` / `!if` are still explicitly rejected and are centrally managed by `BRANCH_PREFIXES`; to support them, add a branch parser without changing the infix grammar.
- The `!if` tag constructor accepts only scalars; anything else raises `ConfigParseError`.
- Numeric `select` is a special form in `calculator._Parser._primary`, not in `_FUNCTION_SPECS`; it parses the first argument with the conditional grammar and then both branches with the number grammar.
- `if(...)` is deliberately not registered; both documentation and tests treat it as an unknown function / ordinary text.

### Extending include Replacement

- Parsing/matching is concentrated in `include_overrides.IncludeOverrides`; `AcParser` only consumes match results.
- `match_file` returns `Path` / `List[Path]`; `match_base` returns the file list for root `__base__`.
- List replacement performs `deep_merge` in order in `_include_constructor`; `__base__` replacement is handled in `_parse_file_body` and only takes effect when `_depth == 0`.
- Unmatched targets emit `ConfigWarning` uniformly at the end of `AcParser.parse`.
- When adding syntax (for example `$INCLUDE{name}`), prefer extending `IncludeOverrides` instead of scattering matching logic inside `_include_constructor`.
