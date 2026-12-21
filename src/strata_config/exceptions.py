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

"""Exception hierarchy for StrataConfig.

All StrataConfig exceptions inherit from ``StrataConfigError``, so users can
catch a single base type if they only care that *something* went wrong
during config loading or resolution.

Each class also carries a stable :class:`ConfigErrorCode` in its ``code``
attribute.  The enum is data, not a second exception hierarchy: the
class name stays the thing you catch, and the code is the thing you log
or branch on without parsing a message.

Usage::

    >>> from strata_config import StrataConfigError, ConfigErrorCode
    >>> try:
    ...     StrataConfig.load("bad.ac")
    ... except StrataConfigError as exc:
    ...     if exc.code is ConfigErrorCode.KEY:
    ...         ...
"""

from enum import Enum
from typing import Optional, Tuple


class ConfigErrorCode(str, Enum):
    """Stable, machine-readable identifier for each error category.

    Values are strings so they can be logged or serialized directly.
    Compare with ``is`` (enum members are singletons) or against the
    value (``str`` mixin makes ``code == "key"`` true).
    """

    ERROR = "error"
    PARSE = "parse"
    INCLUDE = "include"
    CIRCULAR_REF = "circular_ref"
    KEY = "key"
    EXPRESSION = "expression"
    TYPE = "type"
    SERIALIZE = "serialize"


class StrataConfigError(Exception):
    """Base exception for all StrataConfig errors."""

    code: ConfigErrorCode = ConfigErrorCode.ERROR

    #: Where the failing value came from, when that is not the config
    #: file itself (for example ``"preoverride 'epochs=abc'"``).
    origin: Optional[str] = None

    #: Config key path of the failing value, for example
    #: ``("model", "lr")``.
    path: Tuple[str, ...] = ()

    #: Pipeline stage that raised the error.
    stage: Optional[str] = None

    #: The offending scalar, atom, expression or payload.
    source_text: Optional[str] = None

    #: Type-error details.
    expected: Optional[str] = None
    actual: Optional[str] = None

    def __init__(
        self,
        message: str = "",
        *,
        code: Optional[ConfigErrorCode] = None,
        origin: Optional[str] = None,
        path: Optional[Tuple[str, ...]] = None,
        stage: Optional[str] = None,
        source_text: Optional[str] = None,
        expected: Optional[str] = None,
        actual: Optional[str] = None,
    ) -> None:
        Exception.__init__(self, message)
        if code is not None:
            self.code = code
        if origin is not None:
            self.origin = origin
        if path is not None:
            self.path = path
        if stage is not None:
            self.stage = stage
        if source_text is not None:
            self.source_text = source_text
        if expected is not None:
            self.expected = expected
        if actual is not None:
            self.actual = actual

    def with_context(
        self,
        suffix: str = "",
        origin: Optional[str] = None,
        path: Optional[Tuple[str, ...]] = None,
        stage: Optional[str] = None,
        source_text: Optional[str] = None,
        expected: Optional[str] = None,
        actual: Optional[str] = None,
    ) -> "StrataConfigError":
        """Return a same-type copy whose message names *suffix*.

        Used to append the source file or the originating override
        without losing the concrete exception type or its diagnostic
        attributes.  Arguments replace the inherited value when given.
        """
        message = str(self)
        if suffix:
            message = "{} ({})".format(message, suffix)
        return type(self)(
            message,
            code=self.code,
            origin=origin if origin is not None else self.origin,
            path=path if path is not None else self.path,
            stage=stage if stage is not None else self.stage,
            source_text=(source_text if source_text is not None else self.source_text),
            expected=expected if expected is not None else self.expected,
            actual=actual if actual is not None else self.actual,
        )


class ConfigParseError(StrataConfigError):
    """Raised when an ``.ac`` file has invalid syntax or cannot be found."""

    code = ConfigErrorCode.PARSE


class ConfigCircularRefError(StrataConfigError):
    """Raised when a circular ``${}`` reference is detected during resolution."""

    code = ConfigErrorCode.CIRCULAR_REF


class ConfigKeyError(StrataConfigError):
    """Raised when a referenced key is not found in any scope and has no default."""

    code = ConfigErrorCode.KEY


class ConfigExpressionError(StrataConfigError):
    """Raised when an expression fails to evaluate (non-numeric operand,
    division by zero, unbalanced parentheses, unknown operator, etc.)."""

    code = ConfigErrorCode.EXPRESSION


class ConfigTypeError(ConfigExpressionError):
    """Raised when a value has the wrong type for the operation.

    Subclasses :class:`ConfigExpressionError`, so callers that already
    catch expression errors keep working; the dedicated class and the
    ``TYPE`` code let callers branch on type problems without parsing
    the message.
    """

    code = ConfigErrorCode.TYPE


class ConfigWarning(UserWarning):
    """A non-fatal diagnostic emitted during loading.

    Warnings never abort ``StrataConfig.load``.  They use the same fields
    and message layout as :class:`StrataConfigError`, so tools can handle
    both kinds uniformly.  Promote to errors with::

        warnings.simplefilter("error", ConfigWarning)
    """

    code: str = "type"
    path: Tuple[str, ...] = ()
    stage: Optional[str] = None
    source_text: Optional[str] = None
    expected: Optional[str] = None
    actual: Optional[str] = None
    hint: Optional[str] = None

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        path: Optional[Tuple[str, ...]] = None,
        stage: Optional[str] = None,
        source_text: Optional[str] = None,
        expected: Optional[str] = None,
        actual: Optional[str] = None,
        hint: Optional[str] = None,
    ) -> None:
        UserWarning.__init__(self, message)
        if code is not None:
            self.code = code
        if path is not None:
            self.path = path
        if stage is not None:
            self.stage = stage
        if source_text is not None:
            self.source_text = source_text
        if expected is not None:
            self.expected = expected
        if actual is not None:
            self.actual = actual
        if hint is not None:
            self.hint = hint


class ConfigIncludeError(StrataConfigError):
    """Raised when a ``!include`` target file is missing, unreadable, or invalid."""

    code = ConfigErrorCode.INCLUDE


class ConfigSerializeError(StrataConfigError):
    """Raised when :meth:`StrataConfig.dump` cannot serialize the config.

    ``yaml.safe_dump`` only understands YAML-native types, so a config
    holding an opaque value (a dataclass, an arbitrary class, a
    ``frozenset``, a custom sequence, ...) cannot be written.  The
    message names the offending key paths.
    """

    code = ConfigErrorCode.SERIALIZE
