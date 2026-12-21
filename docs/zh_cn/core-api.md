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

# 核心 API

> 层级 L2 参考 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) | 例子: [examples.md](examples.md)

## 加载配置

```python
from strata_config import StrataConfig

cfg = StrataConfig.load("config.ac")               # 默认 max_depth=6
cfg = StrataConfig.load("config.ac", max_depth=10)  # 自定义深度
cfg = StrataConfig({"lr": 0.001})                   # 从 dict 构造
```

`load()` 内部依次执行:
**includeoverrides** -> **parse** -> **preoverrides** -> **resolve** -> 包装为 `StrataConfig` -> **overrides**.

```python
# 三个覆盖阶段 (关键字参数, 可同时使用)
cfg = StrataConfig.load(
    "config.ac",
    includeoverrides="./base.ac::./alt.ac",  # parse 前换 include 文件
    preoverrides="epochs=800",               # resolve 前写入, 派生值重算
    overrides="T_max=750",                   # resolve 后写入, 最终值
)
```

- `includeoverrides`: 在读取任何文件前替换 `!include` 目标; 语法 `target::replacement` / `target::[file1, file2]`.
- `preoverrides` 的值按源文本读 (`${}` / `$ENV{}` / `$$` / `!expr` / `!text` / 引号都生效);
- `overrides` 的值按最终 YAML 读, 不再求值, 等价于 `load()` 之后调用 `apply_overrides`.

详见 [CLI Override](cli.md) 与 [include](include.md).

### 异常与错误码

所有异常继承 `StrataConfigError`. 每个异常类带一个稳定的 `code` (`ConfigErrorCode` 枚举),
实例上还可能带 `origin` (触发错误的 override 字符串):

```python
from strata_config import StrataConfigError, ConfigErrorCode

try:
    StrataConfig.load("bad.ac", preoverrides="epochs=abc")
except StrataConfigError as exc:
    exc.code        # ConfigErrorCode.EXPRESSION
    exc.origin      # "epochs=abc"
```

| 异常 | `code` |
|------|--------|
| `StrataConfigError` | `ERROR` |
| `ConfigParseError` | `PARSE` |
| `ConfigIncludeError` | `INCLUDE` |
| `ConfigCircularRefError` | `CIRCULAR_REF` |
| `ConfigKeyError` | `KEY` |
| `ConfigExpressionError` | `EXPRESSION` |
| `ConfigTypeError` | `TYPE` |
| `ConfigSerializeError` | `SERIALIZE` |

`ConfigTypeError` 是 `ConfigExpressionError` 的子类. 实例上还可能带 `path`, `stage`,
`source_text`, `expected`, `actual`; 具体见 [错误与诊断](errors.md).

`ConfigErrorCode` 是 `str` 枚举, 所以 `exc.code == "key"` 也为真; 需要机器可读的分类时比较 `code` 即可,
不需要解析消息文本.

### 警告

`and` / `or` 的非 bool 操作数发出 `ConfigWarning` (不是异常):

```python
import warnings
from strata_config import StrataConfig, ConfigWarning

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    cfg = StrataConfig.load("config.ac")

# 提升为异常
warnings.simplefilter("error", ConfigWarning)
```

### select

`strata_config.select(cond, then, else)` 是一个公开的 **eager** 辅助函数, 用于程序化选择:

```python
from strata_config import select

select(True, 1, 2)    # -> 1
select(False, 1, 2)   # -> 2
select(1, 1, 2)       # -> ConfigTypeError
```

Python 的参数会先求值, 所以它不像 `!if` 那样惰性; 配置里的条件选择请用 `!if` /
`select(...)` 语法. `if` 不是公开函数.

---

## safe_get - 读取配置

```python
cfg.safe_get("optimizer.lr")                   # -> 0.001
cfg.safe_get(["model", "v2.backbone", "depth"]) # 列表路径
cfg.safe_get("missing.key", default=42)         # -> 42
```

**参数**: `keys: str | List[str]`, `default: Any = None`.

**路径分隔符**: 字符串形式中 `.` 是分隔符, `"a.b.c"` 等价于 `["a", "b", "c"]`. 若 key 本身含 `.` (如 `model.v2`), 必须用列表形式 `safe_get(["model.v2"])` 访问, 否则会被分割为 `["model", "v2"]`.

> `safe_get` 不支持列表索引; `safe_get("sizes[0]")` 会把 `sizes[0]` 当成一个 key.
> 列表索引只在 `.ac` 的 `${sizes[0]}` 路径里生效.

### 递归包装

`safe_get` 命中的值如果是 **mapping**, 返回值是 `StrataConfig`, 支持链式调用. 这里 mapping 指任意 `collections.abc.Mapping` 实现 - `dict`, `OrderedDict`, `defaultdict`, `MappingProxyType`, 以及自定义 Mapping 类:

```python
cfg = StrataConfig({"model": {"backbone": {"type": "MobileNetV2"}}})

# 链式调用
cfg.safe_get("model").safe_get("backbone").safe_get("type")  # -> "MobileNetV2"

# 等价于一步到位
cfg.safe_get("model.backbone.type")                          # -> "MobileNetV2"
```

| 值类型 | 返回类型 |
|--------|---------|
| `Mapping` (任意实现) | `StrataConfig` (可继续链式调用) |
| `list` / `tuple` / `int` / `float` / `str` / `bool` / `None` / 其他 | 原类型 |

### 返回的是活节点, 不是副本

**`safe_get` 返回树中存储的那个对象本身, 不做任何拷贝.** 通过返回值写入会直接改动原配置:

```python
cfg = StrataConfig({"optimizer": {"lr": 0.001, "momentum": 0.9}})

cfg.safe_get("optimizer").safe_set("lr", 0.01)
cfg.optimizer.lr        # -> 0.01   (顶层写入传播到根)

cfg.safe_get("optimizer").safe_set("momentum", 0.8)
cfg.optimizer.momentum  # -> 0.8    (任意深度的路径写入同样传播)

cfg.optimizer is cfg.safe_get("optimizer")   # -> True
```

这样设计有两点好处: 每次读取是 **O(1)** (没有逐次拷贝开销), 且与属性式访问 `cfg.optimizer` 语义完全一致 - 两条路径拿到的是同一个对象.

**需要独立副本时请显式申请**:

```python
import copy

snap = copy.deepcopy(cfg.safe_get("optimizer"))   # 完全独立
plain = cfg.to_dict()                             # 纯 dict 树
```

> **`to_dict()` 的边界**: 它只解开 mapping / `list` / `tuple`, 对**不透明类型** (dataclass, 自定义类, `set` 等)是原样共享的 - 修改这些对象仍会影响配置. 要连它们一起隔离请用 `copy.deepcopy`.

> **"safe" 的含义**: 指的是**键缺失**语义 (与 `dict.get` 一致: 路径不存在返回 `default` 而不抛异常), 不是指拷贝保护.

---

## safe_set - 写入配置

```python
cfg.safe_set("optimizer.lr", 0.01)                    # override (默认)
cfg.safe_set("optimizer.lr", 0.01, mode="override")   # 同上, 显式
cfg.safe_set("training.seed", 42, mode="default")      # 仅 key 不存在时写入
```

**参数**: `keys: str | List[str]`, `value: Any`, `mode: Literal["override", "default"] = "override"`.

自动创建中间 dict: `cfg.safe_set("new.section.key", "val")` 若 `new` 和 `section` 不存在, 自动创建.

### override 模式: 递归合并 + `__delete__`

给一个 **dict** 赋值时执行**递归合并** - 只覆盖同名子字段, 其余保留:

```python
cfg = StrataConfig({"optimizer": {"type": "Adam", "lr": 0.001, "weight_decay": 0.0001}})

cfg.safe_set("optimizer", {"type": "SGD"})
# -> optimizer = {type: SGD, lr: 0.001, weight_decay: 0.0001}  (lr/weight_decay 保留)
```

`__delete__: True` 控制字段删除:

```python
cfg.safe_set("optimizer", {"__delete__": True})                # -> optimizer 整个消失
cfg.safe_set("optimizer", {"__delete__": True, "type": "SGD"})  # -> optimizer = {type: SGD}
```

给**单字段路径**赋值 (`"optimizer.lr"`)则只写该字段, 不影响同级的其他字段:

```python
cfg.safe_set("optimizer.lr", 0.01)
# -> 只改 lr, type / weight_decay 不受影响
```

> 对不存在的 key 执行**纯** `__delete__` 是 no-op (不报错); `__delete__` 带字段时字段仍会写入. 与文件层 (`!include` / `__base__`)语义完全一致.

### default 模式: 仅缺失时写入

```python
cfg.safe_set("training.seed", 42, mode="default")   # 已存在 -> 保留原值
```

---

## safe_delete - 删除配置

```python
cfg.safe_delete("optimizer.lr")              # 删除嵌套 key
cfg.safe_delete(["a", "b", "c"])             # 列表形式
cfg.safe_delete("missing.key")               # 不存在 -> 无操作 (no-op)
```

**参数**: `keys: str | List[str]`. 删除路径指向的 key. 中间路径或最终 key 不存在时静默忽略.

### 与 `__delete__` 对比

| | `safe_delete` | `__delete__` |
|--|--------------|--------------|
| 调用方式 | 运行时方法 | `.ac` 文件字段 / `safe_set` 的 dict 值 |
| 删除目标 | 指定 dot-path | 参与合并的 dict 节点 |
| 典型场景 | 程序运行中删除某 key | 写配置时表达"不要 include 来的内容" |
| 失败语义 | 路径不存在 -> no-op | key 不存在 -> no-op |

两者互补: `safe_delete` 是命令式的运行时删除, `__delete__` 是声明式的合并控制字段.

---

## 属性式访问

`StrataConfig` 支持 `cfg.key1.key2` 属性式访问作为 `cfg["key1"]["key2"]` 的简写:

```python
cfg = StrataConfig({"optimizer": {"lr": 0.001, "type": "Adam"}})

cfg.optimizer.lr       # -> 0.001
cfg.optimizer.type     # -> "Adam"
cfg.optimizer          # -> StrataConfig({"lr": 0.001, "type": "Adam"})
```

**`_` 前缀规则**: 以 `_` 开头的属性名视为**内部属性**, 不代理到配置数据:

```python
cfg._custom = 42       # 设置实例属性, 不进入 self.data
cfg._custom            # -> 42 (实例属性)
cfg["_custom"]         # -> KeyError (不在 self.data 中)
```

**`data` 属性**: `cfg.data` 始终指向 `UserDict` 的底层存储, 不会被代理到 key `"data"`.

**方法保护**: 已有的类方法 (`load`, `safe_get`, `safe_set` 等) 是只读的, 赋值会引发 `AttributeError`.

**设值**: `cfg.key = value` 等价于 `cfg["key"] = value`, mapping 值自动包装为 `StrataConfig`.

---

## 写时包装

所有写入路径自动递归包装, `self.data` 中永远不会出现未包装的 mapping:

```python
cfg = StrataConfig({})
cfg["opt"] = {"lr": 0.001}          # 自动包装: StrataConfig({"lr": 0.001})
cfg.safe_set("a.b.c", {"d": 1})     # 自动包装中间和叶子节点
cfg.opt.lr                           # -> 0.001 (属性链式访问)
```

影响范围: `__setitem__`, `update()`, `__init__`, `safe_set`, `apply_overrides`, `_merge_*`.

`_wrap()` 是所有写入路径共用的唯一入口, 按值的类型分流:

| 输入 | 存储为 | 容器 |
|------|--------|------|
| `Mapping` (`dict` / `OrderedDict` / `defaultdict` / `MappingProxyType` / 自定义 Mapping) | `StrataConfig` | 新建 |
| `list` | `list` (元素递归包装) | 新建 |
| `tuple` / namedtuple | 原 tuple 类型 (元素递归包装) | 新建 |
| 其他 (number, `str`, `set`, `bytes`, dataclass, 自定义类, 自定义 Sequence 容器) | 原样 | **引用共享** |

> **不透明类型**: 最后一类是**按引用存储, 永不改写**的. 因此 `to_dict()` 对它们是共享而非拷贝, 且 `dump()` 只有在 YAML 能表示该类型时才可用 (`dataclass`, 自定义类, `frozenset` 等会抛 `ConfigSerializeError`, 报错信息会指出是哪个 key 路径; 用 `dump(safe_mode=False)` 可写入任意对象, 代价是带上 `!!python/object` 标签).

---

## 序列化与持久化

### to_dict

```python
cfg.to_dict()  # -> 纯 dict, 递归解包所有 StrataConfig
```

### dump

```python
cfg.dump("output.ac")                              # safe_dump (默认)
cfg.dump("output.yaml", safe_mode=False)           # yaml.dump (支持任意对象)
cfg.dump("output.ac", default_flow_style=True)     # 透传 yaml 参数
```

**参数**: `path: str | Path`, `safe_mode: bool = True`, `**kwargs` 透传 yaml dump 参数 (默认注入 `default_flow_style=False`, `allow_unicode=True`).

**失败是原子的**: 序列化先在内存里完成, 成功后才写文件 - 报错时磁盘上不会留下半截文件.

**类型保真, 拼写不保真**: `dump()` 保证 Python 类型和值与加载结果一致, **不保证**保持源文件的
字面量拼写. 例如 `yes` / `on` / `TRUE` 都写成 `true`, `010` 写成 `8`, `0x10` 写成 `16`,
`1_000` 写成 `1000`, `1:30` 写成 `90`, `~` 写成 `null`, `"hello"` 写成 `hello`;
字符串 `"12"` 仍写成 `'12'`, 字符串 `"08"` / `"1e3"` 写成 `08` / `1e3`.
注释, 空行, 锚点与别名的原始写法, 引号样式也不会保留.

默认沿用 PyYAML 的 `sort_keys=True`, 所以 key 按字母序写出; 需要保持插入顺序时传
`sort_keys=False`:

```python
cfg.dump("output.ac", sort_keys=False)
```

完整的类型与拼写对照表见 [约束 - YAML 版本基线与类型](constraints.md#yaml-版本基线与类型).

**不可序列化的值**: `safe_mode=True` 下, 若配置里有 YAML 表示不了的值 (dataclass, 自定义类, `frozenset`, 自定义 Sequence ...), 抛出 `ConfigSerializeError`, 信息里带上出问题的 key 路径:

```
Cannot serialize to YAML: 1 value(s) in the config have no safe
representation [$.outer.k (HyperParams)].  Pass safe_mode=False to
write arbitrary Python objects, or replace them with plain data first.
```

改用 `safe_mode=False` 可以写入任意 Python 对象, 代价是文件里会出现 `!!python/object` 标签 (加载这类文件需要 `unsafe_load`, 不要读取不可信来源).

### deepcopy

```python
import copy
cfg2 = copy.deepcopy(cfg)   # 完全独立的副本, 修改互不影响
```

### 等式比较

```python
cfg == {"a": 1}             # -> True (内容比较, 兼容 dict)
```

---

## apply_overrides - CLI 命令行覆盖

```python
cfg.apply_overrides("optimizer.lr=0.001  training.epochs=200  name='Henry Jhon'")

# 等价写法: 在 load 阶段直接给 overrides
cfg = StrataConfig.load("config.ac", overrides="optimizer.lr=0.001  training.epochs=200")
```

格式为**空格分隔**的 `key=value` 对. 详见 [CLI Override](cli.md).

dict / list 值解析为 YAML 后走 `safe_set(mode="override")`, 因此同样执行**递归合并**:

```python
cfg = StrataConfig({"opt": {"a": 1, "b": 2}})
cfg.apply_overrides("opt='{a: 9}'")
# -> opt = {a: 9, b: 2}   (b 保留)
```

值解析发生在 resolve 之后, 因此**不会**重新求值 `${}` / `$ENV{}` / 表达式; 需要派生值跟着变时,
请在 `load()` 中用 `preoverrides` 写入.

路径中的每一段都会校验: 空段 (`a..b`), `__XXX__` 宏段, 以及非法 key (纯数字等) 都报
`ConfigParseError`, 异常上的 `origin` 是整条 override 字符串.

返回 `self`, 支持链式调用.

---

## 绕过 API: 直接用 `self.data`

`StrataConfig` 继承 `UserDict`, 数据存于 `self.data`:

```python
import json, pickle

json.dumps(cfg.data)       # JSON 序列化
dict(cfg)                   # 转为普通 dict
pickle.dumps(cfg)           # pickle 序列化 (反序列化后仍支持递归 safe_get)
```

> **写入请走 API, 不要写 `self.data`.** 直接 `cfg.data["k"] = {...}` 会绕过写时包装, 存进一个未包装的 `dict`,
> 于是读路径的返回类型不一致: `cfg.k` 和 `cfg["k"]` 拿到的是普通 `dict`, 只有 `safe_get("k")` 会补包装返回 `StrataConfig`
> (`safe_get` 是唯一做这件事的读路径, 且不写回存储). 用 `cfg["k"] = ...` 或 `safe_set` 才保证类型一致.
