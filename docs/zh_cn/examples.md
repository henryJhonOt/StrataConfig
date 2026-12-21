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

# 例子

> 层级 L3 例子 | 上级: [语义模型](semantics.md) | 规则: [语法](syntax.md) / [约束](constraints.md)

> `includeoverrides` 需要加载参数, 示例见 [include](include.md) 的 `includeoverrides` 一节.

## 常见度索引

### 合法例子

第一层 (日常 80%):
- 1. [基础] 标量
- 2. [基础] 引用
- 3. [基础] 路径
- 4. [基础] 类型保留
- 5. [基础] 默认值
- 6. [基础] 环境变量
- 7. [基础] 算式
- 8. [基础] 模板
- 9. [基础] 引号
- 10. [基础] include
- 11. [基础] 覆盖与 __delete__
- 12. [基础] 同名 key 合并
- 13. [基础] key 的写法
- 14. [基础] 三元选择
- 15. [基础] select 函数
- 16. [基础] 三元的分支类型
- 17. [基础] 分支表达式 expr() / text()

第二层 (常见变化):
- 18. [常见] 优先级与括号
- 19. [常见] 函数
- 20. [常见] 标签
- 21. [常见] 转义
- 22. [常见] 作用域
- 23. [常见] 前向引用
- 24. [常见] 容器
- 25. [常见] YAML 显式 tag
- 26. [常见] 强制文本 key
- 27. [常见] 三元惰性

第三层 (边界与排错):
- 28. [进阶] 锚点与别名
- 29. [进阶] 宏
- 30. [进阶] and / or 的 warning

### 非法例子

第一层 (日常 80%):
- 1. [基础] ConfigParseError - key 是 YAML 布尔
- 2. [基础] ConfigParseError - key 是纯数字
- 3. [基础] ConfigParseError - key 是加引号的纯数字
- 4. [基础] ConfigParseError - key 是浮点数
- 5. [基础] ConfigParseError - key 含 atom 标记
- 6. [基础] ConfigParseError - key 含环境变量标记
- 7. [基础] ConfigKeyError - 引用了不存在的 key
- 8. [基础] ConfigKeyError - 引用了不存在的路径
- 9. [基础] ConfigKeyError - 环境变量不存在
- 10. [基础] ConfigParseError - atom 没有闭合
- 11. [基础] ConfigParseError - atom 是空的
- 12. [基础] ConfigParseError - 环境变量 atom 是空的
- 13. [基础] ConfigParseError - atom 的路径写错
- 14. [基础] ConfigParseError - 引号里的 atom 没有闭合
- 15. [基础] ConfigParseError - flow 写法里放 atom
- 16. [基础] ConfigParseError - YAML 本身写错
- 17. [基础] ConfigExpressionError - 字符串参与算术
- 18. [基础] ConfigExpressionError - 值之间是减法形状
- 19. [基础] ConfigExpressionError - 值里藏了运算符
- 20. [基础] ConfigExpressionError - 默认值是文本却参与运算
- 21. [基础] ConfigExpressionError - 未加引号的路径拼接
- 22. [基础] ConfigExpressionError - 除以零
- 23. [基础] ConfigExpressionError - 未知函数
- 24. [基础] ConfigExpressionError - 参数个数不对
- 25. [基础] ConfigExpressionError - 参数个数不足
- 26. [基础] ConfigExpressionError - !expr 里不是算式
- 27. [基础] ConfigExpressionError - !expr 里有非法字符
- 28. [基础] ConfigParseError - !if 缺少 else
- 29. [基础] ConfigParseError - !if payload 为空
- 30. [基础] ConfigTypeError - !if 条件不是 bool
- 31. [基础] ConfigTypeError - !if 比较两侧类型不同
- 32. [基础] ConfigTypeError - !if 排序两侧不是数字
- 33. [基础] ConfigTypeError - select 的条件不是 bool
- 34. [基础] ConfigExpressionError - 数值 select 的分支不是数字
- 35. [基础] ConfigExpressionError - 数值 select 参数个数不对
- 36. [基础] ConfigExpressionError - if 不是函数
- 37. [基础] ConfigParseError - expr() 为空
- 38. [基础] ConfigExpressionError - expr() 的结果不是数字

第二层 (常见变化):
- 39. [常见] ConfigCircularRefError - 自指
- 40. [常见] ConfigCircularRefError - 两个 key 互引
- 41. [常见] ConfigCircularRefError - 三个 key 绕一圈
- 42. [常见] ConfigCircularRefError - 带点路径自指
- 43. [常见] ConfigCircularRefError - list 里的循环
- 44. [常见] ConfigExpressionError - 整除零
- 45. [常见] ConfigExpressionError - 取模零
- 46. [常见] ConfigExpressionError - 指数越界
- 47. [常见] ConfigExpressionError - 结果是复数
- 48. [常见] ConfigExpressionError - 零的负数次幂
- 49. [常见] ConfigExpressionError - round 的第二个参数不是整数
- 50. [常见] ConfigExpressionError - 环境变量的内容不是数字
- 51. [常见] ConfigIncludeError - include 目标不存在
- 52. [常见] ConfigIncludeError - include 的子路径不存在
- 53. [常见] ConfigIncludeError - include 真循环
- 54. [常见] ConfigParseError - !text 用在 mapping 上
- 55. [常见] ConfigParseError - !expr 用在 list 上
- 56. [常见] ConfigParseError - !if 用在 mapping 上
- 57. [常见] ConfigParseError - !if 用在 key 上
- 58. [常见] ConfigParseError - 分支级 tag 暂不支持
- 59. [常见] ConfigTypeError - !if 容器比较暂不支持
- 60. [常见] ConfigTypeError - !if 容器不能作为 cond
- 61. [常见] ConfigTypeError - !if 的 not 操作数不是 bool

第三层 (边界与排错):
- 62. [进阶] ConfigParseError - key 是 yes
- 63. [进阶] ConfigParseError - key 是 on
- 64. [进阶] ConfigParseError - key 是 null
- 65. [进阶] ConfigParseError - key 是 ~
- 66. [进阶] ConfigParseError - key 是日期
- 67. [进阶] ConfigParseError - key 是十六进制整数
- 68. [进阶] ConfigParseError - key 是八进制整数
- 69. [进阶] ConfigParseError - key 是带下划线的整数
- 70. [进阶] ConfigParseError - key 是六十进制整数
- 71. [进阶] ConfigParseError - key 是科学计数法形态的字符串
- 72. [进阶] ConfigParseError - key 是加引号的浮点数
- 73. [进阶] ConfigParseError - key 是加引号的科学计数法
- 74. [进阶] ConfigParseError - key 被 !!str 强制成纯数字文本
- 75. [进阶] ConfigParseError - key 被 !!bool 强制成布尔
- 76. [进阶] ConfigParseError - key 为空
- 77. [进阶] ConfigParseError - key 里夹着 atom 标记
- 78. [进阶] ConfigKeyError - 列表索引越界
- 79. [进阶] ConfigKeyError - 对非列表使用索引
- 80. [进阶] ConfigParseError - 索引路径非法
- 81. [进阶] ConfigParseError - key 含方括号

# 合法

## 1. [基础] 标量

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

## 2. [基础] 引用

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

## 3. [基础] 路径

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

## 4. [基础] 类型保留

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

## 5. [基础] 默认值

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

## 6. [基础] 环境变量

```ac
home: $ENV{HOME}
log_dir: $ENV{HOME}/logs
n: $ENV{N_SAMPLES}               # -> "5"
plus_one: $ENV{N_SAMPLES} + 1    # -> 6
named: pre_$ENV{N_SAMPLES}_post  # -> "pre_5_post"
in_func: min($ENV{N_SAMPLES}, 3) # -> 3
```

## 7. [基础] 算式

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

## 8. [基础] 模板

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

## 9. [基础] 引号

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

## 10. [基础] include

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

## 11. [基础] 覆盖与 __delete__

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

## 12. [基础] 同名 key 合并

```ac
optimizer:
  type: Adam
  lr: 0.001
optimizer:                       # -> {"type": "SGD", "lr": 0.001}
  type: SGD
```

## 13. [基础] key 的写法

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

## 14. [基础] 三元选择

```ac
large: true
model: !if QATModel if ${large} else FP32Model       # -> "QATModel"
batch: !if 256 if ${large} else 64                   # -> 256
size: !if 64 if ${large} else 32 if ${large} else 16 # -> 64
```

## 15. [基础] select 函数

```ac
large: true
a: !if select(${large}, 256, 64)          # -> 256
b: !expr select(${large}, 256, 64)        # -> 256
c: select(${large}, 256, 64)              # -> 256
d: !expr select(${large} == true, 1, 0)   # -> 1
```

## 16. [基础] 三元的分支类型

```ac
flag: true
n: !if 1 if ${flag} else 2                 # -> 1
s: !if select(${flag}, "a", "b")           # -> "a"
z: !if 1 if ${flag} else null              # -> 1
r: !if ${flag} if ${flag} else false       # -> True
```

## 17. [基础] 分支表达式 expr() / text()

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

## 18. [常见] 优先级与括号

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

## 19. [常见] 函数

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

## 20. [常见] 标签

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

## 21. [常见] 转义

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

## 22. [常见] 作用域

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

## 23. [常见] 前向引用

```ac
head: ${mid}
mid: ${tail}
tail: 42
out: ${head} + 1                 # -> 43
```

## 24. [常见] 容器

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

## 25. [常见] YAML 显式 tag

```ac
as_text: !!str 12                # -> "12"
as_int: !!int "12"               # -> 12
as_float: !!float "12"           # -> 12.0
as_bool: !!bool "true"           # -> True
as_text_bool: !!str true         # -> "true"
```

## 26. [常见] 强制文本 key

```ac
!!str true: boolish              # key 是文本 "true"
!!str null: nullish              # key 是文本 "null"
!!str 2016-10-16: datish         # key 是文本 "2016-10-16"
```

## 27. [常见] 三元惰性

```ac
flag: true
x: !if 1 if ${flag} else ${missing}        # -> 1
```

## 28. [进阶] 锚点与别名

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

## 29. [进阶] 宏

```ac
__anchors__:
  default_lr: &lr 0.001
__private__:
  note: 只在文件内可见
optimizer:
  lr: *lr                        # -> 0.001
  eps: 1e-8
```

## 30. [进阶] and / or 的 warning

```ac
flag: true
count: 1
x: !if 1 if ${flag} and ${count} else 0    # -> 1
```

# 非法

## 1. [基础] ConfigParseError - key 是 YAML 布尔

```ac
true: x
out: 1
```

## 2. [基础] ConfigParseError - key 是纯数字

```ac
12: five
out: 1
```

## 3. [基础] ConfigParseError - key 是加引号的纯数字

```ac
"12": five
out: 1
```

## 4. [基础] ConfigParseError - key 是浮点数

```ac
-3.5: minus
out: 1
```

## 5. [基础] ConfigParseError - key 含 atom 标记

```ac
a: 1
${a}: 2
```

## 6. [基础] ConfigParseError - key 含环境变量标记

```ac
a$ENV{HOME}: 1
```

## 7. [基础] ConfigKeyError - 引用了不存在的 key

```ac
a: 1
out: ${nope}
```

## 8. [基础] ConfigKeyError - 引用了不存在的路径

```ac
a:
  b: 1
out: ${a.nope}
```

## 9. [基础] ConfigKeyError - 环境变量不存在

```ac
out: $ENV{STRATA_TEST_ABSENT}
```

## 10. [基础] ConfigParseError - atom 没有闭合

```ac
a: 1
out: ${a
```

## 11. [基础] ConfigParseError - atom 是空的

```ac
out: ${}
```

## 12. [基础] ConfigParseError - 环境变量 atom 是空的

```ac
out: $ENV{}
```

## 13. [基础] ConfigParseError - atom 的路径写错

```ac
out: ${a..b}
```

## 14. [基础] ConfigParseError - 引号里的 atom 没有闭合

```ac
out: "${a"
```

## 15. [基础] ConfigParseError - flow 写法里放 atom

```ac
bs: 1
x: [${bs}]
```

## 16. [基础] ConfigParseError - YAML 本身写错

```ac
a: [1, 2
```

## 17. [基础] ConfigExpressionError - 字符串参与算术

```ac
name: resnet50
out: ${name} * 2
```

## 18. [基础] ConfigExpressionError - 值之间是减法形状

```ac
a: resnet
b: 50
out: ${a}-${b}
```

## 19. [基础] ConfigExpressionError - 值里藏了运算符

```ac
a: 10
op: "* 2"
out: ${a} + ${op}
```

## 20. [基础] ConfigExpressionError - 默认值是文本却参与运算

```ac
out: ${nope:-hello} * 2
```

## 21. [基础] ConfigExpressionError - 未加引号的路径拼接

```ac
dir: /data
name: resnet
out: ${dir}/${name}
```

## 22. [基础] ConfigExpressionError - 除以零

```ac
x: 10
out: ${x} / 0
```

## 23. [基础] ConfigExpressionError - 未知函数

```ac
a: 3
out: foo(${a}) + 1
```

## 24. [基础] ConfigExpressionError - 参数个数不对

```ac
a: 3
out: abs(${a}, 2)
```

## 25. [基础] ConfigExpressionError - 参数个数不足

```ac
out: !expr min()
```

## 26. [基础] ConfigExpressionError - !expr 里不是算式

```ac
out: !expr abc
```

## 27. [基础] ConfigExpressionError - !expr 里有非法字符

```ac
x: 1
out: !expr ${x} ~~ 2
```

## 28. [基础] ConfigParseError - !if 缺少 else

```ac
flag: true
x: !if 1 if ${flag}
```

## 29. [基础] ConfigParseError - !if payload 为空

```ac
x: !if
```

## 30. [基础] ConfigTypeError - !if 条件不是 bool

```ac
key:
  params: qat
x: !if 1 if ${key.params} else 0
```

## 31. [基础] ConfigTypeError - !if 比较两侧类型不同

```ac
epochs: 1
x: !if 1 if ${epochs} == "200" else 0
```

## 32. [基础] ConfigTypeError - !if 排序两侧不是数字

```ac
x: !if 1 if "a" < "b" else 0
```

## 33. [基础] ConfigTypeError - select 的条件不是 bool

```ac
count: 1
x: !expr select(${count}, 1, 2)
```

## 34. [基础] ConfigExpressionError - 数值 select 的分支不是数字

```ac
flag: true
x: !expr select(${flag}, "a", "b")
```

## 35. [基础] ConfigExpressionError - 数值 select 参数个数不对

```ac
flag: true
x: !expr select(${flag}, 1)
```

## 36. [基础] ConfigExpressionError - if 不是函数

```ac
flag: true
x: !expr if(${flag}, 1, 2)
```

## 37. [基础] ConfigParseError - expr() 为空

```ac
flag: true
x: !if expr() if ${flag} else 0
```

## 38. [基础] ConfigExpressionError - expr() 的结果不是数字

```ac
name: abc
flag: true
x: !if expr(${name}) if ${flag} else 0
```

## 39. [常见] ConfigCircularRefError - 自指

```ac
a: ${a}
```

## 40. [常见] ConfigCircularRefError - 两个 key 互引

```ac
a: ${b}
b: ${a}
```

## 41. [常见] ConfigCircularRefError - 三个 key 绕一圈

```ac
a: ${b}
b: ${c}
c: ${a}
```

## 42. [常见] ConfigCircularRefError - 带点路径自指

```ac
optimizer:
  lr: ${optimizer.lr}
```

## 43. [常见] ConfigCircularRefError - list 里的循环

```ac
a: ${b}
b:
  - ${a}
```

## 44. [常见] ConfigExpressionError - 整除零

```ac
x: 10
out: ${x} // 0
```

## 45. [常见] ConfigExpressionError - 取模零

```ac
x: 10
out: ${x} % 0
```

## 46. [常见] ConfigExpressionError - 指数越界

```ac
x: 2
out: ${x} ** 100000
```

## 47. [常见] ConfigExpressionError - 结果是复数

```ac
x: -8
out: ${x} ** 0.5
```

## 48. [常见] ConfigExpressionError - 零的负数次幂

```ac
z: 0
out: ${z} ** -1
```

## 49. [常见] ConfigExpressionError - round 的第二个参数不是整数

```ac
x: 1.234
out: round(${x}, 1.5)
```

## 50. [常见] ConfigExpressionError - 环境变量的内容不是数字

```ac
a: 10
out: ${a} + $ENV{PATH}
```

## 51. [常见] ConfigIncludeError - include 目标不存在

```ac
model: !include ./nope.ac
```

## 52. [常见] ConfigIncludeError - include 的子路径不存在

```ac
# base.ac
data:
  batch_size: 64
```

```ac
# main.ac
sub: !include [./base.ac, data.nope]
```

## 53. [常见] ConfigIncludeError - include 真循环

```ac
# b.ac
x: !include ./a.ac
```

```ac
# a.ac
y: !include ./b.ac
```

## 54. [常见] ConfigParseError - !text 用在 mapping 上

```ac
x: !text {a: 1}
```

## 55. [常见] ConfigParseError - !expr 用在 list 上

```ac
x: !expr [1, 2]
```

## 56. [常见] ConfigParseError - !if 用在 mapping 上

```ac
x: !if {a: 1}
```

## 57. [常见] ConfigParseError - !if 用在 key 上

```ac
flag: true
!if 1 if ${flag} else 0: x
```

## 58. [常见] ConfigParseError - 分支级 tag 暂不支持

```ac
flag: true
x: !if 1 if ${flag} else !expr 1 + 2
```

## 59. [常见] ConfigTypeError - !if 容器比较暂不支持

```ac
a: [1, 2]
b: [1, 2]
x: !if 1 if ${a} == ${b} else 0
```

## 60. [常见] ConfigTypeError - !if 容器不能作为 cond

```ac
a: [1, 2]
x: !if 1 if ${a} else 0
```

## 61. [常见] ConfigTypeError - !if 的 not 操作数不是 bool

```ac
count: 1
x: !if 1 if not ${count} else 0
```

## 62. [进阶] ConfigParseError - key 是 yes

```ac
yes: x
```

## 63. [进阶] ConfigParseError - key 是 on

```ac
on: x
```

## 64. [进阶] ConfigParseError - key 是 null

```ac
null: x
```

## 65. [进阶] ConfigParseError - key 是 ~

```ac
~: x
```

## 66. [进阶] ConfigParseError - key 是日期

```ac
2016-10-16: x
```

## 67. [进阶] ConfigParseError - key 是十六进制整数

```ac
0x10: x
```

## 68. [进阶] ConfigParseError - key 是八进制整数

```ac
010: x
```

## 69. [进阶] ConfigParseError - key 是带下划线的整数

```ac
1_000: x
```

## 70. [进阶] ConfigParseError - key 是六十进制整数

```ac
1:30: x
```

## 71. [进阶] ConfigParseError - key 是科学计数法形态的字符串

```ac
1e3: x
```

## 72. [进阶] ConfigParseError - key 是加引号的浮点数

```ac
"3.5": x
```

## 73. [进阶] ConfigParseError - key 是加引号的科学计数法

```ac
"1e-5": x
```

## 74. [进阶] ConfigParseError - key 被 !!str 强制成纯数字文本

```ac
!!str 12: x
```

## 75. [进阶] ConfigParseError - key 被 !!bool 强制成布尔

```ac
!!bool "true": x
```

## 76. [进阶] ConfigParseError - key 为空

```ac
: x
```

## 77. [进阶] ConfigParseError - key 里夹着 atom 标记

```ac
x${a}: 1
```

## 78. [进阶] ConfigKeyError - 列表索引越界

```ac
sizes: [640, 480]
x: ${sizes[2]}
```

## 79. [进阶] ConfigKeyError - 对非列表使用索引

```ac
n: 1
x: ${n[0]}
```

## 80. [进阶] ConfigParseError - 索引路径非法

```ac
sizes: [1]
x: ${sizes[1:2]}
```

## 81. [进阶] ConfigParseError - key 含方括号

```ac
a[0]: 1
```
