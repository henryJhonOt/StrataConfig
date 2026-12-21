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

"""StrataConfig - **Facade pattern** over the parse + resolve pipeline.

:class:`StrataConfig` is a :class:`~collections.UserDict` subclass.
Mapping values are automatically wrapped as ``StrataConfig`` on write,
enabling attribute-style access (``cfg.optimizer.lr``) and chained
``safe_get`` calls.  Reads return the **live** node - no copy is made.

Usage::

    >>> cfg = StrataConfig.load("experiment.ac")
    >>> lr = cfg.optimizer.lr          # attribute-style
    >>> lr = cfg.safe_get("optimizer.lr")  # dot-path
    >>> cfg.safe_set("training.epochs", 100)
    >>> cfg.to_dict()                   # -> plain dict
    >>> cfg.dump("export.ac")
"""

import copy
from collections import UserDict
from collections.abc import Mapping, MutableMapping
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from typing_extensions import Literal

from strata_config.exceptions import StrataConfigError
from strata_config.overrides import parse_entries, split_override_path
from strata_config.parser import DEFAULT_MAX_INCLUDE_DEPTH
from strata_config.pipeline import Pipeline
from strata_config.serialize import dump_yaml
from strata_config.utils import _DELETE, deep_merge, split_keys


class StrataConfig(UserDict):
    """A resolved configuration, accessible via dot-path, attribute, or dict API.

    **Do not hot-update referenced fields** - all ``${}`` references are
    resolved once at load time.

    **Mapping values are automatically wrapped** as ``StrataConfig`` on
    write, so ``self.data`` never contains an unwrapped mapping.  Reads
    (:meth:`safe_get`, attribute access) hand back the live node - no
    copy is made; see :meth:`safe_get`.
    """

    @classmethod
    def load(
        cls,
        path: Union[str, Path],
        max_depth=None,
        *,
        includeoverrides: Optional[str] = None,
        preoverrides: Optional[str] = None,
        overrides: Optional[str] = None,
    ) -> "StrataConfig":
        """Parse an ``.ac`` file and return a fully-resolved :class:`StrataConfig`.

        Args:
            path: Path to the ``.ac`` file.
            max_depth: Maximum ``!include`` nesting depth (default:
                :data:`~strata_config.parser.DEFAULT_MAX_INCLUDE_DEPTH`).
            includeoverrides: Include-target replacements applied before
                any file is read.  Syntax is ``target::replacement`` or
                ``target::[file1, file2]``; ``__base__`` replaces the
                root base list.  Replacement paths are relative to the
                file containing the ``!include``.
            preoverrides: CLI-style overrides applied **before**
                resolution.  Values are read with the same source
                semantics as values written in the file, so ``${}``,
                ``$ENV{}``, ``!expr`` and quoting behave identically.
                Expressions that reference an overridden key are
                recomputed.
            overrides: CLI-style overrides applied **after** resolution,
                exactly like :meth:`apply_overrides`.  Values are final
                and never re-evaluated; derived values keep the result
                computed during ``load``.

        Returns:
            A fully-resolved configuration object.

        Raises:
            ConfigParseError: If the file or an override string has
                invalid syntax.
            ConfigIncludeError: If a ``!include`` target is missing or
                *max_depth* is exceeded.
            ConfigCircularRefError: If circular ``${}`` references are detected.
            ConfigKeyError: If a referenced key or env var is not found.
            ConfigExpressionError: If an expression fails to evaluate.

        Example::

            >>> cfg = StrataConfig.load(
            ...     "train.ac",
            ...     preoverrides="train.args.epochs=800",
            ...     overrides="lr_scheduler.args.T_max=750",
            ... )
        """
        depth = max_depth if max_depth is not None else DEFAULT_MAX_INCLUDE_DEPTH
        pipeline = Pipeline(max_include_depth=depth)
        data = pipeline.run(
            path,
            preoverrides=preoverrides,
            includeoverrides=includeoverrides,
        )
        cfg = cls(data)
        if overrides is not None:
            cfg.apply_overrides(overrides)
        return cfg

    # ------------------------------------------------------------------
    # Construction - write-time wrapping
    # ------------------------------------------------------------------

    def __init__(self, data: Any = None, **kwargs: Any) -> None:
        UserDict.__init__(self)
        if data is not None:
            # Every write path goes through ``_wrap`` so that
            # ``self.data`` never holds an unwrapped mapping.  ``Mapping``
            # (not ``dict``) is the acceptance test: a custom mapping is
            # as navigable as a built-in ``dict``.
            items = data.items() if isinstance(data, Mapping) else data
            for k, v in items:
                self.data[k] = self._wrap(v)
        for k, v in kwargs.items():
            self.data[k] = self._wrap(v)

    def __setitem__(self, key: Any, value: Any) -> None:
        self.data[key] = self._wrap(value)

    def update(self, *args: Any, **kwargs: Any) -> None:
        if args:
            other = args[0]
            if isinstance(other, StrataConfig):
                for k in other:
                    self.data[k] = other.data[k]
                for k, v in list(args)[1:]:
                    self.data[k] = self._wrap(v)
            elif isinstance(other, dict):
                for k, v in other.items():
                    self.data[k] = self._wrap(v)
            else:
                for k, v in other:
                    self.data[k] = self._wrap(v)
        for k, v in kwargs.items():
            self.data[k] = self._wrap(v)
        if len(args) > 1:
            self.update(*args[1:])

    # ------------------------------------------------------------------
    # Attribute-style access
    # ------------------------------------------------------------------

    def __getattr__(self, name: str) -> Any:
        """Allow ``cfg.key`` as a shorthand for ``cfg["key"]``.

        Only called when normal attribute lookup fails - methods like
        ``safe_get`` and ``load`` are never shadowed.
        """
        # Avoid shadowing private/special attributes.
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self.data:
            return self.data[name]
        raise AttributeError(
            "'{}' object has no attribute '{}'".format(type(self).__name__, name)
        )

    def __setattr__(self, name: str, value: Any) -> None:
        """Allow ``cfg.key = value`` as shorthand for ``cfg["key"] = value``.

        - Names starting with ``_`` -> set on the instance directly
          (internal attributes, NOT stored in ``self.data``).
        - ``data`` -> set the UserDict storage directly.
        - Existing class-level methods / properties -> raise
          :class:`AttributeError` (read-only).
        - Everything else -> delegate to ``self[name] = value``.
        """
        if name.startswith("_") or name == "data":
            super().__setattr__(name, value)
        elif callable(getattr(type(self), name, None)):
            raise AttributeError(
                "'{}' attribute '{}' is a reserved method and cannot "
                "be overwritten".format(type(self).__name__, name)
            )
        else:
            self[name] = value

    # ------------------------------------------------------------------
    # Equality - compare with plain dicts
    # ------------------------------------------------------------------

    def __eq__(self, other: Any) -> Any:
        """Allow ``StrataConfig == dict`` content comparison."""
        if isinstance(other, StrataConfig):
            return self.data == other.data
        if isinstance(other, dict):
            return self.data == other
        return NotImplemented

    def __ne__(self, other: Any) -> Any:
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    # ------------------------------------------------------------------
    # Deep copy
    # ------------------------------------------------------------------

    def __deepcopy__(self, memo: Dict[int, Any]) -> "StrataConfig":
        """Return a deep copy with independent storage."""
        cls = type(self)
        obj: StrataConfig = cls.__new__(cls)
        obj.data = copy.deepcopy(self.data, memo)
        return obj

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """Recursively convert to a plain ``dict`` tree.

        All nested :class:`StrataConfig` instances are unwrapped to
        plain ``dict``, and list elements are unwrapped recursively.

        Returns:
            A pure ``dict`` with no :class:`StrataConfig` values.
        """
        return self._unwrap(self.data)

    def dump(
        self,
        path: Union[str, Path],
        safe_mode: bool = True,
        **kwargs: Any,
    ) -> None:
        """Write the configuration to a file.

        Serialization runs **in memory first**, so a failure never leaves
        a half-written file on disk.

        Args:
            path: Output file path.
            safe_mode: If ``True`` (default), use :func:`yaml.safe_dump`.
                If ``False``, use :func:`yaml.dump`, which can write
                arbitrary Python objects using ``!!python/object`` tags
                (less secure, but it accepts opaque values that the safe
                dumper rejects).
            **kwargs: Forwarded to the YAML dump function.  Defaults
                injected: ``default_flow_style=False``,
                ``allow_unicode=True``.

        Raises:
            ConfigSerializeError: If ``safe_mode`` is ``True`` and the
                config holds values YAML cannot represent.  The message
                lists the offending key paths.
        """
        dump_yaml(self.to_dict(), path, safe_mode=safe_mode, **kwargs)

    # ------------------------------------------------------------------
    # Private: wrap / unwrap
    # ------------------------------------------------------------------

    @staticmethod
    def _wrap(value: Any) -> Any:
        """Recursively wrap mapping values as :class:`StrataConfig`.

        This is the **single** place where the storage invariant
        "``self.data`` never holds an unwrapped mapping" is enforced, so
        it runs on every write path.

        - :class:`StrataConfig` -> returned unchanged (already wrapped).
        - ``Mapping`` - ``dict``, ``OrderedDict``, ``defaultdict``,
          custom mapping classes - -> ``StrataConfig``.  ``__delete__``
          control fields are stripped here as a final safety net (the
          merge paths consume them before wrapping).
        - ``list`` / ``tuple`` -> a new container of the same kind with
          each element wrapped; namedtuples keep their type.
        - anything else (numbers, strings, sets, dataclasses, arbitrary
          classes, custom sequence containers) -> unchanged.  Such values
          are **opaque**: stored by reference, never rewritten.
        """
        if isinstance(value, StrataConfig):
            return value
        if isinstance(value, Mapping):
            cleaned = {k: v for k, v in value.items() if k != "__delete__"}
            return StrataConfig(cleaned)
        if isinstance(value, (list, tuple)):
            wrapped = [StrataConfig._wrap(v) for v in value]
            if isinstance(value, list):
                return wrapped
            return StrataConfig._rebuild_sequence(value, wrapped)
        return value

    @staticmethod
    def _rebuild_sequence(original: Any, items: List[Any]) -> Any:
        """Rebuild a tuple-like *original* around *items*.

        Plain ``tuple`` and namedtuples are rebuilt with their original
        type.  Any other tuple subclass is returned unchanged, because
        there is no general way to reconstruct one.
        """
        if isinstance(original, tuple):
            if hasattr(original, "_fields"):
                return type(original)(*items)
            if type(original) is tuple:
                return tuple(items)
        return original

    @staticmethod
    def _unwrap(data: Mapping) -> Dict[str, Any]:
        """Recursively convert a mapping tree to plain ``dict``.

        Accepts any ``Mapping`` - including :class:`StrataConfig` itself,
        whose ``.items()`` is enough.
        """
        return {key: StrataConfig._unwrap_value(val) for key, val in data.items()}

    @staticmethod
    def _unwrap_value(val: Any) -> Any:
        """Recursively convert a single value to its plain counterpart."""
        if isinstance(val, Mapping):
            return StrataConfig._unwrap(val)
        if isinstance(val, (list, tuple)):
            unwrapped = [StrataConfig._unwrap_value(v) for v in val]
            if isinstance(val, list):
                return unwrapped
            return StrataConfig._rebuild_sequence(val, unwrapped)
        return val

    # ------------------------------------------------------------------
    # Dot-path access
    # ------------------------------------------------------------------

    def safe_get(
        self,
        keys: Union[str, List[str]],
        default: Any = None,
    ) -> Any:
        """Access a nested value by dot-separated string or list of keys.

        Args:
            keys: ``"optimizer.lr"`` or ``["optimizer", "lr"]``.
            default: Value returned when the key path is missing
                (default ``None``).

        Returns:
            The resolved value.

        Note:
            **The returned node is live, not a copy.**  Mapping values
            come back as the very :class:`StrataConfig` held in the tree,
            so writes through the returned object propagate back into
            this config::

                sub = cfg.safe_get("optimizer")
                sub.safe_set("lr", 0.5)      # cfg.optimizer.lr == 0.5

            This matches attribute access (``cfg.optimizer``) and keeps
            every read O(1) - no per-call copy.  When an independent
            snapshot is needed, ask for one explicitly with
            :meth:`to_dict` or :func:`copy.deepcopy`::

                snap = copy.deepcopy(cfg.safe_get("optimizer"))

            "Safe" refers to *missing keys*: like :meth:`dict.get`, a
            missing path yields *default* instead of raising.
        """
        parts = split_keys(keys)
        cursor: Any = self.data
        for part in parts:
            if isinstance(cursor, Mapping) and (part in cursor):
                cursor = cursor[part]
            else:
                return default
        if isinstance(cursor, StrataConfig):
            return cursor
        if isinstance(cursor, Mapping):
            # Defensive: a mapping that reached storage unwrapped, e.g.
            # assigned straight through ``cfg.data``.  Rare, so the O(n)
            # normalisation cost is only paid on that path.
            return StrataConfig(cursor)
        return cursor

    def safe_set(
        self,
        keys: Union[str, List[str]],
        value: Any,
        mode: Literal["override", "default"] = "override",
    ) -> None:
        """Set a nested value, creating intermediate dicts as needed.

        Args:
            keys: Dot-separated path or list of segments.
            value: The value to set.  Dict values are automatically
                wrapped as :class:`StrataConfig`.
            mode: ``"override"`` (default) - always overwrite.
                ``"default"`` - only set if the key path does not already
                exist.
        """
        parts = split_keys(keys)
        if mode == "default":
            self._merge_default(parts, value)
        else:
            self._merge_override(parts, value)

    def safe_delete(
        self,
        keys: Union[str, List[str]],
    ) -> None:
        """Delete a nested key.  No-op if the key path does not exist.

        Args:
            keys: Dot-separated path or list of segments.
        """
        parts = split_keys(keys)
        cursor: Any = self.data
        for part in parts[:-1]:
            if isinstance(cursor, Mapping) and (part in cursor):
                cursor = cursor[part]
            else:
                return
        if isinstance(cursor, MutableMapping):
            cursor.pop(parts[-1], None)

    def apply_overrides(self, overrides: str) -> "StrataConfig":
        """Apply CLI-style ``key=value`` overrides to the resolved config.

        Values are final: they are parsed as YAML and written as-is.
        References and expressions are **not** re-evaluated, because
        resolution already happened.  To affect derived values, use
        ``StrataConfig.load(..., preoverrides=...)`` instead.

        Args:
            overrides: Space-separated ``key.path=value`` pairs.  Values
                with spaces or special chars must be single-quoted.
                Dict / list values are parsed as YAML
                (e.g. ``"key='{a: 1}'"``).

        Returns:
            ``self``, for chaining.

        Raises:
            ConfigParseError: If an entry is not in ``key=value``
                format, a path segment is invalid, or a value cannot be
                parsed.
        """
        try:
            entries = parse_entries(overrides, source=False)
            for path, value in entries:
                self.safe_set(split_override_path(path), value, mode="override")
        except StrataConfigError as exc:
            raise exc.with_context("", origin=overrides, stage="override") from exc
        return self

    # ------------------------------------------------------------------
    # Private merge helpers
    # ------------------------------------------------------------------

    def _merge_default(self, keys: List[str], value: Any) -> None:
        cursor: Any = self.data
        for part in keys[:-1]:
            if (part not in cursor) or (not isinstance(cursor.get(part), Mapping)):
                cursor[part] = StrataConfig()
            cursor = cursor[part]
        last = keys[-1]
        if last not in cursor:
            cursor[last] = self._wrap(value)

    def _merge_override(self, keys: List[str], value: Any) -> None:
        cursor: Any = self.data
        for part in keys[:-1]:
            if (part not in cursor) or (not isinstance(cursor.get(part), Mapping)):
                cursor[part] = StrataConfig()
            cursor = cursor[part]
        last = keys[-1]
        if last in cursor:
            merged = deep_merge(cursor[last], value)
            if merged is _DELETE:
                del cursor[last]
            else:
                cursor[last] = self._wrap(merged)
        else:
            # Key does not exist yet.  A pure ``__delete__`` is a no-op;
            # ``__delete__`` plus fields writes the fields.
            if isinstance(value, Mapping) and (value.get("__delete__") is True):
                remaining = {k: v for k, v in value.items() if k != "__delete__"}
                if not remaining:
                    return
                value = remaining
            cursor[last] = self._wrap(value)
