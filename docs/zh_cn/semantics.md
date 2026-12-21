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

# 语义模型

> 层级 L1 概念 | 入口: [README](../../README.md) | 例子: [examples.md](examples.md)
>
> **理解 StrataConfig 从这里开始.** 这一页只讲"怎么工作"和"各部分什么关系", 不讲每个 API 的完整签名.
> 具体的语法, 参数, 边界条件见文末[文档地图](#6-文档地图)指向的专题文档.

StrataConfig 看起来很杂 - 引用, 表达式, 环境变量, 包含, 合并, 删除, 属性访问, 序列化.
但它们本质上是**四条语义轴**的不同投影, 记住四条轴, 其余都是语法.

---

## 1. 数据流: 一个 `.ac` 文件如何变成配置对象

四个主阶段, 外加一个可选的 include 替换前置步骤, 每个阶段只回答一个问题:

```
experiment.ac
     |
     |  (0) includeoverrides (可选)  -- "换哪个 include 文件"
     |     - target::replacement / target::[file1, file2]
     |     - __base__::[...] 只替换根文件
     v
     |  (1) AcParser  -- "文件怎么拼起来"
     |     - !include / __base__ 递归拉取并合并其它文件
     |     - 同名 key 递归合并
     |     - YAML 1.1 先定标量类型, 再校验 key (非字符串 / 纯数字 / 含 atom 标记 / !if tag -> 报错)
     |     - 剥离 __XXX__ 宏
     |     - 每个标量记住自己的 (text, style, tag)
     v
  原始 dict        <- 仍含 "${lr}", "$ENV{HOME}", 表达式
     |
     |  (2) preoverrides (可选)  -- "CLI 想在求值前改什么"
     |     - 值按源文本读, 与文件里写的值同语义
     |     - 在 Resolver 之前写入, 派生值因此重算
     v
  原始 dict        <- 已并入 CLI 值, 仍含 "${}" 与表达式
     |
     |  (3) Resolver  -- "${} 怎么算"
     |     - 建一棵节点树, 每个标量在**建树时**定类别 (只依据 text/style/tag)
     |     - 深度优先求值, 节点状态 pending -> busy -> done
     |     - atom 的值代入 AST 叶子; busy 节点被再次走到 = 循环引用
     v
  解析后 dict      <- 全部是最终值, 不再含任何 "${}"
     |
     |  (4) StrataConfig  -- "怎么读, 怎么写"
     |     - 写入时把 mapping 包装成 StrataConfig
     |     - 读取返回活节点 (不拷贝)
     |     - overrides (可选) 在这里最后写入, 不再求值
     v
  cfg.safe_get("optimizer.lr")
```

| 阶段 | 模块 | 职责 | 详细文档 |
|------|------|------|----------|
| (0) include 替换 | `include_overrides.py` + `parser.py` | 换 include 目标 | [include.md](include.md) |
| (1) 解析 | `parser.py` + `scalar.py` + `tokens.py` | `.ac` 文本 -> 原始 dict | [include.md](include.md) |
| (2) 前置覆盖 | `overrides.py` + `pipeline.py` | CLI 值 -> 原始 dict (源文本语义) | [cli.md](cli.md) |
| (3) 求值 | `resolver.py` + `strategies.py` + `atoms.py` + `calculator.py` | 原始 dict -> 解析后 dict | [syntax.md](syntax.md) |
| (4) 承载 | `config.py` | 读写, 包装, 序列化, 后置覆盖 | [core-api.md](core-api.md) |
| - | `pipeline.py` | 串起 (0)->(3) | [maintenance.md](maintenance.md) |
| - | `exceptions.py` | 统一异常体系 + `ConfigErrorCode` | [core-api.md](core-api.md) |

> **YAML 1.1 是字面量类型的唯一来源.** AC 不重新解释 YAML 已经读出的类型:
> `yes` / `on` / `off` 是 bool, `010` 是八进制 `8`, `1_000` 是 `1000`, `1:30` 是 `90`,
> `1e3` 是字符串, `08` 是字符串. `%YAML 1.2` 指令不会改变这些行为.
> 完整表格见 [约束 - YAML 版本基线与类型](constraints.md#yaml-版本基线与类型).

异常全部继承 `StrataConfigError`, 按出错的阶段划分:

| 异常 | `code` | 谁抛 | 时机 |
|------|--------|------|------|
| `ConfigParseError` | `PARSE` | `parser.py` / `overrides.py` / `atoms.py` / `tokens.py` | 文件读不到 / YAML 语法错 / key 非法 / override 语法错 / atom 没闭合 |
| `ConfigIncludeError` | `INCLUDE` | `parser.py` | `!include` 目标缺失, 子路径不存在, 超深度, 真循环 |
| `ConfigCircularRefError` | `CIRCULAR_REF` | `resolver.py` | `${}` 循环引用 |
| `ConfigKeyError` | `KEY` | `resolver.py` | `${}` 或 `$ENV{}` 找不到且无默认值 |
| `ConfigExpressionError` | `EXPRESSION` | `calculator.py` | 表达式非数值, 除零, 参数个数不对, 未知函数 |
| `ConfigTypeError` | `TYPE` | `typecheck.py` / `calculator.py` | 条件非 bool, 比较两侧类型不同, 排序非数字, 容器比较/容器 cond |
| `ConfigSerializeError` | `SERIALIZE` | `config.py` | `dump()` 遇到 YAML 表示不了的值 |

> 划分线是"**词法/结构**"对"**求值**": 读不出来的东西是 `ConfigParseError`,
> 读得出来但算不出来的东西是 `ConfigExpressionError`. 两条线都是响的, 没有静默降级.
> 每个异常实例还可能带 `origin` (触发错误的 override 字符串), 见 [CLI](cli.md).

`ConfigWarning` 不是异常, 不中止加载. 目前只用于 `and` / `or` 的非 bool 操作数:
按 Python 真值继续, 同时发出带 `path` / `stage` / `source_text` / `expected` / `actual`
的警告. 用 `warnings.simplefilter("error", ConfigWarning)` 可把它提升为异常.
完整诊断表见 [错误与诊断](errors.md).

> **阶段之间是单向的.** (3) 之后不再有 `${}`; (4) 之后不再有解析.
> 这意味着 `safe_set` / `apply_overrides` 改一个 key **不会**重新求值依赖它的表达式;
> 想在求值前改值, 用 `load(..., preoverrides=...)`.

---

## 2. 四条语义轴

### 轴 (1) 何时求值 - `load()` 时一次算完

所有 `${}`, `$ENV{}`, 表达式, 插值都在 `StrataConfig.load()` 期间求值完毕. 之后:

- 引用方拿到的是**当时的快照值**, 不是活链接
- `cfg.safe_set("lr", 0.5)` **不会**更新 `warmup: ${lr} * 2`

支持前向引用 (先引用后定义), 循环引用报 `ConfigCircularRefError`.

`load(..., preoverrides="k=v")` 在求值**之前**写入, 值按源文本读, 所以引用/表达式照常展开,
派生值也会重算. `load(..., overrides=...)` 和 `apply_overrides(...)` 在求值**之后**写入,
值原样落盘, 不重算. 见 [CLI](cli.md).

| 写法 | 含义 |
|------|------|
| `${key}` / `${a.b.c}` | 取值, **保留原类型** |
| `${key:-default}` | 缺失时取默认; 默认值按**值**解析, 带类型 (`:-5` 是 int, `:-0.0` 是 float) |
| `${12}` | 数字字面量 atom (因为纯数字 key 被禁止, 它永远不是查找) |
| `${list[0]}` / `${list[-1]}` | list / tuple 索引, 只读 |
| `$ENV{VAR}` | 取环境变量, 值是字符串, 无默认值机制, 缺失即报错 |
| `${a} + ${b} * 2` | 数值表达式, 结果一定是数字 |
| `output/${name}_v2` | 拼接, 结果是字符串 |
| `$$` | 转义: `$${x}` 就是字面的 `${x}` |
| `!expr` / `!text` | 显式指定通道 (没有 atom 时唯一能触发算式/强制文本的办法) |
| `!if A if C else B` | 三元选择, 条件是 bool, 返回选中分支的**原类型** |
| `select(C, A, B)` | 函数形式; 在 `!if` 里分支可为任意值, 在数值表达式里只接受数字 |

> 表达式**只做数值**. 非数字操作数报 `ConfigExpressionError`, 不会退化成文本.
> **引号** (`'`/`"`/`|`/`>`) 是"这是文本"的声明: 它让算式那一支永远不成立,
> 但**不影响** `${}` 展开 (也不影响 `$$` 转义).

### 轴 (2) 冲突谁赢 - 递归合并

无论冲突来自哪里, 规则是同一条: **后者递归合并进前者, 只覆盖同名子字段**.

| 冲突来源 | 规则 |
|----------|------|
| YAML 重复 key | 后者递归合并进前者 |
| `__base__` 列表各项 | 从左到右依次递归合并 |
| `!include` 展开的内容 | 同上 (include 只是"把那个文件的内容放这里") |
| `safe_set(..., mode="override")` | 同上 |
| `safe_set(..., mode="default")` | **仅**在 key 缺失时写入 |
| `load(..., preoverrides="k=v")` | 先用源文本语义写入原始 dict, 再 resolve |
| `apply_overrides("k=v")` | 等价 `safe_set(mode="override")` |
| `load(..., overrides="k=v")` | 等价 `load()` 之后调用 `apply_overrides` |

三个例外/补充:

- **`list` 永远整体替换**, 从不逐元素合并 - 这是唯一不递归的地方
- **`__delete__: true`** 删除整个 key; 与其它字段同时出现时"先清空再写入"
- **`__XXX__` 宏**是**作用域边界**: 只属于当前文件, 不随 `!include` 外传

> 文件层与运行时共用同一个 `utils.deep_merge`. 改合并行为只需改这一处.

### 轴 (3) 拷贝还是引用 - 读到的是活节点

`safe_get` 和属性访问返回**树中存储的那个对象本身**, 不做任何拷贝.

```python
cfg.safe_get("opt").safe_set("lr", 0.5)   # 任意深度都传播到根
cfg.opt is cfg.safe_get("opt")            # -> True
```

需要独立副本时显式申请: `copy.deepcopy(...)` 或 `to_dict()`.

| 想做的事 | 用什么 |
|----------|--------|
| 读一个值/子树 | `safe_get` / `cfg.a.b` (活节点) |
| 要一份能改的独立副本 | `copy.deepcopy(...)` |
| 要一个纯 dict (喂给别的库) | `to_dict()` |

> `to_dict()` 只解开 mapping / `list` / `tuple`; 对不透明类型是**共享**而非拷贝, 只有 `deepcopy` 能完全隔离.

### 轴 (4) 认哪些类型 - mapping 可导航, 其余原样

写入时 `_wrap()` 按类型分流, 这是**唯一**的包装入口:

| 输入 | 存储为 | 说明 |
|------|--------|------|
| `Mapping` (任意实现: `dict` / `OrderedDict` / `defaultdict` / `MappingProxyType` / 自定义) | `StrataConfig` | 可 dot-path 遍历 |
| `list` | 新建 `list` | 元素递归包装 |
| `tuple` / namedtuple | 同类型新容器 | 元素递归包装; 其它 tuple 子类无通用构造函数, 原样存 |
| 其它 (number / `str` / `set` / `bytes` / dataclass / 自定义类 / 自定义 Sequence) | 原样 | **不透明**: 按引用存, 永不改写 |

两条推论:

- 不透明类型在 `to_dict()` 里是**共享**的, 改它会改到配置
- 不透明类型若 YAML 表示不了 (dataclass / 自定义类 / `frozenset`), `dump()` 报 `ConfigSerializeError` (报错会指出是哪个 key); `dump(safe_mode=False)` 可写, 但会带上 `!!python/object` 标签

---

## 3. 特性 -> 轴 对照

不知道某个特性归谁管时查这张表:

| 特性 | 本质 | 轴 |
|------|------|-----|
| `${key}` / `${a.b}` / `${k:-default}` | 引用取值 | (1) |
| `+ - * / // % **` / 一元 `+ -` / `min` `max` `abs` `round` `floor` `ceil` | 引用 + 数值求值 | (1) |
| `$ENV{VAR}` | 引用取值 (来源是环境) | (1) |
| `"text ${a} ${b}"` | 引用取值 + 拼接 | (1) |
| `$$` | 词法转义 (在类别判定**之前**) | (1) |
| `!expr` / `!text` | 显式指定通道 | (1) |
| `!include` / `__base__` | 文件层合并 | (2) |
| YAML 重复 key | 文件层合并 (同一机制) | (2) |
| `__delete__` | 删除指令 | (2) |
| `__XXX__` 宏 | 作用域边界 (文件私有) | (2) |
| `safe_set` / `apply_overrides` / `load(overrides=...)` | 运行时合并 | (2) |
| `load(preoverrides=...)` | 求值前合并 (源文本语义) | (1) |
| `safe_get` / `cfg.a.b` | 读取 | (3) |
| `to_dict` / `dump` / `deepcopy` / `==` | 显式导出与隔离 | (3) |
| `_wrap` / `_unwrap` | 类型规整 | (4) |

---

## 4. 最容易混淆的六件事

1. **"一次性解析" != 配置只读.** `${}` 只在 `load()` 时算一次, 但 key 本身随时可改.
   两者的区别是: 改了 key **不会**重新求值依赖它的表达式.

2. **文件层合并与运行时合并是同一套规则.** `__base__` 合并, YAML 重复 key, `safe_set`
   三处共用 `deep_merge`. 学会一处即学会三处.

3. **`safe_get` 的 "safe" 指键缺失, 不指拷贝保护.** 与 `dict.get` 同类: 路径不存在返回
   `default` 而不抛异常. 读取本身不做任何拷贝.

4. **`__XXX__` 宏是作用域边界, 不是语法糖.** 它保证"这个 key 只属于本文件", 所以
   `__anchors__` 里定义的锚点不会污染 include 它的文件.

5. **`__delete__` 是控制字段, 不是数据.** 合并时消费掉, 结果里不会出现.

6. **`list` 是唯一不递归合并的容器.** mapping 深层合并, `list` 整体替换.

---

## 5. 分类规则 (曾经的启发式, 现在是全函数)

一个标量的**类别**只由它自己的三个属性决定: `(text, style, tag)`.
它引用到的值**不参与**判定 - 数据改不了语法.

| 类别 | 结果 |
|------|------|
| `literal` | YAML 给什么就是什么, 原样 |
| `ref` | 被引用值本身, **类型保留** |
| `template` | 片段与 atom 拼成字符串 |
| `expression` | 数值: 算得出就是数字, 算不出就报错 |
| `ternary` | 条件选择: 条件严格, 只求值选中的分支 |

判定顺序 (命中即停):

1. 不是字符串 -> `literal`
2. 扫描 atom (这一步的词法错误直接报 `ConfigParseError`)
3. `!text` -> `template`
4. `!expr` -> `expression` (解析失败即报错)
5. `!if` -> `ternary` (payload 解析失败即报错)
6. 一个 atom 都没有 -> `literal`
7. 整串就是一个 atom -> `ref`
8. 未加引号 且 完整匹配算式文法 且 至少一个运算节点 -> `expression`
9. 其余 -> `template`

要点: **`style` 只在第 8 步被看一眼**, 引号只否决这一支. 于是

- `"${a}"` 仍是类型保留的引用
- `2 + 3` 是**字面量** (第 6 步先命中), 要它等于 5 得写 `!expr 2 + 3`
- `"${dir}/${name}"` 是路径拼接; 同一个值不加引号时形状是除法, 而操作数是字符串, 于是报错

第 1 步里的 "YAML 给什么" 指 **YAML 1.1** 的结果, 不是 StrataConfig 再猜一次:
`yes` / `on` 已经是 bool, `010` 已经是 int `8`, `1e3` / `08` 已经是字符串.
AC 只在字符串上继续扫描 `${}` / `$ENV{}` 和算式, 不会把一个 YAML 字符串改写成数字.

`!if` 的条件严格, 分支惰性: 条件必须是 bool, 比较两侧必须同型, `int` / `float` 同属
`number`; 只有选中的分支才求值. 分支里的 `expr(...)` / `text(...)` 分别复用
`expression` / `template` 通道. `and` / `or` 保留短路, 非 bool 操作数给
`ConfigWarning`, 不中止加载. 细节见 [约束](constraints.md#三元选择与类型规则).

**没有启发式, 没有"猜".** 想强制当文本就加引号或 `!text`, 想强制算式就加 `!expr`.
遇到"表达式没生效", 对照上面的第 6 / 7 / 8 条即可, 不用读代码.
完整文法见 [syntax.md](syntax.md).

---

## 6. 文档地图

文档按**学习顺序**排, 先跑通, 再日常, 后边界; 参考页按需查:

| 顺序 | 文档 | 回答什么 |
|------|------|----------|
| 1 | [README](../../README.md) | 这是什么, 怎么装, 5 分钟跑通 |
| 2 | [quickstart.md](quickstart.md) | 第一个配置, load, 读, 覆盖, 第一个三元 |
| 3 | [basics.md](basics.md) | 日常 80%: 值, key, `${}`, 模板, 简单表达式, 简单三元, include, CLI |
| 4 | [advanced.md](advanced.md) | 完整表达式/函数, 三元高级形态, include 边界, override, dump, 诊断 |
| 5 | **本页** | 为什么这么设计, 数据流, 四条语义轴 |
| 6 | [examples.md](examples.md) | 合法/非法例子, 按常见度分三层 |
| 7 | [syntax.md](syntax.md) | 语法完整参考 |
| 8 | [include.md](include.md) / [cli.md](cli.md) / [core-api.md](core-api.md) | include / 覆盖 / API 参考 |
| 9 | [constraints.md](constraints.md) / [errors.md](errors.md) | 边界, 错误与 warning |
| 10 | [maintenance.md](maintenance.md) | 改代码: 设计模式, 模块, 扩展点 |

`examples.md` 的所有例子都被测试直接加载验证, 可以照抄. 不知道读哪篇时, 从
`quickstart.md` 开始按顺序读; 需要查细节时跳到对应参考页.

> 一句话分工: **本页讲"为什么和关系", 其余文档讲"具体怎么写".**
