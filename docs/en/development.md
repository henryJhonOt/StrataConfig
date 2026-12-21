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

# Development and Testing

> For people who change code and cut releases | Prerequisites: [Quick Start](quickstart.md) / [Maintenance Guide](maintenance.md)

## Environment

- Python 3.10 for local development; `pyproject.toml` declares support for Python 3.10-3.13.
- The only runtime dependencies are `PyYAML >= 5.1` and `typing_extensions >= 3.7.4`.
- Development tools (`pytest`, `black`, `mypy`, `types-PyYAML`, `build`, `twine`) live in the `dev` optional dependency group.
- Code formatting: Black, `line-length = 88`, configured in `pyproject.toml`.
- The package ships a `py.typed` marker (PEP 561).

## Installation

Run from the repository root.

```bash
pip install -e .

# with development tools
pip install -e ".[dev]"
```

## Testing

```bash
PYTHONPATH=src python -m pytest -q
```

Expected result:

```text
1087 passed, 2 warnings
```

The two warnings come from the non-bool `and` operand deliberately shown in section 30 of `docs/en/examples.md` and `docs/zh_cn/examples.md`; this is expected behavior. Do not promote the warnings to errors.

## Static Checks

```bash
mypy
black --check .
```

`mypy` configuration lives in `pyproject.toml` under `[tool.mypy]` and checks `src/`. The `yaml` module override ignores missing stubs, so `types-PyYAML` is recommended but not mandatory for `mypy` to pass.

## Continuous Integration

`.github/workflows/ci.yml` runs `pytest`, `mypy`, and `black --check .` on Python 3.10, 3.11, 3.12, and 3.13 for pushes and pull requests. It also builds the distributions, runs `twine check`, and smoke tests the wheel.

## Formatting and Commits

- Python code uses Black with default settings, `line-length = 88`.
- Before committing, run `PYTHONPATH=src python -m pytest -q` locally at least once.
