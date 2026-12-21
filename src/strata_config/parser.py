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

""".ac file parser (Pipeline Stage 1) - **Builder pattern**.

:class:`AcParser` progressively builds a configuration dict from ``.ac``
files, handling:

- ``!include`` tags for per-key and bulk (``__base__``) inclusion.
- **Deep merge** on duplicate keys (explicit > included).
- ``__XXX__`` macro stripping (private to each file).
- Duplicate file skip and configurable max include depth.

Usage::

    >>> parser = AcParser(max_depth=6)
    >>> raw = parser.parse("/path/to/config.ac")
"""

import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

import yaml

from strata_config.exceptions import (
    ConfigIncludeError,
    ConfigParseError,
    ConfigWarning,
)
from strata_config.include_overrides import IncludeOverrides
from strata_config.scalar import (
    TAG_EXPR,
    TAG_IF,
    TAG_TEXT,
    make_scalar,
)
from strata_config.tokens import validate_key
from strata_config.utils import (
    _DELETE,
    _resolve_include_path,
    _strip_delete_keys,
    _strip_macros,
    deep_merge,
)

# ---------------------------------------------------------------------------
# Default max include depth
# ---------------------------------------------------------------------------
DEFAULT_MAX_INCLUDE_DEPTH: int = 6


# ===================================================================
# PyYAML Loader (internal - carries parser state to tag constructors)
# ===================================================================


class _AcLoader(yaml.SafeLoader):
    """Custom YAML loader that holds a back-reference to :class:`AcParser`.

    This is an implementation detail.  PyYAML constructors receive only
    the loader; by storing the parser here, constructors can access
    shared state (``_include_stack``, ``_max_depth``, etc.).
    """

    def __init__(self, stream: Any, parser: "AcParser") -> None:
        super(_AcLoader, self).__init__(stream)
        self._parser = parser
        # The first mapping constructed in this loader is the document
        # root; used to intercept a root ``__base__`` override early.
        self._root_mapping_seen = False


# -------------------------------------------------------------------
# PyYAML constructors (module-level - required by PyYAML's API)
# -------------------------------------------------------------------


def _construct_str(loader: yaml.Loader, node: yaml.nodes.ScalarNode) -> Any:
    """Construct a string scalar, keeping the **style** it was written in.

    PyYAML discards the style (``'x'``, ``"x"``, ``|`` and ``x`` all become
    a bare ``str``), but the value layer needs it: quoting is what vetoes
    the expression channel, so ``"${a}/${b}"`` is a path while
    ``${a}/${b}`` is a division.  The wrapper is stripped again during
    resolution, so a loaded config holds ordinary strings.
    """
    return make_scalar(node.value, node.style)


def _make_tag_constructor(tag: str) -> Any:
    """Build a constructor for ``!expr`` / ``!text``.

    Both tags only make sense on scalars, and both force the value down a
    channel regardless of quoting - a tag outranks a quote.
    """

    def _constructor(loader: yaml.Loader, node: yaml.nodes.Node) -> Any:
        if not isinstance(node, yaml.nodes.ScalarNode):
            raise ConfigParseError(
                "{} applies to a scalar value, got {}.".format(
                    tag, type(node).__name__.replace("Node", "").lower()
                )
            )
        return make_scalar(node.value, node.style, tag)

    return _constructor


class _ScalarTextLoader(yaml.SafeLoader):
    """Loader for the *text* of a default value (``${key:-default}``).

    A default is a **value**, not a raw string: ``${nope:-5}`` must give the
    integer 5 and ``${nope:-0.0}`` the float 0.0.  Type information lives in
    the YAML layer, so the default's text is parsed the same way a scalar
    of the document itself is - same loader rules, same style preservation
    (``${nope:-"1 + 2"}`` stays text, exactly as ``"1 + 2"`` would).
    """


_ScalarTextLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_SCALAR_TAG, _construct_str
)
_ScalarTextLoader.add_constructor(TAG_IF, _make_tag_constructor(TAG_IF))


def parse_scalar_text(text: str) -> Any:
    """Parse the text of a default value into a value.

    Args:
        text: The characters between ``:-`` and the closing brace.

    Returns:
        The value YAML reads from *text*: ``"5"`` -> ``5`` (int), ``"0.0"``
        -> ``0.0`` (float), ``"hello"`` -> ``"hello"``, ``"${a} * 2"`` ->
        that text (which the value layer may then read as an expression).
        An empty default (``${key:-}``) is YAML's null.

    Raises:
        ConfigParseError: If *text* is not a valid YAML scalar/collection.
    """
    try:
        return yaml.load(text, Loader=_ScalarTextLoader)
    except yaml.YAMLError as exc:
        raise ConfigParseError(
            "Default value {!r} is not valid YAML: {}".format(text, exc)
        )


def _construct_mapping(
    loader: yaml.Loader,
    node: yaml.nodes.MappingNode,
    deep: bool = False,
) -> Dict[str, Any]:
    """Construct a mapping with **recursive merge** on duplicate keys.

    When a key appears twice (e.g. ``!include``-ed content followed by
    an explicit override), the later value is **recursively merged** into
    the earlier one via :func:`~strata_config.utils.deep_merge` - fields not
    present in the later value are preserved.  A ``__delete__: true``
    control field removes the whole key.  This matches the behaviour of
    :meth:`~strata_config.config.StrataConfig.safe_set`.
    """
    mapping: Dict[str, Any] = {}
    parser = getattr(loader, "_parser", None)
    is_root = False
    if parser is not None:
        if not getattr(loader, "_root_mapping_seen", False):
            setattr(loader, "_root_mapping_seen", True)
            is_root = True

    for key_node, value_node in node.value:
        try:
            key = validate_key(loader.construct_object(key_node, deep=deep))
        except ConfigParseError as exc:
            mark = key_node.start_mark
            file_name = getattr(loader, "name", None)
            where = "line {}, column {}".format(mark.line + 1, mark.column + 1)
            if file_name:
                where += " in '{}'".format(file_name)
            raise exc.with_context(
                "at {}".format(where),
                stage="key",
                source_text=str(key_node.value),
            ) from exc

        base_override = None
        if (
            (is_root)
            and (parser is not None)
            and (getattr(parser, "_depth", -1) == 0)
            and (isinstance(key_node, yaml.nodes.ScalarNode))
            and (key_node.value == "__base__")
        ):
            base_override = parser._include_overrides.match_base(parser._current_dir)

        if base_override is not None:
            if parser is None:
                raise ConfigParseError(
                    "Internal error: include override without a parser."
                )
            # Do not construct the original ``__base__`` value nodes: the
            # override must avoid reading the files it replaces.
            value = [
                _read_included_file(parser, replacement_path)
                for replacement_path in base_override
            ]
        else:
            value = loader.construct_object(value_node, deep=deep)
        if key in mapping:
            merged = deep_merge(mapping[key], value)
            if merged is _DELETE:
                del mapping[key]
            else:
                mapping[key] = merged
        else:
            mapping[key] = value
    return mapping


class _SourceValueLoader(_ScalarTextLoader):
    """Loader for override values - the *source* semantics of an ``.ac`` value.

    Unlike :class:`_ScalarTextLoader` (used for ``${key:-default}``), this
    loader also understands ``!expr`` / ``!text`` and validates mapping
    keys through :func:`_construct_mapping`, because its input is text the
    user could have written directly in the configuration file.
    ``!include`` is deliberately absent: including a file is a structural
    feature, not a value.
    """


_SourceValueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)
_SourceValueLoader.add_constructor(TAG_EXPR, _make_tag_constructor(TAG_EXPR))
_SourceValueLoader.add_constructor(TAG_TEXT, _make_tag_constructor(TAG_TEXT))
_SourceValueLoader.add_constructor(TAG_IF, _make_tag_constructor(TAG_IF))


def parse_source_value(text: str) -> Any:
    """Parse an override's value as if it were written in an ``.ac`` file.

    The result keeps the scalar's style (quoted vs plain) and any
    ``!expr`` / ``!text`` tag, so the resolver classifies it exactly as
    it would a value coming from the file.

    Args:
        text: The characters after ``key=`` in an override string.

    Returns:
        The parsed value: numbers and booleans as Python scalars,
        quoted/plain strings as :class:`~strata_config.scalar.ScalarStr`,
        collections as ``list`` / ``dict``.

    Raises:
        ConfigParseError: If *text* is not valid YAML or uses an
            unsupported tag such as ``!include``.
    """
    try:
        return yaml.load(text, Loader=_SourceValueLoader)
    except yaml.YAMLError as exc:
        raise ConfigParseError(
            "Override value {!r} is not valid YAML: {}".format(text, exc)
        )


def _include_constructor(
    loader: _AcLoader,
    node: yaml.nodes.Node,
) -> Any:
    """Handle ``!include`` tags.

    Two forms::

        key: !include <path>
        key: !include [<path>, <dotted.sub.path>]   # extract a sub-tree

    Delegates to :meth:`AcParser._parse_file` via the loader's
    back-reference, then optionally extracts a dotted sub-path.
    """
    if isinstance(node, yaml.nodes.SequenceNode):
        items: List[Any] = loader.construct_sequence(node, deep=True)
        if not items:
            raise ConfigIncludeError("!include sequence must contain a path.")
        raw_path = items[0]
        sub_path = items[1] if len(items) > 1 else None
    elif isinstance(node, yaml.nodes.ScalarNode):
        # Use the raw scalar value directly - never re-construct the node,
        # which would re-invoke this ``!include`` constructor (recursion).
        raw_path = node.value
        sub_path = None
    else:
        raise ConfigIncludeError(
            "!include requires a scalar or sequence, got {!r}".format(
                type(node).__name__
            )
        )

    if not isinstance(raw_path, str):
        raise ConfigIncludeError(
            "!include path must be a string, got {!r}".format(raw_path)
        )

    parser: "AcParser" = loader._parser
    override = parser._include_overrides.match_file(raw_path, parser._current_dir)

    if isinstance(override, list):
        if sub_path is not None:
            raise ConfigParseError(
                "!include {!r}: a list include override cannot be combined "
                "with a sub-path ({!r}).".format(str(raw_path), str(sub_path)),
                stage="include",
            )
        merged: Any = {}
        for replacement_path in override:
            part = _read_included_file(parser, replacement_path)
            merged = deep_merge(merged, part)
            if merged is _DELETE:
                merged = {}
        return merged

    if isinstance(override, Path):
        resolved = override
    else:
        resolved = _resolve_include_path(raw_path, parser._current_dir)
        if not resolved.is_file():
            chain = " -> ".join(parser._include_chain)
            raise ConfigIncludeError(
                "!include target not found: {} (resolved to {}; from '{}'; "
                "include chain: {})".format(
                    raw_path,
                    resolved,
                    parser._current_dir,
                    chain,
                ),
                stage="include",
            )

    data: Any = _read_included_file(parser, resolved)

    if sub_path is not None:
        data = _extract_sub_path(data, sub_path, raw_path, resolved)
    return data


def _read_included_file(
    parser: "AcParser",
    path: Path,
    depth: Optional[int] = None,
) -> Any:
    """Parse one included file, preserving the existing error wrapping."""
    child_depth = (parser._depth + 1) if depth is None else depth
    try:
        return parser._parse_file(path, _depth=child_depth)
    except ConfigParseError:
        raise
    except ConfigIncludeError:
        raise
    except Exception as exc:
        raise ConfigParseError(
            "Error parsing !include target '{}': {}".format(path, exc)
        )


def _extract_sub_path(
    data: Any,
    sub_path: str,
    raw_path: str,
    resolved: Path,
) -> Any:
    """Return the sub-tree of *data* addressed by the dotted *sub_path*."""
    cursor: Any = data
    for part in sub_path.split("."):
        if isinstance(cursor, dict) and (part in cursor):
            cursor = cursor[part]
        else:
            available = ""
            if isinstance(cursor, dict):
                keys = sorted(cursor.keys())[:10]
                available = "; available keys: {}".format(", ".join(keys))
            raise ConfigIncludeError(
                "!include sub-path '{}' not found in '{}' "
                "(resolved to {}){}".format(sub_path, raw_path, resolved, available),
                stage="include",
            )
    return cursor


# Register constructors on the loader class.
_AcLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)
_AcLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_SCALAR_TAG, _construct_str)
_AcLoader.add_constructor("!include", _include_constructor)
_AcLoader.add_constructor(TAG_EXPR, _make_tag_constructor(TAG_EXPR))
_AcLoader.add_constructor(TAG_TEXT, _make_tag_constructor(TAG_TEXT))
_AcLoader.add_constructor(TAG_IF, _make_tag_constructor(TAG_IF))


# ===================================================================
# Parser (Builder)
# ===================================================================


class AcParser(object):
    """Parse ``.ac`` files into raw (unresolved) dicts - **Builder pattern**.

    Each call to :meth:`parse` runs through a fixed sequence of build
    steps: read -> YAML parse -> ``__base__`` merge -> macro strip.

    Parameters
    ----------
    max_depth : int
        Maximum ``!include`` nesting depth (default 6).
    """

    def __init__(self, max_depth: int = DEFAULT_MAX_INCLUDE_DEPTH) -> None:
        # Current !include chain - used to detect circular includes and
        # to show the path in diagnostics.
        self._include_stack: Set[str] = set()
        self._include_chain: List[str] = []
        self._max_depth: int = max_depth
        # Mutable per-file state (set before each parse).
        self._current_dir: Path = Path()
        self._depth: int = 0
        # Fresh per parse; see :meth:`parse`.
        self._include_overrides: IncludeOverrides = IncludeOverrides.from_raw(None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse(
        self,
        path: Union[str, Path],
        include_overrides: Optional[IncludeOverrides] = None,
    ) -> Dict[str, Any]:
        """Parse *path* and return the raw (unresolved) configuration dict.

        Args:
            path: Path to the ``.ac`` file.
            include_overrides: Optional include-target replacement map.
                Reused for this parse only; a fresh object should be
                passed for each call if ``unused`` warnings are wanted.

        Returns:
            Parsed-but-unresolved configuration dict with all ``__XXX__``
            macro keys stripped.

        Raises:
            ConfigParseError: If the file cannot be read or contains
                invalid YAML.
            ConfigIncludeError: If a ``!include`` target cannot be found
                or max depth is exceeded.
        """
        path = Path(path)
        self._include_stack = set()
        self._include_chain = []
        self._depth = 0
        self._include_overrides = (
            include_overrides
            if include_overrides is not None
            else IncludeOverrides.from_raw(None)
        )
        active = self._include_overrides
        try:
            result = self._parse_file(path)
        finally:
            self._include_overrides = IncludeOverrides.from_raw(None)
        for target in active.unused():
            warning = ConfigWarning(
                "include override target {!r} matched no !include or root "
                "__base__.".format(target),
                stage="include",
                source_text=target,
                expected="a matched include target",
                actual="unused",
                hint="check the target spelling or remove the entry",
            )
            warnings.warn(warning, stacklevel=2)
        return result

    def _parse_file(self, path: Union[str, Path], _depth: int = 0) -> Dict[str, Any]:
        """Parse a single ``.ac`` file (recursive core).

        Build steps:

        1. Resolve the path; detect circular includes (a file already in
           the current include chain).
        2. YAML-parse (``!include`` tags resolved inline via PyYAML).
        3. If ``__base__`` is present, merge its entries into the dict.
        4. Strip all ``__XXX__`` macro keys.
        5. Return the clean dict.

        A file may be included from multiple *non-nested* positions (each
        expands fully); only a true cycle within the current chain raises
        :class:`ConfigIncludeError`.
        """
        path = Path(path).resolve()

        if _depth > self._max_depth:
            raise ConfigIncludeError(
                "Maximum include depth ({}) exceeded at '{}' (chain: {}).".format(
                    self._max_depth,
                    path,
                    " -> ".join(self._include_chain),
                ),
                stage="include",
            )

        key: str = str(path)
        if key in self._include_stack:
            raise ConfigIncludeError(
                "Circular !include detected at '{}' (chain: {}).".format(
                    path, " -> ".join(self._include_chain + [key])
                ),
                stage="include",
            )
        self._include_stack.add(key)
        self._include_chain.append(key)
        try:
            return self._parse_file_body(path, _depth)
        finally:
            self._include_stack.discard(key)
            self._include_chain.pop()

    def _parse_file_body(self, path: Path, _depth: int) -> Dict[str, Any]:
        """Core body of :meth:`_parse_file` (read + YAML + merge)."""
        # ---- read ----
        try:
            raw_content: str = path.read_text()
        except IOError as exc:
            raise ConfigParseError(
                "Cannot read file '{}': {}".format(path, exc),
                stage="file",
            )

        if not raw_content.strip():
            return {}

        # ---- YAML parse ----
        prev_dir = self._current_dir
        prev_depth = self._depth
        self._current_dir = path.parent
        self._depth = _depth

        try:
            loader = _AcLoader(raw_content, self)
            loader.name = str(path)
            raw: Any = loader.get_single_data()
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            where = ""
            if mark is not None:
                where = " at line {}, column {}".format(mark.line + 1, mark.column + 1)
            problem = getattr(exc, "problem", "") or ""
            hint = ""
            if "could not determine a constructor for the tag" in (problem + str(exc)):
                hint = (
                    " Known tags: !include, !expr, !text, !if."
                    " YAML's string tag is '!!str'."
                )
            raise ConfigParseError(
                "YAML parse error in '{}'{}: {}{}".format(path, where, exc, hint),
                stage="yaml",
            )
        finally:
            self._current_dir = prev_dir
            self._depth = prev_depth

        if raw is None:
            return {}
        if not isinstance(raw, dict):
            raise ConfigParseError(
                "Top-level value in '{}' must be a mapping (dict), got {}".format(
                    path, type(raw).__name__
                )
            )

        # ---- process __base__ ----
        base_override = None
        if (_depth == 0) and ("__base__" in raw):
            base_override = self._include_overrides.match_base(path.parent)

        if base_override is not None:
            raw.pop("__base__", None)
            merged_base: Dict[str, Any] = {}
            for replacement_path in base_override:
                entry = _read_included_file(self, replacement_path, _depth + 1)
                if isinstance(entry, dict):
                    merged_base = deep_merge(merged_base, entry)
                    if merged_base is _DELETE:
                        merged_base = {}
            merged_base = deep_merge(merged_base, raw)
            raw = merged_base
        else:
            base_list: Any = raw.pop("__base__", None)
            if base_list is not None:
                if not isinstance(base_list, list):
                    raise ConfigParseError(
                        "__base__ must be a list of !include entries, got {}".format(
                            type(base_list).__name__
                        )
                    )
                merged_base = {}
                for entry in base_list:
                    if isinstance(entry, dict):
                        merged_base = deep_merge(merged_base, entry)
                        if merged_base is _DELETE:
                            merged_base = {}
                merged_base = deep_merge(merged_base, raw)
                raw = merged_base

        # ---- strip __XXX__ macros + leftover __delete__ fields ----
        raw = _strip_macros(raw)
        return _strip_delete_keys(raw)
