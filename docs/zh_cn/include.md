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

# !include 文件包含

> 层级 L2 参考 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) | 例子: [examples.md](examples.md)

## 顶层批量引入: `__base__`

```ac
__base__:
  - !include ./base_optimizer.ac
  - !include ./base_data.ac      # 后引入的覆盖前面的同名 key

optimizer:
  type: SGD                      # 只写要改的字段, 其余字段全部保留
```

> **覆盖规则**: 后者**递归合并**进前者 - 只覆盖同名子字段, 未涉及的字段**全部保留**. 想删除字段或整个 key 时, 用 `__delete__: true` (见下节). list 在覆盖时**整体替换**, 不做按元素合并.

## 单 key 引入

```ac
model: !include ./resnet50.ac     # resnet50.ac 的全部内容挂到 model 下
```

直接返回文件内容的 dict, 存入对应 key. 之后对 `model` 的覆盖同样遵循递归合并规则.

### 子 key 引入

`!include [<path>, <dotted.key.path>]` **只抽取**被引入文件中的某个子结构:

```ac
backbone: !include [./mobilenetv2_heatmap-pretrain_2.yaml, model.args.backbone]
head:     !include [./mobilenetv2_heatmap-pretrain_2.yaml, model.args.head]
losses:   !include [./mobilenetv2_heatmap-pretrain_2.yaml, losses]
```

同一文件可以被 include 到**多个不同位置**, 每次都完整展开(子路径不存在 -> `ConfigIncludeError`).

## include 与 `__delete__` 机制

### 递归合并 (默认)

```ac
# base_optimizer.ac
optimizer:
  type: Adam
  lr: 0.001
  weight_decay: 0.0001
```

```ac
__base__:
  - !include ./base_optimizer.ac

optimizer:
  type: SGD          # 只改 type, 其他字段全部保留
```

结果:

```yaml
optimizer:
  type: SGD
  lr: 0.001
  weight_decay: 0.0001
```

### 删除: `__delete__`

`__delete__: true` 控制字段 (默认 `false`)删除 include 进来的内容, 消费后自动剥离, 不会出现在最终配置中.

**case 1 - 删整个 key:**

```ac
optimizer:
  __delete__: true    # 删除 include 进来的整个 optimizer
```

**case 2 - 先删后写:**

```ac
optimizer:
  __delete__: true    # 先清空 include 的 optimizer, 再写 type
  type: SGD           # -> 最终只剩 {type: SGD}
```

**case 3 - 嵌套 dict (任意层级生效):**

```ac
model:
  args:
    __delete__: true       # 清空 model.args 的全部字段
    head: {type: NewHead}  # 只保留 head
```

**case 4 - 无 include 时的 `__delete__` 直接忽略:**

```ac
optimizer:
  __delete__: true    # 没有 base 可删 -> 忽略
  type: SGD           # -> {type: SGD} (__delete__ 被剥离)
```

**消费时机与宏隔离**

`__delete__` 属于 `__双下划线__` 宏家族, 在 `__base__` 合并 / 重复 key 合并的那一刻被消费, 消费后自动剥离:

- 只在本文件对 include 内容生效, **不会**跨 `!include` 传播到外层
- 即使写在无 include 的文件里 (未被消费), 最终也会被**递归剥离**, 不会残留在结果配置中
- 每个 dict 只识别自己的 `__delete__` 字段, 嵌套层级的 `__delete__` 互不影响

**判定规则**

| `__delete__` 值 | 行为 |
|-----------------|------|
| 缺失 | 递归合并 (保留 base 全部字段) |
| `false` / `no` | 同上, 冗余但无害 |
| `true` / `yes` | 删除 (清空 base 该节点, 再合并剩余字段) |

> 只接受 YAML 布尔真值 (`true` / `True` / `yes`); 字符串 `"true"`, 数字等不会触发删除.

### list: 整体替换 (不做按元素合并)

list 在覆盖时**整体替换** - override 的整个 list 直接顶掉 base 的 list, 不做逐元素合并.

**case 5 - 改 list 中的一个元素, 必须重写整个 list:**

```ac
# base 里 transforms 是 [Resize, Normalize] 两个元素
transforms:
  - {type: Resize, size: 512}   # 只改了 size
  - {type: Normalize}           # 但必须把 Normalize 也一起重写
```

如果只写 `- {type: Resize, size: 512}` (单个元素), 结果是整个 list 变成 1 个元素, Normalize 被丢掉.

**case 6 - 删整个 list:**

```ac
transforms:
  __delete__: true
```

**case 7 - list 嵌套 dict 不逐元素合并:**

```ac
# base: losses 是两个元素
losses:
  - {type: SmoothL1, weight: 10}
  - {type: WingLoss, weight: 1.0}

# override 只写一个 -> 整个 list 变成一个元素, 不是"改第 1 个"
losses:
  - {type: SmoothL1, weight: 20}
```

**为什么不做按 index 合并**: 元素插入/删除会让 index 漂移, "改第 N 个"的语义不可预测. 整体替换简单, 可预期.

### 边界: 标量 vs `__delete__`

`__delete__` 是 dict 控制字段; 当它覆盖一个**标量**时:

```ac
# base: lr: 5
lr: {__delete__: true}              # -> lr 整个被删除
lr: {__delete__: true, v: 1}        # -> lr 变成 {v: 1}
```

### 与 `safe_delete` 的区别

| | `__delete__` | `safe_delete` |
|--|--------------|----------------|
| 场景 | `.ac` 文件内声明 / `safe_set` 的 dict 值 | 运行时 Python 调用 |
| 形式 | 控制字段 | 方法 `cfg.safe_delete("a.b.c")` |
| 目标 | 表达"这里不要 include 来的内容", 删除任意 key | 删除指定 dot-path 的 key |
| 不存在的 key | 忽略 (no-op) | 忽略 (no-op) |

`__delete__` 是**声明式** (写配置时表达删除意图, 参与合并语义); `safe_delete` 是**命令式** (程序运行中直接删除路径).

### 运行时 (Python)

`safe_set` 与文件层语义完全一致:

```python
cfg.safe_set("optimizer", {"type": "SGD"})                           # merge, 保留其他字段
cfg.safe_set("optimizer", {"__delete__": True})                       # 删除整个 key
cfg.safe_set("optimizer", {"__delete__": True, "type": "SGD"})        # 先删后写 -> {type: SGD}
```

对不存在的 key 执行**纯** `__delete__` 是 no-op (不报错); `__delete__` 带字段时, 字段仍会写入.

## 宏配置: `__XXX__`

所有 `__双下划线包裹__` 的 key 是**文件级宏**, 仅在当前文件有效:

- 被 `!include` 引入时**不会**传播到外部 (每层返回前自动剥离)
- 最终 resolve 后**自动删除**

```ac
__anchors__:
  default_lr: &default_lr 0.001
  adam: &adam
    type: Adam
    lr: *default_lr

optimizer: *adam
backbone_optimizer: *adam
```

## 路径解析

| 写法 | 含义 |
|------|------|
| `!include base.ac` | 相对于当前 `.ac` 文件所在目录 (默认) |
| `!include ./base.ac` | 同左 - `./` 也是相对当前文件目录 |
| `!include /etc/config.ac` | 绝对路径 (全局) |

> 任何非绝对路径 (无论有无 `./` 前缀)都相对**当前配置文件**所在目录, 与 cwd 无关.

## `includeoverrides` - 替换 include 目标

`includeoverrides` 在**任何文件被读取之前**替换 `!include` 的目标, 不修改 include 之后的解析结果.
它和 `preoverrides` 是两个阶段:

```text
includeoverrides -> AcParser -> preoverrides -> Resolver -> overrides
```

### 语法

```text
<target>::<replacement>
<target>::[<file1>, <file2>]
__base__::[<file1>, <file2>]
```

```python
cfg = StrataConfig.load(
    "train.ac",
    includeoverrides="./base.ac::/data/large/base.ac",
)
```

CLI 风格:

```bash
--includeoverride './base.ac::/data/large/base.ac'
--includeoverride './base.ac::[/data/a.ac, /data/b.ac]'
--includeoverride '__base__::[/data/base_large.ac, /data/base_common.ac]'
```

### 语义

| 写法 | 结果 |
|------|------|
| `A::B` | 原 `A` 不再读取, 改用 `B` |
| `A::[B, C]` | 原 `A` 丢弃, `B` / `C` 按顺序 deep merge |
| `__base__::[B, C]` | 根文件的 `__base__` 列表整体替换, 原条目全部丢弃 |

- `A::[B, C]` 的结果仍然是一个 dict, 因为 `!include` 的语义是 merge.
- `__base__` 只作用于**根文件**; 嵌套文件自己的 `__base__` 不受影响.
- 列表替换不能和 `!include [file, sub.path]` 的 subpath 同时使用, 会报 `ConfigParseError`.

### 相对路径

replacement 的解析规则和普通 `!include` 完全一致:

| 写法 | 基准 |
|------|------|
| `A::./b.ac` | 包含该 `!include` 的文件目录 |
| `A::/abs/b.ac` | 绝对路径 |
| `__base__::[./a.ac, b.ac]` | 根配置文件目录 |

嵌套 include 中, replacement 相对它所在的那个文件, 不是主文件.

`target` 按 include 原文或规范化相对路径匹配 (`./base.ac` 和 `base.ac` 等价), 不按 cwd 解析.

### 错误与 warning

| 场景 | 行为 |
|------|------|
| replacement 文件不存在 | `ConfigIncludeError`, 带原 target, replacement, 解析路径 |
| 条目格式错误 / 空 target / 空 replacement | `ConfigParseError` |
| 列表为空或含非字符串 | `ConfigParseError` |
| 列表替换 + subpath | `ConfigParseError` |
| 条目没有命中任何 include / 根 `__base__` | `ConfigWarning`, 不中止 |
| 同一 target 出现多次 | 后者覆盖前者 |

### 和 `preoverrides` 的区别

- `includeoverrides`: 换文件, 影响 include 展开本身.
- `preoverrides`: include 展开后, 在 resolve 前改值; 派生值重算.
- `overrides`: resolve 后改最终值; 派生值不变.

例如:

```ac
# main.ac
__base__:
  - !include ./base.ac
```

```python
# 换文件
StrataConfig.load("main.ac", includeoverrides="./base.ac::./alt.ac")

# 换文件后, 再改一个值
StrataConfig.load(
    "main.ac",
    includeoverrides="./base.ac::./alt.ac",
    preoverrides="x=3",
)
```

## 深度限制

默认最大 include 深度: **6**, 超出 -> `ConfigIncludeError`. 自定义:

```python
StrataConfig.load("config.ac", max_depth=10)
```

## 循环检测

同一文件在**当前 include 链** (嵌套递归)中重复 -> 真循环 -> `ConfigIncludeError`:

```ac
# a.ac
b: !include ./b.ac
# b.ac
a: !include ./a.ac    # -> ConfigIncludeError: Circular !include
```

**非嵌套**的重复 include (同一文件挂到多个不同 key, 如上面的子 key 例子)每次都完整展开, 不去重, 不报错.
