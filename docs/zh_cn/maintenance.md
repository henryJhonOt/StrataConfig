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

# 维护手册

> 层级 L5 维护 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) / [语义模型](semantics.md) | 本页面向改代码的人.

本文档面向开发者, 说明每个模块的设计模式, 核心逻辑和扩展方式.

## 目录

- [模块总览](#模块总览)
- [Calculator - Interpreter 模式](#calculator---interpreter-模式)
- [Parser - Builder 模式](#parser---builder-模式)
- [Strategies - Strategy 模式](#strategies---strategy-模式)
- [Resolver - Visitor 模式](#resolver---visitor-模式)
- [Pipeline - Chain of Responsibility 模式](#pipeline---chain-of-responsibility-模式)
- [StrataConfig - Facade 模式](#strataconfig---facade-模式)
- [常规扩展任务](#常规扩展任务)

---

## 模块总览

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
|  _AcLoader        每建一个标量节点, 分类一次       |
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

| 模块 | 模式 | 一句话 |
|------|------|--------|
| `scalar.py` | - | 标量的 `(text, style, tag)` 载体 (值层的地基) |
| `atoms.py` | - | `${}` / `$ENV{}` 词法: 扫描, `Part` / `Atom`, 数字字面量 |
| `calculator.py` | Interpreter | `Part` 序列 -> AST -> 数值; 条件子文法与 `select` special form |
| `textscan.py` | - | 共享的字符级扫描: atom span, 跳过引号, 括号深度 (供 `ternary` 使用) |
| `typecheck.py` | - | 类型分组, 严格比较, `ConfigTypeError` / `ConfigWarning` |
| `select.py` | - | `SelectSpec` 与共享的惰性选择核心 |
| `ternary.py` | - | `!if` payload: 中缀 / `select(...)` / 嵌套 / 分支解析 |
| `include_overrides.py` | - | include 目标替换: 解析, 匹配, 路径解析, unused 状态 |
| `parser.py` | Builder | `.ac` 文件 -> 原始 dict |
| `strategies.py` | Strategy | 分类 (全函数) + 按类别求值 |
| `resolver.py` | Visitor | 建节点树, 定类别, 深度优先求值 |
| `tokens.py` | - | key 校验与宏判定 |
| `overrides.py` | - | CLI 覆盖串的解析, 路径校验, 写入原始 dict |
| `pipeline.py` | Chain of Responsibility | 串联 parse -> preoverrides -> resolve |
| `serialize.py` | - | YAML dump 与 safe_mode 不可序列化路径扫描 |
| `config.py` | Facade | 对外唯一入口 (+ 后置 overrides) |

依赖方向是单向的: `scalar` / `atoms` 不认识上面任何一层, `calculator` / `textscan` 只认识
`atoms`, `strategies` 只认识 `calculator` + `atoms`, `resolver` 组装它们, `serialize` 只依赖
`exceptions`. 值层的任何一步都可以单独测试, 不需要真 tree (见 `tests/test_calculator.py`,
`tests/test_strategies.py`).

> 表中的模式名描述模块承担的角色, 实现刻意保持轻量: `Pipeline` 是顺序 helper 调用而不是抽象
> handler 链; `AcParser` 是基于 PyYAML Loader 子类的递归 include 构建器; `Resolver` 是带三态
> 状态机的按需节点树, 不是经典 Visitor 双重分发.

---

## Calculator - Interpreter 模式

### 设计理念

四段流水线: **词法 -> 递归下降 -> AST -> 求值**. 解析与求值**分成两个阶段**是刻意的:
一个值只被解析一次, 之后 atom 的**值**代入 AST 的叶子. 被引用的值永远不再进词法,
这就是注入在结构上不可能的原因 - `"* 2"` 这样的值改变不了外围算式的形状.

```
"abs(-5) + 3 * 2"                 ${a} + ${b} * 2
        |                                |
        v                                v
  tokenize_parts()                tokenize_parts()
        |                          atom 各占一个 ATOM token
        v                                |
  _Parser.parse()   <- 递归下降, 文法见模块 docstring
        |                                |
        v                                v
      AST ---------------------------> evaluate(node, resolve_atom)
                                             |
                                             |-- to_number(value, atom)  值代入叶子
                                             |-- _apply_binary / _apply_power
                                             |-- _apply_function
```

分开的收益很直接: 语法错误**在解析期**就能报 (与数据无关), 所以类别判定是可判定的;
而求值期只需要管"这个值能不能当数字".

### 如何添加新函数

只需修改 **一个地方** - `_FUNCTION_SPECS` 的字典:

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
    # 新增: 一行即可
    "sqrt": (math.sqrt, 1, 1),
}
```

`FUNCTION_NAMES` 与 `Calculator.FUNCTION_MAP` 都从这张表派生, 参数个数检查也自动生效,
**不需要改任何其他代码**.

### 特殊情况: 单参数恒等函数

`min(x)` 和 `max(x)` 单参数时等价于恒等函数 `x`, 但 Python 的 `min(5)` 会尝试迭代 `5`
导致 `TypeError`. 因此 `_apply_function` 里对这两个名字单独短路 (见 `count == 1` 分支).

### 如何添加新运算符

改文法层级, 共四处:

1. `_lex_fragment` - 把该字符 (或双字符序列) 变成 `TokenType.OP`
2. `_add` / `_mul` / `_unary` / `_power` - 插到正确的优先级层
   (`_power` 是右结合, 指数位调 `_unary` 以支持 `2 ** -1`)
3. `_apply_binary` - 实现运算, 并**显式处理退化情形** (除零等)
4. `test_calculator.py` - 补优先级与退化情形的用例

### 关键约束

- **仅数值运算**: 操作数经 `to_number` 收口, 只接受 `int` / `float` / 数字形态的字符串;
  `bool` 被**显式拒绝** (Python 的 `True == 1` 是坑, 不是特性)
- **没有任何隐式降级**: 算不出来就抛 `ConfigExpressionError`, 不存在"算不出就当文本"
- 未加引号的 `${dir}/${name}` 形状是除法, 操作数是字符串 -> 在**求值期**报错.
  这里没有"看内容猜意图"的空间: 要拼路径就加引号, 判据在 `strategies.py`

---

## Parser - Builder 模式

### 设计理念

`AcParser` 将一个 `.ac` 文件**逐步构建**为原始 dict. 每步是独立的变换, 顺序固定:

```
read file -> YAML parse -> __base__ merge -> macro strip -> return
```

### 架构

```
parse_ac(path)
    |
    v
_parse_file(path, _depth, _max_depth)
    |
    |-- 1. 循环检测 (_include_stack)
    |-- 2. 读取文件
    |-- 3. YAML 解析 (_AcLoader + !include constructor)
    |-- 4. __base__ 处理 (deep_merge 递归合并)
    |-- 5. 宏剥离 + __delete__ 剥离
    |-- return
```

### PyYAML 集成

- `_AcLoader` 继承 `yaml.SafeLoader`, 持有对 `AcParser` 的回引用 (`loader._parser`)
- `_construct_mapping` 覆盖默认 mapping constructor: key 先过 `tokens.validate_key`
  (非字符串 / 纯数字 / 含 atom 标记 -> `ConfigParseError`), 重复 key **递归合并** (`deep_merge`)
- `_construct_str` 是标量 constructor: 它把每个标量变成 `scalar.make_scalar(值, node.style)`,
  于是 **style 被保留到值层**. 这是整个重构的地基 - 值层判断引号时看的就是它,
  而不是去猜文本里有没有引号字符
- `_make_tag_constructor(tag)` 生成 `!expr` / `!text` 的 constructor: 只接受**标量**节点,
  其余形状直接报错
- `_include_constructor` 是 `!include` 的 tag handler, 递归调用 `_parse_file`; 支持两种形式:
  - `!include <path>` - 挂整个文件
  - `!include [<path>, <dotted.key.path>]` - 只抽取子结构 (`_extract_sub_path`)

### YAML 版本基线 (1.1)

- **PyYAML 只实现 YAML 1.1.** 它没有 YAML 1.2 模式; `%YAML 1.2` 指令只通过主版本检查,
  之后仍然使用 1.1 的 implicit resolver.
- 因此 `yes` / `on` / `off` 是 bool, `010` 是八进制 `8`, `1_000` 是 `1000`, `1:30` 是 `90`,
  `1e3` / `08` 是字符串, `2016-10-16` 是 date. AC 层不重新解释这些类型.
- **不要通过替换 implicit resolver 来"修"成 1.2.** 那是模拟, 不是合规; 也会让
  `tests/samples/01_literals.ac`, `tests/test_value_spec.py` 与
  `docs/zh_cn/examples.md` 的契约一起失效.
- 真正需要 YAML 1.2 时, 做法是换解析器 (例如 ruamel.yaml), 并重新审定 scalar / key 契约;
  这不是配置项, 也不是局部补丁.
- 修改 key 规则时必须同步四处: `tokens.validate_key`, `tests/samples/errors/`,
  `docs/zh_cn/constraints.md`, `docs/zh_cn/examples.md`; 后两者由 `tests/test_docs_examples.py` 直接验证.

### `parse_scalar_text` - 默认值的 YAML 往返

`${key:-default}` 里的 default 是**一个值**, 不是一段字符串. 它用
`_ScalarTextLoader` (一个 SafeLoader 子类, 同样注册了 `_construct_str`) 重新过一遍 YAML:

| default 文本 | 解析结果 |
|--------------|----------|
| `5` | `int` 5 |
| `0.0` | `float` 0.0 |
| (空) | `None` |
| `[1, 2]` | `list` `[1, 2]` |
| `"1 + 2"` | 带引号的**文本** `1 + 2` |

所以 `${nope:-5}` 与 `${nope:-0.0}` 的类型不同, 而 `${nope:-"1 + 2"}` 不会去算.


### 路径与循环检测

- **路径**: `_resolve_include_path` 把所有非绝对路径(无论有无 `./`)相对**当前配置文件**解析, 仅 `/` 开头是全局路径, 与 cwd 无关
- **循环检测**: `_include_stack` 记录当前 include 链; 文件已在链中 -> `ConfigIncludeError`. 非嵌套的重复 include(同一文件挂到多个不同 key)各自完整展开, 不去重

### 如何添加新的 YAML 自定义 tag

```python
# 1. 定义 constructor
def _my_tag_constructor(loader: _AcLoader, node):
    value = loader.construct_scalar(node)
    return process(value)

# 2. 注册
_AcLoader.add_constructor("!mytag", _my_tag_constructor)
```

### 宏隔离机制

`__XXX__` key 在每层 `_parse_file` 返回前由 `_strip_macros` 移除. filter 函数见 `tokens.is_macro_key()`. 如果 key 匹配 `__*__` 且长度 >= 4 即视为宏.

---

## Strategies - Strategy 模式

### 设计理念

不同的值需要不同的求值算法, 但调用方 (Resolver) 不应关心细节.
`ValueClassifier.classify(value)` 返回一个 `Classification`, 里面已经装好了类别,
文本, `Part` 序列, AST 和 atom; `DEFAULT_STRATEGIES[category]` 取出对应的策略执行.

**关键性质: 分类是全函数, 且只依赖 `(text, style, tag)`.**
它不查作用域, 不看被引用到的值, 不做任何"猜". 因此分类可以在**建树时**一次算完,
而且同样的文本在任何配置里都是同一类.

### 分类规则 (按顺序, 命中即停)

| # | 条件 | 类别 | 策略 |
|---|------|------|------|
| 1 | 不是字符串 | `literal` | `LiteralStrategy` |
| 2 | 扫描 atom (词法错误在此报 `ConfigParseError`) | - | - |
| 3 | `!text` | `template` | `TemplateStrategy` |
| 4 | `!expr` | `expression` | `ExpressionStrategy` (解析失败即报错) |
| 5 | `!if` | `ternary` | `TernaryStrategy` (payload 解析失败即报错) |
| 6 | 一个 atom 都没有 | `literal` | `LiteralStrategy` |
| 7 | 整串就是一个 atom | `ref` | `RefStrategy` (类型保留) |
| 8 | 未加引号 且 完整匹配算式文法 且 至少一个运算节点 | `expression` | `ExpressionStrategy` |
| 9 | 其余 | `template` | `TemplateStrategy` |

三点容易踩:

- **`style` 只在第 8 步被看一眼** - 引号只否决算式这一支, 不否决第 7 步的引用
  (`"${a}"` 仍是类型保留的引用)
- **第 6 步先于第 8 步** - `2 + 3` 没有 atom, 所以是**字面量**, 要它等于 5 得写 `!expr`
- **第 2 步的词法错误无人豁免** - `"${a"` 即使在引号里也是 `ConfigParseError`,
  拼错的 atom 是 typo, 不是文本

### 如何添加新策略

1. 继承 `BaseValueStrategy`, 实现 `apply(self, classification, resolve_atom)`
2. 新增一个 `CATEGORY_*` 常量, 在 `ValueClassifier.classify()` 里给出判定分支
3. 调用 `strategies.register_strategy(category, strategy)`, 补 `test_strategies.py` 用例
   (`DEFAULT_STRATEGIES` 是只读映射, 通过该函数更新)

### 逃逸与转义

`$$` 是**唯一**的转义, 在 `atoms.scan` 里按词法处理 (即发生于类别判定**之前**):

| 输入 | 扫描后 | 结果 |
|------|--------|------|
| `$${name}` | `$` + `{name}` 文本 | 字面量 `${name}` |
| `$$ENV{H}` | `$` + `ENV{H}` 文本 | 字面量 `$ENV{H}` |
| `$HOME` | 原样 | 普通字符 (后面没跟 `{`) |

转义对 `literal` 也生效: 第 5 步返回的是 `"".join(parts)` 而不是原始文本,
所以 `$${name}` (无 atom) 得到的是 `${name}` 而不是 `$${name}`.

---

## Resolver - Visitor 模式

### 设计理念

先把原始 dict **建成一棵节点树** (`_MapNode` / `_SeqNode` / `_ScalarNode`), 再深度优先求值.
**访问者** (Resolver) 与被访问元素 (节点) 分离: 节点只管自己的状态, Resolver 提供作用域,
策略和 atom 查找.

建树时每个标量**已经分类完毕** (`_ScalarNode` 持有 `Classification`), 之后不再重判.

### 节点状态机

```
_PENDING --resolve()--> _BUSY --算完--> _DONE
                          |
                          | 再次 resolve() 走到这里
                          v
                 ConfigCircularRefError
```

| 状态 | 含义 |
|------|------|
| `_PENDING` | 还没算. 前向引用就是靠"算到它时现算"实现的 |
| `_BUSY` | 正在算. 走到一个 `_BUSY` 节点 = 环路 (自指也在内) |
| `_DONE` | 算完了, `_value` 就是结果; 再问多少次都一样 |

求值失败时节点**回退到 `_PENDING`** (见 `_Node.resolve` 的 `except` 分支), 这样一次失败的
尝试不会把错误状态永久留在树上.

### 查找规则

作用域不是 dict 栈, 而是"**发起请求的节点 + 它的父链**":

```python
# scopes = [asking_scalar, asking_scalar.parent, ..., root]

# 查找 ${name} (单段):
#   1. 从 asking.parent 起, 沿父链 内 -> 外 找同名的 map 子节点
#   2. 若命中的候选正是 asking 自己, 记 self_only = True 并跳过, 继续往外
#      (optimizer.lr: ${lr} 能读到外层 lr, 靠的就是这一步)
#   3. 都没命中: 有 default 用 default; 否则 self_only 报循环, 否则报 ConfigKeyError

# 查找 ${a.b.c} (带点):
#   绝对路径, 从根开始走, 不走作用域链
```

带点路径在遇到本身是引用的中间节点时, 会先求它的值再在解出来的容器里继续走
(`_DoneNode`). 因此 `optimizer.lr: ${optimizer.lr}` 是**真自指**, 报循环.

### 环境变量快照

`resolve_all()` 开头取一次 `dict(os.environ)`, 整棵树共用. 同一个变量在一次 load 里
不会前后不一致 (I5 确定性).

### 错误信息

- `_decorate` 把源文件路径追加到任何 `StrataConfigError` 上 (`... (in /path/config.ac)`),
  并**保持异常类型不变**. 实现是 `exc.with_context(...)`, 它同时保留 `code` 与 `origin`;
  重新抛出时用 `raise ... from exc` 保留原始 traceback 链
- 诊断字段 (`stage` / `path` / `source_text` / `expected` / `actual` / `origin`) 一律通过
  异常构造器的关键字参数传入, 不再构造后临时赋值; `ConfigWarning` 同理
- 前置覆盖 (`preoverrides`) 的错误由 `Pipeline` 再追加 `(from preoverride '<raw>')`, 并把
  `origin` 设为原始 override 字符串
- 路径由 `Pipeline` 通过 `Resolver(source_path=...)` 传入
- `to_number` 的报错会指出**是哪个 atom 给的值**, 而不是只说"操作数非法"

---

## Pipeline - Chain of Responsibility 模式

### 设计理念

每个 Stage 是一个独立的处理单元, 输入 -> 输出 -> 下一 Stage. 添加新 Stage 只需插入调用链.

### 当前 Stages

```
AcParser.parse(path)
  -> overrides.apply_to_raw(raw, preoverrides)      # 可选, 源文本语义; 之后才 resolve
  -> resolve_all(raw)
  -> return resolved dict

# resolve 之后由 StrataConfig.load 处理:
StrataConfig(resolved) -> apply_overrides(raw)   # 可选, 最终值语义
```

`preoverrides` 必须先于 `Resolver`, 这是它能让派生值重算的唯一原因: 一旦进入
`resolve_all`, 源文本已经变成值, 再写入的任何东西都不可能被再次求值.

### 如何添加新 Stage

```python
class Pipeline:
    def run(self, path):
        raw = self._parser.parse(path)
        resolver = Resolver(source_path=path)
        resolved = resolver.resolve_all(raw)
        validated = self._validate(resolved)   # 新增
        return validated
```

---

## StrataConfig - Facade 模式

### 设计理念

用户只接触 `StrataConfig`, 内部 `Pipeline` -> `AcParser` -> `Resolver` -> `Strategies` -> `Calculator` 全部隐藏. API 设计原则:

- **读**: `safe_get` 或 `cfg.key1.key2` 属性式访问; 命中 mapping 时返回**树中存储的同一个 `StrataConfig`** (不做拷贝, 见下方"读取的别名语义")
- **写**: `safe_set` / `cfg.key = value` - override / default 两种模式; override 给 dict 赋值时**递归合并** (见下方 `deep_merge`), 删除用 `__delete__: true`
- **删**: `safe_delete` - 静默 no-op; `safe_set("k", {"__delete__": true})` - 运行时删除整个 key
- **CLI**: `apply_overrides` - 字符串解析 -> YAML -> `safe_set`
- **序列化**: `to_dict()` -> 纯 dict; `dump(path)` -> 写入文件; `deepcopy` 支持

### 写时包装

所有写入路径 (`__setitem__`, `update`, `__init__`, `safe_set`, `apply_overrides`, `_merge_*`) 自动调用 `_wrap` 递归包装. `self.data` 中永远不会出现未包装的 mapping.

`_wrap` 是**唯一**的包装入口 (新增写入 API 必须走它), 按类型分流:
- `StrataConfig` -> 原样返回 (已包装)
- `Mapping` (`dict` / `OrderedDict` / `defaultdict` / `MappingProxyType` / 自定义 Mapping) -> `StrataConfig(value)`, **递归剥离 `__delete__` 字段** (兜底, 防止未在合并中消费的 `__delete__` 残留)
- `list` / `tuple` -> 新建同类型容器, 元素递归包装; namedtuple 保留类型; 其他 tuple 子类因无通用构造函数而原样返回
- 其他 (number, `str`, `set`, `bytes`, dataclass, 自定义类, 自定义 Sequence 容器) -> 原样返回, **按引用存储, 永不改写**

`_unwrap` / `_unwrap_value` 是它的逆运算, 供 `to_dict()` 使用, 规则一一对应 (mapping -> `dict`, `list` / `tuple` -> 原类型, 其他原样).

> 判据统一为 `collections.abc.Mapping` 而非 `dict` - 用 `dict` 会让自定义 Mapping 实现漏出未包装状态.

### 读取的别名语义

`safe_get` 返回**活节点**, 不做任何拷贝. 这是刻意的选择, 理由是:

- **读取保持 O(1)**. 早期实现每次读取构造 `StrataConfig(cursor)`; 在 2000 个直接子键的节点上实测约 383 us/次, 而属性访问约 0.5 us - 纯开销, 且宽度越大越贵.
- **与属性式访问语义一致** - `cfg.x` 与 `cfg.safe_get("x")` 返回同一个对象, 两条路径不应有不同行为.
- **写入语义可预测** - 任意深度的路径写入都传播到根. 早期"仅顶层独立"的浅拷贝会让嵌套写入穿透而顶层不穿透, 依赖路径深度, 无法凭直觉判断.

需要独立副本时由调用方**显式申请**: `copy.deepcopy(...)` 或 `to_dict()`.

> `to_dict()` 只解开 mapping / `list` / `tuple`; 对不透明类型是共享而非拷贝, 只有 `deepcopy` 能完全隔离.

### 递归合并与 `__delete__` (utils.deep_merge)

所有 dict 覆盖 (parser 的 `_construct_mapping` 重复 key, `__base__` 合并, config 的 `_merge_override`)共用 `utils.deep_merge(base, override)`:

- 两边都是 mapping -> **递归合并**, 同名子字段 override 赢, 其余保留
- override 含 `__delete__: true` -> 先清空 base 再合并; 若只剩 `__delete__` -> 返回 `_DELETE` sentinel, 调用方删除整个 key
- list / 标量 / 类型不匹配 -> **整体替换** (list 不做按元素合并)
- 不 mutate 输入; 兼容 `UserDict` / `StrataConfig`

修改 merge 行为时**只改 `utils.deep_merge` 一个地方**, 三个调用点自动继承.

### 属性式访问

`__getattr__` / `__setattr__` 代理到 `self.data`, 规则:
- `_` 前缀 -> 实例属性, **不**代理
- `data` -> `UserDict` 底层存储, **不**代理到 key `"data"`
- 已有类方法 -> 只读 (`AttributeError`)
- 其他 -> `self.data[name]`

### 等式比较

`__eq__` 覆盖, 支持 `StrataConfig == dict` 内容比较.

### UserDict 继承

- `self.data` 存 `StrataConfig` 对象 (非裸 dict)
- 序列化: `cfg.to_dict()` -> 纯 dict; `pickle` 不变
- `__deepcopy__` 支持 `copy.deepcopy(cfg)`

---

## 常规扩展任务

### 添加新表达式函数

1. 在 `_FUNCTION_SPECS` 加一行 `name: (callable, min_args, max_args)`
   (可变参数写 `None`); `FUNCTION_NAMES` 与 `Calculator.FUNCTION_MAP` 自动跟着变
2. 若该函数需要特殊短路 (如 `min` / `max` 单参数恒等), 在 `_apply_function` 里加判断
3. 添加测试

### 添加新运算符

1. `_lex_fragment` 词法规则 (单字符或 `//` / `**` 那样的双字符)
2. 插到 `_add` / `_mul` / `_unary` / `_power` 中正确的优先级层
3. `_apply_binary` 里实现, 显式处理退化情形
4. 添加测试

> 不需要再改任何"检测器": 是否算式的判据是**完整匹配文法**, 加运算符即自动生效.

### 添加新 YAML 自定义 tag

1. 编写 constructor 函数; 若只允许标量, 套用 `_make_tag_constructor`
2. `_AcLoader.add_constructor("!tagname", constructor)`
3. 若新 tag 会改变类别, 在 `ValueClassifier.classify()` 的级联中给它一个位置
   (注意顺序: tag 的判定在"扫描 atom"之后, 在"有 atom 吗"之前)
4. 添加测试

### 添加新 Pipeline Stage

1. 实现处理函数 / 类
2. 在 `Pipeline.run()` 中插入调用

### 修改保留字符 / key 规则

1. `atoms.py`: atom 词法 (`ATOM_MARKERS`, `scan` 的转义与报错), `_parse_path` 的 typed segments
   (`str` key / `int` index), `format_path`
2. `tokens.py`: `validate_key` (key 的禁止项, 含 `[` / `]`) 与 `is_macro_key`
3. `docs/zh_cn/constraints.md`: 更新"保留字符"与"Key 的禁止项"两张表
4. 添加测试: 语料放 `tests/samples/`, 契约放 `tests/test_value_spec.py`

### 添加新类别或新策略

1. 在 `strategies.py` 加 `CATEGORY_*` 常量与 `BaseValueStrategy` 子类
   (实现 `apply(self, classification, resolve_atom, context)`)
2. 在 `ValueClassifier.classify()` 的级联里插入判定, 并用 `register_strategy()` 注册
3. 若新类别需要新的节点行为, 在 `resolver.py` 的 `_resolve_config` / `_resolve_default`
   中处理; 需要解析普通值分支时用 `_StrategyContext.resolve_value`
4. 补 `tests/test_strategies.py` (纯分类) 与 `tests/test_resolver.py` (端到端) 用例

> 改类别判定时务必同步 `docs/zh_cn/semantics.md` 第 5 节的九步表 - 那是这份规范唯一的文字出处.

### 扩展三元选择

- 条件文法在 `calculator.py`; 类型规则集中在 `typecheck.py`, 加容器比较只需改
  `type_group` / `compare`.
- 分支解析在 `ternary.py` 的 `_parse_branch`; `expr(...)` / `text(...)` 分别构造
  `!expr` / `!text` 标量再走现有 classifier. 分支级 `!expr` / `!text` / `!include` /
  `!if` 仍然明确拒绝, 由 `BRANCH_PREFIXES` 集中管理; 要支持时加一个分支 parser,
  不改中缀文法.
- `!if` 的 tag constructor 只接受标量; 非标量直接报 `ConfigParseError`.
- 数值 `select` 是 `calculator._Parser._primary` 里的 special form, 不在
  `_FUNCTION_SPECS`; 它按条件文法解析第一个参数, 再按数字文法解析两个分支.
- `if(...)` 刻意不注册; 文档和测试都把它当未知函数 / 普通文本处理.

### 扩展 include 替换

- 解析/匹配集中在 `include_overrides.IncludeOverrides`; `AcParser` 只消费匹配结果.
- `match_file` 返回 `Path` / `List[Path]`; `match_base` 返回根 `__base__` 的文件列表.
- 列表替换在 `_include_constructor` 里按顺序 `deep_merge`; `__base__` 替换在
  `_parse_file_body` 里处理, 只对 `_depth == 0` 生效.
- 未命中的 target 在 `AcParser.parse` 末尾统一发 `ConfigWarning`.
- 新增语法 (例如 `$INCLUDE{name}`) 时, 优先扩展 `IncludeOverrides`, 不要在
  `_include_constructor` 里散落匹配逻辑.
