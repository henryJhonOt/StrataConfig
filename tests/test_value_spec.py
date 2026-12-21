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

"""Value-layer spec - acceptance contract for the value resolution refactor.

This file is the **single** source of expected values for tests/samples/:
samples only present syntactic forms, while expected values, expected types,
and expected exceptions all live here. Every case follows the value-layer
specification (category depends on text only / quoting = forced text /
parse first, substitute later / to_text explicitly defined).

Four invariants:
  1. YAML compatibility guarantee: values without extension markers match
     yaml.safe_load key by key (01_literals.ac)
  2. Every sample loads, and no unresolved ${} / $ENV{} remains in the tree
  3. Scalar expectations assert the type too (== cannot tell 14 from 14.0)
  4. Error samples raise the specified exception type

The sole exception is 10_escape.ac: it uses $$ to deliberately produce
literal ${...} text, so the remaining ${ is exactly its expected result
(see resolved_samples()).
"""

import re
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import pytest
import yaml

from strata_config import StrataConfig
from strata_config.exceptions import (
    ConfigCircularRefError,
    ConfigExpressionError,
    ConfigKeyError,
    ConfigParseError,
)

SAMPLES = Path(__file__).resolve().parent / "samples"

# Environment variables that must exist before loading samples
ENV: Dict[str, str] = {
    "STRATA_TEST_NUM": "5",
    "STRATA_TEST_NAME": "resnet",
    "STRATA_TEST_SPACED": "a b",
    "STRATA_TEST_OP": "* 2",  # Probe env injection: the value contains an operator
}

# Load once, assert many times: key is the path relative to samples/
_LOADED: Dict[str, StrataConfig] = {}


@pytest.fixture(autouse=True)
def sample_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)


def load_sample(relpath: str) -> StrataConfig:
    if relpath not in _LOADED:
        _LOADED[relpath] = StrataConfig.load(SAMPLES / relpath)
    return _LOADED[relpath]


def walk(node: Any) -> Iterator[Any]:
    """Walk the config tree deeply, yielding all leaf values."""
    if isinstance(node, Mapping):
        for key in node:
            for leaf in walk(node[key]):
                yield leaf
    elif isinstance(node, list):
        for item in node:
            for leaf in walk(item):
                yield leaf
    else:
        yield node


def check(actual: Any, expected: Any, where: str) -> None:
    """Compare scalars including type; containers compare content only (received as StrataConfig / list)."""
    if isinstance(expected, (dict, list)):
        assert actual == expected, "%s: %r != %r" % (where, actual, expected)
        return
    assert type(actual) is type(expected), "%s: type mismatch %s(%r) != %s(%r)" % (
        where,
        type(actual).__name__,
        actual,
        type(expected).__name__,
        expected,
    )
    assert actual == expected, "%s: %r != %r" % (where, actual, expected)


# ---------------------------------------------------------------------------
# Invariant 1: YAML compatibility guarantee
# ---------------------------------------------------------------------------


def test_literals_are_exactly_yaml() -> None:
    """01_literals.ac has no extension markers, so it must match yaml.safe_load key by key.

    This pins down "default behaviour is YAML": 0xFF / 007 / 1:30 / yes / dates /
    strings, and values that look like expressions such as 2 + 3 / 10 / 5 / min(1, 2),
    all stay verbatim.
    """
    path = SAMPLES / "01_literals.ac"
    raw: Dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg = load_sample("01_literals.ac")
    for key, expected in raw.items():
        check(cfg.safe_get(key), expected, "01_literals.ac::" + key)


# ---------------------------------------------------------------------------
# Expected value table: (sample file, dot path, expected value)
# ---------------------------------------------------------------------------

VALUE_CASES: List[Tuple[str, str, Any]] = [
    # ---- 02 pure references: types preserved ----
    ("02_refs.ac", "ref_int", 42),
    ("02_refs.ac", "ref_float", 0.001),
    ("02_refs.ac", "ref_str", "resnet50"),
    ("02_refs.ac", "ref_bool", True),
    ("02_refs.ac", "ref_null", None),
    ("02_refs.ac", "ref_list", [1, 2.5, "three"]),
    ("02_refs.ac", "ref_map", {"a": 1, "b": ["x", "y"]}),
    ("02_refs.ac", "ref_date", date(2016, 10, 16)),
    ("02_refs.ac", "ref_nested_deep", "deep_value"),
    ("02_refs.ac", "ref_chain_head", 42),
    ("02_refs.ac", "ref_quoted_str", "resnet50"),
    ("02_refs.ac", "ref_quoted_int", 42),
    ("02_refs.ac", "lit_int", 12),
    ("02_refs.ac", "lit_float", 0.5),
    ("02_refs.ac", "lit_negative", -3),
    ("02_refs.ac", "list_of_refs", [42, "resnet50", True]),
    (
        "02_refs.ac",
        "map_of_refs",
        {"k_int": 42, "k_nested": {"lv2": {"lv3": "deep_value"}}},
    ),
    ("02_refs.ac", "scope.shadowed", 7),
    ("02_refs.ac", "scope.outer_visible", 42),
    ("02_refs.ac", "scope.inner.deep_ref", 7),
    # ---- 03 environment variables ----
    ("03_env.ac", "env_pure", "5"),
    ("03_env.ac", "env_string", "resnet"),
    ("03_env.ac", "env_in_template", "pre_5_post"),
    ("03_env.ac", "env_path", "/root/resnet"),
    ("03_env.ac", "env_with_spaces", "a b"),
    ("03_env.ac", "env_in_arith", 6),
    ("03_env.ac", "env_in_func", 3),
    ("03_env.ac", "env_in_list", ["5", "resnet"]),
    ("03_env.ac", "env_in_map", {"num": "5", "name": "resnet"}),
    ("03_env.ac", "env_and_ref.out", "5_resnet"),
    # ---- 04 defaults carry types ----
    ("04_defaults.ac", "present", 10),
    ("04_defaults.ac", "present_nested", 0.001),
    ("04_defaults.ac", "absent_int", 5),
    ("04_defaults.ac", "absent_float", 0.0),
    ("04_defaults.ac", "absent_str", "hello"),
    ("04_defaults.ac", "absent_spaced", "a b"),
    ("04_defaults.ac", "absent_nested_path", 7),
    ("04_defaults.ac", "absent_nested_atom", 10),
    ("04_defaults.ac", "absent_arith", 20),
    ("04_defaults.ac", "absent_in_expr", 4),
    # ---- 05 templates ----
    ("05_templates.ac", "empty_str", ""),
    ("05_templates.ac", "prefix_only", "output/resnet50"),
    ("05_templates.ac", "suffix_only", "resnet50_v2"),
    ("05_templates.ac", "two_atoms", "bs64_lr0.001"),
    ("05_templates.ac", "adjacent_atoms", "resnet5064"),
    ("05_templates.ac", "dash_letter_fragment", "resnet50-x"),
    ("05_templates.ac", "path_like_with_text", "cfg/resnet50/64"),
    ("05_templates.ac", "quoted_arith", "64 + 64"),
    ("05_templates.ac", "quoted_path_join", "/data/resnet50"),
    ("05_templates.ac", "quoted_path_with_ref", "/data/logs/resnet50"),
    ("05_templates.ac", "quoted_spaces", "Hello resnet50 bs=64"),
    ("05_templates.ac", "quoted_pure_ref", "resnet50"),
    ("05_templates.ac", "cjk_text", "模型 resnet50 批次 64"),
    # ---- 06 arithmetic ----
    ("06_arith.ac", "add", 14),
    ("06_arith.ac", "sub", 6),
    ("06_arith.ac", "mul", 40),
    ("06_arith.ac", "div", 2.5),
    ("06_arith.ac", "floordiv", 2),
    ("06_arith.ac", "mod", 2),
    ("06_arith.ac", "pow_op", 100),
    ("06_arith.ac", "chained", 16.5),
    ("06_arith.ac", "precedence", 18),
    ("06_arith.ac", "precedence_pow", 26),
    ("06_arith.ac", "parens", 28),
    ("06_arith.ac", "nested_parens", 30),
    ("06_arith.ac", "all_ops", 25.5),
    ("06_arith.ac", "unary_neg", 6),
    ("06_arith.ac", "unary_in_parens", 14),
    ("06_arith.ac", "float_mix", 25.0),
    ("06_arith.ac", "int_div_is_float", 6.5),
    ("06_arith.ac", "lit_operand", 21),
    # ---- 07 functions ----
    ("07_funcs.ac", "min_two", 4),
    ("07_funcs.ac", "min_variadic", 4),
    ("07_funcs.ac", "max_two", 10),
    ("07_funcs.ac", "max_variadic", 10),
    ("07_funcs.ac", "abs_val", 3.7),
    ("07_funcs.ac", "abs_expr", 6),
    ("07_funcs.ac", "floor_val", 2),
    ("07_funcs.ac", "ceil_val", 3),
    ("07_funcs.ac", "round_half_even", 2),
    ("07_funcs.ac", "round_ndigits", 0.62),
    ("07_funcs.ac", "nested", 10),
    ("07_funcs.ac", "parens_in_arg", 28),
    ("07_funcs.ac", "mixed_lit", 15),
    ("07_funcs.ac", "func_with_default", 5),
    # ---- 08 value to text ----
    ("08_types.ac", "text_int", "n=7"),
    ("08_types.ac", "text_float", "f=0.1"),
    ("08_types.ac", "text_sci", "s=1e-05"),
    ("08_types.ac", "text_str", "s=resnet"),
    ("08_types.ac", "text_date", "d=2016-10-16"),
    ("08_types.ac", "text_bool", "b=true"),
    ("08_types.ac", "text_false", "b=false"),
    ("08_types.ac", "text_null", "n=null"),
    ("08_types.ac", "text_list", 'l=[1, 2.5, "three"]'),
    ("08_types.ac", "text_map", 'm={"a": 1, "b": "y"}'),
    ("08_types.ac", "type_preserved_int", 7),
    ("08_types.ac", "type_preserved_bool", True),
    ("08_types.ac", "type_preserved_null", None),
    ("08_types.ac", "type_preserved_list", [1, 2.5, "three"]),
    ("08_types.ac", "type_preserved_map", {"a": 1, "b": "y"}),
    # ---- 09 explicit tags ----
    ("09_tags.ac", "plain_add", "2 + 3"),
    ("09_tags.ac", "expr_add", 5),
    ("09_tags.ac", "expr_pow_right", 512),
    ("09_tags.ac", "expr_func", 1),
    ("09_tags.ac", "expr_with_atom", 21),
    ("09_tags.ac", "expr_quoted_is_same", 5),
    ("09_tags.ac", "text_forced", "10 + 1"),
    ("09_tags.ac", "text_no_atom", "2 + 3"),
    # ---- 10 escape ----
    ("10_escape.ac", "plain_escape", "${name}"),
    ("10_escape.ac", "env_escape", "$ENV{STRATA_TEST_NUM}"),
    ("10_escape.ac", "escape_in_text", "prefix ${name} suffix"),
    ("10_escape.ac", "escape_then_atom", "${name}_resnet50"),
    ("10_escape.ac", "dollar_word", "$HOME"),
    ("10_escape.ac", "dollar_quoted", "cost: 10$"),
    # ---- tree: train ----
    ("tree/train.ac", "data.input_size", [256, 256]),
    ("tree/train.ac", "data.batch_size", 64),
    ("tree/train.ac", "model.args.input_size", [256, 256]),
    ("tree/train.ac", "model.args.head.xy_head.args.num_keypoints", 21),
    ("tree/train.ac", "training.effective_bs", 128),
    ("tree/train.ac", "training.steps_per_epoch", 781),
    ("tree/train.ac", "training.warmup_epochs", 10),
    ("tree/train.ac", "training.decay_epochs", 90),
    ("tree/train.ac", "training.lr_warmup", 0.001),
    ("tree/train.ac", "training.lr_min", 0.005),
    ("tree/train.ac", "scheduler.total_epochs", 100),
    ("tree/train.ac", "scheduler.warmup_epochs", 10),
    ("tree/train.ac", "output.run_name", "PalmLandmarkModel_bs64_ep100"),
    ("tree/train.ac", "output.log_dir", "output/logs/PalmLandmarkModel_bs64_ep100"),
    ("tree/train.ac", "output.ckpt_dir", "output/ckpt/MobileNetv2"),
    ("tree/train.ac", "reference.betas", [0.9, 0.999]),
    ("tree/train.ac", "reference.input_size_alias", [256, 256]),
    ("tree/train.ac", "reference.lr_alias", 0.01),
    (
        "tree/train.ac",
        "reference.optimizer_snapshot",
        {"type": "Adam", "lr": 0.01, "weight_decay": 0.0001, "betas": [0.9, 0.999]},
    ),
    ("tree/train.ac", "metrics.names", ["mse", "mae", "pck"]),
    # ---- tree: finetune (references see the merged tree) ----
    ("tree/finetune.ac", "training.epochs", 50),
    ("tree/finetune.ac", "training.grad_accum", 4),
    ("tree/finetune.ac", "training.effective_bs", 256),
    ("tree/finetune.ac", "training.warmup_epochs", 5),
    ("tree/finetune.ac", "training.decay_epochs", 45),
    ("tree/finetune.ac", "training.lr_min", 0.00025),
    ("tree/finetune.ac", "training.seed", 42),
    ("tree/finetune.ac", "training.steps_per_epoch", 781),
    ("tree/finetune.ac", "optimizer.type", "AdamW"),
    ("tree/finetune.ac", "optimizer.lr", 0.0005),
    ("tree/finetune.ac", "optimizer.weight_decay", 0.0001),
    ("tree/finetune.ac", "output.run_name", "ft_MobileNetv2_bs64"),
    ("tree/finetune.ac", "finetune.from_checkpoint", "output/ckpt/MobileNetv2"),
    ("tree/finetune.ac", "finetune.base_run_name", "ft_MobileNetv2_bs64"),
]

VALUE_IDS = ["{}::{}".format(path, key) for path, key, _ in VALUE_CASES]


@pytest.mark.parametrize(("relpath", "key", "expected"), VALUE_CASES, ids=VALUE_IDS)
def test_value(relpath: str, key: str, expected: Any) -> None:
    check(load_sample(relpath).safe_get(key), expected, "{}::{}".format(relpath, key))


# ---------------------------------------------------------------------------
# Error samples: (sample file, expected exception, fragment in the message)
# ---------------------------------------------------------------------------

ERROR_CASES: List[Tuple[str, type, Optional[str]]] = [
    ("errors/missing_key.ac", ConfigKeyError, "nope"),
    ("errors/missing_env.ac", ConfigKeyError, "STRATA_TEST_ABSENT"),
    ("errors/cycle_self.ac", ConfigCircularRefError, "ircular"),
    ("errors/cycle_pair.ac", ConfigCircularRefError, "ircular"),
    ("errors/cycle_indirect.ac", ConfigCircularRefError, "ircular"),
    # arithmetic: operand types
    ("errors/type_operand.ac", ConfigExpressionError, "1 + 2"),
    ("errors/arith_on_text.ac", ConfigExpressionError, "resnet50"),
    ("errors/path_join.ac", ConfigExpressionError, "data"),
    ("errors/atom_dash_atom.ac", ConfigExpressionError, "resnet"),
    ("errors/env_injection.ac", ConfigExpressionError, "STRATA_TEST_OP"),
    # arithmetic: runtime
    ("errors/div_zero.ac", ConfigExpressionError, "Division by zero"),
    ("errors/floordiv_zero.ac", ConfigExpressionError, "Floor division by zero"),
    ("errors/mod_zero.ac", ConfigExpressionError, "Modulo by zero"),
    ("errors/unknown_func.ac", ConfigExpressionError, "foo"),
    ("errors/bad_arity.ac", ConfigExpressionError, "abs"),
    ("errors/bad_default_operand.ac", ConfigExpressionError, "hello"),
    # lexical / key
    ("errors/unclosed_atom.ac", ConfigParseError, "nclosed"),
    ("errors/key_numeric.ac", ConfigParseError, "key"),
    ("errors/key_numeric_quoted.ac", ConfigParseError, "key"),
    ("errors/key_bool.ac", ConfigParseError, "key"),
]

ERROR_IDS = [path.split("/")[-1] for path, _, _ in ERROR_CASES]


@pytest.mark.parametrize(("relpath", "error", "fragment"), ERROR_CASES, ids=ERROR_IDS)
def test_error(relpath: str, error: type, fragment: Optional[str]) -> None:
    # fragment is a fragment rather than a regex, so escape it first (some contain "1 + 2")
    with pytest.raises(error, match=re.escape(fragment) if fragment else None):
        StrataConfig.load(SAMPLES / relpath)


# ---------------------------------------------------------------------------
# Invariants 2 / 3: samples load, and no unresolved extension markers remain
# ---------------------------------------------------------------------------


def value_samples() -> List[Path]:
    return sorted((SAMPLES).glob("*.ac")) + sorted((SAMPLES / "tree").glob("*.ac"))


def resolved_samples() -> List[Path]:
    """Sample set for the no-residue check. 10_escape.ac is the exception: it uses $$ to
    deliberately produce literal ${...} text; the remaining marker is exactly its expected result.
    """
    return [path for path in value_samples() if path.name != "10_escape.ac"]


@pytest.mark.parametrize("path", value_samples(), ids=lambda p: p.name)
def test_sample_loads(path: Path) -> None:
    StrataConfig.load(path)


@pytest.mark.parametrize("path", resolved_samples(), ids=lambda p: p.name)
def test_no_unresolved_reference(path: Path) -> None:
    cfg = StrataConfig.load(path)
    for leaf in walk(cfg):
        if isinstance(leaf, str):
            assert "${" not in leaf, "%s: residual atom %r" % (path.name, leaf)
            assert "$ENV{" not in leaf, "%s: residual env atom %r" % (path.name, leaf)


@pytest.mark.parametrize(
    "path", sorted((SAMPLES / "errors").glob("*.ac")), ids=lambda p: p.name
)
def test_error_samples_are_listed(path: Path) -> None:
    """Prevent forgetting to register an expected exception after adding an error sample (otherwise it would never run)."""
    listed = {SAMPLES / rel for rel, _, _ in ERROR_CASES}
    assert path in listed, "%s is not registered in ERROR_CASES" % path.name
