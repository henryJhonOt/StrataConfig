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

# 基础

> 层级 L2 基础 | 上一篇: [快速开始](quickstart.md) | 下一篇: [深入](advanced.md)

这一页覆盖日常 80% 的写法: 值, key, 引用, 模板, 简单表达式, 简单三元, include 和 CLI.
完整边界和高级特性见 [深入](advanced.md) 与 [语法参考](syntax.md).

## 1. 心智模型

```text
parse -> preoverrides -> resolve -> StrataConfig -> overrides
```

- **parse**: 读文件, 展开 `!include`, 合并重复 key, 剥离 `__XXX__` 宏.
- **preoverrides**: 在求值前写入 CLI 值, 派生值会重算.
- **resolve**: 一次性展开 `${}`, `$ENV{}`, 表达式和 `!if`.
- **overrides**: 在求值后写入最终值, 不再求值.

所有 `${}` 在 `load()` 时算完. 之后改 key 不会重新求值依赖它的表达式.

## 2. 值

字面量类型由 YAML 1.1 决定, AC 不重新解释:

| 写法 | 结果 |
|------|------|
| `true` / `yes` / `on` | bool `True` |
| `false` / `no` / `off` | bool `False` |
| `~` / `null` | `None` |
| `42` / `-3` / `+3` | int |
| `010` / `0x10` / `0b101` / `1_000` / `1:30` | int (`8` / `16` / `5` / `1000` / `90`) |
| `0.5` / `1.0e-5` / `.inf` / `.nan` | float |
| `08` / `0o10` / `1e3` / `1e-5` | str |
| `2016-10-16` | date |
| `2 + 3` / `min(1, 2)` / `v1.4.4` | str |

完整表见 [约束](constraints.md#yaml-版本基线与类型).

## 3. key

key 先由 YAML 定类型, 再由 AC 校验文本:

1. 必须是字符串.
2. 不能是纯数字.
3. 不能含 `${` / `$ENV{`.
4. 不能带 `!if` tag.

| 合法 | 非法 |
|------|------|
| `name`, `n5`, `中文键` | `12` (int), `"12"` (纯数字文本) |
| `"true"`, `"null"`, `"2016-10-16"` | `true`, `null`, `2016-10-16` |
| `08`, `y`, `nan`, `"1:30"`, `"010"` | `010`, `0x10`, `1:30`, `1e3` |
| `a.b` (访问用 `safe_get(["a.b"])`) | `${a}`, `x$ENV{H}` |

完整规则见 [约束](constraints.md#key-的禁止项).

## 4. 引用 `${}`

```ac
lr: 0.001
name: resnet50
model:
  args:
    dim: 64

alias: ${lr}                 # 0.001, 类型保留
nested: ${model.args.dim}    # 64
fallback: ${nope:-5}         # 5 (int)
empty: ${nope:-}             # None
env: $ENV{HOME}              # 环境变量, 字符串
```

- `${key}`: 取一个值, 类型保留.
- `${a.b.c}`: 带点的路径从 root 开始, 是绝对路径.
- `${key:-default}`: 缺失时用默认值; 默认值按 YAML 值解析, 带类型.
- `$ENV{NAME}`: 取环境变量; 没有默认值语法, 缺失报 `ConfigKeyError`.
- `list` / `tuple` 可以用 `${list[0]}` / `${list[-1]}` 取元素; 必须写 `[0]`, 不能写 `.0`.
- 支持前向引用; 循环引用报 `ConfigCircularRefError`.

## 5. 模板与引号

```ac
name: resnet
a: 10
b: 20

path: output/${name}_v2        # "output/resnet_v2"
msg: "Hello ${a} ${b}"         # "Hello 10 20"
sum_text: !text ${a} + ${b}    # "10 + 20"
show: $${name}                 # "${name}" ($$ 是唯一转义)
```

要点:

- 加引号**挡不住** `${}` 展开, 它只是声明"这是文本".
- 引号会否决算式通道: `"${a} + ${b}"` 是模板 `"10 + 20"`.
- 整串就是一个 atom 时, 引号不改变它是引用: `"${a}"` 仍是 int `10`.
- 没有 atom 的 `2 + 3` 是字符串; 要算写成 `!expr 2 + 3` 或 `${2} + ${3}`.

## 6. 简单表达式

```ac
total: ${a} + ${b} * 2
steps: ${epochs} // ${per_epoch}
mod: ${n} % ${k}
power: ${2} ** ${10}
half: !expr 2 + 3
best: min(${warmup}, ${base})
```

- 运算符: `+ - * / // % **` 与一元 `+ -`, 优先级同 Python.
- 函数: `min` / `max` / `abs` / `round` / `floor` / `ceil`.
- **仅数值**: 非数字操作数报 `ConfigExpressionError`, 不会退化成文本.
- `**` 指数绝对值上限 `10000`; 除零 / 模零 / 复数结果报错.
- `!expr` 强制算式; 普通 plain 值只有含 atom 且完整匹配算式时才自动计算.

完整文法和函数表见 [语法](syntax.md) 与 [深入](advanced.md#1-表达式与函数).

## 7. 简单三元 `!if`

```ac
large: true
batch: !if 256 if ${large} else 64
model: !if QATModel if ${key.params}==qat else FP32Model
workers: !if 16 if ${epochs} > 200 else 8
```

- 一个值只写一个 `!if`, 内部可以继续嵌套.
- 条件是 bool; 比较两侧同型; `int` / `float` 同属 `number`.
- 分支是完整 AC 值; 只求值选中的分支.
- 函数形式: `!if select(${large}, 256, 64)`.
- 分支要算式: `!if expr(2 + 3) if ${flag} else 0`.
- 分支要强制文本: `!if text(${a} + ${b}) if ${flag} else ""`.

没有 `if(...)` 函数. 详见 [语法](syntax.md#三元选择-if).

## 8. include 与合并

```ac
__base__:
  - !include ./base.ac
  - !include ./data.ac

model: !include ./resnet.ac
backbone: !include [./pretrain.ac, model.args.backbone]
```

- 非绝对路径相对**当前配置文件**目录; 仅 `/` 开头是全局路径.
- 同名 key **递归合并**, 只覆盖同名子字段.
- list 整体替换, 不逐元素合并.
- `__delete__: true` 删除 key; 与其它字段同时出现时先清空再写入.
- `__XXX__` 宏是文件私有的, 不会通过 include 外传.
- 同一文件在 include 链中重复 = 真循环, 报 `ConfigIncludeError`.
- 需要在 CLI 换 include 文件时用 `load(includeoverrides="./base.ac::./alt.ac")`;
  详见 [include](include.md).

完整规则见 [include](include.md).

## 9. CLI 覆盖

```python
cfg = StrataConfig.load("train.ac", preoverrides="epochs=800")
cfg = StrataConfig.load("train.ac", overrides="T_max=750")
cfg.apply_overrides("optimizer.lr=0.01")
```

| 阶段 | 写法 | 值语义 | 派生值 |
|------|------|--------|--------|
| pre | `preoverrides="..."` | 源文本: `${}` / `$ENV{}` / `!if` / 引号都生效 | 重算 |
| post | `overrides="..."` / `apply_overrides(...)` | 最终 YAML, 不再求值 | 不变 |

- 空格分隔 `key=value`; 含空格的值用单引号.
- 空值必须写 `x=null`; `x=` 报错.
- 路径段不能为空, 不能是 `__XXX__` 宏, 不能是纯数字.

详见 [CLI](cli.md).

## 10. 常见错误怎么查

| 现象 | 常见原因 |
|------|----------|
| `ConfigParseError` | key 非法 / `${` 没闭合 / YAML 写错 / `!if` 缺 `else` |
| `ConfigKeyError` | `${name}` 或 `$ENV{V}` 不存在且无默认值 |
| `ConfigExpressionError` | 非数字参与算术 / 除零 / 未知函数 |
| `ConfigTypeError` | 条件非 bool / 比较两侧类型不同 / 容器比较 |
| `ConfigCircularRefError` | `${}` 循环引用 |
| `ConfigWarning` | `and` / `or` 的非 bool 操作数, 不中止加载 |

看 `exc.code`, `exc.path`, `exc.stage`, `exc.source_text` 通常就能定位. 完整消息格式见
[错误与诊断](errors.md).

## 11. 下一步

| 想知道 | 读 |
|--------|----|
| 完整表达式 / 函数 / 三元 / override 边界 | [深入](advanced.md) |
| 所有合法与非法例子 | [examples.md](examples.md) |
| 语法完整参考 | [syntax.md](syntax.md) |
| 错误与 warning | [errors.md](errors.md) |
