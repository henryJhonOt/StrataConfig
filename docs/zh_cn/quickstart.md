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

# 快速开始

> 层级 L1 入门 | 下一篇: [基础](basics.md) | 例子: [examples.md](examples.md) | 规则: [syntax.md](syntax.md)

这一页只做一件事: 让你在 5 分钟内跑通一个 `.ac` 配置. 概念和边界后面再讲.

## 1. 安装

```bash
# 从本地克隆安装 (开发用 editable 安装)
pip install -e .

# 从 GitHub 安装, 默认跟踪 release 分支
pip install git+https://github.com/henryJhonOt/StrataConfig.git@release

# 可选: 安装指定 tag (版本号请先查看仓库的 tag 列表)
pip install git+https://github.com/henryJhonOt/StrataConfig.git@<tag>
```

依赖: `PyYAML >= 5.1`, `typing_extensions >= 3.7.4`.

## 2. 第一个配置

新建 `hello.ac`:

```ac
lr: 0.001
epochs: 100
batch_size: 64
large: true

T_max: ${epochs} * 2
model: !if resnet101 if ${large} else resnet50
```

它做了三件事:

- `T_max` 引用 `epochs`, 加载时算成 `200`.
- `model` 是三元: `large` 为真, 取 `resnet101`.
- 引用可以写在定义之前, 加载时统一求值.

## 3. 加载和读取

```python
from strata_config import StrataConfig

cfg = StrataConfig.load("hello.ac")

cfg.safe_get("T_max")        # -> 200
cfg.safe_get("model")        # -> "resnet101"
cfg.epochs                   # -> 100, 属性式访问
cfg.safe_get("missing", 42)  # -> 42
```

`safe_get` 的字符串形式用 `.` 分隔路径:

```python
cfg.safe_get("optimizer.lr")
```

如果 key 本身含 `.`, 用列表形式:

```python
cfg.safe_get(["model.v2"])
```

## 4. 第一次覆盖

命令行覆盖有两个阶段:

```python
# resolve 之前写入: 派生值会重算
cfg = StrataConfig.load("hello.ac", preoverrides="epochs=800")
cfg.T_max                    # -> 1600

# resolve 之后写入: 派生值不变
cfg = StrataConfig.load("hello.ac", overrides="T_max=750")
cfg.T_max                    # -> 750
```

简单记:

- `preoverrides`: 改输入, 表达式重新算.
- `overrides` / `apply_overrides`: 改最终值, 不重算.

## 5. 第一个三元

```ac
batch_size: !if 256 if ${large} else 64
model: !if select(${large}, "resnet101", "resnet50")
```

- `!if` 是值级标记, 一个值只写一次.
- 条件必须是 bool.
- 只求值选中的分支.
- 函数形式是 `select(cond, then, else)`, 没有 `if(...)` 函数.
- 分支要算式时用 `expr(...)`, 要强制文本时用 `text(...)`.

## 6. 三个最常见的坑

### 6.1 YAML 1.1 的布尔

```ac
a: yes      # -> True
b: "yes"    # -> "yes"
c: 010      # -> 8 (八进制)
d: 08       # -> "08" (字符串)
```

如果你要文本, 加引号. 完整表见 [约束](constraints.md#yaml-版本基线与类型).

### 6.2 key 不能是纯数字

```ac
12: five        # ConfigParseError
"12": five      # 同样 ConfigParseError
n12: five       # 合法
```

原因: `${12}` 是数字字面量 atom, 不是查找. 详见 [约束](constraints.md#key-的禁止项).

### 6.3 `2 + 3` 是字符串

```ac
x: 2 + 3            # -> "2 + 3"
y: !expr 2 + 3      # -> 5
z: ${2} + ${3}      # -> 5
```

AC 的规则是: 没有 atom 的算式不自动计算. 要算就显式写 `!expr` 或加 atom.

## 7. 下一步

| 想知道 | 读 |
|--------|----|
| 日常 80% 的写法 | [基础](basics.md) |
| 完整表达式 / 三元 / override / 诊断 | [深入](advanced.md) |
| 所有合法与非法例子 | [examples.md](examples.md) |
| 语法细节 | [syntax.md](syntax.md) |
| 错误与 warning | [errors.md](errors.md) |
