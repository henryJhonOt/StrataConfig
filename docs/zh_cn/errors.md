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

# 错误与诊断

> 层级 L4 约束 | 前置: [快速开始](quickstart.md) / [基础](basics.md) / [深入](advanced.md) | 相关: [约束](constraints.md) / [CLI](cli.md)

StrataConfig 把 "读不出来" 和 "算不出来" 分开报错. 所有异常都继承
`StrataConfigError`, 带稳定的 `code`; 类型错误另有 `ConfigTypeError`, 警告用
`ConfigWarning`, 不会中止加载.

## 异常与警告

| 名称 | 基类 | `code` | 含义 |
|------|------|--------|------|
| `StrataConfigError` | `Exception` | `ERROR` | 所有错误的基类 |
| `ConfigParseError` | `StrataConfigError` | `PARSE` | 文件读不到 / YAML 语法错 / key 非法 / atom 词法错 / `!if` 语法错 / override 语法错 |
| `ConfigIncludeError` | `StrataConfigError` | `INCLUDE` | `!include` 目标缺失 / 子路径不存在 / 超深度 / 真循环 |
| `ConfigCircularRefError` | `StrataConfigError` | `CIRCULAR_REF` | `${}` 循环引用 |
| `ConfigKeyError` | `StrataConfigError` | `KEY` | `${}` 或 `$ENV{}` 找不到且无默认值 |
| `ConfigExpressionError` | `StrataConfigError` | `EXPRESSION` | 表达式非数值 / 除零 / 参数个数不对 / 未知函数 |
| `ConfigTypeError` | `ConfigExpressionError` | `TYPE` | 条件非 bool / 比较两侧类型不同 / 排序非数字 / 容器比较或容器 cond |
| `ConfigSerializeError` | `StrataConfigError` | `SERIALIZE` | `dump()` 遇到 YAML 表示不了的值 |
| `ConfigWarning` | `UserWarning` | `type` | 非致命类型诊断, 目前用于 `and` / `or` 的非 bool 操作数 |

`ConfigTypeError` 是 `ConfigExpressionError` 的子类, 所以已有的
`except ConfigExpressionError` 仍然能接住类型错误.

## 诊断字段

每个 `StrataConfigError` 实例都可能带:

| 字段 | 含义 |
|------|------|
| `code` | `ConfigErrorCode` 枚举 |
| `origin` | 触发错误的原始 override 字符串 |
| `path` | 配置 key 路径, 如 `("model", "lr")` |
| `stage` | `file` / `yaml` / `key` / `include` / `preoverride` / `resolve` / `override` / `dump` |
| `source_text` | 出问题的标量 / atom / 表达式原文 |
| `expected` / `actual` | 类型错误的期望类型与实际类型 |

`ConfigWarning` 使用同一组字段. `with_context()` 会保留并可按参数覆盖这些字段.

## pipeline 检查矩阵

| 阶段 | 检查 | 消息里带什么 |
|------|------|--------------|
| 文件读取 | 不存在 / 权限 / 编码 | 绝对路径, errno |
| YAML 解析 | 语法, 未知 tag | `文件:行:列`, PyYAML 问题, 已知 tag 列表, `!!str` 提示 |
| key 校验 | 非字符串 / 纯数字 / atom 标记 / `!if` tag | key 原文, YAML 类型, 行/列, 引号或重命名建议 |
| atom 扫描 | 未闭合 / 空 atom / 路径非法 | atom 原文, 原因 |
| include | 路径, 子路径, 深度, 循环 | 请求路径, 解析路径, include 链, 可用 key |
| preoverride | token / 路径 / 值 | `from preoverride '<raw>'`, `stage=preoverride` |
| resolve | 缺失 key / env / 循环 / 表达式 / 条件 | 正在求解的 key path, atom 原文, did-you-mean |
| postoverride | token / 路径 / 值 | `stage=override`; `!if` 不在这里求值 |
| dump | 不可序列化值 | key path, 类型, `safe_mode=False` 提示 |

## 消息格式

错误和警告使用同一套结构:

```text
<摘要: 期望什么, 实际是什么>
  at <key path> in <file>
  <source / condition / expression>
  hint / fallback: <怎么改>
```

### YAML 语法

```text
ConfigParseError: YAML parse error in 'train.ac' at line 1, column 10:
mapping values are not allowed here
  hint: if this is a ternary, write '!if a if cond else b'
```

### 未知 tag

```text
ConfigParseError: YAML parse error in 'train.ac' at line 3, column 8:
could not determine a constructor for the tag '!str'
  Known tags: !include, !expr, !text, !if. YAML's string tag is '!!str'.
```

### key

```text
ConfigParseError: Invalid key 'true': YAML reads it as a boolean.
Quote it ("'true': ...") to use it as text.
  at line 4, column 1 in 'train.ac'
  stage: key
```

### 缺失 key

```text
ConfigKeyError: Key 'mode' not found (referenced as ${mode};
while resolving 'x'); add a default (${mode:-<value>}) or define the key.
Did you mean 'model'?
  in train.ac
  stage: resolve
```

### 列表索引

```text
ConfigKeyError: Index [2] out of range for 'sizes' (list length 2).
  in train.ac
  stage: resolve
```

```text
ConfigKeyError: Cannot index 'n' with [0]: expected list or tuple, got int.
  in train.ac
  stage: resolve
```

```text
ConfigKeyError: Cannot use key 'a' on list 'sizes'; use an integer index.
  in train.ac
  stage: resolve
```

```text
ConfigParseError: Invalid path 'sizes[1:2]' in '${sizes[1:2]}':
index '1:2' must be an integer.
```

```text
ConfigParseError: Invalid key 'a[0]': keys must not contain '['.
```

### include

```text
ConfigIncludeError: !include target not found: ./base.ac
(resolved to /data/base.ac; from '/data'; include chain: train.ac -> model.ac)
  stage: include
```

```text
ConfigIncludeError: !include sub-path 'data.nope' not found in './base.ac'
(resolved to /data/base.ac); available keys: a, b
  stage: include
```

### includeoverrides

```text
ConfigIncludeError: include override target not found: ./nope.ac
(matched './base.ac'; resolved to /data/nope.ac; from '/data')
  stage: include
```

```text
ConfigParseError: Invalid include override 'A'
  expected '<target>::<replacement>'.
  stage: include
```

```text
ConfigParseError: !include './base.ac': a list include override cannot be
combined with a sub-path ('data.model').
  stage: include
```

```text
ConfigWarning: include override target './nope.ac' matched no !include or root __base__.
  stage: include
```

`includeoverrides` 的错误在 parse 之前发生, 不会带 `from preoverride`. 未命中的 target
只发 warning, 不中止加载.

### 条件类型

```text
ConfigTypeError: condition must be bool, got str 'qat'
  at 'model' in train.ac
  from '1 if ${key.params} else 0'
  expected: bool
  actual:   string
```

```text
ConfigTypeError: cannot compare int 1 with str '200' using '==':
both sides must have the same type
  at 'x' in train.ac
  from '1 if ${epochs} == "200" else 0'
```

```text
ConfigTypeError: comparison of list values is not supported yet
  at 'x' in train.ac
  from '1 if ${a} == ${b} else 0'
```

### 分支表达式

```text
ConfigParseError: expr() is empty.
```

```text
ConfigExpressionError: Non-numeric operand in expression: 'abc' from ${name}.
Only numbers and numeric-shaped strings can be operands.
```

`expr(...)` 走 `!expr` 通道, `text(...)` 走 `!text` 通道. 分支级 `!expr` / `!text`
前缀不支持, 因为 then 分支开头再写 tag 会与 `!if` 冲突 (一个 YAML 节点只能有一个 tag).
统一写 `expr(...)` / `text(...)`.

### 数值 select

```text
ConfigExpressionError: Failed to parse expression
'select(${flag}, "a", "b")': unexpected token 'a'.
```

数值 `select` 只接受数字分支; 字符串分支请写 `!if select(...)`.

### `!if` 语法

```text
ConfigParseError: Invalid !if payload '1 if ${flag}': missing ' else '.
```

```text
ConfigParseError: Invalid !if payload 'select(${flag}, 1)':
select(...) takes exactly 3 arguments (condition, then, else), got 2.
```

```text
ConfigParseError: Branch-level !expr is not supported in this version;
use expr(...) or text(...) for branch-level expression control.
```

### override

```text
ConfigParseError: Invalid key '12': keys must not be pure numbers. ...
(from preoverride '12=x')
  stage: preoverride
```

```text
ConfigParseError: Invalid key '12': keys must not be pure numbers. ...
  stage: override
```

`overrides` / `apply_overrides` 的值是最终 YAML, 不重新求值. 写 `!if` 会被当作普通
文本保存, 不会展开; 需要展开请用 `preoverrides`.

## Warning

`and` / `or` 的非 bool 操作数不会中止加载. 它们按 Python 真值继续, 同时发出
`ConfigWarning`:

```text
ConfigWarning: 'and' got non-bool operand int 1 on the right;
falling back to bool(1) = True
  at 'x' in train.ac
  from '1 if ${flag} and ${count} else 0'
  expected: bool
  actual:   number
```

捕获:

```python
import warnings
from strata_config import StrataConfig, ConfigWarning

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    cfg = StrataConfig.load("train.ac")

for item in caught:
    if isinstance(item.message, ConfigWarning):
        print(item.message)
```

提升为异常:

```python
warnings.simplefilter("error", ConfigWarning)
```

`and` / `or` 保留短路: `false and ${missing}` 和 `true or ${missing}` 不会求值右侧,
既不会报 missing, 也不会产生 warning.

## 排错顺序

1. 看 `exc.code` / `exc.stage`, 确定是解析, include, 求值还是导出.
2. 看 `exc.path`, 定位配置里的 key.
3. 看 `exc.source_text`, 对照原文.
4. 类型错误看 `expected` / `actual`, 再检查比较两侧或条件.
5. `${}` 缺失 key 看 `Did you mean` 和 `while resolving`.
6. `!if` 语法错先检查 `then if cond else else` 三段是否齐全, 以及 YAML 引号边界.
7. 需要额外附值时, 用 `exc.with_context(...)` 或在 `try/except` 中记录 `path` / `stage`.
