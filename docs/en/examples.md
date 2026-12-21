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

# Examples

> Level L3 Examples | Parent: [Semantics Model](semantics.md) | Rules: [Syntax](syntax.md) / [Constraints](constraints.md)

> `includeoverrides` requires load parameters; see the `includeoverrides` section of [include](include.md).

## Frequency Index

### Legal Examples

First tier (80% of daily use):
- 1. [Basic] Scalars
- 2. [Basic] References
- 3. [Basic] Paths
- 4. [Basic] Type Preservation
- 5. [Basic] Default Values
- 6. [Basic] Environment Variables
- 7. [Basic] Expressions
- 8. [Basic] Templates
- 9. [Basic] Quotes
- 10. [Basic] include
- 11. [Basic] Overrides and __delete__
- 12. [Basic] Merging Same-Name Keys
- 13. [Basic] Key Syntax
- 14. [Basic] Ternary Selection
- 15. [Basic] select Function
- 16. [Basic] Ternary Branch Types
- 17. [Basic] Branch Expressions expr() / text()

Second tier (common variations):
- 18. [Common] Precedence and Parentheses
- 19. [Common] Functions
- 20. [Common] Tags
- 21. [Common] Escaping
- 22. [Common] Scope
- 23. [Common] Forward References
- 24. [Common] Containers
- 25. [Common] YAML Explicit Tags
- 26. [Common] Forced Text Keys
- 27. [Common] Ternary Laziness

Third tier (edge cases and troubleshooting):
- 28. [Advanced] Anchors and Aliases
- 29. [Advanced] Macros
- 30. [Advanced] Warning for and / or

### Illegal Examples

First tier (80% of daily use):
- 1. [Basic] ConfigParseError - key is a YAML boolean
- 2. [Basic] ConfigParseError - key is a bare number
- 3. [Basic] ConfigParseError - key is a quoted bare number
- 4. [Basic] ConfigParseError - key is a float
- 5. [Basic] ConfigParseError - key contains an atom marker
- 6. [Basic] ConfigParseError - key contains an environment variable marker
- 7. [Basic] ConfigKeyError - reference to a nonexistent key
- 8. [Basic] ConfigKeyError - reference to a nonexistent path
- 9. [Basic] ConfigKeyError - environment variable does not exist
- 10. [Basic] ConfigParseError - unclosed atom
- 11. [Basic] ConfigParseError - empty atom
- 12. [Basic] ConfigParseError - empty environment variable atom
- 13. [Basic] ConfigParseError - malformed atom path
- 14. [Basic] ConfigParseError - unclosed atom inside quotes
- 15. [Basic] ConfigParseError - atom inside flow syntax
- 16. [Basic] ConfigParseError - malformed YAML
- 17. [Basic] ConfigExpressionError - string used in arithmetic
- 18. [Basic] ConfigExpressionError - subtraction shape between values
- 19. [Basic] ConfigExpressionError - operator hidden inside a value
- 20. [Basic] ConfigExpressionError - text default used in arithmetic
- 21. [Basic] ConfigExpressionError - unquoted path concatenation
- 22. [Basic] ConfigExpressionError - division by zero
- 23. [Basic] ConfigExpressionError - unknown function
- 24. [Basic] ConfigExpressionError - wrong argument count
- 25. [Basic] ConfigExpressionError - too few arguments
- 26. [Basic] ConfigExpressionError - !expr content is not an expression
- 27. [Basic] ConfigExpressionError - !expr contains an illegal character
- 28. [Basic] ConfigParseError - !if missing else
- 29. [Basic] ConfigParseError - empty !if payload
- 30. [Basic] ConfigTypeError - !if condition is not a bool
- 31. [Basic] ConfigTypeError - !if comparison sides have different types
- 32. [Basic] ConfigTypeError - !if ordering sides are not numbers
- 33. [Basic] ConfigTypeError - select condition is not a bool
- 34. [Basic] ConfigExpressionError - numeric select branch is not a number
- 35. [Basic] ConfigExpressionError - numeric select has wrong argument count
- 36. [Basic] ConfigExpressionError - if is not a function
- 37. [Basic] ConfigParseError - empty expr()
- 38. [Basic] ConfigExpressionError - expr() result is not a number

Second tier (common variations):
- 39. [Common] ConfigCircularRefError - self-reference
- 40. [Common] ConfigCircularRefError - two keys reference each other
- 41. [Common] ConfigCircularRefError - three keys form a cycle
- 42. [Common] ConfigCircularRefError - self-reference through a dotted path
- 43. [Common] ConfigCircularRefError - cycle inside a list
- 44. [Common] ConfigExpressionError - floor division by zero
- 45. [Common] ConfigExpressionError - modulo zero
- 46. [Common] ConfigExpressionError - exponent out of range
- 47. [Common] ConfigExpressionError - result is complex
- 48. [Common] ConfigExpressionError - zero to a negative power
- 49. [Common] ConfigExpressionError - second argument of round is not an integer
- 50. [Common] ConfigExpressionError - environment variable content is not a number
- 51. [Common] ConfigIncludeError - include target does not exist
- 52. [Common] ConfigIncludeError - include subpath does not exist
- 53. [Common] ConfigIncludeError - real include cycle
- 54. [Common] ConfigParseError - !text applied to a mapping
- 55. [Common] ConfigParseError - !expr applied to a list
- 56. [Common] ConfigParseError - !if applied to a mapping
- 57. [Common] ConfigParseError - !if applied to a key
- 58. [Common] ConfigParseError - branch-level tags not yet supported
- 59. [Common] ConfigTypeError - !if container comparison not yet supported
- 60. [Common] ConfigTypeError - container cannot be used as !if cond
- 61. [Common] ConfigTypeError - not operand of !if is not a bool

Third tier (edge cases and troubleshooting):
- 62. [Advanced] ConfigParseError - key is yes
- 63. [Advanced] ConfigParseError - key is on
- 64. [Advanced] ConfigParseError - key is null
- 65. [Advanced] ConfigParseError - key is ~
- 66. [Advanced] ConfigParseError - key is a date
- 67. [Advanced] ConfigParseError - key is a hexadecimal integer
- 68. [Advanced] ConfigParseError - key is an octal integer
- 69. [Advanced] ConfigParseError - key is an integer with underscores
- 70. [Advanced] ConfigParseError - key is a sexagesimal integer
- 71. [Advanced] ConfigParseError - key is a scientific-notation string
- 72. [Advanced] ConfigParseError - key is a quoted float
- 73. [Advanced] ConfigParseError - key is a quoted scientific notation
- 74. [Advanced] ConfigParseError - key is forced to numeric text by !!str
- 75. [Advanced] ConfigParseError - key is forced to boolean by !!bool
- 76. [Advanced] ConfigParseError - key is empty
- 77. [Advanced] ConfigParseError - key contains an atom marker in the middle
- 78. [Advanced] ConfigKeyError - list index out of range
- 79. [Advanced] ConfigKeyError - indexing a non-list
- 80. [Advanced] ConfigParseError - illegal index path
- 81. [Advanced] ConfigParseError - key contains square brackets

# Legal

## 1. [Basic] Scalars

```ac
int_plain: 42
float_plain: 0.5
bool_true: true
bool_yes: yes                    # -> True
bool_caps_on: ON                 # -> True
bool_off: off                    # -> False
null_tilde: ~                    # -> None
null_word: NULL                  # -> None
date_bare: 2016-10-16            # -> date(2016, 10, 16)
date_time: 2016-10-16 10:20:30   # -> datetime(2016, 10, 16, 10, 20, 30)
str_plain: resnet50
str_spaced: "resnet 50"
str_path: /data/dir
str_version: v1.4.4
str_arith_like: 2 + 3            # -> "2 + 3"
str_func_like: min(1, 2)         # -> "min(1, 2)"
str_quoted_arith: "2 + 3"        # -> "2 + 3"
str_date_slash: 2016/10/16       # -> "2016/10/16"
str_leading_zero: 012-123        # -> "012-123"
str_sci_bare: 1e-5               # -> "1e-5"
str_sci_no_dot: 1e3              # -> "1e3"
str_bad_octal: 08                # -> "08"
str_0o10: 0o10                   # -> "0o10"
str_single_y: y                  # -> "y"
float_sci_dotted: 1.0e-5         # -> 1e-05
float_inf: .inf                  # -> float('inf')
float_nan: .nan                  # -> float('nan')
int_octal: 010                   # -> 8
int_hex: 0x10                    # -> 16
int_binary: 0b101                # -> 5
int_underscore: 1_000            # -> 1000
int_sexagesimal: 1:30            # -> 90
float_sexagesimal: 1:30.5        # -> 90.5
```

## 2. [Basic] References

```ac
lr: 0.001
name: resnet50
my_lr: ${lr}                     # -> 0.001
alias: ${name}                   # -> "resnet50"
quoted_alias: "${name}"          # -> "resnet50"
lit_int: ${12}                   # -> 12
lit_float: ${0.5}                # -> 0.5
lit_negative: ${-3}              # -> -3
```

## 3. [Basic] Paths

```ac
model:
  args:
    backbone:
      type: MobileNetv2
block:
  dim: 64
backbone_type: ${model.args.backbone.type}   # -> "MobileNetv2"
whole: ${model.args.backbone}                # -> {"type": "MobileNetv2"}
block_alias: ${block}                        # -> {"dim": 64}
dim: ${block_alias.dim}                      # -> 64
sizes: [640, 480]
width: ${sizes[0]}                           # -> 640
last: ${sizes[-1]}                           # -> 480
matrix: [[1, 2], [3, 4]]
cell: ${matrix[1][0]}                        # -> 3
```

## 4. [Basic] Type Preservation

```ac
src_int: 7
src_float: 0.1
src_bool: true
src_null: ~
src_list: [1, 2.5, three]
src_map:
  a: 1
ref_int: ${src_int}              # -> 7
ref_float: ${src_float}          # -> 0.1
ref_bool: ${src_bool}            # -> True
ref_null: ${src_null}            # -> None
ref_list: ${src_list}            # -> [1, 2.5, 'three']
ref_map: ${src_map}              # -> {'a': 1}
```

## 5. [Basic] Default Values

```ac
base: 10
cfg:
  lr: 0.001
present: ${base:-99}                   # -> 10
present_nested: ${cfg.lr:-0.5}         # -> 0.001
float_default: ${nope:-0.0001}         # -> 0.0001
int_default: ${nope:-5}                # -> 5
str_default: ${nope:-hello}            # -> "hello"
spaced_default: ${nope:-a b}           # -> "a b"
empty_default: ${nope:-}               # -> None
bool_default: ${nope:-yes}             # -> True
octal_default: ${nope:-010}            # -> 8
str_zero_default: ${nope:-08}          # -> "08"
str_sci_default: ${nope:-1e3}          # -> "1e3"
list_default: ${nope:-[1, 2]}          # -> [1, 2]
text_default: ${nope:-"1 + 2"}         # -> "1 + 2"
nested_atom: ${nope:-${base}}          # -> 10
nested_arith: ${nope:-${base} * 2}     # -> 20
in_func: min(${nope:-5}, 4)            # -> 4
```

## 6. [Basic] Environment Variables

```ac
home: $ENV{HOME}
log_dir: $ENV{HOME}/logs
n: $ENV{N_SAMPLES}               # -> "5"
plus_one: $ENV{N_SAMPLES} + 1    # -> 6
named: pre_$ENV{N_SAMPLES}_post  # -> "pre_5_post"
in_func: min($ENV{N_SAMPLES}, 3) # -> 3
```

## 7. [Basic] Expressions

```ac
a: 10
b: 4
add: ${a} + ${b}             # -> 14
sub: ${a} - ${b}             # -> 6
mul: ${a} * ${b}             # -> 40
div: ${a} / ${b}             # -> 2.5
floordiv: ${a} // ${b}       # -> 2
mod: ${a} % ${b}             # -> 2
power: ${a} ** 2             # -> 100
lit_operand: ${a} * 2 + 1    # -> 21
sci_literal: ${a} * 1e2      # -> 1000.0
int_result: ${a} // ${b} + 1 # -> 3
```

## 8. [Basic] Templates

```ac
name: resnet50
bs: 64
dir: /data
shape: [1, 2.5, "three"]
info: {a: 1, b: y}
flag: true
nothing: ~
output: output/${name}_v2       # -> "output/resnet50_v2"
mixed: bs${bs}_${name}          # -> "bs64_resnet50"
dashed: "${name}-${bs}"         # -> "resnet50-64"
path: "${dir}/${name}"          # -> "/data/resnet50"
joined: ${name}${bs}            # -> "resnet5064"
text_int: "n=${bs}"             # -> "n=64"
text_bool: "b=${flag}"          # -> "b=true"
text_null: "n=${nothing}"       # -> "n=null"
text_list: "l=${shape}"         # -> 'l=[1, 2.5, "three"]'
text_map: "m=${info}"           # -> 'm={"a": 1, "b": "y"}'
```

## 9. [Basic] Quotes

```ac
a: 10
b: 20
quoted_sum: "${a} + ${b}"       # -> "10 + 20"
bare_sum: ${a} + ${b}           # -> 30
quoted_pure: "${a}"             # -> 10
quoted_dollar: "cost: 10$"      # -> "cost: 10$"
trimmed: " padded "             # -> " padded "
literal_arith: "2 + 3"          # -> "2 + 3"
```

## 10. [Basic] include

```ac
# base.ac
optimizer:
  type: Adam
  lr: 0.001
data:
  batch_size: 64
```

```ac
# main.ac
__base__:
  - !include ./base.ac
optimizer:                       # -> {"type": "AdamW", "lr": 0.001}
  type: AdamW
model: !include ./base.ac        # -> {"optimizer": {"type": "Adam", "lr": 0.001}, "data": {"batch_size": 64}}
sub: !include [./base.ac, data.batch_size]   # -> 64
```

## 11. [Basic] Overrides and __delete__

```ac
# base.ac
optimizer:
  type: Adam
  lr: 0.001
  weight_decay: 0.0001
losses:
  - mse
  - mae
```

```ac
# main.ac
__base__:
  - !include ./base.ac
optimizer:                       # -> {"type": "SGD", "lr": 0.001, "weight_decay": 0.0001}
  type: SGD
losses:                          # -> ["pck"]
  - pck
scheduler:                       # -> {"type": "cosine"}
  __delete__: true
  type: cosine
```

## 12. [Basic] Merging Same-Name Keys

```ac
optimizer:
  type: Adam
  lr: 0.001
optimizer:                       # -> {"type": "SGD", "lr": 0.001}
  type: SGD
```

## 13. [Basic] Key Syntax

```ac
"true": x                        # -> "x"
"a.b": 42                        # -> 42
中文键: 值                        # -> "值"
n5: five                         # -> "five"
08: leading                      # -> "leading"
0o10: octalesque                 # -> "octalesque"
y: why                           # -> "why"
nan: not_a_float                 # -> "not_a_float"
"1:30": clock                    # -> "clock"
"2016-10-16": day                # -> "day"
"+3": plusish                    # -> "plusish"
"010": quoted_octal              # -> "quoted_octal"
```

## 14. [Basic] Ternary Selection

```ac
large: true
model: !if QATModel if ${large} else FP32Model       # -> "QATModel"
batch: !if 256 if ${large} else 64                   # -> 256
size: !if 64 if ${large} else 32 if ${large} else 16 # -> 64
```

## 15. [Basic] select Function

```ac
large: true
a: !if select(${large}, 256, 64)          # -> 256
b: !expr select(${large}, 256, 64)        # -> 256
c: select(${large}, 256, 64)              # -> 256
d: !expr select(${large} == true, 1, 0)   # -> 1
```

## 16. [Basic] Ternary Branch Types

```ac
flag: true
n: !if 1 if ${flag} else 2                 # -> 1
s: !if select(${flag}, "a", "b")           # -> "a"
z: !if 1 if ${flag} else null              # -> 1
r: !if ${flag} if ${flag} else false       # -> True
```

## 17. [Basic] Branch Expressions expr() / text()

```ac
a: 1
b: 2
flag: true
sum: !if expr(${a} + ${b}) if ${flag} else 0     # -> 3
five: !if expr(2 + 3) if ${flag} else 0          # -> 5
label: !if text(${a} + ${b}) if ${flag} else ""  # -> "1 + 2"
one: !if text(${a}) if ${flag} else 0            # -> "1"
pick: !if select(${flag}, expr(2 + 3), 0)        # -> 5
```

## 18. [Common] Precedence and Parentheses

```ac
a: 10
b: 4
precedence: ${a} + ${b} * 2                 # -> 18
pow_first: ${a} + ${b} ** 2                 # -> 26
unary: -${a} + ${b}                         # -> -6
unary_chain: -${a} * -${b}                  # -> 40
parens: (${a} + ${b}) * 2                   # -> 28
nested_parens: (${a} - ${b}) * (${b} + 1)   # -> 30
mixed: (${a} + ${b}) * 2 - 2.5              # -> 25.5
```

## 19. [Common] Functions

```ac
a: 10
b: 4
c: -3.7
d: 2.5
min_two: min(${a}, ${b})                    # -> 4
min_variadic: min(${a}, ${b}, 100)          # -> 4
max_variadic: max(${a}, ${b}, ${c})         # -> 10
abs_val: abs(${c})                          # -> 3.7
abs_expr: abs(${b} - ${a})                  # -> 6
floor_val: floor(${d})                      # -> 2
ceil_val: ceil(${d})                        # -> 3
round_half_even: round(${d})                # -> 2
round_ndigits: round(${d} / 4, 2)           # -> 0.62
nested: min(max(${a}, ${b}), ${c} + 100)    # -> 10
parens_in_arg: min((${a} + ${b}) * 2, 100)  # -> 28
default_in_arg: max(${nope:-5}, ${b})       # -> 5
```

## 20. [Common] Tags

```ac
x: 10
plain_add: 2 + 3                    # -> "2 + 3"
expr_add: !expr 2 + 3               # -> 5
expr_pow_right: !expr 2 ** 3 ** 2   # -> 512
expr_func: !expr min(1, 2)          # -> 1
expr_with_atom: !expr ${x} * 2 + 1  # -> 21
expr_quoted: !expr "2 + 3"          # -> 5
expr_neg_pow: !expr -2 ** 2         # -> -4
text_forced: !text ${x} + 1         # -> "10 + 1"
text_no_atom: !text 2 + 3           # -> "2 + 3"
```

## 21. [Common] Escaping

```ac
name: resnet50
plain_escape: $${name}                    # -> "${name}"
env_escape: $$ENV{HOME}                   # -> "$ENV{HOME}"
dollar_only: "$$"                         # -> "$"
escape_in_text: "prefix $${name} suffix"  # -> "prefix ${name} suffix"
escape_then_atom: $${name}_${name}        # -> "${name}_resnet50"
dollar_word: $HOME                        # -> "$HOME"
dollar_tail: 10$                          # -> "10$"
```

## 22. [Common] Scope

```ac
lr: 0.1
src: 7
optimizer:
  lr: ${lr}                      # -> 0.1
  warmup: ${src} * 2             # -> 14
  local: 3
  use_local: ${local}            # -> 3
  nested:
    deep: ${src}                 # -> 7
alias: ${optimizer.lr}           # -> 0.1
```

## 23. [Common] Forward References

```ac
head: ${mid}
mid: ${tail}
tail: 42
out: ${head} + 1                 # -> 43
```

## 24. [Common] Containers

```ac
bs: 64
name: resnet50
list_of_refs:
  - ${bs}
  - ${name}
  - 1.5
nested_list:
  - ${bs} * 2
  - 3
map_of_refs:
  n: ${bs}
  deep:
    value: ${bs} * 2             # -> 128
flow_list: [1, 2, 3]
flow_map: {a: 1, b: 2}
```

## 25. [Common] YAML Explicit Tags

```ac
as_text: !!str 12                # -> "12"
as_int: !!int "12"               # -> 12
as_float: !!float "12"           # -> 12.0
as_bool: !!bool "true"           # -> True
as_text_bool: !!str true         # -> "true"
```

## 26. [Common] Forced Text Keys

```ac
!!str true: boolish              # key is the text "true"
!!str null: nullish              # key is the text "null"
!!str 2016-10-16: datish         # key is the text "2016-10-16"
```

## 27. [Common] Ternary Laziness

```ac
flag: true
x: !if 1 if ${flag} else ${missing}        # -> 1
```

## 28. [Advanced] Anchors and Aliases

```ac
__anchors__:
  input_size: &input_size [256, 256]
  num_keypoints: &nkps 21
data:
  input_size: *input_size
  resized: ${data.input_size}    # -> [256, 256]
model:
  args:
    num_keypoints: *nkps         # -> 21
```

## 29. [Advanced] Macros

```ac
__anchors__:
  default_lr: &lr 0.001
__private__:
  note: 只在文件内可见
optimizer:
  lr: *lr                        # -> 0.001
  eps: 1e-8
```

## 30. [Advanced] Warning for and / or

```ac
flag: true
count: 1
x: !if 1 if ${flag} and ${count} else 0    # -> 1
```

# Illegal

## 1. [Basic] ConfigParseError - key is a YAML boolean

```ac
true: x
out: 1
```

## 2. [Basic] ConfigParseError - key is a bare number

```ac
12: five
out: 1
```

## 3. [Basic] ConfigParseError - key is a quoted bare number

```ac
"12": five
out: 1
```

## 4. [Basic] ConfigParseError - key is a float

```ac
-3.5: minus
out: 1
```

## 5. [Basic] ConfigParseError - key contains an atom marker

```ac
a: 1
${a}: 2
```

## 6. [Basic] ConfigParseError - key contains an environment variable marker

```ac
a$ENV{HOME}: 1
```

## 7. [Basic] ConfigKeyError - reference to a nonexistent key

```ac
a: 1
out: ${nope}
```

## 8. [Basic] ConfigKeyError - reference to a nonexistent path

```ac
a:
  b: 1
out: ${a.nope}
```

## 9. [Basic] ConfigKeyError - environment variable does not exist

```ac
out: $ENV{STRATA_TEST_ABSENT}
```

## 10. [Basic] ConfigParseError - unclosed atom

```ac
a: 1
out: ${a
```

## 11. [Basic] ConfigParseError - empty atom

```ac
out: ${}
```

## 12. [Basic] ConfigParseError - empty environment variable atom

```ac
out: $ENV{}
```

## 13. [Basic] ConfigParseError - malformed atom path

```ac
out: ${a..b}
```

## 14. [Basic] ConfigParseError - unclosed atom inside quotes

```ac
out: "${a"
```

## 15. [Basic] ConfigParseError - atom inside flow syntax

```ac
bs: 1
x: [${bs}]
```

## 16. [Basic] ConfigParseError - malformed YAML

```ac
a: [1, 2
```

## 17. [Basic] ConfigExpressionError - string used in arithmetic

```ac
name: resnet50
out: ${name} * 2
```

## 18. [Basic] ConfigExpressionError - subtraction shape between values

```ac
a: resnet
b: 50
out: ${a}-${b}
```

## 19. [Basic] ConfigExpressionError - operator hidden inside a value

```ac
a: 10
op: "* 2"
out: ${a} + ${op}
```

## 20. [Basic] ConfigExpressionError - text default used in arithmetic

```ac
out: ${nope:-hello} * 2
```

## 21. [Basic] ConfigExpressionError - unquoted path concatenation

```ac
dir: /data
name: resnet
out: ${dir}/${name}
```

## 22. [Basic] ConfigExpressionError - division by zero

```ac
x: 10
out: ${x} / 0
```

## 23. [Basic] ConfigExpressionError - unknown function

```ac
a: 3
out: foo(${a}) + 1
```

## 24. [Basic] ConfigExpressionError - wrong argument count

```ac
a: 3
out: abs(${a}, 2)
```

## 25. [Basic] ConfigExpressionError - too few arguments

```ac
out: !expr min()
```

## 26. [Basic] ConfigExpressionError - !expr content is not an expression

```ac
out: !expr abc
```

## 27. [Basic] ConfigExpressionError - !expr contains an illegal character

```ac
x: 1
out: !expr ${x} ~~ 2
```

## 28. [Basic] ConfigParseError - !if missing else

```ac
flag: true
x: !if 1 if ${flag}
```

## 29. [Basic] ConfigParseError - empty !if payload

```ac
x: !if
```

## 30. [Basic] ConfigTypeError - !if condition is not a bool

```ac
key:
  params: qat
x: !if 1 if ${key.params} else 0
```

## 31. [Basic] ConfigTypeError - !if comparison sides have different types

```ac
epochs: 1
x: !if 1 if ${epochs} == "200" else 0
```

## 32. [Basic] ConfigTypeError - !if ordering sides are not numbers

```ac
x: !if 1 if "a" < "b" else 0
```

## 33. [Basic] ConfigTypeError - select condition is not a bool

```ac
count: 1
x: !expr select(${count}, 1, 2)
```

## 34. [Basic] ConfigExpressionError - numeric select branch is not a number

```ac
flag: true
x: !expr select(${flag}, "a", "b")
```

## 35. [Basic] ConfigExpressionError - numeric select has wrong argument count

```ac
flag: true
x: !expr select(${flag}, 1)
```

## 36. [Basic] ConfigExpressionError - if is not a function

```ac
flag: true
x: !expr if(${flag}, 1, 2)
```

## 37. [Basic] ConfigParseError - empty expr()

```ac
flag: true
x: !if expr() if ${flag} else 0
```

## 38. [Basic] ConfigExpressionError - expr() result is not a number

```ac
name: abc
flag: true
x: !if expr(${name}) if ${flag} else 0
```

## 39. [Common] ConfigCircularRefError - self-reference

```ac
a: ${a}
```

## 40. [Common] ConfigCircularRefError - two keys reference each other

```ac
a: ${b}
b: ${a}
```

## 41. [Common] ConfigCircularRefError - three keys form a cycle

```ac
a: ${b}
b: ${c}
c: ${a}
```

## 42. [Common] ConfigCircularRefError - self-reference through a dotted path

```ac
optimizer:
  lr: ${optimizer.lr}
```

## 43. [Common] ConfigCircularRefError - cycle inside a list

```ac
a: ${b}
b:
  - ${a}
```

## 44. [Common] ConfigExpressionError - floor division by zero

```ac
x: 10
out: ${x} // 0
```

## 45. [Common] ConfigExpressionError - modulo zero

```ac
x: 10
out: ${x} % 0
```

## 46. [Common] ConfigExpressionError - exponent out of range

```ac
x: 2
out: ${x} ** 100000
```

## 47. [Common] ConfigExpressionError - result is complex

```ac
x: -8
out: ${x} ** 0.5
```

## 48. [Common] ConfigExpressionError - zero to a negative power

```ac
z: 0
out: ${z} ** -1
```

## 49. [Common] ConfigExpressionError - second argument of round is not an integer

```ac
x: 1.234
out: round(${x}, 1.5)
```

## 50. [Common] ConfigExpressionError - environment variable content is not a number

```ac
a: 10
out: ${a} + $ENV{PATH}
```

## 51. [Common] ConfigIncludeError - include target does not exist

```ac
model: !include ./nope.ac
```

## 52. [Common] ConfigIncludeError - include subpath does not exist

```ac
# base.ac
data:
  batch_size: 64
```

```ac
# main.ac
sub: !include [./base.ac, data.nope]
```

## 53. [Common] ConfigIncludeError - real include cycle

```ac
# b.ac
x: !include ./a.ac
```

```ac
# a.ac
y: !include ./b.ac
```

## 54. [Common] ConfigParseError - !text applied to a mapping

```ac
x: !text {a: 1}
```

## 55. [Common] ConfigParseError - !expr applied to a list

```ac
x: !expr [1, 2]
```

## 56. [Common] ConfigParseError - !if applied to a mapping

```ac
x: !if {a: 1}
```

## 57. [Common] ConfigParseError - !if applied to a key

```ac
flag: true
!if 1 if ${flag} else 0: x
```

## 58. [Common] ConfigParseError - branch-level tags not yet supported

```ac
flag: true
x: !if 1 if ${flag} else !expr 1 + 2
```

## 59. [Common] ConfigTypeError - !if container comparison not yet supported

```ac
a: [1, 2]
b: [1, 2]
x: !if 1 if ${a} == ${b} else 0
```

## 60. [Common] ConfigTypeError - container cannot be used as !if cond

```ac
a: [1, 2]
x: !if 1 if ${a} else 0
```

## 61. [Common] ConfigTypeError - not operand of !if is not a bool

```ac
count: 1
x: !if 1 if not ${count} else 0
```

## 62. [Advanced] ConfigParseError - key is yes

```ac
yes: x
```

## 63. [Advanced] ConfigParseError - key is on

```ac
on: x
```

## 64. [Advanced] ConfigParseError - key is null

```ac
null: x
```

## 65. [Advanced] ConfigParseError - key is ~

```ac
~: x
```

## 66. [Advanced] ConfigParseError - key is a date

```ac
2016-10-16: x
```

## 67. [Advanced] ConfigParseError - key is a hexadecimal integer

```ac
0x10: x
```

## 68. [Advanced] ConfigParseError - key is an octal integer

```ac
010: x
```

## 69. [Advanced] ConfigParseError - key is an integer with underscores

```ac
1_000: x
```

## 70. [Advanced] ConfigParseError - key is a sexagesimal integer

```ac
1:30: x
```

## 71. [Advanced] ConfigParseError - key is a scientific-notation string

```ac
1e3: x
```

## 72. [Advanced] ConfigParseError - key is a quoted float

```ac
"3.5": x
```

## 73. [Advanced] ConfigParseError - key is a quoted scientific notation

```ac
"1e-5": x
```

## 74. [Advanced] ConfigParseError - key is forced to numeric text by !!str

```ac
!!str 12: x
```

## 75. [Advanced] ConfigParseError - key is forced to boolean by !!bool

```ac
!!bool "true": x
```

## 76. [Advanced] ConfigParseError - key is empty

```ac
: x
```

## 77. [Advanced] ConfigParseError - key contains an atom marker in the middle

```ac
x${a}: 1
```

## 78. [Advanced] ConfigKeyError - list index out of range

```ac
sizes: [640, 480]
x: ${sizes[2]}
```

## 79. [Advanced] ConfigKeyError - indexing a non-list

```ac
n: 1
x: ${n[0]}
```

## 80. [Advanced] ConfigParseError - illegal index path

```ac
sizes: [1]
x: ${sizes[1:2]}
```

## 81. [Advanced] ConfigParseError - key contains square brackets

```ac
a[0]: 1
```
