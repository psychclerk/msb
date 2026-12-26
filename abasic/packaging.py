"""Runner for packaged ABasic executables (.pyz built by `abasic --build`).

The zipapp layout is:

    __main__.py         entry point (generated template)
    abasic/             the runtime package (self-contained)
    program.ast.json    compiled program (serialized AST)
    manifest.json       build mode, allowed stdlib modules, source name
    program.bas         original source (debug builds only)
"""

from __future__ import annotations

import json
import os
import sys

from .errors import AbasicError
from .interpreter import Interpreter


def run_packaged(zip_root: str) -> int:
    import zipfile
    with zipfile.ZipFile(zip_root) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        ast_text = archive.read("program.ast.json").decode("utf-8")
    from .compiler import deserialize_program
    program = deserialize_program(ast_text)

    program_path = sys.argv[0] if sys.argv else "app.pyz"
    script_dir = os.path.dirname(os.path.abspath(program_path))
    from . import main as abasic_main
    abasic_main._script_dir = script_dir

    program_args = list(sys.argv)

    interpreter = Interpreter(program, script_path=program_path,
                              program_args=program_args)
    allowed = set(manifest.get("modules", []))
    if manifest.get("mode") == "release" and allowed:
        interpreter.modules = {name: module for name, module in
                               interpreter.modules.items()
                               if name in allowed}
    try:
        interpreter.run()
    except AbasicError as exc:
        print(f"abasic: {exc}", file=sys.stderr)
        return 1
    return 0
