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

# 语法参考

> 层级 L2 参考 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) | 例子: [examples.md](examples.md)

## 变量引用 `${}`

### 简单引用

```ac
lr: 0.001
my_lr: ${lr}                   # -> 0.001 (float, 类型保留)
```

### 纯引用 (类型保持)

value **恰好**是一个 `${key}` 时, 结果是那个值本身, **类型不变**:

```ac
batch_size: 64
my_bs: ${batch_size}           # -> 64 (int)
cfg_alias: ${optimizer}        # -> 整个 dict
```

### 数字字面量 atom `${12}`

key 不允许是纯数字 (见 [Key 的写法](#key-的写法)), 所以 `${12}` 永远是**字面量** `12`,
不是查找:

```ac
n: ${12}                       # -> 12 (int)
f: ${0.5} * ${2}               # -> 1.0
```

它的用处是在算式里写字面数字而不打断"整串匹配" (`${a} + ${12}` 与 `${a} + 12` 等价).

### 嵌套路径引用

带点的路径是**绝对路径**, 从 root 开始走:

```ac
dim: ${model.backbone.dim}
```

中间节点本身是引用时, 会先求它的值再往下走:

```ac
block: {dim: 64}
alias: ${block}
d: ${alias.dim}                # -> 64
```

### 列表索引

list / tuple 可以用 `[index]` 取元素:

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

- 只支持 list / tuple, 不支持字符串 / dict / 切片.
- 支持负索引, `[-1]` 是最后一个元素.
- 必须写 `[0]`, **不能写 `.0`**.
- 只能读, 不支持 `safe_get` / `safe_set` / override 路径的索引写入.
- 越界或对非列表使用索引报 `ConfigKeyError`.

`[` / `]` 是路径保留字符, key 中不允许出现方括号.

### 默认值

```ac
warmup_lr: ${optimizer.warmup_lr:-0.0001}   # 找不到用 0.0001
```

默认值按**一个值**解析 (走一遍 YAML 读法), 所以类型是带过来的:

| 写法 | 结果 |
|------|------|
| `${nope:-5}` | int `5` |
| `${nope:-0.0}` | float `0.0` |
| `${nope:-}` | `None` (YAML null) |
| `${nope:-yes}` | `True` (YAML 1.1 bool) |
| `${nope:-010}` | int `8` (YAML 1.1 八进制) |
| `${nope:-08}` | 文本 `08` (YAML 1.1 字符串) |
| `${nope:-1e3}` | 文本 `1e3` (指数前没有小数点) |
| `${nope:-[1, 2]}` | list `[1, 2]` |
| `${nope:-"1 + 2"}` | 文本 `1 + 2` (引号让它保持文本) |
| `${nope:-${base} * 2}` | `base` 的两倍 (default 自己也可以引用) |

### 前向引用

声明顺序无关, 解析在所有文件合并后的完整 dict 上一次性完成:

```ac
effective: ${batch_size} * ${grad_accum}
batch_size: 64
grad_accum: 4                  # -> effective = 256
```

### 作用域

单段名 (`${lr}`) 从**问它的那个节点**的父链由内向外找, 而**跳过同名的自己**:

```ac
lr: 0.1
optimizer:
  lr: ${lr}                    # -> 0.1 (读外层, 不是自己)
```

带点的路径 (`${a.b}`) 是绝对的, 不吃作用域这一套. 所以在 `optimizer.lr` 里写
`${optimizer.lr}` 是**真自指**, 报循环.

### 循环引用

`a: ${b}` / `b: ${a}` -> `ConfigCircularRefError`.
同名引用找不到外层, 又没有默认值 (如 `x: ${x}`) -> 同样报循环.

---

## 环境变量 `$ENV{}`

```ac
data_dir: $ENV{DATA_ROOT}
```

环境变量不存在 -> `ConfigKeyError`. **不支持**默认值语法 (与 `${}` 不同).
值永远是**字符串**, 参与算式时按数字形态决定能否当数字用 (见下).

---

## 转义 `$$`

`$$` 是**唯一**的转义, 它产出一个字面的 `$`. 这一层是**词法**的, 在类别判定之前:

```ac
show: $${lr}                   # -> "${lr}"  (一段文本, 不是引用)
tpl:  "$${a} 和 ${b}"          # -> "${a} 和 <b 的值>"
dollar: "$$"                   # -> "$"
```

引号**不能**保护 `$`: `"${lr}"` 里的引用照样展开, 想留住文本只能用 `$$`.

反过来, `$` 后面不跟 `{` 就只是普通字符 (`$HOME` 原样保留).

> **已知限制**: `dump()` 不会把结果里的字面 `${` 重新转义成 `$${`, 所以"存字面 `${` 再导出再导入"
> 会把它变成引用. 需要往返保真时不要在最终配置里留下字面的 `${`.

---

## 显式通道 `!expr` / `!text`

| 写法 | 强制 |
|------|------|
| `!expr` | 这一串**就是算式**, 解析不了直接报错 |
| `!text` | 这一串**就是文本**, 只做 atom 展开, 不参与算式 |

```ac
half: !expr 2 + 3              # -> 5   (不加 !expr 的话, 没有 atom = 字面量 "2 + 3")
note: !text ${a} + ${b}        # -> "10 + 20"
```

它们在**没有 atom** 时尤其重要: 那种情况下默认落在"字面量", 唯一的另一种可能是引号 -
而引号只能把值推离算式, 不能推进算式.

---

## 表达式

只有 `!expr`, 或**未加引号且整串匹配算式文法且含运算**的值, 才会当算式算.
操作数只接受数字和**数字形态的字符串** (`"5"` -> 5, `"1e-5"` -> float);
`bool` / `null` / 日期 / 容器 / 普通文本 -> `ConfigExpressionError`, **没有**降级成文本这条路.

判定规则 (九步级联) 见[语义模型第 5 节](semantics.md#5-分类规则-曾经的启发式-现在是全函数).
要点是"**看语法, 不看内容**": 形状不匹配就不是算式, 于是版本号这类值不会被误判.

```ac
run_name: v1.4.4+${x}          # "1.4.4" 后面跟着 "+", 整体不匹配文法 -> 拼接
```

### 运算符与优先级

照抄 Python: `**` > 一元 `+ -` > `* / // %` > `+ -`, 同级左结合, `**` 右结合.

```ac
total: ${a} + ${b} * 2         # -> a + (b * 2)
neg_pow: -2 ** 2               # -> -4    (!expr 下)
chain: 2 ** 3 ** 2             # -> 512   (!expr 下)
mod: ${n} % ${k}
step: ${epochs} // ${per_epoch}
```

限制: `**` 指数绝对值上限 `10000`; 除零 / 模零 / 复数值 (`(-8) ** 0.5`) 一律报错.

> 未加引号的 `${dir}/${name}` 形状是**除法**, 而操作数是字符串 -> 报错.
> 要拼路径请加引号: `"${dir}/${name}"`.

### 函数调用

```ac
min_lr: min(${warmup_lr}, ${base_lr})   # 最小值
max_val: max(${a}, ${b}, ${c})          # 最大值 (可变参数)
abs_val: abs(${diff})                   # 绝对值
rounded: round(${lr} * 100, 2)          # 四舍五入 (可选精度, 必须是整数)
floored: floor(${val})                  # 向下取整
ceiled: ceil(${val})                    # 向上取整
```

| 函数 | 参数 | 返回 |
|------|------|------|
| `min(...)` | 1+ 个 | int / float |
| `max(...)` | 1+ 个 | int / float |
| `abs(x)` | 1 个 | int / float |
| `round(x, n?)` | 1-2 个 | int / float |
| `floor(x)` | 1 个 | int |
| `ceil(x)` | 1 个 | int |

未知函数名在**求值期**报 `ConfigExpressionError` (`min()` 参数为空同样是求值期错误).

### 一元负号

```ac
neg: -${a}
neg_expr: -(${a} + ${b})
```

---

## 字符串插值

```ac
name: resnet
output_dir: output/${name}_v2          # -> "output/resnet_v2"
```

atom 与文本混在一起就是拼接, 结果是字符串. 容器值拼进来时用 JSON 风格:

```ac
l: "shape=${shape}"            # shape: [1, 2.5, "three"] -> "shape=[1, 2.5, \"three\"]"
```

### 引号

引号 (`"..."` / `'...'` / `|` / `>`) 是**"这是文本"的声明**, 不是文本的一部分:
它让算式那一支永远不成立, 但**不影响** `${}` 展开, 也不影响 `$$`.

```ac
message: "Hello ${givenname} ${lastname}, welcome!"
text: "2 + 3"                  # -> 文本 "2 + 3" (本来也没 atom, 不加引号也一样)
mixed: "${a} + ${b}"           # -> "10 + 20" (加了引号, 不做加法)
path: "${dir}/${name}"         # -> 路径拼接
```

引号内的 `\"` 与 `\\` 是 YAML 自己的转义, 与 StrataConfig 无关:

```ac
path: "C:\\data\\${name}"
```

---

## 字面量类型 (YAML 1.1)

StrataConfig 不做"二次类型推断": 标量的类型就是 PyYAML 按 YAML 1.1 解析出来的类型.
AC 只在这个结果之上识别 `${}` / `$ENV{}` / `!expr` / `!text`.

| 写法 | 类型 | 值 |
|------|------|----|
| `true` / `yes` / `on` (大小写变体) | bool | `True` |
| `false` / `no` / `off` (大小写变体) | bool | `False` |
| `~` / `null` / `Null` / `NULL` / 空 | null | `None` |
| `42` / `-3` / `+3` | int | 十进制 |
| `010` | int | 八进制 `8` |
| `0x10` / `0b101` | int | 十六 / 二进制 |
| `1_000` | int | `1000` |
| `1:30` | int | 六十进制 `90` |
| `0.5` / `1.0e-5` | float | |
| `.inf` / `-.inf` / `.nan` | float | |
| `2016-10-16` | date | |
| `2016-10-16 10:20:30` | datetime | |
| `08` / `0o10` / `1e3` / `1e-5` | str | 原样保留 |
| `y` / `Y` / `n` / `N` | str | 单字母不是 YAML 1.1 布尔 |
| `2 + 3` / `min(1, 2)` / `v1.4.4` | str | 没有 atom 的算式仍是字面量 |

要点:

- `%YAML 1.2` **不会**切换语义. PyYAML 只实现 YAML 1.1, 该指令只校验主版本.
- 想强制成文本, 用 YAML 的双感叹号 tag: `!!str 12` -> `"12"`. 单感叹号 `!str` 不是合法
  tag; StrataConfig 只注册了 `!expr` / `!text` / `!include`.
- 完整的值表, 1.1 与 1.2 的差异, 以及 dump 的保真度见
  [约束 - YAML 版本基线](constraints.md#yaml-版本基线与类型).

---

## 三元选择 `!if`

`!if` 是值级标记: 一个值只写一次, 内部嵌套不再写 tag. 语法是 Python 式三元:

```ac
model: !if QATModel if ${key.params}==qat else FP32Model
batch: !if 256 if ${large} else 64
workers: !if 16 if ${epochs} > 200 else 8
dtype: !if fp16 if ${precision} == "half" else fp32
```

- 右结合: `A if c1 else B if c2 else C` = `A if c1 else (B if c2 else C)`.
- `then` 分支裸嵌套需要括号: `(A if c1 else B) if c2 else C`, 与 Python 一致.
- ` if ` / ` else ` 前后要求空白.
- 分支是完整 AC 值: YAML 类型, `${}` 引用, 模板, 或嵌套三元.
- 只求值选中的分支; 未选中分支里的缺失 key / 除零不会报错.
- 条件严格: 必须是 bool; 比较两侧必须同型; `int` / `float` 同属 `number`.
- 没有 `if(...)` 函数. 函数形式统一写 `select(cond, then, else)`.

### 函数形式

```ac
model: !if select(${key.params}==qat, QATModel, FP32Model)
batch: !if select(${large}, 256, 64)
```

参数顺序是 `(cond, then, else)`, 与中缀的 Python 顺序相反. `!if` 里的
`select(...)` 分支可以是任意 AC 值.

### 条件文法

```text
cond    ::= or
or      ::= and ("or" and)*
and     ::= not ("and" not)*
not     ::= "not" not | "(" cond ")" | cmp
cmp     ::= operand [ ("==" | "!=" | "<" | "<=" | ">" | ">=") operand ]
operand ::= number | quoted-string | true | false | null
          | bare-word | atom | arithmetic
```

- 裸词是字符串: `qat`, `fp16` 不用引号.
- `==` / `!=` 两侧必须同型; 类型不同报 `ConfigTypeError`.
- `<` `<=` `>` `>=` 只接受数字.
- `and` / `or` 短路; 非 bool 操作数给 `ConfigWarning`, 按 Python 真值继续.
- `not` 只接受 bool.
- 容器 (`list` / `dict`) 目前不能比较, 也不能作为 cond; 文档见[约束](constraints.md#三元选择与类型规则).

### 数值表达式里的 `select`

```ac
batch: !expr select(${large}, 256, 64)
workers: !expr select(${epochs} > 200, 16, 8)
mode_id: !expr select(${mode} == "qat", 1, 0)
```

- 分支只能是数字.
- 条件支持完整条件文法, 包括比较和 `and` / `or` / `not`.
- 含 atom 且是算式时可以直接写: `batch: select(${large}, 256, 64)`.
- 字符串分支请用 `!if select(...)`, 不要写在数值表达式里.

### 分支表达式 `expr()` / `text()`

分支默认按完整 AC 值解析. 如果分支是"没有 atom 的算式", 或者需要强制文本, 用包装函数:

```ac
sum: !if expr(${a} + ${b}) if ${flag} else 0
five: !if expr(2 + 3) if ${flag} else 0
label: !if text(${a} + ${b}) if ${flag} else ""
pick: !if select(${flag}, expr(2 + 3), 0)
```

- `expr(...)` 等价于 `!expr`: 结果必须是数字, 支持函数和 `select(...)`.
- `text(...)` 等价于 `!text`: 强制模板/文本. `text(${a})` 返回字符串 `"10"`,
  而 `"${a}"` 仍是类型保留的引用 (int `10`).
- 两个位置都可用, 也支持 `select(...)` 的参数.
- `text(...)` 内部按原样作为文本: 引号不会被剥掉. 要展开 atom 写 `text(${a})`,
  不要写 `text("${a}")`.
- `expr()` 为空报 `ConfigParseError`; `text()` 为空得到空字符串.
- 字面量以 `expr(` / `text(` 开头时, 用引号保护, 或放进 `select(...)` 的引号分支:
  ```ac
  x: !if 0 if ${flag} else "expr(2 + 3)"
  y: !if select(${flag}, "expr(2 + 3)", "")
  ```

**不能写 `!if !expr ...`.** YAML 一个节点只能有一个 tag; `!if` 已经 tag 了整个值.
`expr()` / `text()` 是标量内部的 AC 语法, 不是第二个 YAML tag. 分支级
`!expr` / `!text` 前缀仍然不支持, 统一用 `expr()` / `text()`.

### YAML 边界

`!if` 的 payload 必须是一个 YAML 标量. 如果 **then 分支以引号开头**, YAML 会把它当成
一个带引号的标量, 后面的 ` if ...` 就成了语法错误:

```ac
# 错误: then 分支以引号开头
model: !if "resnet101" if ${large} else "resnet50"

# 正确: 整个 payload 用外层引号包住
model: !if '"resnet101" if ${large} else "resnet50"'

# 更清楚: 用 select
model: !if select(${large}, "resnet101", "resnet50")
```

分支文本里出现 `: ` 或 ` # ` 时同理, 用外层引号或 `select(...)`.
then 分支不含空格/特殊字符时不必加引号.

### 当前不支持

- 分支级 `!expr` / `!text` / `!include` / 额外的 `!if` 前缀; 表达式和强制文本用
  `expr(...)` / `text(...)`.
- 容器比较和容器 cond.
- `if(...)` 函数.

这些都在解析器里留了扩展点, 不是写死的语法. 类型错误与 warning 的完整消息见
[错误与诊断](errors.md).

---

## Key 的写法

key 必须最终是字符串. 校验分两步, 先由 YAML 定类型, 再由 AC 检查文本:

1. YAML 1.1 先决定 key 的类型. bool / int / float / null / date 等**非字符串** key 直接报
   `ConfigParseError`.
2. 字符串 key 再按 StrataConfig 规则校验: **不能是纯数字**, **不能含** `${` / `$ENV{`,
   **不能含** `[` / `]`.

### 合法 key

| 写法 | 结果 | 说明 |
|------|------|------|
| `name` / `n5` / `_x` / `中文键` | 文本 key | 最普通的形式 |
| `"true"` / `"null"` / `"2016-10-16"` | 文本 key | 引号阻止 YAML 读成 bool / null / date |
| `!!str true` | 文本 key | 显式 YAML tag, 等价于 `"true"` |
| `08` / `0o10` / `y` / `nan` | 文本 key | YAML 1.1 本来就把它们读成字符串 |
| `"1:30"` / `"+3"` / `"010"` | 文本 key | 引号后是字符串, 且不命中 AC 的纯数字文法 |
| `a.b` | 文本 key | `.` 允许; 访问用列表形式 `safe_get(["a.b"])` |

### 非法 key

| 写法 | 原因 |
|------|------|
| `true` / `yes` / `on` / `off` (含大小写变体) | YAML 读成 bool |
| `12` / `-3` / `+3` / `010` / `0x10` / `0b101` / `1_000` / `1:30` | YAML 读成 int |
| `3.5` / `.inf` / `.nan` / `1:30.5` | YAML 读成 float |
| `null` / `Null` / `NULL` / `~` | YAML 读成 null |
| `2016-10-16` | YAML 读成 date |
| `"12"` / `"0.5"` / `"1e3"` / `"1e-5"` / `"-0"` | YAML 是字符串, 但命中 AC 的纯数字文法 |
| `!!str 12` | 显式 tag 只把它变成文本, 纯数字检查仍然拒绝 |
| `!if ...: 1` | `!if` 是值选择器, 不能当 key |
| `a[0]` / `"a[0]"` | `[` / `]` 是 `${}` 路径的索引语法, key 中不允许 |
| `${a}` / `x$ENV{H}` | key 是名字, 引用只能写在值里 |
| 空 key (`: x`) | YAML 语法错误, 同样报 `ConfigParseError` |

> **"纯数字"的判据是 AC 自己的数字文法** (十进制整数 / 小数 / 科学计数法, 可带负号),
> 不是"看起来像数字". 所以 `"08"` / `"010"` / `"0o10"` / `"0x10"` / `"1:30"` / `"+3"`
> 这些写成字符串后可以通过; 而 `12` 会先被 YAML 读成 int, 在第一步就被拒绝.
>
> 完整表格与全部例子见[约束 - Key 的禁止项](constraints.md#key-的禁止项)和
> [例子](examples.md).

---

## 删除控制字段 `__delete__`

`__delete__` 是覆盖语义中的**删除控制字段** (宏, 默认 `false`). 覆盖 (递归合并)一个 dict 时, 用它删除 include 进来的内容:

```ac
optimizer:
  __delete__: true    # 删除 include 进来的整个 optimizer
```

三种形态:

| 写法 | 效果 |
|------|------|
| 无 `__delete__` | 递归合并, 未涉及的字段全部保留 |
| `__delete__: true` | 删除该 key |
| `__delete__: true` + 其他字段 | 先删后写, 只留新字段 |

```ac
optimizer:
  __delete__: true    # 先清空 include 的 optimizer
  type: SGD           # 再写 type -> 只剩 {type: SGD}
```

规则:

- 只对 **dict 值**有意义; 覆盖标量时 `{__delete__: true}` 会删除该标量
- 属于宏家族: 消费后**自动剥离**, 不跨 `!include` 传播
- list 覆盖时**整体替换**, `__delete__` 用于删整个 list (不逐元素删)
- 只接受 YAML 布尔真值 (`true` / `yes`); 字符串 `"true"` 不触发删除

完整机制与所有边界 case 见 [include 与 `__delete__` 机制](include.md).
