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

"""Key rules and macro keys.

Three kinds of key are rejected at **parse** time, because each of them
would otherwise make a ``.ac`` document mean something different from what
it looks like:

1. **Non-string keys.**  ``true: x`` is YAML for the *boolean* key ``True``,
   which no path can ever name.  Rewritten as ``"true": x`` it is an
   ordinary string key and is allowed.
2. **Pure-numeric keys.**  ``${12}`` is the literal twelve, never a lookup,
   and the three atom sorts (config path / environment / literal) are
   disjoint only if a key can never *be* a number.  So ``12: five`` and
   its quoted twin ``"12": five`` are both refused - banning only the
   unquoted form would leave a key that exists but can never be reached.
3. **Keys containing an atom marker.**  ``${a}: 1`` or ``x$ENV{H}: 1``
   would have to be expanded before the tree even exists, which is exactly
   the ordering this design refuses to have.

Everything else is a legal key, including ``a.b`` (which you must address
with the list form ``["a.b"]``) and CJK text.
"""

from typing import Any, Set

from strata_config.atoms import is_number_text
from strata_config.exceptions import ConfigParseError
from strata_config.scalar import TAG_IF, tag_of

#: Substrings that turn a key into a template - never allowed in a key.
ATOM_MARKERS = ("${", "$ENV{")

#: Characters that would make a key impossible to address from a ``.ac``
#: path (``.`` is the segment separator, ``$ { }`` open an atom).  Kept for
#: documentation and for the validator's error messages.
FORBIDDEN_IN_KEY: Set[str] = set(["$", "{", "}"])

# ---------------------------------------------------------------------------
# Macro keys: ``__XXX__``
# ---------------------------------------------------------------------------
# Keys wrapped in double underscores are *macro* / *meta* keys that are
# private to each ``.ac`` file.  They are stripped before the file's content
# is returned to an outer ``!include``, and again from the final resolved
# config.  ``__base__`` and ``__anchors__`` are the built-in macros today.

MACRO_PREFIX = "__"
MACRO_SUFFIX = "__"


def is_macro_key(key: str) -> bool:
    """Return ``True`` if *key* is a macro name (``__XXX__``)."""
    return (
        isinstance(key, str)
        and key.startswith(MACRO_PREFIX)
        and key.endswith(MACRO_SUFFIX)
        and len(key) >= 4  # at least "__x__"
    )


def validate_key(key: Any) -> str:
    """Check one mapping key, returning it as a plain ``str``.

    Args:
        key: The key as the YAML constructor produced it.

    Returns:
        The key's text, as a plain :class:`str`.

    Raises:
        ConfigParseError: If the key is not a string, is a pure number, or
            contains an atom marker.
    """
    if isinstance(key, bool):
        raise ConfigParseError(
            "Invalid key {!r}: YAML reads it as a boolean.  Quote it "
            '("{!r}: ...") to use it as text.'.format(
                str(key).lower(), str(key).lower()
            )
        )

    if not isinstance(key, str):
        raise ConfigParseError(
            "Invalid key {!r} of type {}: keys must be strings.".format(
                key, type(key).__name__
            )
        )

    if tag_of(key) == TAG_IF:
        raise ConfigParseError(
            "Invalid key {!r}: !if is a value selector and cannot be used "
            "as a key.  Put the !if tag on the value instead.".format(str(key))
        )

    text = str(key)

    if is_number_text(text):
        raise ConfigParseError(
            "Invalid key {!r}: keys must not be pure numbers.  A number "
            "between braces is the literal atom, not a lookup, so such a "
            "key could never be referenced.  Prefix it with a letter "
            "(e.g. 'n{}') instead.".format(text, text)
        )

    for marker in ATOM_MARKERS:
        if marker in text:
            raise ConfigParseError(
                "Invalid key {!r}: keys must not contain {!r}.  A key is a "
                "name, not a value - references belong on the right-hand "
                "side.".format(text, marker)
            )

    for bracket in ("[", "]"):
        if bracket in text:
            raise ConfigParseError(
                "Invalid key {!r}: keys must not contain {!r}.  Brackets "
                "are reserved for list indexing in ${{}} paths.".format(text, bracket)
            )

    return text
