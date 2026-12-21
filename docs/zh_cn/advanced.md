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

# 深入

> 层级 L2 进阶 | 上一篇: [基础](basics.md) | 参考: [语法](syntax.md) / [约束](constraints.md) / [错误](errors.md)

这一页覆盖剩余 20%: 完整表达式, 三元的高级形态, include 边界, 两阶段 override,
类型与 dump, 诊断, 以及所有函数和方法的速查.

## 1. 表达式与函数

### 1.1 文法

```text
expr    ::= add
add     ::= mul   ( ("+" | "-") mul )*
mul     ::= unary ( ("*" | "/" | "//" | "%") unary )*
unary   ::= ("-" | "+") unary | power
power   ::= primary [ "**" unary ]        # 右结合
primary ::= number | atom | "(" expr ")" | call
call    ::= ident "(" expr ( "," expr )* ")"
```

- 优先级和结合性同 Python: `-2 ** 2 == -4`, `2 ** 3 ** 2 == 512`.
- `**` 指数绝对值上限 `10000`.
- 除零 / 模零 / 复数结果 (`(-8) ** 0.5`) 报 `ConfigExpressionError`.
- 表达式只产出数字; 非数字操作数直接报错, 不退化成文本.

### 1.2 函数

| 函数 | 参数 | 说明 |
|------|------|------|
| `min(a, b, ...)` | 至少 1 个 | 最小值; 单参数是恒等 |
| `max(a, b, ...)` | 至少 1 个 | 最大值; 单参数是恒等 |
| `abs(x)` | 1 个 | 绝对值 |
| `round(x[, n])` | 1 或 2 个 | 第二个参数必须是整数 |
| `floor(x)` | 1 个 | 向下取整 |
| `ceil(x)` | 1 个 | 向上取整 |

例子:

```ac
best: min(${warmup}, ${base})
clamped: max(0, ${lr} * ${scale})
rounded: round(${loss}, 3)
half: !expr 2 + 3
```

数值 `select` 是 special form, 不是普通函数:

```ac
batch: !expr select(${large}, 256, 64)
workers: !expr select(${epochs} > 200, 16, 8)
mode_id: !expr select(${mode} == "qat", 1, 0)
```

- 第一个参数是条件, 支持比较和 `and` / `or` / `not`.
- 后两个参数只能是数字.
- 只求值选中的分支.
- 字符串分支用 `!if select(...)`.

### 1.3 列表索引

```ac
sizes: [640, 480]
w: ${sizes[0]}
last: ${sizes[-1]}
cell: ${matrix[1][0]}
dim: ${model.layers[1].dim}
```

- 只读访问: `${}` 路径支持 list / tuple 索引; `safe_get` / `safe_set` / override 路径暂不支持.
- 只能写 `[0]`, 不能写 `.0`; 不支持切片.
- 支持负索引.
- 越界或对非列表使用索引报 `ConfigKeyError`.
- `[` / `]` 是路径保留字符, key 中不允许出现方括号.
- 索引可以出现在表达式, 默认值和三元条件里:
  ```ac
  total: ${sizes[0]} + ${sizes[1]}
  w: ${nope:-${sizes[0]}}
  x: !if 1 if ${sizes[0]} > 0 else 0
  ```

## 2. 三元完整规则

### 2.1 中缀与嵌套

```ac
model: !if QATModel if ${key.params}==qat else FP32Model
size: !if 64 if ${huge} else 32 if ${large} else 16
```

- 一个值一个 `!if`.
- 右结合: `A if c1 else B if c2 else C` = `A if c1 else (B if c2 else C)`.
- `then` 分支裸嵌套需要括号: `(A if c1 else B) if c2 else C`.

### 2.2 函数形式

```ac
model: !if select(${key.params}==qat, QATModel, FP32Model)
batch: !if select(${large}, 256, 64)
```

参数顺序 `(cond, then, else)`. 没有 `if(...)` 函数.

### 2.3 分支表达式

```ac
sum: !if expr(${a} + ${b}) if ${flag} else 0
five: !if expr(2 + 3) if ${flag} else 0
label: !if text(${a} + ${b}) if ${flag} else ""
pick: !if select(${flag}, expr(2 + 3), 0)
```

- `expr(...)` 等价于 `!expr`: 结果必须是数字.
- `text(...)` 等价于 `!text`: 强制模板/文本.
- `text(${a})` 返回字符串 `"10"`, 而 `"${a}"` 仍是类型保留的引用.
- 不能写 `!if !expr ...`: 一个 YAML 节点只能有一个 tag.
- 分支级 `!expr` / `!text` / `!include` / 额外 `!if` 前缀不支持; 用 `expr()` / `text()`.

### 2.4 条件文法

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
- 条件结果必须是 bool; 不做 `0/1` 或字符串真值转换.
- `==` / `!=` 两侧必须同型; 类型不同报 `ConfigTypeError`.
- `<` `<=` `>` `>=` 只接受数字.
- `int` / `float` 同属 `number`, 可以比较.
- `and` / `or` 短路; 非 bool 操作数给 `ConfigWarning`, 按 Python 真值继续.
- `not` 只接受 bool.
- 容器 (`list` / `dict`) 当前不能比较, 也不能作为 cond.
- 类型错误和 warning 的字段见 [错误与诊断](errors.md).

### 2.5 YAML 边界

`!if` payload 是一个 YAML 标量:

```ac
# 错误: then 分支以引号开头
model: !if "resnet101" if ${large} else "resnet50"

# 正确: 整个 payload 用外层引号
model: !if '"resnet101" if ${large} else "resnet50"'

# 更清楚: 用 select
model: !if select(${large}, "resnet101", "resnet50")
```

分支文本含 `: ` 或 ` # ` 时同理. then 分支不含空格/特殊字符时不用引号.

## 3. include 与合并边界

```ac
__base__:
  - !include ./base.ac
  - !include ./data.ac

model: !include ./resnet.ac
backbone: !include [./pretrain.ac, model.args.backbone]
```

- 非绝对路径相对当前文件; 仅 `/` 开头是全局路径.
- `[file, sub.path]` 只抽取被引入文件的子结构; 子路径不存在会列出可用 key.
- 同名 key 递归合并; list 整体替换.
- `__delete__: true` 删除 key; 与其它字段同时出现时先清空再写入.
- `__XXX__` 宏是文件私有的, 求值后剥离, 不跨 include 传播.
- include 链中重复同一文件 = 真循环; 同一文件挂多个 key 各自展开.
- 最大 include 深度默认 6, 可用 `max_depth` 调整.

### 替换 include 目标

`includeoverrides` 在任何文件被读取之前替换 include 目标:

```python
StrataConfig.load(
    "train.ac",
    includeoverrides="./base.ac::/data/large/base.ac",
)
```

```text
A::B                 # 用 B 替换 A
A::[B, C]            # 原 A 丢弃, B/C 按顺序 merge
__base__::[B, C]     # 只替换根文件的 __base__ 列表
```

- replacement 相对包含该 `!include` 的文件; `/` 开头绝对.
- 列表替换会 deep merge, 结果仍是 dict.
- `__base__` 只作用于根文件.
- 未命中的 target 发 `ConfigWarning`.

完整机制见 [include](include.md).

## 4. 两阶段 override

```python
cfg = StrataConfig.load(
    "train.ac",
    preoverrides="epochs=800",
    overrides="T_max=750",
)
```

| 阶段 | 值怎么读 | 派生值 | 能写 `!if` 吗 |
|------|----------|--------|----------------|
| `preoverrides` | 源文本 (`${}` / `$ENV{}` / `!expr` / `!if` / 引号) | 重算 | 能 |
| `overrides` / `apply_overrides` | 最终 YAML, 不再求值 | 不变 | 不能, 会按文本保存 |

要点:

- 路径按精确路径生效: `x.flag=true` 只覆盖 `x` 子树里的 `flag`.
- 根上的 `flag=true` 不会自动覆盖 include 子树里的 `x.flag`.
- preoverride 可以改条件, 从而改变 `!if` 选择.
- 错误带 `origin` 和 `stage`; pre 阶段错误消息带 `(from preoverride ...)`.
- 路径段不能为空, 不能是 `__XXX__` 宏, 不能是纯数字.

详见 [CLI](cli.md).

## 5. 类型与 dump

`to_dict()` 返回纯 dict; `dump()` 写回 YAML.

- `load` -> `dump` 保证 **Python 类型和值**, 不保证 **源文件拼写**:
  - `yes` / `on` / `TRUE` -> `true`
  - `010` -> `8`; `0x10` -> `16`; `1_000` -> `1000`; `1:30` -> `90`
  - `~` -> `null`; `"hello"` -> `hello`
  - `!!str 12` -> `'12'`; `08` / `1e3` 保持字符串
- dump 默认 `sort_keys=True`, key 按字母序; 传 `sort_keys=False` 保持插入顺序.
- 注释, 空行, 锚点/别名的原始写法, 引号样式不会保留.
- 不可序列化值 (dataclass / 自定义类 / `frozenset`) 报 `ConfigSerializeError`,
  消息带 key path; `dump(safe_mode=False)` 可写任意对象, 但会带 `!!python/object`.

## 6. 诊断

```python
from strata_config import (
    StrataConfigError,
    ConfigErrorCode,
    ConfigTypeError,
    ConfigWarning,
)
```

- `ConfigTypeError` (`TYPE`) 是 `ConfigExpressionError` 的子类.
- `ConfigWarning` 是 `UserWarning`, 不中止加载; 目前用于 `and` / `or` 的非 bool 操作数.
- 错误字段: `code`, `origin`, `path`, `stage`, `source_text`, `expected`, `actual`.
- 提升 warning:
  ```python
  warnings.simplefilter("error", ConfigWarning)
  ```
- 消息格式, pipeline 检查矩阵和排错顺序见 [错误与诊断](errors.md).

## 7. 一次性解析与活节点

- 所有 `${}` 在 `load()` 时完成一次, 之后不重新求值.
- `safe_get` / 属性访问返回树中的**活节点**, 不拷贝.
- 修改返回值会改配置; 需要独立副本用 `copy.deepcopy` 或 `to_dict()`.
- `safe_set` 是写时包装 + 递归合并; list 整体替换.
- 需要修改后重算派生值, 只能重新 `load()`, 或使用 `preoverrides`.

## 8. 特性与函数速查

| 类别 | 写法 | 结果 |
|------|------|------|
| 引用 | `${key}` / `${a.b}` / `${k:-default}` | 值, 类型保留 |
| 环境变量 | `$ENV{NAME}` | 字符串; 缺失报错 |
| 模板 | `prefix_${name}` / `"${a} ${b}"` | 字符串 |
| 强制文本 | `!text ...` / `text(...)` | 字符串 |
| 表达式 | `${a} + ${b}` / `!expr 2 + 3` / `expr(...)` | 数字 |
| 函数 | `min` / `max` / `abs` / `round` / `floor` / `ceil` | 数字 |
| 三元 | `!if A if cond else B` | 选中分支的值 |
| 函数式选择 | `select(cond, then, else)` | 选中分支的值 |
| 文件包含 | `!include file` / `!include [file, sub.path]` | 合并后的值 |
| 删除 | `__delete__: true` | 删除 key |
| 宏 | `__XXX__` | 文件私有, 求值后剥离 |

当前不支持:

- 容器比较, 容器作为 cond, `len` / `has` / `is_empty` 等容器函数.
- 分支级 `!expr` / `!text` / `!include` / 额外 `!if` 前缀.
- `if(...)` 函数.

这些都在解析器和类型层留了扩展点, 见 [维护手册](maintenance.md#扩展三元选择).

## 9. 下一步

| 想知道 | 读 |
|--------|----|
| 所有合法与非法例子, 按常见度分层 | [examples.md](examples.md) |
| 语法完整参考 | [syntax.md](syntax.md) |
| 禁止写法与边界 | [constraints.md](constraints.md) |
| 错误与 warning 分类 | [errors.md](errors.md) |
| 改源码 | [maintenance.md](maintenance.md) |
