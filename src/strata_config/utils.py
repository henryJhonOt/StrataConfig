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

"""Internal utilities - path helpers, type checks.

These are pure functions used across modules.  **None of these are exposed**
on :class:`StrataConfig`; they are implementation details.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Dict, List, Union

# Sentinel returned by :func:`deep_merge` when a merged node should be
# removed entirely (e.g. ``key: {__delete__: true}`` with nothing else).
_DELETE = object()


def split_keys(keys: Any) -> List[str]:
    """Normalise *keys* into a list of strings.

    ``"a.b.c"`` -> ``["a", "b", "c"]``.
    ``["a", "b"]`` is returned as-is.

    Args:
        keys: A dot-separated string or a list of key segments.

    Returns:
        List of string key segments.

    Raises:
        TypeError: If *keys* is neither ``str`` nor ``List[str]``.
    """
    if isinstance(keys, str):
        return keys.split(".")
    if isinstance(keys, list):
        return list(keys)
    raise TypeError("keys must be str or List[str], got {}".format(type(keys).__name__))


def deep_merge(base: Any, override: Any) -> Any:
    """Recursively merge *override* into *base*, returning a new object.

    The input containers are never mutated.

    Rules
    -----
    - ``override`` is a mapping (any ``collections.abc.Mapping`` - this
      is the same criterion :meth:`StrataConfig._wrap` uses) -> merge.  If
      it contains ``__delete__: true``, the ``base`` node is cleared
      first, then the remaining ``override`` fields are merged in.  If
      nothing remains, ``_DELETE`` is returned so the caller can drop the
      whole key.  A non-mapping ``base`` (e.g. a scalar) is treated as
      empty.
    - ``override`` is not a mapping (lists, scalars, type mismatches) ->
      ``override`` replaces ``base`` entirely (lists are never merged
      element-wise).
    - ``__delete__`` control fields never appear in the result.
    """
    if isinstance(override, Mapping):
        result: Dict[str, Any] = {}
        # ``__delete__: true`` -> clear the base node before merging.
        if override.get("__delete__") is True:
            base = {}
        if isinstance(base, Mapping):
            for key, val in base.items():
                if key == "__delete__":
                    continue
                result[key] = val
        for key, val in override.items():
            if key == "__delete__":
                continue
            if key in result:
                merged = deep_merge(result[key], val)
                if merged is _DELETE:
                    del result[key]
                else:
                    result[key] = merged
            else:
                result[key] = val
        # A pure ``__delete__`` (or a delete that left nothing behind)
        # removes the entire key.
        if (not result) and (override.get("__delete__") is True):
            return _DELETE
        return result
    # override is not a mapping -> whole-node replacement.
    return override


def _strip_delete_keys(data: Any) -> Any:
    """Recursively remove ``__delete__`` control fields that were not
    consumed during a merge (e.g. in files without a ``__base__``)."""
    if isinstance(data, dict):
        return {k: _strip_delete_keys(v) for k, v in data.items() if k != "__delete__"}
    if isinstance(data, list):
        return [_strip_delete_keys(v) for v in data]
    return data


def _resolve_include_path(raw_path: str, current_file_dir: Union[str, Path]) -> Path:
    """Resolve an ``!include`` path.

    Args:
        raw_path: The path from the ``!include`` tag (always a string
            from the YAML constructor).
        current_file_dir: Directory of the file containing the tag.

    Returns:
        Resolved absolute ``Path``.  ``./``-prefixed and bare paths are
        resolved relative to *current_file_dir*; only absolute paths
        (``/``-prefixed) are used as-is.
    """
    resolved: Path = Path(raw_path)
    if resolved.is_absolute():
        return resolved
    return (Path(current_file_dir) / resolved).resolve()


def _strip_macros(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return a shallow copy of *data* with ``__XXX__`` macro keys removed.

    Does **not** recurse into nested dicts - macros are only meaningful
    at the top level of each ``.ac`` file.

    Args:
        data: The top-level dict from a single ``.ac`` file.

    Returns:
        A new dict with all ``__XXX__`` keys removed.
    """
    from strata_config.tokens import is_macro_key

    return {k: v for k, v in data.items() if not is_macro_key(k)}
