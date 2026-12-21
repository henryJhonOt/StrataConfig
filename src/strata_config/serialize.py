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

"""YAML serialization helpers for :meth:`StrataConfig.dump`.

Serialization runs in memory first, so a failure never leaves a
half-written file on disk.  A safe-mode failure is enriched with the key
paths of the values that PyYAML cannot represent.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, List, Union

import yaml

from strata_config.exceptions import ConfigSerializeError


def dump_yaml(
    data: Mapping[str, Any],
    path: Union[str, Path],
    safe_mode: bool = True,
    **kwargs: Any,
) -> None:
    """Serialize *data* to *path* as YAML.

    Args:
        data: Plain mapping tree to write.
        path: Output file path.
        safe_mode: Use :func:`yaml.safe_dump` when ``True`` (default),
            :func:`yaml.dump` otherwise.
        **kwargs: Forwarded to the YAML dump function.  Defaults
            injected: ``default_flow_style=False``, ``allow_unicode=True``.

    Raises:
        ConfigSerializeError: If ``safe_mode`` is ``True`` and the config
            holds values YAML cannot represent.  The message lists the
            offending key paths.
    """
    path = Path(path)
    dumper = yaml.safe_dump if safe_mode else yaml.dump
    kwargs.setdefault("default_flow_style", False)
    kwargs.setdefault("allow_unicode", True)
    try:
        text = dumper(data, **kwargs)
    except yaml.representer.RepresenterError as exc:
        offenders = find_unrepresentable(data)
        detail = ", ".join(offenders) if offenders else "see the chained exception"
        raise ConfigSerializeError(
            "Cannot serialize to YAML: {} value(s) in the config have "
            "no safe representation [{}].  Pass safe_mode=False to "
            "write arbitrary Python objects, or replace them with "
            "plain data first.".format(len(offenders), detail)
        ) from exc
    path.write_text(text)


def find_unrepresentable(data: Any) -> List[str]:
    """Return the dotted paths of values :func:`yaml.safe_dump` cannot write.

    Only called on the failure path of :func:`dump_yaml`, to turn a bare
    PyYAML ``RepresenterError`` (which names no key) into a message that
    points at the values responsible.

    A value is representable when its exact type has a registered
    representer, or when one of its base classes has a multi-representer.
    PyYAML keeps its fallback "undefined" handler under the ``None`` key,
    which is never a real ``type()`` result, so exact-type membership is
    the correct test.

    Containers are descended rather than reported: a ``list`` is
    representable, but an element inside it may not be.
    """
    representers = set(yaml.SafeDumper.yaml_representers)
    multi = set(yaml.SafeDumper.yaml_multi_representers)
    found: List[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for key, val in node.items():
                walk(val, "{}.{}".format(path, key))
            return
        if isinstance(node, (list, tuple)):
            for index, val in enumerate(node):
                walk(val, "{}[{}]".format(path, index))
            return
        if isinstance(node, set):
            for val in node:
                walk(val, "{}[*]".format(path))
            return
        cls = type(node)
        has_multi = any(base in multi for base in cls.__mro__)
        if (cls not in representers) and (not has_multi):
            found.append("{} ({})".format(path, cls.__name__))

    walk(data, "$")
    return found
