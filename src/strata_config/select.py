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

"""The shared selector core used by ``!if`` and ``select(...)``.

``!if A if C else B``, ``!if select(C, A, B)`` and the numeric
``select(C, A, B)`` all reduce to one non-strict choice:

* the condition is evaluated strictly and must be a real ``bool``;
* only the selected branch is evaluated.

Branches in a ``!if`` value are either a :class:`Classification` (an
ordinary AC value) or a nested :class:`SelectSpec`.  Keeping the branch
types behind :func:`resolve_branch` is the extension point for future
branch prefixes such as ``!expr`` / ``!text``.
"""

from typing import TYPE_CHECKING, Any, Optional, Tuple, Union

from typing_extensions import Protocol

from strata_config.calculator import ExprNode, evaluate_condition
from strata_config.typecheck import require_bool

if TYPE_CHECKING:
    from strata_config.strategies import Classification


class SelectContext(Protocol):
    """What a selector needs from the resolver."""

    @property
    def path(self) -> Tuple[str, ...]: ...

    @property
    def source_text(self) -> Optional[str]: ...

    def resolve_atom(self, atom: Any) -> Any: ...

    def resolve_value(self, branch: Any) -> Any: ...


Branch = Union["Classification", "SelectSpec"]


class SelectSpec(object):
    """A parsed ``!if`` value, independent of any resolved data."""

    __slots__ = ("condition", "then_branch", "else_branch", "source_text")

    def __init__(
        self,
        condition: ExprNode,
        then_branch: Branch,
        else_branch: Branch,
        source_text: str,
    ) -> None:
        self.condition = condition
        self.then_branch = then_branch
        self.else_branch = else_branch
        self.source_text = source_text

    def __repr__(self) -> str:
        return "SelectSpec({!r})".format(self.source_text)


def resolve_select(spec: SelectSpec, context: SelectContext) -> Any:
    """Evaluate *spec*: strict condition, non-strict branch."""
    condition = evaluate_condition(
        spec.condition,
        context.resolve_atom,
        spec.source_text,
        context.path,
    )
    branch = spec.then_branch if condition else spec.else_branch
    return resolve_branch(branch, context)


def resolve_branch(branch: Branch, context: SelectContext) -> Any:
    """Resolve one selected branch.

    A nested :class:`SelectSpec` is resolved recursively; a classified
    value is handed back to the resolver, which owns scope and cycle
    handling.
    """
    if isinstance(branch, SelectSpec):
        return resolve_select(branch, context)
    return context.resolve_value(branch)


def select(cond: bool, then: Any, else_: Any) -> Any:
    """Public, **eager** Python helper mirroring the config selector.

    The arguments are already evaluated by Python, so unlike ``!if`` this
    helper cannot be lazy.  Its job is to enforce the same strict bool
    rule and give programmatic callers one obvious selector.
    """
    condition = require_bool(cond, "select(...)", (), "select() condition")
    return then if condition else else_
