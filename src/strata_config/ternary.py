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

"""Parse the payload of a ``!if`` value.

The tag is written once per value; everything inside is a Python-like
ternary language::

    A if cond else B
    A if cond else B if cond2 else C
    select(cond, A, B)
    expr(2 + 3)
    text(${a} + ${b})

No second ``!if`` is needed for nesting.  The payload is a plain YAML
scalar, so the scanner below is careful to skip ``${...}`` atoms, quoted
text and nested brackets while looking for the top-level `` if `` /
`` else `` keywords.

Branch parsing goes through :func:`_parse_branch`.  ``expr(...)`` and
``text(...)`` reuse the ``!expr`` / ``!text`` channels; they exist because
a second YAML tag at the start of the payload (``!if !expr ...``) is
invalid.  The prefixes that are rejected today are centralized in
:data:`BRANCH_PREFIXES`, so adding a branch parser later is a local
change, not an infix-grammar rewrite.
"""

from typing import TYPE_CHECKING, Any, Callable, List, Sequence, Tuple

from strata_config.atoms import Part, scan
from strata_config.calculator import parse_condition_parts
from strata_config.exceptions import ConfigParseError
from strata_config.parser import parse_scalar_text
from strata_config.scalar import (
    STYLE_PLAIN,
    TAG_EXPR,
    TAG_TEXT,
    make_scalar,
)
from strata_config.select import SelectSpec
from strata_config.textscan import CLOSE_BRACKETS, iter_visible

if TYPE_CHECKING:
    from strata_config.strategies import Classification

Classifier = Callable[[Any], "Classification"]
BranchParser = Callable[[str, Classifier], Any]

#: Branch prefixes that are parsed as values today.  Adding a parser for
#: one of them later is a local change in ``_parse_branch``.
BRANCH_PREFIXES = ("!expr", "!text", "!include", "!if")


def _find_top_level(
    text: str,
    parts: Sequence[Part],
    needle: str,
    start: int = 0,
) -> int:
    """Find *needle* at bracket depth zero, outside atoms and quotes."""
    for index, _char, depth in iter_visible(text, parts, start):
        if (depth == 0) and text.startswith(needle, index):
            return index
    return -1


def _matching_close(
    text: str,
    parts: Sequence[Part],
    open_index: int,
) -> int:
    """Return the index of the ``)`` matching ``text[open_index]``."""
    for index, char, depth in iter_visible(text, parts, open_index):
        if (char in CLOSE_BRACKETS) and (depth == 0):
            return index
    return -1


def _split_arguments(
    text: str,
    open_index: int,
    close_index: int,
    parts: Sequence[Part],
) -> List[str]:
    """Split the inside of a ``select(...)`` call on top-level commas."""
    args: List[str] = []
    start = open_index + 1
    for index, char, depth in iter_visible(text, parts, start, close_index):
        if (depth == 0) and (char == ","):
            args.append(text[start:index].strip())
            start = index + 1
    args.append(text[start:close_index].strip())
    return args


def _error(payload: str, message: str) -> ConfigParseError:
    return ConfigParseError("Invalid !if payload {!r}: {}.".format(payload, message))


def parse_ternary_payload(text: str, classify: Classifier) -> SelectSpec:
    """Parse a ``!if`` payload into a :class:`SelectSpec`."""
    payload = text.strip()
    if not payload:
        raise _error(text, "the payload is empty")

    parts = scan(payload)
    if _is_whole_select_call(payload, parts):
        return _parse_select_call(payload, parts, classify)

    if_index = _find_top_level(payload, parts, " if ")
    if if_index < 0:
        raise _error(
            text,
            "expected '<then> if <condition> else <else>' or "
            "'select(<condition>, <then>, <else>)'",
        )

    then_text = payload[:if_index].strip()
    rest = payload[if_index + len(" if ") :]
    rest_parts = scan(rest)
    else_index = _find_top_level(rest, rest_parts, " else ")
    if else_index < 0:
        raise _error(text, "missing ' else '")
    condition_text = rest[:else_index].strip()
    else_text = rest[else_index + len(" else ") :].strip()

    if not then_text:
        raise _error(text, "the then-branch is empty")
    if not condition_text:
        raise _error(text, "the condition is empty")
    if not else_text:
        raise _error(text, "the else-branch is empty")

    condition = parse_condition_parts(scan(condition_text), condition_text)
    then_branch = _parse_branch(then_text, classify)
    else_branch = _parse_branch(else_text, classify)
    return SelectSpec(condition, then_branch, else_branch, text)


def _find_call_open(text: str, name: str) -> int:
    """Return the ``(`` index of a named call, or ``-1``."""
    if not text.startswith(name):
        return -1
    index = len(name)
    while (index < len(text)) and (text[index].isspace()):
        index += 1
    if (index >= len(text)) or (text[index] != "("):
        return -1
    return index


def _is_whole_named_call(
    text: str,
    name: str,
    parts: Sequence[Part],
) -> bool:
    """Return ``True`` when the entire text is one ``name(...)`` call."""
    open_index = _find_call_open(text, name)
    if open_index < 0:
        return False
    close_index = _matching_close(text, parts, open_index)
    if close_index < 0:
        return False
    return not text[close_index + 1 :].strip()


def _call_inner(
    text: str,
    name: str,
    parts: Sequence[Part],
) -> str:
    """Return the raw text between ``name(`` and its matching ``)``."""
    open_index = _find_call_open(text, name)
    if open_index < 0:
        raise ConfigParseError("Expected {}(...) in branch {!r}.".format(name, text))
    close_index = _matching_close(text, parts, open_index)
    if close_index < 0:
        raise ConfigParseError(
            "{}(...) is missing its closing ')': {!r}.".format(name, text)
        )
    return text[open_index + 1 : close_index]


def _is_whole_select_call(
    text: str,
    parts: Sequence[Part],
) -> bool:
    """Return ``True`` when the entire text is one ``select(...)`` call."""
    return _is_whole_named_call(text, "select", parts)


def _is_branch_wrapper(
    text: str,
    parts: Sequence[Part],
) -> bool:
    """Return ``True`` for a whole ``expr(...)`` / ``text(...)`` wrapper."""
    return (_is_whole_named_call(text, "expr", parts)) or (
        _is_whole_named_call(text, "text", parts)
    )


def _parse_select_call(
    text: str,
    parts: Sequence[Part],
    classify: Classifier,
) -> SelectSpec:
    open_index = _find_call_open(text, "select")
    if open_index < 0:
        raise _error(text, "select(...) is missing its opening '('")
    close_index = _matching_close(text, parts, open_index)
    if close_index < 0:
        raise _error(text, "select(...) is missing its closing ')'")
    trailing = text[close_index + 1 :].strip()
    if trailing:
        raise _error(
            text,
            "unexpected text after select(...): {!r}".format(trailing),
        )

    args = _split_arguments(text, open_index, close_index, parts)
    if len(args) != 3:
        raise _error(
            text,
            "select(...) takes exactly 3 arguments (condition, then, else), "
            "got {}".format(len(args)),
        )
    if not args[0]:
        raise _error(text, "select(...) condition is empty")
    if not args[1]:
        raise _error(text, "select(...) then-branch is empty")
    if not args[2]:
        raise _error(text, "select(...) else-branch is empty")

    condition = parse_condition_parts(scan(args[0]), args[0])
    then_branch = _parse_branch(args[1], classify)
    else_branch = _parse_branch(args[2], classify)
    return SelectSpec(condition, then_branch, else_branch, text)


def _parse_branch(text: str, classify: Classifier) -> Any:
    """Parse one branch as a nested ternary or an ordinary AC value."""
    branch = text.strip()
    if not branch:
        raise ConfigParseError("Ternary branch is empty.")

    for prefix in BRANCH_PREFIXES:
        if (branch.startswith(prefix)) and (
            (len(branch) == len(prefix)) or (branch[len(prefix)].isspace())
        ):
            raise ConfigParseError(
                "Branch-level {} is not supported in this version; use "
                "expr(...) or text(...) for branch-level expression "
                "control, and the infix form for nested ternaries.".format(prefix)
            )

    branch_parts = scan(branch)
    if _is_whole_select_call(branch, branch_parts):
        return _parse_select_call(branch, branch_parts, classify)

    for name, tag in (("expr", TAG_EXPR), ("text", TAG_TEXT)):
        if _is_whole_named_call(branch, name, branch_parts):
            inner = _call_inner(branch, name, branch_parts).strip()
            if (name == "expr") and (not inner):
                raise ConfigParseError("expr() is empty.")
            return classify(make_scalar(inner, STYLE_PLAIN, tag))

    if (branch[0] == "(") and (branch[-1] == ")"):
        inner = branch[1:-1].strip()
        inner_parts = scan(inner)
        if _has_top_level_ternary(inner) or _is_branch_wrapper(inner, inner_parts):
            return _parse_branch(inner, classify)

    if _has_top_level_ternary(branch):
        return parse_ternary_payload(branch, classify)

    try:
        value = parse_scalar_text(branch)
    except ConfigParseError as exc:
        raise ConfigParseError("Invalid ternary branch {!r}: {}.".format(branch, exc))
    return classify(value)


def _has_top_level_ternary(text: str) -> bool:
    """Return ``True`` if *text* contains a top-level `` if `` or select."""
    parts = scan(text)
    if _find_top_level(text, parts, " if ") >= 0:
        return True
    return _is_whole_select_call(text, parts)
