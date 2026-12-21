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

"""Shared character-level scanning helpers for bracketed text.

Used by :mod:`strata_config.ternary` to locate top-level keywords and
bracket boundaries while skipping atom spans and quoted strings.  Keeping
the quote and bracket rules in one place prevents the ternary payload
scanner from drifting away from the rest of the value layer.
"""

from typing import Iterator, List, Optional, Sequence, Tuple

from strata_config.atoms import Atom, Part

QUOTES = "\"'"
OPEN_BRACKETS = "([{"
CLOSE_BRACKETS = ")]}"


def atom_spans(parts: Sequence[Part]) -> List[Tuple[int, int]]:
    """Return ``(start, end)`` for every atom in *parts*."""
    spans: List[Tuple[int, int]] = []
    pos = 0
    for part in parts:
        if isinstance(part, Atom):
            end = pos + len(part.text)
            spans.append((pos, end))
            pos = end
        else:
            pos += len(part)
    return spans


def skip_quote(text: str, index: int) -> int:
    """Return the index after the quoted span starting at *index*."""
    quote = text[index]
    index += 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == quote:
            return index + 1
        index += 1
    return index


def iter_visible(
    text: str,
    parts: Sequence[Part],
    start: int = 0,
    stop: Optional[int] = None,
) -> Iterator[Tuple[int, str, int]]:
    """Yield ``(index, char, depth)`` for visible characters in a range.

    Atom spans and quoted strings are skipped as opaque units.  ``depth``
    is the bracket nesting depth *after* the yielded character.
    """
    spans = atom_spans(parts)
    span_index = 0
    depth = 0
    limit = len(text) if stop is None else stop
    index = start
    while index < limit:
        while (span_index < len(spans)) and (index >= spans[span_index][1]):
            span_index += 1
        if (span_index < len(spans)) and (index == spans[span_index][0]):
            index = spans[span_index][1]
            continue

        char = text[index]
        if char in QUOTES:
            index = skip_quote(text, index)
            continue
        if char in OPEN_BRACKETS:
            depth += 1
        elif char in CLOSE_BRACKETS:
            if depth > 0:
                depth -= 1
        yield index, char, depth
        index += 1
