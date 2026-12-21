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

# Versioning

Strata uses the version format:

```text
v{MAJOR}.{MINOR}.{PATCH}+{META}
```

## Fields

| Field | Required | Meaning |
|-------|----------|---------|
| `v` | yes (display / git tag) | Version marker used in tags and release names. Python package metadata omits it. |
| `MAJOR` | yes | Incremented for incompatible API or semantic changes. |
| `MINOR` | yes | Incremented for backward-compatible features. |
| `PATCH` | yes | Incremented for backward-compatible bug fixes. |
| `+META` | optional | Build metadata, for example a date, commit, or local suffix. It is informational and does not affect version precedence. |

All numeric fields are non-negative integers. `META` consists of
dot-separated identifiers using only ASCII letters, digits, and hyphens.

## Examples

- `v0.0.1` - the current initial release.
- `v1.0.0` - first stable release.
- `v1.2.3` - a compatible fix after a minor feature release.
- `v1.2.3+20261219` - a build tagged with a release date.
- `v1.2.3+local.1` - a local build with a dot-separated metadata suffix.

## Project Locations

- `pyproject.toml` stores the PEP 440 form without the leading `v`, for example
  `version = "0.0.1"`. Build metadata maps to the PEP 440 local version
  separator, for example `1.2.3+20261219`.
- `src/strata_config/__init__.py` exposes `__version__` by reading the installed
  package metadata through `importlib.metadata`, so `pyproject.toml` remains the
  single source of truth. When package metadata is unavailable (for example,
  running directly from source), `__version__` falls back to `0.0.0+unknown`.
- `CHANGELOG` records user-visible changes by version.
- Git release tags use the full format, for example `v0.0.1`.
