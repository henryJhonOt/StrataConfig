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

"""The scanning layer: scalar text -> a sequence of fragments and atoms.

A ``.ac`` value is first cut into **parts**::

    "${dir}/${name}"   ->  [Atom(config, dir), "/", Atom(config, name)]
    "run_${name}"      ->  ["run_", Atom(config, name)]
    "$ENV{HOME}/x"     ->  [Atom(env, HOME), "/x"]
    "${12}"            ->  [Atom(literal, 12)]
    "$${name}"         ->  ["${name}"]           (escaped -> plain text)
    "2 + 3"            ->  ["2 + 3"]             (no atom at all)

The three atom sorts are **syntactically disjoint**:

===========  ==============================  ==========================
sort         form                            meaning
===========  ==============================  ==========================
config       ``${path}`` / ``${path:-def}``  look the path up in scope
env          ``$ENV{NAME}``                  snapshot of ``os.environ``
literal      ``${number}``                   a numeric constant
===========  ==============================  ==========================

They are disjoint because a pure-numeric *key* is rejected at parse time
(see :mod:`strata_config.tokens`): ``${12}`` is always the literal ``12``,
and no lookup order rule is ever needed.

The number production below is defined **once** and reused in four places:
the ``NUMBER`` terminal of an expression, the ``${number}`` literal atom,
the set of forbidden numeric keys, and the string-to-number coercion used
when a non-numeric operand (e.g. an environment variable) enters an
expression.  One definition, no drift.
"""

import re
from typing import Any, List, Optional, Tuple, Union

from strata_config.exceptions import ConfigParseError

# ---------------------------------------------------------------------------
# The number production (shared by four call sites - see module docstring)
# ---------------------------------------------------------------------------

#: Integer / decimal / exponent forms, with ``_`` digit separators allowed.
#: Leading zeros, ``0x``/``0o`` prefixes and a missing integer part are
#: deliberately **not** accepted: ``a: 010`` is YAML octal 8, and letting
#: ``${010}`` mean decimal 10 would be a silent divergence.
NUMBER_RE = re.compile(r"-?(?:0|[1-9][0-9_]*)(?:\.[0-9_]+)?(?:[eE][+-]?[0-9]+)?\Z")


def is_number_text(text: str) -> bool:
    """Return ``True`` if *text* is exactly one number literal."""
    return NUMBER_RE.match(text) is not None


def parse_number_text(text: str) -> Union[int, float]:
    """Convert a number literal to ``int`` or ``float``.

    The caller must have checked :func:`is_number_text` first.
    """
    cleaned = text.replace("_", "")
    if ("." in cleaned) or ("e" in cleaned) or ("E" in cleaned):
        return float(cleaned)
    return int(cleaned)


# ---------------------------------------------------------------------------
# Atoms
# ---------------------------------------------------------------------------

KIND_CONFIG = "config"
KIND_ENV = "env"
KIND_LITERAL = "literal"

# Characters that may not appear inside a ``path`` segment.  ``.`` separates
# segments; ``[`` / ``]`` delimit a list index; ``:`` would make the
# default-value separator ``:-`` ambiguous; ``$ { }`` would nest or
# terminate the atom.
_FORBIDDEN_IN_SEGMENT = frozenset([".", "[", "]", ":", "$", "{", "}"])

# Characters that may not appear inside an ``$ENV{NAME}`` name.
_FORBIDDEN_IN_ENV_NAME = frozenset([":", "$", "{", "}", " ", "\t", "\n"])

Part = Union["Atom", str]

#: A key segment (``str``) or a list index (``int``).
PathSegment = Union[str, int]


class Atom(object):
    """One ``${...}`` / ``$ENV{...}`` occurrence inside a scalar.

    Only the fields relevant to :attr:`kind` are meaningful.
    """

    __slots__ = ("kind", "text", "path", "name", "default_text", "value")

    def __init__(
        self,
        kind: str,
        text: str,
        path: Optional[List[PathSegment]] = None,
        name: Optional[str] = None,
        default_text: Optional[str] = None,
        value: Optional[Union[int, float]] = None,
    ) -> None:
        self.kind = kind
        #: The atom exactly as written, e.g. ``${nope:-5}`` - used in errors.
        self.text = text
        self.path = path
        self.name = name
        self.default_text = default_text
        self.value = value

    def __repr__(self) -> str:
        return "Atom({}, {!r})".format(self.kind, self.text)


def has_atom(parts: List[Part]) -> bool:
    """Return ``True`` if *parts* contains at least one atom."""
    for part in parts:
        if isinstance(part, Atom):
            return True
    return False


def atom_count(parts: List[Part]) -> int:
    """Number of atoms in *parts*."""
    count = 0
    for part in parts:
        if isinstance(part, Atom):
            count += 1
    return count


def sole_atom(parts: List[Part]) -> Optional[Atom]:
    """Return the only atom of *parts* when it is the entire value.

    ``"${a}"`` is such a value; ``"${a}${b}"`` and ``"x${a}"`` are not.
    """
    if (len(parts) == 1) and isinstance(parts[0], Atom):
        return parts[0]
    return None


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------


def scan(text: str) -> List[Part]:
    """Cut *text* into fragments and atoms.

    Raises:
        ConfigParseError: If an atom is unclosed or its content is not a
            valid path, environment name, or number.
    """
    parts: List[Part] = []
    buffer: List[str] = []
    index = 0
    length = len(text)

    while index < length:
        char = text[index]

        if char != "$":
            buffer.append(char)
            index += 1
            continue

        # ``$$`` is the one escape the language has: a literal dollar.
        if text.startswith("$$", index):
            buffer.append("$")
            index += 2
            continue

        if text.startswith("${", index):
            _flush(parts, buffer)
            inner, end = _read_braced(text, index + 2)
            parts.append(_parse_brace_atom(inner, text[index:end]))
            index = end
            continue

        if text.startswith("$ENV{", index):
            _flush(parts, buffer)
            inner, end = _read_braced(text, index + 5)
            parts.append(_parse_env_atom(inner, text[index:end]))
            index = end
            continue

        # A lone ``$`` opens nothing - it is an ordinary character.
        buffer.append("$")
        index += 1

    _flush(parts, buffer)
    return parts


def _flush(parts: List[Part], buffer: List[str]) -> None:
    """Append the pending characters as one fragment."""
    if buffer:
        parts.append("".join(buffer))
        del buffer[:]


def _read_braced(text: str, start: int) -> Tuple[str, int]:
    """Read up to the ``}`` that closes the atom opened before *start*.

    Nested ``${`` / ``$ENV{`` inside a default value raise the nesting
    level, so ``${nope:-${base}}`` ends at the *second* brace.  A ``{``
    that is not preceded by ``$`` does not nest, so ``${nope:-a{b}``
    keeps its literal brace.
    """
    depth = 1
    index = start
    length = len(text)

    while index < length:
        if text.startswith("$$", index):
            index += 2
            continue
        if text.startswith("${", index) or text.startswith("$ENV{", index):
            depth += 1
            index += 2
            continue
        if text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index], index + 1
        index += 1

    raise ConfigParseError("Unclosed atom in {!r}: missing '}}'.".format(text))


def _parse_env_atom(inner: str, source: str) -> Atom:
    """Build an ``$ENV{NAME}`` atom."""
    if not inner:
        raise ConfigParseError("Empty environment atom: {!r}.".format(source))
    for char in inner:
        if char in _FORBIDDEN_IN_ENV_NAME:
            raise ConfigParseError(
                "Invalid character {!r} in environment variable name {!r} "
                "({!r}); note that $ENV{{}} has no default-value syntax.".format(
                    char, inner, source
                )
            )
    return Atom(KIND_ENV, source, name=inner)


def _parse_brace_atom(inner: str, source: str) -> Atom:
    """Build a ``${...}`` atom - either a literal number or a config path."""
    if not inner:
        raise ConfigParseError("Empty atom: {!r}.".format(source))

    path_text, default_text = _split_default(inner)

    if default_text is None:
        # No default: a whole-match number wins over a path.  This is safe
        # only because pure-numeric keys are rejected at parse time.
        if is_number_text(path_text):
            return Atom(KIND_LITERAL, source, value=parse_number_text(path_text))
        return Atom(KIND_CONFIG, source, path=_parse_path(path_text, source))

    return Atom(
        KIND_CONFIG,
        source,
        path=_parse_path(path_text, source),
        default_text=default_text,
    )


def _split_default(inner: str) -> Tuple[str, Optional[str]]:
    """Split ``path:-default`` at the first ``:-`` outside nested atoms."""
    depth = 0
    index = 0
    length = len(inner)

    while index < length:
        if inner.startswith("${", index) or inner.startswith("$ENV{", index):
            depth += 1
            index += 2
            continue
        if inner[index] == "}":
            depth -= 1
            index += 1
            continue
        if (depth == 0) and inner.startswith(":-", index):
            return inner[:index], inner[index + 2 :]
        index += 1

    return inner, None


def _parse_path(path_text: str, source: str) -> List[PathSegment]:
    """Parse a dotted path with optional ``[index]`` suffixes.

    Grammar::

        path    ::= key ( ("." key) | "[" index "]" )*
        key     ::= text without ".", "[", "]", ":", "$", "{", "}"
        index   ::= ["-"] digits

    The path must start with a key (the root is a mapping).  Empty
    segments, slices, and non-integer indexes are rejected.
    """
    if not path_text:
        raise _path_error(path_text, source, "the path is empty")
    if path_text.startswith("["):
        raise _path_error(path_text, source, "the path must start with a key")

    segments: List[PathSegment] = []
    index = 0
    length = len(path_text)
    expect_key = True

    while index < length:
        if expect_key:
            start = index
            while (index < length) and (path_text[index] not in ".["):
                index += 1
            segment = path_text[start:index]
            if not segment:
                raise _path_error(path_text, source, "empty path segment")
            for char in segment:
                if char in _FORBIDDEN_IN_SEGMENT:
                    raise _path_error(
                        path_text,
                        source,
                        "invalid character {!r} in segment {!r}".format(char, segment),
                    )
            segments.append(segment)
            expect_key = False
            continue

        char = path_text[index]
        if char == ".":
            index += 1
            if index >= length:
                raise _path_error(path_text, source, "the path must not end with '.'")
            expect_key = True
            continue

        if char == "[":
            close = path_text.find("]", index + 1)
            if close < 0:
                raise _path_error(path_text, source, "missing ']'")
            index_text = path_text[index + 1 : close]
            if not _is_index_text(index_text):
                raise _path_error(
                    path_text,
                    source,
                    "index {!r} must be an integer".format(index_text),
                )
            segments.append(int(index_text))
            index = close + 1
            continue

        raise _path_error(
            path_text,
            source,
            "expected '.' or '[' after {!r}".format(segments[-1]),
        )

    if expect_key:
        raise _path_error(path_text, source, "the path must not end with '.'")
    return segments


def _is_index_text(text: str) -> bool:
    """Return ``True`` for ``-?[0-9]+`` (ASCII digits only)."""
    body = text[1:] if text.startswith("-") else text
    if not body:
        return False
    for char in body:
        if char not in "0123456789":
            return False
    return True


def format_path(path: List[PathSegment]) -> str:
    """Render a path list as ``a.b[0].c`` for diagnostics."""
    chunks: List[str] = []
    for segment in path:
        if isinstance(segment, int):
            chunks.append("[{}]".format(segment))
        else:
            if chunks:
                chunks.append(".")
            chunks.append(segment)
    return "".join(chunks)


def _path_error(
    path_text: str,
    source: str,
    reason: str,
) -> ConfigParseError:
    return ConfigParseError(
        "Invalid path {!r} in {!r}: {}.".format(path_text, source, reason)
    )


def describe(atom: Atom) -> str:
    """A human-readable label for *atom* (used in error messages)."""
    return atom.text


def to_number_literal(atom: Atom) -> Any:
    """Return the numeric value of a literal atom."""
    return atom.value
