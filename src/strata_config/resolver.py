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

"""The resolution stage - **Visitor pattern**.

:class:`Resolver` walks the raw tree built by the parser and produces a
plain tree of Python values.  Three things make this more than a ``for``
loop:

**Scopes.**  A single-segment path (``${lr}``) is looked up in the
enclosing mapping first, then outward, so an inner key shadows an outer
one of the same name.  A dotted path (``${optimizer.lr}``) is always
resolved from the root.

**Cycles.**  Every node carries a state: ``pending`` -> ``busy`` ->
``done``.  Meeting a ``busy`` node means the reference points back into
the value currently being computed, which is a
:class:`~strata_config.exceptions.ConfigCircularRefError` - not a crash and
not an infinite loop.  Forward references (``a: ${b}`` before ``b`` is
defined) are fine, because ``pending`` nodes are simply computed on
demand.

**Atoms.**  Values enter expressions as *values*, substituted into the
AST's leaves by :func:`strata_config.calculator.evaluate`.  They are never
re-lexed, so a reference to the string ``"* 2"`` cannot change the shape
of the expression it appears in.

The environment is snapshotted **once** per load, so two references to
``$ENV{HOME}`` cannot observably disagree.
"""

import difflib
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from strata_config.atoms import (
    Atom,
    KIND_CONFIG,
    KIND_ENV,
    KIND_LITERAL,
    PathSegment,
    format_path,
)
from strata_config.exceptions import (
    StrataConfigError,
    ConfigCircularRefError,
    ConfigKeyError,
)
from strata_config.parser import parse_scalar_text
from strata_config.strategies import (
    DEFAULT_STRATEGIES,
    BaseValueStrategy,
    Classification,
    ValueClassifier,
)

# Node states.
_PENDING = 0
_BUSY = 1
_DONE = 2


# ---------------------------------------------------------------------------
# The resolution tree
# ---------------------------------------------------------------------------


class _Node(object):
    """One node of the resolution tree.

    Subclasses only implement :meth:`_compute`; the state machine that
    memoises values and detects cycles lives here, in one place.
    """

    __slots__ = ("parent", "path", "state", "cached", "origin")

    def __init__(
        self,
        parent: Optional["_Node"],
        path: Tuple[str, ...],
    ) -> None:
        self.parent = parent
        #: The node's address in the document, for error messages.
        self.path = path
        self.state = _PENDING
        self.cached: Any = None
        #: The document node whose self-skip rule applies.  It is ``self``
        #: for ordinary nodes and the enclosing ternary node for a branch
        #: child, so ``optimizer.lr: !if ${lr} ...`` reads the outer ``lr``
        #: just like ``optimizer.lr: ${lr}`` does.
        self.origin: "_Node" = self

    def _compute(self, resolver: "Resolver") -> Any:
        raise NotImplementedError

    def resolve(self, resolver: "Resolver") -> Any:
        """Return this node's resolved value (computed at most once)."""
        if self.state == _DONE:
            return self.cached
        if self.state == _BUSY:
            raise ConfigCircularRefError(resolver.cycle_message(self))
        self.state = _BUSY
        try:
            value = self._compute(resolver)
        except Exception:
            # Leave no half-finished node behind: the error is reported by
            # whoever asked, and a later path may legitimately retry.
            self.state = _PENDING
            raise
        self.cached = value
        self.state = _DONE
        return value

    @property
    def label(self) -> str:
        """A readable name for this node (``a.b.c`` or ``<root>``)."""
        if self.path:
            return ".".join(self.path)
        return "<root>"


class _MapNode(_Node):
    """A mapping: resolves to a ``dict`` with the same key order."""

    __slots__ = ("children",)

    def __init__(
        self,
        parent: Optional[_Node],
        path: Tuple[str, ...],
        children: Dict[str, _Node],
    ) -> None:
        _Node.__init__(self, parent, path)
        self.children = children

    def _compute(self, resolver: "Resolver") -> Dict[str, Any]:
        return {key: child.resolve(resolver) for key, child in self.children.items()}


class _SeqNode(_Node):
    """A sequence: resolves to a ``list``."""

    __slots__ = ("items",)

    def __init__(
        self,
        parent: Optional[_Node],
        path: Tuple[str, ...],
        items: List[_Node],
    ) -> None:
        _Node.__init__(self, parent, path)
        self.items = items

    def _compute(self, resolver: "Resolver") -> List[Any]:
        return [item.resolve(resolver) for item in self.items]


class _StrategyContext(object):
    """The resolver-facing context handed to a value strategy.

    Provides atom lookup plus value resolution for a selected ternary
    branch.  Branch nodes use the enclosing mapping as their parent, so an
    unqualified ``${name}`` inside a branch behaves like one written next
    to the ``!if`` value, not like a child key of the ternary.
    """

    __slots__ = ("_resolver", "_node")

    def __init__(self, resolver: "Resolver", node: "_ScalarNode") -> None:
        self._resolver = resolver
        self._node = node

    @property
    def path(self) -> Tuple[str, ...]:
        return self._node.path

    @property
    def source_text(self) -> str:
        return self._node.classification.text or ""

    def resolve_atom(self, atom: Atom) -> Any:
        return self._resolver.resolve_atom(atom)

    def resolve_value(self, classification: Classification) -> Any:
        child = _ScalarNode(
            self._node.parent,
            self._node.path + ("<branch>",),
            classification,
        )
        child.origin = self._node.origin
        return child.resolve(self._resolver)


class _ScalarNode(_Node):
    """A scalar: a value whose category decides how it is produced."""

    __slots__ = ("classification",)

    def __init__(
        self,
        parent: Optional[_Node],
        path: Tuple[str, ...],
        classification: Classification,
    ) -> None:
        _Node.__init__(self, parent, path)
        self.classification = classification

    def _compute(self, resolver: "Resolver") -> Any:
        strategy: BaseValueStrategy = resolver.strategy_for(
            self.classification.category
        )
        context = _StrategyContext(resolver, self)
        resolver.push_scope(self)
        try:
            return strategy.apply(
                self.classification,
                resolver.resolve_atom,
                context,
            )
        finally:
            resolver.pop_scope()


class _DoneNode(_Node):
    """A value reached *through* another node's value (path traversal).

    ``b: ${a.x}`` where ``a: ${c}`` and ``c`` holds a mapping: the last
    step indexes into an already-resolved value, which is no longer a node
    of the document.
    """

    __slots__ = ()

    def __init__(self, value: Any) -> None:
        _Node.__init__(self, None, ())
        self.cached = value
        self.state = _DONE

    def _compute(self, resolver: "Resolver") -> Any:
        return self.cached


def _build(
    value: Any,
    parent: Optional[_Node],
    path: Tuple[str, ...],
    classifier: ValueClassifier,
) -> _Node:
    """Build the resolution tree for *value* (recursively).

    Classification happens here, in a single pass over the document and
    before any value is looked at, which is what makes a scalar's category
    a function of its own text alone.
    """
    if isinstance(value, Mapping):
        map_node = _MapNode(parent, path, {})
        for key, item in value.items():
            text = str(key)
            map_node.children[text] = _build(item, map_node, path + (text,), classifier)
        return map_node

    if isinstance(value, (list, tuple)):
        seq_node = _SeqNode(parent, path, [])
        for index, item in enumerate(value):
            seq_node.items.append(
                _build(item, seq_node, path + ("[{}]".format(index),), classifier)
            )
        return seq_node

    return _ScalarNode(parent, path, classifier.classify(value))


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------


class Resolver(object):
    """Resolve every reference in a raw config dict - **Visitor pattern**.

    Parameters
    ----------
    source_path : str or Path, optional
        The file the config came from; appended to error messages.
    classifier : ValueClassifier, optional
        Injectable for tests.
    strategies : Dict[str, BaseValueStrategy], optional
        Injectable for tests.
    """

    def __init__(
        self,
        source_path: Optional[Union[str, Path]] = None,
        classifier: Optional[ValueClassifier] = None,
        strategies: Optional[Dict[str, BaseValueStrategy]] = None,
    ) -> None:
        self._source_path = Path(source_path) if source_path else None
        self._classifier = classifier if classifier is not None else ValueClassifier()
        self._strategies: Dict[str, BaseValueStrategy] = (
            dict(strategies) if strategies is not None else dict(DEFAULT_STRATEGIES)
        )
        #: The scalar currently being computed - its parent chain is the
        #: scope an unqualified reference is looked up in.
        self._scopes: List[_Node] = []
        #: Snapshot of os.environ, taken once per :meth:`resolve_all`.
        self._env: Dict[str, str] = {}
        self._root: Optional[_Node] = None

    # -- public API -----------------------------------------------------

    def resolve_all(self, raw: Any) -> Any:
        """Resolve *raw* (a parsed ``.ac`` document) and return plain values.

        Raises:
            ConfigKeyError: A referenced key or environment variable is
                missing and no default was given.
            ConfigCircularRefError: References form a cycle.
            ConfigExpressionError: An expression cannot be evaluated.
            ConfigParseError: A value's text is malformed.
        """
        self._env = dict(os.environ)
        self._scopes = []
        self._root = _build(raw, None, (), self._classifier)
        try:
            return self._root.resolve(self)
        except StrataConfigError as exc:
            raise self._decorate(exc) from exc

    def strategy_for(self, category: str) -> BaseValueStrategy:
        """Return the strategy registered for *category*."""
        return self._strategies[category]

    # -- scope bookkeeping ---------------------------------------------

    def push_scope(self, node: _Node) -> None:
        """Record *node* as the innermost scope while it is computed."""
        self._scopes.append(node)

    def pop_scope(self) -> None:
        """Leave the innermost scope."""
        if self._scopes:
            self._scopes.pop()

    # -- atom resolution (called by the strategies) ---------------------

    def resolve_atom(self, atom: Atom) -> Any:
        """Return the value *atom* denotes, in the current scope."""
        if atom.kind == KIND_LITERAL:
            return atom.value
        if atom.kind == KIND_ENV:
            return self._resolve_env(atom)
        if atom.kind == KIND_CONFIG:
            return self._resolve_config(atom)
        raise ConfigKeyError(
            "Internal error: unknown atom kind {!r}.".format(atom.kind)
        )

    def _resolve_env(self, atom: Atom) -> str:
        name = atom.name or ""
        if name in self._env:
            return self._env[name]
        asking = self._scopes[-1] if self._scopes else None
        raise ConfigKeyError(
            "Environment variable {!r} is not set (referenced as {}; "
            "while resolving '{}'); $ENV{{}} has no default-value "
            "syntax.".format(
                name,
                atom.text,
                asking.label if asking is not None else "<root>",
            ),
            stage="resolve",
            path=asking.path if asking is not None else (),
            source_text=atom.text,
        )

    def _resolve_config(self, atom: Atom) -> Any:
        asking = self._scopes[-1] if self._scopes else None
        path = atom.path or []
        node, self_only = self._lookup(path, asking)
        if node is not None:
            return node.resolve(self)
        if atom.default_text is not None:
            return self._resolve_default(atom, asking)
        if self_only:
            label = asking.origin.label if asking is not None else path[0]
            raise ConfigCircularRefError(
                "Circular reference detected: {!r} reads itself and no "
                "enclosing {!r} exists.".format(label, path[0]),
                stage="resolve",
                path=asking.path if asking is not None else (),
                source_text=atom.text,
            )

        suggestion = None
        if isinstance(path[-1], str):
            suggestion = self._suggest(path[-1], asking)
        path_label = format_path(path)
        message = (
            "Key {0!r} not found (referenced as {1}; while resolving "
            "'{2}'); add a default (${{{0}:-<value>}}) or define the "
            "key.".format(
                path_label,
                atom.text,
                asking.label if asking is not None else "<root>",
            )
        )
        if suggestion is not None:
            message += " Did you mean {!r}?".format(suggestion)
        raise ConfigKeyError(
            message,
            stage="resolve",
            path=asking.path if asking is not None else (),
            source_text=atom.text,
        )

    def _suggest(
        self,
        name: str,
        asking: Optional[_Node],
    ) -> Optional[str]:
        """Return a close sibling key name, if one exists."""
        node = asking.parent if asking is not None else self._root
        if not isinstance(node, _MapNode):
            return None
        matches = difflib.get_close_matches(
            name,
            list(node.children.keys()),
            n=1,
            cutoff=0.6,
        )
        return matches[0] if matches else None

    def _resolve_default(self, atom: Atom, asking: Optional[_Node]) -> Any:
        """Resolve the ``:-`` fallback of *atom* as a **value**.

        ``${nope:-5}`` is the integer 5 and ``${nope:-${base} * 2}`` is
        twice ``base``: the default's text goes through the same YAML
        reading (for its type) and the same classification (for references,
        templates and arithmetic) as any other scalar.  Its own atoms are
        looked up in the scope that asked for it.
        """
        parent = asking.parent if asking is not None else None
        value = parse_scalar_text(atom.default_text or "")
        node = _ScalarNode(parent, (atom.text,), self._classifier.classify(value))
        return node.resolve(self)

    # -- lookups --------------------------------------------------------

    def _lookup(
        self,
        path: Sequence[PathSegment],
        asking: Optional[_Node],
    ) -> Tuple[Optional[_Node], bool]:
        """Find the node *path* names.

        Returns:
            ``(node, self_only)``.  ``node`` is ``None`` when nothing
            matched; ``self_only`` says that the only thing the name
            matched was the asking node itself.
        """
        if len(path) == 1:
            first = path[0]
            if isinstance(first, int):
                return None, False
            return self._lookup_in_scopes(first, asking)
        return self._lookup_from_root(path), False

    def _lookup_in_scopes(
        self,
        name: str,
        asking: Optional[_Node],
    ) -> Tuple[Optional[_Node], bool]:
        """Look *name* up in the enclosing mappings, innermost first.

        A name that resolves to the scalar being computed refers to the
        **enclosing** scope - that is what makes ``optimizer.lr: ${lr}``
        read the outer ``lr`` while an inner ``lr`` still shadows it.
        Such a match is remembered rather than returned, so the caller can
        tell "not found" from "found only myself, which is a cycle".
        """
        self_only = False
        identity = asking.origin if asking is not None else None
        node = asking.parent if asking is not None else self._root
        while node is not None:
            if isinstance(node, _MapNode) and (name in node.children):
                candidate = node.children[name]
                if candidate is not identity:
                    return candidate, False
                self_only = True
            node = node.parent
        return None, self_only

    def _lookup_from_root(
        self,
        path: Sequence[PathSegment],
    ) -> Optional[_Node]:
        """Walk a dotted path from the root, resolving steps as needed."""
        node: Optional[_Node] = self._root
        for segment in path:
            if node is None:
                return None
            node = self._descend(node, segment)
        return node

    def _descend(
        self,
        node: _Node,
        segment: PathSegment,
    ) -> Optional[_Node]:
        """Step into *segment* of *node*, or ``None`` if it is not there.

        ``str`` steps walk mappings; ``int`` steps index lists and
        tuples.  A step through something that has to be computed first
        (``${a.x}`` where ``a`` is itself a reference) resolves that node
        and then indexes the value.
        """
        if isinstance(node, _MapNode):
            if isinstance(segment, int):
                self._raise_index_on_mapping(node, segment)
            assert isinstance(segment, str)
            return node.children.get(segment)

        if isinstance(node, _SeqNode):
            if isinstance(segment, str):
                self._raise_key_on_sequence(node, segment)
            assert isinstance(segment, int)
            return self._index_sequence(node.items, segment, node, "list")

        value = node.resolve(self)

        if isinstance(value, Mapping):
            if isinstance(segment, int):
                self._raise_index_on_mapping(node, segment)
            assert isinstance(segment, str)
            if segment in value:
                return _DoneNode(value[segment])
            return None

        if isinstance(value, (list, tuple)):
            if isinstance(segment, str):
                self._raise_key_on_sequence(node, segment)
            assert isinstance(segment, int)
            return self._index_sequence(value, segment, node, type(value).__name__)

        if isinstance(segment, int):
            self._raise_index_on_scalar(node, segment, value)
        return None

    def _index_sequence(
        self,
        items: Sequence[Any],
        segment: int,
        node: _Node,
        kind: str,
    ) -> Optional[_Node]:
        length = len(items)
        if (-length <= segment) and (segment < length):
            if isinstance(node, _SeqNode):
                return node.items[segment]
            return _DoneNode(items[segment])
        raise ConfigKeyError(
            "Index [{}] out of range for '{}' ({} length {}).".format(
                segment, node.label, kind, length
            ),
            stage="resolve",
            path=node.path,
        )

    def _raise_index_on_mapping(
        self,
        node: _Node,
        segment: int,
    ) -> None:
        raise ConfigKeyError(
            "Cannot use index [{}] on mapping '{}'; use a key.".format(
                segment, node.label
            ),
            stage="resolve",
            path=node.path,
        )

    def _raise_key_on_sequence(
        self,
        node: _Node,
        segment: str,
    ) -> None:
        raise ConfigKeyError(
            "Cannot use key {!r} on list '{}'; use an integer index.".format(
                segment, node.label
            ),
            stage="resolve",
            path=node.path,
        )

    def _raise_index_on_scalar(
        self,
        node: _Node,
        segment: int,
        value: Any,
    ) -> None:
        raise ConfigKeyError(
            "Cannot index '{}' with [{}]: expected list or tuple, got {}.".format(
                node.label, segment, type(value).__name__
            ),
            stage="resolve",
            path=node.path,
        )

    # -- diagnostics ----------------------------------------------------

    def cycle_message(self, node: _Node) -> str:
        """Describe a reference cycle, naming every key on the way round."""
        chain = [scope.label for scope in self._scopes if scope is not None]
        chain.append(node.label)
        # Report from the first occurrence of the node that closed the
        # cycle, so the message reads "a -> b -> a" rather than listing
        # the whole path that led there.
        if node.label in chain[:-1]:
            chain = chain[chain.index(node.label) :]
        return "Circular reference detected: {}.".format(" -> ".join(chain))

    def _decorate(self, exc: StrataConfigError) -> StrataConfigError:
        """Append the source file to an error message, keeping its type."""
        stage = exc.stage if exc.stage is not None else "resolve"
        if self._source_path is None:
            if exc.stage is None:
                return exc.with_context("", stage=stage)
            return exc
        return exc.with_context(
            "in {}".format(self._source_path),
            stage=stage,
        )
