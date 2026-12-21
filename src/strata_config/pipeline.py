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

"""Processing pipeline - **Chain of Responsibility pattern**.

:class:`Pipeline` orchestrates the sequential stages that transform a raw
``.ac`` file into a fully-resolved configuration dict.

Stages
------
1. **Parse** -- :class:`~strata_config.parser.AcParser`
2. **Pre-resolve overrides** (optional) -- merge CLI values into the raw
   tree so references and expressions see them
3. **Resolve** -- :class:`~strata_config.resolver.Resolver`

Usage::

    >>> pipeline = Pipeline(max_include_depth=6)
    >>> resolved = pipeline.run("/path/to/config.ac")
"""

from pathlib import Path
from typing import Any, Dict, Optional, Union

from strata_config.exceptions import StrataConfigError
from strata_config.include_overrides import IncludeOverrides
from strata_config.overrides import apply_to_raw
from strata_config.parser import AcParser
from strata_config.resolver import Resolver


class Pipeline(object):
    """Orchestrate the parse -> resolve pipeline.

    Parameters
    ----------
    max_include_depth : int
        Maximum ``!include`` nesting depth (default 6).
    """

    def __init__(self, max_include_depth: int = 6) -> None:
        self._parser = AcParser(max_depth=max_include_depth)

    def run(
        self,
        path: Union[str, Path],
        preoverrides: Optional[str] = None,
        includeoverrides: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Parse *path*, apply pre-resolve overrides, resolve references.

        Args:
            path: Path to the ``.ac`` file.
            preoverrides: Optional CLI-style override string.  Its values
                are merged into the raw tree before resolution, with the
                same source semantics as values written in the file.
            includeoverrides: Optional include-target replacement string.
                Applied before any file is read, so it can change which
                ``!include`` target is parsed.

        Returns:
            A fully-resolved ``dict`` ready to be wrapped by
            :class:`~strata_config.config.StrataConfig`.

        Raises:
            StrataConfigError: Any parse or resolve error.  Errors raised
                after the overrides were merged carry the override
                string in their ``origin`` attribute and mention it in
                the message.
        """
        path = Path(path)
        include_overrides = IncludeOverrides.from_raw(includeoverrides)
        raw = self._parser.parse(path, include_overrides=include_overrides)
        resolver = Resolver(source_path=path)
        if preoverrides is None:
            return resolver.resolve_all(raw)
        try:
            return resolver.resolve_all(apply_to_raw(raw, preoverrides))
        except StrataConfigError as exc:
            raise exc.with_context(
                "from preoverride {!r}".format(preoverrides),
                origin=preoverrides,
                stage="preoverride",
            ) from exc
