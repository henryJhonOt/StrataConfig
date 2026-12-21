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

"""Load every example in the English and Chinese examples pages.

The pages are ``docs/en/examples.md`` and ``docs/zh_cn/examples.md``.  Each
is deliberately prose-free, which makes it easy to keep honest: every
section is either

* under the legal marker (``# Legal`` in English, the Chinese equivalent
  in ``zh_cn``) - every fenced ``ac`` block is written to a file and the
  **last** one is loaded; a trailing ``# -> <value>`` comment on a key
  line must equal ``repr`` of that (dotted) key in the resolved config, or
* under the illegal marker (``# Illegal`` in English, the Chinese
  equivalent in ``zh_cn``) - the last block must raise, and the section
  title names the expected exception class (e.g.
  ``## 7. ConfigParseError - ...``).

A block may declare its own filename on the first line (``# base.ac``); the
remaining blocks of a section share one directory, so multi-file examples
such as ``!include`` work as written.
"""

import re
from datetime import date, datetime
from pathlib import Path

import pytest

from strata_config import StrataConfig
from strata_config.exceptions import StrataConfigError

DOC_ROOT = Path(__file__).resolve().parents[1] / "docs"

LANGUAGES = {
    "en": {
        "path": DOC_ROOT / "en" / "examples.md",
        "legal": "Legal",
        "illegal": "Illegal",
    },
    "zh_cn": {
        "path": DOC_ROOT / "zh_cn" / "examples.md",
        "legal": "合法",
        "illegal": "非法",
    },
}

_HEADING = re.compile(r"^##\s+(\d+)\.\s*(.*)$")
_FILENAME = re.compile(r"^#\s+([\w.-]+\.ac)\s*$")
_KEYLINE = re.compile(r"^(\s*)([^:#\s][^:#]*):(\s|$)")
_EXPECT = re.compile(r"#\s*->\s*(.+?)\s*$")
_ERROR_CLASS = re.compile(r"(Config\w+Error)")

_EVAL_NAMES = {"date": date, "datetime": datetime}


def _parse_doc(doc_path):
    """Split an examples page into sections.

    Returns a list of dicts: ``mode`` (legal / illegal marker text),
    ``index``, ``title`` and ``blocks`` (one string per fenced block, in
    document order).
    """
    sections = []
    mode = None
    current = None
    buffer = None
    for line in doc_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            if buffer is None:
                buffer = []
            else:
                if current is None:
                    raise AssertionError("fenced block outside any '## n.' section")
                current["blocks"].append("\n".join(buffer) + "\n")
                buffer = None
            continue
        if buffer is not None:
            buffer.append(line)
            continue
        if line.startswith("# "):
            mode = line[2:].strip()
            continue
        heading = _HEADING.match(line)
        if heading:
            current = {
                "mode": mode,
                "index": int(heading.group(1)),
                "title": heading.group(2),
                "blocks": [],
            }
            sections.append(current)
    return [section for section in sections if section["blocks"]]


def _collect():
    """Parse every configured language and split legal / illegal sections."""
    legal = []
    illegal = []
    for lang, spec in LANGUAGES.items():
        for section in _parse_doc(spec["path"]):
            section = dict(section)
            section["lang"] = lang
            if section["mode"] == spec["legal"]:
                legal.append(section)
            elif section["mode"] == spec["illegal"]:
                illegal.append(section)
    return legal, illegal


LEGAL, ILLEGAL = _collect()


def _ident(section):
    return "{}:{}#{}".format(section["lang"], section["mode"], section["index"])


def _write(section, directory):
    """Write the section's blocks; return the path of the file to load."""
    target = None
    for block in section["blocks"]:
        lines = block.rstrip("\n").split("\n")
        header = _FILENAME.match(lines[0]) if lines else None
        if header:
            lines = lines[1:]
            name = header.group(1)
        else:
            name = "case.ac"
        target = directory / name
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if target is None:
        raise AssertionError("section has no code block")
    return target


def _expectations(block):
    """Yield ``(key_path, expected_repr)`` for every ``# -> `` comment."""
    stack = []
    for line in block.splitlines():
        match = _KEYLINE.match(line)
        if match is None:
            continue
        indent, key, _ = match.groups()
        key = key.strip()
        if (len(key) >= 2) and (key[0] == key[-1]) and (key[0] in "\"'"):
            key = key[1:-1]
        while (stack) and (stack[-1][0] >= len(indent)):
            stack.pop()
        path = [entry[1] for entry in stack] + [key]
        marker = _EXPECT.search(line)
        if marker:
            yield path, marker.group(1)
        stack.append((len(indent), key))


def _walk(data, path):
    for key in path:
        data = data[key]
    return data


class TestLegalExamples(object):
    """Every legal example loads, and every ``# -> `` claim holds."""

    @pytest.mark.parametrize("section", LEGAL, ids=[_ident(s) for s in LEGAL])
    def test_example(self, section, tmp_path, monkeypatch):
        monkeypatch.setenv("N_SAMPLES", "5")
        target = _write(section, tmp_path)
        config = StrataConfig.load(target)
        data = config.to_dict()
        for path, source in _expectations(section["blocks"][-1]):
            label = ".".join(path)
            assert path[-1] in _walk(data, path[:-1]), "missing key {}".format(label)
            expected = eval(source, dict(_EVAL_NAMES))
            assert repr(_walk(data, path)) == repr(expected), "key {} disagrees".format(
                label
            )


class TestIllegalExamples(object):
    """Every illegal example raises the exception its title names."""

    @pytest.mark.parametrize("section", ILLEGAL, ids=[_ident(s) for s in ILLEGAL])
    def test_example(self, section, tmp_path):
        match = _ERROR_CLASS.search(section["title"])
        assert match is not None, "section title must name an exception class"
        expected = match.group(1)
        target = _write(section, tmp_path)
        with pytest.raises(StrataConfigError) as excinfo:
            StrataConfig.load(target)
        assert type(excinfo.value).__name__ == expected


def test_the_doc_has_both_halves():
    for lang in LANGUAGES:
        legal = [s for s in LEGAL if (s["lang"] == lang)]
        illegal = [s for s in ILLEGAL if (s["lang"] == lang)]
        assert len(legal) >= 20
        assert len(illegal) >= 40
