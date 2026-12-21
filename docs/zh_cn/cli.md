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

# CLI 命令行覆盖

> 层级 L2 参考 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) | 例子: [examples.md](examples.md)

覆盖分三个阶段, 区别在**什么时候生效**:

```
includeoverrides -> parse -> preoverrides -> resolve -> StrataConfig -> overrides
```

| 参数 | 阶段 | 值怎么读 | 派生值 |
|------|------|----------|--------|
| `load(..., includeoverrides="...")` | **parse 之前** | `target::replacement` / `target::[file1, file2]` | 换 include 文件 |
| `load(..., preoverrides="...")` | resolve **之前** | 按**源文本**读: `${}` / `$ENV{}` / `$$` / `!expr` / `!text` / `!if` / `select(...)` / 引号都生效 | 重新计算 |
| `load(..., overrides="...")` | resolve **之后** | 按**最终值**读: YAML 解析, 不求值 | 保持 load 时的结果 |
| `apply_overrides("...")` | resolve **之后** | 同 `overrides` | 同上 |

这些参数都是关键字参数, 可以同时使用; `overrides` 最后写入, 所以它赢.

## includeoverrides - 在 parse 之前换 include 文件

```python
cfg = StrataConfig.load(
    "train.ac",
    includeoverrides="./base.ac::/data/large/base.ac",
)
```

语法:

```text
<target>::<replacement>
<target>::[<file1>, <file2>]
__base__::[<file1>, <file2>]
```

- `A::B`: 原 `A` 不再读取, 改用 `B`.
- `A::[B, C]`: 原 `A` 丢弃, `B` / `C` 按顺序 deep merge.
- `__base__::[B, C]`: 只替换根文件的 `__base__` 列表, 原条目全部丢弃.
- replacement 相对包含该 `!include` 的文件; `/` 开头绝对.
- 未命中的 target 发 `ConfigWarning`.

详见 [include](include.md) 的 `includeoverrides` 一节.

## preoverrides - 在 resolve 之前写入

值被当作**文件里写的那段文本**处理, 因此文件里能写的东西这里都能写:

```python
cfg = StrataConfig.load(
    "train.ac",
    preoverrides="epochs=800  optimizer='{type: SGD}'",
)
```

```ac
# train.ac
epochs: 300
T_max: ${epochs} * 2
optimizer: {type: Adam, lr: 0.001}
```

结果: `epochs == 800`, `T_max == 1600`, `optimizer == {type: SGD, lr: 0.001}`.

| 写法 | 写入的值 | 说明 |
|------|----------|------|
| `epochs=800` | `800` (int) | 纯数字仍是数字 |
| `name='${base}'` | `base` 的值 | 引用正常展开 |
| `name='$${base}'` | 文本 `${base}` | `$$` 转义 |
| `name=$ENV{VAR}` | 环境变量的值 | 与文件里写法一致 |
| `name='!expr 2 + 3'` | `5` | 显式算式通道 |
| `name='!text ${base} + 1'` | 文本 `"10 + 1"` | 强制文本 |
| `name='"${base} + 1"'` | 文本 `"10 + 1"` | YAML 引号否决算式 |
| `optimizer='{type: SGD}'` | 递归合并, 保留 `lr` | dict 值走同一套合并 |
| `losses='[pck]'` | `["pck"]` | list 整体替换 |
| `optimizer='{__delete__: true, type: SGD}'` | `{type: SGD}` | 先清空再写入 |
| `x='!if 1 if ${flag} else 2'` | `1` / `2` | `!if` 在 pre 阶段正常求值 |
| `x='!if select(${flag}, 1, 2)'` | `1` / `2` | `select(...)` 同样可用 |

> 想保留 quoted 样式, 需要**两层引号**: shell 的 `shlex` 先剥一层, 剩下的 YAML 引号才决定类别.
> 例如 `name='"${base}"'` 是文本, 而 `name='${base}'` 是引用.

## overrides / apply_overrides - 在 resolve 之后写入

```python
cfg = StrataConfig.load("train.ac", overrides="epochs=800")

cfg = StrataConfig.load("train.ac")
cfg.apply_overrides("epochs=800")
```

两者完全等价 (前者只是后者的语法糖). 值按最终 YAML 读取, **不再求值**:

| 写法 | 写入的值 | 说明 |
|------|----------|------|
| `epochs=800` | `800` | 直接写 |
| `name='${base}'` | 文本 `${base}` | 引用不会展开 |
| `name='$ENV{HOME}'` | 文本 `$ENV{HOME}` | 环境变量不会展开 |
| `name='!expr 2 + 3'` | 文本 `!expr 2 + 3` | tag 不认 |
| `name='!include a.ac'` | 文本 `!include a.ac` | tag 不认, 退化为字符串 |
| `optimizer='{type: SGD}'` | 递归合并 | dict 值仍然合并 |
| `optimizer='{__delete__: true}'` | 删除 key | `__delete__` 仍然生效 |
| `x='!if 1 if ${flag} else 2'` | 文本 `!if 1 if ${flag} else 2` | tag 不认; 需要 `!if` 请用 `preoverrides` |

`!if` / `select(...)` 只在 `preoverrides` 阶段求值. `overrides` / `apply_overrides` 的值
是最终 YAML, 写 `!if` 只会得到一段文本; 需要条件选择请用 `preoverrides`.

**派生值不会重算.** 上面的 `overrides="epochs=800"` 只改 `epochs`, `T_max` 仍是 load 时的 `600`.
需要改派生值, 用 `preoverrides`, 或显式覆盖它:

```python
cfg = StrataConfig.load(
    "train.ac",
    preoverrides="epochs=800",     # T_max -> 1600
    overrides="T_max=750",         # 最终 T_max -> 750
)
```

## 格式规则

| 规则 | 示例 |
|------|------|
| 空格分隔键值对 | `"lr=0.01  epochs=200"` |
| 字符串值含空格用单引号 | `"name='Henry Jhon'"` |
| dict 值用单引号 + YAML 语法 | `"data='{bs: 64, lr: 0.01}'"` |
| list 值用单引号 + YAML 语法 | `"sizes='[256, 512]'"` |
| 数字自动识别为 int/float | `"lr=0.001"` -> `float` |
| `true` / `false` 识别为 bool | `"debug=true"` -> `True` |
| 值不能为空 | `"x="` 报 `ConfigParseError`; 想要 `None` 写 `"x=null"` |
| **始终以 override 模式写入** | 无条件覆盖已有值 |

- 使用 `shlex.split()` 分词 (单引号内的空格保留)
- post 阶段的值通过 `yaml.safe_load()` 解析, 失败则保持为字符串
- pre 阶段的值通过源文本加载器解析, 失败即报 `ConfigParseError`

pre / post 两个阶段的值都走 **YAML 1.1**, 与文件里写的值同一套规则 (includeoverrides 只处理路径):

| 写法 | 写入的值 | 说明 |
|------|----------|------|
| `x=yes` | `True` | YAML 1.1 的布尔 |
| `x=010` | `8` | 八进制 |
| `x=1_000` | `1000` | 下划线分隔 |
| `x=1:30` | `90` | 六十进制 |
| `x=1e3` | 文本 `"1e3"` | 指数前没有小数点 |
| `x=08` | 文本 `"08"` | 非法八进制, 退回字符串 |
| `x='"yes"'` | 文本 `"yes"` | 两层引号: shlex 剥一层, YAML 引号再否决类型 |
| `x='!!str yes'` | 文本 `"yes"` | 显式 YAML tag |

完整的值表见 [约束 - YAML 版本基线与类型](constraints.md#yaml-版本基线与类型).

## Key 路径规则

两个阶段共用同一套校验 (`overrides.split_override_path`):

| 规则 | 非法示例 |
|------|----------|
| `.` 分隔, 段不能为空 | `a..b=1`, `.a=1` |
| 不能含 `__XXX__` 宏段 | `__meta__.x=1` |
| key 必须是合法 key (纯数字 / 含 atom 标记都拒绝) | `12=x`, `1e3=x`, `a${b}=1`, `a$ENV{H}=1` |

> override 路径本身是字符串, **不经过 YAML 1.1 类型解析**. 所以 `yes=x` / `0x10=x` /
> `010=x` / `1:30=x` / `08=x` 都会创建对应的文本 key, 不会被读成 bool 或 int;
> 只有命中 AC 纯数字文法的路径 (`12=x`, `1e3=x`) 才被拒绝.

## 错误

所有错误都继承 `StrataConfigError`, 并带一个分类码; 由 override 触发的错误还带 `origin`:

| 属性 | 含义 |
|------|------|
| `code` | `ConfigErrorCode` 枚举, 如 `PARSE` / `EXPRESSION` / `KEY` / `CIRCULAR_REF` |
| `origin` | 触发错误的原始 override 字符串; 非 override 错误为 `None` |

| 场景 | 异常 | code |
|------|------|------|
| override 语法错 / 路径非法 / 值不是合法 YAML | `ConfigParseError` | `PARSE` |
| pre 阶段的值让表达式求值失败 | `ConfigExpressionError` | `EXPRESSION` |
| pre 阶段的值引用了不存在的 key | `ConfigKeyError` | `KEY` |
| pre 阶段的值引入循环引用 | `ConfigCircularRefError` | `CIRCULAR_REF` |

pre 阶段的错误消息会追加 `(from preoverride '<raw>')`, 并保留原始异常类型:

```python
try:
    StrataConfig.load("train.ac", preoverrides="epochs=abc")
except StrataConfigError as exc:
    exc.code                    # ConfigErrorCode.EXPRESSION
    exc.origin                  # "epochs=abc"
```

## 典型场景

```bash
# 训练脚本中: 只改值, 不关心派生值
python train.py --override "optimizer.lr=0.001  training.epochs=100  data.batch_size=64"

# 需要派生值一起变 (例如 scheduler 的 T_max)
python train.py --preoverride "training.epochs=800"
```
