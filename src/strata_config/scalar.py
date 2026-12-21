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

"""Scalar wrappers that carry the **source style** of a YAML scalar.

Why this module exists
----------------------
The value layer decides what a scalar *means* from three things:

``(text, style, tag)``

- ``text``  - the scalar's characters, as PyYAML read them.
- ``style`` - ``plain`` (no quotes) or ``quoted`` (``'``, ``"``, ``|``, ``>``).
  Quoting is a **veto on the expression channel**: a quoted value is never
  evaluated as arithmetic, it can only be a literal or a template.
- ``tag``   - an explicit ``!expr`` / ``!text`` marker, which overrides the
  style-based default.

PyYAML throws the style away (``yaml.compose`` keeps it on the node, but
``construct`` returns a bare ``str``), so :mod:`strata_config.parser` wraps
plain-style strings in :class:`PlainStr` and everything else in
:class:`QuotedStr`.  Resolution strips the wrappers again, so they never
appear in a loaded config.
"""

from typing import Any, Optional

STYLE_PLAIN = "plain"
STYLE_QUOTED = "quoted"

TAG_EXPR = "!expr"
TAG_TEXT = "!text"
TAG_IF = "!if"
KNOWN_TAGS = (TAG_EXPR, TAG_TEXT, TAG_IF)


class ScalarStr(str):
    """A ``str`` that remembers where it came from.

    Plain ``str`` values (from ``safe_set``, CLI overrides, or any value
    produced *inside* the library) are treated as ``plain`` with no tag,
    which is the correct default: they are text and nothing else.
    """

    style: str
    tag: Optional[str]
    __slots__ = ("style", "tag")

    def __new__(
        cls,
        value: str,
        style: str = STYLE_PLAIN,
        tag: Optional[str] = None,
    ) -> "ScalarStr":
        obj = str.__new__(cls, value)
        obj.style = style
        obj.tag = tag
        return obj

    def __repr__(self) -> str:
        return "ScalarStr({!r}, style={!r}, tag={!r})".format(
            str(self), self.style, self.tag
        )


class PlainStr(ScalarStr):
    """A scalar written **without** quotes."""

    __slots__ = ()

    def __new__(cls, value: str, tag: Optional[str] = None) -> "PlainStr":
        obj = str.__new__(cls, value)
        obj.style = STYLE_PLAIN
        obj.tag = tag
        return obj


class QuotedStr(ScalarStr):
    """A scalar written with quotes or as a block (``'``, ``"``, ``|``, ``>``)."""

    __slots__ = ()

    def __new__(cls, value: str, tag: Optional[str] = None) -> "QuotedStr":
        obj = str.__new__(cls, value)
        obj.style = STYLE_QUOTED
        obj.tag = tag
        return obj


def make_scalar(
    value: str,
    style: Optional[str],
    tag: Optional[str] = None,
) -> ScalarStr:
    """Build the wrapper matching a PyYAML node *style*.

    ``None`` style means a plain scalar; ``'``/``"``/``|``/``>`` all mean
    "not plain", i.e. the value is text by construction.
    """
    if (style is None) or (style == ""):
        return PlainStr(value, tag)
    return QuotedStr(value, tag)


def style_of(value: Any) -> str:
    """Return the source style of *value* (``plain`` for bare strings)."""
    return getattr(value, "style", STYLE_PLAIN)


def tag_of(value: Any) -> Optional[str]:
    """Return the explicit tag of *value*, if any."""
    return getattr(value, "tag", None)


def is_plain(value: Any) -> bool:
    """Return ``True`` if *value* may take part in the expression channel."""
    return style_of(value) == STYLE_PLAIN


def bare_text(value: Any) -> str:
    """Return the characters of *value* without the wrapper type."""
    return str(value)
