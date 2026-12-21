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

"""Type groups, comparisons and non-fatal type diagnostics.

The condition layer is deliberately strict: a condition must be a real
``bool``, and a comparison needs two values of one comparable type.  A
wrong type is a hard :class:`~strata_config.exceptions.ConfigTypeError`, not
a silent ``False``.

``and`` / ``or`` are the one exception.  They keep Python's short-circuit
and truth-value behaviour, but a non-bool operand emits a
:class:`~strata_config.exceptions.ConfigWarning` so the problem is visible
without aborting the load.

All type rules live here.  Adding container comparisons later is a change
to :func:`type_group` / :func:`compare`, not a change to the parsers.
"""

import warnings
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Tuple

from strata_config.exceptions import ConfigTypeError, ConfigWarning

TYPE_BOOL = "bool"
TYPE_NUMBER = "number"
TYPE_STRING = "string"
TYPE_NULL = "null"
TYPE_DATE = "date"
TYPE_DATETIME = "datetime"
TYPE_LIST = "list"
TYPE_MAPPING = "mapping"
TYPE_OTHER = "other"

#: Groups that support ``==`` / ``!=`` today.  list / mapping are kept
#: out on purpose; they are a planned extension point.
COMPARABLE_GROUPS = frozenset(
    [
        TYPE_BOOL,
        TYPE_NUMBER,
        TYPE_STRING,
        TYPE_NULL,
        TYPE_DATE,
        TYPE_DATETIME,
    ]
)

Path = Tuple[str, ...]


def type_group(value: Any) -> str:
    """Return the comparison group of *value*.

    ``bool`` is checked before ``int`` because ``bool`` is an ``int``
    subclass.  ``int`` and ``float`` share ``number`` on purpose.
    """
    if isinstance(value, bool):
        return TYPE_BOOL
    if isinstance(value, (int, float)):
        return TYPE_NUMBER
    if isinstance(value, str):
        return TYPE_STRING
    if value is None:
        return TYPE_NULL
    if isinstance(value, datetime):
        return TYPE_DATETIME
    if isinstance(value, date):
        return TYPE_DATE
    if isinstance(value, (list, tuple)):
        return TYPE_LIST
    if isinstance(value, Mapping):
        return TYPE_MAPPING
    return TYPE_OTHER


def describe(value: Any) -> str:
    """Return a short ``type value`` description for diagnostics."""
    group = type_group(value)
    if group == TYPE_NULL:
        return "null"
    if group == TYPE_BOOL:
        return "bool {}".format(value)
    if group == TYPE_NUMBER:
        return "{} {}".format(type(value).__name__, value)
    if group == TYPE_STRING:
        text = str(value)
        if len(text) > 40:
            text = text[:37] + "..."
        return "str {!r}".format(text)
    if group in (TYPE_DATE, TYPE_DATETIME):
        return "{} {}".format(group, value.isoformat())
    if group == TYPE_LIST:
        return "list (len {})".format(len(value))
    if group == TYPE_MAPPING:
        return "mapping ({} keys)".format(len(value))
    return type(value).__name__


def _where(source: str, path: Path) -> str:
    """Format the ``at ... from ...`` suffix used by all messages."""
    parts = []
    if path:
        parts.append("at '{}'".format(".".join(path)))
    if source:
        parts.append("from {!r}".format(source))
    if not parts:
        return ""
    return " ({})".format("; ".join(parts))


def _type_error(
    message: str,
    source: str,
    path: Path,
    expected: str,
    actual: str,
) -> ConfigTypeError:
    return ConfigTypeError(
        "{}{}".format(message, _where(source, path)),
        stage="resolve",
        path=path,
        source_text=source or None,
        expected=expected,
        actual=actual,
    )


def is_bool(value: Any) -> bool:
    """Return ``True`` only for real booleans (``1`` is not ``True``)."""
    return isinstance(value, bool)


def require_bool(
    value: Any,
    source: str = "",
    path: Path = (),
    what: str = "condition",
) -> bool:
    """Return *value* when it is a bool, otherwise raise ``ConfigTypeError``."""
    if isinstance(value, bool):
        return value
    raise _type_error(
        "{} must be bool, got {}".format(what, describe(value)),
        source,
        path,
        TYPE_BOOL,
        type_group(value),
    )


def compare(
    op: str,
    left: Any,
    right: Any,
    source: str = "",
    path: Path = (),
) -> bool:
    """Compare *left* and *right* under the strict condition rules.

    ``==`` / ``!=`` need one comparable group on both sides.
    ``<`` / ``<=`` / ``>`` / ``>=`` need two numbers.  A mismatch is a
    :class:`ConfigTypeError`, never a silent ``False``.
    """
    left_group = type_group(left)
    right_group = type_group(right)

    if op in ("==", "!="):
        if left_group != right_group:
            raise _type_error(
                "cannot compare {} with {} using '{}': both sides must "
                "have the same type".format(describe(left), describe(right), op),
                source,
                path,
                left_group,
                right_group,
            )
        if left_group not in COMPARABLE_GROUPS:
            raise _type_error(
                "comparison of {} values is not supported yet".format(left_group),
                source,
                path,
                "comparable scalar",
                left_group,
            )
        if op == "==":
            return left == right
        return left != right

    if (left_group != TYPE_NUMBER) or (right_group != TYPE_NUMBER):
        raise _type_error(
            "ordering comparison '{}' requires numbers, got {} and "
            "{}".format(op, describe(left), describe(right)),
            source,
            path,
            TYPE_NUMBER,
            "{} / {}".format(left_group, right_group),
        )

    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    if op == ">=":
        return left >= right
    raise ConfigTypeError(
        "Internal error: unknown comparison operator {!r}.".format(op)
    )


def warn_non_bool(
    value: Any,
    operator: str,
    side: str,
    source: str = "",
    path: Path = (),
) -> bool:
    """Warn about a non-bool ``and`` / ``or`` operand and return its truth value.

    This is the only place a truth-value conversion is allowed.  The
    warning is non-fatal; promote it to an exception with
    ``warnings.simplefilter("error", ConfigWarning)``.
    """
    if isinstance(value, bool):
        return value

    boolean = bool(value)
    message = (
        "'{}' got non-bool operand {} on the {}; falling back to "
        "bool({!r}) = {}{}".format(
            operator,
            describe(value),
            side,
            value,
            boolean,
            _where(source, path),
        )
    )
    warning = ConfigWarning(
        message,
        path=path,
        stage="resolve",
        source_text=source or None,
        expected=TYPE_BOOL,
        actual=type_group(value),
        hint="use a boolean comparison if this was not intended",
    )
    warnings.warn(warning, stacklevel=2)
    return boolean
