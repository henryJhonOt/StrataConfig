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

"""Include target overrides for the parse stage.

``includeoverrides`` replaces an ``!include`` target before the file is
read.  It is deliberately separate from ``preoverrides``: this stage
changes *which file* is included, while ``preoverrides`` changes values
after every include has been expanded.

Syntax (one entry per whitespace-separated token)::

    <target>::<replacement>
    <target>::[<file1>, <file2>]
    __base__::[<file1>, <file2>]

A single replacement swaps one file.  A list replacement removes the
matched include and deep-merges the listed files in order.  ``__base__``
replaces the root file's base list; it never applies to nested files.

Replacement paths use the same rule as ``!include``: relative paths are
resolved against the file containing the ``!include``; ``/`` is global.
"""

import shlex
from pathlib import Path
from typing import Dict, List, Optional, Union

import yaml

from strata_config.exceptions import ConfigIncludeError, ConfigParseError
from strata_config.utils import _resolve_include_path

Replacement = Union[str, List[str]]


class IncludeOverrideEntry(object):
    """One parsed ``target::replacement`` entry."""

    __slots__ = ("target", "replacement", "used")

    def __init__(self, target: str, replacement: Replacement) -> None:
        self.target = target
        self.replacement = replacement
        self.used = False


class IncludeOverrides(object):
    """Parsed include-override map.

    The object is stateful only in its ``used`` flags, so a fresh instance
    is created for every parse.
    """

    __slots__ = ("_entries", "_base_consumed")

    def __init__(self, entries: List[IncludeOverrideEntry]) -> None:
        self._entries = entries
        # A root ``__base__`` override is applied once, during YAML
        # construction, so the original value nodes are never constructed.
        self._base_consumed = False

    @classmethod
    def from_raw(cls, raw: Optional[str]) -> "IncludeOverrides":
        """Parse an ``includeoverrides`` string, or return an empty map."""
        if (raw is None) or (not raw.strip()):
            return cls([])

        entries_by_target: Dict[str, Replacement] = {}
        for token in _split_entries(raw):
            target_text, separator, replacement_text = token.partition("::")
            if (
                (not separator)
                or (not target_text.strip())
                or (not replacement_text.strip())
            ):
                raise _parse_error(
                    token,
                    "expected '<target>::<replacement>'",
                )
            target = _unquote(target_text.strip())
            replacement = _parse_replacement(replacement_text.strip(), token)
            entries_by_target[target] = replacement

        return cls(
            [
                IncludeOverrideEntry(target, replacement)
                for target, replacement in entries_by_target.items()
            ]
        )

    def match_file(
        self,
        raw_path: str,
        current_dir: Union[str, Path],
    ) -> Optional[Union[Path, List[Path]]]:
        """Match a file include; return resolved replacement path(s)."""
        entry = self._find(raw_path, include_special=False)
        if entry is None:
            return None

        base_dir = Path(current_dir)
        if isinstance(entry.replacement, list):
            return [
                self._resolve_path(item, base_dir, entry) for item in entry.replacement
            ]
        return self._resolve_path(entry.replacement, base_dir, entry)

    def match_base(
        self,
        root_dir: Union[str, Path],
    ) -> Optional[List[Path]]:
        """Match the root ``__base__`` list; return resolved paths once."""
        if self._base_consumed:
            return None
        entry = self._find("__base__")
        if entry is None:
            return None
        self._base_consumed = True
        base_dir = Path(root_dir)
        if isinstance(entry.replacement, list):
            return [
                self._resolve_path(item, base_dir, entry) for item in entry.replacement
            ]
        return [self._resolve_path(entry.replacement, base_dir, entry)]

    def unused(self) -> List[str]:
        """Return targets that matched no include or root ``__base__``."""
        return [entry.target for entry in self._entries if not entry.used]

    def _find(
        self,
        raw_path: str,
        include_special: bool = True,
    ) -> Optional[IncludeOverrideEntry]:
        """Find the last matching entry (duplicates are last-wins)."""
        found: Optional[IncludeOverrideEntry] = None
        normalized = _normalize_path(raw_path)
        for entry in self._entries:
            if (not include_special) and (entry.target == "__base__"):
                continue
            if (entry.target == raw_path) or (
                _normalize_path(entry.target) == normalized
            ):
                found = entry
        if found is not None:
            found.used = True
        return found

    @staticmethod
    def _resolve_path(
        text: str,
        base_dir: Path,
        entry: IncludeOverrideEntry,
    ) -> Path:
        resolved = _resolve_include_path(text, base_dir)
        if not resolved.is_file():
            raise ConfigIncludeError(
                "include override target not found: {} (matched {!r}; "
                "resolved to {}; from '{}')".format(
                    entry.replacement,
                    entry.target,
                    resolved,
                    base_dir,
                ),
                stage="include",
            )
        return resolved


def _split_entries(raw: str) -> List[str]:
    """Split entries on whitespace outside quotes and ``[...]``.

    ``shlex.split`` would split ``A::[a, b]`` at the inner space, so this
    small scanner is used instead.  Quotes are kept for the later
    replacement parser.
    """
    tokens: List[str] = []
    current: List[str] = []
    quote: Optional[str] = None
    depth = 0
    escaped = False

    for char in raw:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == "\\":
            current.append(char)
            escaped = True
            continue

        if quote is not None:
            current.append(char)
            if char == quote:
                quote = None
            continue

        if char in ("'", '"'):
            quote = char
            current.append(char)
            continue
        if char == "[":
            depth += 1
            current.append(char)
            continue
        if char == "]":
            if depth > 0:
                depth -= 1
            current.append(char)
            continue

        if (char.isspace()) and (depth == 0):
            if current:
                tokens.append("".join(current))
                current = []
            continue

        current.append(char)

    if quote is not None:
        raise ConfigParseError(
            "Invalid includeoverrides: unterminated quote.",
            stage="include",
        )
    if depth != 0:
        raise ConfigParseError(
            "Invalid includeoverrides: unbalanced '[' in {!r}.".format(raw),
            stage="include",
        )
    if current:
        tokens.append("".join(current))
    return tokens


def _parse_replacement(text: str, token: str) -> Replacement:
    """Parse a replacement: one path or a YAML flow list of paths."""
    if text.startswith("["):
        try:
            value = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise _parse_error(token, "invalid file list: {}".format(exc))
        if (not isinstance(value, list)) or (not value):
            raise _parse_error(
                token,
                "the replacement list must be a non-empty list of paths",
            )
        for item in value:
            if (not isinstance(item, str)) or (not item):
                raise _parse_error(
                    token,
                    "replacement list elements must be non-empty strings",
                )
        return list(value)
    return _unquote(text)


def _unquote(text: str) -> str:
    """Strip shell-style quotes from one path token."""
    try:
        parts = shlex.split(text)
    except ValueError as exc:
        raise ConfigParseError(
            "Invalid includeoverrides path {!r}: {}.".format(text, exc)
        )
    if len(parts) == 1:
        return parts[0]
    return text


def _normalize_path(path: str) -> str:
    """Normalize ``./a.ac`` and ``a.ac`` to the same match key."""
    return str(Path(path))


def _parse_error(token: str, detail: str) -> ConfigParseError:
    return ConfigParseError(
        "Invalid include override {!r}: {}.".format(token, detail),
        stage="include",
    )
