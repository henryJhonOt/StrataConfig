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

"""StrataConfig - configuration framework with extended YAML 1.1 syntax."""

from importlib.metadata import PackageNotFoundError, version

from strata_config.config import StrataConfig  # noqa: F401
from strata_config.exceptions import (  # noqa: F401
    StrataConfigError,
    ConfigCircularRefError,
    ConfigErrorCode,
    ConfigExpressionError,
    ConfigIncludeError,
    ConfigKeyError,
    ConfigParseError,
    ConfigSerializeError,
    ConfigTypeError,
    ConfigWarning,
)
from strata_config.select import select  # noqa: F401

try:
    __version__ = version("strata_config")
except PackageNotFoundError:
    __version__ = "0.0.0+unknown"
