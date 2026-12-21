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

# 开发与测试

> 面向改代码和发版的人 | 前置: [快速开始](quickstart.md) / [维护手册](maintenance.md)

## 环境

- 本地开发使用 Python 3.10; `pyproject.toml` 声明支持 Python 3.10-3.13.
- 运行时依赖只有 `PyYAML >= 5.1` 和 `typing_extensions >= 3.7.4`.
- 开发工具 (`pytest`, `black`, `mypy`, `types-PyYAML`, `build`, `twine`) 放在 `dev` 可选依赖组.
- 代码格式: Black, `line-length = 88`, 配置在 `pyproject.toml`.
- 包内附带 `py.typed` 标记 (PEP 561).

## 安装

在仓库根目录执行.

```bash
pip install -e .

# 带开发工具
pip install -e ".[dev]"
```

## 测试

```bash
PYTHONPATH=src python -m pytest -q
```

预期结果:

```text
1087 passed, 2 warnings
```

那 2 个 warning 来自 `docs/zh_cn/examples.md` 与 `docs/en/examples.md` 第 30 节
故意展示的 `and` 非 bool 操作数, 属于预期行为. 不要把 warning 提升为 error.

## 静态检查

```bash
mypy
black --check .
```

`mypy` 配置位于 `pyproject.toml` 的 `[tool.mypy]`, 检查范围为 `src/`. 对 `yaml` 模块的
覆盖配置忽略了缺失的 stub, 因此建议安装 `types-PyYAML`, 但不装也能通过 `mypy`.

## 持续集成

`.github/workflows/ci.yml` 在 push 和 pull request 时, 用 Python 3.10, 3.11, 3.12 和 3.13 运行
`pytest`, `mypy` 和 `black --check .`, 并构建发行包, 运行 `twine check` 以及 wheel 冒烟测试.

## 格式与提交

- Python 代码使用 Black, 默认配置, `line-length = 88`.
- 提交前本地至少执行一次 `PYTHONPATH=src python -m pytest -q`.
