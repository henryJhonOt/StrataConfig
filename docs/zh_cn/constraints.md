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

# 约束与限制

> 层级 L4 约束 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) | 例子: [examples.md](examples.md)

## 一次性解析 (不可变)

所有 `${}` 引用在 `load()` 时**一次性**完成解析. 解析后**禁止**热更新引用字段 - 修改一个 key 不会传播到引用它的其他 key.

因此覆盖分成两个阶段:

| 写入方式 | 时机 | 派生值 |
|----------|------|--------|
| `load(..., preoverrides="k=v")` | 求值**之前** | 重新计算 |
| `load(..., overrides="k=v")` / `apply_overrides(...)` / `safe_set(...)` | 求值**之后** | 保持原值 |

post 阶段的值是最终值, 不展开 `${}` / `$ENV{}` / 表达式; 想改派生值只能显式覆盖它, 或者改用 `preoverrides`.

---

## 覆盖语义

StrataConfig 中**所有** dict 覆盖操作遵循统一规则, 两种模式:

| 模式 | 行为 |
|------|------|
| **override** | 后者**递归合并**进前者 - 只覆盖同名子字段, 未涉及的字段全部保留; 删除用 `__delete__: true`; list 整体替换 |
| **default** | 前者已存在则**完整保留**, 不做任何修改 |

`__delete__` 是默认 `false` 的控制字段 (宏, 消费后自动剥离), 出现在 override 的 dict 值中:

| 写法 | 效果 |
|------|------|
| `key: {__delete__: true}` | 删除该 key (无 include 时忽略) |
| `key: {__delete__: true, x: 1}` | 先清空, 再写 `x: 1` -> 只剩 `{x: 1}` |
| `key: {x: 1}` | 递归合并, 保留该 key 的其他字段 |

适用场景:

| 操作 | 模式 |
|------|------|
| `!include` 同名 key | override (递归合并) |
| `__base__` 列表合并 | override (递归合并, 后面覆盖前面) |
| `safe_set(mode="override")` | override (递归合并) |
| `safe_set(mode="default")` | default |
| `load(preoverrides="k=v")` | override (源文本语义, 求值前) |
| `apply_overrides(...)` | override (递归合并) |
| `load(overrides="k=v")` | override (等价于 load 后调用 `apply_overrides`) |

> list 在覆盖时**整体替换**, 不做按元素合并 - 想改 list 中一个元素必须重写整个 list. 详细 case 见 [include 与 `__delete__` 机制](include.md).

### `__delete__` 约束

| 约束 | 说明 |
|------|------|
| 值类型 | 只接受 YAML 布尔真值 (`true` / `True` / `yes`); 字符串 `"true"`, 数字等**不触发**删除 |
| 适用对象 | 只对 **dict 值**有意义; 覆盖标量时 `{__delete__: true}` 会删除该标量 |
| list | list 整体替换; `__delete__` 只能删整个 list, **不能**删单个元素 |
| 宏名保留 | `__delete__` 是保留宏名, 不可作为业务字段名 (写入后会被剥离/消费) |
| 消费后 | 自动剥离, 不跨 `!include` 传播, 不在最终配置中残留 |

> **统一性**: `!include`, `__base__`, `safe_set`, `apply_overrides` 全部执行同一套"递归合并 + `__delete__`"语义, 无例外.

---

## 保留字符

### StrataConfig 扩展

| 字符 | 作用 | Key | Value |
|------|------|:---:|:---:|
| `!` | Tag 前缀 (`!include` / `!expr` / `!text`) | ❌ | ✅ (普通字符, 仅 `!name` 组合保留) |
| `${` / `$ENV{` | atom 起始 | ❌ | ✅ (这就是引用; 想要字面文本用 `$$`) |
| `}` | atom 结束 | ❌ | ✅ (配对使用) |
| `:-` | `${key:-default}` 的默认值分隔符 | ✅ | ✅ (只在 `${}` 内有含义) |
| `.` | `safe_get`/`safe_set` 字符串形式中的路径分隔符 | ✅ | ✅ |
| `"` | 字符串引号 | ❌ | ✅ (需 `\"` 转义) |
| `\` | 转义字符 (仅在 `"..."` 内有效) | ❌ | ✅ (需 `\\` 转义) |
| `$$` | **唯一的转义**: 输出一个字面量 `$` | ❌ | ✅ |

### 继承自 YAML

| 字符 | 作用 | Key | Value |
|------|------|:---:|:---:|
| `#` | 行注释 (`value#tag` 可用, 仅 `: #comment` 视为注释) | ❌ | ✅ |
| `&` / `*` | 锚点与别名 | ❌ | ✅ (YAML 层就解析掉了, 值层看到的是展开后的值) |
| `{` `}` / `[` `]` | Flow 集合 | ❌ | ✅ (需引号包裹, 否则解析为 YAML dict/list) |
| `>` / `\|` | 块标量 | ❌ | ❌ |

> 想写字面的 `$` / `${` / `$ENV{`: **只有 `$$` 一条路**, 加引号没用 (`"${x}"` 里的 atom 照样展开).
>
> **已知限制**: dump 侧不做 `$$` 重转义. `show: $${name}` 加载后是文本 `${name}`,
> `dump()` 写出的却是 `show: ${name}`, 再加载就变成引用. 需要往返保真时,
> 不要在最终配置里存字面的 `${`.
> `/ * ( ) , + - { }` 这些字符本身不需要转义 - 它们只在进了算式通道时才是运算符,
> 而进不进那条通道由 [分类规则](semantics.md#5-分类规则-曾经的启发式-现在是全函数)决定.

---

## YAML 版本基线与类型

### 解析器

- 使用 PyYAML, 它只实现 **YAML 1.1**, 没有 YAML 1.2 模式.
- `%YAML 1.2` 指令**不会**改变语义: PyYAML 只检查主版本是 1.x, 然后继续用 1.1 的隐式解析规则.
- StrataConfig 不替换 PyYAML 的 implicit resolver, 所以 YAML 1.1 把字符串读成数字 / 布尔 / 日期的
  行为全部保留.
- 真正的 YAML 1.2 需要换解析器 (例如 ruamel.yaml), 这不是一个配置开关.

### 值 (YAML 1.1)

| 写法 | 读成 | 类型 |
|------|------|------|
| `true` / `True` / `TRUE` | `True` | bool |
| `yes` / `Yes` / `YES` | `True` | bool |
| `on` / `On` / `ON` | `True` | bool |
| `false` / `False` / `FALSE` | `False` | bool |
| `no` / `No` / `NO` | `False` | bool |
| `off` / `Off` / `OFF` | `False` | bool |
| `y` / `Y` / `n` / `N` | 原样 | str |
| `~` / `null` / `Null` / `NULL` / 空值 | `None` | null |
| `0` / `42` / `-3` / `+3` | 对应整数 | int |
| `010` | `8` | int (八进制) |
| `0x10` | `16` | int (十六进制) |
| `0b101` | `5` | int (二进制) |
| `1_000` | `1000` | int (下划线可读性分隔) |
| `1:30` | `90` | int (六十进制) |
| `1:30.5` | `90.5` | float (六十进制) |
| `08` | `"08"` | str (非法八进制, 退回字符串) |
| `0o10` | `"0o10"` | str (1.2 的写法, 1.1 不识别) |
| `0.5` / `.5` / `1.0e-5` | 对应浮点数 | float |
| `1e3` / `1e-5` | 原样 | str (指数前没有小数点) |
| `.inf` / `-.inf` / `.nan` | 无穷 / NaN | float |
| `2016-10-16` | 对应日期 | date |
| `2016-10-16 10:20:30` | 对应时间 | datetime |
| `2 + 3` / `min(1, 2)` / `v1.4.4` | 原样 | str |

YAML 的标准 tag 可以直接用: `!!str 12` -> `"12"`, `!!int "12"` -> `12`,
`!!bool "true"` -> `True`, `!!float "12"` -> `12.0`.
单感叹号的 `!str` **不是** YAML tag, 也不在 StrataConfig 的注册表里, 会报 `ConfigParseError`;
AC 自己的 tag 只有 `!expr` / `!text` / `!include`.

### dump 的保真度

`load` -> `dump` 保证 **Python 类型和值**, 不保证 **源文件拼写**:

| 源文件 | load 后 | dump 写出 |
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

- 注释, 空行, 锚点 / 别名的原始写法, 引号样式, 数字拼写全部不会保留.
- 默认 `sort_keys=True` (PyYAML 默认), key 按字母序写出; 传 `sort_keys=False` 可保持插入顺序.
- 含字面 `${` 的值还有已知限制: dump 不重新转义 `$$`, 见上面的保留字符一节.

### YAML 1.1 与 1.2 的差异 (信息性)

| 写法 | 当前 (YAML 1.1) | YAML 1.2 core |
|------|-----------------|---------------|
| `yes` / `on` | bool | str |
| `010` | int `8` | str |
| `0o10` | str | int `8` |
| `1_000` | int `1000` | str |
| `1:30` | int `90` | str |
| `1e3` | str | float |
| `08` | str | str |
| `2016-10-16` | date | str |

> 本库不模拟 YAML 1.2. 上表只用来说明 `%YAML 1.2` 为什么不能改变行为.

---

## Key 中含 `.` (点号)

PyYAML **允许** key 中包含 `.` (如 `model.v2: 42`). 但 `safe_get` / `safe_set` 的**字符串形式**会将 `.` 视为路径分隔符:

```python
cfg = StrataConfig({"model.v2": 42})

cfg.safe_get("model.v2")          # -> None  (分割为 ["model", "v2"], 均不存在)
cfg.safe_get(["model.v2"])        # -> 42    (列表形式, 字面 key)
```

**规则**: 访问含 `.` 的 key 时, 始终使用列表形式. 纯字符串 key (不含 `.`)两种形式等价.

---

## 表达式限制

- **仅数值运算** - 操作数只接受数字和"数字形态的字符串" (`"5"` -> 5, `"1e-5"` -> float);
  其它类型 (bool, null, 日期, 容器, 普通文本) -> `ConfigExpressionError`. 没有隐式降级成文本这条路
- 运算符: `+ - * / // % **` 与一元 `+ -`, 优先级和结合性照抄 Python (`-2 ** 2 == -4`, `2 ** 3 ** 2 == 512`)
- 函数: `min()` / `max()` (可变参数, 至少一个), `abs()` / `floor()` / `ceil()` (一个), `round()` (一个或两个, 第二个必须是整数)
- `**` 的指数绝对值上限 `10000`, 结果为复数 (如 `(-8) ** 0.5`) 报错
- 未加引号的 `${dir}/${name}` 形状是**除法** (两个 atom 相除), 操作数是字符串 -> 报错.
  要拼路径请加引号: `"${dir}/${name}"`
- 版本号这类值不会被误判: 是否算式由语法决定, 不看内容.
  `v1.4.4+${x}` 里 `1.4.4` 后面跟着 `+`, 整体不匹配算式文法 -> 拼接

## 三元选择与类型规则

`!if` 的条件是严格 bool. 比较两侧必须同型; `int` / `float` 同属 `number`, 可以比较.
类型不匹配报 `ConfigTypeError`, 不会静默变成 false.

| 运算 | 规则 | 违反时 |
|------|------|--------|
| `cond` 整体 | 必须是 bool | `ConfigTypeError` |
| `select` 第一个参数 | 必须是 bool | `ConfigTypeError` |
| `==` / `!=` | 两侧同属 `bool` / `number` / `string` / `null` / `date` / `datetime` | `ConfigTypeError` |
| `<` `<=` `>` `>=` | 两侧都是 `number` | `ConfigTypeError` |
| `not` | 操作数是 bool | `ConfigTypeError` |
| `and` / `or` | 操作数应为 bool | `ConfigWarning`, 按 Python 真值继续 |
| `list` / `dict` 比较 | 暂不支持 | `ConfigTypeError` |
| `list` / `dict` 作为 cond | 暂不支持 | `ConfigTypeError` |

```ac
# 合法
!if 16 if ${epochs} > 200 else 8
!if 16 if ${epochs} > 200.0 else 8          # int vs float, 同属 number
!if true if ${use_cache} and (not ${debug}) else false

# ConfigTypeError
!if 1 if ${epochs} == "200" else 0          # number vs string
!if 1 if ${flag} == 1 else 0                # bool vs number
!if 1 if "a" < "b" else 0                   # 排序只接受 number
!if 1 if ${list} == ${other} else 0         # 容器比较暂不支持
```

### `and` / `or` 的 warning

`and` / `or` 保留短路, 只有实际被求值的一侧才检查类型. 非 bool 操作数不中止加载:

```text
ConfigWarning: 'and' got non-bool operand int 1 on the right
  at 'model' in train.ac
  expression: ${flag} and ${count}
  fallback: used bool(1) = True
```

- 结果始终是 bool.
- `false and ${missing}` / `true or ${missing}` 不会求值右侧, 也不会报 missing.
- 用 `warnings.simplefilter("error", ConfigWarning)` 可以把 warning 提升为异常.

### 分支限制

- 分支是 AC 值, 不是任意 Python 表达式: 裸写 `2 + 3` 是字符串; 要算式写 `expr(2 + 3)`
  或 `${2} + ${3}`.
- `expr(...)` 等价于 `!expr`, 结果必须是数字; `text(...)` 等价于 `!text`, 强制文本.
- 分支级 `!expr` / `!text` / `!include` / 额外 `!if` 前缀当前不支持; 用
  `expr(...)` / `text(...)`, 因为一个 YAML 值只能有一个 tag.
- 数值 `select` 只接受数字分支; 字符串分支用 `!if select(...)`.
- 一个值一个 `!if` tag; 不同 key 各自写自己的 tag.
- `!if` 是值层, 不能控制 `!include` 目标, `__base__`, `__delete__` 或 key 是否存在.
- 容器比较 / 容器 cond 当前不支持; 后续会在 `typecheck.py` 的类型表里扩展.

合法例子见 [examples.md](examples.md) 第 25-29 节, 类型错误见第 61-67 节; 完整消息见
[错误与诊断](errors.md).

## 列表索引

`${}` 路径支持 `[index]`:

```ac
sizes: [640, 480]
w: ${sizes[0]}
last: ${sizes[-1]}
cell: ${matrix[1][0]}
dim: ${model.layers[1].dim}
```

- 只支持 list / tuple; 不支持字符串, dict, 切片.
- 支持负索引; `[-1]` 是最后一个元素.
- 必须写 `[0]`, 不能写 `.0`.
- 只读; `safe_get` / `safe_set` / override 路径不支持索引.
- 越界或对非列表索引 -> `ConfigKeyError`.
- `[` / `]` 是路径保留字符, key 中不允许出现方括号.

## Key 的禁止项

key 的校验分两步, 任一步失败都报 `ConfigParseError`:

1. YAML 1.1 先决定 key 的类型. **非字符串** (bool / int / float / null / date / datetime)
   直接拒绝.
2. 字符串 key 再按 StrataConfig 规则检查: **不能是纯数字**, **不能含** `${` / `$ENV{`.

### 第一步: YAML 读出来必须是字符串

| 禁止 | 例子 | 理由 |
|------|------|------|
| bool | `true: x`, `yes: x`, `on: x`, `off: x`, `YES: x` | YAML 读成 `True` / `False` |
| int | `12: x`, `-3: x`, `+3: x`, `010: x`, `0x10: x`, `0b101: x`, `1_000: x`, `1:30: x` | YAML 读成整数 |
| float | `3.5: x`, `.inf: x`, `.nan: x`, `1:30.5: x` | YAML 读成浮点数 |
| null | `null: x`, `Null: x`, `NULL: x`, `~: x` | YAML 读成 `None` |
| 日期 | `2016-10-16: x` | YAML 读成 `date` |
| 空 key | `: x` | YAML 语法错误 |

注意 YAML 1.1 的边界: `08` / `0o10` / `y` / `nan` **是字符串**, 所以它们作为 key 合法;
`010` / `0x10` / `1:30` / `.nan` **不是字符串**, 作为 key 非法.

### 第二步: 字符串不能是纯数字, 也不能含 atom 标记

| 禁止 | 例子 | 理由 |
|------|------|------|
| 纯数字 | `"12": x`, `"0.5": x`, `"1e3": x`, `"1e-5": x`, `"-0": x`, `"1_000": x` | `${12}` 是字面量而不是查找. 三种 atom 语法互斥的前提就是"key 不能是数字" |
| 显式 tag 后仍是纯数字 | `!!str 12: x` | tag 只把类型变成字符串, 纯数字检查仍然拒绝 |
| 带 `!if` tag | `!if 1 if ${flag} else 0: x` | `!if` 是值选择器, 不能当 key |
| 含方括号 | `a[0]: x`, `"a[0]": x` | `[` / `]` 是 `${}` 路径的索引语法 |
| 含 atom 标记 | `${a}: 1`, `x$ENV{H}: 1`, `x${a}: 1` | key 是名字, 不是值; 引用只能写在等号右边 |

"纯数字"的判据是 `atoms.NUMBER_RE`, 即 AC 自己的数字文法: 可选负号, 十进制整数, 可选小数,
可选指数; 不接受 `+`, 前导零多位数, 十六 / 八进制前缀和冒号. 所以:

| 字符串 key | 结果 | 原因 |
|------------|------|------|
| `"12"` / `"3.5"` / `"1e3"` / `"1e-5"` / `"-0"` / `"1_000"` | 拒绝 | 命中数字文法 |
| `"08"` / `"010"` / `"0o10"` / `"0x10"` / `"1:30"` / `"+3"` | 允许 | 不命中数字文法 |

### 合法 key

| 写法 | 说明 |
|------|------|
| `name` / `n5` / `_x` / `中文键` | 普通字符串 |
| `"true"` / `"null"` / `"2016-10-16"` | 引号阻止 YAML 读成 bool / null / date |
| `!!str true` / `!!str null` | 显式 tag 强制成字符串 |
| `08` / `0o10` / `y` / `nan` | YAML 1.1 本来就是字符串 |
| `"1:30"` / `"+3"` / `"010"` | 引号后不命中 AC 的数字文法 |
| `a.b` | 允许; 访问时用列表形式 `["a.b"]` |

全部可运行例子见 [examples.md](examples.md) 的合法 22-24 与非法 1-7, 45-60 节.

### Override 路径的额外限制

`preoverrides` / `overrides` / `apply_overrides` 的 key 路径 (`a.b.c`) 在写入前整体校验,
以下情况报 `ConfigParseError`:

| 禁止 | 例子 | 理由 |
|------|------|------|
| 空段 | `a..b=1`, `.a=1` | 点号是分隔符, 空段不是合法 key |
| 宏段 | `__meta__.x=1` | `__XXX__` 是文件私有元配置, 不是配置数据 |
| 非法 key | `12=x`, `a${b}=1` | 与文件解析期同一套 key 校验 |

## Python 版本

Python 3.10-3.13. 类型注解来自 `typing` + `typing_extensions`.
