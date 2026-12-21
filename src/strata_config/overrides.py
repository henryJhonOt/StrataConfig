# -*- coding: utf-8 -*-
# Copyright 2026 HenryJhon
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Override-string parsing and staged application.

An override string is the CLI form::

    "train.args.epochs=800  optimizer='{type: SGD}'"

The same string can be applied at two different stages:

- **pre-resolve** (``preoverrides``): values are parsed with *source*
  semantics (:func:`~strata_config.parser.parse_source_value`) and merged
  into the raw tree, so references and expressions see the new value.
- **post-resolve** (``overrides`` / ``apply_overrides``): values are
  parsed as final YAML values and written after resolution, so derived
  values are **not** recomputed.

Both stages share the same path validation and merge rules
(``safe_set(mode="override")``).
"""

import shlex
from collections.abc import Mapping
from typing import Any, Dict, List, Tuple

import yaml

from strata_config.exceptions import ConfigParseError
from strata_config.parser import parse_source_value
from strata_config.tokens import is_macro_key, validate_key
from strata_config.utils import _DELETE, deep_merge, split_keys


def split_override_path(path: str) -> List[str]:
    """Split and validate one override key path.

    Args:
        path: Dot-separated path, e.g. ``"train.args.epochs"``.

    Returns:
        The path segments.

    Raises:
        ConfigParseError: If a segment is empty, is a ``__XXX__`` macro
            name, or fails :func:`~strata_config.tokens.validate_key`
            (non-string, pure number, or containing an atom marker).
    """
    parts = split_keys(path)
    if (not parts) or any(part == "" for part in parts):
        raise ConfigParseError(
            "Invalid override path {!r}: empty segment.".format(path)
        )
    for part in parts:
        if is_macro_key(part):
            raise ConfigParseError(
                "Invalid override path {!r}: '{}' is a macro name; "
                "macros are not config data.".format(path, part)
            )
        validate_key(part)
    return parts


def parse_entries(raw: str, source: bool) -> List[Tuple[str, Any]]:
    """Parse an override string into ``(path, value)`` pairs.

    Args:
        raw: Space-separated ``key=value`` pairs; quote values that
            contain spaces.
        source: ``True`` for the pre-resolve stage (values are read as
            file source text, so ``${}`` / ``!expr`` / quoting work),
            ``False`` for the post-resolve stage (values are final YAML
            values).

    Returns:
        One ``(path, value)`` pair per entry, in input order.

    Raises:
        ConfigParseError: If a token is not ``key=value``, the path is
            invalid, or a source value is not valid YAML.
    """
    entries: List[Tuple[str, Any]] = []
    for token in shlex.split(raw):
        key, separator, value = token.partition("=")
        if (not separator) or (not value):
            raise ConfigParseError(
                "Invalid override {!r}: expected key=value.".format(token)
            )
        path = key.strip()
        if not path:
            raise ConfigParseError(
                "Invalid override {!r}: the key is empty.".format(token)
            )
        entries.append((path, _parse_value(value, source)))
    return entries


def apply_to_raw(raw: Dict[str, Any], overrides: str) -> Dict[str, Any]:
    """Merge *overrides* into a raw (unresolved) tree.

    The input dict is not mutated; a new tree is returned with only the
    nodes along each overridden path replaced.

    Args:
        raw: The parser's output, before resolution.
        overrides: The override string.

    Returns:
        The merged raw tree.
    """
    result: Dict[str, Any] = raw
    for path, value in parse_entries(overrides, source=True):
        result = _set_path(result, split_override_path(path), value)
    return result


def _parse_value(text: str, source: bool) -> Any:
    if source:
        return parse_source_value(text)
    stripped = text.strip()
    try:
        return yaml.safe_load(stripped)
    except yaml.YAMLError:
        return stripped


def _set_path(data: Dict[str, Any], parts: List[str], value: Any) -> Dict[str, Any]:
    """Return a copy of *data* with ``parts`` set to *value*.

    Mirrors :meth:`StrataConfig.safe_set(mode="override")`: mappings are
    merged recursively, lists and scalars replace, and ``__delete__``
    removes the key.  The input is never mutated.
    """
    result: Dict[str, Any] = dict(data)
    cursor: Dict[str, Any] = result
    for part in parts[:-1]:
        child = cursor.get(part)
        if isinstance(child, Mapping):
            child = dict(child)
        else:
            child = {}
        cursor[part] = child
        cursor = child

    last = parts[-1]
    if last in cursor:
        merged = deep_merge(cursor[last], value)
        if merged is _DELETE:
            del cursor[last]
        else:
            cursor[last] = merged
    else:
        if isinstance(value, Mapping) and (value.get("__delete__") is True):
            remaining = {k: v for k, v in value.items() if k != "__delete__"}
            if not remaining:
                return result
            value = remaining
        cursor[last] = value
    return result
