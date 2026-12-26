"""Every ABasic code block in the README must parse."""

import re
from pathlib import Path

from abasic.parser import parse


def test_readme_exists():
    readme = Path(__file__).resolve().parent.parent / "README.md"
    assert readme.exists()


def test_all_readme_code_blocks_parse():
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(
        encoding="utf-8")
    blocks = re.findall(r"```basic\n(.*?)```", readme, re.S)
    assert len(blocks) >= 50, \
        f"expected the tutorial's code blocks, found {len(blocks)}"
    for index, block in enumerate(blocks):
        try:
            parse(block)
        except Exception as exc:
            raise AssertionError(f"README code block {index} does not "
                                 f"parse: {exc}") from exc
