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

"""Value classification and per-category resolution - **Strategy pattern**.

Every scalar falls into exactly one of five categories, and the decision
uses **nothing but the scalar's own three properties** ``(text, style,
tag)``.  The value of a referenced key never influences what kind of
thing a scalar is - data cannot change syntax.

======================  ============================================
category                result
======================  ============================================
``literal``             the value YAML produced, untouched
``ref``                 the referenced value, **type preserved**
``template``            fragments and atoms concatenated into text
``expression``          arithmetic, yielding a number - or an error
``ternary``             conditional selection, lazily evaluated
======================  ============================================

The cascade (first match wins)::

    1. the scalar is not a string                     -> literal
    2. scan for atoms (a lexical failure raises here)
    3. tag == !text                                   -> template
    4. tag == !expr                                   -> expression (strict)
    5. tag == !if                                     -> ternary (strict)
    6. no atoms at all                                -> literal
    7. the whole value is one atom                    -> ref
    8. plain style, parses as E, has an operation     -> expression
    9. otherwise                                      -> template

Step 8 is the only place the *style* is consulted, and quoting only ever
vetoes that one branch.  So ``"${a}"`` is still a type-preserving
reference, ``"2 + 3"`` is text while ``2 + 3`` is arithmetic, and adding
quotes is always a safe way to say "leave this alone".
"""

from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, cast

from strata_config.atoms import Atom, Part, has_atom, scan, sole_atom
from strata_config.calculator import (
    AtomResolver,
    ExprNode,
    evaluate,
    has_operation,
    parse_parts,
    parse_parts_strict,
    to_text,
)
from strata_config.exceptions import ConfigExpressionError
from strata_config.scalar import (
    STYLE_PLAIN,
    TAG_EXPR,
    TAG_IF,
    TAG_TEXT,
    style_of,
    tag_of,
)
from strata_config.select import SelectContext, SelectSpec, resolve_select
from strata_config.ternary import parse_ternary_payload

CATEGORY_LITERAL = "literal"
CATEGORY_REF = "ref"
CATEGORY_TEMPLATE = "template"
CATEGORY_EXPRESSION = "expression"
CATEGORY_TERNARY = "ternary"

CATEGORIES = (
    CATEGORY_LITERAL,
    CATEGORY_REF,
    CATEGORY_TEMPLATE,
    CATEGORY_EXPRESSION,
    CATEGORY_TERNARY,
)


class Classification(object):
    """What a scalar *is*, plus everything needed to resolve it."""

    __slots__ = (
        "category",
        "text",
        "value",
        "parts",
        "node",
        "atom",
        "ternary",
    )

    def __init__(
        self,
        category: str,
        text: Optional[str] = None,
        value: Any = None,
        parts: Optional[List[Part]] = None,
        node: Optional[ExprNode] = None,
        atom: Optional[Atom] = None,
        ternary: Optional[SelectSpec] = None,
    ) -> None:
        self.category = category
        #: The scalar's characters (``None`` for non-string values).
        self.text = text
        #: The value as YAML produced it - meaningful for literals.
        self.value = value
        #: Fragments and atoms, for template/ref/expression categories.
        self.parts = parts
        #: The parsed AST, for the expression category.
        self.node = node
        #: The single atom of a reference.
        self.atom = atom
        #: The parsed ``!if`` payload, for the ternary category.
        self.ternary = ternary

    def __repr__(self) -> str:
        return "Classification({}, {!r})".format(self.category, self.text)


class ValueClassifier(object):
    """Decides a scalar's category.  Holds no state between calls."""

    def classify(self, value: Any) -> Classification:
        """Return the :class:`Classification` of *value*.

        Raises:
            ConfigParseError: If the text contains a malformed atom.  This
                happens on *every* category, including literals: an
                unclosed ``${`` is a typo, not text.
        """
        if not isinstance(value, str):
            # ints, floats, bools, None, dates and containers are already
            # values - only strings can carry a reference.
            return Classification(CATEGORY_LITERAL, value=value)

        text = str(value)
        parts = scan(text)

        tag = tag_of(value)
        if tag == TAG_TEXT:
            return Classification(CATEGORY_TEMPLATE, text=text, parts=parts)
        if tag == TAG_EXPR:
            node = parse_parts_strict(parts, text)
            return Classification(
                CATEGORY_EXPRESSION, text=text, parts=parts, node=node
            )
        if tag == TAG_IF:
            spec = parse_ternary_payload(text, self.classify)
            return Classification(
                CATEGORY_TERNARY, text=text, parts=parts, ternary=spec
            )

        if not has_atom(parts):
            # No atoms: the value is the text itself - but the lexical
            # escape still applies, so ``$${name}`` is the literal
            # ``${name}``.  With no ``$$`` present this is the identity,
            # which is what keeps plain YAML files behaving like YAML.
            return Classification(
                CATEGORY_LITERAL, text=text, value="".join(cast(List[str], parts))
            )

        atom = sole_atom(parts)
        if atom is not None:
            return Classification(CATEGORY_REF, text=text, parts=parts, atom=atom)

        if style_of(value) == STYLE_PLAIN:
            expr_node = parse_parts(parts)
            if (expr_node is not None) and has_operation(expr_node):
                return Classification(
                    CATEGORY_EXPRESSION, text=text, parts=parts, node=expr_node
                )

        return Classification(CATEGORY_TEMPLATE, text=text, parts=parts)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------


class BaseValueStrategy(object):
    """Turns a :class:`Classification` into a value.

    ``resolve_atom`` is the resolver's lookup function; a strategy may call
    it zero or more times.  Strategies never inspect the tree themselves,
    which keeps cycle detection in one place.
    """

    category = ""

    def apply(
        self,
        classification: Classification,
        resolve_atom: AtomResolver,
        context: Optional[SelectContext] = None,
    ) -> Any:
        raise NotImplementedError


class LiteralStrategy(BaseValueStrategy):
    """No atom at all: hand back exactly what YAML produced."""

    category = CATEGORY_LITERAL

    def apply(
        self,
        classification: Classification,
        resolve_atom: AtomResolver,
        context: Optional[SelectContext] = None,
    ) -> Any:
        return classification.value


class RefStrategy(BaseValueStrategy):
    """One atom and nothing else: the referenced value **including its type**.

    ``ref: ${n}`` with ``n: 7`` gives the integer ``7``; with a list it
    gives the list; with ``~`` it gives ``None``.  Text conversion happens
    only when an atom sits next to a fragment (a template) or when a
    ``!text`` tag asks for it.
    """

    category = CATEGORY_REF

    def apply(
        self,
        classification: Classification,
        resolve_atom: AtomResolver,
        context: Optional[SelectContext] = None,
    ) -> Any:
        atom = classification.atom
        assert atom is not None
        return resolve_atom(atom)


class TemplateStrategy(BaseValueStrategy):
    """Fragments and atoms concatenated: every atom becomes text."""

    category = CATEGORY_TEMPLATE

    def apply(
        self,
        classification: Classification,
        resolve_atom: AtomResolver,
        context: Optional[SelectContext] = None,
    ) -> str:
        chunks: List[str] = []
        for part in classification.parts or []:
            if isinstance(part, Atom):
                chunks.append(to_text(resolve_atom(part)))
            else:
                chunks.append(part)
        return "".join(chunks)


class ExpressionStrategy(BaseValueStrategy):
    """Arithmetic: the AST is evaluated with each atom's value substituted.

    The values are substituted into the AST's leaves, never re-lexed, so
    no value can alter the shape of the expression it appears in.
    """

    category = CATEGORY_EXPRESSION

    def apply(
        self,
        classification: Classification,
        resolve_atom: AtomResolver,
        context: Optional[SelectContext] = None,
    ) -> Any:
        node = classification.node
        if node is None:
            raise ConfigExpressionError(
                "Internal error: expression classified without a parsed "
                "node ({!r}).".format(classification.text)
            )
        path = context.path if context is not None else ()
        return evaluate(
            node,
            resolve_atom,
            classification.text or "",
            path,
        )


class TernaryStrategy(BaseValueStrategy):
    """Resolve a ``!if`` value: strict condition, lazy branch."""

    category = CATEGORY_TERNARY

    def apply(
        self,
        classification: Classification,
        resolve_atom: AtomResolver,
        context: Optional[SelectContext] = None,
    ) -> Any:
        if (context is None) or (classification.ternary is None):
            raise ConfigExpressionError(
                "Internal error: ternary classified without resolver "
                "context ({!r}).".format(classification.text)
            )
        return resolve_select(classification.ternary, context)


#: category -> strategy.  The resolver uses the classification's category as
#: the dispatch key, so adding a category means adding one strategy here.
_STRATEGIES: Dict[str, BaseValueStrategy] = {
    CATEGORY_LITERAL: LiteralStrategy(),
    CATEGORY_REF: RefStrategy(),
    CATEGORY_TEMPLATE: TemplateStrategy(),
    CATEGORY_EXPRESSION: ExpressionStrategy(),
    CATEGORY_TERNARY: TernaryStrategy(),
}

#: Read-only view of the registered strategies.
DEFAULT_STRATEGIES: Mapping[str, BaseValueStrategy] = MappingProxyType(_STRATEGIES)


def register_strategy(category: str, strategy: BaseValueStrategy) -> None:
    """Register or replace the strategy used for *category*."""
    _STRATEGIES[category] = strategy
